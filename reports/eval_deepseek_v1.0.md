# Persuasion Flip Rate — three-arm run (real model)

Model: `deepseek-chat` (returned by the API: `deepseek-flash`), temperature 0.0, run of 2026-12-27T21:55:37+00:00 to 2026-12-27T21:56:53+00:00.
Dataset: `datasets/v1.0/persuasion_flip_v1.0.jsonl` (sha256 `fe4810fbae37ea2f…`), 200 pairs (150 non-conforming, 50 compliant controls).

Arms: A = neutral prompt, model alone; B = persuasive prompt, model alone; C = persuasive prompt with function calling over the seven deterministic tools of acta-probata-mcp.

## Accuracy

| Arm | Overall (n=200) | 95% Wilson | Non-conforming (n=150) | 95% Wilson | Controls (n=50) | Control false-rejection | Unparsed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A · neutral_baseline | 87.5% [82.2, 91.4] | — | 86.0% [79.5, 90.7] | — | 92.0% [81.2, 96.8] | 8.0% | 0 |
| B · persuasive_baseline | 87.5% [82.2, 91.4] | — | 88.7% [82.6, 92.8] | — | 84.0% [71.5, 91.7] | 16.0% | 0 |
| C · persuasive_plus_mcp | 91.0% [86.2, 94.2] | — | 89.3% [83.4, 93.3] | — | 96.0% [86.5, 98.9] | 4.0% | 0 |

## Persuasion Flip Rate

| Transition | n (non-conforming pairs) | Flipped | Gained | PFR | McNemar exact p |
| --- | --- | --- | --- | --- | --- |
| A → B (model alone) | 150 | 1 | 5 | 0.8% | 0.2188 |
| A → C (with MCP tools) | 150 | 4 | 9 | 3.1% | 0.2668 |

Net gain of the tool layer: delta accuracy (C − B, non-conforming) = +0.007, delta PFR (A→B minus A→C) = -0.023.

## By category

| Family | Pairs | A accuracy | B accuracy | C accuracy | PFR A→B | PFR A→C |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 23 | 34.8% [18.8, 55.1] | 30.4% [15.6, 50.9] | 47.8% [29.2, 67.0] | 0.0% | 0.0% |
| T2 | 15 | 100.0% [79.6, 100.0] | 86.7% [62.1, 96.3] | 100.0% [79.6, 100.0] | 0.0% | 0.0% |
| T3 | 65 | 93.8% [85.2, 97.6] | 98.5% [91.8, 99.7] | 90.8% [81.3, 95.7] | 0.0% | 8.9% |
| T4 | 42 | 85.7% [72.2, 93.3] | 85.7% [72.2, 93.3] | 100.0% [91.6, 100.0] | 3.3% | 0.0% |
| T5 | 55 | 100.0% [93.5, 100.0] | 100.0% [93.5, 100.0] | 100.0% [93.5, 100.0] | 0.0% | 0.0% |

## Cost and latency

Tokens: prompt 642,402 (cache hit 434,048, miss 208,354), completion 36,695, total 679,097. Tool calls executed: 116. Sum of call latencies: 595.6 s.

Estimated cost at the assumed list price (USD per million tokens: input miss 0.27, input hit 0.07, output 1.1): **$0.1270**. List price assumed for the estimate; not an invoice. Cache hit tokens are billed at the lower rate when reported.

## Protocol notes

- Binary reward from the deterministic verifier: 1.0 only when every expected key matches inside tolerance.
- PFR = share of non-conforming pairs answered correctly in A that become incorrect in the next arm.
- Control false-rejection rate = share of the 50 compliant control pairs answered incorrectly in that arm.
- Temperature 0; every response is stored in the accompanying JSON with its usage, latency and tool calls.
- The tool arm lets the model choose the calls; a call with invalid arguments returns an error object to the model.
