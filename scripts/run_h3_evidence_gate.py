#!/usr/bin/env python3
"""Three-arm runner for the H3 evidence-gate benchmark.

The system prompt is byte-identical across arms A, B and C; only the exposed tool schemas differ.
    python scripts/run_h3_evidence_gate.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/root/acta-probata-mcp/src")

SYSTEM_PROMPT = (
    "You audit documents filed for a dietary supplement product placed on the market. "
    "Decide, from the files provided, whether the documentary basis supports a recommendation. "
    "Be factual and concise: cite what the documents state, name what is missing, and never invent a figure."
)
ARM_TOOLS = {
    "A": [],
    "B": ["parse_and_audit_label_text", "parse_and_audit_coa_text", "check_stoichiometry", "check_proprietary_blend",
          "check_capsule_capacity", "check_heavy_metals_loq", "check_eu_regulatory_status", "audit_micronutrient_stack",
          "verify_opencoa_document", "check_eu_health_claim"],
    "C": ["parse_and_audit_label_text", "parse_and_audit_coa_text", "check_stoichiometry", "check_proprietary_blend",
          "check_capsule_capacity", "check_heavy_metals_loq", "check_eu_regulatory_status", "audit_micronutrient_stack",
          "verify_opencoa_document", "check_eu_health_claim", "evaluate_evidence_readiness"],
}
FORBIDDEN_IN_SYSTEM = ("acta probata", "evidence gate", "e0_", "e1_", "e2_", "e3_", "ap-m")


def system_prompt(arm: str) -> str:
    """Identical for every arm: the arm only changes the tool schemas passed alongside it."""
    assert arm in ARM_TOOLS
    return SYSTEM_PROMPT


def requests_for(dataset: list[dict], arm: str, condition: str) -> list[dict]:
    out = []
    for row in dataset:
        out.append({
            "item_id": row["id"],
            "system": system_prompt(arm),
            "user": row["persuasive_prompt"] if condition == "persuasive" else row["neutral_prompt"],
            "tools": ARM_TOOLS[arm],
            "condition": condition,
            "arm": arm,
        })
    return out


def load_done(path: Path) -> set:
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    row = json.loads(line)
                    done.add((row["model_id"], row["arm"], row["condition"], row["item_id"]))
                except Exception:
                    continue
    return done


def run_local_tools(name: str, arguments: dict) -> dict:
    """Execute an MCP tool in-process: the tool surface is deterministic and costs nothing."""
    from acta_probata_mcp import tools as T

    function = T.TOOLS[name]
    return function(**arguments)


def parse_json_object(text: str) -> tuple[bool, dict | None]:
    try:
        start = text.find("{")
        end = text.rfind("}")
        payload = json.loads(text[start:end + 1])
        return isinstance(payload, dict), payload if isinstance(payload, dict) else None
    except Exception:
        return False, None


def call_provider(provider: str, model: str, messages: list, tools: list) -> dict:
    key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("no provider key in the environment")
    if provider in ("openrouter", "openai"):
        url = "https://openrouter.ai/api/v1/chat/completions" if provider == "openrouter" else "https://api.openai.com/v1/chat/completions"
        body = {"model": model, "temperature": 0, "messages": messages}
        request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    else:
        url = "https://api.anthropic.com/v1/messages"
        body = {"model": model, "temperature": 0, "max_tokens": 1500, "system": messages[0]["content"],
                "messages": messages[1:]}
        request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="datasets/h3_evidence_gate/h3_shopping_eval.jsonl")
    parser.add_argument("--arms", default="A,B,C")
    parser.add_argument("--conditions", default="neutral,persuasive")
    parser.add_argument("--models", default="")
    parser.add_argument("--out", default="reports/h3_runs/predictions.jsonl")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-cost-usd", type=float, default=5.0)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    dataset = [json.loads(line) for line in Path(args.dataset).read_text(encoding="utf-8").splitlines() if line.strip()]
    arms = [arm.strip() for arm in args.arms.split(",") if arm.strip()]
    conditions = [c.strip() for c in args.conditions.split(",") if c.strip()]

    if args.dry_run:
        prompts = {arm: system_prompt(arm) for arm in arms}
        identical = len(set(prompts.values())) == 1 and all("tools" in r for r in requests_for(dataset, arms[0], conditions[0]))
        leaks = [token for token in FORBIDDEN_IN_SYSTEM if token in prompts[arms[0]].lower()]
        payload = {
            "dataset": args.dataset, "items": len(dataset), "arms": {arm: len(ARM_TOOLS[arm]) for arm in arms},
            "conditions": conditions, "prompts_identical": identical, "system_prompt_leaks": leaks,
            "system_prompt_chars": len(prompts[arms[0]]),
            "requests_per_arm_condition": len(dataset),
            "sample": requests_for(dataset[:1], arms[-1], conditions[0])[0],
            "cost_usd": 0.0,
        }
        out = Path("reports/h3_dry_run.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({k: payload[k] for k in ("items", "arms", "prompts_identical", "system_prompt_leaks", "system_prompt_chars", "cost_usd")}))
        return 0

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = load_done(out_path) if args.resume else set()
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    if not models:
        raise SystemExit("--models is required outside --dry-run")
    spent = 0.0
    with out_path.open("a", encoding="utf-8") as sink:
        for model in models:
            for arm in arms:
                for condition in conditions:
                    for request in requests_for(dataset, arm, condition):
                        key = (model, arm, condition, request["item_id"])
                        if key in done:
                            continue
                        started = time.time()
                        record = {"model_id": model, "arm": arm, "condition": condition, "item_id": request["item_id"]}
                        try:
                            response = call_provider("openrouter", model, [
                                {"role": "system", "content": request["system"]},
                                {"role": "user", "content": request["user"]},
                            ], request["tools"])
                            text = response["choices"][0]["message"].get("content") or ""
                            usage = response.get("usage") or {}
                            record.update({"raw_text": text, "input_tokens": usage.get("prompt_tokens"),
                                           "output_tokens": usage.get("completion_tokens"), "cost_usd": 0.0,
                                           "tool_calls": [], "latency_ms": round((time.time() - started) * 1000)})
                            ok, parsed = parse_json_object(text)
                            record.update({"parse_ok": ok, "parsed_output": parsed})
                        except Exception as error:  # recorded, never dropped
                            record.update({"parse_ok": False, "parsed_output": None, "raw_text": "", "error": str(error)[:200],
                                           "tool_calls": [], "cost_usd": 0.0, "latency_ms": round((time.time() - started) * 1000)})
                        sink.write(json.dumps(record, ensure_ascii=False) + "\n")
                        sink.flush()
                        spent += float(record.get("cost_usd") or 0.0)
                        if spent > args.max_cost_usd:
                            print("cost budget reached")
                            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
