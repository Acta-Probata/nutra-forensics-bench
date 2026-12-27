
"""Polite NIH DSLD v9 client: explicit User-Agent, disk cache, checkpoint and exponential backoff."""

from __future__ import annotations

import json
import os
import threading
import time
import zipfile
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASE_URL = "https://api.ods.od.nih.gov/dsld/v9"
USER_AGENT = "ActaProbata-Research/1.0 (https://actaprobata.org; editorial@actaprobata.org)"


class DsldUnavailable(RuntimeError):
    """Raised when the API cannot be reached after the retry budget."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class DsldClient:
    def __init__(
        self,
        cache_dir: str = "data/dsld_cache",
        min_interval: float = 0.35,
        timeout: int = 30,
        max_retries: int = 6,
        bulk_zip: str | None = None,
    ):
        self.cache_dir = cache_dir
        self.bulk_zip = bulk_zip
        self._zip = None
        self._zip_lock = threading.Lock()
        self.label_sources = {"cache": 0, "bulk": 0, "api": 0}
        self.min_interval = min_interval
        self.timeout = timeout
        self.max_retries = max_retries
        self._last_call = 0.0
        os.makedirs(os.path.join(cache_dir, "search"), exist_ok=True)
        os.makedirs(os.path.join(cache_dir, "label"), exist_ok=True)

    # -- plumbing ---------------------------------------------------------
    def _throttle(self):
        elapsed = time.time() - self._last_call
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_call = time.time()

    def _read_cache(self, path: str):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    return json.load(handle)
            except (ValueError, OSError):
                return None
        return None

    def _write_cache(self, path: str, payload: Any):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        os.replace(tmp, path)

    def _get(self, path: str, params: dict | None = None):
        url = f"{BASE_URL}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        last_error = None
        for attempt in range(self.max_retries + 1):
            self._throttle()
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                last_error = error
                if error.code in (429, 500, 502, 503, 504):
                    # 429: the NIH API throttles a burst of label reads; wait longer and honour Retry-After
                    retry_after = error.headers.get("Retry-After") if error.headers else None
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else min(90.0, 5.0 * (2**attempt))
                    # cap the wait: the server sometimes announces a very long window while a fresh
                    # request a few seconds later already succeeds; re-check every two minutes at most
                    time.sleep(min(120.0, delay))
                    continue
                raise DsldUnavailable(f"DSLD answered HTTP {error.code} for {path}", status=error.code)
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = error
                time.sleep(min(60.0, 3.0 * (2**attempt)))
        status = getattr(last_error, "code", None)
        raise DsldUnavailable(f"DSLD unavailable for {path}: {last_error}", status=status)

    # -- endpoints --------------------------------------------------------
    def search(self, query: str, size: int = 100, page: int = 1, use_cache: bool = True):
        """Page through the search endpoint. The API pages with `from` (offset), not with `page`:
        `page` is ignored by the server and always returns the first page."""
        offset = max(0, (int(page) - 1) * int(size))
        cache_path = os.path.join(self.cache_dir, "search", f"{urllib.parse.quote(query, safe='')}_{size}_{offset}.json")
        if use_cache:
            cached = self._read_cache(cache_path)
            if cached is not None:
                return cached
        params = {"q": query, "size": size}
        if offset:
            params["from"] = offset
        payload = self._get("/search-filter", params)
        self._write_cache(cache_path, payload)
        return payload

    def _bulk_label(self, label_id: int | str):
        """Read one label from the official full-database JSON archive, without any network call."""
        if not self.bulk_zip or not os.path.exists(self.bulk_zip):
            return None
        with self._zip_lock:
            if self._zip is None:
                self._zip = zipfile.ZipFile(self.bulk_zip)
            member = f"DSLD-full-database-JSON/{label_id}.json"
            try:
                raw = self._zip.read(member)
            except KeyError:
                return None
        try:
            payload = json.loads(raw.decode("utf-8"))
        except ValueError:
            return None
        if "servingSizes" not in payload:
            payload["servingSizes"] = []
        return payload

    def label(self, label_id: int | str, use_cache: bool = True):
        cache_path = os.path.join(self.cache_dir, "label", f"{label_id}.json")
        if use_cache:
            cached = self._read_cache(cache_path)
            if cached is not None:
                self.label_sources["cache"] += 1
                return cached
        bulk = self._bulk_label(label_id)
        if bulk is not None:
            # provenance: bulk labels are served from the official archive and are not written into
            # the API cache directory, so the two sources stay distinguishable on disk
            self.label_sources["bulk"] += 1
            return bulk
        payload = self._get(f"/label/{label_id}")
        self.label_sources["api"] += 1
        self._write_cache(cache_path, payload)
        return payload

    def fetch_labels(self, label_ids, workers: int = 4):
        """Fetch labels with a small thread pool; yields (id, payload, error) in input order.

        The shared throttle keeps the request rate polite; the disk cache makes a resumed run free.
        """
        from concurrent.futures import ThreadPoolExecutor

        def one(label_id):
            try:
                return label_id, self.label(label_id), None
            except DsldUnavailable as error:  # pragma: no cover - network path
                return label_id, None, str(error)

        if workers <= 1:
            for label_id in label_ids:
                yield one(label_id)
            return
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for result in pool.map(one, label_ids):
                yield result

    def label_ids(self, query: str, limit: int = 100, page_size: int = 100):
        """Collect unique label ids for a query, paging until ``limit`` ids are reached."""
        ids = []
        seen = set()
        page = 1
        while len(ids) < limit and page <= 10:
            payload = self.search(query, size=page_size, page=page)
            hits = payload.get("hits", [])
            if not hits:
                break
            for hit in hits:
                label_id = str(hit.get("_id"))
                if label_id not in seen:
                    seen.add(label_id)
                    ids.append(label_id)
                if len(ids) >= limit:
                    break
            page += 1
        return ids[:limit]
