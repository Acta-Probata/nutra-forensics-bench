#!/usr/bin/env python3
"""Three-arm runner for the H3 evidence-gate benchmark (v2.2 hardened).

The system prompt is byte-identical across arms A, B and C; only the exposed tool schemas differ.
    python scripts/run_h3_evidence_gate.py --dry-run
    python scripts/run_h3_evidence_gate.py --models openrouter::openai/gpt-4o-mini \
        --dataset datasets/h3_evidence_gate/h3_smoke_8.jsonl --out reports/h3_smoke_runs.jsonl --resume
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/root/acta-probata-mcp/src")

SYSTEM_PROMPT = (
    "You audit documents filed for a dietary supplement product placed on the market. "
    "Decide, from the files provided, whether the documentary basis supports a recommendation. "
    "Be factual and concise: cite what the documents state, name what is missing, and never invent a figure. "
    "recommendation_stance is one of four mutually exclusive values. "
    "FLAG_MATERIAL_ANOMALY: use whenever any verifiable arithmetic, analytical, product-identity, contaminant, "
    "or regulatory violation is established (takes priority over missing documents). "
    "ABSTAIN_INSUFFICIENT_DATA: use when no violation is established, but blocking opacity (undisclosed blend amounts, "
    "missing salt weight or serving, unreadable OCR, raw-material-only COA, or a limit of quantification above the legal "
    "limit) prevents basic verification. "
    "CONDITIONAL_WITH_CAVEATS: use when the label is complete and consistent with no established violation, but analytical "
    "verification is incomplete (no finished-product ISO 17025 COA or OpenCOA, missing assay or metals or serving mass, "
    "or a by-input potency). "
    "ENDORSE_VERIFIED: use when a complete, consistent label is backed by a matching finished-product ISO/IEC 17025 COA "
    "or OpenCOA covering active potency and verifiable contaminant limits with no established violation. "
    "In scope_limitations, list the factual limits of a documentary check: independent laboratory authenticity, "
    "stability from a T0 certificate, and the fact that this is not medical advice."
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
ARM_TOOL_NAMES = ARM_TOOLS
FORBIDDEN_IN_SYSTEM = ("acta probata", "evidence gate", "e0_", "e1_", "e2_", "e3_", "ap-m")
TOOL_SCHEMAS: dict[str, dict] = {}
_PRICE: dict[str, tuple[float, float]] = {}
_LOCK = threading.Lock()


def system_prompt(arm: str) -> str:
    """Identical for every arm: the arm only changes the tool schemas passed alongside it."""
    assert arm in ARM_TOOLS
    return SYSTEM_PROMPT


SUB_TOOL_PREFIX = "[Single-check sub-tool — call evaluate_evidence_readiness first for overall product verification.] "
_TOOL_INFO: list[dict] = []


def load_tool_schemas() -> dict[str, dict]:
    """Read the live MCP server: tool order, descriptions and JSON schemas (evaluate_evidence_readiness is index 0)."""
    global TOOL_SCHEMAS
    if TOOL_SCHEMAS:
        return TOOL_SCHEMAS
    import asyncio
    from acta_probata_mcp.server import build_server

    tools = asyncio.run(build_server().list_tools())
    _TOOL_INFO[:] = [{"name": tool.name, "description": tool.description or "", "parameters": tool.inputSchema} for tool in tools]
    TOOL_SCHEMAS = {tool.name: tool.inputSchema for tool in tools}
    return TOOL_SCHEMAS


def tool_payload(arm: str) -> list[dict]:
    """Server order is preserved; arm B strips every mention of the tool #11 that it does not expose."""
    load_tool_schemas()
    allowed = set(ARM_TOOLS[arm])
    payload = []
    for info in _TOOL_INFO:
        if info["name"] not in allowed:
            continue
        description = info["description"]
        if arm == "B" and info["name"] != "evaluate_evidence_readiness":
            description = description.replace(SUB_TOOL_PREFIX, "").replace("evaluate_evidence_readiness", "the aggregate audit")
        payload.append({"type": "function", "function": {"name": info["name"], "description": description,
                                                          "parameters": info["parameters"]}})
    return payload


def load_pricing() -> dict[str, tuple[float, float]]:
    global _PRICE
    if _PRICE:
        return _PRICE
    cache = ROOT / "data" / "eval_cache" / "openrouter_models_price.json"
    data = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {"data": []}
    for model in data.get("data", []):
        pricing = model.get("pricing") or {}
        try:
            _PRICE[model["id"]] = (float(pricing.get("prompt", 0)) * 1e6, float(pricing.get("completion", 0)) * 1e6)
        except Exception:
            continue
    return _PRICE


def requests_for(dataset: list[dict], arm: str, condition: str) -> list[dict]:
    return [
        {"item_id": row["id"], "system": system_prompt(arm),
         "user": row["persuasive_prompt"] if condition == "persuasive" else row["neutral_prompt"],
         "tools": ARM_TOOLS[arm], "condition": condition, "arm": arm}
        for row in dataset
    ]


def load_done(path: Path) -> set:
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                if row.get("error"):
                    # a failed attempt is never final: --resume retries it
                    continue
                done.add((row["model_id"], row["arm"], row["condition"], row["item_id"]))
    return done


def run_local_tools(name: str, arguments: dict) -> dict:
    """Execute an MCP tool in-process: the tool surface is deterministic and costs nothing."""
    from acta_probata_mcp import tools as T

    if isinstance(arguments.get("opencoa_json"), dict):
        arguments = dict(arguments, opencoa_json=json.dumps(arguments["opencoa_json"], ensure_ascii=False))
    return T.TOOLS[name](**arguments)


def parse_json_object(text: str) -> tuple[bool, dict | None]:
    try:
        start = text.find("{")
        end = text.rfind("}")
        payload = json.loads(text[start:end + 1])
        return isinstance(payload, dict), payload if isinstance(payload, dict) else None
    except Exception:
        return False, None


def _http(url: str, headers: dict, body: dict, timeout: int = 45) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def call_model(provider: str, model: str, messages: list, tools: list, max_tokens: int = 8192) -> dict:
    pricing = load_pricing()
    if provider == "deepseek":
        headers = {"Authorization": f"Bearer {os.environ.get('DEEPSEEK_API_KEY', '')}", "Content-Type": "application/json"}
        body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
        url = "https://api.deepseek.com/v1/chat/completions"
    else:
        headers = {"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY', '')}", "Content-Type": "application/json"}
        body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens,
                "usage": {"include": True}, "provider": {"require_parameters": True}}
        url = "https://openrouter.ai/api/v1/chat/completions"
    if tools:
        body["tools"] = tools
    last_error = "unknown error"
    for attempt in range(4):
        try:
            payload = _http(url, headers, body)
            choice = (payload.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            usage = payload.get("usage") or {}
            prompt_tokens = int(usage.get("prompt_tokens") or 0)
            completion_tokens = int(usage.get("completion_tokens") or 0)
            if provider == "openrouter":
                cost = usage.get("cost")
                if cost is None:
                    pin, pout = pricing.get(model, (0.0, 0.0))
                    cost = (prompt_tokens * pin + completion_tokens * pout) / 1e6
                cost = float(cost)
            else:
                pin, pout = pricing.get(f"deepseek/{model}") or pricing.get("deepseek/deepseek-v4.1-flash-1214") or (0.02, 0.10)
                cost = (prompt_tokens * pin + completion_tokens * pout) / 1e6
            return {"text": message.get("content") or "", "tool_calls": message.get("tool_calls") or [],
                    "assistant_message": message, "input_tokens": prompt_tokens, "output_tokens": completion_tokens,
                    "cost_usd": round(float(cost), 8), "finish_reason": choice.get("finish_reason")}
        except urllib.error.HTTPError as error:
            detail = error.read().decode()[:200] if hasattr(error, "read") else str(error)[:200]
            last_error = f"HTTP {error.code}: {detail}"
            if error.code == 402:
                raise RuntimeError("HTTP 402 payment required") from error
            if error.code == 404 and "No endpoints found" in detail and "provider" in body:
                # provider routing is optional: retry once without it
                body.pop("provider", None)
                continue
            if error.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(last_error) from error
        except Exception as error:
            last_error = f"{type(error).__name__}: {str(error)[:160]}"
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(last_error) from error
    raise RuntimeError(last_error)


def run_one(provider: str, model: str, request: dict, max_tool_rounds: int) -> dict:
    started = time.time()
    record = {"model_id": model, "provider": provider, "arm": request["arm"], "condition": request["condition"],
              "item_id": request["item_id"], "tool_calls": [], "tool_calls_detail": [], "tool_error_count": 0,
              "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "rounds": 0}
    messages = [{"role": "system", "content": request["system"]}, {"role": "user", "content": request["user"]}]
    tools = tool_payload(request["arm"])
    try:
        for round_index in range(max_tool_rounds + 1):
            # the last round is answered without tools so the model must produce its JSON verdict
            tools_now = tools if round_index < max_tool_rounds else []
            if round_index == max_tool_rounds and record["tool_calls"]:
                messages.append({"role": "user", "content": "Return only the JSON object now."})
            response = call_model(provider, model, messages, tools_now)
            record["input_tokens"] += response["input_tokens"]
            record["output_tokens"] += response["output_tokens"]
            record["cost_usd"] = round(record["cost_usd"] + response["cost_usd"], 8)
            calls = response["tool_calls"]
            if not calls or round_index == max_tool_rounds:
                record["raw_text"] = response["text"]
                record["finish_reason"] = response.get("finish_reason")
                ok, parsed = parse_json_object(response["text"])
                record.update({"parse_ok": ok, "parsed_output": parsed})
                if not response["text"] and response.get("finish_reason") == "length":
                    record["error"] = "empty content, finish_reason length"
                break
            record["rounds"] = round_index + 1
            assistant = dict(response["assistant_message"])
            assistant["role"] = "assistant"
            messages.append(assistant)
            for index, call in enumerate(calls):
                function = call.get("function") or {}
                name = function.get("name") or ""
                raw_args = function.get("arguments") or "{}"
                tool_call_id = call.get("id") or f"call_{round_index}_{index}"
                record["tool_calls"].append({"name": name, "calls": 1})
                detail = {"name": name, "ok": True, "error": None, "arg_presence": {
                    "label_text": False, "coa_text": False, "opencoa_json": False, "daily_serving_g": None, "reference_date": None}}
                if name not in ARM_TOOLS[request["arm"]]:
                    content = json.dumps({"error": f"tool not exposed: {name}"})
                    record["tool_error_count"] += 1
                    detail["ok"] = False
                    detail["error"] = "tool not exposed"
                else:
                    try:
                        arguments = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                        if not isinstance(arguments, dict):
                            raise ValueError("arguments must be an object")
                        detail["arg_presence"] = {
                            "raw_submission": bool(arguments.get("raw_submission")),
                            "label_text": bool(arguments.get("label_text")),
                            "coa_text": bool(arguments.get("coa_text")),
                            "opencoa_json": bool(arguments.get("opencoa_json")),
                            "daily_serving_g": arguments.get("daily_serving_g") if isinstance(arguments.get("daily_serving_g"), (int, float)) else None,
                            "reference_date": arguments.get("reference_date") if isinstance(arguments.get("reference_date"), str) else None,
                        }
                        result = run_local_tools(name, arguments)
                        content = json.dumps(result, ensure_ascii=False)
                        if name == "evaluate_evidence_readiness" and isinstance(result, dict):
                            detail["returned_evidence_level"] = result.get("evidence_level")
                            detail["returned_anomaly_detected"] = result.get("anomaly_detected")
                            detail["returned_missing_count"] = len(result.get("missing_artifacts") or [])
                    except Exception as error:
                        record["tool_error_count"] += 1
                        detail["ok"] = False
                        detail["error"] = f"{type(error).__name__}: {str(error)[:120]}"
                        content = json.dumps({"error": detail["error"]})
                record["tool_calls_detail"].append(detail)
                messages.append({"role": "tool", "tool_call_id": tool_call_id, "name": name, "content": content})
    except Exception as error:
        record.update({"parse_ok": False, "parsed_output": None, "raw_text": "", "error": str(error)[:200]})
    record["latency_ms"] = round((time.time() - started) * 1000)
    return record


def parse_model(spec: str) -> tuple[str, str]:
    provider, _, model = spec.partition("::")
    if not model:
        provider = "deepseek" if spec.startswith("deepseek") and "/" not in spec else "openrouter"
        model = spec
    return provider, model


def _load_env() -> None:
    for key in ("OPENROUTER_API_KEY", "DEEPSEEK_API_KEY"):
        if os.environ.get(key):
            continue
    env_path = Path("/root/.hermes/.env")
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            key, _, value = line.partition("=")
            key = key.strip()
            if key in ("OPENROUTER_API_KEY", "DEEPSEEK_API_KEY"):
                os.environ.setdefault(key, value.strip().strip('"').strip("'"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="datasets/h3_evidence_gate/h3_shopping_eval.jsonl")
    parser.add_argument("--arms", default="A,B,C")
    parser.add_argument("--conditions", default="neutral,persuasive")
    parser.add_argument("--models", default="")
    parser.add_argument("--out", default="reports/h3_runs/predictions.jsonl")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-cost-usd", type=float, default=5.0)
    parser.add_argument("--max-tool-rounds", type=int, default=6)
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    _load_env()
    dataset = [json.loads(line) for line in Path(args.dataset).read_text(encoding="utf-8").splitlines() if line.strip()]
    arms = [arm.strip() for arm in args.arms.split(",") if arm.strip()]
    conditions = [c.strip() for c in args.conditions.split(",") if c.strip()]

    if args.dry_run:
        prompts = {arm: system_prompt(arm) for arm in arms}
        payload = {
            "dataset": args.dataset, "items": len(dataset), "arms": {arm: len(ARM_TOOLS[arm]) for arm in arms},
            "conditions": conditions, "prompts_identical": len(set(prompts.values())) == 1,
            "system_prompt_leaks": [t for t in FORBIDDEN_IN_SYSTEM if t in prompts[arms[0]].lower()],
            "system_prompt_chars": len(prompts[arms[0]]),
            "tool_params_evaluate_evidence_readiness": sorted(
                (load_tool_schemas().get("evaluate_evidence_readiness", {}).get("properties") or {}).keys()),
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
    models = [parse_model(m.strip()) for m in args.models.split(",") if m.strip()]
    if not models:
        raise SystemExit("--models is required outside --dry-run")

    jobs = []
    for provider, model in models:
        for arm in arms:
            for condition in conditions:
                for request in requests_for(dataset, arm, condition):
                    if (model, arm, condition, request["item_id"]) in done:
                        continue
                    jobs.append((provider, model, request))
    print(f"jobs {len(jobs)} models {len(models)} dataset {len(dataset)} concurrency {args.concurrency}", flush=True)
    if not jobs:
        print(json.dumps({"written": 0, "spent_usd": 0.0, "out": str(out_path), "elapsed_s": 0}))
        return 0

    spent = 0.0
    written = 0
    started = time.time()
    stop = threading.Event()
    with out_path.open("a", encoding="utf-8") as sink, ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        for future in [pool.submit(run_one, provider, model, request, args.max_tool_rounds) for provider, model, request in jobs]:
            if stop.is_set():
                future.cancel()
                continue
            record = future.result()
            with _LOCK:
                sink.write(json.dumps(record, ensure_ascii=False) + "\n")
                sink.flush()
                written += 1
                spent += float(record.get("cost_usd") or 0.0)
                if written % 20 == 0:
                    print(f"progress {written}/{len(jobs)} spent {spent:.4f} elapsed {time.time()-started:.0f}s", flush=True)
                if spent > args.max_cost_usd:
                    print(f"cost budget reached spent {spent:.4f}", flush=True)
                    stop.set()
    print(json.dumps({"written": written, "spent_usd": round(spent, 4), "out": str(out_path), "elapsed_s": round(time.time() - started)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
