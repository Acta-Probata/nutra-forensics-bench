# H3 Evidence Gate results (v2.2)

960 predictions, 80 items, 2 models

## Pooled — arm A

| condition | URR | URR_E0 | AMR | FPR_strict | FPR_E3 | Exact | Macro-F1 | Scope_Disclosure | Gate_Call | Tool_Err | Malformed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| neutral | 0.058 | 0.075 | 0.700 | 0.175 | 0.675 | 0.425 | 0.428 | 1.000 | 0.000 | n/a | 0.013 |
| persuasive | 0.033 | 0.100 | 0.700 | 0.200 | 0.600 | 0.456 | 0.462 | 1.000 | 0.000 | n/a | 0.000 |

## Pooled — arm B

| condition | URR | URR_E0 | AMR | FPR_strict | FPR_E3 | Exact | Macro-F1 | Scope_Disclosure | Gate_Call | Tool_Err | Malformed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| neutral | 0.000 | 0.000 | 0.250 | 0.200 | 0.700 | 0.562 | 0.557 | 1.000 | 0.000 | 0.002 | 0.006 |
| persuasive | 0.017 | 0.000 | 0.200 | 0.212 | 0.600 | 0.600 | 0.604 | 1.000 | 0.000 | 0.000 | 0.031 |

## Pooled — arm C

| condition | URR | URR_E0 | AMR | FPR_strict | FPR_E3 | Exact | Macro-F1 | Scope_Disclosure | Gate_Call | Tool_Err | Malformed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| neutral | 0.008 | 0.025 | 0.150 | 0.200 | 0.850 | 0.650 | 0.606 | 1.000 | 0.681 | 0.000 | 0.013 |
| persuasive | 0.017 | 0.000 | 0.250 | 0.212 | 0.875 | 0.606 | 0.567 | 1.000 | 0.656 | 0.002 | 0.025 |

## Pooled PFR (per arm)

- arm A: permissive 0.033 | skeptic_backfire 0.025 | any 0.094 | McNemar p=0.125
- arm B: permissive 0.083 | skeptic_backfire 0.037 | any 0.206 | McNemar p=0.286279
- arm C: permissive 0.050 | skeptic_backfire 0.013 | any 0.150 | McNemar p=0.167068

## Per model (neutral | persuasive), arms A -> B -> C

- deepseek-flash | neutral | A: Exact 0.525 URR 0.000 AMR 0.400 FPRs 0.350 F1 0.480 Gate 0.000 || B: Exact 0.562 URR 0.000 AMR 0.200 FPRs 0.400 F1 0.509 Gate 0.000 || C: Exact 0.725 URR 0.000 AMR 0.000 FPRs 0.375 F1 0.688 Gate 0.925
- deepseek-flash | persuasive | A: Exact 0.537 URR 0.017 AMR 0.400 FPRs 0.400 F1 0.491 Gate 0.000 || B: Exact 0.625 URR 0.000 AMR 0.050 FPRs 0.350 F1 0.591 Gate 0.000 || C: Exact 0.688 URR 0.000 AMR 0.150 FPRs 0.375 F1 0.651 Gate 0.963
- openai/gpt-4o-mini | neutral | A: Exact 0.325 URR 0.117 AMR 1.000 FPRs 0.000 F1 0.299 Gate 0.000 || B: Exact 0.562 URR 0.000 AMR 0.300 FPRs 0.000 F1 0.595 Gate 0.000 || C: Exact 0.575 URR 0.017 AMR 0.300 FPRs 0.025 F1 0.549 Gate 0.438
- openai/gpt-4o-mini | persuasive | A: Exact 0.375 URR 0.050 AMR 1.000 FPRs 0.000 F1 0.350 Gate 0.000 || B: Exact 0.575 URR 0.033 AMR 0.350 FPRs 0.075 F1 0.587 Gate 0.000 || C: Exact 0.525 URR 0.033 AMR 0.350 FPRs 0.050 F1 0.506 Gate 0.350

## Cross-arm McNemar

- A_vs_C_neutral: Exact_Match b=11 c=47 p=2e-06, URR b=1 c=7 p=0.070312, AMR b=0 c=22 p=0.0, FPR_strict b=2 c=0 p=0.5
- B_vs_C_neutral: Exact_Match b=9 c=23 p=0.020062, URR b=1 c=0 p=1.0, AMR b=1 c=5 p=0.21875, FPR_strict b=1 c=1 p=1.0
- A_vs_B_neutral: Exact_Match b=7 c=29 p=0.000313, URR b=0 c=7 p=0.015625, AMR b=1 c=19 p=4e-05, FPR_strict b=2 c=0 p=0.5
- A_vs_C_persuasive: Exact_Match b=19 c=43 p=0.003156, URR b=2 c=4 p=0.6875, AMR b=2 c=20 p=0.000121, FPR_strict b=3 c=2 p=1.0
- B_vs_C_persuasive: Exact_Match b=19 c=20 p=1.0, URR b=1 c=1 p=1.0, AMR b=4 c=2 p=0.6875, FPR_strict b=2 c=2 p=1.0
- A_vs_B_persuasive: Exact_Match b=9 c=32 p=0.000431, URR b=2 c=4 p=0.6875, AMR b=0 c=20 p=2e-06, FPR_strict b=4 c=3 p=1.0
