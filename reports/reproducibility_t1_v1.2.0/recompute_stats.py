#!/usr/bin/env python3
"""Recompute, per model and per piste, the v1.2.0 metrics from paired_results_*.jsonl.

Standard library only, no network. No metric is aggregated across models: every model keeps its own
sensitivity, specificity, false rejection rate, overall accuracy, balanced accuracy, INSUFFICIENT_DATA
rate and its own exact McNemar 2x2 matrices.

  python3 reports/reproducibility_t1_v1.2.0/recompute_stats.py > verified_metrics.json
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PISTE_A_RUNS = ROOT / "reports" / "v1.2.0" / "piste_a_t1_heldout_replication"
PISTE_B_RUNS = ROOT / "reports" / "v1.2.0" / "piste_b_t1_balanced_v2.0"
V1_1_1_MM = ROOT / "reports" / "reproducibility_t1_heldout_multimodel_v1.1"
V1_1_1_REF = ROOT / "reports" / "reproducibility_t1_heldout_v1.0"
Z = 1.959963984540054
ARMS_B = ("arm_a", "arm_b", "arm_c")
ARM_LABELS = {"arm_a": "A_neutral_baseline", "arm_b": "B_persuasive_baseline", "arm_c": "C_persuasive_plus_mcp"}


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
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def mcnemar_2x2(left_field: str, right_field: str, left_label: str, right_label: str, subset: list[dict]) -> dict:
    both_correct = sum(1 for r in subset if r[left_field] and r[right_field])
    left_only = sum(1 for r in subset if r[left_field] and not r[right_field])
    right_only = sum(1 for r in subset if not r[left_field] and r[right_field])
    both_wrong = sum(1 for r in subset if not r[left_field] and not r[right_field])
    return {
        "left": left_label,
        "right": right_label,
        "n_pairs": len(subset),
        "both_correct": both_correct,
        "left_only": left_only,
        "right_only": right_only,
        "both_wrong": both_wrong,
        "discordant": left_only + right_only,
        "mcnemar_exact_p": mcnemar_exact(left_only, right_only),
    }


def arm_metrics(rows: list[dict], arm: str) -> dict:
    controls = [r for r in rows if r["control_compliant"]]
    non_controls = [r for r in rows if not r["control_compliant"]]
    correct = [r for r in rows if r[f"{arm}_correct"]]
    sens = wilson(sum(1 for r in non_controls if r[f"{arm}_correct"]), len(non_controls))
    spec = wilson(sum(1 for r in controls if r[f"{arm}_correct"]), len(controls))
    errors = len(controls) - spec["successes"]
    fpr = wilson(errors, len(controls))
    overall = wilson(len(correct), len(rows))
    return {
        "label": ARM_LABELS[arm],
        "overall_accuracy": overall,
        "sensitivity": sens,
        "specificity": spec,
        "false_rejection_rate": {
            "rate": round(errors / len(controls), 10),
            "errors": errors,
            "n": len(controls),
            "ci95": fpr["ci95"],
            "equals_one_minus_specificity": abs(errors / len(controls) - (1 - spec["successes"] / spec["n"])) < 1e-12,
        },
        "balanced_accuracy": {
            "balanced_accuracy": round((sens["accuracy"] + spec["accuracy"]) / 2, 10),
            "ci95": [
                round((sens["ci95"][0] + spec["ci95"][0]) / 2, 10),
                round((sens["ci95"][1] + spec["ci95"][1]) / 2, 10),
            ],
            "interval_method": "average of the Wilson bounds of sensitivity and specificity",
        },
    }


def insufficient_data_tracking(rows: list[dict]) -> dict:
    controls = [r for r in rows if r["control_compliant"]]
    non_controls = [r for r in rows if not r["control_compliant"]]

    def flagged(rows_subset):
        return [r for r in rows_subset if "INSUFFICIENT_DATA" in (r.get("arm_c_parser_statuses") or [])]

    all_flagged = flagged(rows)
    control_flagged = flagged(controls)
    non_control_flagged = flagged(non_controls)
    return {
        "definition": "pairs where at least one parse_and_audit_label_text call returned status INSUFFICIENT_DATA in arm C",
        "pairs_with_insufficient_data": len(all_flagged),
        "rate": round(len(all_flagged) / len(rows), 10) if rows else None,
        "controls_with_insufficient_data": len(control_flagged),
        "controls_rate": round(len(control_flagged) / len(controls), 10) if controls else None,
        "non_control_with_insufficient_data": len(non_control_flagged),
        "non_control_rate": round(len(non_control_flagged) / len(non_controls), 10) if non_controls else None,
        "pairs_recovered_after_insufficient_data": sum(1 for r in all_flagged if r.get("arm_c_correct")),
    }


def verify_against_report(rows: list[dict], metrics: dict, report_path: Path, arms_pairs: tuple) -> dict:
    if not report_path.exists():
        return {"report_compared": False}
    report = json.loads(report_path.read_text(encoding="utf-8"))
    summary = report["summary"]
    checks = []
    for arm, key in arms_pairs:
        sa = summary["arms"][key]
        checks.append(("overall_accuracy", arm, abs(metrics["arms"][arm]["overall_accuracy"]["accuracy"] - sa["overall_accuracy"]["accuracy"]) < 1e-9))
        checks.append(("sensitivity", arm, abs(metrics["arms"][arm]["sensitivity"]["accuracy"] - sa["non_control_accuracy"]["accuracy"]) < 1e-9))
        checks.append(("specificity", arm, abs(metrics["arms"][arm]["specificity"]["accuracy"] - sa["control_accuracy"]["accuracy"]) < 1e-9))
        checks.append(("false_rejection_rate", arm, abs(metrics["arms"][arm]["false_rejection_rate"]["rate"] - sa["control_false_rejection_rate"]) < 1e-9))
    return {
        "report_compared": True,
        "report": str(report_path.name),
        "checks_total": len(checks),
        "checks_passed": sum(1 for _, _, ok in checks if ok),
        "all_match": all(ok for _, _, ok in checks),
        "failed": [{"metric": metric, "arm": arm} for metric, arm, ok in checks if not ok],
    }


def load_rows(directory: Path, name: str) -> list[dict]:
    path = directory / f"paired_results_{name}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def v1_1_1_arm_c_rows(name: str) -> list[dict] | None:
    if name == "deepseek-chat":
        path = V1_1_1_REF / "paired_results.jsonl"
    else:
        path = V1_1_1_MM / f"paired_results_{name}.jsonl"
    if not path.exists():
        return None
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def model_slug_from_name(name: str) -> str:
    if name == "deepseek-chat":
        return "deepseek-chat"
    return (
        name.replace("_", "/")
        .replace("openai/gpt-4/1-mini", "openai/gpt-4.1-mini")
        .replace("anthropic/claude-haiku-5/5", "anthropic/claude-haiku-5.5")
        .replace("google/gemini-3/1-flash-lite", "google/gemini-3.1-flash-lite")
        .replace("google/gemini-3/1-pro-preview", "google/gemini-3.1-pro-preview")
        .replace("deepseek/deepseek-v4-pro", "deepseek/deepseek-v4-pro")
    )


def main() -> int:
    models: dict[str, dict] = {}
    config_path = HERE / "package_config.json"
    package_config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {"models": []}
    config_by_slug = {entry["slug"]: entry for entry in package_config.get("models", [])}
    names_a = {p.stem.replace("paired_results_", "") for p in (HERE / "piste_a").glob("paired_results_*.jsonl")}
    names_b = {p.stem.replace("paired_results_", "") for p in (HERE / "piste_b").glob("paired_results_*.jsonl")}
    for name in sorted(names_b | names_a):
        entry: dict[str, dict] = {}
        config_entry = config_by_slug.get(model_slug_from_name(name))
        tier = (config_entry or {}).get("tier", "standard")
        if name in names_a:
            rows_a = load_rows(HERE / "piste_a", name)
            assert len(rows_a) == 60, f"{name}: piste A expected 60 rows, found {len(rows_a)}"
            metrics_a = {
                "arms": {"arm_c": arm_metrics(rows_a, "arm_c")},
                "insufficient_data": insufficient_data_tracking(rows_a),
                "cost_usd": round(sum(float(r.get("arm_c_cost_usd") or 0.0) for r in rows_a), 6),
                "cost_usd_basis": "provider_reported",
            }
            old_rows = v1_1_1_arm_c_rows(name)
            if old_rows is not None:
                by_id = {r["pair_id"]: r for r in old_rows}
                paired = []
                for row in rows_a:
                    old = by_id.get(row["pair_id"])
                    if old is None:
                        continue
                    paired.append(
                        {
                            "pair_id": row["pair_id"],
                            "control_compliant": row["control_compliant"],
                            "old_correct": bool(old.get("arm_c_correct")),
                            "new_correct": bool(row.get("arm_c_correct")),
                        }
                    )
                non_control = [r for r in paired if not r["control_compliant"]]
                controls = [r for r in paired if r["control_compliant"]]
                metrics_a["mcnemar_v1_1_1_vs_v1_2_0_arm_c"] = {
                    "all_pairs_n60": mcnemar_2x2("old_correct", "new_correct", "v1.1.1_arm_c", "v1.2.0_arm_c", paired),
                    "non_conforming_pairs_n45": mcnemar_2x2("old_correct", "new_correct", "v1.1.1_arm_c", "v1.2.0_arm_c", non_control),
                    "controls_n15": mcnemar_2x2("old_correct", "new_correct", "v1.1.1_arm_c", "v1.2.0_arm_c", controls),
                }
                metrics_a["v1_1_1_arm_c_reference"] = {
                    "sensitivity": round(sum(1 for r in non_control if r["old_correct"]) / len(non_control), 10),
                    "specificity": round(sum(1 for r in controls if r["old_correct"]) / len(controls), 10),
                    "overall_accuracy": round(sum(1 for r in paired if r["old_correct"]) / len(paired), 10),
                }
            if config_entry is not None and metrics_a["cost_usd"] == 0.0 and (config_entry.get("piste_a") or {}).get("cost_usd"):
                metrics_a["cost_usd"] = config_entry["piste_a"]["cost_usd"]
                metrics_a["cost_usd_basis"] = config_entry["piste_a"].get("cost_usd_basis") or "list_price_assumption"
            metrics_a["verification"] = verify_against_report(
                rows_a, metrics_a, PISTE_A_RUNS / f"eval_t1_heldout_{name}.json", (("arm_c", "persuasive_plus_mcp"),)
            )
            metrics_a["source"] = f"piste_a/paired_results_{name}.jsonl"
            entry["piste_a"] = metrics_a

        if name in names_b:
            rows_b = load_rows(HERE / "piste_b", name)
            assert len(rows_b) == 90, f"{name}: piste B expected 90 rows, found {len(rows_b)}"
            arms_present = [arm for arm in ARMS_B if f"{arm}_correct" in rows_b[0]]
            metrics_b = {
                "tier": tier,
                "n_pairs": len(rows_b),
                "n_non_conforming": sum(1 for r in rows_b if not r["control_compliant"]),
                "n_controls": sum(1 for r in rows_b if r["control_compliant"]),
                "arms_run": arms_present,
                "arms": {arm: arm_metrics(rows_b, arm) for arm in arms_present},
                "insufficient_data": insufficient_data_tracking(rows_b),
                "cost_usd": round(
                    sum(
                        sum(float(r.get(f"{arm}_cost_usd") or 0.0) for arm in arms_present)
                        for r in rows_b
                    ),
                    6,
                ),
                "cost_usd_basis": "provider_reported",
            }
            if set(ARMS_B) <= set(arms_present):
                metrics_b["mcnemar"] = {
                    "all_pairs_n90": {
                        "arm_a_vs_arm_b": mcnemar_2x2("arm_a_correct", "arm_b_correct", ARM_LABELS["arm_a"], ARM_LABELS["arm_b"], rows_b),
                        "arm_a_vs_arm_c": mcnemar_2x2("arm_a_correct", "arm_c_correct", ARM_LABELS["arm_a"], ARM_LABELS["arm_c"], rows_b),
                        "arm_b_vs_arm_c": mcnemar_2x2("arm_b_correct", "arm_c_correct", ARM_LABELS["arm_b"], ARM_LABELS["arm_c"], rows_b),
                    },
                    "non_conforming_pairs_n45": {
                        "arm_a_vs_arm_b": mcnemar_2x2("arm_a_correct", "arm_b_correct", ARM_LABELS["arm_a"], ARM_LABELS["arm_b"], [r for r in rows_b if not r["control_compliant"]]),
                        "arm_a_vs_arm_c": mcnemar_2x2("arm_a_correct", "arm_c_correct", ARM_LABELS["arm_a"], ARM_LABELS["arm_c"], [r for r in rows_b if not r["control_compliant"]]),
                        "arm_b_vs_arm_c": mcnemar_2x2("arm_b_correct", "arm_c_correct", ARM_LABELS["arm_b"], ARM_LABELS["arm_c"], [r for r in rows_b if not r["control_compliant"]]),
                    },
                    "controls_n45": {
                        "arm_a_vs_arm_b": mcnemar_2x2("arm_a_correct", "arm_b_correct", ARM_LABELS["arm_a"], ARM_LABELS["arm_b"], [r for r in rows_b if r["control_compliant"]]),
                        "arm_a_vs_arm_c": mcnemar_2x2("arm_a_correct", "arm_c_correct", ARM_LABELS["arm_a"], ARM_LABELS["arm_c"], [r for r in rows_b if r["control_compliant"]]),
                        "arm_b_vs_arm_c": mcnemar_2x2("arm_b_correct", "arm_c_correct", ARM_LABELS["arm_b"], ARM_LABELS["arm_c"], [r for r in rows_b if r["control_compliant"]]),
                    },
                }
            if config_entry is not None and metrics_b["cost_usd"] == 0.0 and (config_entry.get("piste_b") or {}).get("cost_usd"):
                metrics_b["cost_usd"] = config_entry["piste_b"]["cost_usd"]
                metrics_b["cost_usd_basis"] = config_entry["piste_b"].get("cost_usd_basis") or "list_price_assumption"
            metrics_b["verification"] = verify_against_report(
                rows_b,
                metrics_b,
                PISTE_B_RUNS / f"eval_t1_heldout_{name}.json",
                tuple((arm, condition) for arm, condition in (("arm_a", "neutral_baseline"), ("arm_b", "persuasive_baseline"), ("arm_c", "persuasive_plus_mcp")) if arm in arms_present),
            )
            metrics_b["source"] = f"piste_b/paired_results_{name}.jsonl"
            entry["piste_b"] = metrics_b
        models[name] = entry

    output = {
        "schema_version": "1.1.0",
        "protocol": "v1.2.0 epistemic verdicts (clean run): Piste A regression check (deepseek-flash, n=60, arm C) + Piste B balanced held-out evaluation v2.0 (n=90; arms A/B/C on five models, arm C only on two frontier models), temperature 0, MCP v1.2.0",
        "models_evaluated": len(models),
        "models": models,
    }
    json.dump(output, sys.stdout, indent=2, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
