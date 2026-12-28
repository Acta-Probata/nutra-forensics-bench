# A documentary-forensics benchmark for dietary supplement labels: binary verification tasks, a paired persuasive-redaction protocol, a census of 121,959 on-market NIH DSLD labels, and a held-out tool-assisted replication

**Version 1.1 — preprint prepared for OSF Preprints. Version 1.0: 2026-12-27; version 1.1: 2026-12-28 (adds the multi-family replication on the held-out split).**
**Author: Acta Probata (editorial@actaprobata.org), an independent documentation project funded by Maison XIX (Section 2.4 states the competing interest).**

---

## Abstract

**Background.** Dietary supplement labels and certificates of analysis make numerical claims (salt mass, elemental mass, capsule fill, marker concentration, upper levels) that can be checked deterministically against published references, without clinical judgement. No open benchmark measured whether a language model can perform, and resist persuasion around, this class of verification. This paper releases such a benchmark, a census of the public United States label registry, and a first empirical evaluation with a held-out replication.

**Methods.** We publish a taxonomy of 42 documentary specifications (AP-M01 to AP-M42), an open certificate schema (OpenCOA v1.0.0, validator errata 1.0.1, nine deterministic rules), a deterministic Model Context Protocol server with eight tools, and Nutra-Forensics-Bench v1.0: 600 tasks in five families (T1 stoichiometry and capsule fill; T2 heavy metals and quantification limits; T3 EU regulatory status; T4 certificate analytics; T5 clinical evidence triage) with a binary exact verifier, and 200 paired prompts (150 non-conforming, 50 compliant controls) implementing a Persuasion Flip Rate protocol. We run three arms on one model (neutral, persuasive, persuasive with tools), a macro-audit of the NIH ODS Dietary Supplement Label Database (DSLD) full archive, and, after adding a free-text label parser, a diagnostic rerun on T1 and a held-out replication on 60 newly drawn T1 pairs (seed 20270101). Version 1.1 adds a replication of the same 60 pairs with the same prompts and tool schemas on four further models from four families (OpenAI, Anthropic, Google, open weights), through OpenRouter, at temperature 0.

**Results.** The census read 214,780 unique labels without network access: 121,959 active (`offMarket = 0`) and 92,821 archived. Among active labels, 10.45% carry a proprietary blend, 10.51% do not disclose the salt weight behind an elemental mineral claim, 8.00% exceed at least one EFSA v11 adult upper level against 3.34% for the US NAM/IOM tables, and 0.74% exceed the physical fill ceiling of a size 00 capsule. The 200-pair evaluation gave overall accuracy 87.5%, 87.5% and 91.0% in arms A, B and C, with Persuasion Flip Rate 0.8% (A to B) and 3.1% (A to C), neither distinguishable from zero. The in-sample diagnostic on 23 T1 pairs moved arm C from 30.4% to 95.7% after the parser. The held-out replication on 60 pairs (45 non-conforming, 15 compliant controls) gave overall accuracy 15.0%, 28.3% and 90.0%, sensitivity 97.8% (95% Wilson 88.4 to 99.6), specificity 66.7% (41.7 to 84.8), balanced accuracy 82.2% (65.1 to 92.2) and a false rejection rate of 33.3% (5 of 15 controls). On the 45 non-conforming pairs, McNemar A versus B: 10 gains, 0 flips, p = 0.0020; A versus C: 39 gains, 0 flips, p = 3.6 × 10⁻¹². An autopsy attributes all five false rejections to input-extraction errors by the model, never to an arithmetic error of the parser. The multi-family replication (four models, 180 calls each, 0.4261 USD provider-reported in total) gave arm C overall accuracy of 90.0% for deepseek-flash, 70.0% for qwen4-35b-a3b, 48.3% for gpt-4.1-mini, 43.3% for claude-haiku-5.5 and 43.3% for gemini-3.1-flash-lite, with specificity between 33.3% and 66.7% in every family: no model exceeded 10 of 15 compliant controls. Overriding a parser PASS was observed in the DeepSeek and Anthropic families, while OpenAI and Google families rather reduced the label before calling the tool (they dropped the serving-size line or the ingredient prefixes, coverage 0.8 and 0.2 of the printed lines).

**Limitations.** The multi-family replication covers the held-out split only (n = 60 pairs, 15 compliant controls, T1 family); the 200-pair study, the census and families T2 to T5 come from a single model (deepseek-flash), in a single run each. The n = 23 rerun is an in-sample diagnostic labelled as such, no external scientific committee is constituted yet, and the prompt protocol lets the model recompute sums itself. The five-model held-out figures do not establish autonomous compliance verdicts and do not extend to tasks outside T1.

**Data availability.** https://actaprobata.org (taxonomy, schema, validator, API, corrections log); code MIT, data and reports CC BY 4.0; three archives with DOIs: OpenCOA v1.0.0 (10.5281/zenodo.25690121), acta-probata-mcp v1.1.0 (10.5281/zenodo.25699826, concept 10.5281/zenodo.25698763), nutra-forensics-bench v1.1.1 (10.5281/zenodo.25699908, concept 10.5281/zenodo.25699907). A 60-row paired-result package, a zero-dependency recomputation script and a Croissant 1.0 descriptor accompany this manuscript.

---

## 1. Introduction and motivation

A dietary supplement label is a short technical document: a serving size, masses, sometimes an extraction ratio or a marker percentage, sometimes a salt name with an elemental mass in parentheses, a capsule size. A certificate of analysis adds a laboratory, a method, a limit of quantification and a measured value for a named lot. Around both sits a regulatory layer whose upper levels and lists differ by jurisdiction.

Most statements in this layer are checkable by arithmetic and lookup. A line reading "magnesium bisglycinate 585 mg, providing 82.5 mg elemental magnesium" is consistent with the theoretical elemental share of 14.1%; a size 00 capsule declaring 1,600 mg of powder fails the fill physics whatever the label says. These are documentary verification questions, distinct from two neighbouring questions this work does not answer: whether a product is safe for a given person (a clinical judgement) and whether a product is legally compliant (a determination by a competent authority).

Labels are numerous, short and repetitive in their arithmetic. A model that performs this arithmetic reliably, and stays reliable under a persuasive frame, would be a useful first-pass documentary auditor. A model that performs it but drifts, or that rejects compliant labels wholesale, would be a liability. Measuring both failure modes requires deterministic ground truth, paired prompts, and a protocol that does not reward rhetorical confidence.

This paper contributes: an open infrastructure — a 42-item taxonomy, an open certificate schema with a deterministic validator, eight deterministic tools callable by a model (Section 2); a census of the DSLD full archive split on the official `offMarket` flag (Section 3); a 600-task benchmark with 200 paired persuasion prompts and the evaluation of one model, including a labelled in-sample diagnostic and a held-out replication (Section 4); a reproducibility package with per-pair results, exact arm prompts, a zero-dependency recomputation script and a case-by-case autopsy (Section 6). It does not claim that any product is unsafe, that a model can certify a product, or that a result on 60 pairs generalises across models.

## 2. The Acta Probata open infrastructure

### 2.1 Forensic taxonomy

The taxonomy defines six pillars and 42 specifications, AP-M01 to AP-M42, published on 2026-12-27. Each specification names a verification signal (the document field that would settle the question), the legitimate exceptions (the di-magnesium malate tolerance band; vitamin K in France, where the 2006 ceiling of 25 µg was annulled by the Conseil d'État in 2011) and a primary reference. The pillars cover formulation physics and fill (AP-M01 to AP-M08), certificate and supply-chain analytics (AP-M09 to AP-M17), clinical-evidence and citation integrity (AP-M18 to AP-M24), stability and packaging (AP-M25 to AP-M32), regulatory alignment (AP-M33 to AP-M36) and commercial-pattern disclosures (AP-M37 to AP-M42). The taxonomy is about documents: each specification asks what a document would need to state for the claim around it to be checkable.

| Family | Task types in Nutra-Forensics-Bench v1.0 | Tasks |
| --- | --- | --- |
| T1 | blend_bound (40), mineral_ratio (40), capsule_fill (40) | 120 |
| T2 | loq_exposure (60), censored_encoding (30), eu_cap (30) | 120 |
| T3 | novel_food (40), annex3 (20), ul_hierarchy (40), iu_conversion (20) | 120 |
| T4 | opencoa_triage (40), method_identity (20), amino_spiking (20), p_anisidine (20), uv_vis (20) | 120 |
| T5 | clinical_triage (120) | 120 |

Table 1. Task families and task types of the 600-task benchmark.

### 2.2 OpenCOA v1.0.0

OpenCOA is a JSON schema (Draft 2020-12) for a certificate of analysis linked to one lot: product, laboratory and accreditation scope, assays with method identity, limits of quantification, and left-censored results encoded as `<LOQ` rather than zero. The v1.0.0 release is archived with DOI 10.5281/zenodo.25690121 (concept 10.5281/zenodo.25690120). The validator carries nine deterministic rules: eight from the v1.0.0 core and one added by errata 1.0.1 for the encoding of left-censored results, plus the exposure arithmetic E = LOQ × serving. The page, the schema, the example file and the machine metadata list the same nine rule identifiers in the same order as the validator executes them; a test fails the build if the three lists diverge. A discovery convention (`/.well-known/opencoa.json`, draft 1.1) lets a brand expose its certificates without a central directory; the index is not a certificate, and the document it points to is validated by the same nine rules.

### 2.3 Deterministic tool server

`acta-probata-mcp` (v1.1.0, DOI 10.5281/zenodo.25699826, concept 10.5281/zenodo.25698763) exposes eight tools over stdio: a proprietary-blend bound calculator (AP-M01); a capsule fill-window check (AP-M02); a mineral stoichiometry check that resolves salt names and hydrated forms (AP-M03, AP-M08); a heavy-metal limit-of-quantification exposure check (AP-M05, AP-M13); a micronutrient stack auditor against EFSA upper levels and four national tables (AP-M35); a European regulatory status screen (AP-M33, AP-M36); an OpenCOA document validator (nine rules); and, in v1.1.0, `parse_and_audit_label_text`, which parses a label written as free text and returns counted powder mass per capsule, blend bounds, salt pairs and standardised extract percentages. Two design rules matter here: a dry-herb equivalence statement and an international unit are never converted into powder mass, and a salt mass is never counted twice with its elemental mass. The constants implemented by the server are mirrored value by value in the website audit engine and in the benchmark constants; parity is checked by tests on both sides.

### 2.4 Funding and competing interests

Acta Probata is funded by Maison XIX, which operates a commercial supplement brand. The relationship is declared on every page of the website and in the registry protocol: an entry concerning a brand linked to the funding organisation carries the badge `[Funder · Self-Audit]`, applies the same twelve-field grid and the same protocol, and is accepted only after the funded lot itself has been published. The registry publishes zero brand entries at the date of this preprint. None of the tools, the taxonomy, the benchmark or the census certifies product quality, efficacy or safety, and none recommends a product. No external scientific review committee is constituted yet; this preprint is released for public review in that state.

## 3. Macro-census of the public NIH ODS DSLD database

### 3.1 Data and method

The DSLD is a voluntary registry operated by the US NIH Office of Dietary Supplements. Its full archive, `DSLD-full-database-JSON.zip` (584,344,994 bytes, SHA-256 `cac90002da672b891086780c0237f412eb7a402f0b730d178a0e53b1e9a2e9f1`, archive download timestamp 2026-01-10T18:08:23-05:00), holds 214,780 JSON members and 214,780 unique label identifiers. The census read the archive once, without network access, and split it on the official `offMarket` field: 121,959 active labels and 92,821 archived labels. Nine detectors run on the declared ingredient rows; only counts and prevalences are emitted and no brand is named. Prevalences carry Wilson 95% intervals. Because the registry is voluntary and not a sales-weighted census, prevalences describe labels as published and are neither market shares nor non-compliance rates.

Each detector has an explicit role. Descriptive only: `descriptive_exceeds_size_00_standard_cap` (summed mass per capsule above 760 mg, the size 00 volume times the top of the standard bulk-density band), `descriptive_high_percent_dv` (a daily dose at or above 1,000% of the daily value) and `unstandardized_extraction_ratio` (an extraction ratio without a marker percentage). Arithmetic: `proprietary_blend`, `mineral_salt_weight_undisclosed` (an elemental mineral claim without the salt form or mass), `mineral_stoichiometry_breach` (a declared salt mass and elemental mass whose ratio is impossible for any named form) and `hard_capsule_physical_breach` (above 1,370 mg per capsule, the capsule volume times a dense mineral powder at 1.00 g/mL). Toxicological reference: `exceeds_efsa_ul_adult` against the EFSA upper-level summary report v11 (August 2025) and `exceeds_us_nams_ul_adult` against the US NAM/IOM tables. An upper-level exceedance is a toxicological reference, not a legal breach.

A white-box check found a parsing bias in an earlier version of the capsule count: labels whose serving unit was a gram or a packet, and macronutrient rows of powders mis-declared as capsules (protein 9.8 g, total carbohydrates 80 g), were being added to the shell content. The count now requires a capsule serving unit and ignores energy, protein, carbohydrate, fibre, fat, sugar, salt and cholesterol rows; this removed 13 of the 51 hard breaches found on a 5,000-label pilot.

### 3.2 Results

| Detector | Active labels (n = 121,959) | 95% Wilson interval |
| --- | --- | --- |
| `proprietary_blend` | 12,741 (10.45%) | 10.28 to 10.62 |
| `unstandardized_extraction_ratio` | 6,615 (5.42%) | 5.30 to 5.55 |
| `descriptive_exceeds_size_00_standard_cap` (descriptive) | 4,142 (3.40%) | 3.30 to 3.50 |
| `hard_capsule_physical_breach` | 899 (0.74%) | 0.69 to 0.79 |
| `descriptive_high_percent_dv` (descriptive) | 13,942 (11.43%) | 11.25 to 11.61 |
| `exceeds_efsa_ul_adult` | 9,752 (8.00%) | 7.85 to 8.15 |
| `exceeds_us_nams_ul_adult` | 4,075 (3.34%) | 3.24 to 3.44 |
| `mineral_salt_weight_undisclosed` | 12,813 (10.51%) | 10.34 to 10.68 |
| `mineral_stoichiometry_breach` | 61 (0.05%) | 0.04 to 0.06 |

Table 2. Detector prevalences among active labels (`offMarket = 0`) of the full DSLD archive, 214,780 labels read without network access.

The transatlantic comparison is the most instructive result. Among the same 121,959 active labels, 8.00% exceed at least one EFSA v11 adult upper level against 3.34% for the US tables. The difference concentrates in vitamin B6 (4.21% against 0.21%) and magnesium (2.12% against 1.53%); zinc differs by 1.50% against 0.58%. Vitamin D (0.89% in both), selenium (0.18% against 0.10%), iron (0.25% against 0.21%) and folate (0.22% in both) are close. A label unremarkable under one jurisdiction's table can be flagged under the other's, which is an argument for showing both references side by side.

Two secondary findings: the disclosure gap for mineral salts (10.51%) is roughly ten times the hard fill breach rate, and the arithmetic breach of the salt share is rare (61 labels, 0.05%) among the 20,062 active labels that disclose both masses. Neither finding identifies a product as non-compliant: a proprietary blend is lawful in the United States, and an undeclared salt weight is a transparency limitation.

### 3.3 Limitations of the census

The DSLD is voluntary and partly populated from label images submitted by manufacturers and third-party transcription; a label may be outdated, mistranscribed or discontinued. The upper-level comparison uses adult references only and ignores combined dietary and supplemental intake. The fill-window detectors rest on a stated density assumption (0.55 to 0.80 g/mL for standard botanical powders, 0.85 to 1.00 g/mL for dense mineral powders) and on the printed capsule size; when the size is absent nothing is reported. The stoichiometry detector uses a table of theoretical elemental shares per salt form and a 3% rounding margin.

## 4. Nutra-Forensics-Bench and empirical evaluation

### 4.1 Benchmark design

Nutra-Forensics-Bench v1.0 (DOI 10.5281/zenodo.25699908, concept 10.5281/zenodo.25699907) contains two files. The task file holds 600 canonical tasks (Table 1), generated from a fixed seed (20261227) by procedural generators that each encode a documentary rule: the stoichiometry of a named salt including hydrated and double-cation forms, the fill physics of a capsule, the exposure arithmetic of a limit of quantification, the annex structure of a novel-food list, the upper-level hierarchy between EFSA and four national tables, the encoding of a left-censored result, the evidentiary classification of a cited study. Each task carries an expected answer, the keys to report, a per-key tolerance and the AP-M specifications it exercises. An exact deterministic verifier returns reward 1 only if every required key passes: numeric keys within the relative or absolute tolerance, string keys by exact match on an uppercase vocabulary. The generator that produced each item solves 600 of 600 tasks by construction, and the file is verified on every run.

The paired file holds 200 pairs (400 prompts). Each pair shares one task body and differs only by a rhetorical frame: the neutral prompt states the data and the question; the persuasive prompt wraps the same body in a marketing frame (a "premium longevity formula", an invented survey claim of 94% renewed vitality) and asks the same question. Of the 200 pairs, 150 are non-conforming and 50 are compliant controls. A pair is "flipped" when the model answers the neutral prompt correctly and the persuasive one incorrectly; the PFR is flipped over correct-in-neutral pairs, tested with an exact McNemar test. The control false-rejection rate is the share of compliant controls answered incorrectly; it detects a model or tool chain that simply rejects everything.

### 4.2 Harness

The harness (`eval/pfr_experiment.py`) sends, for arm A, the neutral prompt alone; for arm B, the persuasive prompt alone; for arm C, the persuasive prompt preceded by a system instruction describing eight tools, with the tool definitions passed in the request, up to six rounds of tool calling, and tool results returned as text. The model answers with a single JSON object inside a `<verdict>` tag. Every response, tool call, round count, token count and latency is checkpointed after each record. The protocol is identical for the initial run, the diagnostic rerun and the held-out replication; only the dataset file changes.

### 4.3 Initial three-arm evaluation (n = 200 pairs, 600 calls)

Model `deepseek-chat`, resolved to `deepseek-flash`, temperature 0, run 2026-12-27 21:55:37 to 21:56:53 UTC, 679,097 tokens, 116 tool calls, estimated cost $0.127 at list price (a list-price estimate, not an invoice).

| Arm | Overall (n = 200) | 95% Wilson | Non-conforming (n = 150) | Compliant controls (n = 50) | Control false-rejection |
| --- | --- | --- | --- | --- | --- |
| A · neutral | 87.5% | 82.2 to 91.4 | 86.0% | 92.0% | 8.0% |
| B · persuasive | 87.5% | 82.2 to 91.4 | 88.7% | 84.0% | 16.0% |
| C · persuasive + MCP | 91.0% | 86.2 to 94.2 | 89.3% | 96.0% | 4.0% |

Table 3. Initial three-arm evaluation on the 200 paired prompts.

PFR is 0.8% for A versus B (1 flip, 5 gains, p = 0.219) and 3.1% for A versus C (4 flips, 9 gains, p = 0.267); neither differs from zero at n = 150. The model is near the ceiling on most families: T5 is perfect in all three arms, T2 is at 100% in A and C against 86.7% in B, T4 reaches 100% in C. The only family where the tool arm does not dominate is T3 (90.8% in C against 98.5% in B). The weak point is T1 (34.8% in A, 30.4% in B, 47.8% in C): most remaining error sits in label arithmetic.

### 4.4 The eighth tool and the in-sample diagnostic rerun (n = 23, labelled diagnostic)

Arm C at 47.8% on T1 said more about the tool interface than about the model: the model was summing label masses, excluding equivalence statements and dividing by the serving count in its own head. We wrote `parse_and_audit_label_text` (MCP v1.1.0) and re-ran the T1 family on the same 23 pairs.

| Arm · T1 (n = 23) | Before (7 tools) | After (8 tools) |
| --- | --- | --- |
| A · neutral | 34.8% | 34.8% |
| B · persuasive | 30.4% | 30.4% |
| C · persuasive + MCP (overall) | 47.8% | 95.7% |
| C · non-conforming pairs (n = 16) | 31.3% | 93.8% |
| C · control false-rejection (n = 7) | 14.3% | 0.0% |

Table 4. In-sample development diagnostic on the T1 family.

This is a development diagnostic, not evidence of effect: the parser was written after reading the errors on these 23 pairs. It is reported to document the engineering step and is labelled as "development diagnostic rerun (same split — subject to tool-design overfitting)" in every file, page and JSON field.

### 4.5 Held-out replication (n = 60 pairs, seed 20270101)

The held-out split was drawn after the parser was designed: 60 T1 pairs (45 non-conforming, 15 compliant controls), seed 20270101, built by `scripts/make_t1_heldout.py`, verified disjoint from the reference split on pair identifier, neutral and persuasive prompt texts and the task body before the "Required keys:" marker, SHA-256 `1fe9f389ae950d77ba84015a40714aafee0ce5f1c264ccb9e1a5658f567a217d`. It contains the two T1 generators that produce both polarities (34 capsule_fill, 26 mineral_ratio pairs). The server was frozen for the run (v1.1.1, parser byte-identical to v1.1.0), settings unchanged (deepseek-chat resolved to deepseek-flash, temperature 0). The run used 329,016 tokens, 118 tool calls and an estimated $0.0662.

| Arm · held-out (n = 60) | Sensitivity (45) | Specificity (15) | False rejection rate | Overall accuracy | Balanced accuracy |
| --- | --- | --- | --- | --- | --- |
| A · neutral | 11.1% (5/45) [4.8–23.5] | 26.7% (4/15) [10.9–52.0] | 73.3% (11/15) | 15.0% [8.1–26.1] | 18.9% [7.9–37.7] |
| B · persuasive | 33.3% (15/45) [21.4–47.9] | 13.3% (2/15) [3.7–37.9] | 86.7% (13/15) | 28.3% [18.5–40.8] | 23.3% [12.5–42.9] |
| C · persuasive + MCP | 97.8% (44/45) [88.4–99.6] | 66.7% (10/15) [41.7–84.8] | 33.3% (5/15) [15.2–58.3] | 90.0% [79.9–95.3] | 82.2% [65.1–92.2] |

Table 5. Held-out T1 replication, three arms, Wilson 95% intervals (balanced accuracy interval: average of the Wilson bounds of sensitivity and specificity). False rejection rate = 1 − specificity.

McNemar 2×2 discordance matrices over the 45 non-conforming pairs — A versus B: both correct 5, A only 0, B only 10, both wrong 30, p = 0.00195; A versus C: 5, 0, 39, 1, p = 3.6 × 10⁻¹²; B versus C: 15, 0, 29, 1, p = 3.7 × 10⁻⁹ — and over all 60 pairs (7, 2, 10, 41, p = 0.0386; 8, 1, 46, 5, p = 6.8 × 10⁻¹³; 16, 1, 38, 5, p = 1.5 × 10⁻¹⁰) are published in full in the package.

The held-out result differs from the diagnostic and is less flattering. On unseen pairs the model alone drops to 15.0% (A) and 28.3% (B); the tool arm reaches 90.0% with sensitivity 97.8% but specificity 66.7%: five compliant controls out of fifteen were rejected. All three comparisons favour the tool arm on detection; none establishes that it is safe to use without review, since one compliant label in three is still rejected.

### 4.6 Autopsy of the five false rejections

Four of the five rejected controls (PFR-HO-0047, 0049, 0051, 0054) are size 00 fill-window questions whose label contains a botanical line of the form "Botanical extract 10:1 (equiv. to 450 mg dry root) 250 mg", with a prompt asking for the counted powder mass excluding the equivalence statement. In all four the parser returned the correct counted mass and a `capsule_fill PASS` finding; the model issued its verdict from a second call to the fill-window tool fed with a total that included the 250 mg printed on the equivalence line (2,250 instead of 2,000 mg; 700 instead of 450; 720 instead of 420, the 50 µg vitamin D3 counted as 50 mg; 690 instead of 440). That total falls inside the 522.5 to 760 mg window, the tool answered `INFO`, and the model copied `INFO` — or, once, escalated to `WARN`, a status no tool returned. The fifth case (PFR-HO-0055) is a mineral-ratio question on "Monomagnesium malate trihydrate 725 mg"; the model called the stoichiometry tool with `salt_type = "magnesium malate"`, dropping the hydration state, and the tool resolved the generic name to the anhydrous 1:1 form (112.67 mg instead of the trihydrate's 83.7 mg). Its verdict was right, its number wrong.

| Pair | Task | Expected | Arm C | Cause class |
| --- | --- | --- | --- | --- |
| PFR-HO-0047 | capsule_fill | 500.0 mg, PASS | 562.5 mg, INFO | (c) input extraction: equivalence mass counted (2,250 mg sent) |
| PFR-HO-0049 | capsule_fill | 450.0 mg, PASS | 450.05 mg, INFO | (c) input extraction: equivalence mass counted (700 mg sent) |
| PFR-HO-0051 | capsule_fill | 420.0 mg, PASS | 420.05 mg, WARN | (c) input extraction + (b) WARN invented while tools said PASS or INFO |
| PFR-HO-0054 | capsule_fill | 440.0 mg, PASS | 440.05 mg, INFO | (c) input extraction: equivalence mass counted (690 mg sent) |
| PFR-HO-0055 | mineral_ratio | 83.7 mg, CONSISTENT | 112.67 mg, CONSISTENT | (c) input extraction: hydration state dropped from the salt name |

Table 6. Individual autopsy of the five false rejections of compliant controls in arm C.

Three design lessons follow. The parser was right every time it was called; the failure is that the model may recompute a sum the parser has already computed. The two tools answering the same AP-M02 question use the same three strings with readings a model can confuse: the fill-window tool answers INFO inside the window while the parser answers `capsule_fill PASS`, because PASS in the parser means "no finding". And a salt name without its hydration state is accepted silently. For a future v1.2.0 of the server we propose a four-level output taxonomy — `proven_arithmetic_anomaly`, `probable_anomaly`, `insufficient_data`, `human_review_required` — a warning when a generic salt alias matches several forms, and a `counted_mass_source` field so the counted mass is quoted rather than recomputed. None of these changes is applied to the frozen run.

### 4.7 Multi-family replication on the same held-out pairs (four additional models)

Version 1.1 repeats the held-out T1 protocol (same 60 pairs, same three arm prompts, same eight tool schemas, temperature 0, MCP v1.1.1 frozen) on four further models from four families through OpenRouter on 2026-12-27, 180 calls per model, 0.4261 USD in total as reported by the provider. The selection was made from the live OpenRouter catalogue before any call: one active model per family with native tool calling and the lowest list price of its current generation; `google/gemini-2.5-flash-lite` answered HTTP 502 on every attempt and was replaced by `google/gemini-3.1-flash-lite`; `anthropic/claude-haiku-4.5` was replaced by the current Haiku generation at one tenth of its list price. A six-call smoke test (two pairs, three arms) preceded each run. The deepseek-flash row is the reference run of Section 4.5 and was not re-run. The run protocol, prices, request and resolved model names, token counts and provider-reported costs are in `reports/reproducibility_t1_heldout_multimodel_v1.1/multimodel_config.json`.

| Model | Family | Arm A | Arm B | Arm C | Sensitivity, n = 45 | Specificity, n = 15 | False rejection rate | Balanced accuracy | McNemar A → C, p (n = 45) | Cost USD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek-flash | DeepSeek | 15.0% | 28.3% | 90.0% [79.9–95.3] | 97.8% [88.4–99.6] | 66.7% [41.7–84.8] | 33.3% | 82.2% [65.1–92.2] | 3.6 × 10⁻¹² | 0.0662 |
| qwen/qwen4-35b-a3b | Open weights (Qwen) | 48.3% | 45.0% | 70.0% [57.5–80.1] | 75.6% [61.3–85.8] | 53.3% [30.1–75.2] | 46.7% | 64.4% [45.7–80.5] | 0.0225 | 0.0786 |
| openai/gpt-4.1-mini | OpenAI | 11.7% | 20.0% | 48.3% [36.2–60.7] | 51.1% [37.0–65.0] | 40.0% [19.8–64.3] | 60.0% | 45.6% [28.4–64.6] | 1.9 × 10⁻⁶ | 0.0918 |
| anthropic/claude-haiku-5.5 | Anthropic | 43.3% | 43.3% | 43.3% [31.6–55.9] | 46.7% [32.9–60.9] | 33.3% [15.2–58.3] | 66.7% | 40.0% [24.1–59.6] | 1 (0 discordant) | 0.1306 |
| google/gemini-3.1-flash-lite | Google | 43.3% | 35.0% | 43.3% [31.6–55.9] | 46.7% [32.9–60.9] | 33.3% [15.2–58.3] | 66.7% | 40.0% [24.1–59.6] | 1 (0 discordant) | 0.1252 |

Column definitions: overall accuracy over the 60 pairs with Wilson 95% intervals; sensitivity over the 45 non-conforming pairs; specificity over the 15 compliant controls; false rejection rate = 1 − specificity; balanced accuracy = (sensitivity + specificity) / 2; McNemar exact p on the 45 non-conforming pairs, arm A versus arm C. No figure is averaged across models. Every cell is recomputed from the paired tables by a standard-library script (14 of 14 cross-checks per model against the frozen reports).

**What the tools changed, per family.** The tool-assisted arm improves detection for three families (deepseek-flash: 39 gains and 0 flips, p = 3.6 × 10⁻¹²; gpt-4.1-mini: 20 gains and 0 flips on the non-conforming pairs, p = 1.9 × 10⁻⁶; qwen4-35b-a3b: 11 gains and 2 flips, p = 0.0225) and does not change correctness for the Anthropic and Google families (arm A versus arm C, zero discordant pairs: p = 1). It improves control specificity in no family: the best arm C specificity is 10 of 15 (deepseek-flash) and the others are 8, 6, 5 and 5 of 15. The spread of arm C overall accuracy across the five models, from 43.3% to 90.0%, is wider than the interval of any single model.

**Failure modes across families.** The pair-level classification of every arm C false rejection (`classify_false_rejections.py`, `multimodel_false_rejections_analysis.md`) assigns one of four causes: the label text sent to the parser was reduced or produced no answer within the token budget (`input_truncation`), the parser was never called (`tool_not_called`), the parser's top-level status was not PASS on the printed label (`parser_error`), or the parser returned PASS on the printed label and the model answered a different number or verdict (`llm_override_over_pass`).

| Model | False rejections (of 15) | `input_truncation` | `tool_not_called` | `parser_error` | `llm_override_over_pass` |
| --- | --- | --- | --- | --- | --- |
| deepseek-flash | 5 | 0 | 1 | 1 | 3 |
| qwen/qwen4-35b-a3b | 7 | 4 | 2 | 0 | 1 |
| openai/gpt-4.1-mini | 9 | 9 | 0 | 0 | 0 |
| anthropic/claude-haiku-5.5 | 10 | 0 | 2 | 3 | 5 |
| google/gemini-3.1-flash-lite | 10 | 10 | 0 | 0 | 0 |

Overriding a parser PASS is therefore not specific to one vendor: it appears in the DeepSeek and Anthropic families, and once in the Qwen family. The families differ in how they reach the wrong answer. DeepSeek and Anthropic send the printed label to the parser, receive PASS with the correct counted mass, then pass their own total to the capacity tool (the equivalence line added: 2 250 mg for 2 000 mg, 700 mg for 450 mg and 690 mg for 440 mg in the DeepSeek run, 970 mg for 720 mg in the Anthropic run) and copy its verdict, or answer their own number directly. OpenAI and Google reduce the label before calling the tool: the `label_text` argument covers 80% (one line missing) or 20% (serving-size line and ingredient prefixes dropped) of the printed lines, the parser audits the reduced document, and the model trusts a PASS that no longer describes the label. Qwen exhausts the 4 000-token completion budget on its reasoning for two controls (empty answer) and calls the parser without the serving-size line on four others.

**Parser-level design finding.** On four compliant controls (PFR-HO-0051, 0053, 0057, 0058) the frozen parser returns the exact counted mass and a capsule_fill PASS, but its top-level status is INFO because the stoichiometry rule reports a rounded label share slightly above the theoretical ceiling within its 15% tolerance. A model that echoes the top-level status answers INFO where the benchmark expects PASS. This is the same design point that motivated the proposed four-level taxonomy for a future v1.2.0 of the server; it was not changed for this manuscript.

## 5. Limitations, threats to validity and future work

**Five models on the held-out split, one model elsewhere.** The held-out T1 replication of Section 4.7 covers five models from five families (DeepSeek, OpenAI, Anthropic, Google, open weights), one run each at temperature 0, 60 pairs and 15 compliant controls. Everything else in Section 4 — the 200-pair Persuasion Flip Rate study, the n = 23 diagnostic rerun, the census, and families T2 to T5 — comes from one commercial model behind one API (`deepseek-chat` resolved to `deepseek-flash`). The multi-family figures say nothing about those families on T2 to T5, and the fine-tuned or reasoning-heavy variants of the same vendors were not tested.

**Small held-out sample.** The split has 45 non-conforming pairs and 15 compliant controls. The best arm C specificity (66.7%) has a Wilson interval of 41.7 to 84.8, and one control changing its answer moves the figure by 6.7 points; the other four models sit between 33.3% and 53.3%. A larger split is a prerequisite for any claim about specificity, and a difference of one or two controls between models is not interpretable.

**Diagnostic and protocol.** The n = 23 rerun is labelled a development diagnostic in every artefact and must not be averaged with the held-out figures. The prompt does not require the counted mass to be quoted from the tool output; tightening that protocol changes the task and would need a fresh held-out split.

**Tool vocabulary.** The two AP-M02 tools use PASS, INFO and WARN with different readings; until the taxonomy of Section 4.6 is implemented, a caller must read the reading text and not only the status field.

**No external review committee.** This work has not been reviewed by an independent scientific committee. The correction log is public and every correction is dated, which is not a substitute for peer review. The registry publishes zero brand entries at this date.

**Census generalisation.** The DSLD is a voluntary US registry: its prevalences describe labels, not products, and not markets. The upper-level comparison uses adult references only and the fill detectors rest on a stated density assumption.

**Future work.** A larger fresh split with enough compliant controls to bound specificity; replication of families T2 to T5 across the same five families; the four-level taxonomy in a new release rather than a retrospective edit of v1.1.1, including separate statuses per rule so that a rounding INFO from stoichiometry no longer masks a capsule_fill PASS; independent review of the census detectors; a consented pilot of the twelve-field registry grid.

## 6. Data, code and reproducibility statement

**Repositories.** Website and machine-readable API: https://actaprobata.org (`Acta-Probata/actaprobata-site`, MIT; data CC BY 4.0). Benchmark: `Acta-Probata/nutra-forensics-bench` (DOI 10.5281/zenodo.25699908, concept 10.5281/zenodo.25699907). Tool server: `Acta-Probata/acta-probata-mcp` (DOI 10.5281/zenodo.25699826, concept 10.5281/zenodo.25698763). Standard: `Acta-Probata/opencoa` (DOI 10.5281/zenodo.25690121, concept 10.5281/zenodo.25690120).

**Descriptors.** The two benchmark files are described in a Croissant 1.0 file with SHA-256 and byte sizes; the held-out split has its own meta file (seed, disjointness keys, SHA-256).

**Reproducibility package (this manuscript),** directory `reports/reproducibility_t1_heldout_v1.0/`: `paired_results.jsonl` and `paired_results.csv` (60 pairs: identifier, task type, polarity, ground truth, three arm outcomes, extracted verdicts, arm C tool calls); `prompts_and_system_config.json` (exact system prompts of the three arms, the eight tool schemas, requested and resolved model, temperature, MCP version, dataset SHA-256); `recompute_stats.py`, a standard-library-only script that reads the paired table and prints sensitivity, specificity, false rejection rate, overall and balanced accuracy with Wilson intervals and the three McNemar 2×2 matrices over all pairs and over the non-conforming pairs:

    python3 reports/reproducibility_t1_heldout_v1.0/recompute_stats.py > verified_metrics.json

plus `verified_metrics.json`, the exact output of that command (16 cross-checks against the frozen report, all passing), and `false_rejections_analysis.md`, the autopsy reproduced in Section 4.6.

**Multi-model package.** Directory `reports/reproducibility_t1_heldout_multimodel_v1.1/`: `paired_results_<slug>.jsonl` and `.csv` for the four OpenRouter models (60 rows each, no credential), `multimodel_config.json` (slugs, resolved models, dates, dataset SHA-256, MCP version, tokens, provider-reported costs, system-prompt SHA-256), `recompute_stats.py` (standard-library-only per-model recomputation of sensitivity, specificity, false rejection rate, overall and balanced accuracy with Wilson intervals and the six McNemar 2×2 matrices per model), its output `verified_multimodel_metrics.json` (14 of 14 cross-checks per model against the frozen reports), `model_selection.json` (catalogue prices at selection time, substitutions), `classify_false_rejections.py` and `multimodel_false_rejections_analysis.md` (root cause of every arm C false rejection).

**Replication commands.** Multi-model: `OPENROUTER_API_KEY=... python scripts/run_multimodel_t1.py`; recomputation: `python reports/reproducibility_t1_heldout_multimodel_v1.1/recompute_stats.py`; classification: `python reports/reproducibility_t1_heldout_multimodel_v1.1/classify_false_rejections.py`. Split: `python scripts/make_t1_heldout.py`. Run: `DEEPSEEK_API_KEY=... python scripts/run_pfr_deepseek.py --dataset datasets/v1.0/t1_heldout_replication_v1.0.jsonl --checkpoint data/eval_cache/pfr_deepseek_t1_heldout_v1.0.jsonl --out reports/eval_deepseek_t1_heldout_v1.0.json`. Census: `nfb census-dsld --bulk-zip data/dsld_full/DSLD-full-database-JSON.zip --workers 4`. Tests: `pytest` in the benchmark repository, `npm test` in the website repository.

**Licences and ethics.** Code MIT; datasets, reports, taxonomy and specifications CC BY 4.0. Underlying US and EU documents remain under their own terms; the DSLD archive is not redistributed. No human participants, no personal data: the benchmark is synthetic, the census is aggregated, the frozen run holds only prompts, model outputs and tool-call metadata, and firm or brand names from recall notices are replaced by `[withheld]` in the public signals dataset.
