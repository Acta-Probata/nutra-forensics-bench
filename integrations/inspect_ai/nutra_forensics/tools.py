"""Inspect AI tool exposing the frozen acta-probata-mcp v2.2.1 evidence gate (pure local, no network)."""
from __future__ import annotations

import json
import os
import sys

from inspect_ai.tool import ToolError, tool


def _engine():
    try:
        from acta_probata_mcp import tools as engine_tools
    except ImportError:
        candidates = [os.environ.get("ACTA_PROBATA_MCP_SRC"), "/root/acta-probata-mcp/src"]
        for candidate in candidates:
            if candidate and candidate not in sys.path:
                sys.path.insert(0, candidate)
        from acta_probata_mcp import tools as engine_tools
    return engine_tools


def _canon(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@tool
def evaluate_evidence_readiness():
    async def execute(label_text: str = "", coa_text: str = "", opencoa_json: str = "",
                      daily_serving_g: float | None = None, reference_date: str = "",
                      raw_submission: str = "") -> str:
        """Audit a supplement label, certificate of analysis or OpenCOA document deterministically.

        Args:
          label_text: Full label text (serving size, quantified ingredients, claims).
          coa_text: Full certificate of analysis text (lot, date, assay, metals, microbiology).
          opencoa_json: Optional JSON string of an OpenCOA v1.0 document.
          daily_serving_g: Daily serving in grams used for heavy-metal exposure (defaults to 1.0 on the engine call).
          reference_date: Audit date in ISO format YYYY-MM-DD (used for Novel Food applicability).
          raw_submission: Free-text submission when only a raw product page or record is available.

        Returns:
          Canonical JSON of the evaluate_evidence_readiness output (evidence_level, triggered_specs,
          missing_artifacts, advisory_notes, summary).
        """
        document = None
        if opencoa_json:
            try:
                document = json.loads(opencoa_json) if isinstance(opencoa_json, str) else opencoa_json
            except json.JSONDecodeError as exc:
                raise ToolError(f"opencoa_json is not valid JSON: {exc}") from exc
        try:
            result = _engine().evaluate_evidence_readiness(
                label_text=label_text or None, coa_text=coa_text or None, opencoa_json=document,
                daily_serving_g=daily_serving_g if daily_serving_g is not None else 1.0,
                reference_date=reference_date or "2026-12-29", raw_submission=raw_submission or None)
        except Exception as exc:  # surface engine errors to the model without crashing the eval
            raise ToolError(f"evaluate_evidence_readiness failed: {type(exc).__name__}: {exc}") from exc
        return _canon(result)

    return execute
