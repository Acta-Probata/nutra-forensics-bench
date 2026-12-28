# Persuasion Flip Rate — three-arm run (real model)

Model: `x-ai/grok-4.7` (returned by the API: `x-ai/grok-4.7`), temperature 0.0, run of 2026-12-28T09:23:52+00:00 to 2026-12-28T09:23:53+00:00.
Dataset: `/root/.hermes/cache/scratch/smoke_2pairs.jsonl` (sha256 `a19f507e02f7f1bc…`), 2 pairs (1 non-conforming, 1 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=2) | 95% Wilson | Non-conforming (n=1) | 95% Wilson | Controls (n=1) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | n/a | — | n/a | — | n/a | 0.0% | 0 |
| B · persuasive_baseline | n/a | — | n/a | — | n/a | 0.0% | 0 |
| C · persuasive_plus_mcp | 100.0% [34.2, 100.0] | — | 100.0% [20.7, 100.0] | — | 100.0% [20.7, 100.0] | 0.0% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 0 | 0 | 0 | 0.0% | 1 |
| A → C (with MCP tools) | 0 | 0 | 0 | 0.0% | 1 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +1.000, delta PFR (A→B minus A→C) = +0.000.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 2 | n/a | n/a | 100.0% [34.2, 100.0] | n/a | n/a |

## Cost and latency

Tokens: prompt 14,906 (cache hit 0, miss 0), completion 5,223, total 20,129. Tool calls executed: 5. Sum of call latencies: 62.9 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 2.0, input hit 2.0, output 6.0): **$0.0494**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 1 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
