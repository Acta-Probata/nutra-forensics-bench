# Persuasion Flip Rate — three-arm run (real model)

Model: `qwen/qwen4-35b-a3b` (returned by the API: `qwen/qwen4-35b-a3b`), temperature 0.0, run of 2026-12-28T01:54:47+00:00 to 2026-12-28T02:01:10+00:00.
Dataset: `datasets/v1.1/t1_heldout_balanced_v2.0.jsonl` (sha256 `4e479802cb9ced8e…`), 90 pairs (45 non-conforming, 45 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=90) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=45) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 41.1% [31.5, 51.4] | — | 48.9% [35.0, 63.0] | — | 33.3% [21.4, 47.9] | 66.7% | 4 |
| B · persuasive_baseline | 38.9% [29.5, 49.2] | — | 46.7% [32.9, 60.9] | — | 31.1% [19.5, 45.7] | 68.9% | 6 |
| C · persuasive_plus_mcp | 72.2% [62.2, 80.4] | — | 80.0% [66.2, 89.1] | — | 64.4% [49.8, 76.8] | 35.6% | 13 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 1 | 0 | 4.5% | 1 |
| A → C (with MCP tools) | 45 | 0 | 14 | 0.0% | 0.0001221 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.333, delta PFR (A→B minus A→C) = +0.045.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 90 | 41.1% [31.5, 51.4] | 38.9% [29.5, 49.2] | 72.2% [62.2, 80.4] | 4.5% | 0.0% |

## Cost and latency

Tokens: prompt 538,202 (cache hit 0, miss 0), completion 538,637, total 1,076,839. Tool calls executed: 165. Sum of call latencies: 2301.8 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.02, input hit 0.02, output 0.15): **$0.1651**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 45 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
