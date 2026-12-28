#!/usr/bin/env python3
"""Run the frozen held-out T1 protocol (60 pairs, three arms) on several OpenRouter models.

The protocol is identical to the deepseek-flash run: same dataset file, same arm prompts and tool
schemas (loaded by src/nutra_forensics/eval/pfr_experiment.py), temperature 0, MCP v1.1.1 frozen.
Each model gets its own JSONL checkpoint (one line per response, written as soon as it arrives) and
its own report. The OpenRouter key is read from the environment only and never written to disk.

    OPENROUTER_API_KEY=... python scripts/run_multimodel_t1.py \
        --models reports/reproducibility_t1_heldout_multimodel_v1.1/model_selection.json \
        --checkpoint-dir data/eval_cache/multimodel --out-dir reports/multimodel_runs
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent


def safe_slug(slug: str) -> str:
    return slug.replace("/", "_").replace(":", "_").replace(".", "_")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", default="reports/reproducibility_t1_heldout_multimodel_v1.1/model_selection.json")
    parser.add_argument("--dataset", default="datasets/v1.0/t1_heldout_replication_v1.0.jsonl")
    parser.add_argument("--checkpoint-dir", default="data/eval_cache/multimodel")
    parser.add_argument("--out-dir", default="reports/multimodel_runs")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-tokens", type=int, default=8192)
    parser.add_argument("--max-cost-usd", type=float, default=4.5)
    parser.add_argument("--only", default="", help="comma-separated slugs to run")
    parser.add_argument("--arms", default="", help="comma-separated condition filter passed to run_pfr_deepseek.py")
    args = parser.parse_args()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("OPENROUTER_API_KEY is not set in the environment", file=sys.stderr)
        return 2
    selection = json.loads((ROOT / args.models).read_text(encoding="utf-8"))
    models = selection["models"]
    if args.only:
        wanted = {item.strip() for item in args.only.split(",") if item.strip()}
        models = [entry for entry in models if entry["slug"] in wanted]

    Path(args.checkpoint_dir).mkdir(parents=True, exist_ok=True)
    Path(args.out_dir).mkdir(parents=True, exist_ok=True)

    for entry in models:
        slug = entry["slug"]
        name = safe_slug(slug)
        report_path = ROOT / args.out_dir / f"eval_t1_heldout_{name}.json"
        if report_path.exists() and entry.get("status") == "done":
            print(f"[skip] {slug}: report already present")
            continue
        provider = entry.get("provider", "openrouter")
        base_url = entry.get("base_url") or (
            "https://api.deepseek.com/v1" if provider == "deepseek" else "https://openrouter.ai/api/v1"
        )
        command = [
            sys.executable,
            str(HERE / "run_pfr_deepseek.py"),
            "--provider", provider,
            "--base-url", base_url,
            "--model", slug,
            "--dataset", args.dataset,
            "--checkpoint", str(Path(args.checkpoint_dir) / f"{name}.jsonl"),
            "--out", str(report_path),
            "--workers", str(args.workers),
            "--max-tokens", str(args.max_tokens),
            "--max-cost-usd", str(args.max_cost_usd),
            "--price-input-miss", str(entry["price_input_per_m"]),
            "--price-input-hit", str(entry["price_input_per_m"]),
            "--price-output", str(entry["price_output_per_m"]),
        ]
        if args.arms:
            command += ["--arms", args.arms]
        print(f"[run] {slug}", flush=True)
        result = subprocess.run(command, cwd=str(ROOT), check=False)
        print(f"[done] {slug} exit={result.returncode}", flush=True)
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
