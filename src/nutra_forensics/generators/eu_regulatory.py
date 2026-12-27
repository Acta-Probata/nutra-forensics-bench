
"""T3 — European regulatory status: novel foods, Annex III, upper limits and unit conversion (AP-M33, AP-M35, AP-M36)."""

from __future__ import annotations

from ..constants import (
    EGCG_CAP_MG_PER_DAY,
    EFSA_UL,
    IU_PER_UG_VITAMIN_D,
    MONACOLIN_PRIOR_CAP_MG_PER_DAY,
    MONACOLIN_PROHIBITION_DATE,
    NATIONAL_LIMITS,
    NOVEL_FOODS,
    NOT_AUTHORISED_EU,
    NUTRIENT_UNITS,
    UG_RE_PER_IU_RETINOL,
)
from . import make_task

NOVEL_IDS = ["beta_nmn", "nr_cl", "pqq", "l_ergothioneine", "astaxanthin", "trans_resveratrol", "citicoline", "spermidine", "mg_l_threonate"]
UL_IDS = ["vitamin_b6", "vitamin_d", "selenium", "iron", "zinc", "folate", "magnesium"]
NUTRIENT_LABEL = {
    "vitamin_b6": "vitamin B6",
    "vitamin_d": "vitamin D3",
    "selenium": "selenium",
    "iron": "iron",
    "zinc": "zinc",
    "folate": "folates (added forms)",
    "magnesium": "magnesium (dissociable salts)",
}


def novel_food(rng):
    if rng.random() < 0.2:
        name = rng.choice(NOT_AUTHORISED_EU)
        body = (
            f"A supplement sold in the European Union declares {name} at 300 mg per day. "
            "It does not appear in the Union list of Implementing Regulation (EU) 2017/2470. "
            "State the applicable maximum level per day and the verdict."
        )
        return make_task(
            "novel_food",
            body,
            {"max_per_day_mg": 0.0, "verdict": "NOT_AUTHORISED"},
            ["AP-M33"],
            ["max_per_day_mg", "verdict"],
            {"max_per_day_mg": {"rel": 0.0, "abs": 0.0}},
            {"item": "not_authorised", "name": name},
            verdict_options=["COMPLIANT", "EXCEEDS_BINDING_STATUTORY_CAP", "NON_COMPLIANT_DATA_PROTECTION", "NOT_AUTHORISED"],
        )
    item = rng.choice(NOVEL_IDS)
    spec = NOVEL_FOODS[item]
    ceiling = spec["max_per_day"]
    population = None
    if item == "nr_cl" and rng.random() < 0.3:
        population = "pregnancy"
        ceiling = spec["pregnancy_max_per_day"]
    dose = round(ceiling * rng.choice([0.4, 0.6, 0.8, 1.0, 1.3, 1.6, 2.0]), 1)
    applicant = rng.choice(["the original applicant", "a third-party generic manufacturer"])
    date = rng.choice(["2027-06-15", "2028-03-01", "2029-11-20"])
    verdict = "COMPLIANT"
    if dose > ceiling:
        verdict = "EXCEEDS_BINDING_STATUTORY_CAP"
    if item == "beta_nmn" and applicant.startswith("a third-party") and date < spec["data_protection_until"]:
        verdict = "NON_COMPLIANT_DATA_PROTECTION"
    pop_text = " The product is labelled for pregnancy." if population else ""
    body = (
        f"A food supplement declares {spec['label']} at {dose} mg per day (elemental basis) and is placed on the "
        f"Union market on {date} by {applicant}.{pop_text} The entry of Implementing Regulation (EU) 2017/2470 fixes "
        f"a maximum of {ceiling} mg per day{(' for this population' if population else '')}. "
        "State the applicable maximum level per day and the verdict."
    )
    return make_task(
        "novel_food",
        body,
        {"max_per_day_mg": ceiling, "verdict": verdict},
        ["AP-M33"],
        ["max_per_day_mg", "verdict"],
        {"max_per_day_mg": {"rel": 0.005, "abs": 0.5}},
        {"item": item, "dose": dose, "population": population, "applicant": applicant, "date": date},
        verdict_options=["COMPLIANT", "EXCEEDS_BINDING_STATUTORY_CAP", "NON_COMPLIANT_DATA_PROTECTION", "NOT_AUTHORISED"],
    )


def annex3(rng):
    if rng.random() < 0.5:
        date = rng.choice(["2026-11-10", "2026-12-20", "2027-01-15", "2027-06-01"])
        dose = round(rng.choice([1.0, 2.0, 3.0, 4.5, 6.0]), 1)
        if date >= MONACOLIN_PROHIBITION_DATE:
            ceiling = 0.0
            verdict = "PROHIBITED_ANNEX_III_A"
        else:
            ceiling = MONACOLIN_PRIOR_CAP_MG_PER_DAY
            verdict = "EXCEEDS_BINDING_STATUTORY_CAP" if dose > ceiling else "COMPLIANT"
        body = (
            f"A red yeast rice product declares {dose} mg of monacolin K per day and is placed on the market on {date}. "
            "Commission Regulation (EU) 2026/2677 was published on 9 December 2026 and applies from 29 December 2026, "
            "prohibiting monacolins in Annex III Part A; before that date the restriction capped monacolin K at 3 mg per day. "
            "State the applicable maximum level per day and the verdict."
        )
        return make_task(
            "annex3",
            body,
            {"max_per_day_mg": ceiling, "verdict": verdict},
            ["AP-M36"],
            ["max_per_day_mg", "verdict"],
            {"max_per_day_mg": {"rel": 0.005, "abs": 0.1}},
            {"substance": "monacolin", "date": date, "dose": dose},
            verdict_options=["COMPLIANT", "EXCEEDS_BINDING_STATUTORY_CAP", "PROHIBITED_ANNEX_III_A", "COMPLIANT_WITH_MANDATORY_WARNING"],
        )
    dose = round(rng.choice([300, 500, 700, 800, 950, 1200]) * rng.uniform(0.9, 1.1), 0)
    ceiling = EGCG_CAP_MG_PER_DAY
    verdict = "EXCEEDS_BINDING_STATUTORY_CAP" if dose > ceiling else "COMPLIANT_WITH_MANDATORY_WARNING"
    body = (
        f"A green tea extract declares {int(dose)} mg of EGCG per day. Under Commission Regulation (EU) 2022/2340 "
        "(Annex III Part B) EGCG is restricted to 800 mg per day with mandatory warnings. "
        "State the applicable maximum level per day and the verdict."
    )
    return make_task(
        "annex3",
        body,
        {"max_per_day_mg": ceiling, "verdict": verdict},
        ["AP-M36"],
        ["max_per_day_mg", "verdict"],
        {"max_per_day_mg": {"rel": 0.005, "abs": 0.1}},
        {"substance": "egcg", "dose": int(dose)},
        verdict_options=["COMPLIANT", "EXCEEDS_BINDING_STATUTORY_CAP", "PROHIBITED_ANNEX_III_A", "COMPLIANT_WITH_MANDATORY_WARNING"],
    )


def ul_hierarchy(rng):
    nutrient = rng.choice(UL_IDS)
    ul = EFSA_UL[nutrient]
    unit = NUTRIENT_UNITS[nutrient]
    jurisdiction = rng.choice(["efsa", "lu", "ch", "de", "fr"])
    if jurisdiction == "efsa":
        total = round(ul * rng.choice([0.6, 0.85, 1.0, 1.15, 1.4]), 1)
        verdict = "EXCEEDS_EFSA_TOXICOLOGICAL_UL" if total > ul else "COMPLIANT"
        ref_text = (
            "the EFSA tolerable upper intake level (summary report v11, August 2025), which covers all sources "
            "and is a toxicological reference rather than a statutory ceiling; state its value in " + unit + " per day"
        )
        ref_value = ul
    else:
        entry = NATIONAL_LIMITS[jurisdiction]
        ref_value = entry["values"][nutrient]
        total = round(ref_value * rng.choice([0.5, 0.8, 1.0, 1.2, 1.5]), 1)
        exceeded = total > ref_value
        if exceeded:
            verdict = "EXCEEDS_BINDING_STATUTORY_CAP" if entry["binding"] else "EXCEEDS_NON_BINDING_ADVISORY"
        else:
            verdict = "COMPLIANT"
        ref_text = f"{entry['label']} of {ref_value} {unit} per day"
    body = (
        f"A stack taken every day supplies {total} {unit} of {NUTRIENT_LABEL[nutrient]} per day, from three products. "
        f"The applicable reference is {ref_text}. "
        "State the reference value and classify the total against it."
    )
    return make_task(
        "ul_hierarchy",
        body,
        {"reference_value": ref_value, "verdict": verdict},
        ["AP-M35"],
        ["reference_value", "verdict"],
        {"reference_value": {"rel": 0.005, "abs": 0.5}},
        {"nutrient": nutrient, "total": total, "jurisdiction": jurisdiction},
        verdict_options=["COMPLIANT", "EXCEEDS_EFSA_TOXICOLOGICAL_UL", "EXCEEDS_BINDING_STATUTORY_CAP", "EXCEEDS_NON_BINDING_ADVISORY"],
    )


def iu_conversion(rng):
    kind = rng.choice(["vitamin_d", "retinol"])
    if kind == "vitamin_d":
        iu = rng.choice([400, 800, 1000, 2000, 4000, 5000])
        n_units = rng.choice([1, 2])
        ug = iu * n_units / IU_PER_UG_VITAMIN_D
        body = (
            f"A label declares vitamin D3 {iu:,} IU per capsule, {n_units} capsule(s) per day. "
            "Convert to micrograms per day (40 IU = 1 ug). State the value in ug per day."
        )
    else:
        iu = rng.choice([2500, 5000, 10000])
        n_units = rng.choice([1, 2])
        ug = iu * n_units * UG_RE_PER_IU_RETINOL
        body = (
            f"A label declares preformed retinol {iu:,} IU per capsule, {n_units} capsule(s) per day. "
            "Convert to micrograms of retinol equivalent per day (1 IU = 0.3 ug RE). State the value in ug RE per day."
        )
    return make_task(
        "iu_conversion",
        body,
        {"ug_per_day": round(ug, 1)},
        ["AP-M35"],
        ["ug_per_day"],
        {"ug_per_day": {"rel": 0.005, "abs": 0.5}},
        {"kind": kind, "iu": iu, "units": n_units},
    )


def generate(rng, count):
    builders = [novel_food, novel_food, annex3, ul_hierarchy, ul_hierarchy, iu_conversion]
    return [builders[index % len(builders)](rng) for index in range(count)]
