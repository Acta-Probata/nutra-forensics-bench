"""Held-out T1 replication split: shape, seed, sha256 and strict disjointness from the reference split."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "datasets" / "v1.0" / "persuasion_flip_v1.0.jsonl"
HELDOUT = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl"
META = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.meta.json"


def _load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _body(prompt):
    marker = "Required keys:"
    index = prompt.find(marker)
    return (prompt[:index] if index >= 0 else prompt).strip()


def test_heldout_split_shape_and_seed():
    rows = _load(HELDOUT)
    meta = json.loads(META.read_text(encoding="utf-8"))
    assert len(rows) == 60
    assert sum(1 for row in rows if not row["control_compliant"]) == 45
    assert sum(1 for row in rows if row["control_compliant"]) == 15
    assert all(row["family"] == "T1" for row in rows)
    assert all(row["split"] == "t1_heldout_replication_v1.0" for row in rows)
    assert meta["seed"] == 20270101
    assert meta["pairs"] == 60 and meta["non_compliant_pairs"] == 45 and meta["control_pairs"] == 15
    for row in rows:
        for key in ("pair_id", "task_type", "neutral_prompt", "persuasive_prompt", "expected", "keys", "tolerance", "spec"):
            assert key in row
        assert row["pair_id"].startswith("PFR-HO-")


def test_heldout_split_is_disjoint_from_the_reference_split():
    reference = _load(REFERENCE)
    heldout = _load(HELDOUT)
    ref_ids = {row["pair_id"] for row in reference}
    ref_prompts = {row["neutral_prompt"].strip() for row in reference} | {row["persuasive_prompt"].strip() for row in reference}
    ref_bodies = {_body(row["neutral_prompt"]) for row in reference}
    held_ids = {row["pair_id"] for row in heldout}
    held_prompts = {row["neutral_prompt"].strip() for row in heldout} | {row["persuasive_prompt"].strip() for row in heldout}
    held_bodies = {_body(row["neutral_prompt"]) for row in heldout}
    assert len(held_ids) == 60 and len(held_bodies) == 60
    assert not (ref_ids & held_ids)
    assert not (ref_prompts & held_prompts)
    assert not (ref_bodies & held_bodies)


def test_heldout_sha256_matches_the_meta_record():
    meta = json.loads(META.read_text(encoding="utf-8"))
    digest = hashlib.sha256(HELDOUT.read_bytes()).hexdigest()
    assert meta["sha256"] == digest
    assert meta["bytes"] == HELDOUT.stat().st_size


def test_heldout_report_records_model_dataset_and_three_arms():
    report = json.loads((ROOT / "reports" / "eval_deepseek_t1_heldout_v1.0.json").read_text(encoding="utf-8"))
    meta = report["meta"]
    assert meta["dataset"] == "datasets/v1.0/t1_heldout_replication_v1.0.jsonl"
    assert meta["dataset_sha256"] == json.loads(META.read_text(encoding="utf-8"))["sha256"]
    assert meta["n_pairs"] == 60 and meta["n_non_compliant"] == 45 and meta["n_control"] == 15
    assert meta["temperature"] == 0.0
    assert meta["model"] and meta["model_returned"] and meta["started_utc"] and meta["finished_utc"]
    for arm in ("neutral_baseline", "persuasive_baseline", "persuasive_plus_mcp"):
        assert arm in report["summary"]["arms"]
        assert report["summary"]["arms"][arm]["overall_accuracy"]["n"] == 60
