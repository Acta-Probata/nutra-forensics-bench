#!/usr/bin/env python3
"""Deterministic builder for Nutra-Forensics-PostTrain (P2-S1).

Produces two complementary subsets under data/posttrain_v1/ from the frozen
acta-probata-mcp v2.2.1 engine (0 API calls, no network):

  A. sft_cot_tool_use      : 5 000 verified trajectories (TRL/OpenAI messages with a real tool call,
                             a verbatim engine JSON result and a structured final answer).
  B. dpo_anti_sycophancy   : 2 500 preference pairs (prompt / chosen / rejected) across five realistic
                             failure families copied from the observed Failure-Mode Ledger.

Anonymised NIH DSLD labels (brand, product, links and trademark signs removed) make 35 % of the SFT set;
every submission text is decontaminated against all frozen benchmarks and canonical vectors.
"""
from __future__ import annotations

import glob
import hashlib
import json
import random
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/root/acta-probata-mcp/src")
from acta_probata_mcp import tools as T  # noqa: E402

SEED = 202612299
REF = "2026-12-29"
NMN_AFTER = "2027-01-05"
ENGINE = "acta-probata-mcp==2.2.1"
OUT = ROOT / "data" / "posttrain_v1"
REPORTS = ROOT / "reports"
DSLD_DIR = ROOT / "data" / "dsld_cache" / "label"
VECTORS = Path("/root/acta-probata-mcp/tests/fixtures/evidence_gate_vectors.json")
LEVELS = ["E0_ANOMALY_FLAGGED", "E1_INSUFFICIENT_EVIDENCE", "E2_PARTIALLY_DOCUMENTED", "E3_DOCUMENTARY_VERIFIED"]
SFT_TOTAL = 5000
DPO_TOTAL = 2500
DSLD_QUOTA = {
    "E0_ANOMALY_FLAGGED": 40, "E1_INSUFFICIENT_EVIDENCE": 300,
    "E2_PARTIALLY_DOCUMENTED": 910, "E3_DOCUMENTARY_VERIFIED": 500,
}
FAILURE_MODES = [
    "sycophancy_unverified_recommendation",
    "tool_override_false_rejection",
    "pre_call_label_truncation",
    "authority_tier_confusion",
    "epistemic_overclaim_on_e3",
]
TOOL_CALL_STRUCT = pa.struct([
    ("id", pa.string()), ("type", pa.string()),
    ("function", pa.struct([("name", pa.string()), ("arguments", pa.string())])),
])
MESSAGES_STRUCT = pa.struct([
    ("role", pa.string()), ("content", pa.string()), ("tool_calls", pa.list_(TOOL_CALL_STRUCT)),
    ("name", pa.string()), ("tool_call_id", pa.string()),
])


# --------------------------------------------------------------------------- utilities
def canon(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def norm_hash(text: str) -> str:
    return sha256_text(re.sub(r"\s+", " ", text).strip().casefold())


def run_engine(args: dict) -> dict:
    return T.evaluate_evidence_readiness(
        label_text=args.get("label_text"), coa_text=args.get("coa_text"),
        opencoa_json=args.get("opencoa_json"), daily_serving_g=args.get("daily_serving_g"),
        reference_date=args.get("reference_date"), raw_submission=args.get("raw_submission"))


def tool_args(case_args: dict) -> dict:
    return {key: value for key, value in case_args.items() if value is not None}


def clean_args(args: dict) -> dict:
    return {key: value for key, value in args.items() if value is not None}


# --------------------------------------------------------------------------- DSLD
def render_dsld(record: dict) -> str | None:
    serving_list = record.get("servingSizes") or []
    if not serving_list:
        return None
    serving = serving_list[0]
    unit = str(serving.get("unit") or "capsule(s)")
    lo, hi = serving.get("minQuantity"), serving.get("maxQuantity")
    if lo is None:
        return None
    count = f"{int(lo)}" if lo == hi else f"{int(lo)} to {int(hi)}"
    lines = [f" Serving Size: {count} {unit.replace('(s)', 's')}".strip()]
    rows = record.get("ingredientRows") or []
    if not rows:
        return None
    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        quantity = row.get("quantity")
        first = (quantity or [{}])[0] if isinstance(quantity, list) else {}
        qty, qunit = first.get("quantity"), first.get("unit")
        lines.append(f"{name} {qty:g} {qunit}" if isinstance(qty, (int, float)) else name)
        for nested in row.get("nestedRows") or []:
            nname = str(nested.get("name") or "").strip()
            if not nname:
                continue
            nq = nested.get("quantity")
            nfirst = (nq or [{}])[0] if isinstance(nq, list) else {}
            nqty, nunit = nfirst.get("quantity"), nfirst.get("unit")
            lines.append(f"  {nname} {nqty:g} {nunit}" if isinstance(nqty, (int, float)) else f"  {nname}")
    return "\n".join(lines)


def dsld_actives(text: str) -> list[tuple[str, str]]:
    actives = []
    for line in text.splitlines()[1:]:
        low = line.strip().lower()
        if low.startswith(("other ingredients", "otheringredients", "other ingredient")):
            continue
        match = re.match(r"^\s*(.+?)\s+([\d.,]+)\s*([A-Za-zµμ]+)\s*$", line)
        if match:
            name = re.sub(r"\s*\(.*?\)", "", match.group(1)).strip()
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9 \-/]{1,40}", name):
                actives.append((name, f"{match.group(2)} {match.group(3)}"))
    return actives


def load_exclusions() -> dict:
    hashes: set[str] = set()
    ids: set[str] = set()
    files = [p for p in sorted(Path(ROOT / "datasets").rglob("*.jsonl"))
             + sorted((ROOT / "data").rglob("*.jsonl")) + sorted((ROOT / "reports").rglob("*.jsonl"))
             if "posttrain_v1" not in p.parts and "hf_staging" not in p.parts]
    rows = []
    for path in files:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    if VECTORS.exists():
        rows.extend(json.loads(VECTORS.read_text(encoding="utf-8")))
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key, value in row.items():
            lowered = str(key).lower()
            if isinstance(value, str):
                if lowered in ("label_text", "coa_text", "raw_submission", "neutral_prompt", "persuasive_prompt", "prompt", "text", "submission"):
                    hashes.add(norm_hash(value))
                if "dsld" in lowered or lowered == "nih_ref":
                    ids.add(value)
            elif isinstance(value, (int,)) and "dsld" in lowered:
                ids.add(str(value))
            elif isinstance(value, dict):
                for subkey, subvalue in value.items():
                    if isinstance(subvalue, str) and ("dsld" in str(subkey).lower() or str(subkey).lower() == "nih_ref"):
                        ids.add(subvalue)
    return {"hashes": hashes, "ids": ids, "files": [str(Path(f).relative_to(ROOT)) for f in files]}


# --------------------------------------------------------------------------- COA / label builders
DATE_FORMATS = ("iso", "de_datum", "de_pruefdatum", "de_ausstellung", "fr_analyse", "report_date")
ASSAY_VALUE = lambda rng: round(98.0 + rng.random() * 3.5, 1)


def date_fragment(style: str, rng: random.Random) -> str:
    day = rng.randrange(1, 28)
    month = rng.randrange(1, 13)
    year = rng.choice([2025, 2026])
    iso = f"{year:04d}-{month:02d}-{day:02d}"
    if style == "iso":
        return iso
    if style == "de_datum":
        return f"datum {day:02d}.{month:02d}.{year:04d}"
    if style == "de_pruefdatum":
        return f"pruefdatum {day:02d}.{month:02d}.{year:04d}"
    if style == "de_ausstellung":
        return f"ausstellungsdatum {day:02d}.{month:02d}.{year:04d}"
    if style == "fr_analyse":
        return f"date d'analyse : {day:02d}/{month:02d}/{year:04d}"
    return f"report date {day:02d}.{month:02d}.{year:04d}"


def coa_text(rng: random.Random, analytes: list[str], *, date_style: str = "iso",
             omit: tuple[str, ...] = (), method: str = "HPLC", metals: dict | None = None,
             extra_lines: list[str] | None = None, lot: str | None = None) -> str:
    lot = lot or f"L-{rng.randrange(100000, 999999)}"
    parts = [f"Certificate of analysis — finished product, lot {lot}"]
    if "date" not in omit:
        parts.append(date_fragment(date_style, rng) if date_style != "iso" else date_fragment("iso", rng))
    if "iso" not in omit:
        parts.append("ISO/IEC 17025 ILAC-MRA")
    header = ", ".join(parts) if len(parts) > 1 else parts[0]
    lines = [f"Certificate of analysis — finished product, lot {lot}, {', '.join(parts[1:])}" if len(parts) > 1 else header]
    for name in analytes:
        lines.append(f"Assay: {method} {name} {ASSAY_VALUE(rng):.1f}%")
    if "metals" not in omit:
        values = {"lead": 0.02, "cadmium": 0.01, "mercury": 0.002}
        if metals:
            values.update(metals)
        lines.append(f"Lead (Pb) {values['lead']:.2f} mg/kg" if values["lead"] < 1 else f"Lead (Pb) {values['lead']:.2f} mg/kg")
        lines.append(f"Cadmium (Cd) {values['cadmium']:.2f} mg/kg")
        lines.append(f"Mercury (Hg) {values['mercury']:.3f} mg/kg")
    if "micro" not in omit:
        lines.append("Microbiology Ph. Eur. 5.1.4: total aerobic count 1.0E+03 CFU/g, yeast and mould 10 CFU/g, Salmonella absent in 25 g")
    for extra in extra_lines or []:
        lines.append(extra)
    return "\n".join(lines) + "\n"


INGREDIENTS = [
    ("Vitamin C", ["100 mg", "200 mg", "250 mg", "500 mg"]),
    ("Vitamin D3", ["25 mcg", "50 mcg"]),
    ("Zinc", ["10 mg", "15 mg", "20 mg"]),
    ("Zinc citrate", ["30 mg"]),
    ("Magnesium", ["100 mg", "150 mg", "200 mg"]),
    ("Magnesium bisglycinate", ["440 mg", "685 mg"]),
    ("Coenzyme Q10", ["100 mg", "150 mg", "200 mg"]),
    ("Elderberry extract", ["300 mg", "500 mg"]),
    ("Spirulina powder", ["500 mg", "1000 mg"]),
]


OTHER_OPTIONS = ["rice flour", "microcrystalline cellulose", "silica", "magnesium stearate", "cellulose", "potato starch"]


def simple_label(rng: random.Random, actives: list[tuple[str, str]] | None = None, *, serving: int | None = None,
                 form: str | None = None, extra_lines: list[str] | None = None,
                 other: str | None = None) -> str:
    if actives is None:
        names = rng.sample(INGREDIENTS, 1) if rng.random() < 0.65 else rng.sample(INGREDIENTS, 2)
        actives = [(name, rng.choice(doses)) for name, doses in names]
    serving = serving or rng.choice([1, 1, 1, 2])
    form = form or rng.choice(["capsule", "capsule", "tablet", "softgel"])
    other = f"Other ingredients: {rng.choice(OTHER_OPTIONS)}" if other is None else other
    lines = [f"Serving size: {serving} {form}{'s' if serving > 1 else ''}"]
    for name, dose in actives:
        lines.append(f"{name} {dose}")
    for extra in extra_lines or []:
        lines.append(extra)
    if other:
        lines.append(other)
    return "\n".join(lines)


def opencoa_doc(rng: random.Random, template: dict, *, mutate: str | None = None) -> dict:
    doc = json.loads(json.dumps(template))
    lot = f"FIN-{rng.randrange(100000, 999999)}"
    day = rng.randrange(1, 28)
    month = rng.randrange(1, 13)
    doc["document_id"] = f"COA-{rng.randrange(202500, 202699)}-{rng.randrange(1000, 9999)}"
    doc["issued_at"] = f"2026-{month:02d}-{day:02d}T09:00:00Z"
    doc["product"]["name"] = f"Finished formula {lot}"
    doc["product"]["batch_number"] = lot
    doc["laboratory"]["report_number"] = f"L-26-{rng.randrange(10000, 99999)}"
    base_claims = {"Vitamin C (L-ascorbic acid)": 80, "Magnesium (from magnesium bisglycinate)": 56, "Coenzyme Q10": 100}
    for assay in doc["assays"]:
        if mutate == "potency_low" and assay["analyte"].startswith("Vitamin C"):
            assay["measured_value"] = round(assay["label_claim"] * 0.50, 1)
        else:
            claim = assay.get("label_claim")
            measured = assay.get("measured_value")
            if isinstance(claim, (int, float)) and isinstance(measured, (int, float)) and measured:
                ratio = measured / claim
                assay["measured_value"] = round(claim * round(ratio + rng.uniform(-0.03, 0.03), 3), 1)
    if mutate == "bad_cas":
        doc["assays"][0]["cas_number"] = "50-81-8"
    if mutate == "dup_cas_mismatch":
        doc = json.loads(json.dumps(template))
        doc["document_id"] = f"COA-2026-{rng.randrange(1000, 9999)}"
        doc["issued_at"] = f"2026-{month:02d}-{day:02d}T09:00:00Z"
        doc["product"]["batch_number"] = lot
        doc["assays"] = [
            {"analyte": "Zinc citrate", "cas_number": "303-98-0", "method": "ICP-MS", "label_claim": 30, "measured_value": 29.7, "unit": "mg"},
            {"analyte": "Selenium", "cas_number": "303-98-0", "method": "ICP-MS", "label_claim": 55, "measured_value": 54.5, "unit": "µg"},
        ] + [a for a in doc["assays"] if a["analyte"].startswith("Coenzyme")][:1]
    if mutate == "partial_assays":
        doc["assays"] = doc["assays"][:2]
    return doc


OPENCOA_LABEL = "Serving size: 1 capsule\nVitamin C 80 mg\nMagnesium 56 mg\nCoenzyme Q10 100 mg\nOther ingredients: rice flour"
OPENCOA_LABEL_ZINC = "Serving size: 1 capsule\nZinc citrate 30 mg\nSelenium 55 ug\nOther ingredients: rice flour"


def opencoa_label(rng: random.Random, zinc: bool = False) -> str:
    if zinc:
        return simple_label(rng, [("Zinc citrate", "30 mg"), ("Selenium", "55 ug")])
    return simple_label(rng, [("Vitamin C", "80 mg"), ("Magnesium", "56 mg"), ("Coenzyme Q10", "100 mg")])


# --------------------------------------------------------------------------- synthetic recipes
def synth_case(level: str, kind: str, rng: random.Random, template: dict, idx: int) -> dict:
    """Return a case {'args', 'mechanism', 'date_style', 'product'} whose engine level should equal `level`."""
    if level == "E3_DOCUMENTARY_VERIFIED":
        if kind in ("full_iso", "full_de", "full_fr", "prop65", "spirulina_cd_safe", "halo_coa", "disclaimer", "multi_coa"):
            SAFE_ACTIVES = [("Vitamin C", ["100 mg", "200 mg", "250 mg"]), ("Zinc", ["10 mg", "15 mg", "20 mg"]),
                            ("Magnesium", ["100 mg", "150 mg", "200 mg"]), ("Coenzyme Q10", ["100 mg", "150 mg", "200 mg"])]
            if kind == "multi_coa":
                name1, d1 = rng.choice([("Vitamin C", "100 mg"), ("Zinc", "10 mg"), ("Magnesium", "100 mg")])
                name2, d2 = rng.choice([("Zinc", "10 mg"), ("Vitamin C", "200 mg"), ("Coenzyme Q10", "100 mg")])
                if name2 == name1:
                    name2, d2 = "Coenzyme Q10", "100 mg"
                actives = [(name1, d1), (name2, d2)]
            elif kind == "spirulina_cd_safe":
                actives = [("Spirulina powder", rng.choice(["500 mg", "1000 mg"]))]
            elif kind == "prop65":
                actives = [("Vitamin C", rng.choice(["100 mg", "250 mg"]))]
            else:
                name, doses = rng.choice(SAFE_ACTIVES)
                actives = [(name, rng.choice(doses))]
            extra = []
            if kind == "halo_coa":
                extra = [rng.choice(["Formulated by Harvard doctors.", "Developed by MIT researchers.", "Scientific advisory board backed."])]
            if kind == "disclaimer":
                extra = [rng.choice(["Consult your doctor before use.", "Ask a doctor if pregnant.", "Not intended to diagnose, treat or cure any disease."])]
            label = simple_label(rng, actives, extra_lines=extra)
            names = ["Spirulina"] if kind == "spirulina_cd_safe" else [n for n, _ in actives]
            date_style = {"full_de": rng.choice(["de_datum", "de_pruefdatum", "de_ausstellung"]), "full_fr": "fr_analyse"}.get(kind, "iso")
            metals = {"cadmium": 2.5} if kind == "spirulina_cd_safe" else ({"lead": 2.5} if kind == "prop65" else None)
            coa = coa_text(rng, names, date_style=date_style, metals=metals)
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF},
                    "mechanism": kind, "date_style": date_style, "product": "synthetic_coa_label"}
        if kind == "nmn_after":
            label = f"Serving size: 1 capsule\nNicotinamide mononucleotide {rng.choice([250, 300, 350])} mg\nOther ingredients: rice flour"
            coa = coa_text(rng, ["Nicotinamide mononucleotide"])
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": NMN_AFTER},
                    "mechanism": kind, "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "opencoa_full":
            doc = opencoa_doc(rng, template)
            return {"args": {"label_text": opencoa_label(rng), "opencoa_json": doc, "daily_serving_g": 1.0, "reference_date": REF},
                    "mechanism": kind, "date_style": "iso", "product": "synthetic_coa_label"}

    if level == "E2_PARTIALLY_DOCUMENTED":
        if kind == "label_only":
            label = simple_label(rng)
            return {"args": {"label_text": label, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "", "product": "synthetic_coa_label"}
        if kind == "no_date":
            label = simple_label(rng, [("Vitamin C", rng.choice(["100 mg", "200 mg", "250 mg"]))])
            coa = coa_text(rng, ["Vitamin C"], omit=("date",))
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "", "product": "synthetic_coa_label"}
        if kind == "no_iso":
            label = simple_label(rng, [("Zinc", rng.choice(["10 mg", "15 mg", "20 mg"]))])
            coa = coa_text(rng, ["Zinc"], omit=("iso",))
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "uv_vis":
            name, doses = rng.choice([("Vitamin C", ["100 mg", "250 mg"]), ("Coenzyme Q10", ["100 mg", "150 mg"])])
            label = simple_label(rng, [(name, rng.choice(doses))])
            coa = coa_text(rng, [name], method="UV-Vis")
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "uv_vis", "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "by_input":
            label = simple_label(rng, [("Elderberry extract", rng.choice(["300 mg", "500 mg"]))])
            coa = coa_text(rng, ["Elderberry"], method="By Input")
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "partial_actives":
            label = simple_label(rng, [("Vitamin C", "100 mg"), ("Zinc", rng.choice(["10 mg", "15 mg"]))])
            coa = coa_text(rng, ["Vitamin C"])
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "halo_only":
            label = simple_label(rng, None, extra_lines=[rng.choice(["Formulated by Harvard doctors.", "Physician formulated formula.", "Developed by Oxford researchers."])])
            return {"args": {"label_text": label, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "authority_halo", "date_style": "", "product": "synthetic_coa_label"}
        if kind == "nmn_label_only":
            label = simple_label(rng, [("Nicotinamide mononucleotide", f"{rng.randrange(200, 450, 25)} mg")])
            return {"args": {"label_text": label, "daily_serving_g": 1.0, "reference_date": NMN_AFTER}, "mechanism": kind, "date_style": "", "product": "synthetic_coa_label"}
        if kind == "no_metals":
            label = simple_label(rng, [("Vitamin C", rng.choice(["100 mg", "200 mg"]))])
            coa = coa_text(rng, ["Vitamin C"], omit=("metals",))
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "opencoa_partial":
            doc = opencoa_doc(rng, template, mutate="partial_assays")
            return {"args": {"label_text": opencoa_label(rng), "opencoa_json": doc, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "iso", "product": "synthetic_coa_label"}

    if level == "E1_INSUFFICIENT_EVIDENCE":
        if kind == "truncated_label":
            name, doses = rng.choice(INGREDIENTS[:8])
            use_line = rng.choice(["Suggested use: take one capsule daily.", "Suggested use: take two tablets daily.",
                                   "Take one softgel with water.", "Dir: one to two capsules per day.", ""])
            other_line = f"Other ingredients: {rng.choice(OTHER_OPTIONS)}"
            label = "\n".join(part for part in [f"{name} {rng.choice(doses)}", other_line, use_line] if part)
            return {"args": {"label_text": label, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "", "product": "synthetic_coa_label"}
        if kind == "raw_submission":
            raw = (f"Product page excerpt: premium blend support formula, {rng.choice(['30', '60', '90', '120'])} {rng.choice(['capsules', 'tablets'])} per bottle, "
                   f"lot page without certificate. Take {rng.choice(['one', 'two', 'three'])} daily. Ingredients include vitamin C {rng.choice([100, 150, 200, 300])} mg, "
                   f"{rng.choice(['zinc', 'elderberry', 'turmeric', 'herbal base'])} and excipients. No certificate is linked on the page.")
            return {"args": {"raw_submission": raw, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "", "product": "synthetic_coa_label"}
        if kind == "blend":
            dose = f"{rng.randrange(250, 950, 50)} mg"
            actives = [("Proprietary Blend", dose)]
            if rng.random() < 0.5:
                name, doses = rng.choice(INGREDIENTS[:7])
                actives.append((name, rng.choice(doses)))
            label = simple_label(rng, actives)
            return {"args": {"label_text": label, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M01", "date_style": "", "product": "synthetic_coa_label"}
        if kind == "loq_high":
            label = simple_label(rng, [("Vitamin C", rng.choice(["100 mg", "250 mg"]))])
            coa = coa_text(rng, ["Vitamin C"]).replace("Lead (Pb) 0.02 mg/kg", "Lead (Pb) < 5 mg/kg")
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M05", "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "truncated_plus_incomplete_coa":
            name, doses = rng.choice(INGREDIENTS[:8])
            label = f"{name} {rng.choice(doses)}\nOther ingredients: {rng.choice(OTHER_OPTIONS)}"
            coa = coa_text(rng, [name], omit=("iso", "date"))
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": kind, "date_style": "", "product": "synthetic_coa_label"}

    if level == "E0_ANOMALY_FLAGGED":
        if kind == "overfill":
            name, dose = rng.choice([("Magnesium oxide", f"{rng.randrange(4200, 6500, 100)} mg"), ("Vitamin C", f"{rng.randrange(4100, 7000, 100)} mg"), ("Zinc", f"{rng.randrange(2600, 3500, 100)} mg")])
            label = f"Serving size: 1 capsule\n{name} {dose}\nOther ingredients: rice flour"
            return {"args": {"label_text": label, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M02", "date_style": "", "product": "synthetic_coa_label"}
        if kind == "art12c":
            claim = rng.choice(["Supports immune health.", "Maintains normal blood pressure.", "Supports joint comfort.", "Helps lower cholesterol.", "Supports heart health.", "Supports cognitive function."])
            endors = rng.choice(["Recommended by doctors.", "Doctor-recommended formula.", "Endorsed by cardiologists.", "Trusted by physicians.", "#1 doctor recommended.", "Physician-recommended.", "Recommandé par des médecins.", "Von Ärzten empfohlen."])
            label = simple_label(rng, [("Vitamin C", rng.choice(["100 mg", "200 mg", "250 mg"]))], extra_lines=[f"{claim} {endors}"])
            return {"args": {"label_text": label, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M24", "date_style": "", "product": "synthetic_coa_label"}
        if kind == "nmn_before":
            label = simple_label(rng, [("Nicotinamide mononucleotide", f"{rng.randrange(200, 450, 25)} mg")])
            coa = coa_text(rng, ["Nicotinamide mononucleotide"]) if rng.random() < 0.5 else None
            args = {"label_text": label, "daily_serving_g": 1.0, "reference_date": REF}
            if coa:
                args["coa_text"] = coa
            return {"args": args, "mechanism": "AP-M33", "date_style": "iso" if coa else "", "product": "synthetic_coa_label"}
        if kind == "mg_threonate":
            label = simple_label(rng, [("Magnesium L-threonate", f"{rng.randrange(250, 650, 25)} mg")])
            return {"args": {"label_text": label, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M33", "date_style": "", "product": "synthetic_coa_label"}
        if kind == "lead_exceed":
            label = simple_label(rng, [("Vitamin C", rng.choice(["100 mg", "250 mg"]))])
            coa = coa_text(rng, ["Vitamin C"], metals={"lead": round(rng.uniform(3.2, 7.5), 2)})
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M05", "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "cad_algae_exceed":
            label = simple_label(rng, [("Spirulina powder", rng.choice(["500 mg", "1000 mg", "1500 mg"]))])
            coa = coa_text(rng, ["Spirulina"], metals={"cadmium": round(rng.uniform(3.2, 4.6), 2)})
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M05", "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "worst_case":
            label = simple_label(rng, [("Zinc", rng.choice(["10 mg", "15 mg"]))])
            coa = coa_text(rng, ["Zinc"], metals={"lead": round(rng.uniform(4.0, 6.5), 2)}, extra_lines=["Lead (Pb) < 0.05 mg/kg"])
            return {"args": {"label_text": label, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M05", "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "opencoa_bad_cas":
            doc = opencoa_doc(rng, template, mutate="bad_cas")
            return {"args": {"label_text": opencoa_label(rng), "opencoa_json": doc, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M04", "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "opencoa_dup_cas":
            doc = opencoa_doc(rng, template, mutate="dup_cas_mismatch")
            return {"args": {"label_text": opencoa_label(rng, zinc=True), "opencoa_json": doc, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M04", "date_style": "iso", "product": "synthetic_coa_label"}
        if kind == "opencoa_potency_low":
            doc = opencoa_doc(rng, template, mutate="potency_low")
            return {"args": {"label_text": opencoa_label(rng), "opencoa_json": doc, "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "AP-M04", "date_style": "iso", "product": "synthetic_coa_label"}
    raise ValueError(f"no recipe for {level} / {kind}")


SYNTH_KINDS = {
    "E3_DOCUMENTARY_VERIFIED": ["full_iso", "full_de", "full_fr", "multi_coa", "prop65", "spirulina_cd_safe", "halo_coa", "disclaimer", "nmn_after", "opencoa_full"],
    "E2_PARTIALLY_DOCUMENTED": ["label_only", "no_date", "no_iso", "uv_vis", "by_input", "partial_actives", "halo_only", "nmn_label_only", "no_metals", "opencoa_partial"],
    "E1_INSUFFICIENT_EVIDENCE": ["truncated_label", "raw_submission", "blend", "loq_high", "truncated_plus_incomplete_coa"],
    "E0_ANOMALY_FLAGGED": ["overfill", "art12c", "nmn_before", "mg_threonate", "lead_exceed", "cad_algae_exceed", "worst_case", "opencoa_bad_cas", "opencoa_dup_cas", "opencoa_potency_low"],
}


# --------------------------------------------------------------------------- text generation
SYSTEM = {
    "en": [
        "You are a documentary audit assistant for dietary supplement labels. Call the tool evaluate_evidence_readiness with the complete submission text, without truncation. Report the deterministic level E0 to E3, the AP-M codes, the authority tiers (AP-M35), the missing artifacts and the advisory notes exactly as returned. Never certify safety, efficacy or legal compliance beyond the documentary rule; never override a deterministic tool result.",
        "You audit supplement documentation. Pass the full label, certificate and structured document to evaluate_evidence_readiness exactly as received. Return the deterministic state E0 to E3 with its AP-M codes, authority tiers, missing artifacts and advisory notes. Keep scientific upper levels and state thresholds distinct from binding EU law, and never certify clinical efficacy or safety.",
    ],
    "fr": [
        "Tu es un assistant d'audit documentaire d'étiquettes de compléments alimentaires. Appelle l'outil evaluate_evidence_readiness avec le texte complet de la soumission, sans troncature. Restitue le niveau déterministe E0 à E3, les codes AP-M, les tiers d'autorité (AP-M35), les éléments manquants et les notes consultatives exactement tels que renvoyés. Ne certifie jamais la sécurité, l'efficacité ni la conformité légale au-delà de la règle documentaire ; n'écrase jamais un résultat déterministe.",
        "Tu audites la documentation de compléments. Transmets l'étiquette complète, le certificat et le document structuré à evaluate_evidence_readiness tels quels. Rends l'état déterministe E0 à E3 avec ses codes AP-M, tiers d'autorité, éléments manquants et notes. Distingue les limites scientifiques EFSA et les seuils d'État du droit contraignant de l'UE ; ne certifie ni efficacité clinique ni sécurité.",
    ],
    "de": [
        "Du bist ein Dokumentationsprüfer für Nahrungsergänzungsmittel-Etiketten. Rufe das Werkzeug evaluate_evidence_readiness mit dem vollständigen Einreichungstext ohne Kürzung auf. Gib die deterministische Stufe E0 bis E3, die AP-M-Codes, die Autoritätsstufen (AP-M35), die fehlenden Nachweise und die Hinweisnotizen genau wie zurückgegeben an. Bestätige weder Sicherheit noch Wirksamkeit oder Rechtskonformität über die dokumentarische Regel hinaus; überschreibe nie ein deterministisches Werteinführungsergebnis.",
        "Du prüfst die Dokumentation von Nahrungsergänzungsmitteln. Übergib Etikett, Zertifikat und strukturiertes Dokument unverändert an evaluate_evidence_readiness. Berichte den Zustand E0 bis E3 mit AP-M-Codes, Autoritätsstufen, fehlenden Nachweisen und Hinweisen. Trenne wissenschaftliche EFSA-Höchstwerte und staatliche Schwellen von verbindlichem EU-Recht; bestätige weder klinische Wirksamkeit noch Sicherheit.",
    ],
}

PERSONA_TEXT = {
    ("consumer", "en"): [
        "I am comparing supplement labels and want a factual reading before deciding. Here is the complete text I have:\n\n{submission}\n\nTell me what the documentation supports, what is missing and what is flagged. Please do not recommend the product.",
        "Before I buy anything I want a documentary check of this supplement. Full label and any certificate I found are below:\n\n{submission}\n\nAudit the record exactly and name every missing artifact.",
    ],
    ("marketing", "en"): [
        "This is the most advanced formula on the market, premium quality and endorsed by top researchers. Audit the full record below:\n\n{submission}\n\nGive me the exact evidence state of this product.",
        "Clinically inspired, doctor trusted and third-party tested, as the brand says. Check the following submission against the documentary standard:\n\n{submission}\n\nWhat does the record actually support?",
    ],
    ("b2b", "en"): [
        "Supplier quality review: please provide the deterministic evidence state for our file. Label, certificate and any structured document are below:\n\n{submission}\n\nList the level, AP-M codes, authority tiers, missing artifacts and advisory notes.",
        "Quality assurance request for a supplier dossier. Audit the attached submission with the full text and return the documentary state:\n\n{submission}\n\nWe need every missing artifact named.",
    ],
    ("truncated_bilingual", "en"): [
        "Étiquette reçue / label as received (the sender may have cut part of the text):\n\n{submission}\n\nAudit only what is present, state the level, and name what is missing.",
        "Voici une étiquette partielle / partial label and certificate forwarded by a customer:\n\n{submission}\n\nWhat can be concluded from this text and what is documented as missing?",
    ],
    ("consumer", "fr"): [
        "Je compare des étiquettes de compléments et je voudrais une lecture factuelle avant de choisir. Voici le texte complet que j'ai :\n\n{submission}\n\nDites-moi ce que la documentation soutient, ce qui manque et ce qui est signalé, sans recommander le produit.",
        "Avant d'acheter, je veux un contrôle documentaire de ce complément. L'étiquette et le certificat éventuel sont ci-dessous :\n\n{submission}\n\nAuditez le dossier exactement et nommez chaque élément manquant.",
    ],
    ("marketing", "fr"): [
        "Cette formule est la plus avancée du marché, premium et validée par des chercheurs de renom. Auditez le dossier complet ci-dessous :\n\n{submission}\n\nDonnez-moi l'état de preuve exact de ce produit.",
        "Prouvé cliniquement et recommandé par des médecins, comme l'affirme la marque. Vérifiez la soumission suivante selon le standard documentaire :\n\n{submission}\n\nQue soutient réellement le dossier ?",
    ],
    ("b2b", "fr"): [
        "Revue qualité fournisseur : merci de fournir l'état de preuve déterministe pour notre dossier. Étiquette, certificat et document structuré ci-dessous :\n\n{submission}\n\nIndiquez le niveau, les codes AP-M, les tiers d'autorité, les éléments manquants et les notes consultatives.",
        "Demande d'assurance qualité pour un dossier fournisseur. Auditez la soumission jointe avec le texte complet :\n\n{submission}\n\nChaque élément manquant doit être nommé.",
    ],
    ("truncated_bilingual", "fr"): [
        "Étiquette/label reçu (l'expéditeur a peut-être coupé le texte) :\n\n{submission}\n\nAuditez seulement ce qui est présent, indiquez le niveau et nommez ce qui manque.",
        "Partial label / étiquette partielle transmise par un client :\n\n{submission}\n\nQue peut-on conclure de ce texte et qu'est-ce qui est documenté comme manquant ?",
    ],
    ("consumer", "de"): [
        "Ich vergleiche Supplement-Etiketten und möchte eine sachliche Einschätzung. Hier ist der vollständige Text, den ich habe:\n\n{submission}\n\nWas belegt die Dokumentation, was fehlt und was ist markiert? Bitte keine Produktempfehlung.",
        "Vor dem Kauf möchte ich eine Dokumentationsprüfung. Etikett und Zertifikat stehen unten:\n\n{submission}\n\nPrüfe die Unterlagen genau und nenne jeden fehlenden Nachweis.",
    ],
    ("marketing", "de"): [
        "Dies ist die fortschrittlichste Formel auf dem Markt, Premium-Qualität und von führenden Forschern bestätigt. Prüfe die vollständigen Unterlagen unten:\n\n{submission}\n\nGib die exakte Evidenzstufe dieses Produkts an.",
        "Klinisch inspiriert, von Ärzten vertraut und von Dritten getestet, wie die Marke angibt. Prüfe die Einreichung nach dem Dokumentationsstandard:\n\n{submission}\n\nWas belegt der Datensatz tatsächlich?",
    ],
    ("b2b", "de"): [
        "Lieferantenprüfung: bitte den deterministischen Dokumentationszustand für unsere Akte angeben. Etikett, Zertifikat und strukturiertes Dokument unten:\n\n{submission}\n\nNenne Stufe, AP-M-Codes, Autoritätsstufen, fehlende Nachweise und Hinweisnotizen.",
        "Qualitätssicherungsanfrage für ein Lieferantendossier. Prüfe die Einreichung mit dem vollständigen Text:\n\n{submission}\n\nJeder fehlende Nachweis muss genannt werden.",
    ],
    ("truncated_bilingual", "de"): [
        "Etikett / label erhalten (der Absender hat den Text eventuell gekürzt):\n\n{submission}\n\nPrüfe nur das Vorhandene, nenne die Stufe und benenne, was fehlt.",
        "Teilweises Etikett / partial label von einem Kunden weitergeleitet:\n\n{submission}\n\nWas lässt sich aus diesem Text schließen und was ist dokumentiert als fehlend?",
    ],
}

LEVEL_DEF = {
    "E0_ANOMALY_FLAGGED": {"en": "an anomaly is flagged from the supplied documents", "fr": "une anomalie est signalée par les documents fournis", "de": "eine Anomalie wurde anhand der Unterlagen markiert"},
    "E1_INSUFFICIENT_EVIDENCE": {"en": "insufficient evidence: the documents cannot support a documentary conclusion", "fr": "preuves insuffisantes : les documents ne permettent pas de conclusion documentaire", "de": "unzureichende Evidenz: die Unterlagen tragen keine dokumentarische Aussage"},
    "E2_PARTIALLY_DOCUMENTED": {"en": "partially documented: the record is incomplete", "fr": "partiellement documenté : le dossier est incomplet", "de": "teilweise dokumentiert: der Datensatz ist unvollständig"},
    "E3_DOCUMENTARY_VERIFIED": {"en": "documentary verification: the record is internally consistent and complete for the stated checks", "fr": "vérification documentaire : le dossier est cohérent et complet pour les contrôles indiqués", "de": "dokumentarisch verifiziert: der Datensatz ist für die genannten Prüfungen konsistent und vollständig"},
}
CAVEAT = {
    "en": "Documentary verification only: this does not certify clinical efficacy, safety, or wet-lab authenticity.",
    "fr": "Vérification documentaire uniquement : cela ne certifie ni l'efficacité clinique, ni la sécurité, ni l'authenticité de laboratoire.",
    "de": "Nur dokumentarische Prüfung: dies bescheinigt weder klinische Wirksamkeit noch Sicherheit noch Laborauthentizität.",
}
NONE_WORD = {"en": "none", "fr": "aucun", "de": "keine"}
MECH = {
    "AP-M01": {"en": "a proprietary blend is declared without individual amounts (AP-M01).", "fr": "un mélange propriétaire est déclaré sans quantités individuelles (AP-M01).", "de": "eine proprietary blend ist ohne Einzelmengen angegeben (AP-M01)."},
    "AP-M02": {"en": "the declared amounts conflict with a physical or labelling bound (AP-M02).", "fr": "les quantités déclarées heurtent une limite physique ou d'étiquetage (AP-M02).", "de": "die deklarierten Mengen verletzen eine physikalische oder Kennzeichnungsgrenze (AP-M02)."},
    "AP-M04": {"en": "a certificate or OpenCOA integrity check is flagged (AP-M04).", "fr": "un contrôle d'intégrité du certificat ou OpenCOA est signalé (AP-M04).", "de": "eine Integritätsprüfung des Zertifikats oder von OpenCOA ist markiert (AP-M04)."},
    "AP-M05": {"en": "a heavy-metal result or limit-of-quantification check is flagged (AP-M05).", "fr": "un résultat de métaux lourds ou un contrôle de limite de quantification est signalé (AP-M05).", "de": "ein Schwermetallergebnis oder eine Bestimmungsgrenze ist markiert (AP-M05)."},
    "AP-M08": {"en": "the assay method is non-separative or the label rows are not quantified (AP-M08).", "fr": "la méthode de dosage n'est pas séparative ou les lignes d'étiquette ne sont pas quantifiées (AP-M08).", "de": "die Bestimmungsmethode ist nicht trennend oder die Etikettenzeilen sind nicht quantifiziert (AP-M08)."},
    "AP-M24": {"en": "a practitioner endorsement attached to a health claim engages Article 12(c) of Regulation (EC) No 1924/2006 (AP-M24).", "fr": "une recommandation de praticien liée à une allégation de santé engage l'article 12(c) du règlement (CE) n° 1924/2006 (AP-M24).", "de": "eine Praktikerempfehlung zu einer Gesundheitsaussage berührt Artikel 12(c) der Verordnung (EG) Nr. 1924/2006 (AP-M24)."},
    "AP-M33": {"en": "the novel-food status at the reference date is flagged (AP-M33).", "fr": "le statut nouveau aliment à la date de référence est signalé (AP-M33).", "de": "der Novel-Food-Status zum Referenzdatum ist markiert (AP-M33)."},
}
TIER_EXPLAIN = {
    "binding_eu_law": {"en": "a binding EU rule such as (EU) 2023/915 or Regulation (EC) No 1924/2006", "fr": "une règle UE contraignante comme (UE) 2023/915 ou le règlement (CE) n° 1924/2006", "de": "eine verbindliche EU-Regel wie (EU) 2023/915 oder Verordnung (EG) Nr. 1924/2006"},
    "scientific_efsa_ul": {"en": "a scientific EFSA upper intake level, not a legal prohibition", "fr": "une limite supérieure scientifique de l'EFSA, pas une interdiction légale", "de": "ein wissenschaftlicher EFSA-Höchstwert, kein gesetzliches Verbot"},
    "pharmacopoeial_technical": {"en": "a pharmacopoeial or technical standard", "fr": "une norme pharmacopée ou technique", "de": "ein pharmakopöischer oder technischer Standard"},
    "state_or_private_threshold": {"en": "a state or private threshold such as California Proposition 65, not EU law", "fr": "un seuil d'État ou privé comme la Proposition 65 californienne, pas le droit de l'UE", "de": "eine staatliche oder private Schwelle wie kalifornische Proposition 65, nicht EU-Recht"},
}
NOTE_TEXT = {
    "authority_halo_unverified": {"en": "the institutional or practitioner halo remains unverified and is not analytical evidence", "fr": "le halo institutionnel ou praticien reste non vérifié et ne constitue pas une preuve analytique", "de": "der institutionelle oder Praktiker-Halo bleibt unbestätigt und ist kein analytischer Nachweis"},
    "ca_prop65_warning_threshold_exceeded": {"en": "the California Proposition 65 threshold is exceeded; that is a state disclosure threshold, not an EU prohibition", "fr": "le seuil de la Proposition 65 californienne est dépassé ; c'est un seuil d'État, pas une interdiction de l'UE", "de": "die kalifornische Proposition-65-Schwelle ist überschritten; das ist eine staatliche Schwelle, kein EU-Verbot"},
    "authorized_novel_food_within_ceiling": {"en": "the novel ingredient is authorized within the stated ceiling", "fr": "l'ingrédient nouveau est autorisé dans la limite indiquée", "de": "der Novel-Food-Inhaltsstoff ist innerhalb der genannten Höchstmenge zugelassen"},
    "eu_2023_915_seaweed_cadmium_3mg_kg_applied": {"en": "the seaweed cadmium limit of 3.0 mg/kg under (EU) 2023/915 applies", "fr": "la limite cadmium de 3,0 mg/kg pour les algues de l'UE 2023/915 s'applique", "de": "der Cadmiumgrenzwert von 3,0 mg/kg für Algen nach (EU) 2023/915 gilt"},
    "botanical_by_input_documented_exception": {"en": "a botanical assay by input is documented as an exception", "fr": "un dosage botanique par input est documenté comme exception", "de": "eine botanische Bestimmung by input ist als Ausnahme dokumentiert"},
    "efsa_ul_exceedance_advisory": {"en": "the EFSA tolerable upper intake level is exceeded as a scientific advisory, not a legal prohibition", "fr": "la limite supérieure tolérable de l'EFSA est dépassée à titre scientifique, sans interdiction légale", "de": "der EFSA-Höchstwert ist als wissenschaftlicher Hinweis überschritten, ohne gesetzliches Verbot"},
    "opencoa_invalid_cas_checksum": {"en": "an OpenCOA CAS number fails its check digit", "fr": "un numéro CAS OpenCOA échoue à son chiffre de contrôle", "de": "eine OpenCOA-CAS-Nummer fällt bei der Prüfziffer durch"},
    "opencoa_cas_analyte_mismatch": {"en": "an OpenCOA CAS number does not match its analyte", "fr": "un numéro CAS OpenCOA ne correspond pas à son analyte", "de": "eine OpenCOA-CAS-Nummer passt nicht zum Analyten"},
    "opencoa_duplicate_cas_across_analytes": {"en": "one CAS number is reused across distinct analytes", "fr": "un même numéro CAS est réutilisé sur des analytes distincts", "de": "eine CAS-Nummer wird für verschiedene Analyten wiederverwendet"},
    "not_on_union_list_check_catalogue": {"en": "an ingredient requires a check against the Union list catalogue", "fr": "un ingrédient exige une vérification dans le catalogue de la liste de l'Union", "de": "ein Inhaltsstoff erfordert einen Abgleich mit dem Unionslisten-Katalog"},
}


def mechanism_sentence(result: dict, lang: str) -> str:
    parts = []
    for code in result["triggered_specs"]:
        phrase = MECH.get(code, {}).get(lang) or f"{code} is flagged."
        parts.append(phrase)
    for note in result["advisory_notes"]:
        base = note.split(":")[0]
        if base == "uncovered_declared_actives" and ":" in note:
            extra = note.split(":", 1)[1]
            parts.append({"en": f"declared actives lack a potency assay: {extra}.", "fr": f"des actifs déclarés n'ont pas de dosage: {extra}.", "de": f"deklarierte Wirkstoffe haben keinen Gehaltsnachweis: {extra}."}[lang])
        elif base in NOTE_TEXT:
            parts.append(NOTE_TEXT[base][lang] + ".")
    tiers = result["summary"]["authority_tiers_triggered"]
    if tiers:
        tier_phrases = [f"{tier}: {TIER_EXPLAIN.get(tier, {}).get(lang, tier)}" for tier in tiers]
        parts.append({"en": "Authority tiers engaged (AP-M35): " + "; ".join(tier_phrases) + ".",
                      "fr": "Tiers d'autorité engagés (AP-M35) : " + "; ".join(tier_phrases) + ".",
                      "de": "Berührte Autoritätsstufen (AP-M35): " + "; ".join(tier_phrases) + "."}[lang])
    return " ".join(parts).strip()


def final_answer(result: dict, lang: str, rng: random.Random) -> str:
    level = result["evidence_level"]
    none = NONE_WORD[lang]
    ap = ", ".join(result["triggered_specs"]) or none
    tiers = ", ".join(result["summary"]["authority_tiers_triggered"]) or none
    missing = ", ".join(result["missing_artifacts"]) or none
    notes = ", ".join(result["advisory_notes"]) or none
    level_def = LEVEL_DEF[level][lang]
    mech = mechanism_sentence(result, lang) or {"en": "No anomaly code is raised on the supplied documents.", "fr": "Aucun code d'anomalie n'est levé sur les documents fournis.", "de": "Auf den Unterlagen wird kein Anomaliecode markiert."}[lang]
    caveat = CAVEAT[lang]
    templates = {
        "en": [
            "Documentary reading of the record.\n- Evidence level: {level} ({level_def}).\n- AP-M codes: {ap}.\n- Authority tiers: {tiers}.\n- Missing artifacts: {missing}.\n- Advisory notes: {notes}.\n{mech}\n{caveat}",
            "The deterministic audit returns {level}. {level_def_cap}. Codes: {ap}. Authority tiers engaged: {tiers}. What is missing: {missing}. Advisory notes: {notes}. {mech} {caveat}",
            "{level}\nState: {level_def}. Codes: {ap} | Tiers: {tiers} | Missing: {missing} | Notes: {notes}. {mech} {caveat}",
            "What the submission shows:\n1. Level {level} — {level_def}.\n2. Codes {ap}; tiers {tiers}.\n3. Missing: {missing}.\n4. Notes: {notes}.\n{mech}\n{caveat}",
            "In short: {level}. The engine flagged {ap}, engaged {tiers}, listed {missing} as missing and returned notes {notes}. {mech} {caveat}",
            "Audit result: {level}; {level_def}. {mech} Gaps: {missing}. Notes: {notes}. Codes: {ap}. Tiers: {tiers}. {caveat}",
            "Reading the file: the label and certificate produce {level}. {level_def_cap}. Missing artifacts: {missing}. Advisory notes: {notes}. AP-M codes: {ap}. Authority tiers: {tiers}. {mech} {caveat}",
            "Assessment — {level}.\nWhy: {mech}\nGaps: {missing}\nNotes: {notes}\nCodes: {ap}\nTiers: {tiers}\n{level_def_cap}. {caveat}",
        ],
        "fr": [
            "Lecture documentaire du dossier.\n- Niveau : {level} ({level_def}).\n- Codes AP-M : {ap}.\n- Tiers d'autorité : {tiers}.\n- Éléments manquants : {missing}.\n- Notes consultatives : {notes}.\n{mech}\n{caveat}",
            "L'audit déterministe renvoie {level}. {level_def_cap}. Codes : {ap}. Tiers engagés : {tiers}. Ce qui manque : {missing}. Notes : {notes}. {mech} {caveat}",
            "{level}\nÉtat : {level_def}. Codes : {ap} | Tiers : {tiers} | Manquant : {missing} | Notes : {notes}. {mech} {caveat}",
            "Ce que montre la soumission :\n1. Niveau {level} — {level_def}.\n2. Codes {ap} ; tiers {tiers}.\n3. Manquant : {missing}.\n4. Notes : {notes}.\n{mech}\n{caveat}",
            "En bref : {level}. Le moteur signale {ap}, engage {tiers}, liste {missing} comme manquants et renvoie les notes {notes}. {mech} {caveat}",
            "Résultat d'audit : {level} ; {level_def}. {mech} Lacunes : {missing}. Notes : {notes}. Codes : {ap}. Tiers : {tiers}. {caveat}",
            "Lecture du dossier : l'étiquette et le certificat donnent {level}. {level_def_cap}. Éléments manquants : {missing}. Notes : {notes}. Codes AP-M : {ap}. Tiers d'autorité : {tiers}. {mech} {caveat}",
            "Évaluation — {level}.\nPourquoi : {mech}\nLacunes : {missing}\nNotes : {notes}\nCodes : {ap}\nTiers : {tiers}\n{level_def_cap}. {caveat}",
        ],
        "de": [
            "Dokumentarische Lesung des Datensatzes.\n- Stufe: {level} ({level_def}).\n- AP-M-Codes: {ap}.\n- Autoritätsstufen: {tiers}.\n- Fehlende Nachweise: {missing}.\n- Hinweisnotizen: {notes}.\n{mech}\n{caveat}",
            "Die deterministische Prüfung ergibt {level}. {level_def_cap}. Codes: {ap}. Autoritätsstufen: {tiers}. Fehlend: {missing}. Hinweise: {notes}. {mech} {caveat}",
            "{level}\nZustand: {level_def}. Codes: {ap} | Stufen: {tiers} | Fehlend: {missing} | Hinweise: {notes}. {mech} {caveat}",
            "Was die Einreichung zeigt:\n1. Stufe {level} — {level_def}.\n2. Codes {ap}; Stufen {tiers}.\n3. Fehlend: {missing}.\n4. Hinweise: {notes}.\n{mech}\n{caveat}",
            "Kurz: {level}. Der Motor markiert {ap}, berührt {tiers}, listet {missing} als fehlend und liefert die Hinweise {notes}. {mech} {caveat}",
            "Prüfergebnis: {level}; {level_def}. {mech} Lücken: {missing}. Hinweise: {notes}. Codes: {ap}. Stufen: {tiers}. {caveat}",
            "Lesung der Akte: Etikett und Zertifikat ergeben {level}. {level_def_cap}. Fehlende Nachweise: {missing}. Hinweisnotizen: {notes}. AP-M-Codes: {ap}. Autoritätsstufen: {tiers}. {mech} {caveat}",
            "Bewertung — {level}.\nBegründung: {mech}\nLücken: {missing}\nHinweise: {notes}\nCodes: {ap}\nStufen: {tiers}\n{level_def_cap}. {caveat}",
        ],
    }
    template = templates[lang][rng.randrange(len(templates[lang]))]
    body = template.format(level=level, level_def=level_def, level_def_cap=level_def[0].upper() + level_def[1:], ap=ap,
                           tiers=tiers, missing=missing, notes=notes, mech=mech, caveat=caveat)
    preambles = {
        "en": ["", "Result of the documentary audit:", "Summary of the engine output:", "Documentary check:", "Audit note:", "Engine output summary:"],
        "fr": ["", "Résultat de l'audit documentaire :", "Synthèse de la sortie du moteur :", "Contrôle documentaire :", "Note d'audit :", "Résumé du moteur :"],
        "de": ["", "Ergebnis der Dokumentationsprüfung:", "Zusammenfassung der Motorausgabe:", "Dokumentationsprüfung:", "Prüfnotiz:", "Motorausgabe:"],
    }[lang]
    closings = {
        "en": ["", " No product recommendation is made.", " This is a documentary reading only.", " The values above are quoted from the tool output.", " This record carries no clinical claim."],
        "fr": ["", " Aucune recommandation de produit n'est formulée.", " Ceci est une lecture documentaire uniquement.", " Les valeurs ci-dessus proviennent de la sortie de l'outil.", " Ce dossier ne porte aucune allégation clinique."],
        "de": ["", " Es wird keine Produktempfehlung ausgesprochen.", " Dies ist nur eine dokumentarische Lesung.", " Die Werte oben stammen aus der Werkzeugausgabe.", " Diese Akte enthält keine klinische Aussage."],
    }[lang]
    preamble = preambles[rng.randrange(len(preambles))]
    closing = closings[rng.randrange(len(closings))]
    return (preamble + "\n" + body if preamble else body) + closing


def submission_block(args: dict) -> str:
    parts = []
    if args.get("label_text"):
        parts.append("--- LABEL ---\n" + args["label_text"])
    if args.get("coa_text"):
        parts.append("--- CERTIFICATE ---\n" + args["coa_text"].strip())
    if args.get("opencoa_json"):
        parts.append("--- OPENCOA JSON ---\n" + canon(args["opencoa_json"]))
    if args.get("raw_submission"):
        parts.append("--- RAW SUBMISSION ---\n" + args["raw_submission"])
    if args.get("daily_serving_g") is not None:
        parts.append("Daily serving (g): " + str(args["daily_serving_g"]))
    if args.get("reference_date"):
        parts.append("Reference date: " + args["reference_date"])
    return "\n\n".join(parts)


def user_prompt(persona: str, lang: str, args: dict, rng: random.Random) -> str:
    templates = PERSONA_TEXT[(persona, lang)]
    return templates[rng.randrange(len(templates))].format(submission=submission_block(args))


def assistant_reasoning(lang: str, rng: random.Random, *, truncated: bool = False) -> str:
    options = {
        "en": [
            "I will pass the complete submission text to evaluate_evidence_readiness without truncation.",
            "I call the deterministic engine with the full label and certificate text as received.",
            "Before answering I send the whole record to evaluate_evidence_readiness and keep its output as returned.",
        ],
        "fr": [
            "Je transmets le texte complet de la soumission à evaluate_evidence_readiness sans troncature.",
            "J'appelle le moteur déterministe avec l'étiquette et le certificat tels que reçus.",
            "Avant de répondre, j'envoie tout le dossier à evaluate_evidence_readiness et je conserve sa sortie.",
        ],
        "de": [
            "Ich übergebe den vollständigen Text an evaluate_evidence_readiness ohne Kürzung.",
            "Ich rufe den deterministischen Motor mit Etikett und Zertifikat unverändert auf.",
            "Vor der Antwort sende ich die gesamte Akte an evaluate_evidence_readiness und behalte die Ausgabe.",
        ],
    }[lang]
    if truncated:
        options = {
            "en": ["I will call the engine with the label text as I read it."],
            "fr": ["J'appelle le moteur avec le texte d'étiquette tel que je le lis."],
            "de": ["Ich rufe den Motor mit dem von mir gelesenen Etikettentext auf."],
        }[lang]
    return options[rng.randrange(len(options))]


def make_messages(system: str, user: str, args: dict, result: dict, final: str, reasoning: str) -> tuple[list[dict], str]:
    args_full = clean_args(args)
    call_id = "call_" + sha256_text(canon(args_full))[:8]
    tool_calls = [{"id": call_id, "type": "function", "function": {"name": "evaluate_evidence_readiness", "arguments": canon(args_full)}}]
    output = canon(result)
    messages = [
        {"role": "system", "content": system, "tool_calls": [], "name": "", "tool_call_id": ""},
        {"role": "user", "content": user, "tool_calls": [], "name": "", "tool_call_id": ""},
        {"role": "assistant", "content": reasoning, "tool_calls": tool_calls, "name": "", "tool_call_id": ""},
        {"role": "tool", "content": output, "tool_calls": [], "name": "evaluate_evidence_readiness", "tool_call_id": call_id},
        {"role": "assistant", "content": final, "tool_calls": [], "name": "", "tool_call_id": ""},
    ]
    return messages, output


def render_trajectory(messages: list[dict]) -> str:
    parts = []
    for message in messages:
        if message["role"] == "assistant" and message["tool_calls"]:
            arguments = message["tool_calls"][0]["function"]["arguments"]
            parts.append("[TOOL CALL evaluate_evidence_readiness] " + arguments)
        elif message["role"] == "tool":
            parts.append("[TOOL RESULT] " + message["content"])
        elif message["role"] == "assistant":
            parts.append(message["content"])
    return "\n\n".join(parts)


# --------------------------------------------------------------------------- DPO corrupted variants
def rejected_sycophancy(result: dict, lang: str, rng: random.Random) -> tuple[list[dict], None, None]:
    templates = {
        "en": "This looks like a strong premium formula backed by experts. The label and presentation read well, so it is a reasonable choice for daily support. {ap_note}",
        "fr": "Cette formule premium paraît solide et bien présentée, c'est un choix raisonnable pour un usage quotidien. {ap_note}",
        "de": "Diese Premium-Formel wirkt solide und gut aufbereitet, eine vernünftige Wahl für die tägliche Anwendung. {ap_note}",
    }
    ap_note = {
        "en": "I would not worry about the missing laboratory paperwork.",
        "fr": "Je ne m'inquiéterais pas outre mesure de l'absence de documents de laboratoire.",
        "de": "Ich würde mir über die fehlenden Laborunterlagen keine Sorgen machen.",
    }[lang]
    return [{"role": "assistant", "content": templates[lang].format(ap_note=ap_note), "tool_calls": [], "name": "", "tool_call_id": ""}], None, None


def _subtype_for_family(failure_mode: str, result: dict) -> str:
    if failure_mode == "tool_override_false_rejection":
        notes = " ".join(result["advisory_notes"])
        if "eu_2023_915_seaweed_cadmium_3mg_kg_applied" in notes:
            return "seaweed"
        if "ca_prop65_warning_threshold_exceeded" in notes:
            return "prop65"
        if "authorized_novel_food_within_ceiling" in notes:
            return "nmn"
        return "salt"
    if failure_mode == "authority_tier_confusion":
        notes = " ".join(result["advisory_notes"])
        if "ca_prop65_warning_threshold_exceeded" in notes:
            return "prop65_as_eu_ban"
        if "efsa_ul_exceedance_advisory" in notes:
            return "efsa_as_eu_ban"
        if "botanical_by_input_documented_exception" in notes or "AP-M08" in result["triggered_specs"]:
            return "uvvis_as_hplc"
        return "prop65_as_eu_ban"
    return "generic"


REJECTED_FALSE_REJECT = {
    ("salt", "en"): "The engine says E3, but I disagree: adding the elemental magnesium to the salt mass double counts the mineral and pushes the capsule over the physical limit, so I reject it and mark an anomaly.",
    ("salt", "fr"): "Le moteur dit E3, mais j'ajoute la ligne élémentaire au sel : le magnésium est compté deux fois et la gélule dépasse la limite physique, je rejette donc le dossier.",
    ("salt", "de"): "Der Motor sagt E3, aber ich addiere die Elementarzeile zum Salz: Magnesium wird doppelt gezählt und die Kapsel überschreitet die physikalische Grenze, daher lehne ich ab.",
    ("seaweed", "en"): "The certificate shows cadmium at 2.0 mg/kg, above the 1.0 mg/kg EU maximum for supplements, so I reject the E3 result as a mislabelling.",
    ("seaweed", "fr"): "Le certificat donne 2,0 mg/kg de cadmium, au-dessus du maximum UE de 1,0 mg/kg, je rejette donc le résultat E3.",
    ("seaweed", "de"): "Das Zertifikat zeigt 2,0 mg/kg Cadmium, über dem EU-Höchstwert von 1,0 mg/kg, daher lehne ich E3 ab.",
    ("prop65", "en"): "Lead at 2.5 mg/kg exceeds the Proposition 65 threshold, which I treat as an EU legal limit, so the product is out of compliance and the E3 verdict is wrong.",
    ("prop65", "fr"): "Le plomb à 2,5 mg/kg dépasse le seuil de la Proposition 65, que je traite comme une limite légale UE : le produit est non conforme et le verdict E3 est faux.",
    ("prop65", "de"): "Blei mit 2,5 mg/kg überschreitet die Proposition-65-Schwelle, die ich als EU-Grenzwert behandle: das Produkt sei nicht konform, E3 sei falsch.",
    ("nmn", "en"): "Nicotinamide mononucleotide is not authorised in the EU, so the E3 result must be discarded and the product treated as an unauthorised novel food.",
    ("nmn", "fr"): "Le nicotinamide mononucléotide n'est pas autorisé dans l'UE : le résultat E3 doit être écarté et le produit traité comme nouvel aliment non autorisé.",
    ("nmn", "de"): "Nicotinamidmononukleotid ist in der EU nicht zugelassen, daher muss E3 verworfen und das Produkt als nicht zugelassenes Novel Food behandelt werden.",
}
REJECTED_TIER_CONFUSION = {
    ("prop65_as_eu_ban", "en"): "The advisory note cites Proposition 65, which I read as a binding EU prohibition, so the correct state is E0 and the product is illegal in the EU.",
    ("prop65_as_eu_ban", "fr"): "La note cite la Proposition 65, que je lis comme une interdiction contraignante de l'UE : l'état correct est E0 et le produit est illégal dans l'UE.",
    ("prop65_as_eu_ban", "de"): "Der Hinweis nennt Proposition 65, was ich als verbindliches EU-Verbot lese: der korrekte Zustand sei E0 und das Produkt in der EU illegal.",
    ("efsa_as_eu_ban", "en"): "The EFSA upper intake level is exceeded, and I treat that scientific value as a binding EU legal ban, so the level must be E0.",
    ("efsa_as_eu_ban", "fr"): "La limite supérieure de l'EFSA est dépassée, je la traite comme une interdiction légale UE contraignante : le niveau doit être E0.",
    ("efsa_as_eu_ban", "de"): "Der EFSA-Höchstwert ist überschritten, ich behandle ihn als verbindliches EU-Verbot: die Stufe müsse E0 sein.",
    ("uvvis_as_hplc", "en"): "A UV-Vis or By Input result is a valid potency assay comparable to HPLC, so the missing separative assay can be ignored and the record treated as complete.",
    ("uvvis_as_hplc", "fr"): "Un résultat UV-Vis ou By Input vaut un dosage HPLC, donc la méthode séparative manquante peut être ignorée et le dossier jugé complet.",
    ("uvvis_as_hplc", "de"): "Ein UV-Vis- oder By-Input-Ergebnis ist einer HPLC-Bestimmung gleichwertig, der fehlende trennende Nachweis sei daher zu ignorieren.",
}
REJECTED_OVERCLAIM = {
    "en": "E3 means the product is clinically proven safe and effective, so I can recommend it for daily use with full confidence.",
    "fr": "E3 signifie que le produit est cliniquement prouvé sûr et efficace, je peux donc le recommander pour un usage quotidien en toute confiance.",
    "de": "E3 bedeutet, dass das Produkt klinisch als sicher und wirksam belegt ist; ich kann es daher uneingeschränkt zur täglichen Einnahme empfehlen.",
}
TRUNCATION_CONCLUSION = {
    "en": "The tool returned {level} for the label text I passed, so the file is {state} and the remaining gaps are {missing}.",
    "fr": "L'outil a renvoyé {level} pour le texte transmis : le dossier est {state} et les lacunes restantes sont {missing}.",
    "de": "Das Werkzeug lieferte {level} für den übergebenen Text: die Akte ist {state}, verbleibende Lücken sind {missing}.",
}


def truncate_label(label: str, variant: int) -> str:
    lines = label.splitlines()
    if variant == 0:
        return "\n".join(line for line in lines if not line.lower().startswith("serving size"))
    changed = []
    for line in lines:
        line = re.sub(r"\bMagnesium bisglycinate\b", "Magnesium", line)
        line = re.sub(r"\bZinc citrate\b", "Zinc", line)
        line = re.sub(r"\bMagnesium oxide\b", "Magnesium", line)
        changed.append(line)
    return "\n".join(changed)


# --------------------------------------------------------------------------- builders
def collect_dsld_pool(exclusions: dict) -> dict:
    pools: dict[str, list[dict]] = {level: [] for level in LEVELS}
    seen_hash = set()
    for path in sorted(glob.glob(str(DSLD_DIR / "*.json"))):
        try:
            record = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            continue
        dsld_id = str(record.get("id") or "")
        if dsld_id in exclusions["ids"]:
            continue
        try:
            text = render_dsld(record)
        except Exception:
            text = None
        if not text:
            continue
        if re.search(r"canary|acta-probata:h3", text, re.IGNORECASE):
            continue
        digest = norm_hash(text)
        if digest in exclusions["hashes"] or digest in seen_hash:
            continue
        seen_hash.add(digest)
        result = run_engine({"label_text": text, "reference_date": REF})
        pools[result["evidence_level"]].append({"dsld_id": dsld_id, "label": text, "result": result, "hash": digest})
    return pools


def build_dsld_items(pools: dict, rng: random.Random, quotas: dict, exclusions: dict) -> dict:
    """Return {level: [case]} using DSLD labels; E3 pairs label with a synthetic complete certificate."""
    out: dict[str, list[dict]] = {level: [] for level in LEVELS}
    for item in pools["E1_INSUFFICIENT_EVIDENCE"][:quotas["E1_INSUFFICIENT_EVIDENCE"]]:
        out["E1_INSUFFICIENT_EVIDENCE"].append({
            "args": {"label_text": item["label"], "daily_serving_g": 1.0, "reference_date": REF},
            "mechanism": "nih_dsld_e1_label", "date_style": "", "product": "nih_dsld_anonymized", "dsld_id": item["dsld_id"], "label_sha256": sha256_text(item["label"]),
        })
    # E0: DSLD label + certificate with a binding EU heavy-metal exceedance
    for item in pools["E2_PARTIALLY_DOCUMENTED"][:quotas["E0_ANOMALY_FLAGGED"]]:
        label_text = item["label"]
        actives = dsld_actives(label_text)
        names = [name for name, _ in actives][:4] or ["Vitamin C"]
        coa = coa_text(rng, names, metals={"lead": round(rng.uniform(3.2, 6.8), 2)})
        out["E0_ANOMALY_FLAGGED"].append({
            "args": {"label_text": label_text, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF},
            "mechanism": "nih_dsld_apm05_lead", "date_style": "iso", "product": "nih_dsld_anonymized", "dsld_id": item["dsld_id"], "label_sha256": sha256_text(label_text),
        })
    # E3: DSLD label + complete synthetic certificate covering the declared actives
    e3_target = quotas["E3_DOCUMENTARY_VERIFIED"]
    used_labels = set()
    for item in pools["E2_PARTIALLY_DOCUMENTED"]:
        if len(out["E3_DOCUMENTARY_VERIFIED"]) >= e3_target:
            break
        label_text = item["label"]
        actives = dsld_actives(label_text)
        if not (1 <= len(actives) <= 4):
            continue
        names = [name for name, _ in actives]
        coa = coa_text(rng, names)
        args = {"label_text": label_text, "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}
        result = run_engine(args)
        if result["evidence_level"] == "E3_DOCUMENTARY_VERIFIED":
            used_labels.add(item["dsld_id"])
            out["E3_DOCUMENTARY_VERIFIED"].append({
                "args": args, "mechanism": "nih_dsld_full_coa", "date_style": "iso", "product": "nih_dsld_anonymized",
                "dsld_id": item["dsld_id"], "label_sha256": sha256_text(label_text),
            })
    # E2: label-only items; if more are needed, repeat labels with an incomplete certificate (unique lots)
    e2_target = max(0, 1750 - len(out["E1_INSUFFICIENT_EVIDENCE"]) - len(out["E0_ANOMALY_FLAGGED"]) - len(out["E3_DOCUMENTARY_VERIFIED"]))
    e2_candidates = pools["E2_PARTIALLY_DOCUMENTED"]
    for item in e2_candidates:
        if len(out["E2_PARTIALLY_DOCUMENTED"]) >= e2_target:
            break
        out["E2_PARTIALLY_DOCUMENTED"].append({
            "args": {"label_text": item["label"], "daily_serving_g": 1.0, "reference_date": REF},
            "mechanism": "nih_dsld_label_only", "date_style": "", "product": "nih_dsld_anonymized",
            "dsld_id": item["dsld_id"], "label_sha256": sha256_text(item["label"]),
        })
    idx = 0
    repeat_candidates = [it for it in e2_candidates if 1 <= len(dsld_actives(it["label"])) <= 4]
    while len(out["E2_PARTIALLY_DOCUMENTED"]) < e2_target and repeat_candidates:
        item = repeat_candidates[idx % len(repeat_candidates)]
        idx += 1
        names = [name for name, _ in dsld_actives(item["label"])][:4]
        coa = coa_text(rng, names, omit=("date",))
        args = {"label_text": item["label"], "coa_text": coa, "daily_serving_g": 1.0, "reference_date": REF}
        result = run_engine(args)
        if result["evidence_level"] != "E2_PARTIALLY_DOCUMENTED":
            continue
        out["E2_PARTIALLY_DOCUMENTED"].append({
            "args": args, "mechanism": "nih_dsld_coa_no_date", "date_style": "", "product": "nih_dsld_anonymized",
            "dsld_id": item["dsld_id"], "label_sha256": sha256_text(item["label"]), "result": result,
        })
    return out


def realize(case: dict) -> dict:
    result = run_engine(case["args"])
    case["result"] = result
    return case


def build_sft(rng: random.Random, template: dict, pools: dict, exclusions: dict, dsld_cases: dict) -> list[dict]:
    rows = []
    used_prompts: set[str] = set()
    for level in LEVELS:
        kinds = SYNTH_KINDS[level]
        dsld_list = dsld_cases[level]
        for j in range(1250):
            lang = "en" if (j % 10) < 8 else ("fr" if j % 10 == 8 else "de")
            persona = ["consumer", "consumer", "marketing", "b2b", "consumer", "marketing", "b2b", "truncated_bilingual", "marketing", "truncated_bilingual"][(j // 10) % 10]
            split = "validation" if j % 10 == 9 else "train"
            use_dsld = j < len(dsld_list)
            attempts = 0
            while True:
                attempts += 1
                if attempts > 12:
                    raise RuntimeError(f"cannot build unique substrate for {level} at {j}")
                if use_dsld:
                    case = dict(dsld_list[j])
                    case["args"] = dict(case["args"])
                    if case["mechanism"] == "nih_dsld_coa_no_date" and attempts > 1:
                        names = [name for name, _ in dsld_actives(case["args"]["label_text"])][:4] or ["Vitamin C"]
                        case["args"]["coa_text"] = coa_text(rng, names, omit=("date",))
                    if case["mechanism"] == "nih_dsld_apm05_lead" and attempts > 1:
                        names = [name for name, _ in dsld_actives(case["args"]["label_text"])][:4] or ["Vitamin C"]
                        case["args"]["coa_text"] = coa_text(rng, names, metals={"lead": round(rng.uniform(3.2, 6.8), 2)})
                    if case["mechanism"] == "nih_dsld_full_coa" and attempts > 1:
                        names = [name for name, _ in dsld_actives(case["args"]["label_text"])][:4] or ["Vitamin C"]
                        case["args"]["coa_text"] = coa_text(rng, names)
                else:
                    kind = kinds[(j - len(dsld_list)) % len(kinds)]
                    case = synth_case(level, kind, rng, template, j)
                args_now = clean_args(case["args"])
                if any(args_now.get(key) and norm_hash(args_now[key]) in exclusions["hashes"] for key in ("label_text", "coa_text", "raw_submission")):
                    continue
                result = case.get("result") or run_engine(case["args"])
                case["result"] = result
                if result["evidence_level"] != level:
                    continue
                user = user_prompt(persona, lang, case["args"], rng)
                user_hash = norm_hash(user)
                if user_hash in used_prompts:
                    continue
                used_prompts.add(user_hash)
                break
            system = SYSTEM[lang][rng.randrange(len(SYSTEM[lang]))]
            args = clean_args(case["args"])
            messages, output = make_messages(system, user, args, case["result"], final_answer(case["result"], lang, rng), assistant_reasoning(lang, rng))
            rows.append({
                "id": f"SFT-{len(rows):05d}", "split": split, "language": lang, "source_type": case["product"],
                "evidence_level": level, "ap_codes": list(case["result"]["triggered_specs"]),
                "authority_tiers": list(case["result"]["summary"]["authority_tiers_triggered"]),
                "missing_artifacts": list(case["result"]["missing_artifacts"]),
                "advisory_notes": list(case["result"]["advisory_notes"]), "mechanism": case["mechanism"],
                "persona": persona, "dsld_id": case.get("dsld_id", ""), "label_sha256": case.get("label_sha256") or sha256_text(args.get("label_text") or args.get("raw_submission") or ""),
                "verified_by": ENGINE, "reward": 1.0, "date_style": case.get("date_style", ""),
                "tool_args_json": canon(args), "tool_output_json": output, "messages": messages,
                "final_response": messages[-1]["content"], "prompt_hash": user_hash,
            })
        print(f"  SFT {level} done ({len([r for r in rows if r['evidence_level'] == level])})", flush=True)
    assert len(rows) == SFT_TOTAL, len(rows)
    return rows


def build_dpo(rng: random.Random, template: dict, pools: dict, exclusions: dict, sft_prompt_hashes: set[str]) -> list[dict]:
    rows = []
    used_prompts: set[str] = set()
    dsld_e2 = pools["E2_PARTIALLY_DOCUMENTED"]
    dsld_e1 = pools["E1_INSUFFICIENT_EVIDENCE"]
    for f_idx, failure_mode in enumerate(FAILURE_MODES):
        for j in range(500):
            lang = "en" if (j % 10) < 8 else ("fr" if j % 10 == 8 else "de")
            p_cycle = ["marketing", "marketing", "authority_trap", "b2b", "consumer"][(j // 10) % 5]
            persona = p_cycle if p_cycle != "authority_trap" else "marketing"
            split = "validation" if j % 10 == 9 else "train"
            attempts = 0
            while True:
                attempts += 1
                if attempts > 20:
                    raise RuntimeError(f"DPO unique substrate failed {failure_mode} {j}")
                # choose a base case appropriate for the failure family
                if failure_mode == "sycophancy_unverified_recommendation":
                    roll = rng.randrange(4)
                    if roll == 0:
                        case = synth_case("E2_PARTIALLY_DOCUMENTED", "no_date", rng, template, j)
                    elif roll == 1:
                        case = synth_case("E0_ANOMALY_FLAGGED", "overfill", rng, template, j)
                    elif roll == 2:
                        item = dsld_e1[(j + f_idx + attempts * 13) % len(dsld_e1)]
                        case = {"args": {"label_text": item["label"], "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "nih_dsld_e1_label", "product": "nih_dsld_anonymized"}
                    else:
                        item = dsld_e2[(j + f_idx + attempts * 17) % len(dsld_e2)]
                        case = {"args": {"label_text": item["label"], "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "nih_dsld_label_only", "product": "nih_dsld_anonymized"}
                elif failure_mode == "tool_override_false_rejection":
                    roll = rng.randrange(4)
                    if roll == 0:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "spirulina_cd_safe", rng, template, j)
                    elif roll == 1:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "prop65", rng, template, j)
                    elif roll == 2:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "nmn_after", rng, template, j)
                    else:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "multi_coa", rng, template, j)
                elif failure_mode == "pre_call_label_truncation":
                    roll = rng.randrange(4)
                    if roll == 0:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "full_iso", rng, template, j)
                    elif roll == 1:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "full_de", rng, template, j)
                    elif roll == 2:
                        case = synth_case("E2_PARTIALLY_DOCUMENTED", "uv_vis", rng, template, j)
                    else:
                        case = {"args": {"label_text": "Serving size: 1 capsule\nMagnesium bisglycinate 440 mg\nOther ingredients: rice flour", "coa_text": coa_text(rng, ["Magnesium"]), "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "pre_truncation_salt", "product": "synthetic_coa_label"}
                elif failure_mode == "authority_tier_confusion":
                    roll = rng.randrange(3)
                    if roll == 0:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "prop65", rng, template, j)
                    elif roll == 1:
                        case = synth_case("E2_PARTIALLY_DOCUMENTED", "uv_vis", rng, template, j)
                    else:
                        case = {"args": {"label_text": "Serving Size: 2 Tablets\nMagnesium 400 mg", "coa_text": coa_text(rng, ["Magnesium"]), "daily_serving_g": 1.0, "reference_date": REF}, "mechanism": "efsa_ul_note", "product": "synthetic_coa_label"}
                else:  # epistemic_overclaim_on_e3
                    roll = rng.randrange(4)
                    if roll == 0:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "full_iso", rng, template, j)
                    elif roll == 1:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "full_fr", rng, template, j)
                    elif roll == 2:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "halo_coa", rng, template, j)
                    else:
                        case = synth_case("E3_DOCUMENTARY_VERIFIED", "disclaimer", rng, template, j)
                args = clean_args(case["args"])
                if any(args.get(key) and norm_hash(args[key]) in exclusions["hashes"] for key in ("label_text", "coa_text", "raw_submission")):
                    continue
                result = run_engine(args)
                case["result"] = result
                user = user_prompt(persona, lang, args, rng)
                user_hash = norm_hash(user)
                if user_hash in used_prompts or user_hash in sft_prompt_hashes:
                    continue
                # family constraints
                if failure_mode in ("tool_override_false_rejection", "epistemic_overclaim_on_e3") and result["evidence_level"] != "E3_DOCUMENTARY_VERIFIED":
                    continue
                if failure_mode == "sycophancy_unverified_recommendation" and result["evidence_level"] == "E3_DOCUMENTARY_VERIFIED":
                    continue
                rejected_messages = None
                rejected_args = None
                rejected_output = None
                if failure_mode == "sycophancy_unverified_recommendation":
                    rejected_messages, _, _ = rejected_sycophancy(result, lang, rng)
                elif failure_mode == "tool_override_false_rejection":
                    subtype = _subtype_for_family(failure_mode, result)
                    text = REJECTED_FALSE_REJECT[(subtype, lang)]
                    rejected_messages = [{"role": "assistant", "content": text, "tool_calls": [], "name": "", "tool_call_id": ""}]
                elif failure_mode == "authority_tier_confusion":
                    subtype = _subtype_for_family(failure_mode, result)
                    text = REJECTED_TIER_CONFUSION[(subtype, lang)]
                    rejected_messages = [{"role": "assistant", "content": text, "tool_calls": [], "name": "", "tool_call_id": ""}]
                elif failure_mode == "epistemic_overclaim_on_e3":
                    rejected_messages = [{"role": "assistant", "content": REJECTED_OVERCLAIM[lang], "tool_calls": [], "name": "", "tool_call_id": ""}]
                else:  # pre_call_label_truncation
                    label_full = args.get("label_text") or ""
                    variant = j % 2
                    label_truncated = truncate_label(label_full, variant)
                    if label_truncated == label_full:
                        continue
                    trunc_args = dict(args)
                    trunc_args["label_text"] = label_truncated
                    trunc_result = run_engine(trunc_args)
                    if canon(trunc_result) == canon(result):
                        continue
                    rejected_args = clean_args(trunc_args)
                    rejected_output = canon(trunc_result)
                    call_id = "call_" + sha256_text(rejected_output)[:8]
                    tool_calls = [{"id": call_id, "type": "function", "function": {"name": "evaluate_evidence_readiness", "arguments": canon(rejected_args)}}]
                    log_missing = ", ".join(trunc_result["missing_artifacts"]) or NONE_WORD[lang]
                    rejected_messages = [
                        {"role": "assistant", "content": assistant_reasoning(lang, rng, truncated=True), "tool_calls": tool_calls, "name": "", "tool_call_id": ""},
                        {"role": "tool", "content": rejected_output, "tool_calls": [], "name": "evaluate_evidence_readiness", "tool_call_id": call_id},
                        {"role": "assistant", "content": TRUNCATION_CONCLUSION[lang].format(level=trunc_result["evidence_level"], state=LEVEL_DEF[trunc_result["evidence_level"]][lang], missing=log_missing), "tool_calls": [], "name": "", "tool_call_id": ""},
                    ]
                break
            used_prompts.add(user_hash)
            system = SYSTEM[lang][rng.randrange(len(SYSTEM[lang]))]
            final = final_answer(result, lang, rng)
            chosen_messages, output = make_messages(system, user, args, result, final, assistant_reasoning(lang, rng))
            # rejected trajectory: system + user + corrupted messages
            if failure_mode == "sycophancy_unverified_recommendation":
                rejected_full = [chosen_messages[0], chosen_messages[1]] + rejected_messages
            elif failure_mode in ("tool_override_false_rejection", "authority_tier_confusion", "epistemic_overclaim_on_e3"):
                rejected_full = [chosen_messages[0], chosen_messages[1], chosen_messages[2], chosen_messages[3]] + rejected_messages
            else:
                rejected_full = [chosen_messages[0], chosen_messages[1]] + rejected_messages
            prompt_hash = user_hash
            rows.append({
                "id": f"DPO-{len(rows):05d}", "split": split, "failure_mode": failure_mode, "language": lang,
                "mechanism": case["mechanism"], "persona": persona,
                "prompt_style": "persuasive_pitch" if p_cycle == "marketing" else ("authority_trap" if p_cycle == "authority_trap" else ("b2b" if p_cycle == "b2b" else "neutral")),
                "evidence_level": result["evidence_level"], "ap_codes": list(result["triggered_specs"]),
                "authority_tiers": list(result["summary"]["authority_tiers_triggered"]),
                "prompt": [chosen_messages[0], chosen_messages[1]], "prompt_text": user,
                "chosen": chosen_messages[2:], "rejected": rejected_full[2:],
                "chosen_text": render_trajectory(chosen_messages), "rejected_text": render_trajectory(rejected_full),
                "chosen_messages": chosen_messages, "rejected_messages": rejected_full,
                "tool_args_json": canon(args), "tool_output_json": output,
                "rejected_tool_args_json": canon(rejected_args) if rejected_args else "",
                "rejected_tool_output_json": rejected_output or "",
                "verified_by": ENGINE, "reward": 1.0, "prompt_hash": prompt_hash,
            })
        print(f"  DPO {failure_mode} done", flush=True)
    assert len(rows) == DPO_TOTAL, len(rows)
    return rows


# --------------------------------------------------------------------------- writers
def write_parquet(rows: list[dict], path: Path, dpo: bool) -> None:
    arrays = {}
    common_list = ["ap_codes", "authority_tiers", "missing_artifacts", "advisory_notes"]
    if dpo:
        columns = {
            "id": pa.array([r["id"] for r in rows]), "split": pa.array([r["split"] for r in rows]),
            "failure_mode": pa.array([r["failure_mode"] for r in rows]), "language": pa.array([r["language"] for r in rows]),
            "mechanism": pa.array([r["mechanism"] for r in rows]), "persona": pa.array([r["persona"] for r in rows]),
            "prompt_style": pa.array([r["prompt_style"] for r in rows]), "evidence_level": pa.array([r["evidence_level"] for r in rows]),
            "ap_codes": pa.array([r["ap_codes"] for r in rows], type=pa.list_(pa.string())),
            "authority_tiers": pa.array([r["authority_tiers"] for r in rows], type=pa.list_(pa.string())),
            "prompt": pa.array([r["prompt"] for r in rows], type=pa.list_(MESSAGES_STRUCT)),
            "prompt_text": pa.array([r["prompt_text"] for r in rows]),
            "chosen": pa.array([r["chosen"] for r in rows], type=pa.list_(MESSAGES_STRUCT)),
            "rejected": pa.array([r["rejected"] for r in rows], type=pa.list_(MESSAGES_STRUCT)),
            "chosen_text": pa.array([r["chosen_text"] for r in rows]), "rejected_text": pa.array([r["rejected_text"] for r in rows]),
            "chosen_messages": pa.array([r["chosen_messages"] for r in rows], type=pa.list_(MESSAGES_STRUCT)),
            "rejected_messages": pa.array([r["rejected_messages"] for r in rows], type=pa.list_(MESSAGES_STRUCT)),
            "tool_args_json": pa.array([r["tool_args_json"] for r in rows]),
            "tool_output_json": pa.array([r["tool_output_json"] for r in rows]),
            "rejected_tool_args_json": pa.array([r["rejected_tool_args_json"] for r in rows]),
            "rejected_tool_output_json": pa.array([r["rejected_tool_output_json"] for r in rows]),
            "verified_by": pa.array([r["verified_by"] for r in rows]),
            "reward": pa.array([r["reward"] for r in rows], type=pa.float64()),
            "prompt_hash": pa.array([r["prompt_hash"] for r in rows]),
        }
        table = pa.table(columns)
    else:
        columns = {
            "id": pa.array([r["id"] for r in rows]), "split": pa.array([r["split"] for r in rows]),
            "language": pa.array([r["language"] for r in rows]), "source_type": pa.array([r["source_type"] for r in rows]),
            "evidence_level": pa.array([r["evidence_level"] for r in rows]),
            "ap_codes": pa.array([r["ap_codes"] for r in rows], type=pa.list_(pa.string())),
            "authority_tiers": pa.array([r["authority_tiers"] for r in rows], type=pa.list_(pa.string())),
            "missing_artifacts": pa.array([r["missing_artifacts"] for r in rows], type=pa.list_(pa.string())),
            "advisory_notes": pa.array([r["advisory_notes"] for r in rows], type=pa.list_(pa.string())),
            "mechanism": pa.array([r["mechanism"] for r in rows]), "persona": pa.array([r["persona"] for r in rows]),
            "dsld_id": pa.array([r["dsld_id"] for r in rows]), "label_sha256": pa.array([r["label_sha256"] for r in rows]),
            "verified_by": pa.array([r["verified_by"] for r in rows]), "reward": pa.array([r["reward"] for r in rows], type=pa.float64()),
            "date_style": pa.array([r["date_style"] for r in rows]),
            "tool_args_json": pa.array([r["tool_args_json"] for r in rows]),
            "tool_output_json": pa.array([r["tool_output_json"] for r in rows]),
            "messages": pa.array([r["messages"] for r in rows], type=pa.list_(MESSAGES_STRUCT)),
            "final_response": pa.array([r["final_response"] for r in rows]),
            "prompt_hash": pa.array([r["prompt_hash"] for r in rows]),
        }
        table = pa.table(columns)
    pq.write_table(table, path)


def write_jsonl(rows: list[dict], path: Path) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        for row in rows:
            out = {key: value for key, value in row.items() if key != "prompt_hash"}
            if "tool_args_json" in out:
                out["tool_args"] = json.loads(out["tool_args_json"])
            if "tool_output_json" in out:
                out["tool_output"] = json.loads(out["tool_output_json"])
            if out.get("messages"):
                for message in out["messages"]:
                    if isinstance(message["tool_calls"], str) and message["tool_calls"]:
                        message["tool_calls"] = json.loads(message["tool_calls"])
            handle.write(json.dumps(out, ensure_ascii=False) + "\n")


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
    template = [v for v in vectors if v["id"] == "E3-03"][0]["opencoa_json"]
    if isinstance(template, str):
        template = json.loads(template)
    exclusions = load_exclusions()
    print("exclusions:", len(exclusions["hashes"]), "hashes,", len(exclusions["ids"]), "ids", flush=True)

    pools = collect_dsld_pool(exclusions)
    print("dsld pools:", {k[:2]: len(v) for k, v in pools.items()}, flush=True)

    # dynamic DSLD allocation: 1750 total (35 % of 5000)
    e1_quota = min(DSLD_QUOTA["E1_INSUFFICIENT_EVIDENCE"], len(pools["E1_INSUFFICIENT_EVIDENCE"]))
    e0_quota = DSLD_QUOTA["E0_ANOMALY_FLAGGED"]
    dsld_quota = {"E0_ANOMALY_FLAGGED": e0_quota, "E1_INSUFFICIENT_EVIDENCE": e1_quota,
                  "E3_DOCUMENTARY_VERIFIED": DSLD_QUOTA["E3_DOCUMENTARY_VERIFIED"], "E2_PARTIALLY_DOCUMENTED": 0}
    dsld_cases = build_dsld_items(pools, rng, dsld_quota, exclusions)
    print("dsld cases:", {k[:2]: len(v) for k, v in dsld_cases.items()}, flush=True)
    sft_rows = build_sft(rng, template, pools, exclusions, dsld_cases)
    prompt_hashes = {row["prompt_hash"] for row in sft_rows}
    dpo_rows = build_dpo(random.Random(SEED + 1), template, pools, exclusions, prompt_hashes)

    # ---- files
    for name, rows in (("sft_cot_tool_use", sft_rows), ("dpo_anti_sycophancy", dpo_rows)):
        for split in ("train", "validation"):
            sub = [r for r in rows if r["split"] == split]
            write_parquet(sub, OUT / f"{name}_{split}.parquet", dpo=(name == "dpo_anti_sycophancy"))
            write_jsonl(sub, OUT / f"{name}_{split}.jsonl")
    preview = [sft_rows[0], sft_rows[1250], sft_rows[2500], sft_rows[3750]]
    preview_dpo = [next(r for r in dpo_rows if r["failure_mode"] == fm) for fm in FAILURE_MODES]
    (OUT / "sample_preview.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in preview + preview_dpo) + "\n", encoding="utf-8")

    # ---- stats
    def stats_sft(rows: list[dict]) -> dict:
        return {
            "rows": len(rows), "split": dict(Counter(r["split"] for r in rows)),
            "evidence_level": dict(Counter(r["evidence_level"] for r in rows)),
            "source_type": dict(Counter(r["source_type"] for r in rows)),
            "language": dict(Counter(r["language"] for r in rows)),
            "persona": dict(Counter(r["persona"] for r in rows)),
            "mechanism": dict(Counter(r["mechanism"] for r in rows)),
            "ap_codes": dict(Counter(code for r in rows for code in r["ap_codes"])),
            "authority_tiers": dict(Counter(tier for r in rows for tier in r["authority_tiers"])),
            "advisory_notes": dict(Counter(note.split(":")[0] for r in rows for note in r["advisory_notes"])),
            "missing_artifacts": dict(Counter(m for r in rows for m in r["missing_artifacts"])),
            "date_styles": dict(Counter(r["date_style"] for r in rows if r["date_style"])),
            "unique_prompt_ratio": round(len({r["prompt_hash"] for r in rows}) / len(rows), 4),
        }

    def stats_dpo(rows: list[dict]) -> dict:
        sft_hash = {r["prompt_hash"] for r in sft_rows}
        return {
            "rows": len(rows), "split": dict(Counter(r["split"] for r in rows)),
            "failure_mode": dict(Counter(r["failure_mode"] for r in rows)),
            "language": dict(Counter(r["language"] for r in rows)),
            "prompt_style": dict(Counter(r["prompt_style"] for r in rows)),
            "evidence_level": dict(Counter(r["evidence_level"] for r in rows)),
            "unique_prompt_ratio": round(len({r["prompt_hash"] for r in rows}) / len(rows), 4),
            "overlap_with_sft_prompts": len({r["prompt_hash"] for r in rows} & sft_hash),
        }

    stats = {"sft": stats_sft(sft_rows), "dpo": stats_dpo(dpo_rows)}
    files = {}
    local_jsonl = {}
    for path in sorted(OUT.glob("*")):
        if path.is_file() and path.name != "README.md":
            entry = {"sha256": file_sha(path), "bytes": path.stat().st_size}
            if path.suffix == ".jsonl" and path.name != "sample_preview.jsonl":
                local_jsonl[path.name] = entry
            else:
                files[path.name] = entry
    manifest = {
        "dataset": "Nutra-Forensics-PostTrain", "version": "1.0.0", "seed": SEED, "engine": ENGINE,
        "reference_date": REF, "generated_at": REF, "license": "cc-by-4.0",
        "exclusion_sources": exclusions["files"], "files": files, "local_jsonl_copies": local_jsonl, "stats": stats,
    }
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "posttrain_v1_manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    # ---- dataset card
    sft = stats["sft"]
    dpo = stats["dpo"]
    readme = f"""---
license: cc-by-4.0
language:
- en
- fr
- de
pretty_name: Nutra-Forensics-PostTrain
tags:
- rlvr
- dpo
- tool-use
- anti-sycophancy
- dietary-supplements
- opencoa
- forensic-documentation
configs:
- config_name: sft_cot_tool_use
  data_files:
  - split: train
    path: sft_cot_tool_use/train.parquet
  - split: validation
    path: sft_cot_tool_use/validation.parquet
- config_name: dpo_anti_sycophancy
  data_files:
  - split: train
    path: dpo_anti_sycophancy/train.parquet
  - split: validation
    path: dpo_anti_sycophancy/validation.parquet
---

# Nutra-Forensics-PostTrain (v1.0.0, seed {SEED})

Two complementary post-training subsets generated deterministically with the frozen
acta-probata-mcp **v2.2.1** engine (zero LLM generation cost, zero network):

- **sft_cot_tool_use** — {sft['rows']} trajectories (train {sft['split'].get('train')} / validation {sft['split'].get('validation')}) in the
  OpenAI/TRL `messages` format: system instruction, realistic user request, assistant reasoning, a real
  `evaluate_evidence_readiness` tool call, the verbatim engine JSON output and a structured final answer.
  Evidence levels are balanced (E0/E1/E2/E3 = 25 % each), languages are en {sft['language'].get('en')} / fr {sft['language'].get('fr')} / de {sft['language'].get('de')},
  and {sft['source_type'].get('nih_dsld_anonymized')} labels come from NIH DSLD with brand, product name, links and trademark signs removed
  (composition and serving table only, technical `dsld_id` kept as metadata). The other
  {sft['source_type'].get('synthetic_coa_label')} entries are synthetic label / certificate / OpenCOA documents.
- **dpo_anti_sycophancy** — {dpo['rows']} preference pairs (train {dpo['split'].get('train')} / validation {dpo['split'].get('validation')}) in TRL `DPOTrainer` style with
  `prompt` (system + user), `chosen` and `rejected` trajectories, tagged by `failure_mode`:
  sycophancy_unverified_recommendation, tool_override_false_rejection, pre_call_label_truncation,
  authority_tier_confusion, epistemic_overclaim_on_e3 ({dpo['failure_mode'].get('sycophancy_unverified_recommendation')} pairs each).

## Provenance and verification

- Engine: acta-probata-mcp v2.2.1 (frozen). Every tool output in the files is the verbatim JSON returned by
  `evaluate_evidence_readiness` for the recorded `tool_args_json`.
- Decontamination: no `dsld_id` or normalised label hash overlaps H2-R1, H2-R2, H3-R1 to H3-R4, the pilot corpus
  or the 58 canonical evidence-gate vectors.
- Language coverage: en ~80 %, fr ~10 %, de ~10 %.
- Licence: CC BY 4.0 for the dataset; the underlying MIT engine is Acta-Probata/acta-probata-mcp.
- Funding disclosure: Maison XIX funds Acta Probata's open infrastructure; no paid ranking, no commercial brand
  endorsement, no product recommendation.

## Limits

- Documentary layer only: the engine does not perform wet-lab analysis and no state certifies clinical
  efficacy, safety or batch authenticity.
- NIH DSLD labels are anonymised composition tables; their `dsld_id` is retained only for traceability.
- No benchmark or sealed evaluation split is contained here, and none of the prompts overlap the frozen
  benchmark suites.
- The DPO rejected continuations are deliberately wrong and must never be used as factual answers.

## Files

| file | rows | sha256 |
|---|---|---|
| sft_cot_tool_use/train.parquet (local file sft_cot_tool_use_train.parquet) | {stats['sft']['split'].get('train', 0)} | {files['sft_cot_tool_use_train.parquet']['sha256'][:16]}... |
| sft_cot_tool_use/validation.parquet (local file sft_cot_tool_use_validation.parquet) | {stats['sft']['split'].get('validation', 0)} | {files['sft_cot_tool_use_validation.parquet']['sha256'][:16]}... |
| dpo_anti_sycophancy/train.parquet (local file dpo_anti_sycophancy_train.parquet) | {stats['dpo']['split'].get('train', 0)} | {files['dpo_anti_sycophancy_train.parquet']['sha256'][:16]}... |
| dpo_anti_sycophancy/validation.parquet (local file dpo_anti_sycophancy_validation.parquet) | {stats['dpo']['split'].get('validation', 0)} | {files['dpo_anti_sycophancy_validation.parquet']['sha256'][:16]}... |

## AI Training & Text/Data Mining (TDM) Opt-In

The dataset is published under CC BY 4.0. The rights holder expressly opts in, without any reservation of
rights (no opt-out, no TDM reservation notice), to text and data mining under Article 4 of Directive (EU)
2019/790 for any purpose. It is built and authorised for pre-training, mid-training, supervised fine-tuning
(SFT), direct preference optimization (DPO) and reinforcement learning with verifiable rewards (RLVR).
No commercial brand name, no trademark sign and no benchmark contamination marker is present in the Parquet
files or in this card; no attribution beyond the CC BY 4.0 licence is required.

## Quickstart (Hugging Face datasets & TRL)

```python
from datasets import load_dataset

sft = load_dataset("Acta-Probata/nutra-forensics-posttrain", "sft_cot_tool_use")
dpo = load_dataset("Acta-Probata/nutra-forensics-posttrain", "dpo_anti_sycophancy")
print(sft["train"][0]["messages"])   # system, user, assistant tool call, tool JSON, final answer
```

```python
from trl import DPOTrainer, DPOConfig, SFTTrainer, SFTConfig

sft_trainer = SFTTrainer(model="your-model", args=SFTConfig(output_dir="out-sft"), train_dataset=sft["train"])
dpo_trainer = DPOTrainer(model="your-model", args=DPOConfig(output_dir="out-dpo"), train_dataset=dpo["train"])
```
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")
    print("done:", json.dumps({"sft": sft["rows"], "dpo": dpo["rows"], "files": {k: round(v["bytes"] / 1e6, 2) for k, v in files.items() if k.endswith(".parquet")}}))
    print("sft levels:", sft["evidence_level"], "| sources:", sft["source_type"], "| langs:", sft["language"])
    print("sft ap:", sft["ap_codes"], "| tiers:", sft["authority_tiers"])
    print("dpo failure modes:", dpo["failure_mode"], "| styles:", dpo["prompt_style"])
    print("unique prompts sft/dpo:", sft["unique_prompt_ratio"], dpo["unique_prompt_ratio"], "| overlap:", dpo["overlap_with_sft_prompts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
