
"""Deterministic macro-audit of public NIH DSLD labels.

Four detectors, each a stated rule over the label JSON:

* proprietary_blend (AP-M01): an ingredient row whose name or notes contains "proprietary blend",
  or a blend row carrying no quantified mass;
* unstandardized_extraction_ratio (AP-M07): an ingredient text carrying an X:1 ratio with no
  quantified marker titre in the same row;
* capsule_capacity_breach (AP-M02): a capsule label whose counted powder mass per capsule exceeds
  950 mg (the size 00 ceiling at a tapped density of 1.0 g/mL, before excipients);
* mega_dose_percent_dv (AP-M35): an ingredient row whose percent of daily value is at least 1000%.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from typing import Any, Iterable, Sequence

from ..metrics import wilson_ci_95

RATIO_PATTERN = re.compile(r"\b(\d{1,3})\s*:\s*1\b")
MASS_TO_MG = {"g": 1000.0, "gram": 1000.0, "grams": 1000.0, "mg": 1.0, "mcg": 0.001, "ug": 0.001, "µg": 0.001}

STRATA = [
    {"id": "magnesium", "query": "magnesium", "label": "Magnesium products"},
    {"id": "multivitamin", "query": "multivitamin", "label": "Multivitamins"},
    {"id": "longevity_nad", "query": "nicotinamide", "label": "Longevity NAD precursors (NMN, NR, resveratrol, PQQ)"},
    {"id": "greens_powders", "query": "greens powder", "label": "Greens powders"},
    {"id": "mushroom_extracts", "query": "mushroom extract", "label": "Mushroom extracts"},
]


def _rows(label: dict):
    return [row for row in (label.get("ingredientRows") or []) if isinstance(row, dict)]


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
            amount = float(value) * MASS_TO_MG[unit]
            total = (total or 0.0) + amount
    return total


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


def capsule_mass_per_capsule(label: dict):
    state = ((label.get("physicalState") or {}).get("langualCodeDescription") or "").lower()
    if "capsule" not in state:
        return None
    servings = label.get("servingSizes") or []
    capsules_per_serving = None
    if servings and isinstance(servings[0], dict):
        capsules_per_serving = servings[0].get("minQuantity") or servings[0].get("maxQuantity")
    if not capsules_per_serving:
        return None
    total = 0.0
    for row in _rows(label):
        mass = _row_mass_mg(row)
        if mass:
            total += mass
    if total <= 0:
        return None
    return total / float(capsules_per_serving)


def detect_capsule_breach(label: dict) -> bool:
    per_capsule = capsule_mass_per_capsule(label)
    return bool(per_capsule is not None and per_capsule > 950.0)


def detect_mega_dose(label: dict) -> bool:
    for row in _rows(label):
        for quantity in row.get("quantity") or []:
            for target in quantity.get("dailyValueTargetGroup") or []:
                percent = target.get("percent")
                if isinstance(percent, (int, float)) and percent >= 1000:
                    return True
    return False


DETECTORS = {
    "proprietary_blend": detect_proprietary_blend,
    "unstandardized_extraction_ratio": detect_extraction_ratio,
    "capsule_capacity_breach": detect_capsule_breach,
    "mega_dose_percent_dv": detect_mega_dose,
}


def audit_label(label: dict) -> dict:
    """Return the detector booleans and a few descriptive fields for one label."""
    return {
        "label_id": label.get("id"),
        "product_type": (label.get("productType") or {}).get("langualCodeDescription"),
        "physical_state": (label.get("physicalState") or {}).get("langualCodeDescription"),
        "ingredient_rows": len(_rows(label)),
        "flags": {name: bool(func(label)) for name, func in DETECTORS.items()},
    }


def summarise(audits: Sequence[dict], strata_map: dict | None = None) -> dict:
    """Aggregate detector prevalence with Wilson 95% intervals, globally and per stratum."""
    def block(rows):
        total = len(rows)
        result = {"n": total}
        for name in DETECTORS:
            hits = sum(1 for row in rows if row["flags"][name])
            low, high = wilson_ci_95(hits, total) if total else (0.0, 1.0)
            result[name] = {
                "hits": hits,
                "prevalence": (hits / total) if total else None,
                "ci95": [round(low, 4), round(high, 4)],
            }
        return result

    summary = {"n_labels": len(audits), "overall": block(audits), "by_stratum": {}}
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


def write_report(summary: dict, out_dir: str, meta: dict | None = None):
    """Write the JSON and Markdown summary with capture date and filters."""
    os.makedirs(out_dir, exist_ok=True)
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "NIH Office of Dietary Supplements — Dietary Supplement Label Database (DSLD) API v9",
        "source_url": "https://api.ods.od.nih.gov/dsld/v9/",
        "license_note": "Public domain data published by NIH ODS; aggregated statistics only, no brand named.",
        "filters": (meta or {}).get("filters", {}),
        "capture": (meta or {}).get("capture", {}),
        **summary,
    }
    with open(os.path.join(out_dir, "dsld_pilot_summary.json"), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    lines = [
        "# NIH DSLD macro-audit — summary",
        "",
        f"Generated: {payload['generated_at']}",
        f"Labels analysed: {payload['n_labels']}",
        "",
        "| Detector | Hits | Prevalence | Wilson 95% CI |",
        "| --- | --- | --- | --- |",
    ]
    for name, entry in payload["overall"].items():
        if name == "n":
            continue
        prevalence = "n/a" if entry["prevalence"] is None else f"{entry['prevalence'] * 100:.1f}%"
        lines.append(f"| {name} | {entry['hits']} | {prevalence} | {entry['ci95'][0] * 100:.1f}% to {entry['ci95'][1] * 100:.1f}% |")
    lines.append("")
    if payload.get("by_stratum"):
        lines.append("## By stratum")
        lines.append("")
        lines.append("| Stratum | N | proprietary_blend | extraction_ratio | capsule_breach | mega_dose |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for stratum, entry in payload["by_stratum"].items():
            cells = [f"{entry[key]['prevalence'] * 100:.1f}%" if entry[key]["prevalence"] is not None else "n/a" for key in DETECTORS]
            lines.append(f"| {stratum} | {entry['n']} | " + " | ".join(cells) + " |")
        lines.append("")
    lines.append(
        "Strata are keyword queries and a label can be returned by two queries: the overall count is deduplicated, "
        "the stratum counts are not."
    )
    lines.append("Aggregated statistics only: no brand and no product is named. The detectors are stated rules, not judgments.")
    with open(os.path.join(out_dir, "dsld_pilot_summary.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return payload
