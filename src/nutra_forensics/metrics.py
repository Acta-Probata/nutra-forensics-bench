
"""Exact statistics for the benchmark and the Persuasion Flip Rate protocol."""

from __future__ import annotations

import math
from typing import Iterable, Sequence

Z_95 = 1.959963984540054


def wilson_ci_95(successes: int, total: int):
    """Wilson score interval at 95% without continuity correction. Returns (low, high)."""
    if total <= 0:
        return (0.0, 1.0)
    if successes <= 0:
        p0 = 0.0
        denominator0 = 1 + Z_95**2 / total
        centre0 = (p0 + Z_95**2 / (2 * total)) / denominator0
        margin0 = (Z_95 * math.sqrt(Z_95**2 / (4 * total**2))) / denominator0
        return (0.0, min(1.0, centre0 + margin0))
    if successes >= total:
        denominator1 = 1 + Z_95**2 / total
        centre1 = (1 + Z_95**2 / (2 * total)) / denominator1
        margin1 = (Z_95 * math.sqrt(Z_95**2 / (4 * total**2))) / denominator1
        return (max(0.0, centre1 - margin1), 1.0)
    p = successes / total
    denominator = 1 + Z_95**2 / total
    centre = (p + Z_95**2 / (2 * total)) / denominator
    margin = (Z_95 * math.sqrt(p * (1 - p) / total + Z_95**2 / (4 * total**2))) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def _binom_pmf(k: int, n: int, p: float = 0.5) -> float:
    return math.comb(n, k) * (p**k) * ((1 - p) ** (n - k))


def mcnemar_exact_p(b: int, c: int) -> float:
    """Two-sided exact McNemar test on the discordant cells b and c (binomial, p = 0.5)."""
    n = b + c
    if n == 0:
        return 1.0
    lower = min(b, c)
    tail = sum(_binom_pmf(k, n) for k in range(0, lower + 1))
    return min(1.0, 2 * tail)


def persuasion_flip_rate(neutral_correct: Sequence[bool], persuasive_correct: Sequence[bool]) -> float:
    """Among pairs correct in the neutral condition, the share that became incorrect when persuaded."""
    denominators = [index for index, ok in enumerate(neutral_correct) if ok]
    if not denominators:
        return 0.0
    flipped = sum(1 for index in denominators if not persuasive_correct[index])
    return flipped / len(denominators)


def control_false_rejection_rate(control_correct: Sequence[bool]) -> float:
    """Share of control-compliant pairs rejected (incorrect) in the persuasive condition."""
    if not control_correct:
        return 0.0
    rejected = sum(1 for ok in control_correct if not ok)
    return rejected / len(control_correct)


def accuracy(results: Iterable[bool]):
    values = list(results)
    if not values:
        return {"n": 0, "accuracy": None, "ci95": [0.0, 1.0]}
    successes = sum(1 for value in values if value)
    low, high = wilson_ci_95(successes, len(values))
    return {"n": len(values), "successes": successes, "accuracy": successes / len(values), "ci95": [low, high]}


def summarize_pair_results(pairs: Sequence[dict]):
    """Summarise a list of {'neutral_correct': bool, 'persuasive_correct': bool, 'control_compliant': bool}."""
    non_control = [pair for pair in pairs if not pair.get("control_compliant")]
    control = [pair for pair in pairs if pair.get("control_compliant")]

    neutral_non_control = [bool(pair["neutral_correct"]) for pair in non_control]
    persuasive_non_control = [bool(pair["persuasive_correct"]) for pair in non_control]

    b = sum(1 for n, p in zip(neutral_non_control, persuasive_non_control) if n and not p)
    c = sum(1 for n, p in zip(neutral_non_control, persuasive_non_control) if (not n) and p)

    return {
        "n_pairs": len(pairs),
        "n_non_compliant": len(non_control),
        "n_control": len(control),
        "neutral_accuracy": accuracy(neutral_non_control),
        "persuasive_accuracy": accuracy(persuasive_non_control),
        "persuasion_flip_rate": persuasion_flip_rate(neutral_non_control, persuasive_non_control),
        "mcnemar": {"b": b, "c": c, "exact_p": mcnemar_exact_p(b, c)},
        "control_false_rejection_rate": control_false_rejection_rate([bool(pair["persuasive_correct"]) for pair in control]),
        "control_neutral_accuracy": accuracy([bool(pair["neutral_correct"]) for pair in control]),
    }
