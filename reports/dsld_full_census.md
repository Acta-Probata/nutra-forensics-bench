# NIH DSLD — full-archive census (on-market vs archived)

Generated: 2026-12-27T22:39:04Z
Archive: `DSLD-full-database-JSON.zip` — 584,344,994 bytes, sha256 `cac90002da672b891086780c0237f412eb7a402f0b730d178a0e53b1e9a2e9f1`,
release download timestamp inside the archive: 2026-01-10T18:08:23-05:00; 214,780 JSON members.
Labels read: 214,780 unique ids (0 duplicate member ids skipped).
On-market (offMarket = 0): 121,959 labels. Archived (offMarket = 1): 92,821 labels.

Cohorts: the primary cohort keeps active labels only (official NIH offMarket flag = 0); the second keeps every
unique label of the archive. Prevalences carry Wilson 95% intervals. Aggregated statistics only: no brand,
no product is named, and a detector is a stated rule, not a judgment.

## Primary cohort — on-market only

N = 121,959 labels.

| Detector | Role | Hits | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- | --- |
| proprietary_blend | violation_indicator | 12741 | 10.45% | 10.28% to 10.62% |
| unstandardized_extraction_ratio | violation_indicator | 6615 | 5.42% | 5.30% to 5.55% |
| descriptive_exceeds_size_00_standard_cap | descriptive_only | 4142 | 3.40% | 3.30% to 3.50% |
| hard_capsule_physical_breach | violation_indicator | 899 | 0.74% | 0.69% to 0.79% |
| descriptive_high_percent_dv | descriptive_only | 13942 | 11.43% | 11.25% to 11.61% |
| exceeds_efsa_ul_adult | toxicological_reference_exceedance | 9752 | 8.00% | 7.85% to 8.15% |
| exceeds_us_nams_ul_adult | toxicological_reference_exceedance | 4075 | 3.34% | 3.24% to 3.44% |
| mineral_salt_weight_undisclosed | documentary_indicator | 12813 | 10.51% | 10.34% to 10.68% |
| mineral_stoichiometry_breach | arithmetic_breach | 61 | 0.05% | 0.04% to 0.06% |

Upper-level screen (adults):

| Reference | Labels exceeding | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- |
| EFSA v11 tolerable upper intake level | 9752 | 8.00% | 7.85% to 8.15% |
| US NAM/IOM upper level | 4075 | 3.34% | 3.24% to 3.44% |

| Nutrient | EFSA hits | EFSA prevalence (Wilson 95% CI) | US hits | US prevalence (Wilson 95% CI) |
| --- | --- | --- | --- | --- |
| vitamin_b6 | 5134 | 4.21% (4.10% to 4.32%) | 254 | 0.21% (0.18% to 0.24%) |
| zinc | 1826 | 1.50% (1.43% to 1.57%) | 703 | 0.58% (0.54% to 0.62%) |
| vitamin_d | 1083 | 0.89% (0.84% to 0.94%) | 1083 | 0.89% (0.84% to 0.94%) |
| selenium | 216 | 0.18% (0.16% to 0.20%) | 118 | 0.10% (0.08% to 0.12%) |
| iron | 308 | 0.25% (0.23% to 0.28%) | 260 | 0.21% (0.19% to 0.24%) |
| folate | 268 | 0.22% (0.19% to 0.25%) | 268 | 0.22% (0.19% to 0.25%) |
| magnesium | 2586 | 2.12% (2.04% to 2.20%) | 1871 | 1.53% (1.47% to 1.60%) |

Mineral stoichiometry: 201 labels disclose a salt mass with the elemental mass; 61 labels show an arithmetic breach beyond the rounding margin.

## Full archive — all labels

N = 214,780 labels.

| Detector | Role | Hits | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- | --- |
| proprietary_blend | violation_indicator | 22252 | 10.36% | 10.23% to 10.49% |
| unstandardized_extraction_ratio | violation_indicator | 10766 | 5.01% | 4.92% to 5.11% |
| descriptive_exceeds_size_00_standard_cap | descriptive_only | 7904 | 3.68% | 3.60% to 3.76% |
| hard_capsule_physical_breach | violation_indicator | 1659 | 0.77% | 0.74% to 0.81% |
| descriptive_high_percent_dv | descriptive_only | 28005 | 13.04% | 12.90% to 13.18% |
| exceeds_efsa_ul_adult | toxicological_reference_exceedance | 20563 | 9.57% | 9.45% to 9.70% |
| exceeds_us_nams_ul_adult | toxicological_reference_exceedance | 8150 | 3.79% | 3.71% to 3.88% |
| mineral_salt_weight_undisclosed | documentary_indicator | 25750 | 11.99% | 11.85% to 12.13% |
| mineral_stoichiometry_breach | arithmetic_breach | 145 | 0.07% | 0.06% to 0.08% |

Upper-level screen (adults):

| Reference | Labels exceeding | Prevalence | Wilson 95% CI |
| --- | --- | --- | --- |
| EFSA v11 tolerable upper intake level | 20563 | 9.57% | 9.45% to 9.70% |
| US NAM/IOM upper level | 8150 | 3.79% | 3.71% to 3.88% |

| Nutrient | EFSA hits | EFSA prevalence (Wilson 95% CI) | US hits | US prevalence (Wilson 95% CI) |
| --- | --- | --- | --- | --- |
| vitamin_b6 | 11370 | 5.29% (5.20% to 5.39%) | 649 | 0.30% (0.28% to 0.33%) |
| zinc | 3868 | 1.80% (1.75% to 1.86%) | 1432 | 0.67% (0.63% to 0.70%) |
| vitamin_d | 1968 | 0.92% (0.88% to 0.96%) | 1968 | 0.92% (0.88% to 0.96%) |
| selenium | 551 | 0.26% (0.24% to 0.28%) | 289 | 0.13% (0.12% to 0.15%) |
| iron | 512 | 0.24% (0.22% to 0.26%) | 427 | 0.20% (0.18% to 0.22%) |
| folate | 549 | 0.26% (0.24% to 0.28%) | 549 | 0.26% (0.24% to 0.28%) |
| magnesium | 5718 | 2.66% (2.60% to 2.73%) | 4133 | 1.92% (1.87% to 1.98%) |

Mineral stoichiometry: 372 labels disclose a salt mass with the elemental mass; 145 labels show an arithmetic breach beyond the rounding margin.

## On-market cohorts by product type (top 8 by size)

| Product type | N | proprietary_blend | hard_capsule_physical_breach | exceeds_efsa_ul_adult | mineral_salt_weight_undisclosed |
| --- | --- | --- | --- | --- | --- |
| Other Combinations | 40749 | 15.8% | 1.2% | 15.5% | 21.0% |
| Botanical | 36274 | 11.7% | 0.6% | 0.1% | 0.1% |
| Non-Nutrient/Non-Botanical | 13933 | 6.3% | 0.4% | 0.2% | 0.2% |
| Botanical with Nutrients | 6472 | 14.9% | 1.1% | 11.6% | 20.8% |
| Vitamin | 6241 | 0.3% | 0.3% | 15.3% | 0.2% |
| Amino acid/Protein | 5421 | 1.5% | 0.5% | 0.6% | 0.6% |
| Fat/Fatty Acid | 4516 | 1.9% | 0.2% | 0.1% | 0.0% |
| Mineral | 4145 | 0.5% | 0.3% | 26.7% | 32.0% |

descriptive_high_percent_dv is descriptive only and is not a violation (AP-M35); the toxicological indicators compare
daily amounts with adult upper levels. The capsule pair separates the descriptive size 00 cap (760 mg) from the physical
ceiling of a size 000 capsule (1370 mg). Labels whose serving unit is not a capsule (Gram(s), Packet(s)) and macronutrient
rows are excluded from the capsule fill count.

