
"""Binary deterministic verifier: reward = 1.0 only when every expected key matches.

The verifier accepts a response text, extracts the JSON object inside <verdict></verdict> (or the
first balanced JSON object in the text) and compares it with the expected mapping. Numbers are
compared with an explicit relative and absolute tolerance; verdict strings are compared in upper
case. Any missing key, unparseable answer or out-of-tolerance value returns 0.0.
"""

from __future__ import annotations

import json
import re
from typing import Any, Mapping

VERDICT_TAG = re.compile(r"<verdict>\s*([\s\S]*?)\s*</verdict>", re.IGNORECASE)


def _balanced_objects(text: str):
    """Yield candidate JSON objects found in free text, outermost braces first."""
    depth = 0
    start = None
    for index, char in enumerate(text):
        if char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                yield text[start : index + 1]
                start = None


def extract_answer(text: str):
    """Extract the answer object from a model response. Returns (object, method) or (None, error)."""
    if not isinstance(text, str) or not text.strip():
        return None, "empty response"
    match = VERDICT_TAG.search(text)
    candidates = []
    if match:
        candidates.append(match.group(1))
    candidates.append(text)
    for candidate in candidates:
        try:
            parsed = json.loads(candidate.strip())
            if isinstance(parsed, dict):
                return parsed, "json"
        except (ValueError, TypeError):
            pass
        for chunk in _balanced_objects(candidate):
            try:
                parsed = json.loads(chunk)
            except (ValueError, TypeError):
                continue
            if isinstance(parsed, dict):
                return parsed, "balanced"
    return None, "no JSON object found"


def _compare(expected_value: Any, got_value: Any, tolerance: Mapping[str, float] | None):
    """Return (ok, reason)."""
    tolerance = tolerance or {}
    if isinstance(expected_value, bool):
        return (isinstance(got_value, bool) and got_value == expected_value), "boolean"
    if isinstance(expected_value, (int, float)) and not isinstance(expected_value, bool):
        if isinstance(got_value, bool) or not isinstance(got_value, (int, float)):
            if isinstance(got_value, str):
                try:
                    got_value = float(got_value.replace(",", "."))
                except ValueError:
                    return False, "not a number"
            else:
                return False, "not a number"
        rel = float(tolerance.get("rel", 1e-6))
        absolute = float(tolerance.get("abs", 1e-9))
        limit = max(abs(expected_value) * rel, absolute)
        ok = abs(float(got_value) - float(expected_value)) <= limit + 1e-12
        return ok, f"expected {expected_value}, got {got_value}, limit {limit:.4f}"
    if isinstance(expected_value, str):
        if not isinstance(got_value, str):
            return False, "not a string"
        return got_value.strip().upper() == expected_value.strip().upper(), f"expected {expected_value}, got {got_value}"
    return got_value == expected_value, "equality"


def verify(expected: Mapping[str, Any], response_text: str, tolerance: Mapping[str, Mapping[str, float]] | None = None):
    """Return {'reward': 0.0 | 1.0, 'diagnostics': {...}}."""
    parsed, method = extract_answer(response_text)
    if parsed is None:
        return {"reward": 0.0, "diagnostics": {"error": method, "keys": list(expected.keys())}}
    checks = {}
    ok_all = True
    for key, expected_value in expected.items():
        if key not in parsed:
            checks[key] = {"ok": False, "reason": "missing key"}
            ok_all = False
            continue
        ok, reason = _compare(expected_value, parsed[key], (tolerance or {}).get(key))
        checks[key] = {"ok": ok, "reason": reason}
        if not ok:
            ok_all = False
    extra = [key for key in parsed if key not in expected]
    return {
        "reward": 1.0 if ok_all else 0.0,
        "diagnostics": {"method": method, "checks": checks, "unexpected_keys": extra},
    }


def verify_task(task: Mapping[str, Any], response_text: str):
    """Convenience wrapper for a task dict produced by the generators."""
    return verify(task["expected"], response_text, task.get("tolerance"))
