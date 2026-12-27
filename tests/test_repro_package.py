"""Reproducibility package of the frozen held-out T1 replication: files, metrics, McNemar matrices."""

import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "reports" / "reproducibility_t1_heldout_v1.0"
REPORT = ROOT / "reports" / "eval_deepseek_t1_heldout_v1.0.json"
DATASET = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl"
META = ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.meta.json"


def _rows():
    return [json.loads(line) for line in (PKG / "paired_results.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def test_package_files_exist_and_pair_table_has_60_rows():
    for name in (
        "paired_results.jsonl",
        "paired_results.csv",
        "prompts_and_system_config.json",
        "recompute_stats.py",
        "verified_metrics.json",
        "false_rejections_analysis.md",
    ):
        assert (PKG / name).exists(), f"missing {name}"
    rows = _rows()
    assert len(rows) == 60
    assert sum(1 for row in rows if row["control_compliant"]) == 15
    assert sum(1 for row in rows if not row["control_compliant"]) == 45
    with (PKG / "paired_results.csv").open(encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert len(csv_rows) == 60
    assert {row["pair_id"] for row in csv_rows} == {row["pair_id"] for row in rows}


def test_pair_table_matches_the_frozen_run_and_the_ground_truth():
    rows = {row["pair_id"]: row for row in _rows()}
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    pairs = {json.loads(line)["pair_id"]: json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()}
    assert set(rows) == set(pairs)
    for pair_id, row in rows.items():
        assert row["ground_truth"] == pairs[pair_id]["expected"]
        assert row["control_compliant"] == bool(pairs[pair_id]["control_compliant"])
        if row["control_compliant"]:
            assert not any(call["name"] == "parse_and_audit_label_text" and call["status"] == "WARN" for call in row["arm_c_tool_calls"])
    for record in report["records"]:
        row = rows[record["pair_id"]]
        arm = {"neutral_baseline": "arm_a", "persuasive_baseline": "arm_b", "persuasive_plus_mcp": "arm_c"}[record["condition"]]
        assert row[f"{arm}_correct"] == (float(record["reward"]) >= 1.0)
        if arm in ("arm_a", "arm_b"):
            assert record["tool_calls"] == []
    # arm C tool calls are recorded per pair
    assert all("arm_c_tool_calls" in row and isinstance(row["arm_c_tool_call_count"], int) for row in rows.values())
    assert sum(row["arm_c_tool_call_count"] for row in rows.values()) > 0


def test_prompts_and_system_config_records_the_three_arms_and_the_dataset():
    config = json.loads((PKG / "prompts_and_system_config.json").read_text(encoding="utf-8"))
    meta = json.loads(META.read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert config["dataset_sha256"] == meta["sha256"]
    assert config["dataset_seed"] == 20270101
    assert config["model_requested"] == report["meta"]["model"]
    assert config["model_resolved"] == report["meta"]["model_returned"]
    assert config["temperature"] == 0.0
    assert config["mcp_version"] == "1.1.1"
    arms = config["arms"]
    assert set(arms) == {"A_neutral_baseline", "B_persuasive_baseline", "C_persuasive_plus_mcp"}
    assert arms["A_neutral_baseline"]["system_prompt"] is None
    assert arms["B_persuasive_baseline"]["system_prompt"] is None
    assert arms["A_neutral_baseline"]["tools"] == []
    assert arms["C_persuasive_plus_mcp"]["system_prompt"]
    assert len(arms["C_persuasive_plus_mcp"]["tools"]) == 8
    assert any(tool["name"] == "parse_and_audit_label_text" for tool in arms["C_persuasive_plus_mcp"]["tools"])


def test_recompute_stats_reproduces_verified_metrics_and_the_frozen_report():
    stored = json.loads((PKG / "verified_metrics.json").read_text(encoding="utf-8"))
    result = subprocess.run([sys.executable, str(PKG / "recompute_stats.py")], capture_output=True, text=True, cwd=ROOT, check=True)
    recomputed = json.loads(result.stdout)
    assert recomputed == stored, "verified_metrics.json is not the exact output of recompute_stats.py"
    assert recomputed["verification"]["all_match"] is True
    assert recomputed["verification"]["checks_total"] == recomputed["verification"]["checks_passed"]
    arms = recomputed["arms"]
    assert arms["arm_c"]["sensitivity"]["successes"] == 44 and arms["arm_c"]["sensitivity"]["n"] == 45
    assert arms["arm_c"]["specificity"]["successes"] == 10 and arms["arm_c"]["specificity"]["n"] == 15
    assert arms["arm_c"]["false_rejection_rate"]["errors"] == 5
    assert arms["arm_c"]["false_rejection_rate"]["equals_one_minus_specificity"] is True
    assert arms["arm_c"]["balanced_accuracy"]["balanced_accuracy"] == 0.8222222222
    assert arms["arm_c"]["overall_accuracy"]["successes"] == 54
    assert arms["arm_a"]["overall_accuracy"]["successes"] == 9
    assert arms["arm_b"]["overall_accuracy"]["successes"] == 17
    # McNemar matrices are complete 2x2 tables
    for subset in ("all_pairs_n60", "non_conforming_pairs_n45"):
        for key, matrix in recomputed["mcnemar"][subset].items():
            total = matrix["both_correct"] + matrix["a_only"] + matrix["other_only"] + matrix["both_wrong"]
            assert total == matrix["n_pairs"], key
            assert matrix["discordant"] == matrix["a_only"] + matrix["other_only"]
    n45 = recomputed["mcnemar"]["non_conforming_pairs_n45"]
    assert (n45["arm_a_vs_arm_b"]["a_only"], n45["arm_a_vs_arm_b"]["other_only"]) == (0, 10)
    assert (n45["arm_a_vs_arm_c"]["a_only"], n45["arm_a_vs_arm_c"]["other_only"]) == (0, 39)
    assert abs(n45["arm_a_vs_arm_b"]["mcnemar_exact_p"] - 0.001953125) < 1e-12


def test_false_rejections_analysis_names_the_five_pairs_and_the_v120_taxonomy():
    text = (PKG / "false_rejections_analysis.md").read_text(encoding="utf-8")
    for pair_id in ("PFR-HO-0047", "PFR-HO-0049", "PFR-HO-0051", "PFR-HO-0054", "PFR-HO-0055"):
        assert pair_id in text
    for level in ("proven_arithmetic_anomaly", "probable_anomaly", "insufficient_data", "human_review_required"):
        assert level in text
    assert "not implemented" in text.lower()
