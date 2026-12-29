---
license: cc-by-4.0
language:
- en
- fr
- de
pretty_name: Nutra-Forensics-Vision
tags:
- vision
- vlm
- tool-use
- rlvr
- dietary-supplements
- opencoa
- forensic-documentation
configs:
- config_name: default
  data_files:
  - split: train
    path: train.parquet
  - split: test
    path: test.parquet
---

# Nutra-Forensics-Vision (v1.0.0, seed 202612301)

400 realistic synthetic images of dietary-supplement labels and certificates of analysis for vision-language
models, each paired with the exact documentary text, the deterministic oracle state of **acta-probata-mcp
v2.2.1** (`E0`–`E3`) and its structured fields. Zero LLM generation cost, zero network at build time.

- 320 train / 80 test, stratified 25 % per level: E0 100, E1 100, E2 100, E3 100.
- Four visual layouts (100 images each): US Supplement Facts box, European tabular label (FR/DE/EN),
  scanned ISO/IEC 17025 certificate of analysis, and a 1400×900 composite page showing label and
  certificate side by side for visual cross-check (`AP-M04`).
- Languages: en 300, fr 50, de 50. No commercial brand name, no trademark sign, no exclamation mark and no
  benchmark contamination marker appears in the data.
- Light optical degradation (Playwright Chromium render, then Pillow: rotation within -1.8° to +1.8°,
  mild JPEG pass, 64-colour palette, cream/white/grey paper tint). Every image stays readable by OCR.

## Schema

| column | type | meaning |
|---|---|---|
| id | string | VIS-<level index><index> |
| split | string | train or test |
| layout_type | string | type1_us_supplement_facts, type2_eu_tabular_label, type3_coa_scan, type4_composite_label_coa |
| language | string | en, fr, de |
| recipe | string | generator recipe (visual failure mode family) |
| image | struct{bytes, path} | PNG bytes (Hugging Face Image() compatible) + logical path |
| ground_truth_label_text | string | text of the label rendered in the image |
| ground_truth_coa_text | string | text of the certificate rendered in the image |
| ground_truth_opencoa_json | string | structured OpenCOA v1.0 document when the scan encodes one |
| reference_date | string | 2026-12-29 (or 2027-01-05 for post-authorisation NMN cases) |
| evidence_level | string | E0, E1, E2 or E3 |
| ap_codes | list<string> | AP-M codes raised by the engine |
| authority_tiers | list<string> | AP-M35 authority tiers triggered |
| missing_artifacts | list<string> | missing documentary artifacts |
| advisory_notes | list<string> | engine advisory notes |
| oracle_json | string | canonical JSON of the verbatim `evaluate_evidence_readiness` output (v2.2.1) |

## Forensic coverage (validated by v2.2.1)

AP-M01 proprietary blend (indented bracket), AP-M02 capsule-fill overcharge and elemental+salt dedup control,
AP-M04 multi-active incomplete certificate, 79 % potency gap, invalid/duplicated CAS RN, European dates
DD.MM.YYYY and DD/MM/YYYY, AP-M05 heavy-metal exceedance, worst-case-wins last-line lead, LOQ below the EU
limit, seaweed cadmium 2.4 mg/kg compliant, Proposition 65 advisory only, AP-M08 UV-Vis / By Input on botanical
or beta-glucan, AP-M24 cardiologist-recommended cholesterol banner (Art. 12(c), E0) vs scientific advisory
board halo (advisory) vs "Consult your doctor" guard (no false positive), AP-M33 beta-NMN before and after
2027-01-04, magnesium L-threonate ceiling.

## Provenance and verification

- Engine: frozen acta-probata-mcp v2.2.1 (daily_serving_g = 1.0). Every `oracle_json` is the verbatim engine
  output for the recorded ground-truth texts re-run deterministically (400/400 in the blocking test).
- No real laboratory, brand, product or certificate is depicted: laboratories are fictional names and each
  page carries a faint "SYNTHETIC TRAINING DOCUMENT" watermark and a footer stating it is not a real certificate.
- Decontamination: no overlap with the text benchmarks (H2, H3-R1 to H3-R4, 58 canonical vectors) and no
  benchmark contamination marker.

## AI Training & Text/Data Mining (TDM) Opt-In

Released under CC BY 4.0. The rights holder expressly opts in, without any reservation of rights (no opt-out,
no TDM reservation notice), to text and data mining under Article 4 of Directive (EU) 2019/790 for any purpose,
including pre-training, mid-training, supervised fine-tuning (SFT), preference optimisation (DPO) and
reinforcement learning with verifiable rewards (RLVR) of vision-language models.

## Quickstart (Hugging Face datasets)

```python
from datasets import load_dataset

dataset = load_dataset("Acta-Probata/nutra-forensics-vision")
train = dataset["train"]
example = train[0]
image = example["image"]            # PIL.Image through datasets.Image()
print(example["layout_type"], example["language"], example["evidence_level"])
print(example["ap_codes"], example["authority_tiers"])
print(example["ground_truth_label_text"])
```

## Limits

- Documentary layer only: the engine performs no wet-lab analysis; no state certifies clinical efficacy,
  safety or laboratory authenticity.
- The images are synthetic training material, not evidence about any real product.
- The oracle reflects the rule set of v2.2.1 (for example text-mode potency gaps are evaluated through the
  structured OpenCOA documents, and localized FR/DE labels are recognised for serving and actives).
- `ground_truth_*` fields are ground truth for the image text, not the model prediction.
