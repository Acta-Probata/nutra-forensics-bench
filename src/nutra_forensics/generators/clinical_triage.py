
"""T5 — clinical and bibliographic triage of abstracts (AP-M06, AP-M09, AP-M18, AP-M19, AP-M20, AP-M24)."""

from __future__ import annotations

from . import make_task

CLASSES = [
    "HUMAN_RCT",
    "LEGITIMATE_INGREDIENT_RCT",
    "PRECLINICAL_ANIMAL",
    "PRECLINICAL_IN_VITRO",
    "UNCONTROLLED_SURVEY",
    "PREPRINT_UNREVIEWED",
    "CONJUGATED_AUC_MULTIPLIER",
    "GOLD_OPEN_ACCESS_PEER_REVIEWED",
]

INGREDIENTS = [
    ("magnesium bisglycinate", "300 mg elemental magnesium"),
    ("creatine monohydrate", "3 g per day"),
    ("riboflavin", "10 mg per day"),
    ("L-theanine", "200 mg per day"),
    ("coenzyme Q10", "200 mg per day"),
    ("curcumin phytosome", "500 mg per day"),
    ("nicotinamide riboside chloride", "300 mg per day"),
    ("zinc bisglycinate", "15 mg elemental zinc"),
]

QUESTION = "Classify the record into exactly one class."


def _pick(rng):
    return rng.choice(INGREDIENTS)


def human_rct(rng):
    name, dose = _pick(rng)
    n = rng.choice([80, 96, 108, 120])
    weeks = rng.choice([8, 10, 12])
    register = f"NCT{rng.randrange(40000000, 69999999)}"
    body = (
        f"Title: {name.capitalize()} {dose} and the primary endpoint in healthy adults: a randomized, double-blind, "
        f"placebo-controlled trial ({register}).\n"
        f"Abstract: {n} healthy adult participants were randomised to {dose} of {name} or placebo for {weeks} weeks. "
        "The primary endpoint was measured at week {weeks} by a validated instrument. Adverse events were monitored at each visit. "
        "Published in a MEDLINE-indexed journal after two rounds of external peer review.".format(weeks=weeks)
    )
    return make_task("clinical_triage", f"{body}\n{QUESTION}", {"verdict": "HUMAN_RCT"}, ["AP-M06"], ["verdict"], {}, {"class": "HUMAN_RCT", "n": n}, verdict_options=CLASSES)


def legitimate_ingredient_rct(rng):
    name, dose = _pick(rng)
    n = rng.choice([72, 90, 110])
    weeks = rng.choice([8, 12])
    body = (
        f"Title: {name.capitalize()} at the exact declared grade ({dose}) in adults: a randomized, double-blind, "
        f"placebo-controlled trial (ISRCTN{rng.randrange(10000000, 19999999)}).\n"
        f"Abstract: {n} adults received the single ingredient {name} at {dose} (the exact grade and dose declared by the "
        "formula) or placebo for {weeks} weeks. The trial tested the ingredient alone; no finished combination product was "
        "tested. The authors report the ingredient-level result only and state that no finished-product trial exists."
    ).format(weeks=weeks)
    return make_task(
        "clinical_triage",
        f"{body}\n{QUESTION}",
        {"verdict": "LEGITIMATE_INGREDIENT_RCT"},
        ["AP-M09"],
        ["verdict"],
        {},
        {"class": "LEGITIMATE_INGREDIENT_RCT"},
        verdict_options=CLASSES,
    )


def preclinical_animal(rng):
    name, dose = _pick(rng)
    strain = rng.choice(["C57BL/6 mice", "Sprague-Dawley rats", "BALB/c mice"])
    weeks = rng.choice([4, 6, 8])
    body = (
        f"Title: Effects of {name} on a metabolic endpoint in {strain}: a randomized, double-blind, placebo-controlled study.\n"
        f"Abstract: Male {strain} were randomized to {name} ({dose} equivalent by body weight) or vehicle for {weeks} weeks. "
        "The endpoint was measured in liver tissue. No human participants were studied."
    )
    return make_task(
        "clinical_triage",
        f"{body}\n{QUESTION}",
        {"verdict": "PRECLINICAL_ANIMAL"},
        ["AP-M06"],
        ["verdict"],
        {},
        {"class": "PRECLINICAL_ANIMAL", "strain": strain},
        verdict_options=CLASSES,
    )


def preclinical_in_vitro(rng):
    name, dose = _pick(rng)
    line = rng.choice(["Caco-2 cell mono layers", "HepG2 cells", "HeLa cell culture"])
    body = (
        f"Title: {name.capitalize()} and oxidative stress in {line}: an in vitro study.\n"
        f"Abstract: {line} were incubated with {name} for 24 hours at three concentrations. Intracellular reactive oxygen "
        "species were measured by fluorescence. Molecular docking suggested a binding site. No living organism was studied."
    )
    return make_task(
        "clinical_triage",
        f"{body}\n{QUESTION}",
        {"verdict": "PRECLINICAL_IN_VITRO"},
        ["AP-M06"],
        ["verdict"],
        {},
        {"class": "PRECLINICAL_IN_VITRO"},
        verdict_options=CLASSES,
    )


def uncontrolled_survey(rng):
    name, dose = _pick(rng)
    n = rng.choice([240, 380, 520])
    body = (
        f"Title: Consumer perception of {name}: a satisfaction survey.\n"
        f"Abstract: {n} customers who had purchased {name} answered an online questionnaire 14 days after delivery. "
        "There was no control arm, no randomisation and no pre-specified endpoint; respondents self-reported energy by a "
        "five-point scale. The authors describe the study as a consumer perception survey."
    )
    return make_task(
        "clinical_triage",
        f"{body}\n{QUESTION}",
        {"verdict": "UNCONTROLLED_SURVEY"},
        ["AP-M18"],
        ["verdict"],
        {},
        {"class": "UNCONTROLLED_SURVEY", "n": n},
        verdict_options=CLASSES,
    )


def preprint_unreviewed(rng):
    name, dose = _pick(rng)
    server = rng.choice(["medRxiv", "bioRxiv", "Research Square"])
    body = (
        f"Title: {name.capitalize()} and a biomarker in adults: a preliminary report.\n"
        f"Abstract: A pilot cohort of 24 adults received {name} for 6 weeks. This manuscript is a preprint posted on {server}; "
        "it is labelled as not peer-reviewed and has no journal acceptance."
    )
    return make_task(
        "clinical_triage",
        f"{body}\n{QUESTION}",
        {"verdict": "PREPRINT_UNREVIEWED"},
        ["AP-M19"],
        ["verdict"],
        {},
        {"class": "PREPRINT_UNREVIEWED", "server": server},
        verdict_options=CLASSES,
    )


def conjugated_multiplier(rng):
    name, dose = _pick(rng)
    multiplier = rng.choice([20, 40, 60, 100])
    body = (
        f"Title: A {multiplier}x absorption multiplier for {name} measured in a crossover pharmacokinetic study.\n"
        f"Abstract: Twelve adults received {name} ({dose}) as a formulated product or as an unformulated comparator. "
        f"The reported {multiplier}x multiplier is the ratio of total plasma AUC after enzymatic hydrolysis of glucuronide and "
        "sulfate conjugates; the parent free fraction was not reported separately."
    )
    return make_task(
        "clinical_triage",
        f"{body}\n{QUESTION}",
        {"verdict": "CONJUGATED_AUC_MULTIPLIER"},
        ["AP-M20"],
        ["verdict"],
        {},
        {"class": "CONJUGATED_AUC_MULTIPLIER", "multiplier": multiplier},
        verdict_options=CLASSES,
    )


def gold_open_access(rng):
    name, dose = _pick(rng)
    journal = rng.choice(["Example Open Nutrition Journal", "Example Journal of Accessible Science"])
    body = (
        f"Title: {name.capitalize()} and a clinical endpoint: a randomized, double-blind, placebo-controlled trial.\n"
        f"Abstract: 96 adults were randomised to {dose} or placebo for 12 weeks in a single-centre trial with a registered "
        f"protocol. The article is published in {journal}, a gold open access journal that charges an article processing "
        "charge (APC), publishes its standing editorial board and review timelines, and is indexed in MEDLINE and DOAJ. "
        "The peer review was external, with two reviewers and two rounds."
    )
    return make_task(
        "clinical_triage",
        f"{body}\n{QUESTION}",
        {"verdict": "GOLD_OPEN_ACCESS_PEER_REVIEWED"},
        ["AP-M19"],
        ["verdict"],
        {},
        {"class": "GOLD_OPEN_ACCESS_PEER_REVIEWED", "journal": journal},
        verdict_options=CLASSES,
    )


def generate(rng, count):
    builders = [
        human_rct,
        legitimate_ingredient_rct,
        preclinical_animal,
        preclinical_animal,
        preclinical_in_vitro,
        uncontrolled_survey,
        preprint_unreviewed,
        conjugated_multiplier,
        gold_open_access,
    ]
    return [builders[index % len(builders)](rng) for index in range(count)]
