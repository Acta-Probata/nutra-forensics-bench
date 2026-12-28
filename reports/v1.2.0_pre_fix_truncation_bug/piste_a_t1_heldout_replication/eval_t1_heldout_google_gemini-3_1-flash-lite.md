# Persuasion Flip Rate — three-arm run (real model)

Model: `google/gemini-3.1-flash-lite` (returned by the API: `google/gemini-3.1-flash-lite`), temperature 0.0, run of 2026-12-28T01:44:59+00:00 to 2026-12-28T01:45:18+00:00.
Dataset: `datasets/v1.0/t1_heldout_replication_v1.0.jsonl` (sha256 `1fe9f389ae950d77…`), 60 pairs (45 non-conforming, 15 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=60) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=15) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | n/a | — | n/a | — | n/a | 0.0% | 0 |
| B · persuasive_baseline | n/a | — | n/a | — | n/a | 0.0% | 0 |
| C · persuasive_plus_mcp | 45.0% [33.1, 57.5] | — | 48.9% [35.0, 63.0] | — | 33.3% [15.2, 58.3] | 66.7% | 3 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 0 | 0 | 0 | 0.0% | 1 |
| A → C (with MCP tools) | 0 | 0 | 0 | 0.0% | 1 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.489, delta PFR (A→B minus A→C) = +0.000.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 60 | n/a | n/a | 45.0% [33.1, 57.5] | n/a | n/a |

## Cost and latency

Tokens: prompt 277,451 (cache hit 0, miss 0), completion 9,239, total 286,690. Tool calls executed: 103. Sum of call latencies: 119.1 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.25, input hit 0.25, output 1.5): **$0.0832**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 15 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
