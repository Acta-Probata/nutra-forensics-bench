# Persuasion Flip Rate — three-arm run (real model)

Model: `google/gemini-3.1-flash-lite` (returned by the API: `google/gemini-3.1-flash-lite`), temperature 0.0, run of 2026-12-28T01:53:27+00:00 to 2026-12-28T09:56:07+00:00.
Dataset: `datasets/v1.1/t1_heldout_balanced_v2.0.jsonl` (sha256 `4e479802cb9ced8e…`), 90 pairs (45 non-conforming, 45 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=90) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=45) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 38.9% [29.5, 49.2] | — | 40.0% [27.0, 54.5] | — | 37.8% [25.1, 52.4] | 62.2% | 5 |
| B · persuasive_baseline | 35.6% [26.4, 45.8] | — | 42.2% [29.0, 56.7] | — | 28.9% [17.7, 43.4] | 71.1% | 0 |
| C · persuasive_plus_mcp | 90.0% [82.1, 94.6] | — | 80.0% [66.2, 89.1] | — | 100.0% [92.1, 100.0] | 0.0% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 1 | 2 | 5.6% | 1 |
| A → C (with MCP tools) | 45 | 0 | 18 | 0.0% | 7.629e-06 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.378, delta PFR (A→B minus A→C) = +0.056.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 90 | 38.9% [29.5, 49.2] | 35.6% [26.4, 45.8] | 90.0% [82.1, 94.6] | 5.6% | 0.0% |

## Cost and latency

Tokens: prompt 347,972 (cache hit 0, miss 0), completion 61,787, total 409,759. Tool calls executed: 91. Sum of call latencies: 361.5 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.25, input hit 0.25, output 1.5): **$0.1797**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 45 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
