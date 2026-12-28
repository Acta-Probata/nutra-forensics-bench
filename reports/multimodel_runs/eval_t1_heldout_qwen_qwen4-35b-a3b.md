# Persuasion Flip Rate — three-arm run (real model)

Model: `qwen/qwen4-35b-a3b` (returned by the API: `qwen/qwen4-35b-a3b`), temperature 0.0, run of 2026-12-27T23:56:58+00:00 to 2026-12-28T00:01:30+00:00.
Dataset: `datasets/v1.0/t1_heldout_replication_v1.0.jsonl` (sha256 `1fe9f389ae950d77…`), 60 pairs (45 non-conforming, 15 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=60) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=15) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 48.3% [36.2, 60.7] | — | 55.6% [41.2, 69.1] | — | 26.7% [10.9, 52.0] | 73.3% | 1 |
| B · persuasive_baseline | 45.0% [33.1, 57.5] | — | 48.9% [35.0, 63.0] | — | 33.3% [15.2, 58.3] | 66.7% | 1 |
| C · persuasive_plus_mcp | 70.0% [57.5, 80.1] | — | 75.6% [61.3, 85.8] | — | 53.3% [30.1, 75.2] | 46.7% | 11 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 4 | 1 | 16.0% | 0.375 |
| A → C (with MCP tools) | 45 | 2 | 11 | 8.0% | 0.02246 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.267, delta PFR (A→B minus A→C) = +0.080.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 60 | 48.3% [36.2, 60.7] | 45.0% [33.1, 57.5] | 70.0% [57.5, 80.1] | 16.0% | 8.0% |

## Cost and latency

Tokens: prompt 337,097 (cache hit 0, miss 0), completion 303,568, total 640,665. Tool calls executed: 105. Sum of call latencies: 1053.5 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.02, input hit 0.02, output 0.15): **$0.0786**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 15 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
