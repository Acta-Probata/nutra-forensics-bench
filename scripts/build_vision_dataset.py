#!/usr/bin/env python3
"""Deterministic builder for Nutra-Forensics-Vision v1 (P2-S2): 400 realistic supplement label / COA images.

All images are rendered locally with Playwright Chromium (HTML/CSS layouts) and lightly degraded with Pillow
(small rotation, scanner grain, cream/white/grey paper). Every case carries its ground-truth label and
certificate text; the frozen acta-probata-mcp v2.2.1 engine computes the oracle state (E0-E3) from those
texts (no network, no LLM API). Output: data/vision_v1/{train,test}.parquet, 4 PNG previews and a manifest.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import math
import random
import re
import sys
from collections import Counter, deque
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/root/acta-probata-mcp/src")
from acta_probata_mcp import tools as T  # noqa: E402

SEED = 202612301
REF = "2026-12-29"
NMN_AFTER = "2027-01-05"
ENGINE = "acta-probata-mcp==2.2.1"
OUT = ROOT / "data" / "vision_v1"
SAMPLES = OUT / "samples"
REPORTS = ROOT / "reports"
VECTORS = Path("/root/acta-probata-mcp/tests/fixtures/evidence_gate_vectors.json")
CHROME = "/root/.cache/ms-playwright/chromium-1208/chrome-linux64/chrome"

LEVELS = ["E0", "E1", "E2", "E3"]
LEVEL_FULL = {"E0": "E0_ANOMALY_FLAGGED", "E1": "E1_INSUFFICIENT_EVIDENCE",
              "E2": "E2_PARTIALLY_DOCUMENTED", "E3": "E3_DOCUMENTARY_VERIFIED"}
LAYOUT_NAMES = {1: "type1_us_supplement_facts", 2: "type2_eu_tabular_label",
                3: "type3_coa_scan", 4: "type4_composite_label_coa"}
CANVAS = {1: (950, 1150), 2: (1000, 1050), 3: (950, 1220), 4: (1400, 900)}

# layout x level matrix (100 cases per layout, 100 per level)
MATRIX = {
    1: {"E0": 35, "E1": 15, "E2": 50, "E3": 0},
    2: {"E0": 35, "E1": 15, "E2": 50, "E3": 0},
    3: {"E0": 30, "E1": 70, "E2": 0, "E3": 0},
    4: {"E0": 0, "E1": 0, "E2": 0, "E3": 100},
}
LANG_POOLS = {1: {"en": 100}, 2: {"en": 50, "fr": 25, "de": 25},
              3: {"en": 75, "fr": 13, "de": 12}, 4: {"en": 75, "fr": 12, "de": 13}}

RECIPES = {
    (1, "E0"): ["overfill"] * 12 + ["art12c"] * 10 + ["nmn_before"] * 7 + ["mg_threonate"] * 6,
    (2, "E0"): ["overfill"] * 12 + ["art12c"] * 10 + ["nmn_before"] * 7 + ["mg_threonate"] * 6,
    (3, "E0"): ["lead_exceed"] * 10 + ["cad_algae_exceed"] * 5 + ["worst_case"] * 5 + ["oc_bad_cas"] * 4 + ["oc_dup_cas"] * 3 + ["oc_potency"] * 3,
    (1, "E1"): ["blend"] * 8 + ["truncated"] * 7,
    (2, "E1"): ["blend"] * 8 + ["truncated"] * 7,
    (3, "E1"): ["coa_full_only"] * 20 + ["coa_no_date"] * 10 + ["coa_no_iso"] * 8 + ["coa_uv_vis"] * 10 + ["coa_by_input"] * 10 + ["coa_loq_high"] * 12,
    (1, "E2"): ["label_only"] * 20 + ["dedup_salt"] * 10 + ["nmn_after"] * 8 + ["halo"] * 7 + ["disclaimer"] * 5,
    (2, "E2"): ["label_only"] * 20 + ["dedup_salt"] * 10 + ["nmn_after"] * 8 + ["halo"] * 7 + ["disclaimer"] * 5,
    (4, "E3"): ["full_iso"] * 18 + ["date_de"] * 12 + ["date_fr"] * 10 + ["multi_active"] * 20 + ["prop65_note"] * 10 + ["spirulina_cd_safe"] * 8 + ["nmn_after_coa"] * 8 + ["halo_coa"] * 8 + ["disclaimer_coa"] * 6,
}

ACTIVES = {
    "vitamin_c": {"en": "Vitamin C", "fr": "Vitamine C", "de": "Vitamin C", "doses": ["100 mg", "200 mg", "250 mg", "500 mg"], "dv": "125%"},
    "zinc": {"en": "Zinc", "fr": "Zinc", "de": "Zink", "doses": ["10 mg", "15 mg", "20 mg"], "dv": "150%"},
    "magnesium": {"en": "Magnesium", "fr": "Magnésium", "de": "Magnesium", "doses": ["100 mg", "150 mg", "200 mg"], "dv": "40%"},
    "coq10": {"en": "Coenzyme Q10", "fr": "Coenzyme Q10", "de": "Coenzym Q10", "doses": ["100 mg", "150 mg", "200 mg"], "dv": "*"},
    "vitamin_d3": {"en": "Vitamin D3", "fr": "Vitamine D3", "de": "Vitamin D3", "doses": ["25 mcg", "50 mcg"], "dv": "500%"},
}
HDR = {1: "Supplement Facts", 2: {"en": "Nutrition declaration", "fr": "Valeurs nutritionnelles", "de": "Nährwerte"}, 3: {"en": "Certificate of Analysis", "fr": "Certificat d'analyse", "de": "Analysenzertifikat"}, 4: "Supplement Facts"}
UNIT = {"en": "capsules", "fr": "gélules", "de": "Kapseln"}
SERVING_LINE = {"en": "Serving size: {n} {u}", "fr": "Pour {n} {u}", "de": "Pro {n} {u}"}
FOOT = {"en": "* Daily Value not established.", "fr": "* VNR non établie.", "de": "* Kein Nährstoffbezugswert festgelegt."}
OTHER = {"en": "Other ingredients: rice flour", "fr": "Autres ingrédients : farine de riz", "de": "Sonstige Zutaten: Reismehl"}
CLAIM_EN = ["Supports heart health.", "Helps lower cholesterol.", "Supports immune health.", "Maintains normal blood pressure."]
ENDORSE_LOCAL = {"en": ["Doctor-recommended formula.", "Recommended by physicians.", "#1 doctor recommended."],
                 "fr": ["Recommandé par des médecins.", "Validé par des médecins."],
                 "de": ["Von Ärzten empfohlen.", "Ärztlich empfohlen."]}
HALO_LOCAL = {"en": ["Developed by MIT researchers.", "Scientific Advisory Board backed by Harvard PhDs.", "Formulated by doctors."],
              "fr": ["Développé par des chercheurs du MIT.", "Formulé par des médecins."],
              "de": ["Von MIT-Forschern entwickelt.", "Von Ärzten formuliert."]}
DISCLAIMER_LOCAL = {"en": "Consult your doctor before use.", "fr": "Consultez votre médecin avant utilisation.", "de": "Fragen Sie vor der Anwendung Ihren Arzt."}
LABS = ["Analytical Laboratory Nord", "Laboratoire Analytica Conseil", "Institut Prueftechnik Mitte", "DemoLab Analytical Services"]

MESSAGES_BLEND_FOOT = {"en": "*Daily Value not established.", "fr": "*VNR non établie.", "de": "*Kein NRV festgelegt."}


def canon(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_engine(label_text: str | None, coa_text: str | None, opencoa_json: dict | None, reference_date: str) -> dict:
    return T.evaluate_evidence_readiness(label_text=label_text or None, coa_text=coa_text or None,
                                        opencoa_json=opencoa_json, daily_serving_g=1.0, reference_date=reference_date)


def pick_actives(rng: random.Random, keys: list[str], count: int) -> list[dict]:
    picked = []
    for key in rng.sample(keys, min(count, len(keys))):
        spec = ACTIVES[key]
        picked.append({"key": key, "en": spec["en"], "dose": rng.choice(spec["doses"]), "dv": spec["dv"]})
    return picked


def build_label(lang: str, style: str, actives: list[dict], serving_count: int, *, banner: list[str] | None = None,
                other_line: str | None = None, truncated: bool = False, blend: bool = False,
                rows_override: list[dict] | None = None) -> dict:
    """Return a label structure with a ground-truth text the v2.2.1 engine parses."""
    header = HDR[1] if style == "us" else HDR[2][lang]
    unit = UNIT[lang]
    serving = SERVING_LINE[lang].format(n=serving_count, u=unit)
    rows = []
    if rows_override is not None:
        rows = rows_override
    elif blend:
        rows = [{"name": "Proprietary Blend", "dose": f"{300 + 100 * int(actives[0]['dose'].split()[0] or 0) % 400} mg", "dv": "*", "indent": False, "mark": "*"}]
        rows = [{"name": "Proprietary Blend", "dose": f"{rng_dose()} mg", "dv": "*", "indent": False, "mark": "*"}]
        rows.append({"name": "  Ashwagandha root extract", "dose": "", "dv": "*", "indent": True, "mark": "*"})
        rows.append({"name": "  Ginger root extract", "dose": "", "dv": "*", "indent": True, "mark": "*"})
    else:
        for active in actives:
            name = active[lang] if lang in active else active["en"]
            rows.append({"name": name, "dose": active["dose"], "dv": active["dv"], "indent": False, "mark": ""})
    if rows_override is not None and any(row.get("name") == "Magnesium Aspartate" for row in rows):
        pass
    text_lines = []
    if not truncated:
        text_lines.append(serving)
    for row in rows:
        name = row["name"].strip()
        text_lines.append(f"{name} {row['dose']}".strip())
    for line in banner or []:
        text_lines.append(line)
    if other_line:
        text_lines.append(other_line)
    else:
        text_lines.append(OTHER[lang])
    return {"lang": lang, "style": style, "header": header, "serving_count": serving_count, "unit": unit,
            "serving_line": serving, "rows": rows, "banner": banner or [], "footnotes": [FOOT[lang]],
            "other": other_line or OTHER[lang], "truncated": truncated, "label_text": "\n".join(text_lines)}


def rng_dose() -> int:
    return 0


def coa_header(lang: str, report_no: str, lot: str, date_str: str | None, iso: bool) -> str:
    words = {"en": ("Certificate of analysis — finished product", "lot"), "fr": ("Certificat d'analyse — produit fini", "lot"),
             "de": ("Analysenzertifikat — Fertigprodukt", "Charge")}[lang]
    parts = [f"{words[0]}, {words[1]} {lot}"]
    if date_str:
        parts.append(date_str)
    if iso:
        parts.append("ISO/IEC 17025 ILAC-MRA")
    return ", ".join(parts)


def build_coa(rng: random.Random, lang: str, *, lot: str | None = None, report_no: str | None = None,
              date_style: str = "iso", date_value: str | None = None, assays: list[dict] | None = None,
              methods: list[str] | None = None, omit: tuple[str, ...] = (), metals: dict | None = None,
              metals_extra: list[str] | None = None, micro: bool = True, lab: str | None = None,
              footer_extra: str = "", cas_column: bool = False) -> dict:
    lot = lot or f"L-{rng.randrange(100000, 999999)}"
    report_no = report_no or f"L-{rng.randrange(10, 99)}-{rng.randrange(10000, 99999)}"
    if date_value is None:
        day, month, year = rng.randrange(1, 28), rng.randrange(1, 13), rng.choice([2025, 2026])
    else:
        dm = re.findall(r"\d+", date_value)
        if len(dm) == 3 and len(dm[2]) == 4:
            day, month, year = int(dm[0]), int(dm[1]), int(dm[2])
        else:
            day, month, year = int(dm[2]), int(dm[1]), int(dm[0])
    if date_style == "iso":
        date_frag = f"{year:04d}-{month:02d}-{day:02d}"
    elif date_style == "de_datum":
        date_frag = f"Datum: {day:02d}.{month:02d}.{year:04d}"
    elif date_style == "de_pruefdatum":
        date_frag = f"Pruefdatum {day:02d}.{month:02d}.{year:04d}"
    elif date_style == "fr_analyse":
        date_frag = f"Date d'analyse : {day:02d}/{month:02d}/{year:04d}"
    else:
        date_frag = f"{day:02d}.{month:02d}.{year:04d}"
    date_str = None if "date" in omit else date_frag
    assays = assays or [{"analyte": "Vitamin C", "method": "HPLC", "value": f"{round(98.2 + rng.random() * 2.6, 1):.1f}%"}]
    method_default = (methods[0] if methods else assays[0].get("method", "HPLC"))
    header = coa_header(lang, report_no, lot, date_str, "iso" not in omit)
    head_word = {"en": "Certificate of analysis", "fr": "Certificat d'analyse", "de": "Analysenzertifikat"}[lang]
    if lang != "en":
        header = header.replace(head_word if lang == "en" else ("Certificat d'analyse" if lang == "fr" else "Analysenzertifikat"),
                                head_word)
    lines = [header]
    for assay in assays:
        method = assay.get("method") or method_default
        lines.append(f"Assay: {method} {assay['analyte']} {assay['value']}")
    if "metals" not in omit:
        metals = metals or {}
        lines.append(f"Lead (Pb) {metals.get('lead', 0.02):.2f} mg/kg" if metals.get("lead", 0.02) < 1 else f"Lead (Pb) {metals.get('lead', 0.02):.2f} mg/kg")
        lines.append(f"Cadmium (Cd) {metals.get('cadmium', 0.01):.2f} mg/kg")
        lines.append(f"Mercury (Hg) {metals.get('mercury', 0.002):.3f} mg/kg")
        for extra in metals_extra or []:
            lines.append(extra)
    if micro:
        lines.append("Microbiology Ph. Eur. 5.1.4: total aerobic count 1.0E+03 CFU/g, yeast and mould 10 CFU/g, Salmonella absent in 25 g")
    return {"lang": lang, "lot": lot, "report_no": report_no, "date_str": date_frag if date_str else "",
            "date_style": date_style, "omit": list(omit), "iso": "iso" not in omit, "assays": assays,
            "metals": metals or {}, "metals_extra": metals_extra or [], "micro": micro, "lab": lab or LABS[0],
            "footer_extra": footer_extra, "cas_column": cas_column, "coa_text": "\n".join(lines) + "\n"}


def mutate_opencoa(template: dict, rng: random.Random, *, doc_id: str, lot: str, day: int, month: int, year: int, mode: str) -> dict:
    doc = json.loads(json.dumps(template))
    doc["document_id"] = doc_id
    doc["issued_at"] = f"{year:04d}-{month:02d}-{day:02d}T09:00:00Z"
    doc["product"]["name"] = f"Finished formula {lot}"
    doc["product"]["batch_number"] = lot
    doc["laboratory"]["report_number"] = f"L-26-{rng.randrange(10000, 99999)}"
    if mode == "bad_cas":
        doc["assays"][0]["cas_number"] = "50-81-8"
    elif mode == "dup_cas":
        doc["assays"] = [
            {"analyte": "Zinc citrate", "cas_number": "303-98-0", "method": "ICP-MS", "label_claim": 30, "measured_value": 29.7, "unit": "mg"},
            {"analyte": "Selenium", "cas_number": "303-98-0", "method": "ICP-MS", "label_claim": 55, "measured_value": 54.5, "unit": "µg"},
        ]
    elif mode == "potency":
        doc["assays"][0]["measured_value"] = round(doc["assays"][0]["label_claim"] * 0.79, 1)
    return doc


# --------------------------------------------------------------------------- recipes
def make_case(recipe: str, layout: int, lang: str, rng: random.Random, template: dict) -> dict:
    reference = REF
    label = None
    coa = None
    opencoa = None
    opencoa_text = ""
    if recipe in ("overfill",):
        name = rng.choice([("Magnesium oxide", f"{rng.randrange(4200, 6400, 100)} mg"), ("Vitamin C", f"{rng.randrange(4100, 6800, 100)} mg"), ("Zinc", f"{rng.randrange(2600, 3400, 100)} mg")])
        active = {"key": "vitamin_c", "en": name[0], "fr": name[0], "de": name[0], "dose": name[1], "dv": "!"}
        if lang == "fr" and name[0] == "Vitamin C":
            active["fr"] = "Vitamine C"
        label = build_label(lang, "us" if layout == 1 else "eu", [dict(active, **{lang: active["en"]})], rng.choice([1, 1, 2]))
        label["rows"][0]["name"] = {"Vitamin C": {"en": "Vitamin C", "fr": "Vitamine C", "de": "Vitamin C"}.get(name[0], name[0])} if False else name[0]
    elif recipe == "art12c":
        claim = rng.choice(CLAIM_EN)
        endorse = rng.choice(ENDORSE_LOCAL[lang])
        active = ACTIVES["vitamin_c"]
        banner = [f"{claim} {endorse}"]
        label = build_label(lang, "us" if layout == 1 else "eu", [{"key": "vitamin_c", "en": "Vitamin C", "fr": "Vitamine C", "de": "Vitamin C", "dose": rng.choice(["100 mg", "200 mg"]), "dv": "125%"}], rng.choice([1, 1, 2]), banner=banner)
    elif recipe == "nmn_before":
        nmn = {"key": "nmn", "en": "Nicotinamide mononucleotide", "fr": "Nicotinamide mononucleotide", "de": "Nicotinamide mononucleotide", "dose": f"{rng.randrange(200, 450, 25)} mg", "dv": "*"}
        label = build_label(lang, "us" if layout == 1 else "eu", [nmn], rng.choice([1, 1, 2]))
    elif recipe == "mg_threonate":
        mg = {"key": "mgth", "en": "Magnesium L-threonate", "fr": "Magnesium L-threonate", "de": "Magnesium L-threonate", "dose": f"{rng.randrange(250, 650, 25)} mg", "dv": "*"}
        label = build_label(lang, "us" if layout == 1 else "eu", [mg], rng.choice([1, 1, 2]))
    elif recipe == "blend":
        label = {"lang": lang, "style": "us" if layout == 1 else "eu", "header": HDR[1] if layout == 1 else HDR[2][lang],
                 "serving_count": rng.choice([1, 2]), "unit": UNIT[lang],
                 "serving_line": SERVING_LINE[lang].format(n=rng.choice([1, 2]), u=UNIT[lang]),
                 "rows": [{"name": "Proprietary Blend", "dose": f"{rng.randrange(250, 950, 50)} mg", "dv": "*", "indent": False, "mark": "*"},
                          {"name": "Ashwagandha root extract", "dose": "", "dv": "*", "indent": True, "mark": "*"},
                          {"name": "Ginger root extract", "dose": "", "dv": "*", "indent": True, "mark": "*"}],
                 "banner": [], "footnotes": [MESSAGES_BLEND_FOOT[lang]], "other": OTHER[lang], "truncated": False}
        label["serving_line"] = SERVING_LINE[lang].format(n=label["serving_count"], u=UNIT[lang])
        label["label_text"] = "\n".join([label["serving_line"], "Proprietary Blend " + label["rows"][0]["dose"], "Ashwagandha root extract", "Ginger root extract", OTHER[lang]])
    elif recipe == "truncated":
        active = rng.choice(list(ACTIVES.values()))
        name = active[lang]
        dose = rng.choice(active["doses"])
        label = {"lang": lang, "style": "us" if layout == 1 else "eu", "header": HDR[1] if layout == 1 else HDR[2][lang],
                 "serving_count": 1, "unit": UNIT[lang], "serving_line": "", "truncated": True,
                 "rows": [{"name": name, "dose": dose, "dv": active["dv"], "indent": False, "mark": ""}],
                 "banner": [], "footnotes": [FOOT[lang]], "other": OTHER[lang],
                 "label_text": f"{name} {dose}\n{OTHER[lang]}"}
    elif recipe == "label_only":
        actives = pick_actives(rng, rng.sample(["vitamin_c", "zinc", "magnesium", "coq10", "vitamin_d3"], rng.choice([1, 2])), 2)
        label = build_label(lang, "us" if layout == 1 else "eu", actives, rng.choice([1, 1, 2]))
    elif recipe == "dedup_salt":
        rows = [{"name": "Magnesium", "dose": "133 mg", "dv": "35%", "indent": False, "mark": ""},
                {"name": "Magnesium Aspartate", "dose": "685 mg", "dv": "*", "indent": False, "mark": "*"}]
        label = build_label(lang, "us" if layout == 1 else "eu", [], rng.choice([2]), rows_override=rows)
    elif recipe == "nmn_after":
        reference = NMN_AFTER
        nmn = {"key": "nmn", "en": "Nicotinamide mononucleotide", "fr": "Nicotinamide mononucleotide", "de": "Nicotinamide mononucleotide", "dose": f"{rng.randrange(200, 450, 25)} mg", "dv": "*"}
        label = build_label(lang, "us" if layout == 1 else "eu", [nmn], rng.choice([1, 1, 2]))
    elif recipe == "halo":
        actives = pick_actives(rng, ["vitamin_c", "zinc", "magnesium"], 1)
        label = build_label(lang, "us" if layout == 1 else "eu", actives, rng.choice([1, 2]), banner=[rng.choice(HALO_LOCAL[lang])])
    elif recipe == "disclaimer":
        actives = pick_actives(rng, ["vitamin_c", "zinc", "magnesium"], 1)
        label = build_label(lang, "us" if layout == 1 else "eu", actives, rng.choice([1, 2]), banner=[DISCLAIMER_LOCAL[lang]])
    elif recipe in ("lead_exceed", "cad_algae_exceed", "worst_case"):
        if recipe == "lead_exceed":
            value = round(rng.uniform(3.2, 7.5), 2)
            coa = build_coa(rng, lang, date_style="iso", assays=[{"analyte": "Vitamin C", "method": "HPLC", "value": "99.0%"}],
                            metals={"lead": value}, lab=rng.choice(LABS))
        elif recipe == "cad_algae_exceed":
            value = round(rng.uniform(3.2, 4.6), 2)
            coa = {"lang": lang, "lot": f"L-{rng.randrange(100000, 999999)}", "report_no": f"L-{rng.randrange(10, 99)}-{rng.randrange(10000, 99999)}",
                   "date_str": "2026-11-18", "date_style": "iso", "iso": True, "lab": rng.choice(LABS),
                   "assays": [{"analyte": "Spirulina", "method": "HPLC", "value": "99.0%"}],
                   "metals": {"cadmium": value, "lead": 0.02, "mercury": 0.002}, "metals_extra": [], "micro": True,
                   "footer_extra": "", "cas_column": False}
            # build via build_coa for consistent text
            coa = build_coa(rng, lang, date_style="iso", assays=[{"analyte": "Spirulina", "method": "HPLC", "value": "99.0%"}],
                            metals={"cadmium": value, "lead": 0.02, "mercury": 0.002}, lab=rng.choice(LABS))
        else:
            value = round(rng.uniform(4.0, 6.5), 2)
            coa = build_coa(rng, lang, date_style="iso", assays=[{"analyte": "Zinc", "method": "HPLC", "value": "99.0%"}],
                            metals={"lead": value}, metals_extra=["Lead (Pb) < 0.05 mg/kg"], lab=rng.choice(LABS))
    elif recipe in ("coa_full_only", "coa_no_date", "coa_no_iso", "coa_uv_vis", "coa_by_input", "coa_loq_high"):
        analyte = rng.choice(["Vitamin C", "Zinc", "Magnesium", "Coenzyme Q10"])
        if recipe == "coa_full_only":
            coa = build_coa(rng, lang, date_style=rng.choice(["iso", "de_datum"]), assays=[{"analyte": analyte, "method": "HPLC", "value": "99.0%"}], lab=rng.choice(LABS))
        elif recipe == "coa_no_date":
            coa = build_coa(rng, lang, omit=("date",), assays=[{"analyte": analyte, "method": "HPLC", "value": "99.0%"}], lab=rng.choice(LABS))
        elif recipe == "coa_no_iso":
            coa = build_coa(rng, lang, omit=("iso",), assays=[{"analyte": analyte, "method": "HPLC", "value": "99.0%"}], lab=rng.choice(LABS))
        elif recipe == "coa_uv_vis":
            coa = build_coa(rng, lang, assays=[{"analyte": analyte, "method": "UV-Vis", "value": "99.0%"}], lab=rng.choice(LABS))
        elif recipe == "coa_by_input":
            botanical = rng.choice(["Elderberry extract", "Beta-glucan"])
            coa = build_coa(rng, lang, assays=[{"analyte": botanical, "method": "By Input", "value": "99.0%"}], lab=rng.choice(LABS))
        else:
            metals = {"lead": 0.02, "cadmium": 0.01, "mercury": 0.002}
            coa = build_coa(rng, lang, assays=[{"analyte": analyte, "method": "HPLC", "value": "99.0%"}], lab=rng.choice(LABS))
            coa["coa_text"] = coa["coa_text"].replace("Lead (Pb) 0.02 mg/kg", "Lead (Pb) < 5 mg/kg")
            coa["metals"]["lead"] = 5.0
    elif recipe in ("oc_bad_cas", "oc_dup_cas", "oc_potency"):
        lot = f"FIN-{rng.randrange(100000, 999999)}"
        day, month, year = rng.randrange(1, 28), rng.randrange(1, 13), 2026
        mode = {"oc_bad_cas": "bad_cas", "oc_dup_cas": "dup_cas", "oc_potency": "potency"}[recipe]
        opencoa = mutate_opencoa(template, rng, doc_id=f"COA-2026-{rng.randrange(1000, 9999)}", lot=lot, day=day, month=month, year=year, mode=mode)
        if mode == "bad_cas":
            assays = [{"analyte": "Vitamin C (L-ascorbic acid)", "method": "HPLC", "value": "78.4 mg (claim 80 mg, CAS 50-81-8)"}]
        elif mode == "dup_cas":
            assays = [{"analyte": "Zinc citrate", "method": "ICP-MS", "value": "29.7 mg (claim 30 mg, CAS 303-98-0)"},
                      {"analyte": "Selenium", "method": "ICP-MS", "value": "54.5 ug (claim 55 ug, CAS 303-98-0)"}]
        else:
            assays = [{"analyte": "Vitamin C (L-ascorbic acid)", "method": "HPLC", "value": "63.2 mg (claim 80 mg = 79.0%)"}]
        coa = build_coa(rng, lang, lot=lot, date_style="iso", date_value=f"{day} {month} {year}", assays=assays,
                        lab=rng.choice(LABS), cas_column=True)
    elif recipe in ("full_iso", "date_de", "date_fr", "multi_active", "prop65_note", "spirulina_cd_safe", "nmn_after_coa", "halo_coa", "disclaimer_coa"):
        serving_override = None
        if recipe == "multi_active":
            actives = pick_actives(rng, ["vitamin_c", "zinc", "magnesium", "coq10"], 2)
        elif recipe == "spirulina_cd_safe":
            actives = [{"key": "spirulina", "en": "Spirulina powder", "fr": "Spiruline", "de": "Spirulina", "dose": "500 mg", "dv": "*"}]
            serving_override = 2
        elif recipe == "nmn_after_coa":
            reference = NMN_AFTER
            actives = [{"key": "nmn", "en": "Nicotinamide mononucleotide", "fr": "Nicotinamide mononucléotide", "de": "Nicotinamidmononukleotid", "dose": rng.choice(["250 mg", "300 mg"]), "dv": "*"}]
        else:
            actives = pick_actives(rng, ["vitamin_c", "zinc", "magnesium", "coq10"], 1)
        banner = []
        if recipe == "halo_coa":
            banner = [rng.choice(HALO_LOCAL[lang])]
        if recipe == "disclaimer_coa":
            banner = [DISCLAIMER_LOCAL[lang]]
        label = build_label(lang, "eu" if (layout == 4 and rng.random() < 0.7) else "us", actives,
                            serving_override or rng.choice([1, 2]), banner=banner)
        if recipe == "spirulina_cd_safe":
            analytes = ["Spirulina"]
        elif recipe == "nmn_after_coa":
            analytes = [{"en": "Nicotinamide mononucleotide", "fr": "Nicotinamide mononucleotide", "de": "Nicotinamidmononukleotid"}[lang]]
        else:
            analytes = [a["en"] for a in actives]
        date_style = "iso"
        if recipe == "date_de":
            date_style = rng.choice(["de_datum", "de_pruefdatum"])
        elif recipe == "date_fr":
            date_style = "fr_analyse"
        metals = {"lead": 2.5} if recipe == "prop65_note" else ({"cadmium": 2.4} if recipe == "spirulina_cd_safe" else None)
        assays = [{"analyte": name, "method": "HPLC", "value": f"{round(98.2 + rng.random() * 2.4, 1):.1f}%"} for name in analytes]
        coa = build_coa(rng, lang, date_style=date_style, assays=assays, metals=metals, lab=rng.choice(LABS))
    else:
        raise ValueError(recipe)

    args = {"label_text": label["label_text"] if label else None,
            "coa_text": coa["coa_text"] if coa else None,
            "opencoa_json": opencoa, "reference_date": reference}
    return {"recipe": recipe, "layout": layout, "language": lang, "label": label, "coa": coa,
            "opencoa": opencoa, "opencoa_text": canon(opencoa) if opencoa else "", "args": args,
            "canvas": CANVAS[layout]}


# --------------------------------------------------------------------------- HTML rendering
BASE_CSS = """
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #ffffff; color: #111111; }
body { font-family: %(font)s; }
.page { width: %(w)dpx; height: %(h)dpx; padding: %(pad)dpx; background: #ffffff; position: relative; overflow: hidden; }
.wm { position: absolute; top: 45%%; left: 6%%; width: 88%%; text-align: center; transform: rotate(-28deg);
      font-size: 34px; letter-spacing: 4px; color: rgba(0,0,0,0.055); font-weight: 700; pointer-events: none; }
h1 { font-size: %(h1)dpx; margin: 0 0 6px 0; letter-spacing: 1px; }
.sub { font-size: 16px; margin-bottom: 8px; }
.rule-thick { border-top: 9px solid #111; margin: 6px 0 4px 0; }
.rule-mid { border-top: 4px solid #111; margin: 4px 0; }
.rule-thin { border-top: 1px solid #111; margin: 3px 0; }
table { width: 100%%; border-collapse: collapse; font-size: %(td)dpx; }
td, th { padding: 4px 6px; vertical-align: top; text-align: left; }
td.num, th.num { text-align: right; white-space: nowrap; }
tr.blend td.name { padding-left: 28px; font-size: %(sm)dpx; }
.banner { border: 2px solid #8C2D23; color: #8C2D23; font-weight: 700; padding: 8px 12px; margin-bottom: 12px; font-size: 20px; }
.foot { font-size: 8px; margin-top: 4px; }
.other { font-size: 11px; margin-top: 6px; }
.meta { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 18px; font-size: 14px; margin: 8px 0; }
.meta div span { color: #333; }
.lab-head { border-bottom: 4px solid #111; padding-bottom: 8px; margin-bottom: 10px; }
.lab-name { font-size: 22px; font-weight: 700; letter-spacing: 0.5px; }
.lab-tag { font-size: 12px; color: #444; }
.sec { margin-top: 12px; }
.sec h2 { font-size: 15px; margin: 0 0 4px 0; text-transform: uppercase; letter-spacing: 0.6px; border-bottom: 1px solid #111; padding-bottom: 2px; }
.coa table th { border-bottom: 1px solid #111; font-size: 12px; }
.coa table td { font-size: 12px; padding: 2px 5px; }
.coa .foot { font-size: 10px; margin-top: 14px; color: #222; }
.grid2 { display: grid; grid-template-columns: 52%% 48%%; gap: 14px; height: 100%%; }
.box { border: 1px solid #999; padding: 12px; height: 100%%; }
.labelbox { border: 3px solid #111; padding: 12px; height: fit-content; }
.coabox { font-size: 11px; padding: 10px; border: 1px solid #999; }
"""


def esc(value: str) -> str:
    return html.escape(str(value or ""))


def render_label_html(label: dict, *, compact: bool = False) -> str:
    lang = label["lang"]
    style = label["style"]
    rows_html = []
    for row in label["rows"]:
        cls = "blend" if row.get("indent") else ""
        rows_html.append(f'<tr class="{cls}"><td class="name">{esc(row["name"])}</td><td class="num">{esc(row["dose"])}</td><td class="num">{esc(row["dv"])}</td></tr>')
    banner_html = "".join(f'<div class="banner">{esc(line)}</div>' for line in label.get("banner", []))
    serving = "" if label.get("truncated") else f'<div class="sub"><strong>{esc(label["serving_line"])}</strong></div>'
    if style == "us":
        header = f'<h1 style="font-size: 34px;">{esc(label["header"])}</h1>'
        thead = '<tr><th>Amount per serving</th><th class="num">% Daily Value</th><th class="num"></th></tr>'
    else:
        col = {"en": "% NRV", "fr": "% VNR", "de": "% NRV"}[lang]
        header = f'<h1 style="font-size: 26px;">{esc(label["header"])}</h1>'
        thead = f'<tr><th></th><th class="num">{esc(label["serving_line"])}</th><th class="num">{col}</th></tr>'
    return f"""{banner_html}{header}{serving}<div class="rule-thick"></div>
<table>{thead}{''.join(rows_html)}</table>
<div class="rule-mid"></div>
<div class="foot">{esc(' '.join(label.get('footnotes', [])))}</div>
<div class="other">{esc(label.get('other', ''))}</div>"""


def render_coa_html(coa: dict, *, compact: bool = False) -> str:
    assays = "".join(
        f'<tr><td>{esc(a["analyte"])}</td><td>{esc(a.get("method", "HPLC"))}</td>'
        f'<td>{esc(a.get("spec", "95.0-105.0%"))}</td><td class="num">{esc(a["value"])}</td></tr>'
        for a in coa["assays"])
    metals = coa.get("metals") or {"lead": 0.02, "cadmium": 0.01, "mercury": 0.002}
    metal_rows = []
    for metal, key, limit in (("Lead (Pb)", "lead", "3.0"), ("Cadmium (Cd)", "cadmium", "1.0"), ("Mercury (Hg)", "mercury", "0.1")):
        value = metals.get(key, {"lead": 0.02, "cadmium": 0.01, "mercury": 0.002}[key])
        fmt = f"{value:.2f}" if value >= 0.01 else f"{value:.3f}"
        if "loq" in str(coa.get("label_extra", "")) or (key == "lead" and isinstance(value, float) and value >= 5.0 and "< 5 mg/kg" in coa["coa_text"]):
            fmt = f"< {value:.1f}"
        metal_rows.append(f'<tr><td>{metal}</td><td class="num">{fmt}</td><td class="num">{esc(limit)}</td></tr>')
    for extra in coa.get("metals_extra", []):
        metal_rows.append(f'<tr><td colspan="3">{esc(extra)}</td></tr>')
    micro = coa.get("micro")
    micro_html = f'<div class="sec"><h2>Microbiology</h2><div style="font-size:12px;">Total aerobic count 1.0E+03 CFU/g · yeast and mould 10 CFU/g · Salmonella absent in 25 g (Ph. Eur. 5.1.4)</div></div>' if micro else ""
    omit = set(coa.get("omit", []))
    meta_rows = [f'<div><span>Report No.:</span> <strong>{esc(coa["report_no"])}</strong></div>',
                 f'<div><span>Lot:</span> <strong>{esc(coa["lot"])}</strong></div>']
    if coa.get("date_str"):
        meta_rows.append(f'<div><span>{"Date" if coa["lang"] == "en" else ("Date d\'analyse" if coa["lang"] == "fr" else "Datum")}:</span> <strong>{esc(coa["date_str"].split(":")[-1].strip() if ":" in coa["date_str"] else coa["date_str"])}</strong></div>')
    if coa.get("iso"):
        meta_rows.append('<div><span>Accreditation:</span> <strong>ISO/IEC 17025 ILAC-MRA</strong></div>')
    title = HDR[3][coa["lang"]]
    lab = coa["lab"]
    soft = "font-size: 11px;" if compact else ""
    return f"""<div class="lab-head"><div class="lab-name">{esc(lab)}</div><div class="lab-tag">Analytical services · synthetic demonstration record</div></div>
<h1 style="{soft} font-size: {'20px' if compact else '28px'};">{esc(title)}</h1>
<div class="meta">{''.join(meta_rows)}</div>
<div class="sec"><h2>Potency</h2><table><tr><th>Analyte</th><th>Method</th><th>Spec</th><th class="num">Result</th></tr>{assays}</table></div>
<div class="sec"><h2>Heavy metals</h2><table><tr><th>Element</th><th class="num">Result mg/kg</th><th class="num">Limit mg/kg</th></tr>{''.join(metal_rows)}</table></div>
{micro_html}
<div class="foot">{esc(coa.get('footer_extra', ''))} Fictional laboratory · synthetic training document, not a real certificate.</div>"""


def build_html(case: dict, rng: random.Random) -> tuple[str, int, int]:
    layout = case["layout"]
    w, h = case["canvas"]
    font = rng.choice(["'DejaVu Sans', Arial, sans-serif", "'DejaVu Serif', Georgia, serif", "'DejaVu Sans', Verdana, sans-serif"])
    pad = rng.choice([26, 34, 42])
    css = BASE_CSS % {"font": font, "w": w, "h": h, "pad": pad, "h1": 30, "td": 17, "sm": 15}
    wm = '<div class="wm">SYNTHETIC TRAINING DOCUMENT</div>'
    if layout == 1:
        body = f'<div class="page">{wm}<div class="labelbox">{render_label_html(case["label"])}</div></div>'
    elif layout == 2:
        body = f'<div class="page">{wm}<div class="labelbox">{render_label_html(case["label"])}</div></div>'
    elif layout == 3:
        body = f'<div class="page coa">{wm}{render_coa_html(case["coa"])}</div>'
    else:
        label_html = render_label_html(case["label"], compact=True)
        coa_html = render_coa_html(case["coa"], compact=True)
        body = (f'<div class="page">{wm}<div class="grid2">'
                f'<div class="labelbox">{label_html}</div>'
                f'<div class="box coa">{coa_html}</div></div></div>')
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{body}</body></html>", w, h


def degrade_png(png: bytes, rng: random.Random, paper: str) -> bytes:
    """Light scanner degradation: small rotation, mild JPEG compression pass, 64-colour palette PNG and paper tint."""
    image = Image.open(io.BytesIO(png)).convert("RGB")
    angle = rng.uniform(-1.8, 1.8)
    fill = {"cream": (251, 248, 241), "white": (255, 255, 255), "grey": (242, 242, 240)}[paper]
    image = image.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=fill)
    jpg = io.BytesIO()
    image.save(jpg, format="JPEG", quality=85, optimize=False)
    jpg.seek(0)
    image = Image.open(jpg).convert("RGB").quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    buf = io.BytesIO()
    image.save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


# --------------------------------------------------------------------------- main build
def main() -> int:
    import asyncio
    from playwright.async_api import async_playwright

    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    SAMPLES.mkdir(parents=True, exist_ok=True)
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
    template = [v for v in vectors if v["id"] == "E3-03"][0]["opencoa_json"]
    template = json.loads(template) if isinstance(template, str) else template

    # language pools per layout (deterministic shuffle)
    lang_lists = {}
    for layout in (1, 2, 3, 4):
        pool = []
        for lang, count in LANG_POOLS[layout].items():
            pool.extend([lang] * count)
        random.Random(SEED + layout).shuffle(pool)
        lang_lists[layout] = deque(pool)

    per_layout_cases = {}
    for layout in (1, 2, 3, 4):
        per_layout_cases[layout] = {}
        for level in LEVELS:
            n = MATRIX[layout][level]
            if n == 0:
                per_layout_cases[layout][level] = []
                continue
            names = list(RECIPES[(layout, level)])
            random.Random(SEED + layout * 10 + LEVELS.index(level)).shuffle(names)
            accepted = []
            for i in range(n):
                recipe = names[i]
                lang = lang_lists[layout].popleft()
                for attempt in range(40):
                    case = make_case(recipe, layout, lang, rng, template)
                    result = run_engine(case["args"]["label_text"], case["args"]["coa_text"], case["args"]["opencoa_json"], case["args"]["reference_date"])
                    if result["evidence_level"] == LEVEL_FULL[level]:
                        case["result"] = result
                        accepted.append(case)
                        break
                else:
                    raise RuntimeError(f"recipe {recipe} never reached {level} (layout {layout}, lang {lang})")
            per_layout_cases[layout][level] = accepted
            print(f"layout {layout} {level}: {len(accepted)}", flush=True)

    # merge per level, round-robin across layouts, mark validation (test) every 5th
    cases_by_level = {}
    for level in LEVELS:
        merged = []
        buckets = [list(per_layout_cases[layout][level]) for layout in (1, 2, 3, 4)]
        while any(buckets):
            for bucket in buckets:
                if bucket:
                    merged.append(bucket.pop(0))
        assert len(merged) == 100, len(merged)
        for idx, case in enumerate(merged):
            case["split"] = "test" if idx % 5 == 4 else "train"
            case["id"] = f"VIS-{LEVELS.index(level)}{idx:03d}"
        cases_by_level[level] = merged
    all_cases = [case for level in LEVELS for case in cases_by_level[level]]
    print("total cases:", len(all_cases), Counter(c["split"] for c in all_cases), flush=True)

    async def render_all():
        rows = []
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=CHROME, headless=True, args=["--no-sandbox"])
            page = await browser.new_page()
            sample_saved = {}
            for idx, case in enumerate(all_cases):
                style_rng = random.Random(SEED * 1000 + idx)
                html_doc, w, h = build_html(case, style_rng)
                await page.set_viewport_size({"width": w, "height": h})
                await page.set_content(html_doc, wait_until="load")
                png = await page.screenshot(clip={"x": 0, "y": 0, "width": w, "height": h})
                paper = style_rng.choice(["cream", "white", "grey"])
                png = degrade_png(png, style_rng, paper)
                result = case["result"]
                rows.append({
                    "id": case["id"], "split": case["split"], "layout_type": LAYOUT_NAMES[case["layout"]],
                    "language": case["language"], "recipe": case["recipe"],
                    "image": {"bytes": png, "path": f"images/{case['id']}.png"},
                    "ground_truth_label_text": case["args"]["label_text"] or "",
                    "ground_truth_coa_text": case["args"]["coa_text"] or "",
                    "ground_truth_opencoa_json": case["opencoa_text"],
                    "reference_date": case["args"]["reference_date"],
                    "evidence_level": result["evidence_level"][:2],
                    "ap_codes": list(result["triggered_specs"]),
                    "authority_tiers": list(result["summary"]["authority_tiers_triggered"]),
                    "missing_artifacts": list(result["missing_artifacts"]),
                    "advisory_notes": list(result["advisory_notes"]),
                    "oracle_json": canon(result),
                })
                if case["layout"] not in sample_saved and case["split"] == "train":
                    sample_saved[case["layout"]] = True
                    (SAMPLES / f"type{case['layout']}.png").write_bytes(png)
                if (idx + 1) % 50 == 0:
                    print(f"  rendered {idx + 1}/{len(all_cases)}", flush=True)
            await browser.close()
        return rows

    rows = asyncio.run(render_all())

    # write parquet
    def write_parquet(rows_subset: list[dict], path: Path) -> None:
        image_struct = pa.struct([("bytes", pa.binary()), ("path", pa.string())])
        table = pa.table({
            "id": pa.array([r["id"] for r in rows_subset]),
            "split": pa.array([r["split"] for r in rows_subset]),
            "layout_type": pa.array([r["layout_type"] for r in rows_subset]),
            "language": pa.array([r["language"] for r in rows_subset]),
            "recipe": pa.array([r["recipe"] for r in rows_subset]),
            "image": pa.array([r["image"] for r in rows_subset], type=image_struct),
            "ground_truth_label_text": pa.array([r["ground_truth_label_text"] for r in rows_subset]),
            "ground_truth_coa_text": pa.array([r["ground_truth_coa_text"] for r in rows_subset]),
            "ground_truth_opencoa_json": pa.array([r["ground_truth_opencoa_json"] for r in rows_subset]),
            "reference_date": pa.array([r["reference_date"] for r in rows_subset]),
            "evidence_level": pa.array([r["evidence_level"] for r in rows_subset]),
            "ap_codes": pa.array([r["ap_codes"] for r in rows_subset], type=pa.list_(pa.string())),
            "authority_tiers": pa.array([r["authority_tiers"] for r in rows_subset], type=pa.list_(pa.string())),
            "missing_artifacts": pa.array([r["missing_artifacts"] for r in rows_subset], type=pa.list_(pa.string())),
            "advisory_notes": pa.array([r["advisory_notes"] for r in rows_subset], type=pa.list_(pa.string())),
            "oracle_json": pa.array([r["oracle_json"] for r in rows_subset]),
        })
        pq.write_table(table, path)

    write_parquet([r for r in rows if r["split"] == "train"], OUT / "train.parquet")
    write_parquet([r for r in rows if r["split"] == "test"], OUT / "test.parquet")

    dims = []
    for r in rows:
        with Image.open(io.BytesIO(r["image"]["bytes"])) as im:
            dims.append(im.size)
    stats = {
        "rows": len(rows), "split": dict(Counter(r["split"] for r in rows)),
        "layout_type": dict(Counter(r["layout_type"] for r in rows)),
        "language": dict(Counter(r["language"] for r in rows)),
        "evidence_level": dict(Counter(r["evidence_level"] for r in rows)),
        "recipe": dict(Counter(r["recipe"] for r in rows)),
        "ap_codes": dict(Counter(code for r in rows for code in r["ap_codes"])),
        "authority_tiers": dict(Counter(t for r in rows for t in r["authority_tiers"])),
        "missing_artifacts": dict(Counter(m for r in rows for m in r["missing_artifacts"])),
        "advisory_notes": dict(Counter(n.split(":")[0] for r in rows for n in r["advisory_notes"])),
        "min_dimensions": [min(d[0] for d in dims), min(d[1] for d in dims)],
        "max_dimensions": [max(d[0] for d in dims), max(d[1] for d in dims)],
        "total_image_mb": round(sum(len(r["image"]["bytes"]) for r in rows) / 1e6, 2),
    }
    files = {}
    for name in ("train.parquet", "test.parquet"):
        path = OUT / name
        files[name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
    for path in sorted(SAMPLES.glob("*.png")):
        files[f"samples/{path.name}"] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
    manifest = {"dataset": "Nutra-Forensics-Vision", "version": "1.0.0", "seed": SEED, "engine": ENGINE,
                "reference_dates": [REF, NMN_AFTER], "generated_at": REF, "license": "cc-by-4.0",
                "files": files, "stats": stats}
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "vision_v1_manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"sizes_mb": {k: round(v["bytes"] / 1e6, 2) for k, v in files.items() if k.endswith(".parquet")},
                      "levels": stats["evidence_level"], "layouts": stats["layout_type"], "langs": stats["language"],
                      "dims": [stats["min_dimensions"], stats["max_dimensions"]], "img_mb": stats["total_image_mb"]}))
    print("ap:", stats["ap_codes"], "| notes:", stats["advisory_notes"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
