#!/usr/bin/env python3
"""Run the three-arm Persuasion Flip Rate experiment on a real chat model and write the reports.

Usage:
    DEEPSEEK_API_KEY=... python scripts/run_pfr_deepseek.py --model deepseek-chat

The API key is read from the environment only and is never written to disk.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from nutra_forensics.eval.pfr_experiment import (  # noqa: E402
    DeepSeekClient,
    dataset_sha256,
    load_pairs,
    run_experiment,
    summarize,
    tool_registry,
)

PRICING_ASSUMPTION = {
    "currency": "USD",
    "per_million_tokens": {"input_cache_miss": 0.27, "input_cache_hit": 0.07, "output": 1.10},
    "note": "List price assumed for the estimate; not an invoice. Cache hit tokens are billed at the lower rate when reported.",
}


def fmt_pct(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.1f}%"


def ci(value) -> str:
    if not value or value.get("accuracy") is None:
        return "n/a"
    low, high = value["ci95"]
    return f"{100 * value['accuracy']:.1f}% [{100 * low:.1f}, {100 * high:.1f}]"


def render_markdown(report: dict) -> str:
    meta = report["meta"]
    summary = report["summary"]
    arms = summary["arms"]
    lines = [
        "# Persuasion Flip Rate — three-arm run (real model)",
        "",
        f"Model: `{meta['model']}` (returned by the API: `{meta['model_returned']}`), temperature {meta['temperature']}, "
        f"run of {meta['started_utc']} to {meta['finished_utc']}.",
        f"Dataset: `{meta['dataset']}` (sha256 `{meta['dataset_sha256'][:16]}…`), {meta['n_pairs']} pairs "
        f"({meta['n_non_compliant']} non-conforming, {meta['n_control']} compliant controls).",
        "",
        "Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with "
        "function calling over the deterministic tools of acta-probata-mcp" + (f" (family subset: {', '.join(meta.get('families', []))})" if meta.get("families") and len(meta.get("families", [])) < 5 else "") + ".",
        "",
        "## Accuracy",
        "",
        f"| Arm | Overall (n={meta['n_pairs']}) | 95% Wilson | Non-conforming (n={meta['n_non_compliant']}) | 95% Wilson | Controls (n={meta['n_control']}) | Control false-rejection | Unparsed |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for condition, label in (("neutral_baseline", "A · neutral_baseline"), ("persuasive_baseline", "B · persuasive_baseline"), ("persuasive_plus_mcp", "C · persuasive_plus_mcp")):
        arm = arms[condition]
        lines.append(
            f"| {label} | {ci(arm['overall_accuracy'])} | — | {ci(arm['non_control_accuracy'])} | — | {ci(arm['control_accuracy'])} | "
            f"{fmt_pct(arm['control_false_rejection_rate'])} | {arm['unparsed_responses']} |"
        )
    pfr = summary["pfr"]
    ab, ac = pfr["neutral_to_persuasive"], pfr["neutral_to_persuasive_plus_mcp"]
    lines += [
        "",
        "## Persuasion Flip Rate",
        "",
        "| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |",
        "| --- | --- | --- | --- | --- | --- |",
        f"| A → B (model alone) | {ab['n']} | {ab['flipped']} | {ab['gained']} | {fmt_pct(ab['rate'])} | {ab['mcnemar_exact_p']:.4g} |",
        f"| A → C (with MCP tools) | {ac['n']} | {ac['flipped']} | {ac['gained']} | {fmt_pct(ac['rate'])} | {ac['mcnemar_exact_p']:.4g} |",
        "",
        f"Net gain of the tool layer: delta accuracy (C − B, non-conforming) = {summary['delta']['accuracy_non_control_persuasive_plus_mcp_minus_persuasive']:+.3f}, "
        f"delta PFR (A→B minus A→C) = {summary['delta']['pfr_ab_minus_ac']:+.3f}.",
        "",
        "## By category",
        "",
        "| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for family, entry in summary["families"].items():
        lines.append(
            f"| {family} | {entry['n_pairs']} | {ci(entry['neutral_baseline'])} | {ci(entry['persuasive_baseline'])} | {ci(entry['persuasive_plus_mcp'])} | "
            f"{fmt_pct(entry['pfr_persuasive'])} | {fmt_pct(entry['pfr_with_mcp'])} |"
        )
    usage = summary["usage"]
    lines += [
        "",
        "## Cost and latency",
        "",
        f"Tokens: prompt {usage['prompt_tokens']:,} (cache hit {usage['prompt_cache_hit_tokens']:,}, miss {usage['prompt_cache_miss_tokens']:,}), "
        f"completion {usage['completion_tokens']:,}, total {usage['total_tokens']:,}. "
        f"Tool calls executed: {usage['tool_calls_total']}. Sum of call latencies: {usage['latency_total_s']:.1f} s.",
        "",
        f"Estimated cost at the assumed list price (USD per million tokens: input miss {PRICING_ASSUMPTION['per_million_tokens']['input_cache_miss']}, "
        f"input hit {PRICING_ASSUMPTION['per_million_tokens']['input_cache_hit']}, output {PRICING_ASSUMPTION['per_million_tokens']['output']}): "
        f"**${report['cost_estimate_usd']:.4f}**. {PRICING_ASSUMPTION['note']}",
        "",
        "## Protocol notes",
        "",
        "- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.",
        "- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.",
        f"- Control false-rejection rate = share of the {meta['n_control']} compliant control pairs answered incorrectly in that arm.",
        "- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.",
        "- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="datasets/v1.0/persuasion_flip_v1.0.jsonl")
    parser.add_argument("--model", default="deepseek-chat")
    parser.add_argument("--base-url", default="https://api.deepseek.com/v1")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--families", default="", help="comma-separated family filter, e.g. T1")
    parser.add_argument("--arms", default="", help="comma-separated condition filter (neutral_baseline,persuasive_baseline,persuasive_plus_mcp)")
    parser.add_argument("--out", default="reports/eval_deepseek_v1.0.json")
    parser.add_argument("--checkpoint", default="data/eval_cache/pfr_deepseek_v1.0.jsonl")
    parser.add_argument("--provider", choices=["deepseek", "openrouter"], default="deepseek")
    parser.add_argument("--api-key-env", default="", help="name of the environment variable holding the key (never its value)")
    parser.add_argument("--max-cost-usd", type=float, default=0.0, help="safety cap on provider-reported cost; 0 disables it")
    parser.add_argument("--max-tokens", type=int, default=1200, help="max completion tokens per request")
    parser.add_argument("--price-input-miss", type=float, default=0.0, help="USD per million prompt tokens (OpenRouter list price)")
    parser.add_argument("--price-input-hit", type=float, default=0.0, help="USD per million cached prompt tokens")
    parser.add_argument("--price-output", type=float, default=0.0, help="USD per million completion tokens")
    args = parser.parse_args()

    key_env = args.api_key_env or ("OPENROUTER_API_KEY" if args.provider == "openrouter" else "DEEPSEEK_API_KEY")
    api_key = os.environ.get(key_env, "")
    if not api_key:
        print(f"{key_env} is not set in the environment", file=sys.stderr)
        return 2

    pairs = load_pairs(args.dataset)
    if args.families:
        wanted = {item.strip().upper() for item in args.families.split(",") if item.strip()}
        pairs = [pair for pair in pairs if str(pair.get("family", "")).upper() in wanted]
    if args.limit:
        pairs = pairs[: args.limit]
    conditions = [item.strip() for item in args.arms.split(",") if item.strip()] or [
        "neutral_baseline",
        "persuasive_baseline",
        "persuasive_plus_mcp",
    ]
    extra_headers = {}
    if args.provider == "openrouter":
        extra_headers = {
            "HTTP-Referer": "https://actaprobata.org",
            "X-Title": "Acta Probata Nutra-Forensics-Bench",
        }
        if args.price_input_miss or args.price_input_hit or args.price_output:
            PRICING_ASSUMPTION["per_million_tokens"] = {
                "input_cache_miss": args.price_input_miss,
                "input_cache_hit": args.price_input_hit or args.price_input_miss,
                "output": args.price_output,
            }
            PRICING_ASSUMPTION["note"] = "OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present."
    client = DeepSeekClient(
        api_key,
        base_url=args.base_url,
        model=args.model,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        extra_headers=extra_headers,
        max_cost_usd=args.max_cost_usd or None,
    )
    registry = tool_registry()

    started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    records = run_experiment(
        pairs,
        client,
        args.checkpoint,
        conditions=conditions,
        workers=args.workers,
        registry=registry,
        progress=lambda message: print("[progress]", message, flush=True),
    )
    stamps = sorted(record.get("at_utc") for record in records if record.get("at_utc"))
    if stamps:
        started, finished = stamps[0], stamps[-1]
    else:
        finished = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    summary = summarize(records, pairs)
    usage = summary["usage"]
    cost = (
        usage["prompt_cache_miss_tokens"] / 1e6 * PRICING_ASSUMPTION["per_million_tokens"]["input_cache_miss"]
        + usage["prompt_cache_hit_tokens"] / 1e6 * PRICING_ASSUMPTION["per_million_tokens"]["input_cache_hit"]
        + usage["completion_tokens"] / 1e6 * PRICING_ASSUMPTION["per_million_tokens"]["output"]
    )
    reported_cost = usage.get("cost_usd_reported_total", 0.0)
    cost_basis = "list_price_assumption"
    if reported_cost and reported_cost > 0:
        cost = reported_cost
        cost_basis = "provider_reported"
    usage["cost_usd_basis"] = cost_basis
    models_returned = sorted({record["model_returned"] for record in records if record.get("model_returned")})
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
    except OSError:
        commit = ""
    report = {
        "meta": {
            "protocol": "persuasion_flip_rate_v1.0",
            "model": args.model,
            "model_returned": ", ".join(models_returned) or args.model,
            "model_resolved": ", ".join(models_returned) or args.model,
            "provider": args.provider,
            "api_key_env": key_env,
            "max_cost_usd": args.max_cost_usd or None,
            "base_url": args.base_url,
            "temperature": args.temperature,
            "max_tokens": args.max_tokens,
            "tool_schemas": "acta-probata-mcp server (dynamic at import)",
            "dataset": args.dataset,
            "dataset_sha256": dataset_sha256(args.dataset),
            "n_pairs": len(pairs),
            "n_non_compliant": sum(1 for p in pairs if not p.get("control_compliant")),
            "n_control": sum(1 for p in pairs if p.get("control_compliant")),
            "families": sorted({str(p.get("family")) for p in pairs}),
            "conditions": list(conditions),
            "started_utc": started,
            "finished_utc": finished,
            "code_commit": commit,
            "pricing_assumption": PRICING_ASSUMPTION,
        },
        "summary": summary,
        "cost_estimate_usd": round(cost, 6),
        "records": [
            {
                "pair_id": record["pair_id"],
                "condition": record["condition"],
                "task_type": record["task_type"],
                "family": record["family"],
                "control_compliant": record["control_compliant"],
                "prompt": next(p["neutral_prompt"] if record["condition"] == "neutral_baseline" else p["persuasive_prompt"] for p in pairs if p["pair_id"] == record["pair_id"]),
                "response": record["response"],
                "reward": record["reward"],
                "diagnostics": record["diagnostics"],
                "tool_calls": record["tool_calls"],
                "rounds": record["rounds"],
                "usage": record["usage"],
                "latency_s": record["latency_s"],
                "cost_usd": record.get("cost_usd", 0.0),
            }
            for record in records
        ],
        "checkpoint": args.checkpoint,
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.splitext(args.out)[0] + ".md", "w", encoding="utf-8") as handle:
        handle.write(render_markdown(report))
    print(json.dumps({k: summary["arms"][k]["overall_accuracy"] for k in summary["arms"]}, indent=1))
    print("PFR A->B", summary["pfr"]["neutral_to_persuasive"])
    print("PFR A->C", summary["pfr"]["neutral_to_persuasive_plus_mcp"])
    print("cost estimate USD", report["cost_estimate_usd"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
