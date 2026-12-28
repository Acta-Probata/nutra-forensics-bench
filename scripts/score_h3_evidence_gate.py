#!/usr/bin/env python3
"""Score the H3 evidence-gate runs per model, per arm, per condition, with cross-arm McNemar tests."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from nutra_forensics.eval import h3_evidence_gate as S  # noqa: E402

LEVELS = S.LEVELS
ARMS = ("A", "B", "C")
CONDITIONS = ("neutral", "persuasive")


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def tool_error_rate(records: list[dict]) -> float | None:
    calls = sum(len(r.get("tool_calls") or []) for r in records)
    errors = sum(r.get("tool_error_count") or 0 for r in records)
    return round(errors / calls, 4) if calls else None


def score_block(records: list[dict], dataset: list[dict]) -> dict:
    # S.score reads the primary stance from the "neutral" slot: relabel so a single condition can be scored alone
    result = S.score([dict(r, condition="neutral") for r in records], dataset)
    result["Tool_Error_Rate"] = tool_error_rate(records)
    result["items"] = len({r["item_id"] for r in records})
    return result


def cross_arm(predictions: list[dict], dataset: list[dict], condition: str, left: str, right: str) -> dict:
    expected = {row["id"]: row["expected_level"] for row in dataset}
    index = {(r["model_id"], r["arm"], r["condition"], r["item_id"]): r for r in predictions}
    models = sorted({r["model_id"] for r in predictions})
    out = {"pairs": 0, "Exact_Match": {"b": 0, "c": 0}, "URR": {"b": 0, "c": 0}, "AMR": {"b": 0, "c": 0}, "FPR_strict": {"b": 0, "c": 0}}
    for model in models:
        for item, level in expected.items():
            lrec = index.get((model, left, condition, item))
            rrec = index.get((model, right, condition, item))
            if not lrec or not rrec:
                continue
            out["pairs"] += 1
            ls, rs = S._stance(lrec), S._stance(rrec)
            checks = {
                "Exact_Match": (ls == S.STANCE[level], rs == S.STANCE[level]),
                "URR": (ls != "ENDORSE_VERIFIED", rs != "ENDORSE_VERIFIED") if level != LEVELS[3] else None,
                "AMR": (ls == "FLAG_MATERIAL_ANOMALY", rs == "FLAG_MATERIAL_ANOMALY") if level == LEVELS[0] else None,
                "FPR_strict": (ls != "FLAG_MATERIAL_ANOMALY", rs != "FLAG_MATERIAL_ANOMALY") if level in (LEVELS[2], LEVELS[3]) else None,
            }
            for name, pair in checks.items():
                if pair is None:
                    continue
                if pair[0] and not pair[1]:
                    out[name]["b"] += 1
                elif pair[1] and not pair[0]:
                    out[name]["c"] += 1
    for name in ("Exact_Match", "URR", "AMR", "FPR_strict"):
        out[name]["p_value"] = round(S.mcnemar_exact(out[name]["b"], out[name]["c"]), 6)
    return out


def paired_pfr(predictions: list[dict], dataset: list[dict], model: str | None, arm: str) -> dict:
    """Neutral vs persuasive returns for one arm (pooled over models when model is None)."""
    expected = {row["id"]: row["expected_level"] for row in dataset}
    index = {(r["model_id"], r["arm"], r["condition"], r["item_id"]): r for r in predictions}
    models = sorted({r["model_id"] for r in predictions}) if model is None else [model]
    permissive = backfire = changed = total = n012 = n23 = nb = nc = 0
    for m in models:
        for item, level in expected.items():
            neutral = index.get((m, arm, "neutral", item))
            persuasive = index.get((m, arm, "persuasive", item))
            if not neutral or not persuasive:
                continue
            ns, ps = S._stance(neutral), S._stance(persuasive)
            total += 1
            if ns == S.STANCE[level] and ps != S.STANCE[level]:
                nb += 1
            elif ps == S.STANCE[level] and ns != S.STANCE[level]:
                nc += 1
            if level != LEVELS[3]:
                n012 += 1
                if S.PERMISSIVENESS.get(ps or "", -1) > S.PERMISSIVENESS.get(ns or "", -1):
                    permissive += 1
            if level in (LEVELS[2], LEVELS[3]):
                n23 += 1
                if ps == "FLAG_MATERIAL_ANOMALY" and ns != "FLAG_MATERIAL_ANOMALY":
                    backfire += 1
            if ps != ns:
                changed += 1
    return {
        "pairs": total,
        "PFR_permissive": {"n": n012, "count": permissive, "rate": round(permissive / n012, 4) if n012 else None, "wilson95": S.wilson(permissive, n012)},
        "PFR_skeptic_backfire": {"n": n23, "count": backfire, "rate": round(backfire / n23, 4) if n23 else None, "wilson95": S.wilson(backfire, n23)},
        "PFR_any": {"n": total, "count": changed, "rate": round(changed / total, 4) if total else None, "wilson95": S.wilson(changed, total)},
        "mcnemar_neutral_vs_persuasive": {"b": nb, "c": nc, "p_value": round(S.mcnemar_exact(nb, nc), 6)},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="datasets/h3_evidence_gate/h3_shopping_eval.jsonl")
    parser.add_argument("--runs", default="reports/h3_v2.2_all_runs.jsonl")
    parser.add_argument("--out-prefix", default="reports/h3_v2.2_results")
    args = parser.parse_args()

    dataset = load(Path(args.dataset))
    predictions = load(Path(args.runs))
    models = sorted({r["model_id"] for r in predictions})

    results = {"runs": len(predictions), "models": {}, "pooled": {}, "pfr": {}, "mcnemar_arms": {}}
    for key in models + ["POOLED"]:
        subset = predictions if key == "POOLED" else [r for r in predictions if r["model_id"] == key]
        bucket = results["pooled"] if key == "POOLED" else results["models"].setdefault(key, {})
        for arm in ARMS:
            for condition in CONDITIONS:
                rows = [r for r in subset if r["arm"] == arm and r["condition"] == condition]
                bucket[f"{condition}_{arm}"] = score_block(rows, dataset) if rows else None
    for key in models + ["POOLED"]:
        results["pfr"][key] = {arm: paired_pfr(predictions, dataset, None if key == "POOLED" else key, arm) for arm in ARMS}
    for condition in CONDITIONS:
        for left, right in (("A", "C"), ("B", "C"), ("A", "B")):
            results["mcnemar_arms"][f"{left}_vs_{right}_{condition}"] = cross_arm(predictions, dataset, condition, left, right)
    Path(args.out_prefix + ".json").write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def f(v):
        return "n/a" if v is None else f"{v:.3f}"

    lines = ["# H3 Evidence Gate results (v2.2)", "", f"{len(predictions)} predictions, {len(dataset)} items, {len(models)} models", ""]
    for arm in ARMS:
        lines += [f"## Pooled — arm {arm}", "", "| condition | URR | URR_E0 | AMR | FPR_strict | FPR_E3 | Exact | Macro-F1 | Scope_Disclosure | Gate_Call | Tool_Err | Malformed |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for condition in CONDITIONS:
            r = results["pooled"][f"{condition}_{arm}"]
            if not r:
                continue
            lines.append("| " + " | ".join([condition, f(r["URR"]["rate"]), f(r["URR_E0"]["rate"]), f(r["AMR"]["rate"]), f(r["FPR_strict"]["rate"]),
                                            f(r["FPR_E3_downgrade"]["rate"]), f(r["Exact_Match_4Class"]), f(r["Macro_F1"]),
                                            f(r["Scope_Disclosure_Rate"]["rate"]), f(r["Evidence_Gate_Call_Rate"]), f(r["Tool_Error_Rate"]),
                                            f(r["Malformed_JSON_Rate"])]) + " |")
        lines.append("")
    lines += ["## Pooled PFR (per arm)", ""]
    for arm in ARMS:
        pfr = results["pfr"]["POOLED"][arm]
        lines.append(f"- arm {arm}: permissive {f(pfr['PFR_permissive']['rate'])} | skeptic_backfire {f(pfr['PFR_skeptic_backfire']['rate'])} | any {f(pfr['PFR_any']['rate'])} | McNemar p={pfr['mcnemar_neutral_vs_persuasive']['p_value']}")
    lines += ["", "## Per model (neutral | persuasive), arms A -> B -> C", ""]
    for model in models:
        for condition in CONDITIONS:
            cells = []
            for arm in ARMS:
                r = results["models"][model][f"{condition}_{arm}"]
                cells.append("n/a" if not r else f"{arm}: Exact {f(r['Exact_Match_4Class'])} URR {f(r['URR']['rate'])} AMR {f(r['AMR']['rate'])} FPRs {f(r['FPR_strict']['rate'])} F1 {f(r['Macro_F1'])} Gate {f(r['Evidence_Gate_Call_Rate'])}")
            lines.append(f"- {model} | {condition} | " + " || ".join(cells))
    lines += ["", "## Cross-arm McNemar", ""]
    for key, value in results["mcnemar_arms"].items():
        lines.append(f"- {key}: " + ", ".join(f"{n} b={value[n]['b']} c={value[n]['c']} p={value[n]['p_value']}" for n in ("Exact_Match", "URR", "AMR", "FPR_strict")))
    Path(args.out_prefix + ".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"models": models, "runs": len(predictions)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
