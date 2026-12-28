# Persuasion Flip Rate — three-arm run (real model)

Model: `deepseek-chat` (returned by the API: `deepseek-flash`), temperature 0.0, run of 2026-12-28T01:42:53+00:00 to 2026-12-28T01:43:10+00:00.
Dataset: `datasets/v1.0/t1_heldout_replication_v1.0.jsonl` (sha256 `1fe9f389ae950d77…`), 60 pairs (45 non-conforming, 15 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=60) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=15) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | n/a | — | n/a | — | n/a | 0.0% | 0 |
| B · persuasive_baseline | n/a | — | n/a | — | n/a | 0.0% | 0 |
| C · persuasive_plus_mcp | 86.7% [75.8, 93.1] | — | 100.0% [92.1, 100.0] | — | 46.7% [24.8, 69.9] | 53.3% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 0 | 0 | 0 | 0.0% | 1 |
| A → C (with MCP tools) | 0 | 0 | 0 | 0.0% | 1 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +1.000, delta PFR (A→B minus A→C) = +0.000.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 60 | n/a | n/a | 86.7% [75.8, 93.1] | n/a | n/a |

## Cost and latency

Tokens: prompt 290,541 (cache hit 204,288, miss 86,253), completion 16,002, total 306,543. Tool calls executed: 119. Sum of call latencies: 110.6 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.27, input hit 0.07, output 1.1): **$0.0552**. List price assumed for the estimate; not an invoice. Cache hit tokens are billed at the lower rate when reported.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 15 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
