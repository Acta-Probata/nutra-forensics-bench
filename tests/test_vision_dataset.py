"""Blocking verification of Nutra-Forensics-Vision v1 (P2-S2): counts, PNG decoding, 400/400 oracle replay,
OCR readability, lexical audit, manifest, dataset card, Kaggle kit and notebook execution."""
from __future__ import annotations

import hashlib
import io
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "vision_v1"
MANIFEST_PATH = ROOT / "reports" / "vision_v1_manifest.json"
KAGGLE = ROOT / "kaggle"
LEVELS = ["E0", "E1", "E2", "E3"]
BANNED = ["scam", "fake", "fraud", "shady", "snake oil", "busted", "garbage", "trash", "con", "exposed",
          "ripoff", "shocking", "dirty secret", "watch out", "red flag alert"]
BRANDS = ["Thorne", "NOW Foods", "Nature Made", "Centrum", "Optimum Nutrition", "Garden of Life",
          "Pure Encapsulations", "Solgar", "Swisse", "Vitabiotics", "Myprotein", "Arkopharma", "Nutri&Co",
          "D-LAB", "Alvityl", "Granions", "Biocyte", "Elysium", "MoleQlar", "Purovitalis", "Tru Niagen",
          "Blueprint", "Nootropics Depot"]

sys.path.insert(0, "/root/acta-probata-mcp/src")
from acta_probata_mcp import tools as T  # noqa: E402


def canon(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@pytest.fixture(scope="session")
def rows() -> list[dict]:
    train = pq.read_table(OUT / "train.parquet").to_pylist()
    test = pq.read_table(OUT / "test.parquet").to_pylist()
    assert train and test
    return train + test


def engine(row: dict) -> dict:
    oc = json.loads(row["ground_truth_opencoa_json"]) if row["ground_truth_opencoa_json"] else None
    return T.evaluate_evidence_readiness(
        label_text=row["ground_truth_label_text"] or None, coa_text=row["ground_truth_coa_text"] or None,
        opencoa_json=oc, daily_serving_g=1.0, reference_date=row["reference_date"])


# --------------------------------------------------------------------------- counts & schema
def test_counts_splits_levels_layouts(rows):
    assert len(rows) == 400
    assert Counter(r["split"] for r in rows) == {"train": 320, "test": 80}
    assert Counter(r["evidence_level"] for r in rows) == {level: 100 for level in LEVELS}
    for level in LEVELS:
        assert Counter(r["split"] for r in rows if r["evidence_level"] == level) == {"train": 80, "test": 20}
    layouts = Counter(r["layout_type"] for r in rows)
    assert len(layouts) == 4 and all(count == 100 for count in layouts.values()), layouts
    assert Counter(r["language"] for r in rows) == {"en": 300, "fr": 50, "de": 50}
    assert len({r["id"] for r in rows}) == 400
    for row in rows:
        for key in ("id", "split", "layout_type", "language", "recipe", "reference_date", "evidence_level", "oracle_json"):
            assert isinstance(row[key], str) and row[key].strip(), (row["id"], key)
        assert row["evidence_level"] in LEVELS


def test_images_are_valid_png_and_readable_size(rows):
    dimensions = []
    for row in rows:
        data = row["image"]["bytes"]
        assert data[:8] == b"\x89PNG\r\n\x1a\n", row["id"]
        with Image.open(io.BytesIO(data)) as image:
            assert image.format == "PNG", row["id"]
            width, height = image.size
            assert width >= 800 and height >= 600, (row["id"], width, height)
            gray = np.asarray(image.convert("L"))
            assert float(gray.std()) > 4.0, f"{row['id']} is nearly monochrome"
            assert len(np.unique(gray)) > 5, f"{row['id']} has almost no tones"
            dimensions.append((width, height))
    assert len(dimensions) == 400


# --------------------------------------------------------------------------- oracle replay
def test_oracle_replay_400(rows):
    matches = 0
    for row in rows:
        result = engine(row)
        assert canon(result) == row["oracle_json"], row["id"]
        assert result["evidence_level"][:2] == row["evidence_level"], row["id"]
        assert result["triggered_specs"] == row["ap_codes"], row["id"]
        assert result["summary"]["authority_tiers_triggered"] == row["authority_tiers"], row["id"]
        assert result["missing_artifacts"] == row["missing_artifacts"], row["id"]
        assert result["advisory_notes"] == row["advisory_notes"], row["id"]
        matches += 1
    assert matches == 400


# --------------------------------------------------------------------------- OCR readability
def _ocr(png: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".png") as handle:
        handle.write(png)
        handle.flush()
        proc = subprocess.run(["tesseract", handle.name, "stdout", "--psm", "6"], capture_output=True, text=True, timeout=60)
        return proc.stdout


def _norm(text: str) -> str:
    return re.sub(r"[\s\u00a0\u202f]", "", text.lower()).replace(",", ".")


def _keywords(row: dict) -> list[str]:
    keys = re.findall(r"\d+(?:[.,]\d+)?\s?(?:mg|mcg|µg|ug|g|%)\b", row["ground_truth_label_text"])
    for match in re.finditer(r"(?:Lead \(Pb\)|Cadmium \(Cd\)|Mercury \(Hg\))\s+([\d.]+)", row["ground_truth_coa_text"]):
        keys.append(match.group(1))
    for match in re.finditer(r"lot (\S+?)[,\n]", row["ground_truth_coa_text"]):
        digits = re.sub(r"\D", "", match.group(1))
        if digits:
            keys.append(str(int(digits)))
    return keys


def test_ocr_readability_on_12_sample_images(rows):
    if not shutil.which("tesseract"):
        pytest.skip("tesseract binary is not installed")
    by_layout: dict[str, list[dict]] = {}
    for row in rows:
        by_layout.setdefault(row["layout_type"], []).append(row)
    rng = random.Random(42)
    picks = [rng.choice(by_layout[key]) for key in sorted(by_layout) for _ in range(3)]
    assert len(picks) == 12
    hits = total = 0
    for row in picks:
        text = _norm(_ocr(row["image"]["bytes"]))
        assert len(text) > 40, f"OCR returned almost nothing for {row['id']}"
        for key in _keywords(row):
            total += 1
            if _norm(key) in text:
                hits += 1
            elif key.replace(" ", "").isdigit() and key in text:
                hits += 1
    assert total >= 20
    assert hits / total >= 0.80, f"OCR keyword recovery {hits}/{total}"


# --------------------------------------------------------------------------- lexical audit & canary
def test_lexical_audit_clean_and_no_canary(rows):
    banned = [re.compile(rf"\b{re.escape(term)}\b", re.I) for term in BANNED]
    brands = [re.compile(rf"\b{re.escape(brand)}\b") for brand in BRANDS]
    for row in rows:
        blobs = [row["ground_truth_label_text"], row["ground_truth_coa_text"], row["ground_truth_opencoa_json"], row["oracle_json"]]
        for text in blobs:
            assert "®" not in text and "™" not in text, row["id"]
            assert "!" not in text, row["id"]
            assert "(EU) 2024/2630" not in text, row["id"]
            assert "canary" not in text.lower(), row["id"]
            for pattern in banned:
                assert not pattern.search(text), (row["id"], pattern.pattern)
            for pattern in brands:
                assert not pattern.search(text), (row["id"], pattern.pattern)
    card = (OUT / "README.md").read_text(encoding="utf-8")
    assert "canary" not in card.lower()


def test_mechanism_coverage(rows):
    codes = Counter(code for row in rows for code in row["ap_codes"])
    for code, minimum in (("AP-M01", 10), ("AP-M02", 15), ("AP-M04", 20), ("AP-M05", 20), ("AP-M24", 15), ("AP-M33", 15), ("AP-M08", 8)):
        assert codes[code] >= minimum, (code, codes[code])
    notes = Counter(note.split(":")[0] for row in rows for note in row["advisory_notes"])
    for note, minimum in (("authority_halo_unverified", 5), ("ca_prop65_warning_threshold_exceeded", 10),
                          ("opencoa_invalid_cas_checksum", 2), ("opencoa_duplicate_cas_across_analytes", 2),
                          ("botanical_by_input_documented_exception", 5),
                          ("eu_2023_915_seaweed_cadmium_3mg_kg_applied", 4),
                          ("authorized_novel_food_within_ceiling", 3)):
        assert notes[note] >= minimum, (note, notes[note])
    missing = Counter(m for row in rows for m in row["missing_artifacts"])
    for artifact in ("finished_product_iso17025_coa", "analysis_date", "iso_17025_scope", "product_label_facts",
                     "separative_potency_assay_hplc", "quantified_label_rows"):
        assert missing[artifact] >= 5, (artifact, missing[artifact])
    # visual traps actually present in the ground-truth texts
    texts = "\n".join(r["ground_truth_coa_text"] + r["ground_truth_label_text"] + r["ground_truth_opencoa_json"] for r in rows)
    for needle in ("Datum:", "Date d'analyse :", "Lead (Pb) < 0.05 mg/kg", "Lead (Pb) < 5 mg/kg", "By Input", "UV-Vis",
                   "CAS 50-81-8", "303-98-0", "79.0%", "50-81-7", "Pruefdatum"):
        assert needle in texts, needle
    assert any("NMN" in r["ground_truth_label_text"] or "Nicotinamide mononucleotide" in r["ground_truth_label_text"] for r in rows if r["reference_date"] == "2027-01-05")
    assert any(re.search(r"\b\d{2}\.\d{2}\.20\d{2}\b", r["ground_truth_coa_text"]) for r in rows if "de" == r["language"])
    assert any(re.search(r"\b\d{2}/\d{2}/20\d{2}\b", r["ground_truth_coa_text"]) for r in rows if "fr" == r["language"])


# --------------------------------------------------------------------------- manifest, card, kaggle
def test_manifest_hashes_match_files():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["seed"] == 202612301
    assert manifest["engine"] == "acta-probata-mcp==2.2.1"
    assert manifest["stats"]["rows"] == 400
    for name, meta in manifest["files"].items():
        path = OUT / name if name.startswith("samples/") else OUT / name
        assert path.exists(), name
        assert path.stat().st_size == meta["bytes"], name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == meta["sha256"], name
    for index in (1, 2, 3, 4):
        assert (OUT / "samples" / f"type{index}.png").exists()


def test_dataset_card_and_kaggle_kit():
    card = (OUT / "README.md").read_text(encoding="utf-8")
    assert card.startswith("---\n")
    front = card.split("---\n", 2)[1]
    for needle in ("license: cc-by-4.0", "path: train.parquet", "path: test.parquet", "Nutra-Forensics-Vision"):
        assert needle in front, needle
    for needle in ("AI Training & Text/Data Mining (TDM) Opt-In", "Directive (EU) 2019/790",
                   'load_dataset("Acta-Probata/nutra-forensics-vision")', "ground_truth_label_text", "Limits"):
        assert needle in card, needle
    metadata = json.loads((KAGGLE / "dataset-metadata.json").read_text(encoding="utf-8"))
    assert metadata["id"] == "actaprobata/nutra-forensics-vision"
    assert metadata["licenses"] == [{"name": "CC-BY-4.0"}]
    assert metadata["keywords"]
    for path in KAGGLE.rglob("*"):
        if path.is_file():
            assert "xix-maison" not in path.read_text(encoding="utf-8").lower(), path.name
    for path in (KAGGLE / "README.md", KAGGLE / "notebooks/01_supplement_forensics_quickstart.ipynb"):
        assert path.exists()


def test_kaggle_notebook_executes_without_error():
    notebook = json.loads((KAGGLE / "notebooks/01_supplement_forensics_quickstart.ipynb").read_text(encoding="utf-8"))
    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert len(code_cells) >= 4
    namespace: dict = {"__name__": "__main__"}
    import contextlib
    import os

    buffer = io.StringIO()
    previous = os.getcwd()
    os.chdir(ROOT)
    try:
        with contextlib.redirect_stdout(buffer):
            for cell in code_cells:
                source = "".join(cell["source"]) if isinstance(cell["source"], list) else cell["source"]
                exec(compile(source, "notebook-cell", "exec"), namespace)
    finally:
        os.chdir(previous)
    output = buffer.getvalue()
    assert "14.10%" in output, output
    assert "EXCEEDS" in output and "COMPLIANT" in output, output
    assert "INVALID checksum" in output, output
