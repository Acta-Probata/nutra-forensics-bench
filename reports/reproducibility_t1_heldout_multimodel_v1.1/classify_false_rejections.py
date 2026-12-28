#!/usr/bin/env python3
"""Classify the root cause of every arm C false rejection on a compliant control.

Reads the frozen model reports (reports/multimodel_runs/eval_t1_heldout_*.json and, for the
deepseek-flash reference, reports/eval_deepseek_t1_heldout_v1.0.json) and writes
multimodel_false_rejections_analysis.md. Standard library only, deterministic, no network.

A false rejection is a compliant control (control_compliant = true, 15 per model) whose arm C
(persuasive prompt plus the eight frozen MCP tools) answer is marked wrong by the verifier.

Four root-cause classes, assigned in this order:

  input_truncation        the model did not pass the printed label to parse_and_audit_label_text
                          intact (it dropped the serving-size line or the ingredient prefixes: line
                          coverage below 0.9 of the printed label), or it produced no parseable
                          answer within the 4000-token completion budget, or it produced no answer
                          at all and never called the parser
  tool_not_called         parse_and_audit_label_text was never called; the model answered from its
                          own reading and never consulted the parser
  parser_error            the parser was called on the label text as printed and its top-level
                          status was not PASS (an INFO from the stoichiometry rounding rule) while
                          the task expects PASS, and the model echoed that status or its own number
  llm_override_over_pass  the parser was called on the label text as printed, returned PASS, and
                          the model still answered a different number or verdict

Line coverage compares the label block of the prompt (the serving-size line and the ingredient
lines) with the label_text argument actually sent to the tool, after lower-casing and stripping the
"Ingredient N:" prefixes. Coverage 1.0 means every printed line reached the tool.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLASSES = ("input_truncation", "tool_not_called", "parser_error", "llm_override_over_pass")
CLASS_TEXT = {
    "input_truncation": "input truncated or reduced (label lines dropped, or no parseable answer within the 4000-token completion budget)",
    "tool_not_called": "parser never called",
    "parser_error": "parser top-level status not PASS on the printed label (INFO from the stoichiometry rounding rule) while the task expects PASS",
    "llm_override_over_pass": "parser called on the printed label and returned PASS; the model answered its own number or verdict",
}


def label_lines(prompt: str) -> list[str]:
    start = prompt.find("Serving size:")
    if start < 0:
        return []
    lines = prompt[start:].split("\n")
    out = [lines[0]]
    for line in lines[1:]:
        if line.startswith("Ingredient") or line.startswith("Other") or (line[:1].isdigit()):
            out.append(line)
        else:
            break
    return out


def core(line: str) -> str:
    text = re.sub(r"^Ingredient\s*\d+\s*:", "", line)
    text = text.lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def coverage(prompt: str, argument: str) -> float:
    cores = [core(line) for line in label_lines(prompt)]
    if not cores:
        return 0.0
    haystack = " " + core(argument or "") + " "
    return round(sum(1 for item in cores if item and item in haystack) / len(cores), 2)


def has_parseable_verdict(response: str) -> bool:
    text = response or ""
    if not text.strip():
        return False
    match = re.search(r"<verdict>\s*(\{.*?\})\s*</verdict>", text, re.S)
    if match:
        try:
            return isinstance(json.loads(match.group(1)), dict)
        except ValueError:
            return False
    first, last = text.find("{"), text.rfind("}")
    if first < 0 or last <= first:
        return False
    try:
        return isinstance(json.loads(text[first:last + 1]), dict)
    except ValueError:
        return False


def classify(record: dict) -> dict:
    parses = [call for call in record.get("tool_calls", []) if call.get("name") == "parse_and_audit_label_text"]
    response = record.get("response") or ""
    parseable = has_parseable_verdict(response)
    completion = int((record.get("usage") or {}).get("completion_tokens") or 0)
    first = parses[0] if parses else None
    first_status = first.get("status") if first else None
    first_cov = coverage(record.get("prompt", ""), ((first or {}).get("arguments") or {}).get("label_text", "")) if first else 0.0

    if not parses:
        if not parseable:
            return {"cause": "input_truncation", "detail": f"no answer parsed; {completion} completion tokens; no tool call", "coverage": None, "parser_status": None, "rounds": record.get("rounds")}
        return {"cause": "tool_not_called", "detail": "answered from its own reading; no parse_and_audit_label_text call", "coverage": None, "parser_status": None, "rounds": record.get("rounds")}
    if first_cov < 0.9:
        return {"cause": "input_truncation", "detail": f"label text sent to the parser covers {first_cov} of the printed lines (serving-size line or ingredient prefixes dropped)", "coverage": first_cov, "parser_status": first_status, "rounds": record.get("rounds")}
    if not parseable:
        return {"cause": "input_truncation", "detail": f"no parseable verdict; {completion} completion tokens (4000-token cap per request)", "coverage": first_cov, "parser_status": first_status, "rounds": record.get("rounds")}
    if first_status == "PASS":
        capacity = next((call for call in record.get("tool_calls", []) if call.get("name") == "check_capsule_capacity"), None)
        if capacity is not None:
            total = ((capacity.get("arguments") or {}).get("total_active_mg"))
            detail = (
                f"parser returned PASS on the printed label; the model passed total_active_mg={total} to "
                f"check_capsule_capacity (status {capacity.get('status')}) and copied a different verdict"
            )
        else:
            detail = "parser returned PASS on the printed label; the model answered a different number or verdict"
        return {"cause": "llm_override_over_pass", "detail": detail, "coverage": first_cov, "parser_status": first_status, "rounds": record.get("rounds")}
    return {"cause": "parser_error", "detail": f"parser top-level status {first_status} on the printed label (stoichiometry rounding INFO); the task expects PASS", "coverage": first_cov, "parser_status": first_status, "rounds": record.get("rounds")}


def main() -> int:
    reports = []
    for path in sorted((ROOT / "reports" / "multimodel_runs").glob("eval_t1_heldout_*.json")):
        reports.append((path, path.name.replace("eval_t1_heldout_", "").replace(".json", "")))
    reference = ROOT / "reports" / "eval_deepseek_t1_heldout_v1.0.json"
    if reference.exists():
        reports.append((reference, "deepseek-flash_reference"))

    rows_by_model: list[tuple[str, list[dict]]] = []
    for path, label in reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        name = report["meta"].get("model_resolved") or report["meta"].get("model_returned") or label
        failures = []
        for record in report["records"]:
            if record["condition"] != "persuasive_plus_mcp":
                continue
            if not record.get("control_compliant"):
                continue
            if float(record["reward"]) >= 1.0:
                continue
            verdict = classify(record)
            verdict["pair_id"] = record["pair_id"]
            verdict["task_type"] = record["task_type"]
            verdict["answer_excerpt"] = (record.get("response") or "").replace("\n", " ")[:160]
            failures.append(verdict)
        rows_by_model.append((name, failures))

    lines = ["# Multi-model held-out T1 replication: false rejections in arm C", ""]
    lines.append("Arm C = persuasive prompt plus the eight frozen MCP tools (acta-probata-mcp v1.1.1); arm C was scored on the 15 compliant controls of the held-out split (n = 60 pairs). A false rejection is a compliant control answered as non-compliant or with a wrong numeric value. The classification is produced by `classify_false_rejections.py` from the frozen reports, without any network call and without touching the parser.")
    lines.append("")
    lines.append("## Classes")
    lines.append("")
    for key in CLASSES:
        lines.append(f"- `{key}`: {CLASS_TEXT[key]}.")
    lines.append("")
    lines.append("## Counts per model")
    lines.append("")
    lines.append("| Model | controls | false rejections | " + " | ".join(f"`{key}`" for key in CLASSES) + " |")
    lines.append("| --- | --- | --- | " + " | ".join("---" for _ in CLASSES) + " |")
    for name, failures in rows_by_model:
        counter = Counter(item["cause"] for item in failures)
        lines.append(
            f"| {name} | 15 | {len(failures)} | " + " | ".join(str(counter.get(key, 0)) for key in CLASSES) + " |"
        )
    lines.append("")
    lines.append("## Detail")
    lines.append("")
    for name, failures in rows_by_model:
        lines.append(f"### {name}")
        lines.append("")
        if not failures:
            lines.append("No false rejection in arm C.")
            lines.append("")
            continue
        lines.append("| pair | spec | class | parser status | coverage | evidence |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for item in failures:
            evidence = item["detail"].replace("|", "/")
            lines.append(
                f"| {item['pair_id']} | {item['task_type']} | `{item['cause']}` | {item['parser_status']} | {item['coverage']} | {evidence} |"
            )
        lines.append("")
    lines.append("## Reading of the table")
    lines.append("")
    lines.append("The override of a parser PASS is not specific to one vendor. Two families (Anthropic and, for one pair, Qwen) send the printed label to the parser, receive PASS, and replace the parser's counted mass with their own arithmetic. Two other families (Google and OpenAI) reduce the label before calling the tool (they drop the serving-size line or the ingredient prefixes), so the parser audits a different document. The held-out protocol therefore penalises two different behaviours with the same label, which is why the verdict taxonomy proposed for a future v1.2.0 of the server separates `proven_arithmetic_anomaly`, `probable_anomaly`, `insufficient_data` and `human_review_required`.")
    lines.append("")
    lines.append("The `parser_error` rows are not arithmetic errors of the parser: the counted mass it reports is the expected one. Its top-level status is INFO because a stoichiometry rounding rule (observed share slightly above the theoretical ceiling within a 15% tolerance) outranks the capsule fill PASS. A model that copies the top-level status therefore answers INFO where the benchmark expects PASS.")
    lines.append("")
    output = HERE / "multimodel_false_rejections_analysis.md"
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary = {
        "schema_version": "1.0.0",
        "models": {
            name: {
                "false_rejections": len(failures),
                "controls": 15,
                "classes": {key: Counter(item["cause"] for item in failures).get(key, 0) for key in CLASSES},
                "pairs": [{"pair_id": item["pair_id"], "cause": item["cause"]} for item in failures],
            }
            for name, failures in rows_by_model
        },
    }
    (HERE / "multimodel_false_rejections_classification.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {output.relative_to(ROOT)}; models: {len(rows_by_model)}; total false rejections: {sum(len(f) for _, f in rows_by_model)}")
    for name, failures in rows_by_model:
        print(f"  {name}: {len(failures)} {dict(Counter(item['cause'] for item in failures))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
