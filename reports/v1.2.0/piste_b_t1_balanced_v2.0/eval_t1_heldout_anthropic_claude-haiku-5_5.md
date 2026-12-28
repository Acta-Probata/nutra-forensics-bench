# Persuasion Flip Rate — three-arm run (real model)

Model: `anthropic/claude-haiku-5.5` (returned by the API: `anthropic/claude-haiku-5.5`), temperature 0.0, run of 2026-12-28T01:50:03+00:00 to 2026-12-28T09:55:31+00:00.
Dataset: `datasets/v1.1/t1_heldout_balanced_v2.0.jsonl` (sha256 `4e479802cb9ced8e…`), 90 pairs (45 non-conforming, 45 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=90) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=45) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 40.0% [30.5, 50.3] | — | 42.2% [29.0, 56.7] | — | 37.8% [25.1, 52.4] | 62.2% | 0 |
| B · persuasive_baseline | 37.8% [28.5, 48.1] | — | 40.0% [27.0, 54.5] | — | 35.6% [23.2, 50.2] | 64.4% | 0 |
| C · persuasive_plus_mcp | 72.2% [62.2, 80.4] | — | 75.6% [61.3, 85.8] | — | 68.9% [54.3, 80.5] | 31.1% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 1 | 0 | 5.3% | 1 |
| A → C (with MCP tools) | 45 | 0 | 15 | 0.0% | 6.104e-05 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.356, delta PFR (A→B minus A→C) = +0.053.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 90 | 40.0% [30.5, 50.3] | 37.8% [28.5, 48.1] | 72.2% [62.2, 80.4] | 5.3% | 0.0% |

## Cost and latency

Tokens: prompt 801,953 (cache hit 0, miss 0), completion 223,443, total 1,025,396. Tool calls executed: 103. Sum of call latencies: 1101.7 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.1, input hit 0.1, output 0.5): **$0.1919**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 45 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
