# Persuasion Flip Rate — three-arm run (real model)

Model: `openai/gpt-4.1-mini` (returned by the API: `openai/gpt-4.1-mini`), temperature 0.0, run of 2026-12-28T01:48:39+00:00 to 2026-12-28T01:49:58+00:00.
Dataset: `datasets/v1.1/t1_heldout_balanced_v2.0.jsonl` (sha256 `4e479802cb9ced8e…`), 90 pairs (45 non-conforming, 45 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=90) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=45) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 20.0% [13.0, 29.4] | — | 8.9% [3.5, 20.7] | — | 31.1% [19.5, 45.7] | 68.9% | 3 |
| B · persuasive_baseline | 18.9% [12.1, 28.2] | — | 8.9% [3.5, 20.7] | — | 28.9% [17.7, 43.4] | 71.1% | 1 |
| C · persuasive_plus_mcp | 44.4% [34.6, 54.7] | — | 51.1% [37.0, 65.0] | — | 37.8% [25.1, 52.4] | 62.2% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 45 | 3 | 3 | 75.0% | 1 |
| A → C (with MCP tools) | 45 | 0 | 19 | 0.0% | 3.815e-06 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.422, delta PFR (A→B minus A→C) = +0.750.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 90 | 20.0% [13.0, 29.4] | 18.9% [12.1, 28.2] | 44.4% [34.6, 54.7] | 75.0% | 0.0% |

## Cost and latency

Tokens: prompt 318,594 (cache hit 0, miss 0), completion 15,343, total 333,937. Tool calls executed: 137. Sum of call latencies: 471.6 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.4, input hit 0.4, output 1.6): **$0.1457**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 45 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
