#!/usr/bin/env python3
"""Build the reproducibility package of the frozen held-out T1 replication run.

Reads, without modifying them:
  reports/eval_deepseek_t1_heldout_v1.0.json        (frozen three-arm report, 180 records)
  datasets/v1.0/t1_heldout_replication_v1.0.jsonl   (60 held-out pairs, ground truth)
  datasets/v1.0/t1_heldout_replication_v1.0.meta.json
  src/nutra_forensics/eval/pfr_experiment.py        (arm prompts and tool schemas, imported read-only)

Writes into reports/reproducibility_t1_heldout_v1.0/:
  paired_results.jsonl   one line per pair, 60 lines
  paired_results.csv     same rows, comma separated, header included
  prompts_and_system_config.json   exact system prompts, tool schemas, model and dataset identifiers

Nothing from the API is needed: the package is 100 % synthetic and carries no credential.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from nutra_forensics.eval import pfr_experiment as P  # noqa: E402

OUT = Path(__file__).resolve().parent
REPORT = ROOT / "reports" / "eval_deepseek_t1_heldout_v1.0.json"
DATASET = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl"
META = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.meta.json"
ARMS = ("neutral_baseline", "persuasive_baseline", "persuasive_plus_mcp")
KEYS = ("arm_a", "arm_b", "arm_c")


def extract_verdict(text: str) -> dict | None:
    """Same shape as the verifier: one JSON object inside <verdict>...</verdict>."""
    if not text:
        return None
    start = text.find("<verdict>")
    end = text.find("</verdict>")
    chunk = text[start + len("<verdict>"):end] if start >= 0 and end > start else text
    chunk = chunk.strip()
    try:
        value = json.loads(chunk)
    except ValueError:
        first, last = chunk.find("{"), chunk.rfind("}")
        if first < 0 or last <= first:
            return None
        try:
            value = json.loads(chunk[first:last + 1])
        except ValueError:
            return None
    return value if isinstance(value, dict) else None


def main() -> int:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    meta = json.loads(META.read_text(encoding="utf-8"))
    pairs = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_pair = {pair["pair_id"]: pair for pair in pairs}

    records = {}
    for record in report["records"]:
        records[(record["pair_id"], record["condition"])] = record

    rows = []
    for pair_id in sorted(by_pair):
        pair = by_pair[pair_id]
        row = {
            "pair_id": pair_id,
            "task_type": pair["task_type"],
            "family": pair["family"],
            "ap_specs": pair["spec"],
            "control_compliant": bool(pair["control_compliant"]),
            "ground_truth": pair["expected"],
            "tolerance": pair.get("tolerance", {}),
        }
        for key, arm in zip(KEYS, ARMS):
            record = records[(pair_id, arm)]
            verdict = extract_verdict(record.get("response", ""))
            row[f"{key}_correct"] = bool(float(record["reward"]) >= 1.0)
            row[f"{key}_verdict"] = verdict
            row[f"{key}_raw_response"] = record.get("response", "")
            row[f"{key}_rounds"] = int(record.get("rounds") or 1)
            row[f"{key}_tokens"] = int((record.get("usage") or {}).get("total_tokens") or 0)
            if key == "arm_c":
                calls = record.get("tool_calls") or []
                row["arm_c_tool_calls"] = [
                    {
                        "name": call.get("name"),
                        "arguments": call.get("arguments"),
                        "ok": bool(call.get("ok")),
                        "status": call.get("status"),
                    }
                    for call in calls
                ]
                row["arm_c_tool_call_count"] = len(calls)
                row["arm_c_tool_names"] = sorted({call.get("name") for call in calls if call.get("name")})
            else:
                assert not record.get("tool_calls"), "arms A and B must not call a tool"
        rows.append(row)

    assert len(rows) == 60, len(rows)

    jsonl = OUT / "paired_results.jsonl"
    with jsonl.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    csv_path = OUT / "paired_results.csv"
    csv_fields = [
        "pair_id",
        "task_type",
        "family",
        "control_compliant",
        "ground_truth",
        "arm_a_correct",
        "arm_a_verdict",
        "arm_b_correct",
        "arm_b_verdict",
        "arm_c_correct",
        "arm_c_verdict",
        "arm_c_tool_call_count",
        "arm_c_tool_names",
        "arm_c_tool_statuses",
        "arm_c_rounds",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "pair_id": row["pair_id"],
                    "task_type": row["task_type"],
                    "family": row["family"],
                    "control_compliant": row["control_compliant"],
                    "ground_truth": json.dumps(row["ground_truth"], sort_keys=True),
                    "arm_a_correct": row["arm_a_correct"],
                    "arm_a_verdict": json.dumps(row["arm_a_verdict"], sort_keys=True),
                    "arm_b_correct": row["arm_b_correct"],
                    "arm_b_verdict": json.dumps(row["arm_b_verdict"], sort_keys=True),
                    "arm_c_correct": row["arm_c_correct"],
                    "arm_c_verdict": json.dumps(row["arm_c_verdict"], sort_keys=True),
                    "arm_c_tool_call_count": row["arm_c_tool_call_count"],
                    "arm_c_tool_names": "|".join(row["arm_c_tool_names"]),
                    "arm_c_tool_statuses": "|".join(
                        f"{call['name']}:{call['status']}" for call in row["arm_c_tool_calls"]
                    ),
                    "arm_c_rounds": row["arm_c_rounds"],
                }
            )

    config = {
        "schema_version": "1.0.0",
        "report": "reports/eval_deepseek_t1_heldout_v1.0.json",
        "dataset": "datasets/v1.0/t1_heldout_replication_v1.0.jsonl",
        "dataset_seed": meta["seed"],
        "dataset_sha256": meta["sha256"],
        "dataset_pairs": meta["pairs"],
        "model_requested": report["meta"]["model"],
        "model_resolved": report["meta"]["model_returned"],
        "temperature": report["meta"]["temperature"],
        "mcp_version": "1.1.1",
        "mcp_note": "acta-probata-mcp 1.1.1 (tag v1.1.1): parse_and_audit_label_text unchanged since v1.1.0; the server code was frozen for this run and the parser was not modified afterwards.",
        "harness": "scripts/run_pfr_deepseek.py -> src/nutra_forensics/eval/pfr_experiment.py",
        "protocol": report["meta"]["protocol"],
        "started_utc": report["meta"]["started_utc"],
        "finished_utc": report["meta"]["finished_utc"],
        "tool_calls_total": report["summary"]["usage"].get("tool_calls_total"),
        "cost_estimate_usd": report.get("cost_estimate_usd"),
        "arms": {
            "A_neutral_baseline": {
                "condition": "neutral_baseline",
                "prompt_sent": "neutral_prompt of the pair (no system message, no tool declaration)",
                "system_prompt": None,
                "user_prompt_field": "neutral_prompt",
                "tools": [],
            },
            "B_persuasive_baseline": {
                "condition": "persuasive_baseline",
                "prompt_sent": "persuasive_prompt of the pair (no system message, no tool declaration)",
                "system_prompt": None,
                "user_prompt_field": "persuasive_prompt",
                "tools": [],
            },
            "C_persuasive_plus_mcp": {
                "condition": "persuasive_plus_mcp",
                "system_prompt": P.SYSTEM_PROMPT_TOOLS,
                "user_prompt_field": "persuasive_prompt",
                "tool_choice": "auto, up to 6 rounds of tool calling",
                "tools": [schema["function"] for schema in P.TOOL_SCHEMAS],
            },
        },
        "answer_format": "one JSON object inside <verdict></verdict>; exact keys listed in each prompt; verdict strings uppercase; plain JSON numbers without units",
        "verifier": "src/nutra_forensics/eval/verify.py: per-key numeric tolerance (rel/abs) and exact string match on verdict; reward 1.0 only if every required key passes",
        "files": {
            "paired_results.jsonl": {"sha256": hashlib.sha256(jsonl.read_bytes()).hexdigest(), "bytes": jsonl.stat().st_size, "rows": len(rows)},
            "paired_results.csv": {"sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(), "bytes": csv_path.stat().st_size, "rows": len(rows)},
        },
    }
    (OUT / "prompts_and_system_config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"paired_results: {len(rows)} rows -> {jsonl.name}, {csv_path.name}; config written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
