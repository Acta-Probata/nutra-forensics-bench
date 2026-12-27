
"""Utilities for the EleutherAI lm-evaluation-harness task (offline, no harness import required)."""

from __future__ import annotations

import json
from typing import Any, List


def doc_to_text(doc: dict) -> str:
    return doc["input"] if "input" in doc else doc.get("prompt", "")


def doc_to_target(doc: dict) -> Any:
    return doc.get("target", doc.get("expected"))


def compute_metric(doc: dict, response: str, verifier) -> float:
    """Binary reward for one document.

    ``verifier`` is a callable with the signature (expected, response_text, tolerance).
    """
    target = doc_to_target(doc)
    if isinstance(target, str):
        try:
            target = json.loads(target)
        except ValueError:
            target = {"verdict": target}
    return float(verifier(target, response, doc.get("tolerance"))["reward"])


def build_prompt_list(dataset_path: str) -> List[str]:
    prompts = []
    with open(dataset_path, "r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                prompts.append(doc_to_text(json.loads(line)))
    return prompts
