
"""Inspect AI adapter (UK AISI). Import is optional: the module loads without inspect_ai installed."""

from __future__ import annotations

import random
from typing import Any

from ..generators import clinical_triage, coa_analytics, eu_regulatory, heavy_metals_loq, stoichiometry
from ..verifier import verify_task

GENERATORS = [
    stoichiometry,
    heavy_metals_loq,
    eu_regulatory,
    coa_analytics,
    clinical_triage,
]

DATASET_NAME = "nutra_forensics_v1.0"


def build_records(n_per_family: int = 20, seed: int = 20261227):
    """Build a deterministic list of {id, input, target} records for Inspect AI."""
    records = []
    counter = 0
    for family_index, module in enumerate(GENERATORS, start=1):
        rng = random.Random(seed + family_index)
        for task in module.generate(rng, n_per_family):
            counter += 1
            records.append(
                {
                    "id": f"T{family_index}-{counter:04d}",
                    "input": task["prompt"],
                    "target": task["expected"],
                    "tolerance": task["tolerance"],
                    "task_type": task["task_type"],
                }
            )
    return records


def _load_records(path: str | None = None):
    import json

    if path is None:
        return build_records()
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def nfb_scorer(sample, target: str | None = None):
    """Scorer compatible with inspect_ai: compares the model output with the stored target."""
    import json

    target_obj = sample.target if target is None else target
    if isinstance(target_obj, str):
        try:
            target_obj = json.loads(target_obj)
        except ValueError:
            target_obj = {"verdict": target_obj}
    tolerance = getattr(sample, "metadata", {}).get("tolerance") if hasattr(sample, "metadata") else None
    outcome = verify_task({"expected": target_obj, "tolerance": tolerance}, sample.output.completion)
    return outcome["reward"]


try:  # pragma: no cover - exercised only when inspect_ai is installed by the user
    from inspect_ai import Task, task
    from inspect_ai.dataset import MemoryDataset, Sample
    from inspect_ai.scorer import Score, Target, accuracy, scorer, mean, stderr

    @task
    def nutra_forensics(n_per_family: int = 20, seed: int = 20261227) -> Task:
        """Procedural RLVR task over the five AP-M forensic families."""
        records = build_records(n_per_family=n_per_family, seed=seed)
        samples = [
            Sample(id=record["id"], input=record["input"], target=record["target"], metadata={"tolerance": record["tolerance"], "task_type": record["task_type"]})
            for record in records
        ]

        @scorer(metrics=[accuracy(), stderr(), mean()])
        def binary_verifier() -> Any:
            async def score(state, target: Target) -> Score:
                value = nfb_scorer(state, target)
                return Score(value=float(value), explanation="binary deterministic verification")

            return score

        return Task(dataset=MemoryDataset(samples), scorer=binary_verifier())

except ImportError:  # inspect_ai is an optional dependency
    inspect_ai = None
