"""v1.2.0 package: Piste A regression check, Piste B balanced held-out, recomputation and ledger."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "reports" / "reproducibility_t1_v1.2.0"
REQUIRED = (
    "build_v1_2_0_package.py",
    "build_error_ledger.py",
    "recompute_stats.py",
    "verified_metrics.json",
    "package_config.json",
)
LEDGER = ROOT / "reports" / "error_ledger_v1.0.jsonl"
LEDGER_SUMMARY = ROOT / "reports" / "error_ledger_summary.json"
FROZEN_SHA = "1fe9f389ae950d77ba84015a40714aafee0ce5f1c264ccb9e1a5658f567a217d"


def _pkg_json(name):
    return json.loads((PKG / name).read_text(encoding="utf-8"))


def test_package_files_and_frozen_dataset_integrity():
    for name in REQUIRED:
        assert (PKG / name).exists(), name
    assert hashlib.sha256((ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl").read_bytes()).hexdigest() == FROZEN_SHA
    config = _pkg_json("package_config.json")
    assert config["mcp_version"] == "1.2.0"
    assert config["piste_a"]["n_pairs"] == 60
    assert config["piste_a"]["n_control"] == 15
    assert config["piste_a"]["arms"] == ["persuasive_plus_mcp"]
    assert config["piste_b"]["n_pairs"] == 90
    assert config["piste_b"]["n_non_compliant"] == 45
    assert config["piste_b"]["n_control"] == 45
    assert len(config["models"]) == 7
    assert config["piste_a"]["models"] == ["deepseek-chat"]
    assert len(config["piste_b"]["models_standard"]) == 5
    assert sorted(config["frontier_block"]["models"]) == [
        "deepseek/deepseek-v4-pro",
        "google/gemini-3.1-pro-preview",
    ]
    assert config["piste_b"]["dataset_sha256"] == hashlib.sha256(
        (ROOT / "datasets" / "v1.1" / "t1_heldout_balanced_v2.0.jsonl").read_bytes()
    ).hexdigest()


def test_piste_a_and_piste_b_tables_have_one_file_per_model():
    config = _pkg_json("package_config.json")
    slugs = {model["slug"] for model in config["models"]}
    assert slugs == {
        "deepseek-chat",
        "qwen/qwen4-35b-a3b",
        "openai/gpt-4.1-mini",
        "anthropic/claude-haiku-5.5",
        "google/gemini-3.1-flash-lite",
        "deepseek/deepseek-v4-pro",
        "google/gemini-3.1-pro-preview",
    }
    files_a = sorted((PKG / "piste_a").glob("paired_results_*.jsonl"))
    files_b = sorted((PKG / "piste_b").glob("paired_results_*.jsonl"))
    assert len(files_a) == 1 and len(files_b) == 7
    assert [p.name for p in files_a] == ["paired_results_deepseek-chat.jsonl"]
    frontier = {m["slug"] for m in config["models"] if m.get("tier") == "frontier"}
    assert frontier == {"deepseek/deepseek-v4-pro", "google/gemini-3.1-pro-preview"}
    for path in files_a:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(rows) == 60
        assert sum(1 for row in rows if row["control_compliant"]) == 15
        assert all("arm_c_correct" in row and "arm_c_verdict" in row for row in rows)
        assert "sk-" not in path.read_text(encoding="utf-8")
        assert path.with_suffix(".csv").exists()
    for path in files_b:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(rows) == 90
        assert sum(1 for row in rows if row["control_compliant"]) == 45
        assert "arm_c_correct" in rows[0] and "arm_c_parser_statuses" in rows[0]
        if path.stem.endswith("deepseek_deepseek-v4-pro") or path.stem.endswith("google_gemini-3_1-pro-preview"):
            # frontier control block: arm C only, no arm A/B
            assert "arm_a_correct" not in rows[0] and "arm_b_correct" not in rows[0]
        else:
            for key in ("arm_a_correct", "arm_b_correct"):
                assert key in rows[0]
        assert "sk-" not in path.read_text(encoding="utf-8")
        assert path.with_suffix(".csv").exists()


def test_recompute_stats_reproduces_the_stored_metrics_for_every_model():
    result = subprocess.run(
        [sys.executable, str(PKG / "recompute_stats.py")],
        capture_output=True,
        text=True,
        check=True,
        cwd=str(ROOT),
    )
    recomputed = json.loads(result.stdout)
    stored = _pkg_json("verified_metrics.json")
    assert recomputed == stored
    assert stored["models_evaluated"] == 7
    for name, block in stored["models"].items():
        if "piste_a" in block:
            piste_a = block["piste_a"]
            assert piste_a["verification"]["all_match"] is True, name
            assert piste_a["arms"]["arm_c"]["sensitivity"]["n"] == 45
            assert piste_a["arms"]["arm_c"]["specificity"]["n"] == 15
            assert "mcnemar_v1_1_1_vs_v1_2_0_arm_c" in piste_a
            assert piste_a["cost_usd"] is not None
        piste_b = block["piste_b"]
        assert piste_b["verification"]["all_match"] is True, name
        assert piste_b["n_pairs"] == 90 and piste_b["n_non_conforming"] == 45 and piste_b["n_controls"] == 45
        assert piste_b["cost_usd"] is not None
        assert "insufficient_data" in piste_b
        if piste_b["tier"] == "frontier":
            assert piste_b["arms_run"] == ["arm_c"]
            assert set(piste_b["arms"]) == {"arm_c"}
            assert "mcnemar" not in piste_b
            continue
        assert piste_b["arms_run"] == ["arm_a", "arm_b", "arm_c"]
        for arm in ("arm_a", "arm_b", "arm_c"):
            assert piste_b["arms"][arm]["sensitivity"]["n"] == 45
            assert piste_b["arms"][arm]["specificity"]["n"] == 45
            assert "balanced_accuracy" in piste_b["arms"][arm]
        assert set(piste_b["mcnemar"]) == {"all_pairs_n90", "non_conforming_pairs_n45", "controls_n45"}
        for subset in piste_b["mcnemar"].values():
            assert set(subset) == {"arm_a_vs_arm_b", "arm_a_vs_arm_c", "arm_b_vs_arm_c"}
            for matrix in subset.values():
                assert "both_correct" in matrix and "mcnemar_exact_p" in matrix


def test_error_ledger_entries_are_complete_and_summary_matches():
    entries = [json.loads(line) for line in LEDGER.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(entries) > 0
    fields = {
        "error_id",
        "model_family",
        "model_slug",
        "mcp_version_before",
        "mcp_version_after",
        "ap_codes",
        "split_id",
        "pair_id",
        "expected",
        "observed_before",
        "root_cause_class",
        "structural_fix_applied",
        "observed_after_v1_2",
        "status",
    }
    allowed_causes = {
        "input_truncation",
        "llm_override_over_pass",
        "parser_status_ambiguity",
        "salt_hydration_truncation",
        "extraction_equivalence_double_count",
        "tool_not_called",
    }
    allowed_status = {"resolved_in_v1_2", "mitigated", "open_model_limitation"}
    for index, entry in enumerate(entries, start=1):
        assert fields <= set(entry), entry.get("error_id")
        assert entry["error_id"] == f"AP-ERR-{index:04d}"
        assert entry["mcp_version_before"] == "1.1.1"
        assert entry["mcp_version_after"] == "1.2.0"
        assert entry["root_cause_class"] in allowed_causes
        assert entry["status"] in allowed_status
        assert entry["split_id"] == "t1_heldout_replication_v1.0"
        assert entry["structural_fix_applied"]
        # Piste A was replayed on deepseek-flash only: the four other families carry a null after-state
        if entry["model_slug"] == "deepseek-flash":
            assert entry["observed_after_v1_2"] is not None
        assert "sk-" not in json.dumps(entry)

    summary = json.loads(LEDGER_SUMMARY.read_text(encoding="utf-8"))
    assert summary["ledger_sha256"] == hashlib.sha256(LEDGER.read_bytes()).hexdigest()
    assert summary["total_entries"] == len(entries)
    assert summary["overall"]["by_root_cause"] == {
        cause: sum(1 for entry in entries if entry["root_cause_class"] == cause) for cause in summary["root_cause_classes"]
    }
    assert summary["overall"]["by_status"] == {
        status: sum(1 for entry in entries if entry["status"] == status)
        for status in ("resolved_in_v1_2", "mitigated", "open_model_limitation")
    }
    assert sum(summary["overall"]["by_status"].values()) == len(entries)
    assert len(summary["by_model_family"]) == len({entry["model_family"] for entry in entries})
    assert len(summary["by_model_slug"]) == len({entry["model_slug"] for entry in entries})
    for family, block in summary["by_model_family"].items():
        assert block["entries"] == sum(1 for entry in entries if entry["model_family"] == family)
    assert "no average" in summary["note"].lower() or "No average" in summary["note"]
