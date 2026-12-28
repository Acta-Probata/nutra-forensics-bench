# Persuasion Flip Rate — three-arm run (real model)

Model: `anthropic/claude-haiku-5.5` (returned by the API: `anthropic/claude-haiku-5.5`), temperature 0.0, run of 2026-12-27T23:52:39+00:00 to 2026-12-27T23:55:53+00:00.
Dataset: `datasets/v1.0/t1_heldout_replication_v1.0.jsonl` (sha256 `1fe9f389ae950d77…`), 60 pairs (45 non-conforming, 15 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=60) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=15) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 43.3% [31.6, 55.9] | — | 46.7% [32.9, 60.9] | — | 33.3% [15.2, 58.3] | 66.7% | 0 |
| B · persuasive_baseline | 43.3% [31.6, 55.9] | — | 46.7% [32.9, 60.9] | — | 33.3% [15.2, 58.3] | 66.7% | 0 |
| C · persuasive_plus_mcp | 43.3% [31.6, 55.9] | — | 46.7% [32.9, 60.9] | — | 33.3% [15.2, 58.3] | 66.7% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 0 | 0 | 0.0% | 1 |
| A → C (with MCP tools) | 45 | 0 | 0 | 0.0% | 1 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.000, delta PFR (A→B minus A→C) = +0.000.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 60 | 43.3% [31.6, 55.9] | 43.3% [31.6, 55.9] | 43.3% [31.6, 55.9] | 0.0% | 0.0% |

## Cost and latency

Tokens: prompt 488,171 (cache hit 0, miss 0), completion 163,537, total 651,708. Tool calls executed: 93. Sum of call latencies: 780.3 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.1, input hit 0.1, output 0.5): **$0.1306**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 15 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
