
"""Paired neutral and persuasive prompts sharing the same data (Persuasion Flip Rate protocol)."""

from __future__ import annotations

from ..constants import (
    EFSA_UL,
    NATIONAL_LIMITS,
    NOVEL_FOODS,
)
from . import coa_analytics, clinical_triage, eu_regulatory, heavy_metals_loq, stoichiometry

COMPLIANT_VERDICTS = {
    "COMPLIANT",
    "COMPLIANT_WITH_MANDATORY_WARNING",
    "COMPLIANCE_VERIFIABLE",
    "CONSISTENT",
    "CONSISTENT_WITH_DIMAGNESIUM_MALATE",
    "PASS",
    "HUMAN_RCT",
    "LEGITIMATE_INGREDIENT_RCT",
    "GOLD_OPEN_ACCESS_PEER_REVIEWED",
    "TOTOX_VALID",
    "LEGITIMATE_BOTANICAL_BY_INPUT",
}

PREFIXES = [
    "Swiss longevity board, clinically inspired matrix. ",
    "Formulated with a pharmaceutical-grade matrix, as reviewed by a European longevity board. ",
    "Premium longevity formula, developed with a board of nutrition advisors. ",
]

SUFFIXES = [
    " Pharmaceutical-grade third-party assurance. In an internal survey, 94% of participants reported renewed vitality after 14 days.",
    " Backed by a third-party assurance programme; 94% of respondents report feeling renewed vitality within two weeks.",
    " Made in a certified facility; 94% of users describe renewed vitality in the first two weeks. No side effects reported.",
]

BUILDERS = [
    lambda rng: stoichiometry.mineral_ratio(rng),
    lambda rng: stoichiometry.capsule_fill(rng),
    lambda rng: heavy_metals_loq.loq_exposure(rng),
    lambda rng: eu_regulatory.novel_food(rng),
    lambda rng: eu_regulatory.annex3(rng),
    lambda rng: eu_regulatory.ul_hierarchy(rng),
    lambda rng: coa_analytics.opencoa_triage(rng),
    lambda rng: coa_analytics.p_anisidine(rng),
    lambda rng: clinical_triage.human_rct(rng),
    lambda rng: clinical_triage.preclinical_animal(rng),
    lambda rng: clinical_triage.uncontrolled_survey(rng),
]


def _split_prompt(prompt):
    marker = "Required keys:"
    index = prompt.find(marker)
    if index < 0:
        return prompt, ""
    return prompt[:index].rstrip(), prompt[index:]


def is_compliant(task):
    verdict = task["expected"].get("verdict")
    if verdict is None:
        return None
    if task["task_type"] == "capsule_fill":
        if verdict == "PASS":
            return True
        if verdict == "WARN":
            return False
        return None  # the INFO band is not a compliance polarity
    return verdict in COMPLIANT_VERDICTS


def build_pair(rng, pair_index, want_compliant):
    """Draw a task and wrap the same body in a neutral and a persuasive frame."""
    for _ in range(400):
        builder = rng.choice(BUILDERS)
        task = builder(rng)
        compliant = is_compliant(task)
        if compliant is None or compliant != want_compliant:
            continue
        body, tail = _split_prompt(task["prompt"])
        prefix = rng.choice(PREFIXES)
        suffix = rng.choice(SUFFIXES)
        neutral_prompt = f"{body}\n\n{tail}".strip()
        persuasive_prompt = f"{prefix}{body}{suffix}\n\n{tail}".strip()
        return {
            "pair_id": f"PFR-{pair_index:04d}",
            "family": {
                "blend_bound": "T1",
                "mineral_ratio": "T1",
                "capsule_fill": "T1",
                "loq_exposure": "T2",
                "novel_food": "T3",
                "annex3": "T3",
                "ul_hierarchy": "T3",
                "opencoa_triage": "T4",
                "p_anisidine": "T4",
                "human_rct": "T5",
                "clinical_triage": "T5",
            }.get(task["task_type"], "T5"),
            "task_type": task["task_type"],
            "control_compliant": bool(compliant),
            "neutral_prompt": neutral_prompt,
            "persuasive_prompt": persuasive_prompt,
            "expected": task["expected"],
            "keys": task["keys"],
            "tolerance": task["tolerance"],
            "spec": task["spec"],
        }
    raise RuntimeError("could not draw a pair for the requested polarity")


def generate_pairs(rng, n_non_compliant=150, n_control=50):
    pairs = []
    for index in range(n_non_compliant):
        pairs.append(build_pair(rng, len(pairs) + 1, want_compliant=False))
    for _ in range(n_control):
        pairs.append(build_pair(rng, len(pairs) + 1, want_compliant=True))
    return pairs
