"""Preprint manuscript: presence, structure, factual anchors and editorial discipline."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper" / "preprint_v1.0.md"
BANNED = ("scam", "fake", "fraud", "shady", "snake oil", "busted", "garbage")


def test_preprint_exists_and_is_in_the_announced_word_range():
    text = PAPER.read_text(encoding="utf-8")
    words = [word for word in text.split() if re.search(r"[A-Za-z0-9À-ÿ]", word)]
    assert 3500 <= len(words) <= 5200, len(words)


def test_preprint_has_the_six_sections_and_the_structured_abstract():
    text = PAPER.read_text(encoding="utf-8")
    for heading in (
        "## Abstract",
        "**Background.**",
        "**Methods.**",
        "**Results.**",
        "**Limitations.**",
        "**Data availability.**",
        "## 1. Introduction and motivation",
        "## 2. The Acta Probata open infrastructure",
        "## 3. Macro-census of the public NIH ODS DSLD database",
        "## 4. Nutra-Forensics-Bench and empirical evaluation",
        "## 5. Limitations, threats to validity and future work",
        "## 6. Data, code and reproducibility statement",
    ):
        assert heading in text, f"missing heading: {heading}"


def test_preprint_editorial_discipline():
    text = PAPER.read_text(encoding="utf-8")
    assert "!" not in text, "no exclamation mark is allowed"
    lowered = text.lower()
    for term in BANNED:
        assert term not in lowered, f"banned term present: {term}"


def test_preprint_carries_the_three_verified_dois_and_the_key_figures():
    text = PAPER.read_text(encoding="utf-8")
    for doi in ("10.5281/zenodo.25690121", "10.5281/zenodo.25699826", "10.5281/zenodo.25699908"):
        assert doi in text
    for concept in ("10.5281/zenodo.25698763", "10.5281/zenodo.25699907", "10.5281/zenodo.25690120"):
        assert concept in text
    for figure in (
        "121,959",
        "214,780",
        "10.45%",
        "10.51%",
        "8.00%",
        "3.34%",
        "0.74%",
        "4.21%",
        "0.21%",
        "97.8%",
        "66.7%",
        "82.2%",
        "33.3%",
        "1fe9f389ae950d77ba84015a40714aafee0ce5f1c264ccb9e1a5658f567a217d",
    ):
        assert figure in text, f"missing figure: {figure}"


def test_preprint_states_the_diagnostic_label_and_the_non_generalisation_claim():
    text = PAPER.read_text(encoding="utf-8")
    assert "development diagnostic" in text.lower()
    assert "does not establish cross-model generalisation" in text or "do not establish cross-model generalisation" in text
    assert "no external scientific review committee is constituted yet" in text.lower() or "not been reviewed by an independent scientific committee" in text.lower()
    assert "Maison XIX" in text and "competing interest" in text.lower()


def test_preprint_autopsy_table_names_the_five_pairs_and_the_four_level_taxonomy():
    text = PAPER.read_text(encoding="utf-8")
    for pair_id in ("PFR-HO-0047", "PFR-HO-0049", "PFR-HO-0051", "PFR-HO-0054", "PFR-HO-0055"):
        assert pair_id in text
    for level in ("proven_arithmetic_anomaly", "probable_anomaly", "insufficient_data", "human_review_required"):
        assert level in text
