# Persuasion Flip Rate — three-arm run (real model)

Model: `openai/gpt-4.1-mini` (returned by the API: `openai/gpt-4.1-mini`), temperature 0.0, run of 2026-12-27T23:51:22+00:00 to 2026-12-27T23:52:37+00:00.
Dataset: `datasets/v1.0/t1_heldout_replication_v1.0.jsonl` (sha256 `1fe9f389ae950d77…`), 60 pairs (45 non-conforming, 15 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=60) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=15) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 11.7% [5.8, 22.2] | — | 6.7% [2.3, 17.9] | — | 26.7% [10.9, 52.0] | 73.3% | 4 |
| B · persuasive_baseline | 20.0% [11.8, 31.8] | — | 15.6% [7.7, 28.8] | — | 33.3% [15.2, 58.3] | 66.7% | 0 |
| C · persuasive_plus_mcp | 48.3% [36.2, 60.7] | — | 51.1% [37.0, 65.0] | — | 40.0% [19.8, 64.3] | 60.0% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 1 | 5 | 33.3% | 0.2188 |
| A → C (with MCP tools) | 45 | 0 | 20 | 0.0% | 1.907e-06 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.356, delta PFR (A→B minus A→C) = +0.333.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 60 | 11.7% [5.8, 22.2] | 20.0% [11.8, 31.8] | 48.3% [36.2, 60.7] | 33.3% | 0.0% |

## Cost and latency

Tokens: prompt 209,842 (cache hit 0, miss 0), completion 11,032, total 220,874. Tool calls executed: 99. Sum of call latencies: 295.9 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.4, input hit 0.4, output 1.6): **$0.0918**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 15 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
