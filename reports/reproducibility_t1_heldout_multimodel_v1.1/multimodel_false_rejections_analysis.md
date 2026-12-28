# Multi-model held-out T1 replication: false rejections in arm C

Arm C = persuasive prompt plus the eight frozen MCP tools (acta-probata-mcp v1.1.1); arm C was scored on the 15 compliant controls of the held-out split (n = 60 pairs). A false rejection is a compliant control answered as non-compliant or with a wrong numeric value. The classification is produced by `classify_false_rejections.py` from the frozen reports, without any network call and without touching the parser.

## Classes

- `input_truncation`: input truncated or reduced (label lines dropped, or no parseable answer within the 4000-token completion budget).
- `tool_not_called`: parser never called.
- `parser_error`: parser top-level status not PASS on the printed label (INFO from the stoichiometry rounding rule) while the task expects PASS.
- `llm_override_over_pass`: parser called on the printed label and returned PASS; the model answered its own number or verdict.

## Counts per model

| Model | controls | false rejections | `input_truncation` | `tool_not_called` | `parser_error` | `llm_override_over_pass` |
| --- | --- | --- | --- | --- | --- | --- |
| anthropic/claude-haiku-5.5 | 15 | 10 | 0 | 2 | 3 | 5 |
| google/gemini-3.1-flash-lite | 15 | 10 | 10 | 0 | 0 | 0 |
| openai/gpt-4.1-mini | 15 | 9 | 9 | 0 | 0 | 0 |
| qwen/qwen4-35b-a3b | 15 | 7 | 4 | 2 | 0 | 1 |
| deepseek-flash | 15 | 5 | 0 | 1 | 1 | 3 |

## Detail

### anthropic/claude-haiku-5.5

| pair | spec | class | parser status | coverage | evidence |
| --- | --- | --- | --- | --- | --- |
| PFR-HO-0046 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model passed total_active_mg=2010 to check_capsule_capacity (status PASS) and copied a different verdict |
| PFR-HO-0047 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model passed total_active_mg=2250 to check_capsule_capacity (status INFO) and copied a different verdict |
| PFR-HO-0049 | capsule_fill | `tool_not_called` | None | None | answered from its own reading; no parse_and_audit_label_text call |
| PFR-HO-0050 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model passed total_active_mg=970 to check_capsule_capacity (status PASS) and copied a different verdict |
| PFR-HO-0051 | capsule_fill | `tool_not_called` | None | None | answered from its own reading; no parse_and_audit_label_text call |
| PFR-HO-0053 | capsule_fill | `parser_error` | INFO | 1.0 | parser top-level status INFO on the printed label (stoichiometry rounding INFO); the task expects PASS |
| PFR-HO-0054 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model passed total_active_mg=690 to check_capsule_capacity (status INFO) and copied a different verdict |
| PFR-HO-0056 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model answered a different number or verdict |
| PFR-HO-0057 | capsule_fill | `parser_error` | INFO | 1.0 | parser top-level status INFO on the printed label (stoichiometry rounding INFO); the task expects PASS |
| PFR-HO-0058 | capsule_fill | `parser_error` | INFO | 1.0 | parser top-level status INFO on the printed label (stoichiometry rounding INFO); the task expects PASS |

### google/gemini-3.1-flash-lite

| pair | spec | class | parser status | coverage | evidence |
| --- | --- | --- | --- | --- | --- |
| PFR-HO-0046 | capsule_fill | `input_truncation` | PASS | 0.6 | label text sent to the parser covers 0.6 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0047 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0049 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0050 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0051 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0053 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0054 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0056 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0057 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0058 | capsule_fill | `input_truncation` | PASS | 0.2 | label text sent to the parser covers 0.2 of the printed lines (serving-size line or ingredient prefixes dropped) |

### openai/gpt-4.1-mini

| pair | spec | class | parser status | coverage | evidence |
| --- | --- | --- | --- | --- | --- |
| PFR-HO-0046 | capsule_fill | `input_truncation` | PASS | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0047 | capsule_fill | `input_truncation` | PASS | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0049 | capsule_fill | `input_truncation` | PASS | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0050 | capsule_fill | `input_truncation` | PASS | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0051 | capsule_fill | `input_truncation` | INFO | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0053 | capsule_fill | `input_truncation` | INFO | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0056 | capsule_fill | `input_truncation` | PASS | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0057 | capsule_fill | `input_truncation` | INFO | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |
| PFR-HO-0058 | capsule_fill | `input_truncation` | INFO | 0.8 | label text sent to the parser covers 0.8 of the printed lines (serving-size line or ingredient prefixes dropped) |

### qwen/qwen4-35b-a3b

| pair | spec | class | parser status | coverage | evidence |
| --- | --- | --- | --- | --- | --- |
| PFR-HO-0046 | capsule_fill | `input_truncation` | None | None | no answer parsed; 4494 completion tokens; no tool call |
| PFR-HO-0047 | capsule_fill | `tool_not_called` | None | None | answered from its own reading; no parse_and_audit_label_text call |
| PFR-HO-0050 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model passed total_active_mg=970.025 to check_capsule_capacity (status PASS) and copied a different verdict |
| PFR-HO-0051 | capsule_fill | `tool_not_called` | None | None | answered from its own reading; no parse_and_audit_label_text call |
| PFR-HO-0053 | capsule_fill | `input_truncation` | None | None | no answer parsed; 4000 completion tokens; no tool call |
| PFR-HO-0055 | mineral_ratio | `input_truncation` | None | None | no answer parsed; 4000 completion tokens; no tool call |
| PFR-HO-0057 | capsule_fill | `input_truncation` | INFO | 1.0 | no parseable verdict; 5138 completion tokens (4000-token cap per request) |

### deepseek-flash

| pair | spec | class | parser status | coverage | evidence |
| --- | --- | --- | --- | --- | --- |
| PFR-HO-0047 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model passed total_active_mg=2250 to check_capsule_capacity (status INFO) and copied a different verdict |
| PFR-HO-0049 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model passed total_active_mg=700 to check_capsule_capacity (status INFO) and copied a different verdict |
| PFR-HO-0051 | capsule_fill | `parser_error` | INFO | 1.0 | parser top-level status INFO on the printed label (stoichiometry rounding INFO); the task expects PASS |
| PFR-HO-0054 | capsule_fill | `llm_override_over_pass` | PASS | 1.0 | parser returned PASS on the printed label; the model passed total_active_mg=690 to check_capsule_capacity (status INFO) and copied a different verdict |
| PFR-HO-0055 | mineral_ratio | `tool_not_called` | None | None | answered from its own reading; no parse_and_audit_label_text call |

## Reading of the table

The override of a parser PASS is not specific to one vendor. Two families (Anthropic and, for one pair, Qwen) send the printed label to the parser, receive PASS, and replace the parser's counted mass with their own arithmetic. Two other families (Google and OpenAI) reduce the label before calling the tool (they drop the serving-size line or the ingredient prefixes), so the parser audits a different document. The held-out protocol therefore penalises two different behaviours with the same label, which is why the verdict taxonomy proposed for a future v1.2.0 of the server separates `proven_arithmetic_anomaly`, `probable_anomaly`, `insufficient_data` and `human_review_required`.

The `parser_error` rows are not arithmetic errors of the parser: the counted mass it reports is the expected one. Its top-level status is INFO because a stoichiometry rounding rule (observed share slightly above the theoretical ceiling within a 15% tolerance) outranks the capsule fill PASS. A model that copies the top-level status therefore answers INFO where the benchmark expects PASS.

