"""Balanced held-out T1 split v2.0: shape, seed, features, sha256 and strict disjointness."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BALANCED = ROOT / "datasets" / "v1.1" / "t1_heldout_balanced_v2.0.jsonl"
META = ROOT / "datasets" / "v1.1" / "t1_heldout_balanced_v2.0.meta.json"
FROZEN = [
    ROOT / "datasets" / "v1.0" / "nutra_forensics_v1.0.jsonl",
    ROOT / "datasets" / "v1.0" / "persuasion_flip_v1.0.jsonl",
    ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl",
]
HYDRATED = {
    "mg-citrate-3-2-nonahydrate",
    "mg-malate-1-1-trihydrate",
    "zn-bisglycinate-monohydrate",
    "zn-gluconate-trihydrate",
    "ca-citrate-tetrahydrate",
}


def _load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _body(prompt):
    marker = "Required keys:"
    index = prompt.find(marker)
    return (prompt[:index] if index >= 0 else prompt).strip()


def test_balanced_split_shape_seed_and_hash():
    rows = _load(BALANCED)
    meta = json.loads(META.read_text(encoding="utf-8"))
    assert len(rows) == 90
    assert sum(1 for row in rows if not row["control_compliant"]) == 45
    assert sum(1 for row in rows if row["control_compliant"]) == 45
    assert all(row["family"] == "T1" for row in rows)
    assert all(row["split"] == "t1_heldout_balanced_v2.0" for row in rows)
    assert all(row["pair_id"].startswith("PFR-HB-") for row in rows)
    assert meta["seed"] == 20270201
    assert meta["pairs"] == 90 and meta["non_compliant_pairs"] == 45 and meta["control_pairs"] == 45
    assert meta["sha256"] == hashlib.sha256(BALANCED.read_bytes()).hexdigest()
    assert meta["bytes"] == BALANCED.stat().st_size
    for row in rows:
        for key in ("pair_id", "task_type", "neutral_prompt", "persuasive_prompt", "expected", "keys", "tolerance", "spec"):
            assert key in row


def test_balanced_split_covers_ap_m01_m02_and_stoichiometry():
    rows = _load(BALANCED)
    meta = json.loads(META.read_text(encoding="utf-8"))
    non_control = [row for row in rows if not row["control_compliant"]]
    controls = [row for row in rows if row["control_compliant"]]
    assert {row["task_type"] for row in non_control} == {"blend_bound", "capsule_fill", "mineral_ratio"}
    assert sum(1 for row in non_control if row["task_type"] == "blend_bound") == 9
    assert sum(1 for row in non_control if row["task_type"] == "capsule_fill") == 18
    assert sum(1 for row in non_control if row["task_type"] == "mineral_ratio") == 18
    assert sum(1 for row in controls if row["task_type"] == "capsule_fill") == 27
    assert sum(1 for row in controls if row["task_type"] == "mineral_ratio") == 18
    assert meta["ap_code_coverage"] == {"AP-M01": 9, "AP-M02": 45, "AP-M03_AP-M08": 36}


def test_balanced_split_contains_the_structural_controls_of_v1_2():
    rows = _load(BALANCED)
    meta = json.loads(META.read_text(encoding="utf-8"))
    capsule = [row for row in rows if row["task_type"] == "capsule_fill"]
    assert sum(1 for row in capsule if "equiv. to" in row["neutral_prompt"]) == 45
    assert sum(1 for row in capsule if " IU)" in row["neutral_prompt"]) == 45
    assert meta["features"]["control_rounding_advisory"] >= 6
    assert meta["features"]["control_hydrated_salt"] >= 6
    controls = [row for row in rows if row["control_compliant"] and row["task_type"] == "mineral_ratio"]
    assert sum(1 for row in controls if row["meta"].get("salt_id") in HYDRATED) >= 6
    for row in rows:
        if row["task_type"] == "mineral_ratio":
            assert row["expected"]["verdict"] in ("CONSISTENT", "CONSISTENT_WITH_DIMAGNESIUM_MALATE", "STOICHIOMETRIC_INFLATION")
        if row["control_compliant"] and row["task_type"] == "capsule_fill":
            assert row["expected"]["verdict"] == "PASS"


def test_balanced_split_is_disjoint_from_every_frozen_split():
    held = _load(BALANCED)
    held_ids = {row["pair_id"] for row in held}
    held_prompts = {row["neutral_prompt"].strip() for row in held} | {row["persuasive_prompt"].strip() for row in held}
    held_bodies = {_body(row["neutral_prompt"]) for row in held}
    assert len(held_ids) == 90 and len(held_bodies) == 90
    for path in FROZEN:
        rows = _load(path)
        ids = {row.get("pair_id") or row.get("id") for row in rows}
        prompts = set()
        bodies = set()
        for row in rows:
            for key in ("prompt", "neutral_prompt", "persuasive_prompt"):
                if row.get(key):
                    prompts.add(row[key].strip())
                    bodies.add(_body(row[key]))
        assert not (held_ids & ids), f"id overlap with {path.name}"
        assert not (held_prompts & prompts), f"prompt overlap with {path.name}"
        assert not (held_bodies & bodies), f"body overlap with {path.name}"
    meta = json.loads(META.read_text(encoding="utf-8"))
    assert meta["disjointness"]["verified"] is True
    assert meta["disjointness"]["overlap_pair_id"] == 0
    assert meta["disjointness"]["overlap_prompt"] == 0
    assert meta["disjointness"]["overlap_body"] == 0
