
"""Polite NIH DSLD v9 client: explicit User-Agent, disk cache, checkpoint and exponential backoff."""

from __future__ import annotations

import json
import os
import time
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
    def __init__(self, cache_dir: str = "data/dsld_cache", min_interval: float = 0.12, timeout: int = 30, max_retries: int = 4):
        self.cache_dir = cache_dir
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
                    time.sleep(min(30.0, 1.5 * (2**attempt)))
                    continue
                raise DsldUnavailable(f"DSLD answered HTTP {error.code} for {path}", status=error.code)
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = error
                time.sleep(min(30.0, 1.5 * (2**attempt)))
        status = getattr(last_error, "code", None)
        raise DsldUnavailable(f"DSLD unavailable for {path}: {last_error}", status=status)

    # -- endpoints --------------------------------------------------------
    def search(self, query: str, size: int = 100, page: int = 1, use_cache: bool = True):
        cache_path = os.path.join(self.cache_dir, "search", f"{urllib.parse.quote(query, safe='')}_{size}_{page}.json")
        if use_cache:
            cached = self._read_cache(cache_path)
            if cached is not None:
                return cached
        payload = self._get("/search-filter", {"q": query, "size": size, "page": page})
        self._write_cache(cache_path, payload)
        return payload

    def label(self, label_id: int | str, use_cache: bool = True):
        cache_path = os.path.join(self.cache_dir, "label", f"{label_id}.json")
        if use_cache:
            cached = self._read_cache(cache_path)
            if cached is not None:
                return cached
        payload = self._get(f"/label/{label_id}")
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
