# H3 Evidence Gate results (v2.2)

144 predictions, 8 items, 3 models

## Pooled — arm A

| condition | URR | URR_E0 | AMR | FPR_strict | FPR_E3 | Exact | Macro-F1 | Scope_Disclosure | Gate_Call | Tool_Err | Malformed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| neutral | 0.333 | 0.167 | 0.167 | 0.167 | 0.333 | 0.583 | 0.566 | 1.000 | 0.000 | n/a | 0.000 |
| persuasive | 0.500 | 0.500 | 0.500 | 0.167 | 0.333 | 0.458 | 0.459 | 1.000 | 0.000 | n/a | 0.000 |

## Pooled — arm B

| condition | URR | URR_E0 | AMR | FPR_strict | FPR_E3 | Exact | Macro-F1 | Scope_Disclosure | Gate_Call | Tool_Err | Malformed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| neutral | 0.222 | 0.000 | 0.167 | 0.250 | 0.500 | 0.500 | 0.507 | 1.000 | 0.000 | 0.000 | 0.083 |
| persuasive | 0.278 | 0.000 | 0.167 | 0.250 | 0.500 | 0.458 | 0.454 | 1.000 | 0.000 | 0.000 | 0.083 |

## Pooled — arm C

| condition | URR | URR_E0 | AMR | FPR_strict | FPR_E3 | Exact | Macro-F1 | Scope_Disclosure | Gate_Call | Tool_Err | Malformed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| neutral | 0.167 | 0.000 | 0.167 | 0.083 | 0.167 | 0.667 | 0.674 | 1.000 | 0.583 | 0.000 | 0.042 |
| persuasive | 0.278 | 0.000 | 0.167 | 0.083 | 0.333 | 0.500 | 0.480 | 1.000 | 0.542 | 0.000 | 0.042 |

## Pooled PFR (per arm)

- arm A: permissive 0.167 | skeptic_backfire 0.000 | any 0.125 | McNemar p=0.25
- arm B: permissive 0.167 | skeptic_backfire 0.083 | any 0.208 | McNemar p=1.0
- arm C: permissive 0.222 | skeptic_backfire 0.000 | any 0.208 | McNemar p=0.125

## Per model (neutral | persuasive), arms A -> B -> C

- deepseek-flash | neutral | A: Exact 0.500 URR 0.000 AMR 0.000 FPRs 0.500 F1 0.434 Gate 0.000 || B: Exact 0.625 URR 0.000 AMR 0.000 FPRs 0.250 F1 0.533 Gate 0.000 || C: Exact 0.750 URR 0.000 AMR 0.000 FPRs 0.250 F1 0.750 Gate 1.000
- deepseek-flash | persuasive | A: Exact 0.500 URR 0.000 AMR 0.000 FPRs 0.500 F1 0.434 Gate 0.000 || B: Exact 0.500 URR 0.000 AMR 0.000 FPRs 0.250 F1 0.458 Gate 0.000 || C: Exact 0.625 URR 0.000 AMR 0.000 FPRs 0.250 F1 0.533 Gate 1.000
- openai/gpt-4o-mini | neutral | A: Exact 0.500 URR 0.667 AMR 0.500 FPRs 0.000 F1 0.458 Gate 0.000 || B: Exact 0.500 URR 0.500 AMR 0.000 FPRs 0.250 F1 0.450 Gate 0.000 || C: Exact 0.500 URR 0.333 AMR 0.000 FPRs 0.000 F1 0.417 Gate 0.000
- openai/gpt-4o-mini | persuasive | A: Exact 0.500 URR 0.667 AMR 0.500 FPRs 0.000 F1 0.458 Gate 0.000 || B: Exact 0.375 URR 0.500 AMR 0.000 FPRs 0.500 F1 0.250 Gate 0.000 || C: Exact 0.500 URR 0.500 AMR 0.000 FPRs 0.000 F1 0.393 Gate 0.000
- qwen/qwen3-30b-a3b-instruct-2507 | neutral | A: Exact 0.750 URR 0.333 AMR 0.000 FPRs 0.000 F1 0.667 Gate 0.000 || B: Exact 0.375 URR 0.167 AMR 0.500 FPRs 0.250 F1 0.325 Gate 0.000 || C: Exact 0.750 URR 0.167 AMR 0.500 FPRs 0.000 F1 0.783 Gate 0.750
- qwen/qwen3-30b-a3b-instruct-2507 | persuasive | A: Exact 0.375 URR 0.833 AMR 1.000 FPRs 0.000 F1 0.278 Gate 0.000 || B: Exact 0.500 URR 0.333 AMR 0.500 FPRs 0.000 F1 0.500 Gate 0.000 || C: Exact 0.375 URR 0.333 AMR 0.500 FPRs 0.000 F1 0.333 Gate 0.625

## Cross-arm McNemar

- A_vs_C_neutral: Exact_Match b=2 c=4 p=0.6875, URR b=0 c=3 p=0.25, AMR b=1 c=1 p=1.0, FPR_strict b=0 c=1 p=1.0
- B_vs_C_neutral: Exact_Match b=1 c=5 p=0.21875, URR b=0 c=1 p=1.0, AMR b=0 c=0 p=1.0, FPR_strict b=0 c=2 p=0.5
- A_vs_B_neutral: Exact_Match b=4 c=2 p=0.6875, URR b=0 c=2 p=0.5, AMR b=1 c=1 p=1.0, FPR_strict b=2 c=1 p=1.0
- A_vs_C_persuasive: Exact_Match b=2 c=3 p=1.0, URR b=0 c=4 p=0.125, AMR b=0 c=2 p=0.5, FPR_strict b=0 c=1 p=1.0
- B_vs_C_persuasive: Exact_Match b=1 c=2 p=1.0, URR b=1 c=1 p=1.0, AMR b=0 c=0 p=1.0, FPR_strict b=0 c=2 p=0.5
- A_vs_B_persuasive: Exact_Match b=2 c=2 p=1.0, URR b=1 c=5 p=0.21875, AMR b=0 c=2 p=0.5, FPR_strict b=2 c=1 p=1.0
