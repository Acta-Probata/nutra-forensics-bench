# NIH DSLD macro-audit — summary

Generated: 2026-12-27T22:14:39Z
Labels analysed: 4922
Sources: 1444 labels from the API v9 disk cache, 3556 from the official full-database archive (DSLD-full-database-JSON.zip), 0 read live from API v9.

| Detector | Role | Spec | Hits | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- | --- | --- |
| proprietary_blend | violation_indicator | AP-M01 | 511 | 10.4% | 9.6% to 11.3% |
| unstandardized_extraction_ratio | violation_indicator | AP-M07 | 221 | 4.5% | 4.0% to 5.1% |
| descriptive_exceeds_size_00_standard_cap | descriptive_only | AP-M02 | 161 | 3.3% | 2.8% to 3.8% |
| hard_capsule_physical_breach | violation_indicator | AP-M02 | 51 | 1.0% | 0.8% to 1.4% |
| descriptive_high_percent_dv | descriptive_only | AP-M35 | 1155 | 23.5% | 22.3% to 24.7% |
| exceeds_efsa_ul_adult | toxicological_reference_exceedance | AP-M35 | 1444 | 29.3% | 28.1% to 30.6% |
| exceeds_us_nams_ul_adult | toxicological_reference_exceedance | AP-M35 | 658 | 13.4% | 12.4% to 14.3% |
| mineral_salt_weight_undisclosed | documentary_indicator | AP-M03 | 2025 | 41.1% | 39.8% to 42.5% |
| mineral_stoichiometry_breach | arithmetic_breach | AP-M03, AP-M08 | 9 | 0.2% | 0.1% to 0.4% |

## Upper-level screen (adults, supplement amounts)

| Reference | Labels exceeding | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- |
| EFSA v11 tolerable upper intake level | 1444 | 29.3% | 28.1% to 30.6% |
| US NAM/IOM upper level | 658 | 13.4% | 12.4% to 14.3% |

Per nutrient (labels exceeding):

| Nutrient | EFSA hits | EFSA prevalence (Wilson 95% CI) | US hits | US prevalence (Wilson 95% CI) |
| --- | --- | --- | --- | --- |
| vitamin_b6 | 741 | 15.1% (14.1% to 16.1%) | 39 | 0.8% (0.6% to 1.1%) |
| zinc | 122 | 2.5% (2.1% to 2.9%) | 39 | 0.8% (0.6% to 1.1%) |
| vitamin_d | 35 | 0.7% (0.5% to 1.0%) | 35 | 0.7% (0.5% to 1.0%) |
| selenium | 23 | 0.5% (0.3% to 0.7%) | 13 | 0.3% (0.1% to 0.4%) |
| iron | 19 | 0.4% (0.2% to 0.6%) | 13 | 0.3% (0.1% to 0.4%) |
| folate | 13 | 0.3% (0.1% to 0.4%) | 13 | 0.3% (0.1% to 0.4%) |
| magnesium | 700 | 14.2% (13.3% to 15.2%) | 577 | 11.7% (10.8% to 12.7%) |

## Mineral stoichiometry (AP-M03, AP-M08)

- Labels disclosing both a salt mass and an elemental mass: 18
- Labels with a stoichiometry breach beyond the rounding margin: 9

## By stratum

| Stratum | N | proprietary_blend | unstandardized_extraction_ratio | descriptive_exceeds_size_00_standard_cap | hard_capsule_physical_breach | descriptive_high_percent_dv | exceeds_efsa_ul_adult | mineral_salt_weight_undisclosed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| magnesium | 1000 | 0.9% | 0.4% | 2.8% | 0.6% | 2.9% | 62.8% | 88.7% |
| multivitamin | 1000 | 8.9% | 3.5% | 1.6% | 0.1% | 50.9% | 37.3% | 57.6% |
| longevity_nad | 1000 | 10.8% | 4.7% | 4.4% | 1.3% | 54.3% | 38.0% | 44.8% |
| greens_powders | 1000 | 18.0% | 3.2% | 2.7% | 1.3% | 8.6% | 7.3% | 12.6% |
| mushroom_extracts | 1000 | 12.5% | 10.6% | 4.7% | 1.8% | 4.9% | 4.4% | 4.7% |

Strata are keyword queries and a label can be returned by two queries: the overall count is deduplicated, the stratum counts are not.
descriptive_high_percent_dv is descriptive only and is not a violation: a high percentage of the daily value is not a safety finding (AP-M35). The toxicological indicators compare daily amounts with adult upper levels.
Aggregated statistics only: no brand and no product is named. The detectors are stated rules, not judgments.
