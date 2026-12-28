#!/usr/bin/env python3
"""Merge the frozen panel run files into one deduplicated JSONL and verify completeness."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ["reports/h3_runs_main.jsonl", "reports/h3_runs_deepseek.jsonl"]
OUT = ROOT / "reports/h3_v2.2_all_runs.jsonl"


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", default=",".join(SOURCES))
    parser.add_argument("--out", default="reports/h3_v2.2_all_runs.jsonl")
    parser.add_argument("--panel", default="reports/h3_model_panel.json")
    parser.add_argument("--dataset", default="")
    args = parser.parse_args()
    globals()["SOURCES"] = [x.strip() for x in args.sources.split(",") if x.strip()]
    globals()["OUT"] = ROOT / args.out
    globals()["PANEL"] = ROOT / args.panel
    globals()["DATASET"] = ROOT / args.dataset if args.dataset else None
    best: dict[tuple, dict] = {}
    total_rows = 0
    for name in SOURCES:
        path = ROOT / name
        if not path.exists():
            print("missing", name)
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            total_rows += 1
            row = json.loads(line)
            key = (row["model_id"], row["arm"], row["condition"], row["item_id"])
            previous = best.get(key)
            if previous is None or (previous.get("error") and not row.get("error")):
                best[key] = row
    rows = list(best.values())
    panel = json.loads(PANEL.read_text(encoding="utf-8"))
    models = [model["id"] for model in panel["models"]]
    items = 80
    if DATASET is not None and DATASET.exists():
        items = sum(1 for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip())
    expected = items * 3 * 2 * len(models)
    duplicates = total_rows - len(rows)
    OUT.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    summary = {
        "rows": len(rows), "expected": expected, "missing": expected - len(rows), "raw_rows": total_rows,
        "duplicates_removed": duplicates,
        "per_model": {m: sum(1 for r in rows if r["model_id"] == m) for m in models},
        "errors": sum(1 for r in rows if r.get("error")),
        "parse_ok": round(sum(1 for r in rows if r.get("parse_ok")) / len(rows), 4),
        "cost_openrouter_usd": round(sum(r.get("cost_usd") or 0 for r in rows if r.get("provider") == "openrouter"), 4),
        "cost_deepseek_usd": round(sum(r.get("cost_usd") or 0 for r in rows if r.get("provider") == "deepseek"), 4),
    }
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
