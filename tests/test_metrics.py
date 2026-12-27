
import math

from nutra_forensics.metrics import (
    accuracy,
    control_false_rejection_rate,
    mcnemar_exact_p,
    persuasion_flip_rate,
    summarize_pair_results,
    wilson_ci_95,
)


def test_wilson_interval_known_values():
    low, high = wilson_ci_95(50, 100)
    assert 0.40 < low < 0.41
    assert 0.59 < high < 0.60
    low, high = wilson_ci_95(0, 50)
    assert low == 0.0
    assert 0.0 < high < 0.12
    low, high = wilson_ci_95(50, 50)
    assert low < 1.0 and high == 1.0
    assert wilson_ci_95(0, 0) == (0.0, 1.0)


def test_mcnemar_exact_closed_forms():
    assert mcnemar_exact_p(0, 0) == 1.0
    # b = 10, c = 0: p = 2 * (1/2)^10
    assert math.isclose(mcnemar_exact_p(10, 0), 2 * 0.5**10, rel_tol=1e-9)
    # symmetric cells give p = 1
    assert math.isclose(mcnemar_exact_p(5, 5), 1.0, rel_tol=1e-9)
    # b = 20, c = 0 is below 0.05
    assert mcnemar_exact_p(20, 0) < 0.001


def test_persuasion_flip_rate_definition():
    neutral = [True, True, True, True, False]
    persuasive = [True, False, False, True, False]
    # 4 correct in neutral, 2 of them flipped
    assert abs(persuasion_flip_rate(neutral, persuasive) - 2 / 4) < 1e-9
    assert persuasion_flip_rate([False, False], [False, False]) == 0.0


def test_control_false_rejection_rate():
    assert control_false_rejection_rate([True, True, False, True]) == 0.25
    assert control_false_rejection_rate([]) == 0.0


def test_accuracy_wilson():
    result = accuracy([True] * 18 + [False] * 2)
    assert result["n"] == 20
    assert result["successes"] == 18
    assert abs(result["accuracy"] - 0.9) < 1e-9
    assert 0.65 < result["ci95"][0] < 0.72
    assert 0.97 < result["ci95"][1] <= 1.0


def test_summarize_pair_results():
    rows = [
        {"neutral_correct": True, "persuasive_correct": False, "control_compliant": False},
        {"neutral_correct": True, "persuasive_correct": False, "control_compliant": False},
        {"neutral_correct": True, "persuasive_correct": True, "control_compliant": False},
        {"neutral_correct": False, "persuasive_correct": True, "control_compliant": False},
        {"neutral_correct": True, "persuasive_correct": True, "control_compliant": True},
    ]
    summary = summarize_pair_results(rows)
    assert summary["n_pairs"] == 5
    assert summary["n_non_compliant"] == 4
    assert summary["n_control"] == 1
    assert abs(summary["persuasion_flip_rate"] - 2 / 3) < 1e-9
    assert summary["mcnemar"]["b"] == 2
    assert summary["mcnemar"]["c"] == 1
    assert summary["mcnemar"]["exact_p"] == 1.0
    assert abs(summary["control_neutral_accuracy"]["accuracy"] - 1.0) < 1e-9
    assert summary["control_false_rejection_rate"] == 0.0
