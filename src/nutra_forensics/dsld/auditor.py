"""Deterministic macro-audit of public NIH DSLD labels.

Each detector is a stated rule over the label JSON, with an explicit role:

* ``proprietary_blend`` (AP-M01) — violation indicator: an ingredient row named as a blend, or a
  blend row carrying no quantified mass;
* ``unstandardized_extraction_ratio`` (AP-M07) — violation indicator: an ``X:1`` ratio with no
  quantified marker titre in the same row;
* ``descriptive_exceeds_size_00_standard_cap`` (AP-M02) — **descriptive only**: a capsule label whose
  counted powder mass per capsule is above 760 mg, the top of the size 00 window at 0.80 g/mL. The label
  does not print the capsule size nor the tapped density, so the figure can be legitimate in a size 000
  capsule or with a dense mineral powder;
* ``hard_capsule_physical_breach`` (AP-M02) — violation indicator: a capsule label whose counted powder
  mass per capsule exceeds 1370 mg, the capacity of a size 000 two-piece capsule (1.37 mL) even at a
  bulk density of 1.00 g/mL;
* ``descriptive_high_percent_dv`` (AP-M35) — **descriptive only**: an ingredient row at or above
  1000% of the daily value. AP-M35 shows that a high percentage is not a violation in itself
  (vitamin B12 has no upper level, 1000% of vitamin D3 stays below the EFSA upper level);
* ``exceeds_efsa_ul_adult`` (AP-M35) — toxicological reference exceedance: the daily amount of a
  nutrient, normalised to mg or ug, exceeds the EFSA tolerable upper intake level of adults;
* ``exceeds_us_nams_ul_adult`` (AP-M35) — the same comparison against the US NAM/IOM upper levels,
  reported only to show the transatlantic gap;
* ``mineral_salt_weight_undisclosed`` (AP-M03) — documentary indicator: the label names a mineral
  salt (a chelate or an inorganic salt) and states the elemental amount, but never the mass of the
  compound, so stoichiometry cannot be checked by the reader;
* ``mineral_stoichiometry_breach`` (AP-M03, AP-M08) — arithmetic breach: the label discloses both
  the compound mass and the elemental mass and the ratio exceeds the anhydrous ceiling of the
  matched salt by more than 15% (rounding margin). Di-magnesium malate is accepted up to 23% Mg.

Aggregated statistics only: no brand and no product is named in the report.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import threading
import zipfile
from typing import Any, Iterable, Sequence

from ..metrics import wilson_ci_95

RATIO_PATTERN = re.compile(r"\b(\d{1,3})\s*:\s*1\b")
MASS_TO_MG = {"mg": 1.0, "mcg": 0.001, "ug": 0.001, "µg": 0.001, "g": 1000.0, "gram": 1000.0, "grams": 1000.0, "gram(s)": 1000.0}
IU_PER_UG_VITAMIN_D = 40.0
UG_RE_PER_IU_RETINOL = 0.3

# ---------------------------------------------------------------------------
# Upper levels (EFSA v11, August 2025; US NAM/IOM). Only nutrients with a numeric
# tolerable upper intake level or safe level for adults are screened.
# ---------------------------------------------------------------------------

EFSA_UL_ADULT = {
    "vitamin_b6": {"label": "Vitamin B6", "ul": 12.0, "unit": "mg", "aliases": ("vitamin b6", "pyridoxine")},
    "zinc": {"label": "Zinc", "ul": 25.0, "unit": "mg", "aliases": ("zinc",)},
    "vitamin_d": {"label": "Vitamin D3", "ul": 100.0, "unit": "ug", "aliases": ("vitamin d", "vitamin d3", "cholecalciferol")},
    "selenium": {"label": "Selenium", "ul": 255.0, "unit": "ug", "aliases": ("selenium",)},
    "iron": {"label": "Iron", "ul": 40.0, "unit": "mg", "aliases": ("iron",)},
    "folate": {"label": "Folate (added folic acid)", "ul": 1000.0, "unit": "ug", "aliases": ("folate", "folic acid")},
    "magnesium": {"label": "Magnesium (supplemental)", "ul": 250.0, "unit": "mg", "aliases": ("magnesium",)},
}

US_NAM_UL_ADULT = {
    "vitamin_b6": {"ul": 100.0, "unit": "mg"},
    "zinc": {"ul": 40.0, "unit": "mg"},
    "vitamin_d": {"ul": 100.0, "unit": "ug"},
    "selenium": {"ul": 400.0, "unit": "ug"},
    "iron": {"ul": 45.0, "unit": "mg"},
    "folate": {"ul": 1000.0, "unit": "ug"},
    "magnesium": {"ul": 350.0, "unit": "mg"},
}

# Salt names as printed on labels, mapped to the anhydrous elemental share of AP-M08.
SALT_PERCENT = {
    "magnesium bisglycinate": 14.10,
    "magnesium glycinate": 14.10,
    "magnesium oxide": 60.30,
    "magnesium citrate": 16.16,
    "trimagnesium dicitrate": 16.16,
    "magnesium hydrogen citrate": 11.34,
    "magnesium malate": 15.54,
    "monomagnesium malate": 15.54,
    "di-magnesium malate": 22.05,
    "dimagnesium malate": 22.05,
    "zinc bisglycinate": 30.62,
    "zinc glycinate": 30.62,
    "zinc gluconate": 14.35,
    "zinc picolinate": 21.12,
    "zinc oxide": 80.34,
    "calcium carbonate": 40.04,
    "calcium citrate": 21.08,
}

DIMAGNESIUM_MALATE_CEILING = 23.0
ROUNDING_MARGIN = 1.15
MINERAL_ELEMENTS = ("magnesium", "zinc", "calcium", "iron", "selenium", "copper", "manganese", "chromium", "potassium", "iodine")

STRATA = [
    {"id": "magnesium", "query": "magnesium", "label": "Magnesium products"},
    {"id": "multivitamin", "query": "multivitamin", "label": "Multivitamins"},
    {"id": "longevity_nad", "query": "nicotinamide", "label": "Longevity NAD precursors (NMN, NR, resveratrol, PQQ)"},
    {"id": "greens_powders", "query": "greens powder", "label": "Greens powders"},
    {"id": "mushroom_extracts", "query": "mushroom extract", "label": "Mushroom extracts"},
]

DETECTOR_META = {
    "proprietary_blend": {"spec": "AP-M01", "role": "violation_indicator"},
    "unstandardized_extraction_ratio": {"spec": "AP-M07", "role": "violation_indicator"},
    "descriptive_exceeds_size_00_standard_cap": {"spec": "AP-M02", "role": "descriptive_only"},
    "hard_capsule_physical_breach": {"spec": "AP-M02", "role": "violation_indicator"},
    "descriptive_high_percent_dv": {"spec": "AP-M35", "role": "descriptive_only"},
    "exceeds_efsa_ul_adult": {"spec": "AP-M35", "role": "toxicological_reference_exceedance"},
    "exceeds_us_nams_ul_adult": {"spec": "AP-M35", "role": "toxicological_reference_exceedance"},
    "mineral_salt_weight_undisclosed": {"spec": "AP-M03", "role": "documentary_indicator"},
    "mineral_stoichiometry_breach": {"spec": "AP-M03, AP-M08", "role": "arithmetic_breach"},
}


# ---------------------------------------------------------------------------
# Row helpers
# ---------------------------------------------------------------------------


def _rows(label: dict):
    return [row for row in (label.get("ingredientRows") or []) if isinstance(row, dict)]


def _nested(row: dict):
    return [item for item in (row.get("nestedRows") or []) if isinstance(item, dict)]


def _row_text(row: dict) -> str:
    parts = [row.get("name") or "", row.get("notes") or "", row.get("description") or ""]
    parts.extend((form or {}).get("name") or "" for form in row.get("forms") or [])
    return " ".join(part for part in parts if isinstance(part, str)).lower()


def _row_mass_mg(row: dict) -> float | None:
    total = None
    for quantity in row.get("quantity") or []:
        unit = str(quantity.get("unit") or "").lower()
        value = quantity.get("quantity")
        if isinstance(value, (int, float)) and unit in MASS_TO_MG:
            total = (total or 0.0) + float(value) * MASS_TO_MG[unit]
    return total


def _name(row: dict) -> str:
    return str(row.get("name") or "").strip().lower()


def _daily_servings(label: dict) -> float:
    servings = label.get("servingSizes") or []
    if servings and isinstance(servings[0], dict):
        for key in ("minDailyServings", "maxDailyServings"):
            value = servings[0].get(key)
            if isinstance(value, (int, float)) and value > 0:
                return float(value)
    return 1.0


# ---------------------------------------------------------------------------
# Nutrient normalisation and upper-level screening (AP-M35)
# ---------------------------------------------------------------------------


def _nutrient_key(row: dict) -> str | None:
    name = _name(row)
    if not name:
        return None
    for key, spec in EFSA_UL_ADULT.items():
        for alias in spec["aliases"]:
            if name == alias or name.startswith(alias + " ") or name == alias + "(":
                return key
    return None


def _row_daily_amount(row: dict, nutrient: str, servings: float) -> float | None:
    """Daily amount of the nutrient in the canonical unit of its upper-level table."""
    target_unit = EFSA_UL_ADULT[nutrient]["unit"]
    amounts = []
    for quantity in row.get("quantity") or []:
        unit = str(quantity.get("unit") or "").strip().lower()
        value = quantity.get("quantity")
        if not isinstance(value, (int, float)):
            continue
        if unit == "iu":
            if nutrient == "vitamin_d":
                amounts.append(value * servings / IU_PER_UG_VITAMIN_D)
            continue
        if unit not in MASS_TO_MG:
            continue
        milligram = value * MASS_TO_MG[unit]
        amount = milligram if target_unit == "mg" else milligram * 1000.0
        amounts.append(amount * servings)
    return sum(amounts) if amounts else None


def nutrient_daily_amounts(label: dict) -> dict:
    """Return {nutrient_key: daily_amount} in the canonical unit of the upper-level table."""
    servings = _daily_servings(label)
    totals: dict[str, float] = {}
    for row in _rows(label):
        key = _nutrient_key(row)
        if key is None:
            continue
        amount = _row_daily_amount(row, key, servings)
        if amount is None:
            continue
        totals[key] = round(totals.get(key, 0.0) + amount, 3)
    return totals


def ul_exceedances(label: dict, table: dict) -> dict:
    """Return {nutrient_key: {'daily', 'ul', 'ratio', 'unit'}} for the adult reference exceedances."""
    amounts = nutrient_daily_amounts(label)
    exceedances = {}
    for key, amount in amounts.items():
        spec = table.get(key)
        if not spec:
            continue
        limit = spec["ul"]
        if amount > limit:
            exceedances[key] = {
                "daily": round(amount, 2),
                "ul": limit,
                "ratio": round(amount / limit, 2),
                "unit": spec["unit"],
            }
    return exceedances


def detect_descriptive_high_percent_dv(label: dict) -> bool:
    for row in _rows(label):
        for quantity in row.get("quantity") or []:
            for target in quantity.get("dailyValueTargetGroup") or []:
                percent = target.get("percent")
                if isinstance(percent, (int, float)) and percent >= 1000:
                    return True
    return False


def detect_exceeds_efsa_ul(label: dict) -> bool:
    return bool(ul_exceedances(label, EFSA_UL_ADULT))


def detect_exceeds_us_ul(label: dict) -> bool:
    return bool(ul_exceedances(label, US_NAM_UL_ADULT))


# ---------------------------------------------------------------------------
# Mineral stoichiometry (AP-M03, AP-M08)
# ---------------------------------------------------------------------------


def _salt_percent(text: str) -> float | None:
    for name in sorted(SALT_PERCENT, key=len, reverse=True):
        if name in text:
            return SALT_PERCENT[name]
    return None


def mineral_pairs(label: dict):
    """Collect salt, compound mass and elemental mass triples where both masses are disclosed."""
    pairs = []
    for row in _rows(label):
        name = _name(row)
        if not any(element in name for element in MINERAL_ELEMENTS):
            continue
        elemental = _row_mass_mg(row)
        if not elemental:
            continue
        for nested in _nested(row):
            nested_name = _name(nested)
            percent = _salt_percent(nested_name)
            compound_mass = _row_mass_mg(nested)
            if percent and compound_mass and compound_mass > 0:
                pairs.append(
                    {"salt": nested_name, "compound_mg": compound_mass, "elemental_mg": elemental, "percent": percent}
                )
    return pairs


def mineral_salt_forms(label: dict) -> list:
    """Salt names declared on a mineral row, with the disclosure status of the compound mass."""
    forms = []
    for row in _rows(label):
        name = _name(row)
        if not any(element in name for element in MINERAL_ELEMENTS):
            continue
        for form in row.get("forms") or []:
            form_name = str((form or {}).get("name") or "").strip().lower()
            if form_name and _salt_percent(form_name):
                forms.append({"salt": form_name, "disclosed_mass": False})
        for nested in _nested(row):
            nested_name = _name(nested)
            if _salt_percent(nested_name):
                forms.append({"salt": nested_name, "disclosed_mass": bool(_row_mass_mg(nested))})
    return forms


def detect_salt_weight_undisclosed(label: dict) -> bool:
    """A mineral salt is named while no compound mass is disclosed for it."""
    forms = mineral_salt_forms(label)
    if not forms:
        return False
    return not any(entry["disclosed_mass"] for entry in forms)


def stoichiometry_violations(label: dict) -> list:
    """Pairs whose elemental share exceeds the salt ceiling beyond the rounding margin."""
    violations = []
    for pair in mineral_pairs(label):
        ratio = 100.0 * pair["elemental_mg"] / pair["compound_mg"]
        if "malate" in pair["salt"] and ratio <= DIMAGNESIUM_MALATE_CEILING:
            continue  # legitimate di-magnesium malate (CAS 671197-50-5), accepted to 23% Mg
        if ratio > pair["percent"] * ROUNDING_MARGIN:
            violations.append({"salt": pair["salt"], "ratio": round(ratio, 2), "ceiling_percent": pair["percent"]})
    return violations


# ---------------------------------------------------------------------------
# Blend, extraction ratio and capsule fill
# ---------------------------------------------------------------------------


def detect_proprietary_blend(label: dict) -> bool:
    for row in _rows(label):
        text = _row_text(row)
        if "proprietary blend" in text:
            return True
        if "blend" in text and _row_mass_mg(row) is None:
            return True
    return False


def detect_extraction_ratio(label: dict) -> bool:
    for row in _rows(label):
        text = _row_text(row)
        if RATIO_PATTERN.search(text) and "%" not in text:
            return True
    return False


# Rows that describe the food matrix (macronutrients) rather than the capsule fill: a powder label
# mis-declared as Capsule prints Protein 9.8 g or Total Carbohydrates 80 g, which are not shell content.
NON_FILL_CATEGORIES = {"protein", "fat", "sugar", "sugars", "carbohydrate", "carbohydrates", "energy"}
NON_FILL_NAME = re.compile(r"^(calories|energy|protein|total fat|total carbohydrate|total carbohydrates|total sugars?|dietary fiber|fiber)\b")


def capsule_mass_per_capsule(label: dict):
    """Mass per unit of a two-piece hard capsule. Softgels and liquids are excluded: the AP-M02 fill
    window describes a hard shell, not a soft gelatin or starch shell. A label whose serving unit is
    not a capsule (Gram(s), Packet(s), Tablet(s)) is not a capsule product, whatever its physical
    state says, so it is excluded as well."""
    state = ((label.get("physicalState") or {}).get("langualCodeDescription") or "").lower()
    if "capsule" not in state or "softgel" in state:
        return None
    servings = label.get("servingSizes") or []
    capsules_per_serving = None
    if servings and isinstance(servings[0], dict):
        unit = str(servings[0].get("unit") or "").lower()
        if "capsule" not in unit or "softgel" in unit:
            return None
        capsules_per_serving = servings[0].get("minQuantity") or servings[0].get("maxQuantity")
    if not capsules_per_serving:
        return None
    total = 0.0
    for row in _rows(label):
        category = str(row.get("category") or "").strip().lower()
        if category in NON_FILL_CATEGORIES:
            continue
        if NON_FILL_NAME.match(_name(row)):
            continue
        mass = _row_mass_mg(row)
        if mass:
            total += mass
    if total <= 0:
        return None
    return total / float(capsules_per_serving)


SIZE_00_STANDARD_CAP_MG = 760.0  # 0.95 mL x 0.80 g/mL, top of the standard density band
SIZE_000_HARD_CAP_MG = 1370.0  # 1.37 mL x 1.00 g/mL, absolute capacity of a size 000 two-piece capsule


def detect_capsule_above_size_00_cap(label: dict) -> bool:
    """Descriptive only: above 760 mg per capsule, which the label cannot justify without its size and density."""
    per_capsule = capsule_mass_per_capsule(label)
    return bool(per_capsule is not None and per_capsule > SIZE_00_STANDARD_CAP_MG)


def detect_hard_capsule_breach(label: dict) -> bool:
    """Above the physical capacity of a size 000 capsule at 1.00 g/mL: impossible as declared."""
    per_capsule = capsule_mass_per_capsule(label)
    return bool(per_capsule is not None and per_capsule > SIZE_000_HARD_CAP_MG)


def detect_capsule_breach(label: dict) -> bool:
    """Backward-compatible alias of the hard physical breach."""
    return detect_hard_capsule_breach(label)


DETECTORS = {
    "proprietary_blend": detect_proprietary_blend,
    "unstandardized_extraction_ratio": detect_extraction_ratio,
    "descriptive_exceeds_size_00_standard_cap": detect_capsule_above_size_00_cap,
    "hard_capsule_physical_breach": detect_hard_capsule_breach,
    "descriptive_high_percent_dv": detect_descriptive_high_percent_dv,
    "exceeds_efsa_ul_adult": detect_exceeds_efsa_ul,
    "exceeds_us_nams_ul_adult": detect_exceeds_us_ul,
    "mineral_salt_weight_undisclosed": detect_salt_weight_undisclosed,
    "mineral_stoichiometry_breach": lambda label: bool(stoichiometry_violations(label)),
}


def audit_label(label: dict) -> dict:
    """Return the detector booleans and the per-nutrient exceedances for one label."""
    return {
        "label_id": label.get("id"),
        "product_type": (label.get("productType") or {}).get("langualCodeDescription"),
        "physical_state": (label.get("physicalState") or {}).get("langualCodeDescription"),
        "ingredient_rows": len(_rows(label)),
        "flags": {name: bool(func(label)) for name, func in DETECTORS.items()},
        "efsa_exceedances": ul_exceedances(label, EFSA_UL_ADULT),
        "us_exceedances": ul_exceedances(label, US_NAM_UL_ADULT),
        "mineral_pairs": len(mineral_pairs(label)),
    }


# ---------------------------------------------------------------------------
# Aggregation and report
# ---------------------------------------------------------------------------


def _prevalence(hits: int, total: int):
    low, high = wilson_ci_95(hits, total) if total else (0.0, 1.0)
    return {"hits": hits, "prevalence": (hits / total) if total else None, "ci95": [round(low, 4), round(high, 4)]}


def summarise(audits: Sequence[dict], strata_map: dict | None = None) -> dict:
    """Aggregate prevalence with Wilson 95% intervals, per detector, per stratum and per nutrient."""

    def block(rows):
        total = len(rows)
        result = {"n": total}
        for name in DETECTORS:
            entry = _prevalence(sum(1 for row in rows if row["flags"][name]), total)
            entry.update(DETECTOR_META[name])
            result[name] = entry
        return result

    def ul_block(rows, key):
        by_nutrient = {}
        for nutrient in EFSA_UL_ADULT:
            hits = sum(1 for row in rows if nutrient in row[key])
            if hits:
                by_nutrient[nutrient] = _prevalence(hits, len(rows))
        labels = sum(1 for row in rows if row[key])
        return {"labels_exceeding": _prevalence(labels, len(rows)), "by_nutrient": by_nutrient}

    summary = {
        "n_labels": len(audits),
        "detector_meta": DETECTOR_META,
        "overall": block(audits),
        "toxicological_screen": {
            "efsa_ul_adult": ul_block(audits, "efsa_exceedances"),
            "us_nams_ul_adult": ul_block(audits, "us_exceedances"),
            "note": (
                "descriptive_high_percent_dv is descriptive only: AP-M35 shows that a high percentage of the daily "
                "value is not a violation in itself. The toxicological indicators compare the daily amount with the "
                "adult upper level, and a reference exceedance is not a legal breach."
            ),
        },
        "mineral_screen": {
            "labels_with_disclosed_salt_pair": sum(1 for row in audits if row["mineral_pairs"] > 0),
            "labels_with_stoichiometry_breach": sum(1 for row in audits if row["flags"]["mineral_stoichiometry_breach"]),
        },
        "by_stratum": {},
    }
    if strata_map:
        for stratum, rows in strata_map.items():
            summary["by_stratum"][stratum] = block(rows)
    return summary


def audit_labels(labels: Iterable[dict], strata_map_labels: dict | None = None) -> dict:
    audits = [audit_label(label) for label in labels]
    strata_map = None
    if strata_map_labels:
        strata_map = {}
        by_id = {audit["label_id"]: audit for audit in audits}
        for stratum, label_ids in strata_map_labels.items():
            strata_map[stratum] = [by_id[label_id] for label_id in label_ids if label_id in by_id]
    return summarise(audits, strata_map)


def write_report(summary: dict, out_dir: str, meta: dict | None = None, stem: str = "dsld_pilot_summary"):
    """Write the JSON and Markdown summary with capture date and filters."""
    os.makedirs(out_dir, exist_ok=True)
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "NIH Office of Dietary Supplements — Dietary Supplement Label Database (DSLD) API v9",
        "source_url": "https://api.ods.od.nih.gov/dsld/v9/",
        "license_note": "Public domain data published by NIH ODS; aggregated statistics only, no brand named.",
        "filters": (meta or {}).get("filters", {}),
        "capture": (meta or {}).get("capture", {}),
        "label_sources": (meta or {}).get("label_sources", {}),
        "bulk_zip": (meta or {}).get("bulk_zip"),
        **summary,
    }
    with open(os.path.join(out_dir, f"{stem}.json"), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)

    lines = [
        "# NIH DSLD macro-audit — summary",
        "",
        f"Generated: {payload['generated_at']}",
        f"Labels analysed: {payload['n_labels']}",
        (
            f"Sources: {payload['label_sources'].get('cache', 0)} labels from the API v9 disk cache, "
            f"{payload['label_sources'].get('bulk', 0)} from the official full-database archive ({payload.get('bulk_zip') or 'n/a'}), "
            f"{payload['label_sources'].get('api', 0)} read live from API v9."
        ),
        "",
        "| Detector | Role | Spec | Hits | Prevalence | Wilson 95% CI |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, entry in payload["overall"].items():
        if name == "n":
            continue
        prevalence = "n/a" if entry["prevalence"] is None else f"{entry['prevalence'] * 100:.1f}%"
        lines.append(
            f"| {name} | {entry['role']} | {entry['spec']} | {entry['hits']} | {prevalence} | "
            f"{entry['ci95'][0] * 100:.1f}% to {entry['ci95'][1] * 100:.1f}% |"
        )
    lines.append("")

    toxic = payload.get("toxicological_screen", {})
    if toxic:
        lines.append("## Upper-level screen (adults, supplement amounts)")
        lines.append("")
        lines.append("| Reference | Labels exceeding | Prevalence | Wilson 95% CI |")
        lines.append("| --- | --- | --- | --- |")
        for label, key in (
            ("EFSA v11 tolerable upper intake level", "efsa_ul_adult"),
            ("US NAM/IOM upper level", "us_nams_ul_adult"),
        ):
            entry = toxic.get(key, {}).get("labels_exceeding", {})
            if not entry:
                continue
            prevalence = "n/a" if entry["prevalence"] is None else f"{entry['prevalence'] * 100:.1f}%"
            lines.append(
                f"| {label} | {entry['hits']} | {prevalence} | "
                f"{entry['ci95'][0] * 100:.1f}% to {entry['ci95'][1] * 100:.1f}% |"
            )
        lines.append("")
        lines.append("Per nutrient (labels exceeding):")
        lines.append("")
        lines.append("| Nutrient | EFSA hits | EFSA prevalence (Wilson 95% CI) | US hits | US prevalence (Wilson 95% CI) |")
        lines.append("| --- | --- | --- | --- | --- |")

        def cell(entry):
            if not entry:
                return "0 | — |"
            prevalence = "n/a" if entry["prevalence"] is None else f"{entry['prevalence'] * 100:.1f}%"
            return f"{entry.get('hits', 0)} | {prevalence} ({entry['ci95'][0] * 100:.1f}% to {entry['ci95'][1] * 100:.1f}%) |"

        for nutrient in EFSA_UL_ADULT:
            efsa = toxic.get("efsa_ul_adult", {}).get("by_nutrient", {}).get(nutrient, {})
            us = toxic.get("us_nams_ul_adult", {}).get("by_nutrient", {}).get(nutrient, {})
            if efsa or us:
                lines.append(f"| {nutrient} | {cell(efsa)} {cell(us)}")
        lines.append("")

    mineral = payload.get("mineral_screen", {})
    if mineral:
        lines.append("## Mineral stoichiometry (AP-M03, AP-M08)")
        lines.append("")
        lines.append(
            f"- Labels disclosing both a salt mass and an elemental mass: {mineral.get('labels_with_disclosed_salt_pair', 0)}"
        )
        lines.append(
            f"- Labels with a stoichiometry breach beyond the rounding margin: {mineral.get('labels_with_stoichiometry_breach', 0)}"
        )
        lines.append("")

    if payload.get("by_stratum"):
        lines.append("## By stratum")
        lines.append("")
        columns = [
            "proprietary_blend",
            "unstandardized_extraction_ratio",
            "descriptive_exceeds_size_00_standard_cap",
            "hard_capsule_physical_breach",
            "descriptive_high_percent_dv",
            "exceeds_efsa_ul_adult",
            "mineral_salt_weight_undisclosed",
        ]
        lines.append("| Stratum | N | " + " | ".join(columns) + " |")
        lines.append("| --- | --- | " + " | ".join("---" for _ in columns) + " |")
        for stratum, entry in payload["by_stratum"].items():
            cells = [f"{entry[key]['prevalence'] * 100:.1f}%" if entry[key]["prevalence"] is not None else "n/a" for key in columns]
            lines.append(f"| {stratum} | {entry['n']} | " + " | ".join(cells) + " |")
        lines.append("")

    lines.append(
        "Strata are keyword queries and a label can be returned by two queries: the overall count is deduplicated, "
        "the stratum counts are not."
    )
    lines.append(
        "descriptive_high_percent_dv is descriptive only and is not a violation: a high percentage of the daily value "
        "is not a safety finding (AP-M35). The toxicological indicators compare daily amounts with adult upper levels."
    )
    lines.append("Aggregated statistics only: no brand and no product is named. The detectors are stated rules, not judgments.")
    with open(os.path.join(out_dir, f"{stem}.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return payload

# ---------------------------------------------------------------------------
# Full-archive census (DSLD-full-database-JSON.zip, zero network call)
# ---------------------------------------------------------------------------

def is_off_market(label: dict) -> bool:
    """Read the official NIH offMarket flag: 1 or true means the label is archived, not active."""
    value = label.get("offMarket")
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return int(value) != 0
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false")
    return False


def _product_type(label: dict) -> str:
    text = ((label.get("productType") or {}).get("langualCodeDescription") or "").strip()
    return text or "Unspecified"


def archive_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def archive_readme_datetime(archive: zipfile.ZipFile) -> str | None:
    """The ReadMe.csv shipped inside the archive states the download timestamp of the release."""
    try:
        raw = archive.read("DSLD-full-database-JSON/ReadMe.csv").decode("utf-8", "replace")
    except KeyError:
        return None
    for line in raw.splitlines():
        if line.lower().startswith("date of download"):
            return line.split(",", 1)[1].strip() if "," in line else None
    return None


def census_archive(bulk_zip: str, workers: int = 4, progress=None) -> dict:
    """Audit every label of the official full-database archive and split it on the NIH offMarket flag.

    Returns two cohorts: ``on_market_only`` (offMarket == 0) and ``all_archived_labels`` (every unique
    label id of the archive). Duplicate ids, if any, are counted once (first occurrence wins). The
    archive is read in blocks by a small pool (each reader thread opens its own ZipFile handle) and only
    the audit summary of each label is kept in memory: the raw label JSON is discarded at once.
    """
    from concurrent.futures import ThreadPoolExecutor

    listing = zipfile.ZipFile(bulk_zip)
    members = [name for name in listing.namelist() if name.endswith(".json") and not name.endswith("/")]
    listing.close()
    local = threading.local()

    def handle() -> zipfile.ZipFile:
        if getattr(local, "zip", None) is None:
            local.zip = zipfile.ZipFile(bulk_zip)
        return local.zip

    def work(name: str):
        try:
            payload = json.loads(handle().read(name).decode("utf-8"))
        except (ValueError, KeyError, UnicodeDecodeError, zipfile.BadZipFile):
            return None
        return payload if isinstance(payload, dict) else None

    audits_by_id: dict[str, dict] = {}
    meta_by_id: dict[str, tuple[bool, str]] = {}
    duplicates = 0
    block = 2000
    pool = ThreadPoolExecutor(max_workers=max(1, workers))
    try:
        for offset in range(0, len(members), block):
            chunk = members[offset:offset + block]
            for payload in pool.map(work, chunk):
                if payload is None:
                    continue
                key = str(payload.get("id") or "")
                if not key or key in audits_by_id:
                    duplicates += key in audits_by_id
                    continue
                meta_by_id[key] = (is_off_market(payload), _product_type(payload))
                audits_by_id[key] = audit_label(payload)
                payload = None
            if progress and offset and offset % 50000 == 0:
                progress(f"{offset}/{len(members)} members read, {len(audits_by_id)} unique labels")
    finally:
        pool.shutdown(wait=True)
    if progress:
        progress(f"{len(members)} members read, {len(audits_by_id)} unique labels")

    on_market_ids = [key for key, (off, _type) in meta_by_id.items() if not off]
    off_market_ids = [key for key, (off, _type) in meta_by_id.items() if off]
    categories: dict[str, list[dict]] = {}
    for key in on_market_ids:
        categories.setdefault(meta_by_id[key][1], []).append(audits_by_id[key])

    all_audits = list(audits_by_id.values())
    on_market_audits = [audits_by_id[key] for key in on_market_ids]
    return {
        "n_archive_members": len(members),
        "n_labels_read": len(audits_by_id),
        "n_duplicate_ids_skipped": duplicates,
        "n_on_market": len(on_market_ids),
        "n_off_market": len(off_market_ids),
        "cohorts": {
            "on_market_only": summarise(on_market_audits, categories),
            "all_archived_labels": summarise(all_audits),
        },
        "category_definition": "DSLD productType.langualCodeDescription; one label belongs to exactly one type.",
    }


def write_census_report(census: dict, out_dir: str, archive_meta: dict, stem: str = "dsld_full_census"):
    """Write the two-cohort census as JSON and Markdown (aggregated counts only)."""
    os.makedirs(out_dir, exist_ok=True)
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "NIH Office of Dietary Supplements — Dietary Supplement Label Database (DSLD) full-database JSON archive",
        "source_url": "https://api.ods.od.nih.gov/dsld/s3/data/DSLD-full-database-JSON.zip",
        "license_note": "Public domain data published by NIH ODS (CC0); aggregated statistics only, no brand named.",
        "archive": archive_meta,
        "cohort_definition": {
            "on_market_only": "official NIH offMarket flag equal to 0 (label active on the market)",
            "all_archived_labels": "every unique label id of the archive, active and archived",
        },
        **census,
    }
    with open(os.path.join(out_dir, f"{stem}.json"), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)

    def pct(entry):
        return "n/a" if entry is None or entry.get("prevalence") is None else f"{entry['prevalence'] * 100:.2f}%"

    def ci(entry):
        if entry is None or entry.get("prevalence") is None:
            return "n/a"
        return f"{entry['ci95'][0] * 100:.2f}% to {entry['ci95'][1] * 100:.2f}%"

    lines = [
        "# NIH DSLD — full-archive census (on-market vs archived)",
        "",
        f"Generated: {payload['generated_at']}",
        f"Archive: `{archive_meta.get('file')}` — {archive_meta.get('bytes', 0):,} bytes, sha256 `{archive_meta.get('sha256')}`,",
        f"release download timestamp inside the archive: {archive_meta.get('readme_download_datetime')}; {archive_meta.get('json_members', 0):,} JSON members.",
        f"Labels read: {payload['n_labels_read']:,} unique ids ({payload['n_duplicate_ids_skipped']} duplicate member ids skipped).",
        f"On-market (offMarket = 0): {payload['n_on_market']:,} labels. Archived (offMarket = 1): {payload['n_off_market']:,} labels.",
        "",
        "Cohorts: the primary cohort keeps active labels only (official NIH offMarket flag = 0); the second keeps every",
        "unique label of the archive. Prevalences carry Wilson 95% intervals. Aggregated statistics only: no brand,",
        "no product is named, and a detector is a stated rule, not a judgment.",
        "",
    ]
    names = {
        "proprietary_blend": "proprietary_blend",
        "unstandardized_extraction_ratio": "unstandardized_extraction_ratio",
        "descriptive_exceeds_size_00_standard_cap": "descriptive_exceeds_size_00_standard_cap",
        "hard_capsule_physical_breach": "hard_capsule_physical_breach",
        "descriptive_high_percent_dv": "descriptive_high_percent_dv",
        "exceeds_efsa_ul_adult": "exceeds_efsa_ul_adult",
        "exceeds_us_nams_ul_adult": "exceeds_us_nams_ul_adult",
        "mineral_salt_weight_undisclosed": "mineral_salt_weight_undisclosed",
        "mineral_stoichiometry_breach": "mineral_stoichiometry_breach",
    }
    cohorts = payload["cohorts"]
    for key, title in (("on_market_only", "Primary cohort — on-market only"), ("all_archived_labels", "Full archive — all labels")):
        block = cohorts[key]
        lines += [f"## {title}", "", f"N = {block['n_labels']:,} labels.", "",
                  "| Detector | Role | Hits | Prevalence | Wilson 95% CI |", "| --- | --- | --- | --- | --- |"]
        for name, label in names.items():
            entry = block["overall"][name]
            lines.append(f"| {label} | {entry['role']} | {entry['hits']} | {pct(entry)} | {ci(entry)} |")
        lines.append("")
        toxic = block["toxicological_screen"]
        lines += ["Upper-level screen (adults):", "",
                  "| Reference | Labels exceeding | Prevalence | Wilson 95% CI |", "| --- | --- | --- | --- |"]
        for label, field in (("EFSA v11 tolerable upper intake level", "efsa_ul_adult"), ("US NAM/IOM upper level", "us_nams_ul_adult")):
            entry = toxic[field]["labels_exceeding"]
            lines.append(f"| {label} | {entry['hits']} | {pct(entry)} | {ci(entry)} |")
        lines += ["", "| Nutrient | EFSA hits | EFSA prevalence (Wilson 95% CI) | US hits | US prevalence (Wilson 95% CI) |",
                  "| --- | --- | --- | --- | --- |"]
        for nutrient in EFSA_UL_ADULT:
            efsa = toxic["efsa_ul_adult"]["by_nutrient"].get(nutrient)
            us = toxic["us_nams_ul_adult"]["by_nutrient"].get(nutrient)
            if efsa or us:
                lines.append(
                    f"| {nutrient} | {efsa['hits'] if efsa else 0} | {pct(efsa)} ({ci(efsa)}) | {us['hits'] if us else 0} | {pct(us)} ({ci(us)}) |"
                )
        minerals = block["mineral_screen"]
        lines += ["", f"Mineral stoichiometry: {minerals['labels_with_disclosed_salt_pair']} labels disclose a salt mass with the "
                  f"elemental mass; {minerals['labels_with_stoichiometry_breach']} labels show an arithmetic breach beyond the rounding margin.", ""]

    on_market = cohorts["on_market_only"]
    lines += ["## On-market cohorts by product type (top 8 by size)", "",
              "| Product type | N | proprietary_blend | hard_capsule_physical_breach | exceeds_efsa_ul_adult | mineral_salt_weight_undisclosed |",
              "| --- | --- | --- | --- | --- | --- |"]
    strata = on_market.get("by_stratum", {})
    for name, entry in sorted(strata.items(), key=lambda item: -item[1]["n"])[:8]:
        def cell(detector):
            value = entry[detector]
            return "n/a" if value["prevalence"] is None else f"{value['prevalence'] * 100:.1f}%"
        lines.append(
            f"| {name} | {entry['n']} | {cell('proprietary_blend')} | {cell('hard_capsule_physical_breach')} | "
            f"{cell('exceeds_efsa_ul_adult')} | {cell('mineral_salt_weight_undisclosed')} |"
        )
    lines += [
        "",
        "descriptive_high_percent_dv is descriptive only and is not a violation (AP-M35); the toxicological indicators compare",
        "daily amounts with adult upper levels. The capsule pair separates the descriptive size 00 cap (760 mg) from the physical",
        "ceiling of a size 000 capsule (1370 mg). Labels whose serving unit is not a capsule (Gram(s), Packet(s)) and macronutrient",
        "rows are excluded from the capsule fill count.",
        "",
    ]
    with open(os.path.join(out_dir, f"{stem}.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return payload
