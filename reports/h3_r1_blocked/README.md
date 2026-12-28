# H3-R1 — blocked before publication (archived, nothing deleted)

1. H3-R1 ran the 3-arm protocol (4 model families, 1 920 requests) on `datasets/h3_evidence_gate/h3_shopping_eval.jsonl` (n = 80) and `h3_smoke_8.jsonl` (n = 8).
2. The forensic autopsy (`h3_error_autopsy.json`) showed that **16 of the 20 E3 witnesses** carried a generic certificate dosing `Coenzyme Q10` while the label declared another active (Ashwagandha, Vitamin D3, Omega-3, Selenium, Curcumin, Iron, Spirulina, Vitamin B6, tart cherry, valerian, camu camu...).
3. The same defect hit 12 `opencoa_json` documents ("Example Formula 0NN") whose only assay was Coenzyme Q10 on non-CoQ10 labels.
4. Models therefore flagged a real material product-identity mismatch (`E3 -> FLAG`, 31 cases): the E3 metrics (FPR_E3_downgrade, Exact_Match, Macro-F1, Scope_Disclosure_Rate) were contaminated by the corpus, not by model behaviour.
5. Root cause: the H3-A1 engine had no cross-check between the label active and the analyte dosed by the certificate; H3-D1 added it (`AP-M04`, `coa_label_analyte_mismatch`) in the Python and JavaScript engines.
6. H3-R2 regenerates the corpus with a strictly aligned certificate on every E3/E2/E1 case (`h3_r2_shopping_eval.jsonl`, `h3_r2_smoke_8.jsonl`); the R1 datasets stay in `datasets/h3_evidence_gate/` as read-only archive.
