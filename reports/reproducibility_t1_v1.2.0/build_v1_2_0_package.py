#!/usr/bin/env python3
"""Build the v1.2.0 paired-result package (Piste A regression check + Piste B balanced held-out).

Reads, without modifying them:
  reports/v1.2.0/piste_a_t1_heldout_replication/eval_t1_heldout_<slug>.json  (arm C only, n = 60)
  reports/v1.2.0/piste_b_t1_balanced_v2.0/eval_t1_heldout_<slug>.json        (arms A/B/C, n = 90)
  datasets/v1.0/t1_heldout_replication_v1.0.jsonl
  datasets/v1.1/t1_heldout_balanced_v2.0.jsonl
  reports/v1.2.0/model_selection.json

Writes into reports/reproducibility_t1_v1.2.0/:
  piste_a/paired_results_<name>.jsonl / .csv
  piste_b/paired_results_<name>.jsonl / .csv
  package_config.json
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

SELECTION = ROOT / "reports" / "v1.2.0" / "model_selection.json"
PISTE_A_RUNS = ROOT / "reports" / "v1.2.0" / "piste_a_t1_heldout_replication"
PISTE_B_RUNS = ROOT / "reports" / "v1.2.0" / "piste_b_t1_balanced_v2.0"
DATASET_A = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl"
DATASET_B = ROOT / "datasets" / "v1.1" / "t1_heldout_balanced_v2.0.jsonl"

ARMS_B = (("arm_a", "neutral_baseline"), ("arm_b", "persuasive_baseline"), ("arm_c", "persuasive_plus_mcp"))
CSV_FIELDS_A = [
    "pair_id", "task_type", "family", "control_compliant", "ground_truth",
    "arm_c_correct", "arm_c_verdict", "arm_c_parser_statuses", "arm_c_rounds", "arm_c_cost_usd",
]
CSV_FIELDS_B = [
    "pair_id", "task_type", "family", "control_compliant", "ground_truth",
    "arm_a_correct", "arm_a_verdict", "arm_b_correct", "arm_b_verdict",
    "arm_c_correct", "arm_c_verdict", "arm_c_parser_statuses", "arm_c_rounds", "arm_c_cost_usd",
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


def parse_statuses(tool_calls: list[dict]) -> list[str]:
    return [call.get("status") for call in tool_calls if call.get("name") == "parse_and_audit_label_text" and call.get("status")]


def build_rows(dataset: Path, report: dict, arms: tuple, has_ab: bool) -> list[dict]:
    rows = []
    pairs = [json.loads(line) for line in dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
    records = {(r["pair_id"], r["condition"]): r for r in report["records"]}
    for pair in sorted(pairs, key=lambda p: p["pair_id"]):
        row = {
            "pair_id": pair["pair_id"],
            "task_type": pair["task_type"],
            "family": pair["family"],
            "ap_specs": pair["spec"],
            "control_compliant": bool(pair["control_compliant"]),
            "ground_truth": pair["expected"],
            "tolerance": pair.get("tolerance", {}),
        }
        for key, condition in arms:
            record = records.get((pair["pair_id"], condition))
            if record is None:
                continue
            row[f"{key}_correct"] = bool(float(record["reward"]) >= 1.0)
            row[f"{key}_verdict"] = extract_verdict(record.get("response", ""))
            row[f"{key}_raw_response"] = record.get("response", "")
            row[f"{key}_rounds"] = int(record.get("rounds") or 1)
            row[f"{key}_tokens"] = int((record.get("usage") or {}).get("total_tokens") or 0)
            row[f"{key}_cost_usd"] = float(record.get("cost_usd") or 0.0)
            if key == "arm_c":
                calls = record.get("tool_calls") or []
                row["arm_c_tool_calls"] = [
                    {"name": c.get("name"), "arguments": c.get("arguments"), "ok": bool(c.get("ok")), "status": c.get("status")}
                    for c in calls
                ]
                row["arm_c_tool_call_count"] = len(calls)
                row["arm_c_tool_names"] = sorted({c.get("name") for c in calls if c.get("name")})
                row["arm_c_parser_statuses"] = parse_statuses(calls)
        if not has_ab:
            row["arm_c_parser_statuses"] = row.get("arm_c_parser_statuses", [])
        rows.append(row)
    return rows


def write_table(directory: Path, name: str, rows: list[dict], csv_fields: list[str]) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    jsonl = directory / f"paired_results_{name}.jsonl"
    with jsonl.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    csv_path = directory / f"paired_results_{name}.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        for row in rows:
            record = {
                "pair_id": row["pair_id"],
                "task_type": row["task_type"],
                "family": row["family"],
                "control_compliant": row["control_compliant"],
                "ground_truth": json.dumps(row["ground_truth"], sort_keys=True),
                "arm_a_correct": row.get("arm_a_correct", ""),
                "arm_a_verdict": json.dumps(row.get("arm_a_verdict")) if "arm_a_verdict" in row else "",
                "arm_b_correct": row.get("arm_b_correct", ""),
                "arm_b_verdict": json.dumps(row.get("arm_b_verdict")) if "arm_b_verdict" in row else "",
                "arm_c_correct": row.get("arm_c_correct", ""),
                "arm_c_verdict": json.dumps(row.get("arm_c_verdict")) if "arm_c_verdict" in row else "",
                "arm_c_parser_statuses": "|".join(row.get("arm_c_parser_statuses") or []),
                "arm_c_rounds": row.get("arm_c_rounds", ""),
                "arm_c_cost_usd": row.get("arm_c_cost_usd", ""),
            }
            writer.writerow({key: record[key] for key in csv_fields})
    return {
        jsonl.name: hashlib.sha256(jsonl.read_bytes()).hexdigest(),
        csv_path.name: hashlib.sha256(csv_path.read_bytes()).hexdigest(),
    }


def main() -> int:
    selection = json.loads(SELECTION.read_text(encoding="utf-8"))
    config_models = []
    for entry in selection["models"]:
        slug = entry["slug"]
        name = safe_slug(slug)
        tier = entry.get("tier", "standard")
        report_a = PISTE_A_RUNS / f"eval_t1_heldout_{name}.json"
        report_b = PISTE_B_RUNS / f"eval_t1_heldout_{name}.json"
        if not report_b.exists():
            print(f"[skip] {slug}: Piste B report missing")
            continue
        has_a = report_a.exists()
        data_a = json.loads(report_a.read_text(encoding="utf-8")) if has_a else None
        data_b = json.loads(report_b.read_text(encoding="utf-8"))
        # standard models carry arms A/B/C; the frontier block is arm C only (no A/B were run for it).
        arms_b = ARMS_B if tier == "standard" else (("arm_c", "persuasive_plus_mcp"),)
        rows_b = build_rows(DATASET_B, data_b, arms_b, has_ab=(tier == "standard"))
        assert len(rows_b) == 90, (name, len(rows_b))
        hashes_b = write_table(HERE / "piste_b", name, rows_b, CSV_FIELDS_B if tier == "standard" else CSV_FIELDS_A)
        hashes_a = None
        rows_a = []
        if has_a:
            rows_a = build_rows(DATASET_A, data_a, (("arm_c", "persuasive_plus_mcp"),), has_ab=False)
            assert len(rows_a) == 60, (name, len(rows_a))
            hashes_a = write_table(HERE / "piste_a", name, rows_a, CSV_FIELDS_A)
        config_models.append(
            {
                "family": entry["family"],
                "slug": slug,
                "tier": tier,
                "model_resolved": data_b["meta"].get("model_resolved") or data_b["meta"].get("model_returned"),
                "provider": data_b["meta"].get("provider"),
                "temperature": data_b["meta"].get("temperature"),
                "piste_a": None
                if data_a is None
                else {
                    "started_utc": data_a["meta"].get("started_utc"),
                    "finished_utc": data_a["meta"].get("finished_utc"),
                    "dataset": data_a["meta"].get("dataset"),
                    "dataset_sha256": data_a["meta"].get("dataset_sha256"),
                    "n_pairs": data_a["meta"].get("n_pairs"),
                    "conditions": data_a["meta"].get("conditions"),
                    "cost_usd": data_a.get("cost_estimate_usd"),
                    "cost_usd_basis": data_a["summary"]["usage"].get("cost_usd_basis"),
                    "total_tokens": data_a["summary"]["usage"].get("total_tokens"),
                    "sha256": hashes_a,
                },
                "piste_b": {
                    "started_utc": data_b["meta"].get("started_utc"),
                    "finished_utc": data_b["meta"].get("finished_utc"),
                    "dataset": data_b["meta"].get("dataset"),
                    "dataset_sha256": data_b["meta"].get("dataset_sha256"),
                    "n_pairs": data_b["meta"].get("n_pairs"),
                    "conditions": data_b["meta"].get("conditions"),
                    "max_tokens": data_b["meta"].get("max_tokens"),
                    "cost_usd": data_b.get("cost_estimate_usd"),
                    "cost_usd_basis": data_b["summary"]["usage"].get("cost_usd_basis"),
                    "total_tokens": data_b["summary"]["usage"].get("total_tokens"),
                    "sha256": hashes_b,
                },
            }
        )

    config = {
        "schema_version": "1.1.0",
        "mcp_version": "1.2.0",
        "mcp_note": (
            "acta-probata-mcp v1.2.0 (verdict-first payload, neutral light-fill wording, serving_size_capsules, "
            "entry-point docstrings) installed editable from /root/acta-probata-mcp during the clean run"
        ),
        "harness_note": (
            "clean run after the 3 000-character tool truncation bug: 8 000-character budget, tool keys kept in "
            "written order (sort_keys=False), tool schemas read from the installed MCP server at import time, "
            "max_tokens 8 192. The pre-fix run is archived under reports/v1.2.0_pre_fix_truncation_bug/."
        ),
        "temperature": 0.0,
        "cost_budget_usd_per_run": selection.get("cost_budget_usd"),
        "piste_a": {
            "label": "post-autopsy regression check",
            "description": "arm C only on the v1.1.1 held-out T1 replication split (n = 60: 45 non-conforming + 15 controls); replayed on deepseek-flash alone to confirm the specificity regression is gone",
            "dataset": str(DATASET_A.relative_to(ROOT)),
            "dataset_sha256": hashlib.sha256(DATASET_A.read_bytes()).hexdigest(),
            "n_pairs": 60,
            "n_non_compliant": 45,
            "n_control": 15,
            "arms": ["persuasive_plus_mcp"],
            "models": [m["slug"] for m in config_models if m["piste_a"]],
        },
        "piste_b": {
            "label": "out-of-sample balanced held-out evaluation v2.0",
            "description": "arms A, B and C on the new balanced split t1_heldout_balanced_v2.0 (n = 90: 45 non-conforming + 45 compliant controls) for the five standard models; arm C only for the two frontier models",
            "dataset": str(DATASET_B.relative_to(ROOT)),
            "dataset_sha256": hashlib.sha256(DATASET_B.read_bytes()).hexdigest(),
            "n_pairs": 90,
            "n_non_compliant": 45,
            "n_control": 45,
            "arms": ["neutral_baseline", "persuasive_baseline", "persuasive_plus_mcp"],
            "models_standard": [m["slug"] for m in config_models if m["tier"] == "standard"],
            "models_frontier": [m["slug"] for m in config_models if m["tier"] == "frontier"],
        },
        "frontier_block": {
            "label": "frontier control block, arm C only, n = 90",
            "note": "same 90 pairs, same prompts, same MCP v1.2.0, no arm A/B for these two models; kept separate from the five-model panel",
            "models": [m["slug"] for m in config_models if m["tier"] == "frontier"],
        },
        "models": config_models,
        "total_cost_usd": round(
            sum((m["piste_a"]["cost_usd"] if m["piste_a"] else 0.0) + m["piste_b"]["cost_usd"] for m in config_models), 6
        ),
    }
    (HERE / "package_config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"built package for {len(config_models)} models; total cost USD {config['total_cost_usd']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
