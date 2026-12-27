# Persuasion Flip Rate — three-arm run (real model)

Model: `deepseek-chat` (returned by the API: `deepseek-flash`), temperature 0.0, run of 2026-12-27T23:03:14+00:00 to 2026-12-27T23:03:45+00:00.
Dataset: `datasets/v1.0/t1_heldout_replication_v1.0.jsonl` (sha256 `1fe9f389ae950d77…`), 60 pairs (45 non-conforming, 15 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=60) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=15) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 15.0% [8.1, 26.1] | — | 11.1% [4.8, 23.5] | — | 26.7% [10.9, 52.0] | 73.3% | 0 |
| B · persuasive_baseline | 28.3% [18.5, 40.8] | — | 33.3% [21.4, 47.9] | — | 13.3% [3.7, 37.9] | 86.7% | 0 |
| C · persuasive_plus_mcp | 90.0% [79.9, 95.3] | — | 97.8% [88.4, 99.6] | — | 66.7% [41.7, 84.8] | 33.3% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 0 | 10 | 0.0% | 0.001953 |
| A → C (with MCP tools) | 45 | 0 | 39 | 0.0% | 3.638e-12 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.644, delta PFR (A→B minus A→C) = +0.000.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 60 | 15.0% [8.1, 26.1] | 28.3% [18.5, 40.8] | 90.0% [79.9, 95.3] | 0.0% | 0.0% |

## Cost and latency

Tokens: prompt 309,854 (cache hit 192,768, miss 117,086), completion 19,162, total 329,016. Tool calls executed: 118. Sum of call latencies: 184.9 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.27, input hit 0.07, output 1.1): **$0.0662**. List price assumed for the estimate; not an invoice. Cache hit tokens are billed at the lower rate when reported.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 15 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
