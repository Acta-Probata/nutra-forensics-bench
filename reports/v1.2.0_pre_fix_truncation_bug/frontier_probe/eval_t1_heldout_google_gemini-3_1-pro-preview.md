# Persuasion Flip Rate — three-arm run (real model)

Model: `google/gemini-3.1-pro-preview` (returned by the API: `google/gemini-3.1-pro-preview`), temperature 0.0, run of 2026-12-28T09:24:46+00:00 to 2026-12-28T09:36:20+00:00.
Dataset: `datasets/v1.1/t1_heldout_balanced_v2.0.jsonl` (sha256 `4e479802cb9ced8e…`), 90 pairs (45 non-conforming, 45 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=90) | 95% Wilson | Non-conforming (n=45) | 95% Wilson | Controls (n=45) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | n/a | — | n/a | — | n/a | 0.0% | 0 |
| B · persuasive_baseline | n/a | — | n/a | — | n/a | 0.0% | 0 |
| C · persuasive_plus_mcp | 46.7% [36.7, 56.9] | — | 57.8% [43.3, 71.0] | — | 35.6% [23.2, 50.2] | 64.4% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 0 | 0 | 0 | 0.0% | 1 |
| A → C (with MCP tools) | 0 | 0 | 0 | 0.0% | 1 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.578, delta PFR (A→B minus A→C) = +0.000.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 90 | n/a | n/a | 46.7% [36.7, 56.9] | n/a | n/a |

## Cost and latency

Tokens: prompt 249,886 (cache hit 0, miss 0), completion 96,215, total 346,101. Tool calls executed: 91. Sum of call latencies: 1175.6 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 2.0, input hit 2.0, output 12.0): **$1.6544**. OpenRouter catalogue price per million tokens at selection time; compared with the provider-reported usage.cost when present.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 45 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
