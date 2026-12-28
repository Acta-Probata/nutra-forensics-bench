---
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

# Nutra-Forensics-Bench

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
| anthropic_claude-haiku-5_5 | 43.3% | 46.7% | 33.3% | 40.0% | 66.7% | 43.3% |
| deepseek-flash_reference | 15.0% | 97.8% | 66.7% | 82.2% | 33.3% | 90.0% |
| google_gemini-3_1-flash-lite | 43.3% | 46.7% | 33.3% | 40.0% | 66.7% | 43.3% |
| openai_gpt-4_1-mini | 11.7% | 51.1% | 40.0% | 45.6% | 60.0% | 48.3% |
| qwen_qwen4-35b-a3b | 48.3% | 75.6% | 53.3% | 64.4% | 46.7% | 70.0% |

Each model is reported on its own; no figure is averaged across models. The full metrics with Wilson
95% intervals and McNemar 2x2 matrices are in `verified_multimodel_metrics.json` of the benchmark
repository (`reports/reproducibility_t1_heldout_multimodel_v1.1/`). These are single-model evaluations on
synthetic T1 tasks: they do not establish autonomous compliance verdicts.

## MCP v1.2.0 balanced held-out evaluation (clean run, n = 90: 45 non-conforming, 45 compliant controls)

| Model | Arm C overall | Arm C sensitivity, n = 45 | Arm C specificity, n = 45 | Arm C false rejection rate | Arm C INSUFFICIENT_DATA |
| --- | --- | --- | --- | --- | --- |
| anthropic_claude-haiku-5_5 | 65/90 (72.2%) | 75.6% | 68.9% | 31.1% | 0/90 |
| deepseek-chat | 85/90 (94.4%) | 88.9% | 100.0% | 0.0% | 0/90 |
| google_gemini-3_1-flash-lite | 81/90 (90.0%) | 80.0% | 100.0% | 0.0% | 0/90 |
| openai_gpt-4_1-mini | 52/90 (57.8%) | 46.7% | 68.9% | 31.1% | 0/90 |
| qwen_qwen4-35b-a3b | 87/90 (96.7%) | 93.3% | 100.0% | 0.0% | 13/90 |

Frontier control block (arm C only, no arm A or B, never averaged with the panel):

| Model | Arm C overall | Arm C sensitivity, n = 45 | Arm C specificity, n = 45 | Arm C false rejection rate | Arm C INSUFFICIENT_DATA |
| --- | --- | --- | --- | --- | --- |
| deepseek_deepseek-v4-pro | 84/90 (93.3%) | 91.1% | 95.6% | 4.4% | 0/90 |
| google_gemini-3_1-pro-preview | 77/90 (85.6%) | 91.1% | 80.0% | 20.0% | 0/90 |

Failure-Mode Ledger: 123 entries, 95 resolved in v1.2, 22 mitigated,
6 open model limitations; 0 entry without an observed result after the fix.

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
