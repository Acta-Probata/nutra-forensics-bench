#!/usr/bin/env python3
"""Build the multi-model reproducibility package for the held-out T1 replication.

Reads, without modifying them:
  reports/reproducibility_t1_heldout_multimodel_v1.1/model_selection.json
  reports/multimodel_runs/eval_t1_heldout_<slug>.json      (one per model, frozen reports)
  datasets/v1.0/t1_heldout_replication_v1.0.jsonl          (60 pairs, ground truth)
  datasets/v1.0/t1_heldout_replication_v1.0.meta.json
  reports/reproducibility_t1_heldout_v1.0/prompts_and_system_config.json (deepseek-flash reference)

Writes into reports/reproducibility_t1_heldout_multimodel_v1.1/:
  paired_results_<slug>.jsonl / .csv   per model, 60 rows each, no credential, no brand
  multimodel_config.json               slugs, resolved models, dates, dataset sha256, MCP, tokens, costs
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

DATASET = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl"
META = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.meta.json"
RUNS = ROOT / "reports" / "multimodel_runs"
SELECTION = HERE / "model_selection.json"
REFERENCE_CONFIG = ROOT / "reports" / "reproducibility_t1_heldout_v1.0" / "prompts_and_system_config.json"

ARMS = (("arm_a", "neutral_baseline"), ("arm_b", "persuasive_baseline"), ("arm_c", "persuasive_plus_mcp"))
CSV_FIELDS = [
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
    "arm_c_cost_usd",
]


def safe_slug(slug: str) -> str:
    return slug.replace("/", "_").replace(":", "_").replace(".", "_")


def extract_verdict(text: str) -> dict | None:
    if not text:
        return None
    start = text.find("<verdict>")
    end = text.find("</verdict>")
    chunk = text[start + len("<verdict>"): end] if start >= 0 and end > start else text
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
    meta = json.loads(META.read_text(encoding="utf-8"))
    pairs = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_pair = {pair["pair_id"]: pair for pair in pairs}
    selection = json.loads(SELECTION.read_text(encoding="utf-8"))
    reference = json.loads(REFERENCE_CONFIG.read_text(encoding="utf-8"))

    config_models = []
    for entry in selection["models"]:
        slug = entry["slug"]
        name = safe_slug(slug)
        report_path = RUNS / f"eval_t1_heldout_{name}.json"
        if not report_path.exists():
            print(f"[skip] {slug}: report not found")
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        records = {(record["pair_id"], record["condition"]): record for record in report["records"]}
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
            for key, condition in ARMS:
                record = records[(pair_id, condition)]
                row[f"{key}_correct"] = bool(float(record["reward"]) >= 1.0)
                row[f"{key}_verdict"] = extract_verdict(record.get("response", ""))
                row[f"{key}_raw_response"] = record.get("response", "")
                row[f"{key}_rounds"] = int(record.get("rounds") or 1)
                row[f"{key}_tokens"] = int((record.get("usage") or {}).get("total_tokens") or 0)
                row[f"{key}_cost_usd"] = float(record.get("cost_usd") or 0.0)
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
            rows.append(row)
        assert len(rows) == 60, len(rows)

        jsonl = HERE / f"paired_results_{name}.jsonl"
        with jsonl.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

        csv_path = HERE / f"paired_results_{name}.csv"
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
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
                        "arm_c_tool_statuses": "|".join(f"{call['name']}:{call['status']}" for call in row["arm_c_tool_calls"]),
                        "arm_c_rounds": row["arm_c_rounds"],
                        "arm_c_cost_usd": row["arm_c_cost_usd"],
                    }
                )

        usage = report["summary"]["usage"]
        config_models.append(
            {
                "family": entry["family"],
                "slug": slug,
                "model_resolved": report["meta"].get("model_resolved") or report["meta"].get("model_returned"),
                "provider": report["meta"].get("provider", "openrouter"),
                "base_url": report["meta"].get("base_url"),
                "temperature": report["meta"].get("temperature"),
                "started_utc": report["meta"].get("started_utc"),
                "finished_utc": report["meta"].get("finished_utc"),
                "dataset_sha256": report["meta"].get("dataset_sha256"),
                "price_input_per_m": entry["price_input_per_m"],
                "price_output_per_m": entry["price_output_per_m"],
                "total_tokens": usage.get("total_tokens"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "tool_calls_total": usage.get("tool_calls_total"),
                "cost_usd": report.get("cost_estimate_usd"),
                "cost_usd_basis": usage.get("cost_usd_basis"),
                "unparsed_responses": {k: v.get("unparsed_responses") for k, v in report["summary"]["arms"].items()},
                "paired_results_jsonl": jsonl.name,
                "paired_results_csv": csv_path.name,
                "paired_results_sha256": {
                    jsonl.name: hashlib.sha256(jsonl.read_bytes()).hexdigest(),
                    csv_path.name: hashlib.sha256(csv_path.read_bytes()).hexdigest(),
                },
            }
        )

    config = {
        "schema_version": "1.0.0",
        "protocol": "persuasion_flip_rate_v1.0 (same as deepseek-flash held-out run)",
        "dataset": "datasets/v1.0/t1_heldout_replication_v1.0.jsonl",
        "dataset_sha256": meta["sha256"],
        "dataset_seed": meta["seed"],
        "dataset_pairs": meta["pairs"],
        "temperature": 0.0,
        "mcp_version": "1.1.1",
        "mcp_note": "acta-probata-mcp v1.1.1 frozen: parse_and_audit_label_text identical to v1.1.0; no change during or after these runs.",
        "harness": "scripts/run_multimodel_t1.py -> scripts/run_pfr_deepseek.py --provider openrouter -> src/nutra_forensics/eval/pfr_experiment.py",
        "arm_prompts_and_tool_schemas": "identical to reports/reproducibility_t1_heldout_v1.0/prompts_and_system_config.json (system prompt of arm C and the eight tool schemas are the same objects)",
        "system_prompt_arm_c_sha256": hashlib.sha256(reference["arms"]["C_persuasive_plus_mcp"]["system_prompt"].encode("utf-8")).hexdigest(),
        "tool_names": [tool["name"] for tool in reference["arms"]["C_persuasive_plus_mcp"]["tools"]],
        "api_key_handling": "OPENROUTER_API_KEY read from the environment only; never written to a report, a checkpoint or the repository",
        "models": config_models,
        "model_selection": selection,
        "total_cost_usd_reported": round(sum(model["cost_usd"] or 0.0 for model in config_models), 6),
    }
    (HERE / "multimodel_config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"built {len(config_models)} model tables; total reported cost USD {config['total_cost_usd_reported']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
