import json
from pathlib import Path

import pytest

from nutra_forensics.verifier import verify_task

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets" / "v1.0" / "nutra_forensics_v1.0.jsonl"


def _model():
    from nutra_forensics.eval.runner import ToolAssistedModel

    try:
        return ToolAssistedModel()
    except RuntimeError:
        pytest.skip("acta-probata-mcp is not available in this environment")


def test_tool_assisted_mode_covers_the_six_task_types():
    model = _model()
    assert set(model.COVERED) == {"blend_bound", "capsule_fill", "loq_exposure", "mineral_ratio", "novel_food", "annex3"}


def test_tool_assisted_answers_match_the_canonical_answers():
    model = _model()
    rows = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    covered = [row for row in rows if row["task_type"] in model.COVERED]
    assert len(covered) == 240
    correct = 0
    misses = []
    for row in covered:
        reward = verify_task(row, model.answer(row))["reward"]
        correct += reward
        if reward < 1 and len(misses) < 3:
            misses.append((row["task_type"], row["expected"]))
    accuracy = correct / len(covered)
    assert accuracy >= 0.99, f"tool-assisted accuracy {accuracy:.3f}, misses {misses}"


def test_tool_assisted_answer_is_a_verdict_block():
    model = _model()
    rows = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    row = next(row for row in rows if row["task_type"] == "blend_bound")
    text = model.answer(row)
    assert text.startswith("<verdict>") and text.endswith("</verdict>")
    parsed = json.loads(text[len("<verdict>") : -len("</verdict>")])
    assert parsed == row["expected"]


def test_uncovered_task_types_return_an_empty_object():
    model = _model()
    rows = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    row = next(row for row in rows if row["task_type"] == "clinical_triage")
    assert model.answer(row) == "<verdict>{}</verdict>"
    assert verify_task(row, model.answer(row))["reward"] == 0.0
