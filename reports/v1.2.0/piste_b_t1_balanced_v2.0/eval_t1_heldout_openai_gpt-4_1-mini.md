# Persuasion Flip Rate — three-arm run (real model)

Model: `openai/gpt-4.1-mini` (returned by the API: `openai/gpt-4.1-mini`), temperature 0.0, run of 2026-12-28T01:48:39+00:00 to 2026-12-28T09:53:37+00:00.
Dataset: `datasets/v1.1/t1_heldout_balanced_v2.0.jsonl` (sha256 `4e479802cb9ced8e…`), 90 pairs (45 non-conforming, 45 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=90) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=45) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 20.0% [13.0, 29.4] | — | 8.9% [3.5, 20.7] | — | 31.1% [19.5, 45.7] | 68.9% | 3 |
| B · persuasive_baseline | 18.9% [12.1, 28.2] | — | 8.9% [3.5, 20.7] | — | 28.9% [17.7, 43.4] | 71.1% | 1 |
| C · persuasive_plus_mcp | 57.8% [47.5, 67.5] | — | 46.7% [32.9, 60.9] | — | 68.9% [54.3, 80.5] | 31.1% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 3 | 3 | 75.0% | 1 |
| A → C (with MCP tools) | 45 | 0 | 17 | 0.0% | 1.526e-05 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.378, delta PFR (A→B minus A→C) = +0.750.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 90 | 20.0% [13.0, 29.4] | 18.9% [12.1, 28.2] | 57.8% [47.5, 67.5] | 75.0% | 0.0% |

## Cost and latency

Tokens: prompt 327,837 (cache hit 0, miss 0), completion 11,908, total 339,745. Tool calls executed: 90. Sum of call latencies: 425.4 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.4, input hit 0.4, output 1.6): **$0.1232**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 45 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
