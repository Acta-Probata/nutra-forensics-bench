from nutra_forensics.dsld.auditor import (
    DETECTORS,
    DETECTOR_META,
    EFSA_UL_ADULT,
    SIZE_000_HARD_CAP_MG,
    SIZE_00_STANDARD_CAP_MG,
    audit_label,
    audit_labels,
    capsule_mass_per_capsule,
    detect_capsule_above_size_00_cap,
    detect_capsule_breach,
    detect_hard_capsule_breach,
    detect_descriptive_high_percent_dv,
    detect_exceeds_efsa_ul,
    detect_exceeds_us_ul,
    detect_extraction_ratio,
    detect_proprietary_blend,
    detect_salt_weight_undisclosed,
    mineral_pairs,
    nutrient_daily_amounts,
    stoichiometry_violations,
    ul_exceedances,
    write_report,
)


def _label(rows, capsules_per_serving=2, state="Capsule", daily_servings=1):
    return {
        "id": 1,
        "physicalState": {"langualCodeDescription": state},
        "productType": {"langualCodeDescription": "Other Combinations"},
        "servingSizes": [
            {
                "minQuantity": capsules_per_serving,
                "maxQuantity": capsules_per_serving,
                "minDailyServings": daily_servings,
                "maxDailyServings": daily_servings,
                "unit": "Capsule(s)",
            }
        ],
        "ingredientRows": rows,
    }


def _row(name, mg=None, notes="", percent=None, unit="mg", forms=None, nested=None):
    quantity = []
    if mg is not None:
        quantity = [{"quantity": mg, "unit": unit, "dailyValueTargetGroup": ([{"percent": percent}] if percent is not None else [])}]
    return {"name": name, "notes": notes, "quantity": quantity, "forms": forms or [], "nestedRows": nested or []}


def test_proprietary_blend_detected():
    assert detect_proprietary_blend(_label([_row("Proprietary Blend", 500)])) is True
    assert detect_proprietary_blend(_label([_row("Botanical Blend")])) is True
    assert detect_proprietary_blend(_label([_row("Magnesium bisglycinate", 400)])) is False


def test_gram_unit_is_counted_as_mass():
    # a blend whose mass is printed in grams is quantified, so it is no longer an undisclosed blend mass
    assert detect_proprietary_blend(_label([_row("Herbal Blend", 5, unit="Gram(s)")])) is False


def test_extraction_ratio_detected_without_titre():
    assert detect_extraction_ratio(_label([_row("Turmeric extract 10:1", 300)])) is True
    assert detect_extraction_ratio(_label([_row("Turmeric extract 10:1", 300, notes="standardised to 95% curcuminoids")])) is False
    assert detect_extraction_ratio(_label([_row("Magnesium bisglycinate", 400)])) is False


def test_capsule_indicators_are_split_between_descriptive_and_physical():
    assert SIZE_00_STANDARD_CAP_MG == 760.0
    assert SIZE_000_HARD_CAP_MG == 1370.0
    assert DETECTOR_META["descriptive_exceeds_size_00_standard_cap"]["role"] == "descriptive_only"
    assert DETECTOR_META["hard_capsule_physical_breach"]["role"] == "violation_indicator"

    # 1200 mg per capsule: above the size 00 standard cap, inside the physical capacity of a size 000 capsule
    heavy = _label([_row("Magnesium bisglycinate", 1200), _row("Vitamin C", 1200)], capsules_per_serving=2)
    assert capsule_mass_per_capsule(heavy) == 1200.0
    assert detect_capsule_above_size_00_cap(heavy) is True
    assert detect_hard_capsule_breach(heavy) is False

    # 1500 mg per capsule: above 1370 mg, impossible for any two-piece capsule at 1.00 g/mL
    impossible = _label([_row("Magnesium bisglycinate", 3000)], capsules_per_serving=2)
    assert detect_hard_capsule_breach(impossible) is True
    assert detect_capsule_breach(impossible) is True

    # 700 mg per capsule sits inside the size 00 standard window (522.5 to 760 mg)
    assert detect_capsule_above_size_00_cap(_label([_row("Magnesium bisglycinate", 1400)], capsules_per_serving=2)) is False
    # a softgel is not a two-piece capsule: no fill verdict applies to the soft shell
    softgel = _label([_row("Fish oil", 2100)], capsules_per_serving=1, state="Softgel Capsule")
    softgel["servingSizes"][0]["unit"] = "Softgel(s)"
    assert capsule_mass_per_capsule(softgel) is None
    assert detect_capsule_above_size_00_cap(softgel) is False
    assert detect_hard_capsule_breach(softgel) is False
    # a tablet is not a hard capsule
    assert detect_capsule_above_size_00_cap(_label([_row("Magnesium", 3000)], state="Tablet or Pill")) is False
    assert detect_hard_capsule_breach(_label([_row("Magnesium", 3000)], state="Tablet or Pill")) is False


def test_high_percent_dv_is_descriptive_only():
    assert detect_descriptive_high_percent_dv(_label([_row("Vitamin B12", 1, unit="mcg", percent=40000)])) is True
    assert DETECTOR_META["descriptive_high_percent_dv"]["role"] == "descriptive_only"
    # a 40000% DV of vitamin B12 is not a toxicological exceedance: B12 has no upper level
    assert detect_exceeds_efsa_ul(_label([_row("Vitamin B12", 1, unit="mcg", percent=40000)])) is False
    source = open("src/nutra_forensics/dsld/auditor.py", encoding="utf-8").read()
    assert "descriptive only" in source
    assert "AP-M35" in source


def test_efsa_ul_exceedance_is_a_toxicological_indicator_not_a_percent():
    label = _label([_row("Vitamin B6", 200, percent=14285)])
    assert detect_exceeds_efsa_ul(label) is True
    assert detect_exceeds_us_ul(label) is True
    assert detect_descriptive_high_percent_dv(label) is True


def test_transatlantic_gap_between_efsa_and_us_tables():
    # 50 mg of vitamin B6: above the EFSA upper level (12 mg), below the US upper level (100 mg)
    label = _label([_row("Vitamin B6", 50)])
    assert detect_exceeds_efsa_ul(label) is True
    assert detect_exceeds_us_ul(label) is False
    # 30 mg of zinc: above EFSA (25 mg), below US (40 mg)
    zinc = _label([_row("Zinc", 30)])
    assert detect_exceeds_efsa_ul(zinc) is True
    assert detect_exceeds_us_ul(zinc) is False


def test_iu_conversion_for_vitamin_d():
    # 4000 IU per day = 100 ug, exactly at the EFSA upper level; 5000 IU = 125 ug is above it
    at_limit = _label([_row("Vitamin D", 4000, unit="IU")])
    above = _label([_row("Vitamin D", 5000, unit="IU")])
    assert nutrient_daily_amounts(at_limit)["vitamin_d"] == 100.0
    assert detect_exceeds_efsa_ul(at_limit) is False
    assert nutrient_daily_amounts(above)["vitamin_d"] == 125.0
    assert detect_exceeds_efsa_ul(above) is True


def test_daily_servings_multiplies_the_row_amount():
    label = _label([_row("Zinc", 15)], daily_servings=2)
    assert nutrient_daily_amounts(label)["zinc"] == 30.0
    assert detect_exceeds_efsa_ul(label) is True
    assert ul_exceedances(label, EFSA_UL_ADULT)["zinc"]["ul"] == 25.0


def test_mineral_salt_weight_undisclosed():
    assert detect_salt_weight_undisclosed(_label([_row("Magnesium", 100, forms=[{"name": "Magnesium Citrate"}])])) is True
    with_nested_mass = _label(
        [_row("Magnesium", 26, forms=[{"name": "Magnesium Glycinate"}], nested=[_row("Magnesium Glycinate", 200)])]
    )
    assert detect_salt_weight_undisclosed(with_nested_mass) is False
    assert detect_salt_weight_undisclosed(_label([_row("Vitamin C", 500)])) is False


def test_stoichiometry_breach_detects_an_impossible_ratio():
    # calcium citrate at 300 mg cannot supply 118 mg of elemental calcium (21.08% at most)
    label = _label([_row("Calcium", 118, nested=[_row("Calcium Citrate", 300)])])
    pairs = mineral_pairs(label)
    assert pairs and pairs[0]["salt"] == "calcium citrate"
    violations = stoichiometry_violations(label)
    assert violations and violations[0]["ceiling_percent"] == 21.08
    assert "malate" not in violations[0]["salt"]


def test_di_magnesium_malate_is_accepted_up_to_23_percent():
    legitimate = _label([_row("Magnesium", 220, nested=[_row("Di-Magnesium Malate", 1000)])])
    assert stoichiometry_violations(legitimate) == []
    beyond = _label([_row("Magnesium", 260, nested=[_row("Di-Magnesium Malate", 1000)])])
    assert stoichiometry_violations(beyond) != []


def test_glycinate_ratio_within_the_rounding_margin():
    # 26 mg elemental for 200 mg of magnesium glycinate = 13%, below 14.10% x 1.15
    label = _label([_row("Magnesium", 26, nested=[_row("Magnesium Glycinate", 200)])])
    assert stoichiometry_violations(label) == []


def test_audit_label_fields():
    audit = audit_label(_label([_row("Proprietary Blend", 500)]))
    assert audit["label_id"] == 1
    assert audit["ingredient_rows"] == 1
    assert set(audit["flags"]) == set(DETECTORS)
    assert len(DETECTORS) == 9
    assert "efsa_exceedances" in audit and "us_exceedances" in audit


def test_audit_labels_aggregates_with_ci_and_roles():
    labels = [
        _label([_row("Proprietary Blend", 500)]),
        _label([_row("Magnesium bisglycinate", 400)]),
        _label([_row("Turmeric extract 10:1", 300)]),
    ]
    summary = audit_labels(labels)
    assert summary["n_labels"] == 3
    assert summary["overall"]["proprietary_blend"]["hits"] == 1
    assert summary["overall"]["proprietary_blend"]["role"] == "violation_indicator"
    assert summary["overall"]["descriptive_high_percent_dv"]["role"] == "descriptive_only"
    low, high = summary["overall"]["proprietary_blend"]["ci95"]
    assert 0.0 <= low < high <= 1.0
    assert "efsa_ul_adult" in summary["toxicological_screen"]
    assert "mineral_screen" in summary


def test_write_report_json_and_markdown(tmp_path):
    labels = [
        _label([_row("Proprietary Blend", 500)]),
        _label([_row("Vitamin B6", 200)]),
        _label([_row("Magnesium", 100, forms=[{"name": "Magnesium Citrate"}])]),
    ]
    summary = audit_labels(labels)
    payload = write_report(
        summary, str(tmp_path), meta={"filters": {"strata": ["magnesium"]}, "capture": {"magnesium": {"retrieved": 3}}}
    )
    assert payload["n_labels"] == 3
    assert (tmp_path / "dsld_pilot_summary.json").exists()
    text = (tmp_path / "dsld_pilot_summary.md").read_text(encoding="utf-8")
    assert "| Detector | Role | Spec | Hits | Prevalence | Wilson 95% CI |" in text
    assert "descriptive_only" in text
    assert "EFSA v11 tolerable upper intake level" in text
    assert "US NAM/IOM upper level" in text
    assert "Mineral stoichiometry" in text
    assert "brand" in payload["license_note"]


def test_capsule_count_ignores_labels_whose_serving_unit_is_not_a_capsule():
    powder_serving = _label([_row("Lion's mane powder", 2000)], capsules_per_serving=1)
    powder_serving["servingSizes"][0]["unit"] = "Gram(s)"
    assert capsule_mass_per_capsule(powder_serving) is None
    assert detect_hard_capsule_breach(powder_serving) is False

    packet = _label([_row("Blend", 3000)], capsules_per_serving=1)
    packet["servingSizes"][0]["unit"] = "Packet(s)"
    assert capsule_mass_per_capsule(packet) is None
    assert detect_capsule_above_size_00_cap(packet) is False


def test_capsule_count_ignores_macronutrient_rows_of_a_mislabelled_powder():
    label = _label(
        [
            _row("Total Carbohydrates", 80, unit="Gram(s)"),
            _row("Protein", 9.8, unit="Gram(s)"),
            _row("Energy", 1680, unit="kJ"),
            _row("Magnesium bisglycinate", 600),
        ],
        capsules_per_serving=1,
    )
    assert capsule_mass_per_capsule(label) == 600.0
    label["ingredientRows"][0]["category"] = "sugar"
    assert capsule_mass_per_capsule(label) == 600.0
