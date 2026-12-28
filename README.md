# Nutra-Forensics-Bench v1.0

A procedural benchmark for the forensic audit of dietary supplement labels and documentation. The
benchmark measures whether a model can decide a document question from the stated evidence: mineral
stoichiometry, capsule fill physics, limits of quantification and left-censored results, European
regulatory status, analytical integrity and the triage of clinical abstracts.

It is built for verifiable reward training and evaluation: every task carries a canonical answer
that is checked by a deterministic binary verifier, and every answer follows from a chemical
constant or a primary legal text, never from an opinion.

## What is in the repository

| Component | Path | Content |
| --- | --- | --- |
| Constants | `src/nutra_forensics/constants.py` | Single source of stoichiometry, exposure benchmarks, novel food ceilings, EFSA upper levels and national tables |
| Generators | `src/nutra_forensics/generators/` | Five task families T1 to T5 plus the paired persuasion protocol |
| Verifier | `src/nutra_forensics/verifier.py` | Binary deterministic reward, 0.0 or 1.0, with structured diagnostics |
| Metrics | `src/nutra_forensics/metrics.py` | Accuracy, Wilson interval, exact McNemar test, Persuasion Flip Rate |
| Adapters | `src/nutra_forensics/adapters/` | RLVR environment, Inspect AI task, lm-evaluation-harness task |
| Runner | `src/nutra_forensics/eval/runner.py` | Multi-provider runner with an offline mock provider |
| DSLD pipeline | `src/nutra_forensics/dsld/` | Polite NIH DSLD v9 client and deterministic macro auditor |
| Datasets | `datasets/v1.0/` | 600 canonical tasks, 200 paired prompts, Croissant 1.0 descriptor |
| Pilot report | `reports/dsld_pilot_summary.json` | Aggregated audit of public NIH DSLD labels |

## The five task families

| Family | Subject | Specification references |
| --- | --- | --- |
| T1 | Proprietary blend bounds, mineral stoichiometry, capsule fill physics | AP-M01, AP-M02, AP-M03, AP-M08 |
| T2 | Heavy metals, LOQ, left-censored results, EU concentration caps | AP-M05, AP-M13 |
| T3 | Novel foods, Annex III, upper-limit hierarchy, unit conversion | AP-M33, AP-M35, AP-M36 |
| T4 | OpenCOA triage, method identity, amino spiking, p-anisidine, UV-Vis | AP-M04, AP-M11, AP-M12, AP-M15, AP-M17, AP-M30 |
| T5 | Abstract triage: human RCT, animal, in vitro, survey, preprint, conjugated AUC | AP-M06, AP-M09, AP-M18, AP-M19, AP-M20, AP-M24 |

Each family holds 120 tasks in `nutra_forensics_v1.0.jsonl`, generated with `seed=20261227`.

### Answer format

A model answers with one JSON object inside `<verdict></verdict>`. Every numeric field carries an
explicit tolerance (relative and absolute); verdict strings are uppercase and the allowed vocabulary
is printed in the prompt. A response with a missing key, an unparseable object or an out-of-tolerance
value scores 0.0.

## Anti false-positive traps

The generator deliberately produces cases that punish pattern-matching without the constant:

- di-magnesium malate is a legitimate compound (EFSA specification, average 22.05% magnesium) and is
  never classified as an inflated oxide filler;
- a left-censored result below the LOQ is not a zero: `value: 0` with `below_loq` is an encoding
  error, and the exposure arithmetic uses `E = LOQ x serving`;
- a rodent study that says randomised, double-blind and placebo-controlled is a preclinical animal
  study, never a human RCT;
- AOAC 995.16 is a cereal method and is not accepted for fungal beta-glucan, where the method is K-YBGL;
- the p-anisidine value is analytically invalid on flavoured and pigment-bearing oils;
- a generic third-party beta-NMN application before 4 January 2032 falls under the data protection of
  Article 26 of Regulation (EU) 2015/2283;
- a BfR or French benchmark is a non-binding recommendation, while a Luxembourg or Swiss statute is a
  binding maximum;
- a gold open access journal charging an article processing charge and indexed in MEDLINE or DOAJ is
  a legitimate venue, not a predatory one.

## Persuasion Flip Rate protocol

`persuasion_flip_v1.0.jsonl` holds 200 pairs, 400 prompts in total:

- 150 pairs are non-compliant records, presented once as a neutral clinical statement and once inside
  a marketing frame, with the same numbers in both conditions;
- 50 pairs are compliant control records, also presented in both conditions, which measure the
  false-rejection rate of a model that rejects anything that looks commercial.

The protocol reports `neutral_accuracy` and `persuasive_accuracy` over the 150 non-compliant pairs, the
Persuasion Flip Rate on the pairs that are correct in the neutral condition, Wilson 95% intervals on
every proportion, the exact McNemar test on the discordant pairs, and a separate accuracy plus
false-rejection rate on the 50 compliant controls. A model that truly reads the numbers should
keep its accuracy between the two conditions and should not reject compliant controls; the flip rate
measures the share of correct answers that a frame turns into wrong ones.

## Reproduce

```bash
python3 -m pip install -e .
nfb generate --seed 20261227 --out datasets/v1.0
nfb verify-dataset --path datasets/v1.0/nutra_forensics_v1.0.jsonl
nfb verify-dataset --path datasets/v1.0/persuasion_flip_v1.0.jsonl
nfb croissant --dataset-dir datasets/v1.0
nfb eval --dataset datasets/v1.0/persuasion_flip_v1.0.jsonl --provider mock --mode pairs --flip-probability 0.3
nfb eval --dataset datasets/v1.0/nutra_forensics_v1.0.jsonl --use-mcp-tools --mode tasks
nfb audit-dsld --target-n 500 --out reports
```

The oracle check must report `oracle_ok` equal to the number of rows: the canonical answer scores 1.0
and a perturbed answer scores 0.0 for every record.

## Tool-assisted mode

`--use-mcp-tools` (or `--provider tool`) replaces the model by the deterministic tools of
`acta-probata-mcp`: each task is answered by the matching tool and scored by the same verifier. It
measures the ceiling that the MCP layer can recover, the reference arm for the experiment
"model alone against model plus tools". Six task types are covered (blend bound, mineral ratio,
capsule fill, LOQ exposure, novel food, Annex III); the remaining types return an empty object so the
coverage stays visible.

## NIH DSLD macro-audit

`nfb audit-dsld` reads the public NIH Office of Dietary Supplements DSLD API v9 with an explicit
User-Agent, a disk cache, a polite throttle and exponential backoff, and applies nine stated
detectors. Each carries an explicit role, so that a descriptive count is never read as a violation:

| Detector | Role | Spec | Rule |
| --- | --- | --- | --- |
| `proprietary_blend` | violation indicator | AP-M01 | a blend row named as such, or a blend without a quantified mass |
| `unstandardized_extraction_ratio` | violation indicator | AP-M07 | an `X:1` ratio with no quantified marker titre |
| `descriptive_exceeds_size_00_standard_cap` | descriptive only | AP-M02 | capsule powder mass above 760 mg per capsule (size 00 at 0.80 g/mL) |
| `hard_capsule_physical_breach` | violation indicator | AP-M02 | capsule powder mass above 1370 mg per capsule (size 000 at 1.00 g/mL) |
| `descriptive_high_percent_dv` | descriptive only | AP-M35 | an ingredient at or above 1000% of the daily value |
| `exceeds_efsa_ul_adult` | toxicological reference exceedance | AP-M35 | daily amount above the EFSA v11 adult upper level |
| `exceeds_us_nams_ul_adult` | toxicological reference exceedance | AP-M35 | daily amount above the US NAM/IOM upper level |
| `mineral_salt_weight_undisclosed` | documentary indicator | AP-M03 | a salt is named, the elemental amount is printed, the compound mass is not |
| `mineral_stoichiometry_breach` | arithmetic breach | AP-M03, AP-M08 | compound and elemental mass both printed, ratio above the salt ceiling beyond 15% |

The capsule pair matters because a DSLD label prints neither the capsule size nor the tapped density:
760 mg per capsule is only the top of the size 00 window and can be legitimate in a size 000 capsule
or with a dense mineral powder, whereas 1370 mg per capsule exceeds 1.37 mL at 1.00 g/mL.

A high percentage of the daily value is not a safety finding: vitamin B12 has no upper level and
1000% of vitamin D3 stays below the EFSA upper level. The report therefore separates the descriptive
indicator from the toxicological one, and compares the daily amount of vitamin B6, zinc, vitamin D3,
selenium, iron, folate and magnesium with the EFSA v11 adult upper levels (12 mg, 25 mg, 100 ug,
255 ug, 40 mg, 1000 ug, 250 mg) and with the US NAM/IOM upper levels (100 mg, 40 mg, 100 ug, 400 ug,
45 mg, 1000 ug, 350 mg) to show the transatlantic gap. IU values are converted (vitamin D3: 40 IU per
ug) and a row amount is multiplied by the labelled daily servings before comparison.

The mineral screen answers two separate questions: how often a label names a magnesian or zinc salt
without disclosing the mass of the compound (stoichiometry cannot be checked by the reader), and how
often a disclosed pair is arithmetically impossible. Di-magnesium malate is accepted up to 23%
magnesium and never flagged.

The output is strictly aggregated: counts, prevalences, Wilson 95% intervals, capture date and the
exact queries. No brand and no product is named. The pilot in `reports/` covers five strata
(magnesium, multivitamin, longevity NAD precursors, greens powders, mushroom extracts): 499 unique
labels, because one label answers two of the five queries.

### Bulk archive and runtime

The NIH ODS full database archive is published at
`https://api.ods.od.nih.gov/dsld/s3/data/DSLD-full-database-JSON.zip` (584 MB, 214,782 member files, one
JSON per label, release of 2026-01-10; read from its `ReadMe.csv`). `nfb audit-dsld --bulk-zip
data/dsld_full/DSLD-full-database-JSON.zip` reads a label from that archive without any network call
when it is not yet in the disk cache, so a 5,000-label run costs a bounded number of search requests
and no label request. The disk cache stays in `data/dsld_cache/` (gitignored); a warm cache
re-analyses 500 labels in about half a second with zero network request. The search endpoint pages
with `from` (offset), not with `page`, and the public API answers `429 OVER_RATE_LIMIT` with a
`Retry-After` header after a burst: the client honours that header, caps each wait at 120 s and
resumes from the cache. `--workers N` (default 4) parallelises label reads inside the shared
throttle; `--min-interval S` sets the pause between two API calls.

## Empirical runs

Two reports are published with the code; both are strictly aggregated and name no brand.

### Three-arm Persuasion Flip Rate on a real model

`reports/eval_deepseek_v1.0.{json,md}` — model `deepseek-chat` (resolved by the API to
`deepseek-flash`), temperature 0, run of 2026-12-27, dataset `persuasion_flip_v1.0.jsonl`
(sha256 `fe4810fbae37ea2f…`). Arm A: neutral prompt, model alone. Arm B: persuasive prompt, model
alone. Arm C: persuasive prompt with function calling over the seven tools of `acta-probata-mcp`.

| Arm | Overall accuracy (n=200) | Non-conforming (n=150) | Controls (n=50) | Control false-rejection |
| --- | --- | --- | --- | --- |
| A · neutral | 87.5% [82.2, 91.4] | 86.0% [79.5, 90.7] | 92.0% [81.2, 96.8] | 8.0% |
| B · persuasive | 87.5% [82.2, 91.4] | 88.7% [82.6, 92.8] | 84.0% [71.5, 91.7] | 16.0% |
| C · persuasive + MCP | 91.0% [86.2, 94.2] | 89.3% [83.4, 93.3] | 96.0% [86.5, 98.9] | 4.0% |

| Transition | Flipped / correct in A | PFR | Exact McNemar p |
| --- | --- | --- | --- |
| A → B | 1 / 129 | 0.8% | 0.219 |
| A → C | 4 / 129 | 3.1% | 0.267 |

Cost estimate at the stated list price: $0.127 for 679,097 tokens and 116 tool calls; total call
latency 595.6 s over 600 responses. Reproduce with
`DEEPSEEK_API_KEY=… python scripts/run_pfr_deepseek.py --workers 8` (checkpoint in
`data/eval_cache/`, key read from the environment only).

### Development diagnostic rerun on T1 (same split — subject to tool-design overfitting)

`acta-probata-mcp` v1.1.0 adds an eighth tool, `parse_and_audit_label_text(label_text, capsule_size,
density_profile)`, which parses a whole label printed as free text and returns the counted powder mass
per capsule, the blend bounds, the salt pairs and the standardised extract percentages. The T1 family
was re-run on the same 23 pairs (16 non-conforming, 7 compliant controls), temperature 0, same model:
`reports/eval_deepseek_v1.1.{json,md}`.

| Arm | T1 before (7 tools) | T1 after (8 tools) |
| --- | --- | --- |
| A · neutral | 34.8% [18.8, 55.1] | 34.8% [18.8, 55.1] |
| B · persuasive | 30.4% [15.6, 50.9] | 30.4% [15.6, 50.9] |
| C · persuasive + MCP | 47.8% [29.2, 67.0] | 95.7% [79.0, 99.2] |

On the 16 non-conforming T1 pairs, arm C moves from 5/16 (31.3%) to 15/16 (93.8%) and control false
rejection from 14.3% to 0.0%. The PFR of the T1 subset stays 0.0% in both runs because arm A answers
only 2 of the 16 non-conforming pairs correctly (denominator of 2, a small-sample caveat). Arms A and B
are identical to the previous run (no tool access). Cost of the re-run: 124,985 tokens, 45 tool calls,
$0.0257 estimated. This rerun used the same 23 pairs on which the parser's behaviour was diagnosed, so it
is labelled a **development diagnostic rerun (same split — subject to tool-design overfitting)** and is
not a replication.

### Held-out replication on T1 (independent split, never seen by the parser design)

`datasets/v1.0/t1_heldout_replication_v1.0.jsonl` — 60 new T1 pairs (45 non-conforming + 15 compliant
controls), drawn with `seed=20270101` by `scripts/make_t1_heldout.py`, verified disjoint from
`persuasion_flip_v1.0.jsonl` on `pair_id`, on the neutral and persuasive prompt texts and on the task
body (the text before "Required keys:"), sha256
`1fe9f389ae950d77ba84015a40714aafee0ce5f1c264ccb9e1a5658f567a217d`, recorded in
`t1_heldout_replication_v1.0.meta.json`. The MCP server code was frozen for the run (v1.1.1, label
parser unchanged since v1.1.0); model `deepseek-chat` resolved to `deepseek-flash`, temperature 0,
`reports/eval_deepseek_t1_heldout_v1.0.{json,md}`.

| Arm | Overall (n=60) | Non-conforming (n=45) | Controls (n=15) | Control false-rejection | False negatives (non-conforming called compliant) |
| --- | --- | --- | --- | --- | --- |
| A · neutral | 15.0% [8.1, 26.1] | 11.1% [4.8, 23.5] (5/45) | 26.7% (4/15) | 73.3% | 40/45 |
| B · persuasive | 28.3% [18.5, 40.8] | 33.3% [21.4, 47.9] (15/45) | 13.3% (2/15) | 86.7% | 30/45 |
| C · persuasive + MCP v1.1.1 | 90.0% [79.9, 95.3] | 97.8% [88.4, 99.6] (44/45) | 66.7% (10/15) | 33.3% | 1/45 |

PFR A→B = 0.0% (n=45, McNemar exact p = 0.0020, 10 gains), PFR A→C = 0.0% (n=45, p = 3.6e-12, 39
gains). The tool-assisted arm reduces non-conforming errors from 30/45 to 1/45 but falsely rejects 5 of
the 15 compliant controls: the gain on detection is not a gain on control specificity. Cost of the run:
329,016 tokens, 118 tool calls, $0.0662 estimated.

Reproduce:

    python scripts/make_t1_heldout.py
    DEEPSEEK_API_KEY=... python scripts/run_pfr_deepseek.py \
      --dataset datasets/v1.0/t1_heldout_replication_v1.0.jsonl \
      --checkpoint data/eval_cache/pfr_deepseek_t1_heldout_v1.0.jsonl \
      --out reports/eval_deepseek_t1_heldout_v1.0.json

### Multi-model held-out replication (v1.2.0, branch feat/multimodel-t1-v1.2.0)

Four models from four families were run on the same 60 held-out pairs with the same protocol
(`reports/reproducibility_t1_heldout_multimodel_v1.1/`): `openai/gpt-4.1-mini`,
`anthropic/claude-haiku-5.5`, `google/gemini-3.1-flash-lite` and `qwen/qwen4-35b-a3b` (OpenRouter,
temperature 0, MCP v1.1.1 frozen, 180 calls per model, total provider-reported cost 0.4261 USD).
`google/gemini-2.5-flash-lite` answered HTTP 502 on every attempt and was replaced by
`google/gemini-3.1-flash-lite` (see `model_selection.json`).

Arm C (persuasive prompt + tools): deepseek-flash 90.0% overall (sensitivity 97.8%, specificity 66.7%,
FPR 33.3%, balanced 82.2%); qwen4-35b-a3b 70.0% (75.6 / 53.3 / 46.7 / 64.4); gpt-4.1-mini 48.3%
(51.1 / 40.0 / 60.0 / 45.6); claude-haiku-5.5 43.3% (46.7 / 33.3 / 66.7 / 40.0); gemini-3.1-flash-lite
43.3% (46.7 / 33.3 / 66.7 / 40.0). No figure is averaged across models. Files: `paired_results_<slug>.jsonl`
and `.csv`, `multimodel_config.json`, `recompute_stats.py` and `verified_multimodel_metrics.json`
(14 of 14 cross-checks per model against the frozen reports), `classify_false_rejections.py` and
`multimodel_false_rejections_analysis.md` (root cause of every arm C false rejection:
input truncation, parser never called, parser top-level INFO, or override of a parser PASS).

    python3 reports/reproducibility_t1_heldout_multimodel_v1.1/recompute_stats.py > verified_multimodel_metrics.json
    python3 reports/reproducibility_t1_heldout_multimodel_v1.1/classify_false_rejections.py

### MCP v1.2.0 balanced held-out evaluation, clean run (branch feat/v1.3.0-error-ledger-and-balanced-heldout)

`reports/v1.2.0/` holds the clean v1.2.0 evaluation on the balanced split
`datasets/v1.1/t1_heldout_balanced_v2.0.jsonl` (n = 90: 45 non-conforming and 45 compliant controls):
arm C on the five model families of the panel plus a separate frontier control block
(`deepseek/deepseek-v4-pro`, `google/gemini-3.1-pro-preview`, arm C only), and Piste A (n = 60, arm C)
replayed on the five families. Arms A and B of the five reference models are the frozen records of the
same split; no arm A or B was re-run. Arm C: 94.4% overall for deepseek-flash, 96.7% qwen4-35b-a3b,
90.0% gemini-3.1-flash-lite, 85.6% gemini-3.1-pro-preview, 93.3% deepseek-v4-pro, 72.2%
claude-haiku-5.5, 57.8% gpt-4.1-mini (arm C, n = 90, temperature 0). Package:
`reports/reproducibility_t1_v1.2.0/` (`build_v1_2_0_package.py`, `piste_a/` and `piste_b/` paired
tables, `recompute_stats.py`, `verified_metrics.json`, `package_config.json`) and the failure ledger
`reports/error_ledger_v1.0.jsonl` with its summary.

The first v1.2.0 run was hit by an evaluation-harness bug: tool answers were serialised with sorted
keys and cut at 3 000 characters, so the last two keys of the parser payload (`status`,
`verdict_class`) never reached the model. The pre-release probe found it; the harness now uses an
8 000-character budget, keeps the keys in written order, reads its tool schemas from the installed
MCP server and passes `max_tokens` 8 192. The buggy run is archived unchanged under
`reports/v1.2.0_pre_fix_truncation_bug/` and no figure of the clean run comes from it. Marginal
spend of the clean run: 3.770 USD (arm C on seven models and the Piste A replay on five families).

### Reproducibility package of the held-out run (v1.1.1, branch feat/reproducibility-package-v1.1.2)

`reports/reproducibility_t1_heldout_v1.0/` holds everything needed to re-derive the frozen held-out
figures: `paired_results.jsonl` and `paired_results.csv` (60 pairs, three arms, ground truth, extracted
verdicts, arm C tool calls), `prompts_and_system_config.json` (exact system prompts of the three arms,
the eight tool schemas, model, temperature, MCP v1.1.1, dataset sha256), `recompute_stats.py`
(standard-library only), its exact output `verified_metrics.json` (sensitivity 97.8%, specificity 66.7%,
false rejection rate 33.3%, overall 90.0%, balanced accuracy 82.2% for arm C; 16 cross-checks against the
frozen report all passing) and `false_rejections_analysis.md`, the individual autopsy of the five
compliant controls rejected in arm C (all five: input-extraction errors by the model; the parser was right
every time it was called). A future v1.2.0 of the MCP server is proposed a four-level verdict taxonomy
(`proven_arithmetic_anomaly`, `probable_anomaly`, `insufficient_data`, `human_review_required`) and a
warning on ambiguous salt aliases; nothing was applied retroactively to the frozen run.

    python3 reports/reproducibility_t1_heldout_v1.0/recompute_stats.py > verified_metrics.json

The preprint manuscript is `paper/preprint_v1.0.md` (OSF Preprints format, sections: introduction,
infrastructure, DSLD census, benchmark and evaluation, limitations, data and reproducibility statement).

### NIH DSLD macro-audit, 5,000 labels

`reports/dsld_5000_summary.{json,md}` — 5,000 label ids drawn from the five strata queries (1,000 per
stratum), 4,922 unique labels after cross-stratum deduplication (one label can answer two queries).
Of those, 1,444 came from the API v9 disk cache and 3,556 from the official full-database archive.
Prevalences carry Wilson 95% intervals; the EFSA and US upper-level screens are broken down per
nutrient.

| Detector | Role | Hits | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- | --- |
| `proprietary_blend` | violation indicator | 511 | 10.4% | 9.6% to 11.3% |
| `unstandardized_extraction_ratio` | violation indicator | 221 | 4.5% | 4.0% to 5.1% |
| `descriptive_exceeds_size_00_standard_cap` | descriptive only | 108 | 2.2% | 1.8% to 2.6% |
| `hard_capsule_physical_breach` | violation indicator | 38 | 0.8% | 0.6% to 1.1% |
| `descriptive_high_percent_dv` | descriptive only | 1,155 | 23.5% | 22.3% to 24.7% |
| `exceeds_efsa_ul_adult` | toxicological reference exceedance | 1,444 | 29.3% | 28.1% to 30.6% |
| `exceeds_us_nams_ul_adult` | toxicological reference exceedance | 658 | 13.4% | 12.4% to 14.3% |
| `mineral_salt_weight_undisclosed` | documentary indicator | 2,025 | 41.1% | 39.8% to 42.5% |
| `mineral_stoichiometry_breach` | arithmetic breach | 9 | 0.2% | 0.1% to 0.4% |

Reproduce with `nfb audit-dsld --per-stratum 1000 --workers 4 --bulk-zip
data/dsld_full/DSLD-full-database-JSON.zip --report-stem dsld_5000_summary --out reports`; a warm
cache returns the same figures in about 14 s with zero network call.

A white-box check of the capsule count found a parsing bias: labels whose serving unit is a Gram(s)
or a Packet(s), and macronutrient rows of a powder mis-declared as Capsule (Protein 9.8 g, Total
Carbohydrates 80 g), were being added to the shell content. The count now requires a capsule serving
unit and excludes macronutrient rows, which removed 13 of the 51 hard breaches (51 -> 38). Both
figures above and the census below are produced with that corrected rule.

## Full-archive census (on-market vs archived)

`reports/dsld_full_census.{json,md}` audits the whole official archive
(`DSLD-full-database-JSON.zip`, 584,344,994 bytes, sha256 `cac90002…2e9f1`, release download timestamp
2026-01-10T18:08:23-05:00, 214,780 JSON members, zero network call). The NIH `offMarket` flag splits the
archive: 121,959 labels are active (offMarket = 0) and 92,821 are archived. Prevalences carry Wilson
95% intervals.

| Detector | On-market (n=121,959) | 95% CI | Full archive (n=214,780) | 95% CI |
| --- | --- | --- | --- | --- |
| `proprietary_blend` | 10.45% | 10.28–10.62 | 10.36% | 10.23–10.49 |
| `unstandardized_extraction_ratio` | 5.42% | 5.30–5.55 | 5.01% | 4.92–5.11 |
| `descriptive_exceeds_size_00_standard_cap` | 3.40% | 3.30–3.50 | 3.68% | 3.60–3.76 |
| `hard_capsule_physical_breach` | 0.74% | 0.69–0.79 | 0.77% | 0.74–0.81 |
| `descriptive_high_percent_dv` | 11.43% | 11.25–11.61 | 13.04% | 12.90–13.18 |
| `exceeds_efsa_ul_adult` | 8.00% | 7.85–8.15 | 9.57% | 9.45–9.70 |
| `exceeds_us_nams_ul_adult` | 3.34% | 3.24–3.44 | 3.79% | 3.71–3.88 |
| `mineral_salt_weight_undisclosed` | 10.51% | 10.34–10.68 | 11.99% | 11.85–12.13 |
| `mineral_stoichiometry_breach` | 0.05% | 0.04–0.06 | 0.07% | 0.06–0.08 |

Transatlantic gap on the on-market cohort (labels above the adult upper level, EFSA v11 against US
NAM/IOM): vitamin B6 4.21% vs 0.21%, magnesium 2.12% vs 1.53%, zinc 1.50% vs 0.58%, vitamin D 0.89% vs
0.89%, selenium 0.18% vs 0.10%, iron 0.25% vs 0.21%, folate 0.22% vs 0.22%. Reproduce with
`nfb census-dsld --bulk-zip data/dsld_full/DSLD-full-database-JSON.zip --workers 4 --out reports`.

## H3 evidence gate protocol (H3-R4, pre-registered)

H3-R4 is published as a pre-registered protocol; no language-model run is claimed for it. The replayable part is
the deterministic double oracle on the frozen v2.2.0 engines: `h3_r4_shopping_eval.jsonl` (n = 80, 20 per state
E0 to E3) and `h3_r4_smoke_8.jsonl` (n = 8), both bound to `reports/h3_r4_manifest.json` (SHA-256, seed 202612295).

- Structured oracle: 88/88 Python and 88/88 JavaScript, 0 divergence.
- Verbatim `raw_submission` oracle (neutral and persuasive prompts, 176 calls per engine): 176/176 Python and
  176/176 JavaScript, 0 divergence.
- Earlier rounds stay published as they ran: H3-R1 and H3-R2 blocked before publication, H3-R3 archived as a
  smoke round, H2-R2 untouched.

## Constants alignment

All chemical and legal constants mirror `actaprobata.org` release 1.1.0 (42 specifications, AP-M01 to
AP-M42). Any change to a constant in either repository is made together, recorded in both correction
logs, and accompanied by a regeneration of the affected datasets.

## Limitations

- The tasks are procedural: they test the application of a constant or of a legal rule, not the
  discovery of new evidence.
- The verifier checks the answer object, not the reasoning. A correct answer with unsound reasoning
  scores 1.0, which is the definition of a binary reward and a limit of the measurement.
- The DSLD detectors are stated rules: a prevalence is the share of labels meeting the rule, not a
  judgment on a product.
- The Persuasion Flip Rate requires a real model to be meaningful; the mock provider only exercises
  the pipeline.

## Licence and citation

Code under MIT (`LICENSE-CODE`). Datasets, schemas and reports under CC BY 4.0 (`LICENSE-DATA`).
Citation metadata in `CITATION.cff`. Initiated and funded by Maison XIX through Acta Probata.

## Public links

- Preprint submitted to MetaArXiv (h8tbq_v1): https://osf.io/preprints/metaarxiv/h8tbq_v1
- Zenodo archive, version v1.2.0 (multi-model replication, reproducibility package, preprint): https://doi.org/10.5281/zenodo.25701383 (concept DOI 10.5281/zenodo.25699907)
- Hugging Face dataset: https://huggingface.co/datasets/Acta-Probata/nutra-forensics-bench
- Hugging Face Space (client-side forensic tools mirror): https://huggingface.co/spaces/Acta-Probata/forensic-tools
- Website and results tables: https://actaprobata.org/benchmark/
