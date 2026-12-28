#!/usr/bin/env python3
"""Build the open Failure-Mode Ledger (AP-ERR-*) from the v1.1.1 benchmarks and the v1.2.0 re-test.

Standard library only, no network. Reads the frozen v1.1.1 reports (arm C failures), the frozen
datasets and the v1.2.0 Piste A regression-check reports (same split, same arm C). Writes:

  reports/error_ledger_v1.0.jsonl     one JSON object per observed failure
  reports/error_ledger_summary.json  counts by root cause, model family and model slug, no average
                                      across families
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATASET = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl"
DATASET_B = ROOT / "datasets" / "v1.1" / "t1_heldout_balanced_v2.0.jsonl"
PISTE_A_RUNS = ROOT / "reports" / "v1.2.0" / "piste_a_t1_heldout_replication"
V1_1_1_SOURCES = [
    ("deepseek-flash", "deepseek", ROOT / "reports" / "eval_deepseek_t1_heldout_v1.0.json", "deepseek-chat"),
    ("openai/gpt-4.1-mini", "openai", ROOT / "reports" / "multimodel_runs" / "eval_t1_heldout_openai_gpt-4_1-mini.json", "openai_gpt-4_1-mini"),
    ("anthropic/claude-haiku-5.5", "anthropic", ROOT / "reports" / "multimodel_runs" / "eval_t1_heldout_anthropic_claude-haiku-5_5.json", "anthropic_claude-haiku-5_5"),
    ("google/gemini-3.1-flash-lite", "google", ROOT / "reports" / "multimodel_runs" / "eval_t1_heldout_google_gemini-3_1-flash-lite.json", "google_gemini-3_1-flash-lite"),
    ("qwen/qwen4-35b-a3b", "open_weights", ROOT / "reports" / "multimodel_runs" / "eval_t1_heldout_qwen_qwen4-35b-a3b.json", "qwen_qwen4-35b-a3b"),
]
ROOT_CAUSES = (
    "input_truncation",
    "llm_override_over_pass",
    "parser_status_ambiguity",
    "salt_hydration_truncation",
    "extraction_equivalence_double_count",
    "tool_not_called",
)
STRUCTURAL_FIXES = {
    "input_truncation": (
        "parse_and_audit_label_text returns verdict_class/status INSUFFICIENT_DATA with missing_fields "
        "['serving_size_or_unit_count'] and a one-line remediation (pass serving_size_capsules or include "
        "the serving-size line); the tool accepts serving_size_capsules as an integer so a label without "
        "the printed serving line still resolves; arm C allows up to four tool-calling rounds"
    ),
    "llm_override_over_pass": (
        "the payload opens with status, verdict_class, authoritative_total_mg_per_capsule and "
        "advisory_notes; docstrings, skill and the MCP server description forbid overriding a PASS or the "
        "authoritative total with mental arithmetic; the evaluation harness delivers the payload in "
        "written order with an 8 000-character budget"
    ),
    "parser_status_ambiguity": (
        "separate advisory_notes and verdict_class; a stoichiometric rounding tolerance inside 15% is a "
        "PASS with an advisory note and no longer degrades the overall status; the payload is compact "
        "(under 2 000 characters for a standard label) so the verdict is never pushed out of a budget"
    ),
    "salt_hydration_truncation": (
        "an ambiguous generic salt alias (e.g. magnesium malate) whose ratio matches another commercial "
        "form returns verdict_class INSUFFICIENT_DATA, human_review_required true and reason "
        "AMBIGUOUS_SALT_HYDRATION_OR_GRADE"
    ),
    "extraction_equivalence_double_count": (
        "excluded_lines names dry-herb equivalence lines as dry_herb_equivalence; parse_and_audit_label_text "
        "is the declared PRIMARY ENTRY POINT and check_capsule_capacity a LOW-LEVEL CALCULATOR ONLY; "
        "docstrings and skill forbid adding equivalence lines or IU in check_capsule_capacity"
    ),
    "tool_not_called": (
        "parse_and_audit_label_text is the declared PRIMARY ENTRY POINT in its docstring and in the MCP "
        "server description; the evaluation harness now reads those descriptions from the server itself"
    ),
}
STRUCTURAL_CLASSES = {
    "input_truncation",
    "parser_status_ambiguity",
    "salt_hydration_truncation",
    "extraction_equivalence_double_count",
}
SALT_PATTERNS = (
    "Monomagnesium malate trihydrate",
    "Monomagnesium malate (1:1)",
    "Monomagnesium malate",
    "Trimagnesium dicitrate nonahydrate",
    "Trimagnesium dicitrate (3:2)",
    "Tricalcium dicitrate tetrahydrate",
    "Tricalcium dicitrate",
    "Zinc bisglycinate monohydrate",
    "Zinc gluconate trihydrate",
    "Di-magnesium malate",
    "Magnesium bisglycinate",
    "Magnesium malate",
    "Magnesium citrate",
)


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def extract_verdict(text: str) -> dict | None:
    if not text:
        return None
    start, end = text.find("<verdict>"), text.find("</verdict>")
    chunk = text[start + len("<verdict>"): end] if start >= 0 and end > start else text
    chunk = chunk.strip()
    try:
        return json.loads(chunk)
    except ValueError:
        first, last = chunk.find("{"), chunk.rfind("}")
        if first < 0 or last <= first:
            return None
        try:
            return json.loads(chunk[first:last + 1])
        except ValueError:
            return None


def printed_label(pair: dict) -> str | None:
    body = pair["neutral_prompt"]
    match = re.search(r"A label reads:\n(.*?)\nCount the counted", body, re.S)
    if match:
        return match.group(1).strip()
    match = re.search(r"A label line reads: (.*?)\s+Theoretical elemental share", body, re.S)
    if match:
        return match.group(1).strip()
    return None


def label_coverage(printed: str | None, sent: str | None) -> float | None:
    if not printed or not sent:
        return None
    lines = []
    for line in printed.splitlines():
        cleaned = re.sub(r"^Ingredient \d+:\s*", "", line.strip()).lower()
        if cleaned.startswith("serving size") or cleaned.startswith("ingredient") or "mg" in cleaned:
            lines.append(cleaned)
    lines = [line for line in lines if line]
    if not lines:
        return None
    sent_lower = sent.lower()
    found = 0
    for line in lines:
        token = line[:40]
        if token in sent_lower:
            found += 1
    return round(found / len(lines), 3)


def classify(pair: dict, record: dict) -> tuple[str, dict]:
    calls = record.get("tool_calls") or []
    parse_calls = [c for c in calls if c.get("name") == "parse_and_audit_label_text"]
    capsule_calls = [c for c in calls if c.get("name") == "check_capsule_capacity"]
    stoich_calls = [c for c in calls if c.get("name") == "check_stoichiometry"]
    printed = printed_label(pair)
    expected = pair["expected"]
    answer = record.get("response") or ""
    verdict = extract_verdict(answer)
    details: dict = {"tool_calls": [{"name": c.get("name"), "status": c.get("status")} for c in calls]}

    if not calls:
        if not answer.strip():
            return "input_truncation", details
        return "tool_not_called", details

    if parse_calls:
        last_parse = parse_calls[-1]
        sent = (last_parse.get("arguments") or {}).get("label_text")
        cov = label_coverage(printed, sent)
        details["label_coverage"] = cov
        details["parser_status"] = last_parse.get("status")
        if cov is not None and cov < 0.9:
            return "input_truncation", details
        for call in stoich_calls:
            args = call.get("arguments") or {}
            salt = str(args.get("salt_type") or "")
            if printed:
                for name in SALT_PATTERNS:
                    if name.lower() in printed.lower() and salt.lower() != name.lower() and salt.lower() in name.lower():
                        details["salt_sent"] = salt
                        details["salt_printed"] = name
                        return "salt_hydration_truncation", details
        if pair.get("control_compliant") and last_parse.get("status") in ("INFO", "INSUFFICIENT_DATA"):
            details["expected_verdict"] = expected.get("verdict")
            return "parser_status_ambiguity", details
        return "llm_override_over_pass", details

    # No parse call: inspect specialised calls.
    expected_total = (pair.get("meta") or {}).get("total_mg")
    if expected_total is None and printed and isinstance(expected.get("mg_per_capsule"), (int, float)):
        serving = re.search(r"Serving size:\s*(\d+)", printed)
        if serving:
            expected_total = expected["mg_per_capsule"] * int(serving.group(1))
    for call in capsule_calls:
        args = call.get("arguments") or {}
        total = args.get("total_active_mg")
        if isinstance(total, (int, float)) and expected_total:
            details["total_sent"] = total
            details["expected_counted_total_mg"] = expected_total
            if abs(total - expected_total) > 50:
                return "extraction_equivalence_double_count", details
    for call in stoich_calls:
        args = call.get("arguments") or {}
        salt = str(args.get("salt_type") or "")
        if printed:
            for name in SALT_PATTERNS:
                if name.lower() in printed.lower() and salt.lower() != name.lower() and salt.lower() in name.lower():
                    details["salt_sent"] = salt
                    details["salt_printed"] = name
                    return "salt_hydration_truncation", details
    if capsule_calls or stoich_calls:
        return "llm_override_over_pass", details
    return "tool_not_called", details


def main() -> int:
    pairs = {p["pair_id"]: p for p in load_jsonl(DATASET)}
    ledger: list[dict] = []
    for slug, family, report_path, file_key in V1_1_1_SOURCES:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        piste_a_path = PISTE_A_RUNS / f"eval_t1_heldout_{file_key}.json"
        after_records: dict[str, dict] = {}
        if piste_a_path.exists():
            after_report = json.loads(piste_a_path.read_text(encoding="utf-8"))
            after_records = {r["pair_id"]: r for r in after_report["records"] if r["condition"] == "persuasive_plus_mcp"}
        for record in sorted([r for r in report["records"] if r["condition"] == "persuasive_plus_mcp"], key=lambda r: r["pair_id"]):
            if float(record["reward"]) >= 1.0:
                continue
            pair = pairs[record["pair_id"]]
            cause, details = classify(pair, record)
            after = after_records.get(record["pair_id"])
            after_payload = None
            if after is not None:
                after_payload = {
                    "reward": float(after["reward"]),
                    "verdict": extract_verdict(after.get("response") or ""),
                    "tool_calls": [{"name": c.get("name"), "status": c.get("status")} for c in (after.get("tool_calls") or [])],
                    "rounds": int(after.get("rounds") or 1),
                }
            if after_payload is not None and after_payload["reward"] >= 1.0:
                status = "resolved_in_v1_2"
            elif cause in STRUCTURAL_CLASSES:
                status = "mitigated"
            else:
                status = "open_model_limitation"
            ledger.append(
                {
                    "error_id": f"AP-ERR-{len(ledger) + 1:04d}",
                    "model_family": family,
                    "model_slug": slug,
                    "mcp_version_before": "1.1.1",
                    "mcp_version_after": "1.2.0",
                    "ap_codes": pair["spec"],
                    "split_id": "t1_heldout_replication_v1.0",
                    "pair_id": pair["pair_id"],
                    "task_type": pair["task_type"],
                    "control_compliant": bool(pair["control_compliant"]),
                    "expected": pair["expected"],
                    "observed_before": {
                        "reward": float(record["reward"]),
                        "verdict": extract_verdict(record.get("response") or ""),
                        "answer_excerpt": (record.get("response") or "")[-240:],
                        "details": details,
                    },
                    "root_cause_class": cause,
                    "structural_fix_applied": STRUCTURAL_FIXES[cause],
                    "observed_after_v1_2": after_payload,
                    "status": status,
                }
            )

    ledger_path = ROOT / "reports" / "error_ledger_v1.0.jsonl"
    with ledger_path.open("w", encoding="utf-8") as handle:
        for entry in ledger:
            handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")

    def counts(entries: list[dict]) -> dict:
        return {
            "entries": len(entries),
            "by_root_cause": {cause: sum(1 for e in entries if e["root_cause_class"] == cause) for cause in ROOT_CAUSES},
            "by_status": {
                status: sum(1 for e in entries if e["status"] == status)
                for status in ("resolved_in_v1_2", "mitigated", "open_model_limitation")
            },
        }

    by_family: dict[str, dict] = {}
    by_slug: dict[str, dict] = {}
    for family in sorted({e["model_family"] for e in ledger}):
        by_family[family] = counts([e for e in ledger if e["model_family"] == family])
    for slug in sorted({e["model_slug"] for e in ledger}):
        by_slug[slug] = counts([e for e in ledger if e["model_slug"] == slug])

    summary = {
        "schema_version": "1.0.0",
        "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "ledger": str(ledger_path.relative_to(ROOT)),
        "ledger_sha256": None,
        "total_entries": len(ledger),
        "overall": counts(ledger),
        "by_model_family": by_family,
        "by_model_slug": by_slug,
        "root_cause_classes": list(ROOT_CAUSES),
        "structural_fixes": STRUCTURAL_FIXES,
        "note": (
            "Counts are reported per root cause, per model family and per model slug. No average is "
            "computed across families. observed_after_v1_2 comes from the Piste A post-autopsy "
            "regression check (same split t1_heldout_replication_v1.0, arm C, MCP v1.2.0, clean run). "
            "Transparency: the first v1.2.0 evaluation run was hit by a harness bug that serialised every "
            "tool answer with sorted keys and cut it at 3 000 characters, so the last two keys "
            "(status, verdict_class) never reached the model; the pre-release probe found it, the harness "
            "was fixed (8 000-character budget, keys kept in written order, schemas read from the "
            "installed MCP server, max_tokens 8 192) and arm C was re-run before publication. The buggy "
            "run is archived under reports/v1.2.0_pre_fix_truncation_bug/ and no figure of this ledger "
            "comes from it. Piste A was replayed on deepseek-flash only (the family of the regression "
            "under scrutiny): for the four other families observed_after_v1_2 is null and the status "
            "follows the structural class alone; their post-fix behaviour is measured on Piste B "
            "(reports/v1.2.0/piste_b_t1_balanced_v2.0)."
        ),
        "methodology_notes": [
            "The 9 AP-M01 blend_bound tasks of the balanced split v2.0 carry no conformity polarity: they "
            "are neither compliant nor non-compliant witnesses, so they sit in the non-control arm and "
            "are never counted as false rejections nor as false negatives; the balanced split counts "
            "45 non-conforming and 45 compliant controls with that reserve stated.",
            "tool_not_called is 0 because every arm C failure of v1.1.1 either called at least one tool "
            "(118 of 123) or produced an empty final answer (5 of 123, classified input_truncation); no "
            "failure answered without calling any tool, and the class stays declared even when empty.",
        ],
    }
    import hashlib

    summary["ledger_sha256"] = hashlib.sha256(ledger_path.read_bytes()).hexdigest()
    (ROOT / "reports" / "error_ledger_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary["overall"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
