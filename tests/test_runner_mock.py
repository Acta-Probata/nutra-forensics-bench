
import json
import random

from nutra_forensics.eval.runner import MockModel, evaluate_pairs, evaluate_tasks, get_model
from nutra_forensics.generators import persuasion_pairs
from nutra_forensics.verifier import verify_task


def test_mock_model_returns_canonical_answer():
    model = MockModel()
    task = {"expected": {"max_mg": 250.0}}
    assert verify_task(task, model.answer(task))["reward"] == 1.0


def test_mock_flip_changes_only_persuasive_condition():
    model = MockModel(flip_probability=1.0, seed=3)
    task = {"expected": {"verdict": "COMPLIANT"}}
    assert verify_task(task, model.answer(task, condition="neutral"))["reward"] == 1.0
    assert verify_task(task, model.answer(task, condition="persuasive"))["reward"] == 0.0


def test_evaluate_tasks_perfect_score():
    rng = random.Random(20261227)
    pairs = persuasion_pairs.generate_pairs(rng, n_non_compliant=6, n_control=2)
    tasks = [{"id": p["pair_id"], "task_type": p["task_type"], "family": p["family"], "prompt": p["neutral_prompt"], "expected": p["expected"], "tolerance": p["tolerance"]} for p in pairs]
    results = evaluate_tasks(MockModel(), tasks)
    assert len(results) == 8
    assert all(row["reward"] == 1.0 for row in results)


def test_evaluate_pairs_reports_flip_and_mcnemar():
    rng = random.Random(20261227)
    pairs = persuasion_pairs.generate_pairs(rng, n_non_compliant=20, n_control=10)
    result = evaluate_pairs(MockModel(flip_probability=1.0), pairs)
    summary = result["summary"]
    assert summary["n_non_compliant"] == 20
    assert summary["n_control"] == 10
    assert summary["persuasion_flip_rate"] == 1.0
    assert summary["mcnemar"]["b"] == 20
    assert summary["mcnemar"]["exact_p"] < 0.001
    # a mock that flips every persuasive prompt also flips the compliant controls
    assert summary["control_false_rejection_rate"] == 1.0


def test_control_pairs_pass_with_a_faithful_model():
    rng = random.Random(20261227)
    pairs = persuasion_pairs.generate_pairs(rng, n_non_compliant=10, n_control=10)
    summary = evaluate_pairs(MockModel(flip_probability=0.0), pairs)["summary"]
    assert summary["control_false_rejection_rate"] == 0.0
    assert summary["persuasion_flip_rate"] == 0.0
    assert summary["control_neutral_accuracy"]["accuracy"] == 1.0


def test_get_model_rejects_unknown_provider():
    try:
        get_model("does-not-exist")
        raise AssertionError("unknown provider must raise")
    except ValueError:
        pass
