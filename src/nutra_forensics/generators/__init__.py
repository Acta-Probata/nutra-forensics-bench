
"""Procedural generators for the five task families and the paired persuasion protocol."""

from __future__ import annotations

INSTRUCTION = (
    "Answer with one JSON object inside <verdict></verdict>. Use exactly the keys listed. "
    "Verdict strings are uppercase. Numbers are plain JSON numbers without units."
)


def make_task(task_type, body, expected, spec, keys, tolerance=None, meta=None, verdict_options=None):
    """Build a task dict with a deterministic prompt, answer key and tolerance table."""
    lines = [body.strip(), ""]
    if verdict_options:
        lines.append("Verdict vocabulary: " + " | ".join(verdict_options) + ".")
    lines.append(f"Required keys: {', '.join(keys)}.")
    lines.append(INSTRUCTION)
    prompt = "\n".join(lines)
    return {
        "task_type": task_type,
        "body": body.strip(),
        "prompt": prompt,
        "expected": expected,
        "keys": list(keys),
        "tolerance": tolerance or {},
        "spec": list(spec),
        "meta": meta or {},
    }


def answer_text(expected) -> str:
    """Canonical answer text for a task: the JSON object inside the verdict tags."""
    import json

    return "<verdict>" + json.dumps(expected, sort_keys=True) + "</verdict>"
