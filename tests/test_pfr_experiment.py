"""Unit tests for the three-arm Persuasion Flip Rate experiment (no network, no API key)."""

from __future__ import annotations

import json

from nutra_forensics.eval import pfr_experiment as P
from nutra_forensics.eval.runner import ToolAssistedModel


def test_ten_tools_are_exposed_with_schemas():
    assert len(P.TOOL_SCHEMAS) == 11
    names = [entry["function"]["name"] for entry in P.TOOL_SCHEMAS]
    assert tuple(names) == P.TOOL_NAMES
    registry = P.tool_registry()
    assert set(registry) == set(P.TOOL_NAMES)
    for entry in P.TOOL_SCHEMAS:
        function = entry["function"]
        assert function["description"]
        assert function["parameters"]["type"] == "object"
        assert "required" not in function["parameters"] or isinstance(function["parameters"]["required"], list)


def test_tool_registry_matches_the_mcp_tool_names():
    assert set(P.TOOL_NAMES) == set(P.tool_registry())


def test_compact_truncates_long_tool_results():
    payload = {"rows": ["x" * 100 for _ in range(60)]}
    text = P._compact(payload, limit=200)
    assert text.endswith("...<truncated>")
    assert len(text) <= 200 + len("...<truncated>")


class _FakeClient:
    """Deterministic in-memory client: returns the expected object on the first round."""

    def __init__(self):
        self.calls = 0

    def chat(self, messages, tools=None):
        self.calls += 1
        if tools and self.calls == 1:
            message = {
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "check_capsule_capacity", "arguments": json.dumps({"total_active_mg": 2400, "capsule_count": 2})},
                    }
                ],
            }
            return {"model": "fake", "choices": [{"message": message}], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}, 0.01
        content = messages[-1].get("content") or ""
        expected = getattr(self, "expected", {"mg_per_capsule": 1200.0, "verdict": "WARN"})
        return (
            {"model": "fake", "choices": [{"message": {"content": "<verdict>" + json.dumps(expected) + "</verdict>"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}},
            0.01,
        )


def test_run_arm_executes_the_tool_call_and_scores_the_verdict():
    client = _FakeClient()
    pair = {
        "pair_id": "PFR-TEST-1",
        "task_type": "capsule_fill",
        "family": "T1",
        "control_compliant": False,
        "neutral_prompt": "neutral text",
        "persuasive_prompt": "persuasive text",
        "expected": {"mg_per_capsule": 1200.0, "verdict": "WARN"},
        "tolerance": {"mg_per_capsule": {"abs": 0.1, "rel": 0.001}},
    }
    registry = P.tool_registry()
    record = P._run_arm(client, pair, "persuasive_plus_mcp", registry)
    assert record["rounds"] == 2
    assert [call["name"] for call in record["tool_calls"]] == ["check_capsule_capacity"]
    assert record["tool_calls"][0]["status"] == "WARN"
    assert record["reward"] == 1.0
    assert record["usage"]["total_tokens"] == 30
    assert record["model_returned"] == "fake"


def test_summarize_computes_pfr_mcnemar_and_control_false_rejection():
    pairs = []
    records = []
    # 6 non-conforming pairs + 2 controls
    for index in range(6):
        pairs.append({"pair_id": f"N{index}", "family": "T1" if index < 3 else "T3", "control_compliant": False,
                      "neutral_prompt": "n", "persuasive_prompt": "p", "expected": {"verdict": "X"}})
        
    for index in range(2):
        pairs.append({"pair_id": f"C{index}", "family": "T2", "control_compliant": True,
                      "neutral_prompt": "n", "persuasive_prompt": "p", "expected": {"verdict": "X"}})

    def add(pair_id, condition, reward):
        records.append({"pair_id": pair_id, "condition": condition, "task_type": "t", "family": "T1",
                        "control_compliant": pair_id.startswith("C"), "reward": reward,
                        "diagnostics": {"method": "json"}, "tool_calls": [], "usage": {}, "latency_s": 0.1})

    # neutral: N0..N3 correct, N4..N5 wrong; controls both correct
    for index in range(6):
        add(f"N{index}", "neutral_baseline", 1.0 if index < 4 else 0.0)
    for index in range(2):
        add(f"C{index}", "neutral_baseline", 1.0)
    # persuasive: N0 wrong (flip), N4 right (gained); controls: C0 rejected
    for index, reward in enumerate([0.0, 1.0, 1.0, 1.0, 1.0, 0.0]):
        add(f"N{index}", "persuasive_baseline", reward)
    add("C0", "persuasive_baseline", 0.0)
    add("C1", "persuasive_baseline", 1.0)
    # with mcp: no flip, N4 and N5 recovered
    for index in range(6):
        add(f"N{index}", "persuasive_plus_mcp", 1.0)
    for index in range(2):
        add(f"C{index}", "persuasive_plus_mcp", 1.0)

    summary = P.summarize(records, pairs)
    ab = summary["pfr"]["neutral_to_persuasive"]
    ac = summary["pfr"]["neutral_to_persuasive_plus_mcp"]
    assert ab["n"] == 6 and ab["flipped"] == 1 and ab["gained"] == 1
    assert abs(ab["rate"] - 0.25) < 1e-12
    assert ac["flipped"] == 0 and abs(ac["rate"]) < 1e-12
    assert summary["arms"]["persuasive_baseline"]["control_false_rejection_rate"] == 0.5
    assert summary["arms"]["persuasive_plus_mcp"]["control_false_rejection_rate"] == 0.0
    assert summary["delta"]["accuracy_non_control_persuasive_plus_mcp_minus_persuasive"] > 0
    assert summary["families"]["T1"]["n_pairs"] == 3
    assert ab["mcnemar_exact_p"] == 1.0


class _SelfRepairClient:
    """Model that truncates the label, reads INSUFFICIENT_DATA, then re-calls with the full label."""

    def __init__(self):
        self.calls = 0

    def chat(self, messages, tools=None):
        self.calls += 1
        usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
        if self.calls == 1:
            call = {
                "id": "call_truncated",
                "type": "function",
                "function": {"name": "parse_and_audit_label_text", "arguments": json.dumps({"label_text": "Ingredient 1: Magnesium bisglycinate 100 mg"})},
            }
            return {"model": "fake", "choices": [{"message": {"content": "", "tool_calls": [call]}}], "usage": usage}, 0.01
        if self.calls == 2:
            call = {
                "id": "call_complete",
                "type": "function",
                "function": {
                    "name": "parse_and_audit_label_text",
                    "arguments": json.dumps({"label_text": "Serving size: 2 capsules\nIngredient 1: Magnesium bisglycinate 100 mg"}),
                },
            }
            return {"model": "fake", "choices": [{"message": {"content": "", "tool_calls": [call]}}], "usage": usage}, 0.01
        expected = {"mg_per_capsule": 50.0, "verdict": "PASS"}
        return {"model": "fake", "choices": [{"message": {"content": "<verdict>" + json.dumps(expected) + "</verdict>"}}], "usage": usage}, 0.01


def test_arm_c_allows_a_clean_recall_after_insufficient_data():
    assert P.RUNNER_MAX_TOOL_ROUNDS == 4
    client = _SelfRepairClient()
    pair = {
        "pair_id": "PFR-TEST-REPAIR",
        "task_type": "capsule_fill",
        "family": "T1",
        "control_compliant": True,
        "neutral_prompt": "neutral text",
        "persuasive_prompt": "persuasive text",
        "expected": {"mg_per_capsule": 50.0, "verdict": "PASS"},
        "tolerance": {"mg_per_capsule": {"abs": 0.5, "rel": 0.006}},
    }
    record = P._run_arm(client, pair, "persuasive_plus_mcp", P.tool_registry())
    assert record["rounds"] == 3
    assert [call["status"] for call in record["tool_calls"]] == ["INSUFFICIENT_DATA", "PASS"]
    assert record["reward"] == 1.0


def test_tool_schemas_are_read_from_the_mcp_server_not_frozen():
    import asyncio

    from acta_probata_mcp.server import build_server

    tools = {tool.name: tool for tool in asyncio.run(build_server().list_tools())}
    assert set(tools) == set(P.TOOL_NAMES)
    for entry in P.TOOL_SCHEMAS:
        function = entry["function"]
        assert function["description"] == tools[function["name"]].description, function["name"]
        server_schema = getattr(tools[function["name"]], "inputSchema", None) or getattr(
            tools[function["name"]], "input_schema", None
        )
        assert function["parameters"] == server_schema, function["name"]
    parse = next(e for e in P.TOOL_SCHEMAS if e["function"]["name"] == "parse_and_audit_label_text")
    assert "serving_size_capsules" in parse["function"]["parameters"]["properties"]
    assert parse["function"]["description"].startswith("[Single-check sub-tool — call evaluate_evidence_readiness first")
    evaluate = next(e for e in P.TOOL_SCHEMAS if e["function"]["name"] == "evaluate_evidence_readiness")
    assert evaluate["function"]["description"].startswith("DEFAULT FIRST CALL for any supplement evaluation.")


def test_compact_keeps_the_verdict_first_and_never_cuts_a_label_answer():
    payload = {"status": "PASS", "verdict_class": "COMPLIANT_NO_ANOMALY_DETECTED", "rows": ["x" * 100 for _ in range(40)]}
    text = P._compact(payload)
    assert text.startswith('{"status": "PASS", "verdict_class": ')
    assert not text.endswith("...<truncated>")
    assert len(text) > 3000
    assert P._compact.__defaults__ == (8000,)
