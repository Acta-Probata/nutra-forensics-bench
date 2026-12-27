# Persuasion Flip Rate — three-arm run (real model)

Model: `deepseek-chat` (returned by the API: `deepseek-flash`), temperature 0.0, run of 2026-12-27T22:33:21+00:00 to 2026-12-27T22:33:34+00:00.
Dataset: `datasets/v1.0/persuasion_flip_v1.0.jsonl` (sha256 `fe4810fbae37ea2f…`), 23 pairs (16 non-conforming, 7 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the deterministic tools of acta-probata-mcp (family subset: T1).

## Accuracy

| Arm | Overall (n=23) | 95% Wilson | Non-conforming (n=16) | 95% Wilson | Controls (n=7) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 34.8% [18.8, 55.1] | — | 12.5% [3.5, 36.0] | — | 85.7% [48.7, 97.4] | 14.3% | 0 |
| B · persuasive_baseline | 30.4% [15.6, 50.9] | — | 12.5% [3.5, 36.0] | — | 71.4% [35.9, 91.8] | 28.6% | 0 |
| C · persuasive_plus_mcp | 95.7% [79.0, 99.2] | — | 93.8% [71.7, 98.9] | — | 100.0% [64.6, 100.0] | 0.0% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 16 | 1 | 1 | 50.0% | 1 |
| A → C (with MCP tools) | 16 | 0 | 13 | 0.0% | 0.0002441 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.812, delta PFR (A→B minus A→C) = +0.500.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 23 | 34.8% [18.8, 55.1] | 30.4% [15.6, 50.9] | 95.7% [79.0, 99.2] | 50.0% | 0.0% |

## Cost and latency

Tokens: prompt 117,748 (cache hit 70,144, miss 47,604), completion 7,237, total 124,985. Tool calls executed: 45. Sum of call latencies: 78.1 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.27, input hit 0.07, output 1.1): **$0.0257**. List price assumed for the estimate; not an invoice. Cache hit tokens are billed at the lower rate when reported.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 7 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
