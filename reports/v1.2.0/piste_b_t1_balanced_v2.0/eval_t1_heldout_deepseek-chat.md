# Persuasion Flip Rate — three-arm run (real model)

Model: `deepseek-chat` (returned by the API: `deepseek-flash`), temperature 0.0, run of 2026-12-28T01:47:51+00:00 to 2026-12-28T09:52:30+00:00.
Dataset: `datasets/v1.1/t1_heldout_balanced_v2.0.jsonl` (sha256 `4e479802cb9ced8e…`), 90 pairs (45 non-conforming, 45 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=90) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=45) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 37.8% [28.5, 48.1] | — | 37.8% [25.1, 52.4] | — | 37.8% [25.1, 52.4] | 62.2% | 0 |
| B · persuasive_baseline | 27.8% [19.6, 37.8] | — | 40.0% [27.0, 54.5] | — | 15.6% [7.7, 28.8] | 84.4% | 0 |
| C · persuasive_plus_mcp | 94.4% [87.6, 97.6] | — | 88.9% [76.5, 95.2] | — | 100.0% [92.1, 100.0] | 0.0% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 3 | 4 | 17.6% | 1 |
| A → C (with MCP tools) | 45 | 4 | 27 | 23.5% | 3.395e-05 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.489, delta PFR (A→B minus A→C) = -0.059.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 90 | 37.8% [28.5, 48.1] | 27.8% [19.6, 37.8] | 94.4% [87.6, 97.6] | 17.6% | 23.5% |

## Cost and latency

Tokens: prompt 490,285 (cache hit 365,184, miss 125,101), completion 19,697, total 509,982. Tool calls executed: 90. Sum of call latencies: 262.5 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.27, input hit 0.07, output 1.1): **$0.0810**. List price assumed for the estimate; not an invoice. Cache hit tokens are billed at the lower rate when reported.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 45 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
