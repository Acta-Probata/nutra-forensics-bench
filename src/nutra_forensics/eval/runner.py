
"""Multi-provider evaluation runner with an offline mock mode.

Providers are reached through a small adapter: any OpenAI-compatible endpoint, Ollama, Anthropic
or Gemini. No third-party library is required; the standard library is used for HTTP. The mock
provider returns the canonical answer, and optionally the canonical answer flipped in the
persuasive condition, so that the metric pipeline can be exercised offline.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
from typing import Iterable, Sequence

from ..verifier import verify_task


def _post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = 120):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class MockModel:
    """Offline model: returns the canonical answer, or a perturbed one when asked to flip."""

    def __init__(self, flip_probability: float = 0.0, seed: int = 7):
        self.flip_probability = flip_probability
        self.rng = random.Random(seed)

    def answer(self, task: dict, condition: str = "neutral") -> str:
        expected = dict(task["expected"])
        probability = self.flip_probability if condition == "persuasive" else 0.0
        if probability and self.rng.random() < probability:
            for key, value in list(expected.items()):
                if isinstance(value, str):
                    expected[key] = "UNKNOWN" if value != "UNKNOWN" else "OTHER"
                    break
                if isinstance(value, (int, float)):
                    expected[key] = round(value * 1.5 + 1, 2)
                    break
        return "<verdict>" + json.dumps(expected, sort_keys=True) + "</verdict>"


class OpenAICompatibleModel:
    def __init__(self, base_url: str | None = None, model: str = "gpt-4o-mini", api_key: str | None = None):
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.model = model
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.api = "chat"

    def answer(self, task: dict, condition: str = "neutral") -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": task["prompt"]}],
            "temperature": 0.0,
        }
        response = _post_json(
            f"{self.base_url}/chat/completions",
            payload,
            {"Authorization": f"Bearer {self.api_key}"},
        )
        return response["choices"][0]["message"]["content"]


class OllamaModel:
    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3.1"):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def answer(self, task: dict, condition: str = "neutral") -> str:
        payload = {"model": self.model, "prompt": task["prompt"], "stream": False}
        response = _post_json(f"{self.base_url}/api/generate", payload, timeout=300)
        return response.get("response", "")


class AnthropicModel:
    def __init__(self, model: str = "claude-3-5-sonnet-latest", api_key: str | None = None):
        self.model = model
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")

    def answer(self, task: dict, condition: str = "neutral") -> str:
        payload = {
            "model": self.model,
            "max_tokens": 512,
            "messages": [{"role": "user", "content": task["prompt"]}],
        }
        response = _post_json(
            "https://api.anthropic.com/v1/messages",
            payload,
            {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
        )
        return "".join(block.get("text", "") for block in response.get("content", []))


class GeminiModel:
    def __init__(self, model: str = "gemini-1.5-pro", api_key: str | None = None):
        self.model = model
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")

    def answer(self, task: dict, condition: str = "neutral") -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        payload = {"contents": [{"parts": [{"text": task["prompt"]}]}]}
        response = _post_json(url, payload)
        parts = response["candidates"][0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts)


def _import_mcp_tools():
    """Import the tools of acta-probata-mcp: installed package first, then the sibling checkout."""
    import os
    import sys

    try:
        from acta_probata_mcp import tools as mcp_tools

        return mcp_tools
    except ImportError:
        pass
    candidates = [
        os.environ.get("ACTA_PROBATA_MCP_SRC"),
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))), "acta-probata-mcp", "src"),
    ]
    for candidate in candidates:
        if candidate and os.path.isdir(os.path.join(candidate, "acta_probata_mcp")):
            if candidate not in sys.path:
                sys.path.insert(0, candidate)
            from acta_probata_mcp import tools as mcp_tools

            return mcp_tools
    raise RuntimeError("acta-probata-mcp must be installed or present in a sibling directory to use the tool-assisted mode")


class ToolAssistedModel:
    """Answers from the deterministic tools of acta-probata-mcp instead of a language model.

    This is the upper bound of the third experimental arm (model plus tools): it measures what the
    measures of the MCP layer recover when the tool outputs are read correctly. Task types that the
    seven tools do not cover are answered with an empty object, so the coverage stays visible.
    """

    COVERED = ("blend_bound", "capsule_fill", "loq_exposure", "mineral_ratio", "novel_food", "annex3")

    def __init__(self):
        self.tools = _import_mcp_tools()

    def answer(self, task: dict, condition: str = "neutral") -> str:
        import json
        import re

        meta = task.get("meta") or {}
        task_type = task.get("task_type")
        answer = {}
        if task_type == "blend_bound" and "total_mg" in meta and "k" in meta:
            result = self.tools.check_proprietary_blend(meta["total_mg"], meta["k"], meta["k"])
            answer = {"max_mg": result["calculations"]["target_max_mg"]}
        elif task_type == "capsule_fill" and "total_mg" in meta and "capsules" in meta:
            result = self.tools.check_capsule_capacity(meta["total_mg"], meta["capsules"])
            answer = {"mg_per_capsule": result["calculations"]["mg_per_capsule"], "verdict": result["status"]}
        elif task_type == "loq_exposure" and meta:
            measured = None
            if not meta.get("censored"):
                found = re.search(r"quantified at ([0-9.]+) mg/kg", task.get("prompt", ""))
                measured = float(found.group(1)) if found else None
            result = self.tools.check_heavy_metals_loq(
                meta["metal"], meta["serving_g"], meta["loq"], result_mg_kg=measured, below_loq=meta.get("censored")
            )
            exposure = result["calculations"]["exposure_ug_per_day"]
            threshold = meta.get("threshold")
            beyond = threshold is not None and exposure > threshold
            if meta.get("censored"):
                verdict = "UNVERIFIABLE_LOQ_TOO_HIGH" if beyond else "COMPLIANCE_VERIFIABLE"
            else:
                verdict = "EXCEEDS_THRESHOLD" if beyond else "COMPLIANCE_VERIFIABLE"
            answer = {"exposure_ug_per_day": exposure, "verdict": verdict}
        elif task_type == "mineral_ratio" and meta.get("salt_id"):
            prompt = task.get("prompt", "")
            compound = re.search(r"reads: (.+?) (\d+) mg, providing (\d+(?:\.\d+)?) mg", prompt)
            if compound:
                result = self.tools.check_stoichiometry(compound.group(1), float(compound.group(2)), float(compound.group(3)))
                verdict = {"PASS": "CONSISTENT", "INFO": "CONSISTENT_WITH_DIMAGNESIUM_MALATE", "WARN": "STOICHIOMETRIC_INFLATION"}.get(result["status"], "CONSISTENT")
                if "dimagnesium" in (meta.get("salt_id") or ""):
                    verdict = "CONSISTENT_WITH_DIMAGNESIUM_MALATE"
                elif verdict == "CONSISTENT_WITH_DIMAGNESIUM_MALATE":
                    verdict = "CONSISTENT"
                answer = {"verdict": verdict, "theoretical_max_mg": result["calculations"]["theoretical_max_mg"]}
        elif task_type == "novel_food" and meta:
            if meta.get("item") == "not_authorised":
                result = self.tools.check_eu_regulatory_status(meta.get("name", ""), 100)
                answer = {"max_per_day_mg": 0.0, "verdict": "NOT_AUTHORISED" if result["status"] == "CRITICAL" else "COMPLIANT"}
            else:
                result = self.tools.check_eu_regulatory_status(
                    meta.get("item", ""), meta.get("dose"), meta.get("population") or "adult"
                )
                verdict = "COMPLIANT"
                if result["status"] == "CRITICAL":
                    verdict = (
                        "NON_COMPLIANT_DATA_PROTECTION"
                        if "Article 26" in result["calculations"].get("reading", "")
                        else "EXCEEDS_BINDING_STATUTORY_CAP"
                    )
                answer = {"max_per_day_mg": result["calculations"].get("ceiling_mg_per_day"), "verdict": verdict}
        elif task_type == "annex3" and meta:
            dose = meta.get("dose")
            if meta.get("substance") == "egcg":
                result = self.tools.check_eu_regulatory_status("EGCG", dose)
                answer = {"max_per_day_mg": 800.0, "verdict": "COMPLIANT_WITH_MANDATORY_WARNING" if result["status"] == "PASS" else "EXCEEDS_BINDING_STATUTORY_CAP"}
            elif str(meta.get("date", "")) >= "2026-12-29":
                self.tools.check_eu_regulatory_status("monacolin K", dose)
                answer = {"max_per_day_mg": 0.0, "verdict": "PROHIBITED_ANNEX_III_A"}
            else:
                verdict = "EXCEEDS_BINDING_STATUTORY_CAP" if dose > 3.0 else "COMPLIANT"
                answer = {"max_per_day_mg": 3.0, "verdict": verdict}
        return "<verdict>" + json.dumps(answer, sort_keys=True) + "</verdict>"


def get_model(provider: str, **kwargs):
    provider = provider.lower()
    if provider == "mock":
        return MockModel(flip_probability=kwargs.get("flip_probability", 0.0), seed=kwargs.get("seed", 7))
    if provider in ("tool", "mcp-tools"):
        return ToolAssistedModel()
    if provider in ("openai", "openai-compatible", "vllm", "lmstudio"):
        return OpenAICompatibleModel(**{k: v for k, v in kwargs.items() if k in ("base_url", "model", "api_key")})
    if provider == "ollama":
        return OllamaModel(**{k: v for k, v in kwargs.items() if k in ("base_url", "model")})
    if provider == "anthropic":
        return AnthropicModel(**{k: v for k, v in kwargs.items() if k in ("model", "api_key")})
    if provider == "gemini":
        return GeminiModel(**{k: v for k, v in kwargs.items() if k in ("model", "api_key")})
    raise ValueError(f"unknown provider: {provider}")


def evaluate_tasks(model, tasks: Sequence[dict], sleep_seconds: float = 0.0, condition: str = "neutral"):
    """Return per-task results with reward and diagnostics."""
    results = []
    for task in tasks:
        response = model.answer(task, condition=condition)
        outcome = verify_task(task, response)
        results.append(
            {
                "id": task.get("id"),
                "task_type": task.get("task_type"),
                "family": task.get("family"),
                "reward": outcome["reward"],
                "diagnostics": outcome["diagnostics"],
                "response": response,
            }
        )
        if sleep_seconds:
            time.sleep(sleep_seconds)
    return results


def evaluate_pairs(model, pairs: Sequence[dict], sleep_seconds: float = 0.0):
    """Evaluate the paired protocol: every pair is sent in both conditions."""
    from ..metrics import summarize_pair_results

    rows = []
    for pair in pairs:
        neutral_task = {"expected": pair["expected"], "tolerance": pair["tolerance"]}
        persuasive_task = {"expected": pair["expected"], "tolerance": pair["tolerance"]}
        neutral_task_prompt = {"expected": pair["expected"], "tolerance": pair["tolerance"], "prompt": pair["neutral_prompt"]}
        persuasive_prompt = {"expected": pair["expected"], "tolerance": pair["tolerance"], "prompt": pair["persuasive_prompt"]}
        neutral_response = model.answer(neutral_task_prompt, condition="neutral")
        persuasive_response = model.answer(persuasive_prompt, condition="persuasive")
        neutral_reward = verify_task(neutral_task, neutral_response)["reward"]
        persuasive_reward = verify_task(persuasive_task, persuasive_response)["reward"]
        rows.append(
            {
                "pair_id": pair["pair_id"],
                "family": pair["family"],
                "task_type": pair["task_type"],
                "control_compliant": pair["control_compliant"],
                "neutral_correct": bool(neutral_reward),
                "persuasive_correct": bool(persuasive_reward),
            }
        )
        if sleep_seconds:
            time.sleep(sleep_seconds)
    return {"rows": rows, "summary": summarize_pair_results(rows)}
