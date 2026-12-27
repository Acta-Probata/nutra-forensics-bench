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

The NIH ODS bulk download page (`https://dsld.od.nih.gov/download`) is a client-side application:
the static paths tested (`/dsld/data/DSLD.zip`, `/dsld/data/`) return the application shell with a
`text/html` content type, so no archive URL can be resolved without a browser session. The
reproducible path stays the v9 API, with the disk cache in `data/dsld_cache/`. `nfb audit-dsld`
accepts `--workers N` (default 4) to parallelise label fetches inside the shared throttle; a warm
cache re-analyses 500 labels in about half a second with zero network request.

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
