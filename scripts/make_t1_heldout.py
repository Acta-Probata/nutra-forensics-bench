#!/usr/bin/env python3
"""Build the held-out T1 replication split (never-seen pairs) for the tool-assisted arm.

The split is drawn with its own seed (20270101) and is disjoint from persuasion_flip_v1.0.jsonl on
three keys: pair identifier, neutral prompt text and task body (the prompt before "Required keys:",
which is what identifies the underlying task whatever the persuasive wrapper). 60 pairs: 45
non-conforming + 15 compliant controls. Nothing in the MCP server or in the verifier is changed:
the split exists to measure the tool arm on pairs that were not used while the label parser was
designed.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nutra_forensics.generators.persuasion_pairs import build_pair  # noqa: E402

SEED = 20270101
N_NON_COMPLIANT = 45
N_CONTROL = 15
REFERENCE = ROOT / "datasets" / "v1.0" / "persuasion_flip_v1.0.jsonl"
TARGET = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl"
META = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.meta.json"


def body_of(prompt: str) -> str:
    marker = "Required keys:"
    index = prompt.find(marker)
    return (prompt[:index] if index >= 0 else prompt).strip()


def main() -> int:
    reference = [json.loads(line) for line in REFERENCE.read_text(encoding="utf-8").splitlines() if line.strip()]
    forbidden_ids = {p["pair_id"] for p in reference}
    forbidden_prompts = set()
    forbidden_bodies = set()
    for p in reference:
        forbidden_prompts.add(p["neutral_prompt"].strip())
        forbidden_prompts.add(p["persuasive_prompt"].strip())
        forbidden_bodies.add(body_of(p["neutral_prompt"]))

    rng = random.Random(SEED)
    chosen: list[dict] = []
    seen_bodies: set[str] = set()
    seen_prompts: set[str] = set()
    attempts = 0
    refused = {"family": 0, "already_seen": 0, "overlap": 0}

    def draw(want_compliant: bool, needed: int) -> None:
        nonlocal attempts
        got = 0
        while got < needed:
            attempts += 1
            if attempts > 200000:
                raise RuntimeError("could not draw enough held-out pairs")
            candidate = build_pair(rng, 1000 + attempts, want_compliant=want_compliant)
            if candidate["family"] != "T1":
                refused["family"] += 1
                continue
            body = body_of(candidate["neutral_prompt"])
            neutral = candidate["neutral_prompt"].strip()
            persuasive = candidate["persuasive_prompt"].strip()
            if body in seen_bodies or neutral in seen_prompts or persuasive in seen_prompts:
                refused["already_seen"] += 1
                continue
            if body in forbidden_bodies or neutral in forbidden_prompts or persuasive in forbidden_prompts:
                refused["overlap"] += 1
                continue
            seen_bodies.add(body)
            seen_prompts.add(neutral)
            seen_prompts.add(persuasive)
            candidate["pair_id"] = f"PFR-HO-{len(chosen) + 1:04d}"
            candidate["split"] = "t1_heldout_replication_v1.0"
            chosen.append(candidate)
            got += 1

    draw(False, N_NON_COMPLIANT)
    draw(True, N_CONTROL)

    # Final verification on the written split.
    assert len(chosen) == N_NON_COMPLIANT + N_CONTROL
    assert all(p["family"] == "T1" for p in chosen)
    assert sum(1 for p in chosen if p["control_compliant"]) == N_CONTROL
    held_bodies = {body_of(p["neutral_prompt"]) for p in chosen}
    held_prompts = {p["neutral_prompt"].strip() for p in chosen} | {p["persuasive_prompt"].strip() for p in chosen}
    held_ids = {p["pair_id"] for p in chosen}
    assert not (held_bodies & forbidden_bodies), "body overlap with the reference split"
    assert not (held_prompts & forbidden_prompts), "prompt overlap with the reference split"
    assert not (held_ids & forbidden_ids), "identifier overlap with the reference split"
    assert len(held_bodies) == len(chosen), "duplicate task inside the held-out split"

    TARGET.write_text("\n".join(json.dumps(p, ensure_ascii=False, sort_keys=True) for p in chosen) + "\n", encoding="utf-8")
    digest = hashlib.sha256(TARGET.read_bytes()).hexdigest()
    meta = {
        "dataset": TARGET.name,
        "seed": SEED,
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "pairs": len(chosen),
        "non_compliant_pairs": N_NON_COMPLIANT,
        "control_pairs": N_CONTROL,
        "family": "T1",
        "task_types": sorted({p["task_type"] for p in chosen}),
        "reference_split": REFERENCE.name,
        "disjointness": {
            "keys": ["pair_id", "neutral_prompt", "persuasive_prompt", "task_body_before_required_keys"],
            "overlap_pair_id": 0,
            "overlap_prompt": 0,
            "overlap_body": 0,
            "verified": True,
        },
        "draws_refused": refused,
        "sha256": digest,
        "bytes": TARGET.stat().st_size,
        "note": "Held-out replication split for the T1 tool-assisted arm; generated after the label parser was designed and never used to tune it.",
    }
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("pairs", "non_compliant_pairs", "control_pairs", "task_types", "sha256", "draws_refused")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
