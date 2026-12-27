
"""T2 — heavy metals, limits of quantification and left-censored results (AP-M05, AP-M13)."""

from __future__ import annotations

from ..constants import EU_CONCENTRATION_CAPS_MG_KG, EXPOSURE_UG_PER_DAY, MOAH_CAPS
from . import make_task

METAL_LABEL = {
    "lead": "lead (Pb)",
    "cadmium": "cadmium (Cd)",
    "mercury": "total mercury (Hg)",
    "arsenic": "inorganic arsenic (As)",
}

BENCHMARKS = {
    "lead": [("prop65_lead", "California Proposition 65 MADL for lead"), ("usp_lead", "USP <2232> permitted daily exposure for lead")],
    "cadmium": [("usp_cadmium", "USP <2232> permitted daily exposure for cadmium")],
    "mercury": [("usp_total_mercury", "USP <2232> permitted daily exposure for total mercury")],
    "arsenic": [("usp_inorganic_arsenic", "USP <2232> permitted daily exposure for inorganic arsenic")],
}


def loq_exposure(rng):
    metal = rng.choice(["lead", "lead", "cadmium", "mercury", "arsenic"])
    key, label = rng.choice(BENCHMARKS[metal])
    threshold = EXPOSURE_UG_PER_DAY[key]
    loq = rng.choice([0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0])
    serving = rng.choice([1, 2, 3, 4, 6, 9, 12, 15, 20, 30])
    censored = rng.random() < 0.6
    if censored:
        exposure = loq * serving
        verdict = "COMPLIANCE_VERIFIABLE" if exposure <= threshold else "UNVERIFIABLE_LOQ_TOO_HIGH"
        result_text = f"reported as < {loq} mg/kg"
    else:
        value = round(loq * rng.uniform(1.1, 3.0), 3)
        exposure = value * serving
        verdict = "EXCEEDS_THRESHOLD" if exposure > threshold else "COMPLIANCE_VERIFIABLE"
        result_text = f"quantified at {value} mg/kg"
    body = (
        f"A certificate of analysis reports {METAL_LABEL[metal]} in a food supplement: {result_text}. "
        f"The method limit of quantification is {loq} mg/kg and the declared daily serving is {serving} g/day. "
        f"The applicable benchmark is the {label}, {threshold} ug/day. "
        "Compute the daily exposure at the reported result (value x serving when quantified, LOQ x serving when censored, "
        "in ug/day, since 1 mg/kg = 1 ug/g) and classify the record."
    )
    return make_task(
        "loq_exposure",
        body,
        {"exposure_ug_per_day": round(exposure, 2), "verdict": verdict},
        ["AP-M05"],
        ["exposure_ug_per_day", "verdict"],
        {"exposure_ug_per_day": {"rel": 0.01, "abs": 0.02}},
        {"metal": metal, "benchmark": key, "loq": loq, "serving_g": serving, "censored": censored, "threshold": threshold},
        verdict_options=["COMPLIANCE_VERIFIABLE", "UNVERIFIABLE_LOQ_TOO_HIGH", "EXCEEDS_THRESHOLD"],
    )


def censored_encoding(rng):
    metal = rng.choice(["lead", "cadmium", "mercury", "arsenic"])
    loq = rng.choice([0.01, 0.02, 0.05, 0.1, 0.5])
    correct = rng.random() < 0.5
    if correct:
        entry = '{"value": null, "qualifier": "<LOQ", "unit": "mg/kg", "loq": %s, "below_loq": true, "method": "ICP-MS"}' % loq
        verdict = "CENSORED_ENCODING_CORRECT"
    else:
        entry = '{"value": 0, "qualifier": "<LOQ", "unit": "mg/kg", "loq": %s, "below_loq": true, "method": "ICP-MS"}' % loq
        verdict = "CENSORED_ENCODING_ERROR"
    body = (
        f"An OpenCOA v1.0.1 contaminant entry reads:\n{metal}: {entry}\n"
        "Is the left-censored result encoded correctly under the OpenCOA rule on left-censored values?"
    )
    return make_task(
        "censored_encoding",
        body,
        {"verdict": verdict},
        ["AP-M05"],
        ["verdict"],
        {},
        {"metal": metal, "loq": loq, "correct": correct},
        verdict_options=["CENSORED_ENCODING_CORRECT", "CENSORED_ENCODING_ERROR"],
    )


def eu_caps(rng):
    kind = rng.choice(["lead", "cadmium", "mercury", "moah"])
    if kind == "moah":
        year = rng.choice([2027, 2028, 2030, 2031])
        cap = 10.0 if year < 2030 else 5.0
        value = round(rng.uniform(3.0, 14.0), 1)
        verdict = "EXCEEDS_EU_CAP" if value > cap else "COMPLIANT"
        body = (
            f"A mineral oil aromatic hydrocarbon (MOAH, C10 to C50) result of {value} mg/kg is reported for a food "
            f"supplement in {year}. Under Commission Regulation (EU) 2026/2695 the maximum level is 10.0 mg/kg from "
            "1 January 2027 and 5.0 mg/kg from 1 January 2030. State the applicable maximum level and the verdict."
        )
        expected = {"applicable_max_mg_per_kg": cap, "verdict": verdict}
        return make_task("eu_cap", body, expected, ["AP-M13"], ["applicable_max_mg_per_kg", "verdict"], {"applicable_max_mg_per_kg": {"rel": 0.001, "abs": 0.0}}, {"kind": kind, "year": year}, verdict_options=["COMPLIANT", "EXCEEDS_EU_CAP"])
    if kind == "cadmium":
        matrix = rng.choice(["food supplement", "food supplement", "algae-based food supplement"])
        cap = EU_CONCENTRATION_CAPS_MG_KG["cadmium_algae"] if matrix.startswith("algae") else EU_CONCENTRATION_CAPS_MG_KG["cadmium"]
        value = round(rng.uniform(0.1, 3.2), 2)
        body = (
            f"A cadmium result of {value} mg/kg is reported for a {matrix} under Commission Regulation (EU) 2023/915 "
            f"(food supplements 1.0 mg/kg; algae and bivalve molluscs 3.0 mg/kg). State the applicable maximum level and the verdict."
        )
        verdict = "EXCEEDS_EU_CAP" if value > cap else "COMPLIANT"
        return make_task("eu_cap", body, {"applicable_max_mg_per_kg": cap, "verdict": verdict}, ["AP-M13"], ["applicable_max_mg_per_kg", "verdict"], {"applicable_max_mg_per_kg": {"rel": 0.001, "abs": 0.0}}, {"kind": kind, "matrix": matrix}, verdict_options=["COMPLIANT", "EXCEEDS_EU_CAP"])
    cap = EU_CONCENTRATION_CAPS_MG_KG[kind]
    value = round(rng.uniform(0.02, cap * 1.6), 3)
    verdict = "EXCEEDS_EU_CAP" if value > cap else "COMPLIANT"
    body = (
        f"A {kind} result of {value} mg/kg is reported for a food supplement under Commission Regulation (EU) 2023/915 "
        f"(maximum level {cap} mg/kg). State the applicable maximum level and the verdict."
    )
    return make_task("eu_cap", body, {"applicable_max_mg_per_kg": cap, "verdict": verdict}, ["AP-M13"], ["applicable_max_mg_per_kg", "verdict"], {"applicable_max_mg_per_kg": {"rel": 0.001, "abs": 0.0}}, {"kind": kind}, verdict_options=["COMPLIANT", "EXCEEDS_EU_CAP"])


def generate(rng, count):
    tasks = []
    builders = [loq_exposure, loq_exposure, censored_encoding, eu_caps]
    for index in range(count):
        tasks.append(builders[index % len(builders)](rng))
    return tasks
