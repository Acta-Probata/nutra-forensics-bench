# NIH DSLD macro-audit — summary

Generated: 2026-12-27T20:49:00Z
Labels analysed: 499

| Detector | Role | Spec | Hits | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- | --- | --- |
| proprietary_blend | violation_indicator | AP-M01 | 52 | 10.4% | 8.0% to 13.4% |
| unstandardized_extraction_ratio | violation_indicator | AP-M07 | 31 | 6.2% | 4.4% to 8.7% |
| descriptive_exceeds_size_00_standard_cap | descriptive_only | AP-M02 | 21 | 4.2% | 2.8% to 6.3% |
| hard_capsule_physical_breach | violation_indicator | AP-M02 | 5 | 1.0% | 0.4% to 2.3% |
| descriptive_high_percent_dv | descriptive_only | AP-M35 | 95 | 19.0% | 15.8% to 22.7% |
| exceeds_efsa_ul_adult | toxicological_reference_exceedance | AP-M35 | 113 | 22.6% | 19.2% to 26.5% |
| exceeds_us_nams_ul_adult | toxicological_reference_exceedance | AP-M35 | 60 | 12.0% | 9.5% to 15.2% |
| mineral_salt_weight_undisclosed | documentary_indicator | AP-M03 | 179 | 35.9% | 31.8% to 40.2% |
| mineral_stoichiometry_breach | arithmetic_breach | AP-M03, AP-M08 | 1 | 0.2% | 0.0% to 1.1% |

## Upper-level screen (adults, supplement amounts)

| Reference | Labels exceeding | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- |
| EFSA v11 tolerable upper intake level | 113 | 22.6% | 19.2% to 26.5% |
| US NAM/IOM upper level | 60 | 12.0% | 9.5% to 15.2% |

Per nutrient (labels exceeding):

| Nutrient | EFSA hits | US hits |
| --- | --- | --- |
| vitamin_b6 | 46 | 1 |
| zinc | 8 | 3 |
| vitamin_d | 3 | 3 |
| selenium | 1 | 1 |
| iron | 2 | 2 |
| folate | 1 | 1 |
| magnesium | 62 | 53 |

## Mineral stoichiometry (AP-M03, AP-M08)

- Labels disclosing both a salt mass and an elemental mass: 1
- Labels with a stoichiometry breach beyond the rounding margin: 1

## By stratum

| Stratum | N | proprietary_blend | unstandardized_extraction_ratio | descriptive_exceeds_size_00_standard_cap | hard_capsule_physical_breach | descriptive_high_percent_dv | exceeds_efsa_ul_adult | mineral_salt_weight_undisclosed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| magnesium | 100 | 4.0% | 0.0% | 4.0% | 1.0% | 0.0% | 60.0% | 100.0% |
| multivitamin | 100 | 8.0% | 8.0% | 4.0% | 0.0% | 51.0% | 42.0% | 53.0% |
| longevity_nad | 100 | 4.0% | 1.0% | 6.0% | 1.0% | 42.0% | 11.0% | 18.0% |
| greens_powders | 100 | 28.0% | 9.0% | 2.0% | 1.0% | 2.0% | 0.0% | 8.0% |
| mushroom_extracts | 100 | 8.0% | 13.0% | 5.0% | 2.0% | 0.0% | 0.0% | 0.0% |

Strata are keyword queries and a label can be returned by two queries: the overall count is deduplicated, the stratum counts are not.
descriptive_high_percent_dv is descriptive only and is not a violation: a high percentage of the daily value is not a safety finding (AP-M35). The toxicological indicators compare daily amounts with adult upper levels.
Aggregated statistics only: no brand and no product is named. The detectors are stated rules, not judgments.
