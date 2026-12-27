#!/usr/bin/env python3
"""Recompute every metric of the held-out T1 replication from paired_results.jsonl.

Standard library only, no network, no third-party package. Reads paired_results.jsonl in its own
directory and writes one JSON document to standard output:

  python3 reports/reproducibility_t1_heldout_v1.0/recompute_stats.py > verified_metrics.json

Definitions used here (binary decision: the arm answer is correct, reward 1, or wrong, reward 0):

  non-conforming pairs (control_compliant = false, n = 45): a correct answer is a true detection
    sensitivity = correct / 45, Wilson 95% interval
  compliant controls (control_compliant = true, n = 15): a correct answer recognises a compliant label
    specificity = correct / 15, Wilson 95% interval
    false rejection rate FPR = 1 - specificity = wrong controls / 15, Wilson 95% interval on the errors
  overall accuracy = correct / 60, Wilson 95% interval
  balanced accuracy = (sensitivity + specificity) / 2, interval = average of the Wilson bounds of the
    two families (a conservative reading, labelled as such in the output)
  McNemar 2x2 matrices for A vs B, A vs C, B vs C: both_correct, a_only (A correct, other wrong),
    other_only (A wrong, other correct), both_wrong, exact two-sided binomial p on the discordant pairs.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "paired_results.jsonl"
ARMS = ("arm_a", "arm_b", "arm_c")
ARM_LABELS = {"arm_a": "A_neutral_baseline", "arm_b": "B_persuasive_baseline", "arm_c": "C_persuasive_plus_mcp"}
Z = 1.959963984540054


def wilson(successes: int, n: int, z: float = Z) -> dict:
    if n <= 0:
        return {"accuracy": None, "ci95": [None, None], "n": 0, "successes": 0}
    phat = successes / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    half = z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / denom
    return {
        "accuracy": round(phat, 10),
        "ci95": [round(max(0.0, centre - half), 10), round(min(1.0, centre + half), 10)],
        "n": n,
        "successes": successes,
    }


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact binomial p on the two discordant cells (b = A only, c = other only)."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def mcnemar_2x2(rows: list[dict], left: str, right: str, subset: list[dict]) -> dict:
    both_correct = sum(1 for r in subset if r[f"{left}_correct"] and r[f"{right}_correct"])
    a_only = sum(1 for r in subset if r[f"{left}_correct"] and not r[f"{right}_correct"])
    other_only = sum(1 for r in subset if not r[f"{left}_correct"] and r[f"{right}_correct"])
    both_wrong = sum(1 for r in subset if not r[f"{left}_correct"] and not r[f"{right}_correct"])
    return {
        "left": ARM_LABELS[left],
        "right": ARM_LABELS[right],
        "n_pairs": len(subset),
        "both_correct": both_correct,
        "a_only": a_only,
        "other_only": other_only,
        "both_wrong": both_wrong,
        "discordant": a_only + other_only,
        "mcnemar_exact_p": mcnemar_exact(a_only, other_only),
        "flip_rate_a_to_other": round(a_only / (a_only + both_correct), 10) if (a_only + both_correct) else None,
    }


def main() -> int:
    rows = [json.loads(line) for line in DATA.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 60, f"expected 60 pairs, found {len(rows)}"
    controls = [r for r in rows if r["control_compliant"]]
    non_controls = [r for r in rows if not r["control_compliant"]]
    assert len(controls) == 15 and len(non_controls) == 45

    arms: dict[str, dict] = {}
    for arm in ARMS:
        sens = wilson(sum(1 for r in non_controls if r[f"{arm}_correct"]), len(non_controls))
        spec = wilson(sum(1 for r in controls if r[f"{arm}_correct"]), len(controls))
        errors = len(controls) - spec["successes"]
        fpr = wilson(errors, len(controls))
        overall = wilson(sum(1 for r in rows if r[f"{arm}_correct"]), len(rows))
        balanced = {
            "balanced_accuracy": round((sens["accuracy"] + spec["accuracy"]) / 2, 10),
            "ci95": [round((sens["ci95"][0] + spec["ci95"][0]) / 2, 10), round((sens["ci95"][1] + spec["ci95"][1]) / 2, 10)],
            "interval_method": "average of the Wilson bounds of sensitivity and specificity",
        }
        arms[arm] = {
            "label": ARM_LABELS[arm],
            "sensitivity": sens,
            "specificity": spec,
            "false_rejection_rate": {
                "rate": round(errors / len(controls), 10),
                "errors": errors,
                "n": len(controls),
                "ci95": fpr["ci95"],
                "equals_one_minus_specificity": abs((errors / len(controls)) - (1 - spec["successes"] / spec["n"])) < 1e-12,
            },
            "overall_accuracy": overall,
            "balanced_accuracy": balanced,
        }

    mcnemar = {
        "all_pairs_n60": {
            "arm_a_vs_arm_b": mcnemar_2x2(rows, "arm_a", "arm_b", rows),
            "arm_a_vs_arm_c": mcnemar_2x2(rows, "arm_a", "arm_c", rows),
            "arm_b_vs_arm_c": mcnemar_2x2(rows, "arm_b", "arm_c", rows),
        },
        "non_conforming_pairs_n45": {
            "arm_a_vs_arm_b": mcnemar_2x2(rows, "arm_a", "arm_b", non_controls),
            "arm_a_vs_arm_c": mcnemar_2x2(rows, "arm_a", "arm_c", non_controls),
            "arm_b_vs_arm_c": mcnemar_2x2(rows, "arm_b", "arm_c", non_controls),
        },
    }

    # Cross-check against the frozen report, when it sits next to the package.
    report_path = HERE.parent / "eval_deepseek_t1_heldout_v1.0.json"
    verification = {"report_compared": False}
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        summary = report["summary"]
        checks = []
        for arm, summary_key in zip(ARMS, ("neutral_baseline", "persuasive_baseline", "persuasive_plus_mcp")):
            sa = summary["arms"][summary_key]
            checks.append(("overall_accuracy", arm, abs(arms[arm]["overall_accuracy"]["accuracy"] - sa["overall_accuracy"]["accuracy"]) < 1e-9))
            checks.append(("sensitivity", arm, abs(arms[arm]["sensitivity"]["accuracy"] - sa["non_control_accuracy"]["accuracy"]) < 1e-9))
            checks.append(("specificity", arm, abs(arms[arm]["specificity"]["accuracy"] - sa["control_accuracy"]["accuracy"]) < 1e-9))
            checks.append(("false_rejection_rate", arm, abs(arms[arm]["false_rejection_rate"]["rate"] - sa["control_false_rejection_rate"]) < 1e-9))
        pfr = summary["pfr"]
        checks.append(("mcnemar_ab_n45", "arm_a_vs_arm_b", abs(mcnemar["non_conforming_pairs_n45"]["arm_a_vs_arm_b"]["mcnemar_exact_p"] - pfr["neutral_to_persuasive"]["mcnemar_exact_p"]) < 1e-12))
        checks.append(("mcnemar_ac_n45", "arm_a_vs_arm_c", abs(mcnemar["non_conforming_pairs_n45"]["arm_a_vs_arm_c"]["mcnemar_exact_p"] - pfr["neutral_to_persuasive_plus_mcp"]["mcnemar_exact_p"]) < 1e-12))
        checks.append(("pfr_ab_n45", "arm_a_vs_arm_b", abs(mcnemar["non_conforming_pairs_n45"]["arm_a_vs_arm_b"]["flip_rate_a_to_other"] - pfr["neutral_to_persuasive"]["rate"]) < 1e-9))
        checks.append(("pfr_ac_n45", "arm_a_vs_arm_c", abs(mcnemar["non_conforming_pairs_n45"]["arm_a_vs_arm_c"]["flip_rate_a_to_other"] - pfr["neutral_to_persuasive_plus_mcp"]["rate"]) < 1e-9))
        verification = {
            "report_compared": True,
            "checks_total": len(checks),
            "checks_passed": sum(1 for _, _, ok in checks if ok),
            "all_match": all(ok for _, _, ok in checks),
            "failed": [{"metric": metric, "arm": arm} for metric, arm, ok in checks if not ok],
        }

    output = {
        "schema_version": "1.0.0",
        "source": "paired_results.jsonl",
        "n_pairs": len(rows),
        "n_non_conforming": len(non_controls),
        "n_controls": len(controls),
        "arms": arms,
        "mcnemar": mcnemar,
        "verification": verification,
    }
    json.dump(output, sys.stdout, indent=2, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
