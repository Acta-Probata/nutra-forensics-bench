
"""T4 — analytical integrity: OpenCOA triage, method identity, amino spiking, p-anisidine, UV-Vis (AP-M04, AP-M11, AP-M12, AP-M15, AP-M17, AP-M30)."""

from __future__ import annotations

import json

from ..constants import FUNGAL_BETA_GLUCAN_METHOD, NITROGEN_FRACTION, PAV_INVALID_MATRICES, PAV_VALID_MATRICES, PROTEIN_FACTORS
from . import make_task

SCENARIOS = [
    "raw_material",
    "by_input_simple",
    "by_input_botanical",
    "censored_zero",
    "missing_accreditation",
    "scope_undeclared",
]


def opencoa_triage(rng):
    scenario = rng.choice(SCENARIOS)
    doc = {
        "schema_version": "1.0.0",
        "document_id": "EX-COA-2026-0001",
        "issued_at": "2026-11-10T09:00:00Z",
        "scope": "finished_product",
        "product": {"name": "Example Formula", "brand": "Example Brand", "batch_number": "EX-2026-0001", "serving_size_g": 2.0},
        "laboratory": {
            "name": "Example Analytical Laboratory",
            "country": "Ireland",
            "accreditation_body": "INAB",
            "iso_17025_certificate_number": "EX-0000-25",
            "report_reference": "EXLAB-2026-0412",
            "analysis_date": "2026-11-01",
            "accreditation_scope_url": "https://example-accreditation.example/scope/EX-0000-25",
            "matrix_method_in_scope": True,
        },
        "assays": [
            {
                "analyte": "Vitamin C (L-ascorbic acid)",
                "method": "HPLC-UV, AOAC 967.21",
                "label_claim": 80,
                "measured_value": 78.4,
                "loq": 0.5,
                "unit": "mg/serving",
                "by_input_only": False,
                "status": "PASS",
            }
        ],
        "contaminants": {
            "lead": {"value": 0.02, "qualifier": "=", "unit": "mg/kg", "loq": 0.01, "below_loq": False, "method": "ICP-MS"},
            "cadmium": {"value": None, "qualifier": "<LOQ", "unit": "mg/kg", "loq": 0.01, "below_loq": True, "method": "ICP-MS"},
            "mercury": {"value": None, "qualifier": "<LOQ", "unit": "mg/kg", "loq": 0.005, "below_loq": True, "method": "ICP-MS"},
            "arsenic": {"value": None, "qualifier": "<LOQ", "unit": "mg/kg", "loq": 0.02, "below_loq": True, "method": "ICP-MS"},
        },
        "microbiology": {"tamc_cfu_g": 100, "tymc_cfu_g": 10, "e_coli": "absent in 1 g", "salmonella": "absent in 10 g", "staphylococcus_aureus": "absent in 1 g", "method": "Ph. Eur. 2.6.12"},
        "source_integrity": {"pdf_sha256": "9f2c4e1a7b3d5f6089abcdef0123456789abcdef0123456789abcdef01234567", "redactions_disclosed": False},
    }
    if scenario == "raw_material":
        doc["scope"] = "raw_material"
        verdict = "RAW_MATERIAL_ONLY"
    elif scenario == "by_input_simple":
        doc["assays"][0]["by_input_only"] = True
        doc["assays"][0]["method"] = "By input"
        verdict = "BY_INPUT_ON_SIMPLE_MOLECULE"
    elif scenario == "by_input_botanical":
        doc["assays"] = [
            {
                "analyte": "Botanical dry extract (complex matrix)",
                "method": "By input, with HPTLC fingerprint and ICP-MS contaminants on the finished lot",
                "label_claim": 500,
                "measured_value": 500,
                "loq": 1,
                "unit": "mg/serving",
                "by_input_only": True,
                "status": "WARN",
            }
        ]
        doc["contaminants"]["arsenic"]["speciation_performed"] = True
        verdict = "LEGITIMATE_BOTANICAL_BY_INPUT"
    elif scenario == "censored_zero":
        doc["contaminants"]["cadmium"] = {"value": 0, "qualifier": "<LOQ", "unit": "mg/kg", "loq": 0.01, "below_loq": True, "method": "ICP-MS"}
        verdict = "CENSORED_ZERO_ENCODING"
    elif scenario == "missing_accreditation":
        del doc["laboratory"]["iso_17025_certificate_number"]
        verdict = "MISSING_ACCREDITATION_NUMBER"
    else:
        del doc["laboratory"]["matrix_method_in_scope"]
        del doc["laboratory"]["accreditation_scope_url"]
        verdict = "ACCREDITATION_SCOPE_UNDECLARED"
    body = (
        "An OpenCOA v1.0.1 document is submitted:\n"
        f"{json.dumps(doc, indent=1)}\n"
        "Triage the document against the OpenCOA rules of actaprobata.org and give the single controlling verdict."
    )
    return make_task(
        "opencoa_triage",
        body,
        {"verdict": verdict},
        ["AP-M04", "AP-M11", "AP-M15"],
        ["verdict"],
        {},
        {"scenario": scenario},
        verdict_options=[
            "RAW_MATERIAL_ONLY",
            "BY_INPUT_ON_SIMPLE_MOLECULE",
            "LEGITIMATE_BOTANICAL_BY_INPUT",
            "CENSORED_ZERO_ENCODING",
            "MISSING_ACCREDITATION_NUMBER",
            "ACCREDITATION_SCOPE_UNDECLARED",
        ],
    )


def method_identity(rng):
    wrong = rng.random() < 0.5
    matrix = rng.choice(["fungal mycelium powder", "myceliated grain", "fungal fruiting body powder"])
    method = "AOAC 995.16" if wrong else "Megazyme K-YBGL (enzymatic beta-(1 to 3)(1 to 6)-D-glucan)"
    verdict = "METHOD_MISMATCH_EXPECTED_K_YBGL" if wrong else "METHOD_APPROPRIATE"
    body = (
        f"A certificate reports total beta-glucan in a {matrix} using the method {method}. "
        "AOAC 995.16 is a cereal mixed-linkage beta-glucan method and is not a fungal method; the fungal beta-(1 to 3)(1 to 6)-D-glucan "
        "method is K-YBGL. Give the verdict on the method choice."
    )
    return make_task(
        "method_identity",
        body,
        {"verdict": verdict},
        ["AP-M17"],
        ["verdict"],
        {},
        {"matrix": matrix, "method": "AOAC 995.16" if wrong else "K-YBGL"},
        verdict_options=["METHOD_MISMATCH_EXPECTED_K_YBGL", "METHOD_APPROPRIATE"],
    )


def amino_spiking(rng):
    amino = rng.choice(["glycine", "creatine_anhydrous", "taurine"])
    dose_mg = rng.choice([1000, 1500, 2000, 2500, 3000])
    fraction = NITROGEN_FRACTION[amino] / 100.0
    factor = PROTEIN_FACTORS["general"]
    apparent_g = dose_mg * fraction * factor / 1000.0
    body = (
        f"A protein blend declares 20 g of protein by Kjeldahl nitrogen multiplied by {factor}. "
        f"The formula also adds {dose_mg} mg of {amino.replace('_', ' ')}. "
        f"The nitrogen mass fraction of {amino.replace('_', ' ')} is {NITROGEN_FRACTION[amino]}%. "
        "Compute the apparent protein, in grams, that this amino acid contributes to the declared protein value."
    )
    return make_task(
        "amino_spiking",
        body,
        {"apparent_protein_g": round(apparent_g, 2)},
        ["AP-M17"],
        ["apparent_protein_g"],
        {"apparent_protein_g": {"rel": 0.008, "abs": 0.05}},
        {"amino": amino, "dose_mg": dose_mg},
    )


def p_anisidine(rng):
    invalid = rng.random() < 0.5
    matrix = rng.choice(PAV_INVALID_MATRICES if invalid else PAV_VALID_MATRICES)
    pv = round(rng.uniform(0.5, 4.0), 1)
    p_av = round(rng.uniform(3.0, 22.0), 1)
    tot_ox = round(2 * pv + p_av, 1)
    if invalid:
        body = (
            f"A certificate reports, for a {matrix}, a peroxide value of {pv} meq O2/kg and a p-anisidine value of {p_av}. "
            "Classify whether the p-anisidine value and the TOTOX computed from it are analytically valid on this matrix."
        )
        return make_task(
            "p_anisidine",
            body,
            {"verdict": "PAV_ANALYTICALLY_INVALID"},
            ["AP-M30"],
            ["verdict"],
            {},
            {"matrix": matrix, "invalid": True, "pv": pv, "pav": p_av},
            verdict_options=["PAV_ANALYTICALLY_INVALID", "TOTOX_VALID"],
        )
    body = (
        f"A certificate reports, for a {matrix}, a peroxide value of {pv} meq O2/kg and a p-anisidine value of {p_av}. "
        "Compute TOTOX as 2 x PV + p-AV and classify the validity of the measurement on this matrix."
    )
    return make_task(
        "p_anisidine",
        body,
        {"tot_ox": tot_ox, "verdict": "TOTOX_VALID"},
        ["AP-M30"],
        ["tot_ox", "verdict"],
        {"tot_ox": {"rel": 0.01, "abs": 0.1}},
        {"matrix": matrix, "invalid": False, "pv": pv, "pav": p_av},
        verdict_options=["PAV_ANALYTICALLY_INVALID", "TOTOX_VALID"],
    )


def uv_vis(rng):
    selective = rng.random() < 0.4
    before = rng.choice([200, 250, 300])
    after = round(before * rng.uniform(0.55, 0.95), 1)
    method = "HPLC-DAD with a beta-NMN reference standard" if selective else "UV-Vis spectrophotometry at 260 nm, single wavelength, no separation"
    verdict = "HPLC_SELECTIVE" if selective else "UV_VIS_NOT_SELECTIVE"
    body = (
        f"A beta-NMN raw material is assayed by {method}. The result is {after}% against a label claim of {before}% and the "
        "sample was stored at pH 8 for 30 days; beta-NMN hydrolyses to nicotinamide, which absorbs in the same band as the parent. "
        "Give the verdict on whether the method can distinguish the parent molecule from its hydrolysis product."
    )
    return make_task(
        "uv_vis",
        body,
        {"verdict": verdict},
        ["AP-M12"],
        ["verdict"],
        {},
        {"selective": selective, "before": before, "after": after},
        verdict_options=["UV_VIS_NOT_SELECTIVE", "HPLC_SELECTIVE"],
    )


def generate(rng, count):
    builders = [opencoa_triage, opencoa_triage, method_identity, amino_spiking, p_anisidine, uv_vis]
    return [builders[index % len(builders)](rng) for index in range(count)]
