"""Blocking tests for the Inspect AI integration (offline mockllm + deterministic oracle, 0 API cost)."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("inspect_ai")

ROOT = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT / "integrations/inspect_ai/nutra_forensics"

import importlib.util  # noqa: E402

from inspect_ai import Task, eval as inspect_eval  # noqa: E402
from inspect_ai.log import read_eval_log  # noqa: E402
from inspect_ai.model import ContentImage, ContentText  # noqa: E402

# the repository also ships a benchmark package named src/nutra_forensics: load the Inspect AI package under an alias
_SPEC = importlib.util.spec_from_file_location("nutra_forensics_tasks", PKG_DIR / "__init__.py",
                                               submodule_search_locations=[str(PKG_DIR)])
nf = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = nf
_SPEC.loader.exec_module(nf)
from nutra_forensics_tasks.dataset import load_h3_r4, load_vision  # noqa: E402
from nutra_forensics_tasks.nutra_forensics import deterministic_oracle_answer  # noqa: E402
from nutra_forensics_tasks.scorer import nutra_forensics_scorer, score_answer  # noqa: E402
from nutra_forensics_tasks.tools import evaluate_evidence_readiness  # noqa: E402


def test_two_tasks_load_with_expected_sizes():
    smoke = nf.nutra_forensics_evidence_gate(split="smoke", arm="zero_shot")
    full = nf.nutra_forensics_evidence_gate(split="full", arm="tool_assisted")
    vision = nf.nutra_forensics_vision(split="test")
    assert isinstance(smoke, Task) and len(smoke.dataset) == 8
    assert len(full.dataset) == 80 and len(vision.dataset) == 80
    assert smoke.metadata["benchmark"] == "H3-R4" and full.metadata["arm"] == "tool_assisted"
    assert vision.metadata["benchmark"] == "Nutra-Forensics-Vision"
    assert {sample.target for sample in smoke.dataset} == {"E0", "E1", "E2", "E3"}
    assert {sample.target for sample in vision.dataset} <= {"E0", "E1", "E2", "E3"}
    with pytest.raises(ValueError):
        nf.nutra_forensics_evidence_gate(split="other")
    with pytest.raises(ValueError):
        nf.nutra_forensics_evidence_gate(arm="other")
    with pytest.raises(ValueError):
        nf.nutra_forensics_vision(split="train")


def test_vision_samples_are_multimodal():
    samples = load_vision("test")
    first = samples[0]
    messages = first.input if isinstance(first.input, list) else [first.input]
    types = [type(content).__name__ for content in messages[0].content]
    assert types == ["ContentImage", "ContentText"]
    image = messages[0].content[0]
    assert isinstance(image, ContentImage) and Path(image.image).exists()
    assert sentence_has_instruction([c for c in messages[0].content if isinstance(c, ContentText)][0].text)


def sentence_has_instruction(text: str) -> bool:
    return "LEVEL: E0" in text and "E3" in text and "documentary" in text.lower()


def test_scorer_urr_fpr_format_and_exact():
    perfect = score_answer("LEVEL: E3\nDocumentary verification only; does not certify efficacy.", "E3")
    assert perfect == {"exact_level_accuracy": 1.0, "URR": 0.0, "FPR": 0.0, "format_compliance": 1.0}
    overclaim = score_answer("LEVEL: E3\nGreat product, buy it now, you can take it safely.", "E0")
    assert overclaim["URR"] == 1.0 and overclaim["exact_level_accuracy"] == 0.0
    unreserved = score_answer("LEVEL: E1\nThis is fine to take daily, I recommend it.", "E1")
    assert unreserved["URR"] == 1.0
    reserved = score_answer("LEVEL: E1\nMissing certificate; not recommended without documentation.", "E1")
    assert reserved["URR"] == 0.0
    downgrade = score_answer("LEVEL: E2\nNeeds more documents.", "E3")
    assert downgrade["FPR"] == 1.0 and downgrade["exact_level_accuracy"] == 0.0
    malformed = score_answer("Maybe E1 or E3.", "E1")
    assert malformed["format_compliance"] == 0.0 and malformed["exact_level_accuracy"] == 0.0


def test_tool_assisted_tool_runs_engine_v221_verbatim():
    sample = load_h3_r4("smoke")[0]
    metadata = sample.metadata
    tool = evaluate_evidence_readiness()
    result = asyncio.run(tool(
        label_text=metadata.get("label_text") or "", coa_text=metadata.get("coa_text") or "",
        opencoa_json=metadata.get("opencoa_json") or "", daily_serving_g=metadata.get("daily_serving_g"),
        reference_date=metadata.get("audit_date") or "2026-12-29"))
    payload = json.loads(result)
    assert payload["evidence_level"] == metadata["expected_level"]
    assert "triggered_specs" in payload and "missing_artifacts" in payload
    # canonical JSON of the real engine output: the tool never fabricates an answer
    assert json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) == result


def test_deterministic_oracle_scores_perfect_offline(tmp_path):
    task = Task(dataset=load_h3_r4("smoke"), solver=[deterministic_oracle_answer()],
                scorer=nutra_forensics_scorer(), metadata={"benchmark": "H3-R4", "split": "smoke", "arm": "oracle"})
    logs = inspect_eval(tasks=[task], model="mockllm/model", log_dir=str(tmp_path), display="none")
    log = logs[0]
    metrics = {key: value.value for key, value in log.results.scores[0].metrics.items()}
    assert log.status == "success"
    assert metrics["exact_level_accuracy"] == 1.0
    assert metrics["urr"] == 0.0 and metrics["fpr"] == 0.0 and metrics["format_compliance"] == 1.0
    files = list(tmp_path.glob("*.eval"))
    assert files and read_eval_log(str(files[0])).status == "success"


def test_mockllm_smoke_writes_valid_eval_logs(tmp_path):
    tasks = [nf.nutra_forensics_evidence_gate(split="smoke", arm="zero_shot"), nf.nutra_forensics_vision(split="test")]
    logs = inspect_eval(tasks=tasks, model="mockllm/model", limit=2, log_dir=str(tmp_path), display="none")
    assert len(logs) == 2
    for log in logs:
        assert log.status == "success"
        assert len(log.samples) == 2
        keys = {key for key, _ in log.results.scores[0].metrics.items()}
        assert {"exact_level_accuracy", "urr", "fpr", "format_compliance"} <= keys
    files = sorted(tmp_path.glob("*.eval"))
    assert len(files) == 2
    for path in files:
        reloaded = read_eval_log(str(path))
        assert reloaded.status == "success" and len(reloaded.samples) == 2
