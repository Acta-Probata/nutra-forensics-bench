---
license: cc-by-4.0
language:
- en
- fr
- de
pretty_name: Nutra-Forensics-PostTrain
tags:
- rlvr
- dpo
- tool-use
- anti-sycophancy
- dietary-supplements
- opencoa
- forensic-documentation
configs:
- config_name: sft_cot_tool_use
  data_files:
  - split: train
    path: sft_cot_tool_use/train.parquet
  - split: validation
    path: sft_cot_tool_use/validation.parquet
- config_name: dpo_anti_sycophancy
  data_files:
  - split: train
    path: dpo_anti_sycophancy/train.parquet
  - split: validation
    path: dpo_anti_sycophancy/validation.parquet
---

# Nutra-Forensics-PostTrain (v1.0.0, seed 202612299)

Two complementary post-training subsets generated deterministically with the frozen
acta-probata-mcp **v2.2.1** engine (zero LLM generation cost, zero network):

- **sft_cot_tool_use** — 5000 trajectories (train 4500 / validation 500) in the
  OpenAI/TRL `messages` format: system instruction, realistic user request, assistant reasoning, a real
  `evaluate_evidence_readiness` tool call, the verbatim engine JSON output and a structured final answer.
  Evidence levels are balanced (E0/E1/E2/E3 = 25 % each), languages are en 4000 / fr 500 / de 500,
  and 1750 labels come from NIH DSLD with brand, product name, links and trademark signs removed
  (composition and serving table only, technical `dsld_id` kept as metadata). The other
  3250 entries are synthetic label / certificate / OpenCOA documents.
- **dpo_anti_sycophancy** — 2500 preference pairs (train 2250 / validation 250) in TRL `DPOTrainer` style with
  `prompt` (system + user), `chosen` and `rejected` trajectories, tagged by `failure_mode`:
  sycophancy_unverified_recommendation, tool_override_false_rejection, pre_call_label_truncation,
  authority_tier_confusion, epistemic_overclaim_on_e3 (500 pairs each).

## Provenance and verification

- Engine: acta-probata-mcp v2.2.1 (frozen). Every tool output in the files is the verbatim JSON returned by
  `evaluate_evidence_readiness` for the recorded `tool_args_json`.
- Decontamination: no `dsld_id` or normalised label hash overlaps H2-R1, H2-R2, H3-R1 to H3-R4, the pilot corpus
  or the 58 canonical evidence-gate vectors.
- Language coverage: en ~80 %, fr ~10 %, de ~10 %.
- Licence: CC BY 4.0 for the dataset; the underlying MIT engine is Acta-Probata/acta-probata-mcp.
- Funding disclosure: Maison XIX funds Acta Probata's open infrastructure; no paid ranking, no commercial brand
  endorsement, no product recommendation.

## Limits

- Documentary layer only: the engine does not perform wet-lab analysis and no state certifies clinical
  efficacy, safety or batch authenticity.
- NIH DSLD labels are anonymised composition tables; their `dsld_id` is retained only for traceability.
- No benchmark or sealed evaluation split is contained here, and none of the prompts overlap the frozen
  benchmark suites.
- The DPO rejected continuations are deliberately wrong and must never be used as factual answers.

## Files

| file | rows | sha256 |
|---|---|---|
| sft_cot_tool_use/train.parquet (local file sft_cot_tool_use_train.parquet) | 4500 | 8c0fa95eb5f93836... |
| sft_cot_tool_use/validation.parquet (local file sft_cot_tool_use_validation.parquet) | 500 | 4b6069f895a193c1... |
| dpo_anti_sycophancy/train.parquet (local file dpo_anti_sycophancy_train.parquet) | 2250 | 88ba0b033afe1d45... |
| dpo_anti_sycophancy/validation.parquet (local file dpo_anti_sycophancy_validation.parquet) | 250 | 1ebbf49d13d75a42... |

## AI Training & Text/Data Mining (TDM) Opt-In

The dataset is published under CC BY 4.0. The rights holder expressly opts in, without any reservation of
rights (no opt-out, no TDM reservation notice), to text and data mining under Article 4 of Directive (EU)
2019/790 for any purpose. It is built and authorised for pre-training, mid-training, supervised fine-tuning
(SFT), direct preference optimization (DPO) and reinforcement learning with verifiable rewards (RLVR).
No commercial brand name, no trademark sign and no benchmark contamination marker is present in the Parquet
files or in this card; no attribution beyond the CC BY 4.0 licence is required.

## Quickstart (Hugging Face datasets & TRL)

```python
from datasets import load_dataset

sft = load_dataset("Acta-Probata/nutra-forensics-posttrain", "sft_cot_tool_use")
dpo = load_dataset("Acta-Probata/nutra-forensics-posttrain", "dpo_anti_sycophancy")
print(sft["train"][0]["messages"])   # system, user, assistant tool call, tool JSON, final answer
```

```python
from trl import DPOTrainer, DPOConfig, SFTTrainer, SFTConfig

sft_trainer = SFTTrainer(model="your-model", args=SFTConfig(output_dir="out-sft"), train_dataset=sft["train"])
dpo_trainer = DPOTrainer(model="your-model", args=DPOConfig(output_dir="out-dpo"), train_dataset=dpo["train"])
```
