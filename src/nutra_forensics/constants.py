"""Single source of chemical and legal constants.

Every value is aligned one to one with actaprobata.org (AP-M01 to AP-M42, v1.1.0):

* mineral stoichiometry: AP-M03 and AP-M08 (theoretical elemental share of the named compound);
* capsule volumes and density bands: AP-M02 (size 00 = 0.95 mL, 0.55 to 0.80 g/mL, 0.85 to 1.00 g/mL);
* exposure benchmarks: AP-M05 (California Proposition 65, USP <2232>) and AP-M13 (EU caps, MOAH);
* novel foods: Regulation (EU) 2015/2283 and the Union list of Implementing Regulation (EU) 2017/2470;
* Annex III of Regulation (EC) No 1925/2006;
* EFSA tolerable upper intake levels, summary report v11 (August 2025);
* nutrient reference values of Regulation (EU) No 1169/2011, Annex XIII.
"""

from __future__ import annotations

import datetime as _dt

# ---------------------------------------------------------------------------
# Mineral salts: theoretical elemental share, aligned with scan-engine.mjs
# ---------------------------------------------------------------------------

MINERAL_SALTS = {
    "mg-bisglycinate": {
        "name": "Magnesium bisglycinate",
        "formula": "C4H8MgN2O4",
        "mw": 172.42,
        "element": "Magnesium",
        "percent": 14.10,
        "hydration": "anhydrous",
    },
    "mg-oxide": {"name": "Magnesium oxide", "formula": "MgO", "mw": 40.30, "element": "Magnesium", "percent": 60.30, "hydration": "anhydrous"},
    "mg-citrate-3-2": {
        "name": "Trimagnesium dicitrate (3:2)",
        "formula": "Mg3(C6H5O7)2",
        "mw": 451.11,
        "element": "Magnesium",
        "percent": 16.16,
        "hydration": "anhydrous",
    },
    "mg-citrate-3-2-nonahydrate": {
        "name": "Trimagnesium dicitrate nonahydrate",
        "formula": "Mg3(C6H5O7)2*9H2O",
        "mw": 613.25,
        "element": "Magnesium",
        "percent": 11.89,
        "hydration": "nonahydrate",
    },
    "mg-hydrogen-citrate": {
        "name": "Magnesium hydrogen citrate",
        "formula": "MgC6H6O7",
        "mw": 214.41,
        "element": "Magnesium",
        "percent": 11.34,
        "hydration": "anhydrous",
    },
    "mg-malate-1-1": {
        "name": "Monomagnesium malate (1:1)",
        "formula": "C4H4MgO5",
        "mw": 156.38,
        "element": "Magnesium",
        "percent": 15.54,
        "hydration": "anhydrous",
    },
    "mg-malate-1-1-trihydrate": {
        "name": "Monomagnesium malate trihydrate",
        "formula": "C4H4MgO5*3H2O",
        "mw": 210.42,
        "element": "Magnesium",
        "percent": 11.55,
        "hydration": "trihydrate",
    },
    "mg-dimagnesium-malate": {
        "name": "Di-magnesium malate",
        "formula": "C4H4Mg2O5",
        "mw": 180.68,
        "element": "Magnesium",
        "percent": 22.05,
        "hydration": "anhydrous",
        "note": "EFSA specification >= 20% magnesium, average 22.05%; a legitimate compound, never an oxide filler",
    },
    "zn-bisglycinate": {"name": "Zinc bisglycinate", "formula": "C4H8N2O4Zn", "mw": 213.50, "element": "Zinc", "percent": 30.62, "hydration": "anhydrous"},
    "zn-bisglycinate-monohydrate": {
        "name": "Zinc bisglycinate monohydrate",
        "formula": "C4H8N2O4Zn*H2O",
        "mw": 231.51,
        "element": "Zinc",
        "percent": 28.24,
        "hydration": "monohydrate",
    },
    "zn-gluconate": {"name": "Zinc gluconate", "formula": "C12H22O14Zn", "mw": 455.67, "element": "Zinc", "percent": 14.35, "hydration": "anhydrous"},
    "zn-gluconate-trihydrate": {
        "name": "Zinc gluconate trihydrate",
        "formula": "C12H22O14Zn*3H2O",
        "mw": 509.72,
        "element": "Zinc",
        "percent": 12.83,
        "hydration": "trihydrate",
    },
    "zn-picolinate": {"name": "Zinc picolinate", "formula": "C12H8N2O4Zn", "mw": 309.59, "element": "Zinc", "percent": 21.12, "hydration": "anhydrous"},
    "zn-oxide": {"name": "Zinc oxide", "formula": "ZnO", "mw": 81.38, "element": "Zinc", "percent": 80.34, "hydration": "anhydrous"},
    "ca-carbonate": {"name": "Calcium carbonate", "formula": "CaCO3", "mw": 100.09, "element": "Calcium", "percent": 40.04, "hydration": "anhydrous"},
    "ca-citrate": {"name": "Tricalcium dicitrate", "formula": "Ca3(C6H5O7)2", "mw": 498.43, "element": "Calcium", "percent": 24.12, "hydration": "anhydrous"},
    "ca-citrate-tetrahydrate": {
        "name": "Tricalcium dicitrate tetrahydrate",
        "formula": "Ca3(C6H5O7)2*4H2O",
        "mw": 570.49,
        "element": "Calcium",
        "percent": 21.08,
        "hydration": "tetrahydrate",
    },
}

# Generator guard bands: a consistent case sits at 0.75 to 0.97 of the theoretical share, an
# inflated case at 1.25 to 2.5 times that share. The ambiguous band 1.00 to 1.15 is never generated.
CONSISTENT_BAND = (0.75, 0.97)
INFLATION_BAND = (1.25, 2.5)

# ---------------------------------------------------------------------------
# Capsule physics (AP-M02)
# ---------------------------------------------------------------------------

CAPSULE_VOLUMES_ML = {"000": 1.37, "00": 0.95, "0": 0.68, "1": 0.50, "2": 0.37, "3": 0.30, "4": 0.21}
STANDARD_DENSITY_BAND = (0.55, 0.80)  # g/mL, botanical and standard powders
MINERAL_DENSITY_BAND = (0.85, 1.00)  # g/mL, dense mineral salts before excipients (AP-M02 v1.1.1)
CAPSULE_SIZE_00_VOLUME = 0.95
UPPER_FILL_ZONE_MG = (700.0, 950.0)  # INFO band for a size 00 capsule
CAPACITY_BREACH_MG = 950.0  # WARN above this mass per capsule

# ---------------------------------------------------------------------------
# Exposure benchmarks (AP-M05) and EU concentration caps (AP-M13)
# ---------------------------------------------------------------------------

EXPOSURE_UG_PER_DAY = {
    "prop65_lead": 0.5,
    "usp_lead": 5.0,
    "usp_cadmium": 5.0,
    "usp_inorganic_arsenic": 15.0,
    "usp_total_mercury": 15.0,
    "methylmercury": 2.0,
}

METAL_BENCHMARK_BY_NAME = {
    "lead": ("prop65_lead", "usp_lead"),
    "cadmium": ("usp_cadmium",),
    "mercury": ("usp_total_mercury", "methylmercury"),
    "arsenic": ("usp_inorganic_arsenic",),
}

EU_CONCENTRATION_CAPS_MG_KG = {
    "lead": 3.0,  # food supplements
    "cadmium": 1.0,  # food supplements
    "cadmium_algae": 3.0,  # algae and bivalve molluscs
    "mercury": 0.10,  # food supplements
}

MOAH_CAPS = [
    {"from": "2027-01-01", "mg_per_kg": 10.0},
    {"from": "2030-01-01", "mg_per_kg": 5.0},
]

# ---------------------------------------------------------------------------
# EFSA tolerable upper intake levels (v11, August 2025), national tables
# ---------------------------------------------------------------------------

EFSA_UL = {
    "vitamin_c": None,
    "vitamin_d": 100.0,
    "vitamin_k": None,
    "vitamin_b6": 12.0,
    "folate": 1000.0,
    "vitamin_b12": None,
    "vitamin_a": 3000.0,
    "beta_carotene": None,  # provitamin A: no EFSA UL and never counted against the retinol UL
    "zinc": 25.0,
    "magnesium": 250.0,
    "selenium": 255.0,
    "iron": 40.0,  # safe level
    "calcium": 2500.0,
}

NUTRIENT_UNITS = {
    "vitamin_c": "mg",
    "vitamin_d": "ug",
    "vitamin_k": "ug",
    "vitamin_b6": "mg",
    "folate": "ug",
    "vitamin_b12": "ug",
    "vitamin_a": "ug RE",
    "beta_carotene": "mg",
    "zinc": "mg",
    "magnesium": "mg",
    "selenium": "ug",
    "iron": "mg",
    "calcium": "mg",
}

NRV = {
    "vitamin_c": 80.0,
    "vitamin_d": 5.0,
    "vitamin_k": 75.0,
    "vitamin_b6": 1.4,
    "folate": 200.0,
    "vitamin_b12": 2.5,
    "vitamin_a": 800.0,
    "zinc": 10.0,
    "magnesium": 375.0,
    "selenium": 55.0,
    "iron": 14.0,
}

NATIONAL_LIMITS = {
    "fr": {
        "label": "France (DGCCRF sanitary recommendations CA_Internet_RS_Nutriments.pdf; the Arrêté du 9 mai 2006 is partially annulled by Conseil d'État n° 295235 of 27 April 2011)",
        "binding": False,
        "values": {"vitamin_c": 1000.0, "vitamin_d": 50.0, "vitamin_k": None, "vitamin_b6": 12.5, "folate": 500.0, "vitamin_a": 1000.0, "beta_carotene": 7.0, "zinc": 15.0, "magnesium": 360.0, "selenium": 150.0, "iron": 14.0},
        "quantum_satis": ["vitamin_k"],  # Group A low risk, mandatory advice on anticoagulant therapy
        "notes": "Vitamin K is quantum satis (Group A); the 25 ug ceiling of the 2006 order was annulled in 2011. B6 at 12.5 mg is superseded by the EFSA upper level of 12 mg (2023).",
    },
    "de": {
        "label": "Germany (BfR 006/2024 scientific recommendation)",
        "binding": False,
        "values": {"vitamin_c": 250.0, "vitamin_d": 20.0, "vitamin_k": 25.0, "vitamin_b6": 0.9, "folate": 200.0, "vitamin_a": 200.0, "zinc": 6.5, "magnesium": 250.0, "selenium": 40.0, "iron": 6.0},
    },
    "lu": {
        "label": "Luxembourg (binding statutory maximum, August 2026)",
        "binding": True,
        "values": {"vitamin_c": 1000.0, "vitamin_d": 50.0, "vitamin_k": 112.5, "vitamin_b6": 4.2, "folate": 400.0, "vitamin_a": 1200.0, "zinc": 15.0, "magnesium": 562.5, "selenium": 82.5, "iron": 28.0},
    },
    "ch": {
        "label": "Switzerland (binding statutory maximum, VNem RS 817.022.14)",
        "binding": True,
        "values": {"vitamin_c": 750.0, "vitamin_d": 70.0, "vitamin_k": 225.0, "vitamin_b6": 15.0, "folate": 750.0, "vitamin_a": 0.0, "beta_carotene": 8.16, "zinc": 5.3, "magnesium": 375.0, "selenium": 165.0, "iron": 21.0},
    },
}

# Vitamin A / provitamin A: vitamin_a is preformed retinol only (1 IU = 0.3 ug RE). Beta-carotene is a
# provitamin A carotenoid: it has no EFSA UL, is never counted against the 3 000 ug RE retinol UL nor against
# the Swiss retinol prohibition, and accepts only mass units (mg / ug), never IU (RE and RAE factors vary by matrix).
GENERIC_VITAMIN_A_IU_NOTE = (
    "Generic 'Vitamin A' in IU assumed as preformed retinol (1 IU = 0.3 ug RE). Provitamin A carotenoids (beta-carotene) "
    "are excluded from the EFSA 3,000 ug RE retinol UL — enter beta-carotene separately in mg or ug."
)
BETA_CAROTENE_FRANCE_REFERENCE_MG = 7.0
BETA_CAROTENE_SWITZERLAND_REFERENCE_MG = 8.16  # 1 360 ug RE equivalent

# Unit conversions (EFSA / Regulation (EU) No 1169/2011 practice)
IU_PER_UG_VITAMIN_D = 40.0
UG_RE_PER_IU_RETINOL = 0.3

# ---------------------------------------------------------------------------
# Novel foods (Regulation (EU) 2015/2283, Union list (EU) 2017/2470)
# ---------------------------------------------------------------------------

NOVEL_FOODS = {
    "beta_nmn": {"label": "beta-Nicotinamide mononucleotide", "max_per_day": 300.0, "unit": "mg", "authorising": "(EU) 2026/2732", "effective": "2027-01-04", "data_protection_until": "2032-01-04"},
    "nr_cl": {"label": "Nicotinamide riboside chloride", "max_per_day": 300.0, "unit": "mg", "pregnancy_max_per_day": 230.0, "authorising": "(EU) 2021/1283"},
    "pqq": {"label": "Pyrroloquinoline quinone disodium salt", "max_per_day": 20.0, "unit": "mg", "authorising": "(EU) 2018/1122"},
    "l_ergothioneine": {"label": "L-ergothioneine (synthetic)", "max_per_day": 30.0, "unit": "mg", "form": "synthetic only", "authorising": "(EU) 2017/1281"},
    "astaxanthin": {"label": "Astaxanthin", "max_per_day": 8.0, "unit": "mg", "population": "above 14 years", "authorising": "(EU) 2023/1581"},
    "trans_resveratrol": {"label": "Trans-resveratrol", "max_per_day": 150.0, "unit": "mg", "authorising": "(EU) 2023/2608"},
    "citicoline": {"label": "Citicoline", "max_per_day": 500.0, "unit": "mg", "authorising": "(EU) 2023/2634"},
    "spermidine": {"label": "Spermidine", "max_per_day": 6.0, "unit": "mg", "authorising": "(EU) 2024/2623"},
    "mg_l_threonate": {"label": "Magnesium L-threonate", "max_per_day": 250.0, "unit": "mg elemental magnesium", "authorising": "(EU) 2024/2630"},
}

NOT_AUTHORISED_EU = [
    "Urolithin A",
    "Fisetin",
    "Pterostilbene",
    "Nicotinamide riboside hydrogen malate",
]

# ---------------------------------------------------------------------------
# Annex III of Regulation (EC) No 1925/2006
# ---------------------------------------------------------------------------

MONACOLIN_PROHIBITION_DATE = "2026-12-29"  # (EU) 2026/2677, published 9 December 2026
MONACOLIN_PRIOR_CAP_MG_PER_DAY = 3.0  # prior restriction on monacolin K from red yeast rice
EGCG_CAP_MG_PER_DAY = 800.0  # (EU) 2022/2340

# ---------------------------------------------------------------------------
# Analytical constants (AP-M12, AP-M17, AP-M30)
# ---------------------------------------------------------------------------

# Nitrogen mass fraction of pure amino acids and related compounds (crude protein factor 6.25).
NITROGEN_FRACTION = {
    "glycine": 18.66,
    "creatine_anhydrous": 32.05,
    "taurine": 11.19,
}

PROTEIN_FACTORS = {"general": 6.25, "milk": 6.38}

FUNGAL_BETA_GLUCAN_METHOD = "K-YBGL"
WRONG_FUNGAL_METHOD = "AOAC 995.16"

PAV_VALID_MATRICES = ["plain triglyceride oil", "ethyl ester concentrate", "unflavoured fish oil"]
PAV_INVALID_MATRICES = ["lemon-flavoured oil", "orange-flavoured oil", "rosemary-flavoured oil", "krill oil", "salmon oil with astaxanthin"]

# ---------------------------------------------------------------------------
# OpenCOA v1.0.1 validation rules
# ---------------------------------------------------------------------------

OPENCOA_RULES = [
    "required",
    "scope",
    "assay",
    "loq",
    "censored",
    "exposure",
    "accreditation",
    "sha256",
]

# ---------------------------------------------------------------------------
# Dates used by the generators
# ---------------------------------------------------------------------------

BENCHMARK_DATE = _dt.date(2026, 12, 27)


def active_cap_for(ingredient: str, population: str | None = None):
    """Return the current cap for a nutrient or novel food, or None when no cap is established."""
    if ingredient == "nr_cl" and population == "pregnancy":
        return NOVEL_FOODS["nr_cl"]["pregnancy_max_per_day"]
    if ingredient in NOVEL_FOODS:
        return NOVEL_FOODS[ingredient]["max_per_day"]
    return EFSA_UL.get(ingredient)
