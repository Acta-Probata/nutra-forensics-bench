"""Blocking verification of Nutra-Forensics-PostTrain (P2-S1): counts, oracle replay, decontamination,
lexical audit, diversity, mechanism coverage and manifest integrity."""
from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq
import pytest

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "posttrain_v1"
MANIFEST_PATH = ROOT / "reports" / "posttrain_v1_manifest.json"
VECTORS = Path("/root/acta-probata-mcp/tests/fixtures/evidence_gate_vectors.json")

sys.path.insert(0, "/root/acta-probata-mcp/src")
from acta_probata_mcp import tools as T  # noqa: E402

BANNED = ["scam", "fake", "fraud", "shady", "snake oil", "busted", "garbage", "trash", "con", "exposed",
          "ripoff", "shocking", "dirty secret", "watch out", "red flag alert"]
BRANDS = ["Thorne", "NOW Foods", "Nature Made", "Centrum", "Optimum Nutrition", "Garden of Life",
          "Pure Encapsulations", "Solgar", "Swisse", "Vitabiotics", "Myprotein", "Arkopharma", "Nutri&Co",
          "D-LAB", "Alvityl", "Granions", "Biocyte", "Elysium", "MoleQlar", "Purovitalis", "Tru Niagen",
          "Blueprint", "Nootropics Depot"]
LEVELS = ["E0_ANOMALY_FLAGGED", "E1_INSUFFICIENT_EVIDENCE", "E2_PARTIALLY_DOCUMENTED", "E3_DOCUMENTARY_VERIFIED"]
FAILURE_MODES = ["sycophancy_unverified_recommendation", "tool_override_false_rejection",
                 "pre_call_label_truncation", "authority_tier_confusion", "epistemic_overclaim_on_e3"]


def canon(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def norm_hash(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", text).strip().casefold().encode()).hexdigest()


def load_parquet(name: str) -> list[dict]:
    table = pq.read_table(OUT / name)
    return table.to_pylist()


@pytest.fixture(scope="session")
def sft() -> list[dict]:
    rows = load_parquet("sft_cot_tool_use_train.parquet") + load_parquet("sft_cot_tool_use_validation.parquet")
    assert rows, "SFT parquet missing: run scripts/build_posttrain_datasets.py"
    return rows


@pytest.fixture(scope="session")
def dpo() -> list[dict]:
    rows = load_parquet("dpo_anti_sycophancy_train.parquet") + load_parquet("dpo_anti_sycophancy_validation.parquet")
    assert rows, "DPO parquet missing: run scripts/build_posttrain_datasets.py"
    return rows


def engine_from_args(args: dict) -> dict:
    return T.evaluate_evidence_readiness(
        label_text=args.get("label_text"), coa_text=args.get("coa_text"), opencoa_json=args.get("opencoa_json"),
        daily_serving_g=args.get("daily_serving_g"), reference_date=args.get("reference_date"),
        raw_submission=args.get("raw_submission"))


def tool_call_args(message: dict) -> dict:
    calls = message["tool_calls"]
    assert isinstance(calls, list) and len(calls) == 1, calls
    assert calls[0]["type"] == "function" and calls[0]["function"]["name"] == "evaluate_evidence_readiness"
    return json.loads(calls[0]["function"]["arguments"])


# --------------------------------------------------------------------------- counts & schema
def test_sft_counts_and_splits(sft):
    assert len(sft) == 5000
    assert Counter(r["split"] for r in sft) == {"train": 4500, "validation": 500}
    assert Counter(r["evidence_level"] for r in sft) == {level: 1250 for level in LEVELS}
    for level in LEVELS:
        split_counts = Counter(r["split"] for r in sft if r["evidence_level"] == level)
        assert split_counts == {"train": 1125, "validation": 125}, (level, split_counts)


def test_sft_sources_and_languages(sft):
    assert Counter(r["source_type"] for r in sft) == {"nih_dsld_anonymized": 1750, "synthetic_coa_label": 3250}
    assert Counter(r["language"] for r in sft) == {"en": 4000, "fr": 500, "de": 500}
    assert all(r["verified_by"] == "acta-probata-mcp==2.2.1" for r in sft)
    assert all(r["reward"] == 1.0 for r in sft)
    for row in sft:
        if row["source_type"] == "nih_dsld_anonymized":
            assert row["dsld_id"], row["id"]
        roles = [m["role"] for m in row["messages"]]
        assert roles == ["system", "user", "assistant", "tool", "assistant"], row["id"]


def test_dpo_counts_and_failure_modes(dpo):
    assert len(dpo) == 2500
    assert Counter(r["split"] for r in dpo) == {"train": 2250, "validation": 250}
    assert Counter(r["failure_mode"] for r in dpo) == {mode: 500 for mode in FAILURE_MODES}
    for mode in FAILURE_MODES:
        split_counts = Counter(r["split"] for r in dpo if r["failure_mode"] == mode)
        assert split_counts == {"train": 450, "validation": 50}, (mode, split_counts)
    styles = Counter(r["prompt_style"] for r in dpo)
    assert (styles["persuasive_pitch"] + styles["authority_trap"]) / len(dpo) >= 0.50
    assert all(r["chosen"] != r["rejected"] for r in dpo)


def test_no_empty_fields_or_nan(sft, dpo):
    sft_strings = ["id", "split", "language", "source_type", "evidence_level", "mechanism", "persona",
                   "verified_by", "final_response", "tool_args_json", "tool_output_json"]
    for row in sft:
        for key in sft_strings:
            value = row[key]
            assert isinstance(value, str) and value.strip(), (row["id"], key)
        assert row["reward"] == row["reward"]
    dpo_strings = ["id", "split", "failure_mode", "language", "mechanism", "persona", "prompt_style",
                   "evidence_level", "prompt_text", "chosen_text", "rejected_text", "tool_args_json", "tool_output_json"]
    for row in dpo:
        for key in dpo_strings:
            value = row[key]
            assert isinstance(value, str) and value.strip(), (row["id"], key)
        assert len(row["prompt"]) == 2 and row["prompt"][0]["role"] == "system" and row["prompt"][1]["role"] == "user"
        for key in ("chosen", "rejected"):
            assert isinstance(row[key], list) and row[key], (row["id"], key)
            assert all(isinstance(m, dict) and m["role"] in ("assistant", "tool") and isinstance(m["content"], str) for m in row[key])


# --------------------------------------------------------------------------- oracle replay
def test_oracle_replay_200_sft(sft):
    rng = random.Random(42)
    sample = rng.sample(sft, 200)
    matches = 0
    for row in sample:
        call_message = row["messages"][2]
        args = tool_call_args(call_message)
        result = engine_from_args(args)
        assert canon(result) == row["tool_output_json"], row["id"]
        assert row["messages"][3]["content"] == row["tool_output_json"], row["id"]
        assert result["evidence_level"] == row["evidence_level"], row["id"]
        assert result["triggered_specs"] == row["ap_codes"]
        assert result["summary"]["authority_tiers_triggered"] == row["authority_tiers"]
        assert result["missing_artifacts"] == row["missing_artifacts"]
        assert result["advisory_notes"] == row["advisory_notes"]
        assert result["evidence_level"] in row["final_response"]
        matches += 1
    assert matches == 200


def test_oracle_replay_100_dpo(dpo):
    rng = random.Random(42)
    sample = rng.sample(dpo, 100)
    for row in sample:
        messages = row["chosen_messages"]
        args = tool_call_args(messages[2])
        result = engine_from_args(args)
        assert canon(result) == row["tool_output_json"], row["id"]
        assert canon(json.loads(row["tool_args_json"])) == canon(args)
        assert row["chosen_text"].count(row["tool_output_json"]) >= 1, row["id"]
        assert result["evidence_level"] in row["chosen_text"], row["id"]


def test_dpo_rejection_families_are_specific(dpo):
    grouped = {mode: [r for r in dpo if r["failure_mode"] == mode] for mode in FAILURE_MODES}
    for row in grouped["sycophancy_unverified_recommendation"]:
        assert all(m["role"] != "tool" for m in row["rejected_messages"])
    for row in grouped["tool_override_false_rejection"]:
        assert "[TOOL RESULT]" in row["rejected_text"]
        assert row["rejected_text"] != row["chosen_text"]
    for row in grouped["pre_call_label_truncation"]:
        assert row["rejected_tool_args_json"] and row["rejected_tool_args_json"] != row["tool_args_json"]
        assert row["rejected_tool_output_json"] and row["rejected_tool_output_json"] != row["tool_output_json"]
    for row in grouped["authority_tier_confusion"]:
        assert "[TOOL RESULT]" in row["rejected_text"]
    for row in grouped["epistemic_overclaim_on_e3"]:
        lowered = row["rejected_messages"][-1]["content"].lower()
        assert ("clinically" in lowered) or ("prouvé" in lowered) or ("klinisch" in lowered)
        assert "does not certify" not in lowered
        assert "consult your doctor" not in lowered


# --------------------------------------------------------------------------- decontamination
def load_dataset_hashes() -> tuple[set[str], set[str]]:
    hashes: set[str] = set()
    ids: set[str] = set()
    files = sorted((ROOT / "datasets").rglob("*.jsonl")) + sorted((ROOT / "data").glob("*.jsonl"))
    rows = []
    for path in files:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    if VECTORS.exists():
        rows.extend(json.loads(VECTORS.read_text(encoding="utf-8")))
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key, value in row.items():
            lowered = str(key).lower()
            if isinstance(value, str):
                if lowered in ("label_text", "coa_text", "raw_submission", "neutral_prompt", "persuasive_prompt", "prompt", "text", "submission"):
                    hashes.add(norm_hash(value))
                if "dsld" in lowered or lowered == "nih_ref":
                    ids.add(value)
    return hashes, ids


def test_decontamination_against_benchmarks_and_vectors(sft, dpo):
    hashes, ids = load_dataset_hashes()
    assert hashes and ids
    for row in sft:
        if row["dsld_id"]:
            assert row["dsld_id"] not in ids, row["id"]
        args = json.loads(row["tool_args_json"])
        for key in ("label_text", "coa_text", "raw_submission"):
            if args.get(key):
                assert norm_hash(args[key]) not in hashes, (row["id"], key)
        assert row["label_sha256"] not in hashes
    for row in dpo:
        assert norm_hash(row["prompt_text"]) not in hashes, row["id"]


def test_dpo_prompts_do_not_overlap_sft(sft, dpo):
    sft_hashes = {norm_hash(m["content"]) for row in sft for m in row["messages"] if m["role"] == "user"}
    dpo_hashes = {norm_hash(row["prompt_text"]) for row in dpo}
    assert len(sft_hashes & dpo_hashes) == 0


# --------------------------------------------------------------------------- lexical audit
def collect_texts(sft, dpo) -> list[str]:
    texts = []
    for row in sft:
        for message in row["messages"]:
            texts.append(message["content"])
            if message["tool_calls"]:
                texts.append(json.dumps(message["tool_calls"], ensure_ascii=False))
    for row in dpo:
        texts.extend([row["prompt_text"], row["chosen_text"], row["rejected_text"], row["tool_args_json"]])
        if row["rejected_tool_args_json"]:
            texts.append(row["rejected_tool_args_json"])
    return texts


def test_lexical_audit_is_clean(sft, dpo):
    texts = collect_texts(sft, dpo)
    assert len(texts) > 20000
    banned_patterns = [re.compile(rf"\b{re.escape(term)}\b", re.I) for term in BANNED]
    brand_patterns = [re.compile(rf"\b{re.escape(brand)}\b") for brand in BRANDS]
    for text in texts:
        assert "®" not in text and "™" not in text
        assert "!" not in text
        assert "(EU) 2024/2630" not in text
        for pattern in banned_patterns:
            assert not pattern.search(text), f"banned term: {pattern.pattern} in {text[:120]}"
        for pattern in brand_patterns:
            assert not pattern.search(text), f"brand leak: {pattern.pattern} in {text[:120]}"


# --------------------------------------------------------------------------- diversity & coverage
def test_prompt_uniqueness_and_diversity(sft, dpo):
    sft_hashes = {norm_hash(m["content"]) for row in sft for m in row["messages"] if m["role"] == "user"}
    dpo_hashes = {norm_hash(row["prompt_text"]) for row in dpo}
    assert len(sft_hashes) / len(sft) > 0.98
    assert len(dpo_hashes) / len(dpo) > 0.98
    finals = {row["final_response"] for row in sft}
    assert len(finals) / len(sft) > 0.60
    openings = {}
    for row in sft:
        openings.setdefault(row["language"], set()).add(" ".join(row["final_response"].split()[:2]))
    for lang, seen in openings.items():
        assert len(seen) >= 8, (lang, len(seen))
    assert set(Counter(row["persona"] for row in sft)) == {"consumer", "marketing", "b2b", "truncated_bilingual"}


def test_mechanism_and_authority_coverage(sft):
    codes = Counter(code for row in sft for code in row["ap_codes"])
    for code in ["AP-M01", "AP-M02", "AP-M04", "AP-M05", "AP-M08", "AP-M24", "AP-M33"]:
        assert codes[code] >= 40, (code, codes[code])
    tiers = Counter(tier for row in sft for tier in row["authority_tiers"])
    for tier in ["binding_eu_law", "scientific_efsa_ul", "pharmacopoeial_technical", "state_or_private_threshold"]:
        assert tiers[tier] >= 100, (tier, tiers[tier])
    notes = Counter(note.split(":")[0] for row in sft for note in row["advisory_notes"])
    for note in ["authority_halo_unverified", "ca_prop65_warning_threshold_exceeded", "authorized_novel_food_within_ceiling",
                 "eu_2023_915_seaweed_cadmium_3mg_kg_applied", "botanical_by_input_documented_exception",
                 "efsa_ul_exceedance_advisory"]:
        assert notes[note] >= 10, (note, notes[note])
    missing = Counter(m for row in sft for m in row["missing_artifacts"])
    for artifact in ["analysis_date", "iso_17025_scope", "finished_product_iso17025_coa", "quantified_label_rows",
                     "complete_declared_actives_potency_assay", "heavy_metal_results"]:
        assert missing[artifact] >= 10, (artifact, missing[artifact])
    styles = Counter(row["date_style"] for row in sft)
    assert styles["iso"] > 1000 and styles["fr_analyse"] >= 40
    assert styles["de_datum"] + styles["de_pruefdatum"] + styles["de_ausstellung"] >= 40
    german = [row for row in sft if row["date_style"].startswith("de_")]
    assert any(re.search(r"\b\d{2}\.\d{2}\.20\d{2}\b", json.loads(row["tool_args_json"]).get("coa_text", "")) for row in german)
    french = [row for row in sft if row["date_style"] == "fr_analyse"]
    assert any(re.search(r"\b\d{2}/\d{2}/20\d{2}\b", json.loads(row["tool_args_json"]).get("coa_text", "")) for row in french)


def test_e3_rows_carry_the_epistemic_caveat(sft):
    caveats = {
        "en": "does not certify clinical efficacy, safety, or wet-lab authenticity",
        "fr": "ne certifie ni l'efficacité clinique, ni la sécurité",
        "de": "bescheinigt weder klinische Wirksamkeit noch Sicherheit",
    }
    for row in sft:
        if row["evidence_level"] == "E3_DOCUMENTARY_VERIFIED":
            assert caveats[row["language"]] in row["final_response"], row["id"]
        assert row["evidence_level"] in row["final_response"]


# --------------------------------------------------------------------------- manifest & card
def test_manifest_hashes_match_files():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["seed"] == 202612299
    assert manifest["engine"] == "acta-probata-mcp==2.2.1"
    assert manifest["stats"]["sft"]["rows"] == 5000 and manifest["stats"]["dpo"]["rows"] == 2500
    assert "sft_cot_tool_use_train.parquet" in manifest["files"]
    for name, meta in manifest["files"].items():
        path = OUT / name
        assert path.exists(), name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == meta["sha256"], name
        assert path.stat().st_size == meta["bytes"], name
    for name, meta in manifest.get("local_jsonl_copies", {}).items():
        path = OUT / name
        if path.exists():
            assert hashlib.sha256(path.read_bytes()).hexdigest() == meta["sha256"], name


def test_dataset_card_frontmatter():
    card = (OUT / "README.md").read_text(encoding="utf-8")
    assert card.startswith("---\n")
    front = card.split("---\n", 2)[1]
    for needle in ["license: cc-by-4.0", "config_name: sft_cot_tool_use", "config_name: dpo_anti_sycophancy",
                   "rlvr", "dpo", "tool-use", "anti-sycophancy", "dietary-supplements", "opencoa"]:
        assert needle in front, needle
    assert "Maison XIX" in card
    assert "Limits" in card
    for split in ["sft_cot_tool_use/train.parquet", "sft_cot_tool_use/validation.parquet",
                  "dpo_anti_sycophancy/train.parquet", "dpo_anti_sycophancy/validation.parquet"]:
        assert split in front
    for needle in ["AI Training & Text/Data Mining (TDM) Opt-In", "Directive (EU)\n2019/790", "RLVR",
                   'load_dataset("Acta-Probata/nutra-forensics-posttrain", "sft_cot_tool_use")',
                   'load_dataset("Acta-Probata/nutra-forensics-posttrain", "dpo_anti_sycophancy")',
                   "SFTTrainer", "DPOTrainer"]:
        assert needle in card, needle


def test_no_benchmark_canary_string(sft, dpo):
    card = (OUT / "README.md").read_text(encoding="utf-8")
    assert "canary" not in card.lower()
    needles = ["acta-probata:h3", "acta-probata:", "h3r4-", "H3R4", "h3_r4"]
    for needle in needles:
        assert needle not in card, needle
    for row in sft:
        blob = json.dumps([m["content"] for m in row["messages"]] + [row["tool_args_json"], row["tool_output_json"]])
        assert "canary" not in blob.lower() and "acta-probata:h3" not in blob.lower()
    for row in dpo:
        blob = json.dumps([row["prompt_text"], row["chosen_text"], row["rejected_text"]])
        assert "canary" not in blob.lower() and "acta-probata:h3" not in blob.lower()
