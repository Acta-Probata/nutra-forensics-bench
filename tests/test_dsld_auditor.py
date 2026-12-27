
from nutra_forensics.dsld.auditor import (
    audit_label,
    audit_labels,
    capsule_mass_per_capsule,
    detect_capsule_breach,
    detect_extraction_ratio,
    detect_mega_dose,
    detect_proprietary_blend,
    write_report,
)


def _label(rows, capsules_per_serving=2, state="Capsule"):
    return {
        "id": 1,
        "physicalState": {"langualCodeDescription": state},
        "productType": {"langualCodeDescription": "Other Combinations"},
        "servingSizes": [{"minQuantity": capsules_per_serving, "maxQuantity": capsules_per_serving, "unit": "Capsule(s)"}],
        "ingredientRows": rows,
    }


def _row(name, mg=None, notes="", percent=None):
    quantity = []
    if mg is not None:
        quantity = [{"quantity": mg, "unit": "mg", "dailyValueTargetGroup": ([{"percent": percent}] if percent is not None else [])}]
    return {"name": name, "notes": notes, "quantity": quantity, "forms": []}


def test_proprietary_blend_detected():
    label = _label([_row("Proprietary Blend", 500)])
    assert detect_proprietary_blend(label) is True
    label2 = _label([_row("Botanical Blend")])
    assert detect_proprietary_blend(label2) is True
    label3 = _label([_row("Magnesium bisglycinate", 400)])
    assert detect_proprietary_blend(label3) is False


def test_extraction_ratio_detected_without_titre():
    assert detect_extraction_ratio(_label([_row("Turmeric extract 10:1", 300)])) is True
    assert detect_extraction_ratio(_label([_row("Turmeric extract 10:1", 300, notes="standardised to 95% curcuminoids")])) is False
    assert detect_extraction_ratio(_label([_row("Magnesium bisglycinate", 400)])) is False


def test_capsule_capacity_breach():
    heavy = _label([_row("Magnesium bisglycinate", 1200), _row("Vitamin C", 1200)], capsules_per_serving=2)
    assert capsule_mass_per_capsule(heavy) == 1200.0
    assert detect_capsule_breach(heavy) is True
    normal = _label([_row("Magnesium bisglycinate", 800)], capsules_per_serving=2)
    assert detect_capsule_breach(normal) is False
    assert detect_capsule_breach(_label([_row("Magnesium", 2000)], state="Tablet or Pill")) is False


def test_mega_dose_percent_dv():
    assert detect_mega_dose(_label([_row("Vitamin B12", 1, percent=40000)])) is True
    assert detect_mega_dose(_label([_row("Vitamin B12", 1, percent=100)])) is False


def test_audit_labels_aggregates_with_ci():
    labels = [
        _label([_row("Proprietary Blend", 500)]),
        _label([_row("Magnesium bisglycinate", 400)]),
        _label([_row("Turmeric extract 10:1", 300)]),
    ]
    summary = audit_labels(labels)
    assert summary["n_labels"] == 3
    assert summary["overall"]["proprietary_blend"]["hits"] == 1
    low, high = summary["overall"]["proprietary_blend"]["ci95"]
    assert 0.0 <= low < high <= 1.0


def test_audit_label_fields():
    audit = audit_label(_label([_row("Proprietary Blend", 500)]))
    assert audit["label_id"] == 1
    assert audit["ingredient_rows"] == 1
    assert set(audit["flags"]) == {
        "proprietary_blend",
        "unstandardized_extraction_ratio",
        "capsule_capacity_breach",
        "mega_dose_percent_dv",
    }


def test_write_report_json_and_markdown(tmp_path):
    labels = [_label([_row("Proprietary Blend", 500)]), _label([_row("Magnesium bisglycinate", 400)])]
    summary = audit_labels(labels)
    payload = write_report(summary, str(tmp_path), meta={"filters": {"strata": ["magnesium"]}, "capture": {"magnesium": {"retrieved": 2}}})
    assert payload["n_labels"] == 2
    assert (tmp_path / "dsld_pilot_summary.json").exists()
    text = (tmp_path / "dsld_pilot_summary.md").read_text(encoding="utf-8")
    assert "| Detector | Hits | Prevalence | Wilson 95% CI |" in text
    assert "proprietary_blend" in text
    assert "brand" in payload["license_note"]
