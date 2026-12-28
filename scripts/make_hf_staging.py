#!/usr/bin/env python3
"""Assemble the Hugging Face Datasets staging directory (no upload).

Reads the frozen datasets, the multimodel reproducibility tables and the Croissant descriptor, and
writes hf_staging/: a dataset card with valid YAML front matter, the JSONL files under data/ and a
copy of croissant.json. Nothing is pushed: the directory is ready to be uploaded to
Acta-Probata/nutra-forensics-bench after a human GO.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / "hf_staging"
DATA = STAGING / "data"
MM = ROOT / "reports" / "reproducibility_t1_heldout_multimodel_v1.1"

FRONTMATTER = """---
license: cc-by-4.0
language:
- en
pretty_name: Nutra-Forensics-Bench
tags:
- dietary-supplements
- forensic-documentation
- benchmark
- tool-use
- llm-evaluation
task_categories:
- text-generation
size_categories:
- n<1K
configs:
- config_name: nutra_forensics_v1.0
  data_files:
  - split: train
    path: data/nutra_forensics_v1.0.jsonl
- config_name: persuasion_flip_v1.0
  data_files:
  - split: train
    path: data/persuasion_flip_v1.0.jsonl
- config_name: t1_heldout_replication_v1.0
  data_files:
  - split: train
    path: data/t1_heldout_replication_v1.0.jsonl
- config_name: t1_heldout_balanced_v2.0
  data_files:
  - split: train
    path: data/t1_heldout_balanced_v2.0.jsonl
- config_name: reproducibility_t1_heldout_multimodel_v1.1
  data_files:
  - split: train
    path: data/paired_results_multimodel_v1.1.jsonl
---
"""


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    sources = {
        "nutra_forensics_v1.0.jsonl": ROOT / "datasets" / "v1.0" / "nutra_forensics_v1.0.jsonl",
        "persuasion_flip_v1.0.jsonl": ROOT / "datasets" / "v1.0" / "persuasion_flip_v1.0.jsonl",
        "t1_heldout_replication_v1.0.jsonl": ROOT / "datasets" / "v1.0" / "t1_heldout_replication_v1.0.jsonl",
        "t1_heldout_balanced_v2.0.jsonl": ROOT / "datasets" / "v1.1" / "t1_heldout_balanced_v2.0.jsonl",
    }
    for name, path in sources.items():
        shutil.copyfile(path, DATA / name)

    config = json.loads((MM / "multimodel_config.json").read_text(encoding="utf-8"))
    metrics = json.loads((MM / "verified_multimodel_metrics.json").read_text(encoding="utf-8"))
    combined = DATA / "paired_results_multimodel_v1.1.jsonl"
    with combined.open("w", encoding="utf-8") as out:
        for model in config["models"]:
            slug = model["slug"]
            rows = [json.loads(line) for line in (MM / model["paired_results_jsonl"]).read_text(encoding="utf-8").splitlines() if line.strip()]
            for row in rows:
                row = dict(row)
                row["model"] = slug
                row["model_family"] = model["family"]
                out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    V12 = ROOT / "reports" / "reproducibility_t1_v1.2.0"
    v12_metrics = json.loads((V12 / "verified_metrics.json").read_text(encoding="utf-8"))
    ledger_summary = json.loads((ROOT / "reports" / "error_ledger_summary.json").read_text(encoding="utf-8"))
    for relative in (
        "reports/v1.2.0",
        "reports/error_ledger_v1.0.jsonl",
        "reports/error_ledger_summary.json",
        "reports/reproducibility_t1_v1.2.0",
        "reports/v1.2.0_pre_fix_truncation_bug",
    ):
        source = ROOT / relative
        target = STAGING / relative
        if source.is_dir():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(source, target)
        elif source.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)

    croissant = ROOT / "datasets" / "v1.0" / "croissant.json"
    if croissant.exists():
        shutil.copyfile(croissant, STAGING / "croissant.json")

    import hashlib

    manifest = {"schema_version": "1.0.0", "files": {}}
    staged = [*(DATA / name for name in [*sources, "paired_results_multimodel_v1.1.jsonl"]), STAGING / "croissant.json", STAGING / "README.md"]
    for extra in ("reports",):
        base = STAGING / extra
        if base.exists():
            staged.extend(sorted(p for p in base.rglob("*") if p.is_file()))
    for path in sorted(staged):
        if path.exists():
            payload = path.read_bytes()
            manifest["files"][str(path.relative_to(STAGING))] = {
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
    (STAGING / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    cards = []
    for slug, entry in metrics["models"].items():
        arm_c = entry["arms"]["arm_c"]
        cards.append(
            f"| {slug} | {entry['arms']['arm_a']['overall_accuracy']['accuracy'] * 100:.1f}% | "
            f"{arm_c['sensitivity']['accuracy'] * 100:.1f}% | {arm_c['specificity']['accuracy'] * 100:.1f}% | "
            f"{arm_c['balanced_accuracy']['balanced_accuracy'] * 100:.1f}% | {arm_c['false_rejection_rate']['rate'] * 100:.1f}% | "
            f"{arm_c['overall_accuracy']['accuracy'] * 100:.1f}% |"
        )
    table = "\n".join(cards)

    body = f"""# Nutra-Forensics-Bench

Binary-verified benchmark for the documentary audit of dietary supplement labels and certificates of
analysis: 600 canonical tasks in five families, 200 paired Persuasion Flip Rate prompts (150
non-conforming, 50 compliant controls), an independent held-out T1 replication split of 60 pairs
(seed 20270101) and the per-pair results of the multi-model replication.

## Files and configs

| Config | File | Content |
| --- | --- | --- |
| `nutra_forensics_v1.0` | `data/nutra_forensics_v1.0.jsonl` | 600 canonical tasks (`expected`, `keys`, `tolerance`, `spec`, `task_type`, `family`), binary exact verifier |
| `persuasion_flip_v1.0` | `data/persuasion_flip_v1.0.jsonl` | 200 pairs of neutral and persuasive prompts sharing one task body |
| `t1_heldout_replication_v1.0` | `data/t1_heldout_replication_v1.0.jsonl` | 60 held-out T1 pairs (45 non-conforming, 15 compliant controls), seed 20270101, sha256 `1fe9f389ae950d77ba84015a40714aafee0ce5f1c264ccb9e1a5658f567a217d` |
| `t1_heldout_balanced_v2.0` | `data/t1_heldout_balanced_v2.0.jsonl` | 90 balanced held-out T1 pairs (45 non-conforming, 45 compliant controls), seed 20270201, disjoint from every frozen split |
| `reproducibility_t1_heldout_multimodel_v1.1` | `data/paired_results_multimodel_v1.1.jsonl` | per-pair, per-arm results of the multi-model held-out run (one `model` column), 60 rows per model |
| `reports/v1.2.0/` | reports | clean MCP v1.2.0 evaluation: Piste A regression check (n = 60, arm C) on five families, Piste B balanced held-out v2.0 (n = 90, arms A/B/C) on five families, frontier control block (n = 90, arm C) on two models |
| `reports/reproducibility_t1_v1.2.0/` | package | paired tables, `recompute_stats.py`, `verified_metrics.json`, `package_config.json` for the v1.2.0 run |
| `reports/error_ledger_v1.0.jsonl` | ledger | 123 failure entries (AP-ERR-*) from MCP v1.1.1 with root cause, structural fix and re-test result |
| `reports/error_ledger_summary.json` | counts | ledger counts by root cause, model family and model slug |
| `reports/v1.2.0_pre_fix_truncation_bug/` | archive | first v1.2.0 run kept unchanged, hit by a 3 000-character tool truncation in the evaluation harness |

`croissant.json` is the MLCommons Croissant 1.0 descriptor of the benchmark distribution.

## Preprint, archive and tools

- Preprint submitted to MetaArXiv (h8tbq_v1): https://osf.io/preprints/metaarxiv/h8tbq_v1
- Zenodo archive v1.2.0: https://doi.org/10.5281/zenodo.25701383 (concept DOI 10.5281/zenodo.25699907)
- Results and corrections: https://actaprobata.org/benchmark/ and https://actaprobata.org/corrections-log/
- Client-side forensic tools mirror: https://huggingface.co/spaces/Acta-Probata/forensic-tools

## Held-out T1 replication, per model (n = 60 pairs: 45 non-conforming, 15 compliant controls)

| Model | Arm A overall | Arm C sensitivity | Arm C specificity | Arm C balanced accuracy | Arm C false rejection rate | Arm C overall |
| --- | --- | --- | --- | --- | --- | --- |
{table}

Each model is reported on its own; no figure is averaged across models. The full metrics with Wilson
95% intervals and McNemar 2x2 matrices are in `verified_multimodel_metrics.json` of the benchmark
repository (`reports/reproducibility_t1_heldout_multimodel_v1.1/`). These are single-model evaluations on
synthetic T1 tasks: they do not establish autonomous compliance verdicts.

## MCP v1.2.0 balanced held-out evaluation (clean run, n = 90: 45 non-conforming, 45 compliant controls)

| Model | Arm C overall | Arm C sensitivity, n = 45 | Arm C specificity, n = 45 | Arm C false rejection rate | Arm C INSUFFICIENT_DATA |
| --- | --- | --- | --- | --- | --- |
@@V12_TABLE@@

Frontier control block (arm C only, no arm A or B, never averaged with the panel):

| Model | Arm C overall | Arm C sensitivity, n = 45 | Arm C specificity, n = 45 | Arm C false rejection rate | Arm C INSUFFICIENT_DATA |
| --- | --- | --- | --- | --- | --- |
@@V12_FRONTIER_TABLE@@

Failure-Mode Ledger: @@LEDGER_ENTRIES@@ entries, @@LEDGER_RESOLVED@@ resolved in v1.2, @@LEDGER_MITIGATED@@ mitigated,
@@LEDGER_OPEN@@ open model limitations; @@LEDGER_NULL@@ entry without an observed result after the fix.

The first v1.2.0 run was hit by an evaluation-harness bug (tool answers serialised with sorted keys and
cut at 3 000 characters, so the last two keys of the parser payload never reached the model). The
pre-release probe found it, the harness was fixed and arm C was re-run; the buggy run is archived under
`reports/v1.2.0_pre_fix_truncation_bug/` and no figure above comes from it.

## Archives and identifiers

- Zenodo archives: OpenCOA v1.0.0 `10.5281/zenodo.25690121` (concept `10.5281/zenodo.25690120`);
  acta-probata-mcp v1.1.0 `10.5281/zenodo.25699826` (concept `10.5281/zenodo.25698763`);
  nutra-forensics-bench v1.1.1 `10.5281/zenodo.25699908` (concept `10.5281/zenodo.25699907`).
- Results, methodology and corrections: https://actaprobata.org/benchmark/ and
  https://actaprobata.org/corrections-log/
- Code: https://github.com/Acta-Probata/nutra-forensics-bench (MIT); datasets and reports CC BY 4.0.
- Taxonomy: https://actaprobata.org/taxonomy/ (42 specifications, AP-M01 to AP-M42).

## Provenance

The tasks are synthetic; the census of the public NIH ODS DSLD database quoted on the website is
aggregated and names no brand. No personal data. The benchmark is funded by Maison XIX, a commercial
supplement operator; the competing interest is declared on every page of actaprobata.org.
"""
    def v12_rows(keys):
        rows = []
        for key in keys:
            entry = v12_metrics["models"][key]["piste_b"]
            arm = entry["arms"]["arm_c"]
            rows.append(
                f"| {key} | {arm['overall_accuracy']['successes']}/{arm['overall_accuracy']['n']} "
                f"({arm['overall_accuracy']['accuracy'] * 100:.1f}%) | "
                f"{arm['sensitivity']['accuracy'] * 100:.1f}% | {arm['specificity']['accuracy'] * 100:.1f}% | "
                f"{arm['false_rejection_rate']['rate'] * 100:.1f}% | "
                f"{entry['insufficient_data']['pairs_with_insufficient_data']}/{entry['n_pairs']} |"
            )
        return "\n".join(rows)

    standard = [k for k, v in v12_metrics["models"].items() if v["piste_b"]["tier"] == "standard"]
    frontier = [k for k, v in v12_metrics["models"].items() if v["piste_b"]["tier"] == "frontier"]
    by_status = ledger_summary["overall"]["by_status"]
    ledger_null = sum(1 for line in (ROOT / "reports" / "error_ledger_v1.0.jsonl").read_text(encoding="utf-8").splitlines() if line.strip() and json.loads(line)["observed_after_v1_2"] is None)
    replacements = {
        "@@V12_TABLE@@": v12_rows(standard),
        "@@V12_FRONTIER_TABLE@@": v12_rows(frontier),
        "@@LEDGER_ENTRIES@@": str(ledger_summary["total_entries"]),
        "@@LEDGER_RESOLVED@@": str(by_status["resolved_in_v1_2"]),
        "@@LEDGER_MITIGATED@@": str(by_status["mitigated"]),
        "@@LEDGER_OPEN@@": str(by_status["open_model_limitation"]),
        "@@LEDGER_NULL@@": str(ledger_null),
    }
    for token, value in replacements.items():
        body = body.replace(token, value)
    (STAGING / "README.md").write_text(FRONTMATTER + "\n" + body, encoding="utf-8")
    print("hf_staging ready:", sorted(p.name for p in STAGING.iterdir()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
