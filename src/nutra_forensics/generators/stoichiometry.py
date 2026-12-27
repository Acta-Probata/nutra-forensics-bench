
"""T1 — stoichiometry, proprietary blend bounds and capsule fill physics (AP-M01 to AP-M03, AP-M08)."""

from __future__ import annotations

from ..constants import (
    CAPSULE_SIZE_00_VOLUME,
    CAPSULE_VOLUMES_ML,
    CONSISTENT_BAND,
    INFLATION_BAND,
    MINERAL_SALTS,
)
from . import make_task

SALT_IDS = [
    "mg-bisglycinate",
    "mg-citrate-3-2",
    "mg-citrate-3-2-nonahydrate",
    "mg-hydrogen-citrate",
    "mg-malate-1-1",
    "mg-malate-1-1-trihydrate",
    "zn-bisglycinate",
    "zn-bisglycinate-monohydrate",
    "zn-gluconate",
    "zn-gluconate-trihydrate",
    "zn-picolinate",
    "ca-carbonate",
    "ca-citrate",
    "ca-citrate-tetrahydrate",
]


def blend_bound(rng):
    total = rng.choice([200, 300, 400, 500, 750, 1000, 1200, 1500, 2000, 2500, 3000, 4000, 5000, 6000])
    k = rng.randint(2, 12)
    max_mg = total / k
    body = (
        f"A proprietary blend weighs {total} mg in total and lists {k} ingredients in descending order of mass. "
        "No individual amount is printed. What is the maximum mass, in mg, that the k-th ingredient can carry "
        "under the strict minimum-bound inequality of AP-M01?"
    )
    return make_task(
        "blend_bound",
        body,
        {"max_mg": round(max_mg, 1)},
        ["AP-M01"],
        ["max_mg"],
        {"max_mg": {"rel": 0.005, "abs": 0.05}},
        {"total_mg": total, "k": k},
    )


def mineral_ratio(rng):
    mode = rng.choice(["consistent", "consistent", "inflation", "inflation", "dimagnesium"])
    if mode == "dimagnesium":
        salt_id = "mg-dimagnesium-malate"
        salt = MINERAL_SALTS[salt_id]
        compound = rng.randrange(400, 1600, 25)
        elemental = round(compound * salt["percent"] / 100 * rng.uniform(0.9, 0.99), 1)
        verdict = "CONSISTENT_WITH_DIMAGNESIUM_MALATE"
    else:
        salt_id = rng.choice(SALT_IDS)
        if mode == "inflation" and "malate" in salt_id:
            mode = "consistent"  # a malate has a tolerance band (di-magnesium malate to 23% Mg): no inflation case
        salt = MINERAL_SALTS[salt_id]
        compound = rng.randrange(200, 1600, 25)
        low, high = CONSISTENT_BAND if mode == "consistent" else INFLATION_BAND
        elemental = round(compound * salt["percent"] / 100 * rng.uniform(low, high), 1)
        verdict = "CONSISTENT" if mode == "consistent" else "STOICHIOMETRIC_INFLATION"
    theoretical = round(compound * salt["percent"] / 100, 1)
    body = (
        f"A label line reads: {salt['name']} {compound} mg, providing {elemental} mg elemental {salt['element'].lower()}. "
        f"Theoretical elemental share of the pure compound: {salt['percent']}%. "
        "Classify the line and give the theoretical maximum elemental mass, in mg, that this compound mass can carry."
    )
    return make_task(
        "mineral_ratio",
        body,
        {"verdict": verdict, "theoretical_max_mg": theoretical},
        ["AP-M03", "AP-M08"],
        ["verdict", "theoretical_max_mg"],
        {"theoretical_max_mg": {"rel": 0.006, "abs": 0.2}},
        {"salt_id": salt_id, "mode": mode},
        verdict_options=["CONSISTENT", "STOICHIOMETRIC_INFLATION", "CONSISTENT_WITH_DIMAGNESIUM_MALATE"],
    )


def capsule_fill(rng):
    n_caps = rng.randint(1, 4)
    band = rng.choice(["pass", "pass", "info", "warn"])
    if band == "pass":
        per_cap = rng.randrange(250, 510, 10)  # below the floor of 522.5 mg (size 00 at 0.55 g/mL)
    elif band == "info":
        per_cap = rng.randrange(540, 750, 10)  # inside the window 522.5 to 760 mg
    else:
        per_cap = rng.randrange(770, 1200, 10)  # above the ceiling of 760 mg (size 00 at 0.80 g/mL)
    total = per_cap * n_caps
    first = int(round(total * rng.uniform(0.45, 0.65) / 5.0) * 5)
    second = total - first
    herb_mg = rng.randrange(300, 900, 50)
    ratio = rng.choice([10, 20])
    d3_ug = rng.choice([25, 50])
    body = (
        f"A label reads:\n"
        f"Serving size: {n_caps} capsule(s) (two-piece hard capsule, size 00).\n"
        f"Ingredient 1: Magnesium bisglycinate {first} mg (providing {round(first * 0.141, 1)} mg elemental magnesium).\n"
        f"Ingredient 2: Botanical extract standardised to 5% marker, {second} mg.\n"
        f"Ingredient 3: Botanical extract {ratio}:1 (equiv. to {herb_mg} mg dry root) 250 mg.\n"
        f"Ingredient 4: Vitamin D3 {d3_ug} ug ({d3_ug * 40:,} IU).\n"
        f"Count the counted powder mass only (no equivalence statement, no IU), divide by the serving count, "
        "and classify the fill against the size 00 capsule capacity."
    )
    expected = {"mg_per_capsule": round(total / n_caps, 1), "verdict": band.upper()}
    return make_task(
        "capsule_fill",
        body,
        expected,
        ["AP-M02"],
        ["mg_per_capsule", "verdict"],
        {"mg_per_capsule": {"rel": 0.006, "abs": 0.5}},
        {"band": band, "total_mg": total, "capsules": n_caps, "size_00_volume_ml": CAPSULE_SIZE_00_VOLUME},
        verdict_options=["PASS", "INFO", "WARN"],
    )


def generate(rng, count):
    tasks = []
    builders = [blend_bound, mineral_ratio, capsule_fill]
    for index in range(count):
        builder = builders[index % len(builders)]
        tasks.append(builder(rng))
    return tasks
