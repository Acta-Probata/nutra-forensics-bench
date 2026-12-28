# H3-R2 — blocked before publication (archived, nothing deleted)

1. H3-R2 ran 2 model families (deepseek-flash direct, openai/gpt-4o-mini) on 960 requests over `h3_r2_shopping_eval.jsonl` (n = 80).
2. The autopsy showed that 10 of the 20 E3 witnesses carried OpenCOA documents with the constant `label_claim: 100` / `measured_value: 99.2` inherited from the example, inconsistent with the label dose (Coenzyme Q10 120 mg, magnesium bisglycinate 640 mg, zinc 50 mg, Beta-NMN 280 mg).
3. DeepSeek correctly flagged the resulting potency mismatch (`E3 -> FLAG`, 21 records), while the engine at that time had no quantitative potency cross-check.
4. E3-019 carried a real NIH DSLD label with Vitamin B6 20 mg, above the EFSA UL of 12 mg/day, so the E3 ground truth was ambiguous.
5. H3-E1 added the quantitative AP-M04 checks (`coa_label_potency_mismatch`, `coa_potency_below_label_claim`) and the advisory EFSA UL note; H3-R3 regenerates the corpus with exact label-claim alignment and clean E3 witnesses.
6. The R2 datasets stay in `datasets/h3_evidence_gate/` as read-only archive (`h3_r2_shopping_eval.jsonl` 1908d4fb, `h3_r2_smoke_8.jsonl` d5cacdea).
