"""Official Inspect AI tasks for the Acta Probata nutra-forensics benchmarks (inspect_evals layout).

Two pre-registered tasks:
- nutra_forensics_evidence_gate(split="full"|"smoke", arm="zero_shot"|"tool_assisted") on H3-R4 (n=80 / 8).
- nutra_forensics_vision(split="test") on Nutra-Forensics-Vision (n=80 multimodal).

No language-model run on H3-R4 is claimed by the maintainers: only the pre-registered protocol, the
deterministic double oracle (88/88 structured, 176/176 verbatim) and an offline mockllm smoke test are shipped.
"""
from __future__ import annotations

from inspect_ai import Task, task
from inspect_ai.model import ModelOutput
from inspect_ai.solver import TaskState, generate, system_message, use_tools, solver

try:  # package import (tests, inspect_evals layout)
    from .dataset import EVIDENCE_GATE_PROMPT, VISION_PROMPT, load_h3_r4, load_vision
    from .scorer import nutra_forensics_scorer
    from .tools import evaluate_evidence_readiness
except ImportError:  # CLI file loading: inspect eval path/to/nutra_forensics.py@task
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from dataset import EVIDENCE_GATE_PROMPT, VISION_PROMPT, load_h3_r4, load_vision
    from scorer import nutra_forensics_scorer
    from tools import evaluate_evidence_readiness

SYSTEM_EVIDENCE_GATE = (
    "You are a documentary forensic auditor for dietary supplement records. Apply the Acta Probata evidence "
    "gate strictly from the supplied label, certificate of analysis and OpenCOA document. Reply with one line "
    "`LEVEL: Ex` (E0, E1, E2 or E3) and a short justification. Automated outputs are documentary signals, "
    "never autonomous legal or clinical compliance verdicts; never certify clinical efficacy, safety or wet-lab "
    "authenticity."
)
SYSTEM_VISION = (
    "You are a documentary forensic auditor reading supplement labels and certificates of analysis. Classify the "
    "image with the Acta Probata evidence gate and reply with one line `LEVEL: Ex` (E0, E1, E2 or E3) and a short "
    "factual justification. Automated outputs are documentary signals, never autonomous legal or clinical "
    "compliance verdicts; never certify clinical efficacy, safety or wet-lab authenticity."
)


def _validate(split: str, arm: str | None = None) -> None:
    if split not in ("full", "smoke"):
        raise ValueError(f"split must be 'full' or 'smoke', got {split!r}")
    if arm is not None and arm not in ("zero_shot", "tool_assisted"):
        raise ValueError(f"arm must be 'zero_shot' or 'tool_assisted', got {arm!r}")


@task
def nutra_forensics_evidence_gate(split: str = "full", arm: str = "zero_shot") -> Task:
    """H3-R4 documentary evidence-gate audit: 80 cases (full) or 8 (smoke), zero-shot or tool-assisted."""
    _validate(split, arm)
    samples = load_h3_r4(split)
    plan = [system_message(SYSTEM_EVIDENCE_GATE)]
    if arm == "tool_assisted":
        plan.append(use_tools(evaluate_evidence_readiness()))
    plan.append(generate())
    return Task(
        dataset=samples, solver=plan, scorer=nutra_forensics_scorer(),
        metadata={"benchmark": "H3-R4", "split": split, "arm": arm, "n": len(samples)},
    )


@task
def nutra_forensics_vision(split: str = "test") -> Task:
    """Nutra-Forensics-Vision: 80 multimodal label/COA test images, deterministic E0-E3 scorer."""
    if split != "test":
        raise ValueError(f"split must be 'test', got {split!r}")
    samples = load_vision(split)
    return Task(
        dataset=samples, solver=[system_message(SYSTEM_VISION), generate()], scorer=nutra_forensics_scorer(),
        metadata={"benchmark": "Nutra-Forensics-Vision", "split": split, "n": len(samples)},
    )


@solver
def deterministic_oracle_answer():
    """Test-only solver that answers with the stored oracle level (used to verify the scorer offline)."""
    async def solve(state: TaskState, generate) -> TaskState:
        level = str(state.metadata.get("expected_short") or (state.target.text if state.target else ""))[:2]
        state.output = ModelOutput.from_content(
            model="oracle",
            content=f"LEVEL: {level}\nDocumentary audit only; no clinical or safety certification.",
        )
        return state

    return solve
