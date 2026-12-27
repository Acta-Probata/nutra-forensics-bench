
"""Procedural RLVR environment: reset(seed) draws a task, step(text) returns a binary reward."""

from __future__ import annotations

import random
from typing import Any

from ..generators import clinical_triage, coa_analytics, eu_regulatory, heavy_metals_loq, stoichiometry
from ..verifier import verify_task

BUILDERS = {
    "T1": (stoichiometry, 1),
    "T2": (heavy_metals_loq, 2),
    "T3": (eu_regulatory, 3),
    "T4": (coa_analytics, 4),
    "T5": (clinical_triage, 5),
}


class RLVRTaskEnv:
    """Deterministic, dependency-free RLVR environment.

    reset(seed) builds a task from the family encoded in the seed when given as ``"T3:12345"``
    or from the integer seed modulo 5. step(response) returns (reward, info) and marks the episode
    done, as a single-turn environment.
    """

    def __init__(self, family: str | None = None):
        self.family = family
        self.task: dict[str, Any] | None = None
        self.done = True
        self._seed = None

    def families(self):
        return sorted(BUILDERS)

    def reset(self, seed: int | str | None = None):
        if isinstance(seed, str) and ":" in seed:
            family, raw = seed.split(":", 1)
            self.family = family
            seed_value = int(raw)
        elif seed is None:
            seed_value = random.randrange(1, 2**31)
        else:
            seed_value = int(seed)
        if self.family is None:
            self.family = sorted(BUILDERS)[seed_value % len(BUILDERS)]
        module, _ = BUILDERS[self.family]
        rng = random.Random(seed_value)
        tasks = module.generate(rng, 1)
        self.task = tasks[0]
        self._seed = seed_value
        self.done = False
        return {"prompt": self.task["prompt"], "family": self.family, "task_type": self.task["task_type"], "seed": seed_value}

    def step(self, response: str):
        if self.task is None or self.done:
            raise RuntimeError("reset() must be called before step().")
        outcome = verify_task(self.task, response)
        self.done = True
        info = {
            "reward": outcome["reward"],
            "diagnostics": outcome["diagnostics"],
            "expected": self.task["expected"],
            "seed": self._seed,
            "family": self.family,
            "task_type": self.task["task_type"],
        }
        return float(outcome["reward"]), info

    def close(self):
        self.task = None
        self.done = True
