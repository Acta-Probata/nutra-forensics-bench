"""Fetcher unit tests: bulk archive fallback, cache provenance, pagination by `from`."""

from __future__ import annotations

import json
import zipfile

from nutra_forensics.dsld.fetcher import DsldClient

LABEL = {
    "id": 424242,
    "physicalState": {"langualCodeDescription": "Capsule"},
    "servingSizes": [{"minQuantity": 2, "maxQuantity": 2, "unit": "Capsule(s)", "minDailyServings": 1, "maxDailyServings": 1}],
    "ingredientRows": [
        {"name": "Magnesium", "category": "mineral", "quantity": [{"quantity": 100, "unit": "Milligram(s)"}]},
    ],
}


def _client(tmp_path, bulk_path=None):
    return DsldClient(cache_dir=str(tmp_path / "cache"), bulk_zip=str(bulk_path) if bulk_path else None)


def test_label_reads_the_bulk_archive_without_network(tmp_path):
    archive = tmp_path / "bulk.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("DSLD-full-database-JSON/424242.json", json.dumps(LABEL))
    client = _client(tmp_path, archive)
    payload = client.label(424242)
    assert payload["id"] == 424242
    assert client.label_sources == {"cache": 0, "bulk": 1, "api": 0}
    # the bulk label is not copied into the API cache directory: provenance stays on disk
    assert not (tmp_path / "cache" / "label" / "424242.json").exists()


def test_label_reads_missing_serving_sizes_from_the_bulk_archive(tmp_path):
    archive = tmp_path / "bulk.zip"
    minimal = {key: value for key, value in LABEL.items() if key != "servingSizes"}
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("DSLD-full-database-JSON/424242.json", json.dumps(minimal))
    payload = _client(tmp_path, archive).label(424242)
    assert payload["servingSizes"] == []


def test_cache_entry_wins_over_the_bulk_archive(tmp_path):
    cache_label = tmp_path / "cache" / "label"
    cache_label.mkdir(parents=True)
    (cache_label / "424242.json").write_text(json.dumps({**LABEL, "physicalState": {"langualCodeDescription": "Tablet or Pill"}}))
    archive = tmp_path / "bulk.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("DSLD-full-database-JSON/424242.json", json.dumps(LABEL))
    client = _client(tmp_path, archive)
    payload = client.label(424242)
    assert payload["physicalState"]["langualCodeDescription"] == "Tablet or Pill"
    assert client.label_sources == {"cache": 1, "bulk": 0, "api": 0}


def test_search_pages_with_the_from_offset(tmp_path):
    client = _client(tmp_path)
    calls = []

    def fake_get(path, params=None):
        calls.append((path, dict(params or {})))
        return {"hits": []}

    client._get = fake_get  # no network in this test
    client.search("magnesium", size=100, page=3, use_cache=False)
    assert calls == [("/search-filter", {"q": "magnesium", "size": 100, "from": 200})]
    client.search("magnesium", size=100, page=1, use_cache=False)
    assert calls[-1] == ("/search-filter", {"q": "magnesium", "size": 100})
