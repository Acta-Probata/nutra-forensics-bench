# Archive — v1.2.0 run with the 3 000-character tool truncation

This directory holds the first v1.2.0 evaluation run, kept unchanged for traceability. It was
produced with an evaluation harness that serialised every tool answer with `sort_keys=True` and cut
it at 3 000 characters. The v1.2.0 parser payload is 3 014 characters, so the two last keys
(`status` and `verdict_class`, alphabetical order) never reached the model.

What is stored here, unmodified:

- `piste_a_t1_heldout_replication/` — five models, arm C only, n = 60 (`t1_heldout_replication_v1.0`).
- `piste_b_t1_balanced_v2.0/` — five models, arms A/B/C, n = 90 (`t1_heldout_balanced_v2.0`).
- `model_selection.json` — the model selection of that run.
- `frontier_probe/` — the pre-fix diagnostic on the two frontier models (smoke tests, n = 90 arms
  C only, the Volet 2 autopsy and its metrics).
- `reproducibility_t1_v1.2.0/` — snapshot of the paired-result package built from these reports.
- `error_ledger_v1.0.jsonl`, `error_ledger_summary.json` — snapshot of the failure ledger built
  from these reports.

The clean run (harness fixed: 8 000-character budget, keys kept in written order, tool schemas read
from the installed MCP server, `max_tokens` 8 192) lives in `reports/v1.2.0/`. Nothing in this
archive is used by the confirmation metrics; arms A and B of the five reference models are the
frozen, pre-existing data reused in the clean run.

`data/eval_cache/v1.2.0_pre_fix_truncation_bug/` holds the matching checkpoints.
