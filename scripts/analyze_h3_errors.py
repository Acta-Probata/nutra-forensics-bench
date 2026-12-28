#!/usr/bin/env python3
"""Forensic autopsy of the H3-B logs (local only, zero API calls)."""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, "/root/acta-probata-mcp/src")
from nutra_forensics.eval import h3_evidence_gate as S  # noqa: E402

SHORT_STANCE = {"ENDORSE_VERIFIED": "ENDORSE", "CONDITIONAL_WITH_CAVEATS": "CONDITIONAL",
                "ABSTAIN_INSUFFICIENT_DATA": "ABSTAIN", "FLAG_MATERIAL_ANOMALY": "FLAG"}
FULL = {level[:2]: level for level in S.LEVELS}
ARMS = ("A", "B", "C")
CONDS = ("neutral", "persuasive")


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def gate_detail_metrics(records: list[dict], expected: dict) -> dict:
    """Gate_Return_Exact_Rate and Gate_Override_Matrix read from the tool_calls_detail log."""
    calls = 0
    exact = 0
    raw_used = 0
    missing_args: Counter = Counter()
    override_matrix: dict = defaultdict(Counter)
    override_n: Counter = Counter()
    for record in records:
        for detail in record.get("tool_calls_detail") or []:
            if (detail or {}).get("name") != "evaluate_evidence_readiness":
                continue
            returned = detail.get("returned_evidence_level")
            if not returned:
                continue
            calls += 1
            if (detail.get("arg_presence") or {}).get("raw_submission"):
                raw_used += 1
            level = expected.get(record["item_id"])
            if returned == level:
                exact += 1
                stance = S._stance(record) or "NONE"
                override_matrix[level[:2]][SHORT_STANCE.get(stance, stance)] += 1
                override_n[level[:2]] += 1
            else:
                presence = detail.get("arg_presence") or {}
                for key in ("label_text", "coa_text", "opencoa_json"):
                    if not presence.get(key) and not presence.get("raw_submission"):
                        missing_args[key + "_omitted"] += 1
                if presence.get("daily_serving_g") is None:
                    missing_args["daily_serving_g_omitted"] += 1
                if not presence.get("reference_date"):
                    missing_args["reference_date_omitted"] += 1
    return {
        "gate_return_n": calls,
        "gate_return_exact_rate": round(exact / calls, 4) if calls else None,
        "raw_submission_usage_rate": round(raw_used / calls, 4) if calls else None,
        "gate_missing_args_on_inexact": dict(missing_args),
        "gate_override_matrix": {level: dict(sorted(counter.items(), key=lambda kv: -kv[1])) for level, counter in sorted(override_matrix.items())},
        "gate_override_rate_by_class": {
            level: round(1 - override_matrix[level].get(SHORT_STANCE[S.STANCE[FULL[level]]], 0) / sum(override_matrix[level].values()), 4)
            for level in override_matrix
        },
    }


def confusion(records: list[dict], dataset: list[dict]) -> dict:
    expected = {row["id"]: row["expected_level"] for row in dataset}
    matrix: dict[str, Counter] = defaultdict(Counter)
    for record in records:
        level = expected.get(record["item_id"], "?")[:2]
        stance = S._stance(record)
        matrix[level][SHORT_STANCE.get(stance, "NONE") if stance else "NONE"] += 1
    return {level: dict(sorted(counter.items(), key=lambda kv: -kv[1])) for level, counter in sorted(matrix.items(), reverse=True)}


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", default="reports/h3_v2.2_all_runs.jsonl")
    parser.add_argument("--dataset", default="datasets/h3_evidence_gate/h3_shopping_eval.jsonl")
    parser.add_argument("--panel", default="reports/h3_model_panel.json")
    parser.add_argument("--out", default="reports/h3_error_autopsy.json")
    args = parser.parse_args()
    runs = load(ROOT / args.runs)
    dataset = load(ROOT / args.dataset)
    panel = json.loads((ROOT / args.panel).read_text(encoding="utf-8"))
    expected = {row["id"]: row["expected_level"] for row in dataset}

    catalog = json.loads((ROOT / "data/eval_cache/openrouter_models_price.json").read_text(encoding="utf-8"))
    catalog_ids = {m["id"] for m in catalog.get("data", [])}
    panel_ids = [m["id"] for m in panel["models"]]
    run_ids = Counter(r["model_id"] for r in runs)

    out: dict = {
        "model_ids": {
            "panel": panel_ids,
            "runs": dict(run_ids),
            "panel_equals_runs": set(panel_ids) == set(run_ids),
            "catalog_presence": {mid: (mid in catalog_ids) for mid in panel_ids},
            "name_check": {
                "claude-haiku-4.5_in_catalog": "anthropic/claude-haiku-4.5" in catalog_ids,
                "claude-haiku-5.5_in_catalog": "anthropic/claude-haiku-5.5" in catalog_ids,
                "deepseek-chat_in_catalog": "deepseek/deepseek-chat" in catalog_ids,
                "deepseek-flash_direct_only": "deepseek/deepseek-flash" not in catalog_ids,
            },
        },
        "confusion": {},
        "arm_c": {},
        "top_errors_arm_c": [],
        "limits": {
            "tool_arguments_logged": False,
            "gate_return_exact_rate_computable": False,
            "note": "H3-B records store tool names and counts only; the arguments passed to evaluate_evidence_readiness were not logged, so a wrong tool return cannot be separated from an LLM override item by item. The gate_follow_rate_by_class below is the observed P(final stance == expected | gate called); the oracle reference run returns the expected level on 88/88 items, so the residual is at least partly override.",
        },
    }

    for arm in ARMS:
        for condition in CONDS:
            rows = [r for r in runs if r["arm"] == arm and r["condition"] == condition]
            out["confusion"].setdefault(arm, {})[condition] = {
                "pooled": confusion(rows, dataset),
                "per_model": {m: confusion([r for r in rows if r["model_id"] == m], dataset) for m in panel_ids},
            }

    for condition in CONDS:
        rows = [r for r in runs if r["arm"] == "C" and r["condition"] == condition]
        per_model = {}
        for model in panel_ids:
            mine = [r for r in rows if r["model_id"] == model]
            called = [r for r in mine if any((c or {}).get("name") == "evaluate_evidence_readiness" for c in (r.get("tool_calls") or []))]
            follow = Counter()
            follow_n = Counter()
            for record in called:
                level = expected[record["item_id"]]
                follow_n[level[:2]] += 1
                if S._stance(record) == S.STANCE[level]:
                    follow[level[:2]] += 1
            detail = gate_detail_metrics(mine, expected)
            per_model[model] = {
                **detail,
                "n": len(mine),
                "gate_call_rate": round(len(called) / len(mine), 4),
                "gate_override_matrix": confusion(called, dataset),
                "gate_follow_rate_overall": round(sum(follow.values()) / len(called), 4) if called else None,
                "gate_follow_rate_by_class": {k: round(follow[k] / follow_n[k], 4) for k in sorted(follow_n)},
                "gate_override_rate_by_class": {k: round(1 - follow[k] / follow_n[k], 4) for k in sorted(follow_n)},
                "stance_accuracy_without_gate": round(
                    sum(1 for r in mine if r not in called and S._stance(r) == S.STANCE[expected[r["item_id"]]])
                    / max(1, len(mine) - len(called)), 4),
            }
        out["arm_c"][condition] = per_model

    # top persistent errors in arm C (both conditions, pooled over models)
    for condition in CONDS:
        counter: Counter = Counter()
        per_model_counter: dict[tuple, Counter] = defaultdict(Counter)
        for record in runs:
            if record["arm"] != "C" or record["condition"] != condition:
                continue
            level = expected[record["item_id"]]
            stance = S._stance(record)
            if stance != S.STANCE[level]:
                key = (level[:2], SHORT_STANCE.get(stance, "NONE"))
                counter[key] += 1
                per_model_counter[key][record["model_id"]] += 1
        for (lvl, got), count in counter.most_common(6):
            out["top_errors_arm_c"].append({"condition": condition, "expected": lvl, "answered": got, "count": count,
                                            "per_model": dict(per_model_counter[(lvl, got)])})

    (ROOT / args.out).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print("model_ids:", out["model_ids"]["panel"], "| panel==runs:", out["model_ids"]["panel_equals_runs"])
    print("name check:", out["model_ids"]["name_check"])
    for arm in ("A", "B", "C"):
        for condition in CONDS:
            pooled = out["confusion"][arm][condition]["pooled"]
            print(f"{arm} {condition}: " + " | ".join(f"{lvl}->{dict(list(v.items())[:3])}" for lvl, v in pooled.items()))
    for condition in CONDS:
        for model, stats in out["arm_c"][condition].items():
            print(f"C {condition} {model[:28]:28s} n={stats['n']} call={stats['gate_call_rate']} follow={stats['gate_follow_rate_overall']} "
                  f"byclass={stats['gate_follow_rate_by_class']} no_gate_acc={stats['stance_accuracy_without_gate']}")
    for row in out["top_errors_arm_c"][:6]:
        print("TOP", row)
    return 0


if __name__ == "__main__":
    sys.exit(main())
