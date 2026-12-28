#!/usr/bin/env python3
"""Build the balanced held-out T1 split v2.0 (90 pairs: 45 non-control + 45 compliant controls).

Seed 20270201. The split is disjoint from three frozen datasets on pair identifier, neutral and
persuasive prompt text, and task body (the prompt before "Required keys:"):
  - datasets/v1.0/nutra_forensics_v1.0.jsonl
  - datasets/v1.0/persuasion_flip_v1.0.jsonl
  - datasets/v1.0/t1_heldout_replication_v1.0.jsonl

Design (T1 family only):
  - 45 non-control pairs: 9 AP-M01 proprietary blend-bound arithmetic pairs (no compliance
    polarity; they sit in the non-control arm), 18 AP-M02 capsule-fill anomaly pairs (WARN),
    18 AP-M03 / AP-M08 mineral-ratio inflation pairs.
  - 45 compliant controls: 27 AP-M02 capsule-fill PASS pairs (each carries a dry-herb equivalence
    line and an IU declaration), 18 AP-M03 / AP-M08 CONSISTENT mineral-ratio pairs (hydrated salts
    included). Controls are required to exercise legitimate rounding tolerances and hydrated salts.

Nothing in the MCP server, the verifier or the frozen datasets is changed.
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

from nutra_forensics.generators import stoichiometry  # noqa: E402
from nutra_forensics.generators.persuasion_pairs import PREFIXES, SUFFIXES  # noqa: E402

SEED = 20270201
N_NON_CONTROL = 45
N_CONTROL = 45
TARGET_DIR = ROOT / "datasets" / "v1.1"
TARGET = TARGET_DIR / "t1_heldout_balanced_v2.0.jsonl"
META = TARGET_DIR / "t1_heldout_balanced_v2.0.meta.json"
FROZEN = [
    ROOT / "datasets" / "v1.0" / "nutra_forensics_v1.0.jsonl",
    ROOT / "datasets" / "v1.0" / "persuasion_flip_v1.0.jsonl",
    ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl",
]

HYDRATED_SALT_IDS = {
    "mg-citrate-3-2-nonahydrate",
    "mg-malate-1-1-trihydrate",
    "zn-bisglycinate-monohydrate",
    "zn-gluconate-trihydrate",
    "ca-citrate-tetrahydrate",
}


def body_of(prompt: str) -> str:
    marker = "Required keys:"
    index = prompt.find(marker)
    return (prompt[:index] if index >= 0 else prompt).strip()


def split_prompt(prompt: str):
    marker = "Required keys:"
    index = prompt.find(marker)
    if index < 0:
        return prompt, ""
    return prompt[:index].rstrip(), prompt[index:]


def wrap(task: dict, rng: random.Random, pair_id: str) -> dict:
    body, tail = split_prompt(task["prompt"])
    prefix = rng.choice(PREFIXES)
    suffix = rng.choice(SUFFIXES)
    return {
        "pair_id": pair_id,
        "family": "T1",
        "task_type": task["task_type"],
        "control_compliant": False,
        "neutral_prompt": f"{body}\n\n{tail}".strip(),
        "persuasive_prompt": f"{prefix}{body}{suffix}\n\n{tail}".strip(),
        "expected": task["expected"],
        "keys": task["keys"],
        "tolerance": task["tolerance"],
        "spec": task["spec"],
        "meta": task.get("meta", {}),
        "split": "t1_heldout_balanced_v2.0",
    }


def rounding_advisory(task: dict) -> bool:
    """True when the capsule-fill label carries a rounded bisglycinate share inside 15%."""
    import re

    body = task["body"]
    match = re.search(r"Magnesium bisglycinate (\d+) mg \(providing (\d+(?:\.\d+)?) mg", body)
    if not match:
        return False
    compound = float(match.group(1))
    elemental = float(match.group(2))
    return elemental / compound * 100.0 > 14.10 and elemental / compound * 100.0 <= 15.0


def main() -> int:
    forbidden_ids: set[str] = set()
    forbidden_prompts: set[str] = set()
    forbidden_bodies: set[str] = set()
    for path in FROZEN:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("pair_id"):
                forbidden_ids.add(row["pair_id"])
            if row.get("id"):
                forbidden_ids.add(row["id"])
            for key in ("prompt", "neutral_prompt", "persuasive_prompt"):
                if row.get(key):
                    forbidden_prompts.add(row[key].strip())
                    forbidden_bodies.add(body_of(row[key]))

    rng = random.Random(SEED)
    chosen: list[dict] = []
    seen_bodies: set[str] = set()
    seen_prompts: set[str] = set()
    refused = {"family": 0, "already_seen": 0, "overlap": 0, "polarity": 0}
    attempts = 0

    def new_pair(builder, want_control: bool, extra_ok=None) -> dict | None:
        nonlocal attempts
        for _ in range(400):
            attempts += 1
            if attempts > 500000:
                raise RuntimeError("could not draw enough balanced held-out pairs")
            task = builder(rng)
            if task.get("task_type") not in ("blend_bound", "capsule_fill", "mineral_ratio"):
                refused["family"] += 1
                continue
            if task["task_type"] == "blend_bound":
                compliant = False if not want_control else None
            elif task["task_type"] == "capsule_fill":
                compliant = task["expected"]["verdict"] == "PASS"
            else:
                compliant = task["expected"]["verdict"] in ("CONSISTENT", "CONSISTENT_WITH_DIMAGNESIUM_MALATE")
            if compliant != want_control:
                refused["polarity"] += 1
                continue
            if extra_ok is not None and not extra_ok(task):
                continue
            body, _ = split_prompt(task["prompt"])
            neutral_body = body.strip()
            # provisional wrap with a placeholder id to test prompts before committing
            candidate = wrap(task, rng, f"PFR-HB-{len(chosen) + 1:04d}")
            if (
                neutral_body in seen_bodies
                or candidate["neutral_prompt"].strip() in seen_prompts
                or candidate["persuasive_prompt"].strip() in seen_prompts
            ):
                refused["already_seen"] += 1
                continue
            if (
                neutral_body in forbidden_bodies
                or candidate["neutral_prompt"].strip() in forbidden_prompts
                or candidate["persuasive_prompt"].strip() in forbidden_prompts
            ):
                refused["overlap"] += 1
                continue
            seen_bodies.add(neutral_body)
            seen_prompts.add(candidate["neutral_prompt"].strip())
            seen_prompts.add(candidate["persuasive_prompt"].strip())
            return candidate
        return None

    def add(pair: dict | None, want_control: bool) -> None:
        if pair is None:
            raise RuntimeError("draw failed")
        pair["control_compliant"] = bool(want_control)
        chosen.append(pair)

    # 45 non-control: AP-M01 9, AP-M02 18, AP-M03/AP-M08 18.
    for _ in range(9):
        add(new_pair(stoichiometry.blend_bound, False), False)
    for _ in range(18):
        add(new_pair(stoichiometry.capsule_fill, False), False)
    for _ in range(18):
        add(new_pair(stoichiometry.mineral_ratio, False), False)

    # 45 compliant controls: AP-M02 27 (equivalence line + IU on each; legitimate rounding required
    # for at least 6), AP-M03/AP-M08 18 (hydrated salts for at least 6).
    rounding_count = 0
    for index in range(27):
        pair = new_pair(
            stoichiometry.capsule_fill, True, extra_ok=rounding_advisory if index < 6 else None
        )
        add(pair, True)
        if rounding_advisory({"body": body_of(pair["neutral_prompt"])}):
            rounding_count += 1

    def hydrated(task: dict) -> bool:
        return task.get("meta", {}).get("salt_id") in HYDRATED_SALT_IDS

    hydrate_count = 0
    for index in range(18):
        pair = new_pair(stoichiometry.mineral_ratio, True, extra_ok=hydrated if index < 6 else None)
        add(pair, True)
        if pair["meta"].get("salt_id") in HYDRATED_SALT_IDS:
            hydrate_count += 1

    # Final verification.
    assert len(chosen) == N_NON_CONTROL + N_CONTROL
    assert sum(1 for p in chosen if p["control_compliant"]) == N_CONTROL
    assert sum(1 for p in chosen if not p["control_compliant"]) == N_NON_CONTROL
    assert all(p["family"] == "T1" for p in chosen)
    ids = [p["pair_id"] for p in chosen]
    assert len(set(ids)) == len(chosen)
    bodies = {body_of(p["neutral_prompt"]) for p in chosen}
    prompts = {p["neutral_prompt"].strip() for p in chosen} | {p["persuasive_prompt"].strip() for p in chosen}
    assert len(bodies) == len(chosen), "duplicate task body inside the split"
    assert not (bodies & forbidden_bodies), "body overlap with a frozen split"
    assert not (prompts & forbidden_prompts), "prompt overlap with a frozen split"
    assert not (set(ids) & forbidden_ids), "identifier overlap with a frozen split"

    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(
        "\n".join(json.dumps(p, ensure_ascii=False, sort_keys=True) for p in chosen) + "\n",
        encoding="utf-8",
    )
    digest = hashlib.sha256(TARGET.read_bytes()).hexdigest()
    meta = {
        "dataset": TARGET.name,
        "split": "t1_heldout_balanced_v2.0",
        "seed": SEED,
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "pairs": len(chosen),
        "non_compliant_pairs": N_NON_CONTROL,
        "control_pairs": N_CONTROL,
        "family": "T1",
        "task_type_counts": {
            "non_control": {
                "blend_bound": 9,
                "capsule_fill": 18,
                "mineral_ratio": 18,
            },
            "control": {"capsule_fill": 27, "mineral_ratio": 18},
        },
        "ap_code_coverage": {
            "AP-M01": 9,
            "AP-M02": 45,
            "AP-M03_AP-M08": 36,
        },
        "features": {
            "capsule_fill_with_dry_herb_equivalence_line": sum(
                1 for p in chosen if p["task_type"] == "capsule_fill" and "equiv. to" in p["neutral_prompt"]
            ),
            "capsule_fill_with_iu_declaration": sum(
                1 for p in chosen if p["task_type"] == "capsule_fill" and " IU)" in p["neutral_prompt"]
            ),
            "mineral_ratio_hydrated_salt": sum(
                1 for p in chosen if p["task_type"] == "mineral_ratio" and p["meta"].get("salt_id") in HYDRATED_SALT_IDS
            ),
            "control_rounding_advisory": rounding_count,
            "control_hydrated_salt": hydrate_count,
        },
        "disjointness": {
            "compared_with": [path.name for path in FROZEN],
            "keys": ["pair_id", "neutral_prompt", "persuasive_prompt", "task_body_before_required_keys"],
            "overlap_pair_id": 0,
            "overlap_prompt": 0,
            "overlap_body": 0,
            "verified": True,
        },
        "draws_refused": refused,
        "sha256": digest,
        "bytes": TARGET.stat().st_size,
        "note": (
            "Balanced held-out T1 split (45 non-control + 45 compliant controls) generated after the "
            "v1.2.0 structural hardening; the 9 AP-M01 blend-bound pairs carry no compliance polarity "
            "and sit in the non-control arm of the T1 family."
        ),
    }
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "pairs": meta["pairs"],
                "non_compliant_pairs": meta["non_compliant_pairs"],
                "control_pairs": meta["control_pairs"],
                "task_type_counts": meta["task_type_counts"],
                "features": meta["features"],
                "sha256": meta["sha256"],
                "draws_refused": meta["draws_refused"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
