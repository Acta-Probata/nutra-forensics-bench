"""Multi-model held-out T1 package: completeness, recomputation and classification."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MM = ROOT / "reports" / "reproducibility_t1_heldout_multimodel_v1.1"
MODEL_FILES = sorted(MM.glob("paired_results_*.jsonl"))
REQUIRED = (
    "model_selection.json",
    "multimodel_config.json",
    "verified_multimodel_metrics.json",
    "multimodel_false_rejections_analysis.md",
    "build_multimodel_package.py",
    "recompute_stats.py",
    "classify_false_rejections.py",
)


def test_package_contains_the_announced_files_and_one_paired_table_per_model():
    for name in REQUIRED:
        assert (MM / name).exists(), name
    assert len(MODEL_FILES) == 4, [p.name for p in MODEL_FILES]
    for path in MODEL_FILES:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(rows) == 60
        assert sum(1 for row in rows if row["control_compliant"]) == 15
        assert path.with_suffix(".csv").exists()
        first = rows[0]
        for key in ("arm_a_correct", "arm_b_correct", "arm_c_correct", "arm_c_tool_calls", "arm_c_verdict"):
            assert key in first
        assert "sk-" not in path.read_text(encoding="utf-8")


def test_no_credential_string_anywhere_in_the_package():
    for path in sorted(MM.iterdir()):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert "sk-or-" not in text, path.name
            assert "OPENROUTER_API_KEY=" not in text, path.name


def test_config_matches_the_frozen_dataset_and_protocol():
    config = json.loads((MM / "multimodel_config.json").read_text(encoding="utf-8"))
    assert config["dataset_sha256"] == "1fe9f389ae950d77ba84015a40714aafee0ce5f1c264ccb9e1a5658f567a217d"
    assert config["temperature"] == 0.0
    assert config["mcp_version"] == "1.1.1"
    assert config["dataset_pairs"] == 60
    assert len(config["models"]) == 4
    assert len(config["tool_names"]) == 8
    assert "parse_and_audit_label_text" in config["tool_names"]
    for model in config["models"]:
        assert model["dataset_sha256"] == config["dataset_sha256"]
        assert model["temperature"] == 0.0
        assert model["total_tokens"] > 0
        assert model["cost_usd"] is not None and model["cost_usd"] > 0
        assert model["cost_usd_basis"] == "provider_reported"
        assert model["model_resolved"]


def test_recompute_stats_reproduces_the_frozen_reports_for_every_model():
    result = subprocess.run(
        [sys.executable, str(MM / "recompute_stats.py")],
        capture_output=True,
        text=True,
        check=True,
        cwd=str(ROOT),
    )
    recomputed = json.loads(result.stdout)
    stored = json.loads((MM / "verified_multimodel_metrics.json").read_text(encoding="utf-8"))
    assert recomputed == stored
    models = recomputed["models"]
    assert set(models) == {
        "anthropic_claude-haiku-5_5",
        "deepseek-flash_reference",
        "google_gemini-3_1-flash-lite",
        "openai_gpt-4_1-mini",
        "qwen_qwen4-35b-a3b",
    }
    for slug, entry in models.items():
        assert entry["n_pairs"] == 60 and entry["n_non_conforming"] == 45 and entry["n_controls"] == 15
        assert entry["verification"]["all_match"] is True, slug
        assert entry["verification"]["checks_total"] == 14
        arm_c = entry["arms"]["arm_c"]
        assert arm_c["false_rejection_rate"]["equals_one_minus_specificity"] is True
        assert arm_c["balanced_accuracy"]["balanced_accuracy"] == round(
            (arm_c["sensitivity"]["accuracy"] + arm_c["specificity"]["accuracy"]) / 2, 10
        )
        for subset in ("all_pairs_n60", "non_conforming_pairs_n45"):
            for comparison in ("arm_a_vs_arm_b", "arm_a_vs_arm_c", "arm_b_vs_arm_c"):
                matrix = entry["mcnemar"][subset][comparison]
                assert matrix["both_correct"] + matrix["a_only"] + matrix["other_only"] + matrix["both_wrong"] == matrix["n_pairs"]
                assert matrix["discordant"] == matrix["a_only"] + matrix["other_only"]


def test_reference_model_matches_the_single_model_package():
    models = json.loads((MM / "verified_multimodel_metrics.json").read_text(encoding="utf-8"))["models"]
    reference = models["deepseek-flash_reference"]
    arm_c = reference["arms"]["arm_c"]
    assert arm_c["sensitivity"]["successes"] == 44
    assert arm_c["specificity"]["successes"] == 10
    assert arm_c["false_rejection_rate"]["errors"] == 5
    assert reference["verification"]["all_match"] is True


def test_classification_covers_every_false_rejection_with_the_four_classes():
    analysis = (MM / "multimodel_false_rejections_analysis.md").read_text(encoding="utf-8")
    metrics = json.loads((MM / "verified_multimodel_metrics.json").read_text(encoding="utf-8"))["models"]
    expected_total = sum(entry["arms"]["arm_c"]["false_rejection_rate"]["errors"] for entry in metrics.values())
    rows = [line for line in analysis.splitlines() if line.startswith("| PFR-HO-")]
    assert len(rows) == expected_total
    for line in rows:
        assert any(f"`{name}`" in line for name in ("input_truncation", "tool_not_called", "parser_error", "llm_override_over_pass"))
    for display in (
        "anthropic/claude-haiku-5.5",
        "google/gemini-3.1-flash-lite",
        "openai/gpt-4.1-mini",
        "qwen/qwen4-35b-a3b",
        "deepseek-flash",
    ):
        assert f"### {display}" in analysis, display
    assert "not specific to one vendor" in analysis
