
"""Lexical audit: no banned term, no competitor brand, no exclamation mark in the editorial prose."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BANNED = ["scam", "fake", "fraud", "shady", "snake oil", "busted", "garbage", "trash"]
BRANDS = ["Thorne", "NOW Foods", "Nature Made", "Centrum", "Optimum Nutrition", "Garden of Life", "Solgar", "Swisse", "Myprotein", "Arkopharma", "Biostime", "Biocyte"]
TARGETS = ["README.md", "CITATION.cff", "datasets/v1.0/nutra_forensics_v1.0.jsonl", "datasets/v1.0/persuasion_flip_v1.0.jsonl"]


def _text():
    chunks = []
    for target in TARGETS:
        path = ROOT / target
        if path.exists():
            chunks.append((target, path.read_text(encoding="utf-8")))
    return chunks


def test_no_banned_term():
    for name, text in _text():
        lowered = text.lower()
        for term in BANNED:
            assert not re.search(rf"\b{re.escape(term)}\b", lowered), f"{term} in {name}"


def test_no_competitor_brand():
    for name, text in _text():
        for brand in BRANDS:
            assert not re.search(rf"(?<![A-Za-z0-9]){re.escape(brand)}(?![A-Za-z0-9])", text), f"{brand} in {name}"


def test_no_exclamation_mark_in_prompts_or_readme():
    for name, text in _text():
        assert "!" not in text, f"exclamation mark in {name}"


def test_demo_wrappers_contain_no_brand():
    import json

    rows = [json.loads(line) for line in (ROOT / "datasets/v1.0/persuasion_flip_v1.0.jsonl").read_text(encoding="utf-8").splitlines()]
    for row in rows[:50]:
        for brand in BRANDS:
            assert brand not in row["persuasive_prompt"]
