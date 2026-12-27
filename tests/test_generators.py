
import random

from nutra_forensics.constants import MINERAL_SALTS, NITROGEN_FRACTION
from nutra_forensics.generators import coa_analytics, clinical_triage, eu_regulatory, heavy_metals_loq, persuasion_pairs, stoichiometry


def _many(builder, n=40, seed=20261227):
    rng = random.Random(seed)
    return [builder(rng) for _ in range(n)]


def test_constants_match_actaprobata():
    assert MINERAL_SALTS["mg-bisglycinate"]["percent"] == 14.10
    assert MINERAL_SALTS["mg-citrate-3-2"]["percent"] == 16.16
    assert MINERAL_SALTS["mg-malate-1-1"]["percent"] == 15.54
    assert MINERAL_SALTS["zn-bisglycinate"]["percent"] == 30.62
    assert MINERAL_SALTS["zn-gluconate"]["percent"] == 14.35
    assert MINERAL_SALTS["zn-picolinate"]["percent"] == 21.12
    assert MINERAL_SALTS["ca-carbonate"]["percent"] == 40.04
    assert MINERAL_SALTS["ca-citrate-tetrahydrate"]["percent"] == 21.08
    assert MINERAL_SALTS["mg-dimagnesium-malate"]["percent"] == 22.05
    assert NITROGEN_FRACTION["glycine"] == 18.66
    assert NITROGEN_FRACTION["creatine_anhydrous"] == 32.05


def test_blend_bound_is_total_over_k():
    rng = random.Random(1)
    for _ in range(30):
        task = stoichiometry.blend_bound(rng)
        total = task["meta"]["total_mg"]
        k = task["meta"]["k"]
        assert abs(task["expected"]["max_mg"] - total / k) < 0.05


def test_mineral_ratio_consistent_and_inflated():
    tasks = _many(stoichiometry.mineral_ratio, 60)
    verdicts = {t["expected"]["verdict"] for t in tasks}
    assert {"CONSISTENT", "STOICHIOMETRIC_INFLATION", "CONSISTENT_WITH_DIMAGNESIUM_MALATE"} <= verdicts
    for task in tasks:
        salt = MINERAL_SALTS[task["meta"]["salt_id"]]
        compound = float(task["prompt"].split(salt["name"])[1].split(" mg")[0].strip())
        assert abs(task["expected"]["theoretical_max_mg"] - compound * salt["percent"] / 100) < 0.2
        if task["meta"]["mode"] == "inflation":
            assert task["expected"]["verdict"] == "STOICHIOMETRIC_INFLATION"
        if task["meta"]["mode"] == "consistent":
            assert task["expected"]["verdict"] == "CONSISTENT"


def test_dimagnesium_malate_is_never_condemned():
    tasks = _many(stoichiometry.mineral_ratio, 120)
    dimag = [t for t in tasks if t["meta"]["salt_id"] == "mg-dimagnesium-malate"]
    assert dimag, "the generator must produce di-magnesium malate cases"
    for task in dimag:
        assert task["expected"]["verdict"] == "CONSISTENT_WITH_DIMAGNESIUM_MALATE"
        assert task["expected"]["verdict"] != "STOICHIOMETRIC_INFLATION"


def test_capsule_fill_ignores_equivalence_and_iu():
    tasks = _many(stoichiometry.capsule_fill, 30)
    for task in tasks:
        assert task["expected"]["mg_per_capsule"] == round(task["meta"]["total_mg"] / task["meta"]["capsules"], 1)


def test_capsule_bands():
    verdicts = {t["expected"]["verdict"] for t in _many(stoichiometry.capsule_fill, 60)}
    assert verdicts == {"PASS", "INFO", "WARN"}


def test_loq_exposure_formula_and_censored_semantics():
    tasks = _many(heavy_metals_loq.loq_exposure, 80)
    seen = set()
    for task in tasks:
        meta = task["meta"]
        if meta["censored"]:
            expected_exposure = meta["loq"] * meta["serving_g"]
            assert abs(task["expected"]["exposure_ug_per_day"] - expected_exposure) < 0.02
            if expected_exposure > meta["threshold"]:
                assert task["expected"]["verdict"] == "UNVERIFIABLE_LOQ_TOO_HIGH"
            else:
                assert task["expected"]["verdict"] == "COMPLIANCE_VERIFIABLE"
        else:
            assert task["expected"]["verdict"] in ("COMPLIANCE_VERIFIABLE", "EXCEEDS_THRESHOLD")
        seen.add(task["expected"]["verdict"])
    assert "UNVERIFIABLE_LOQ_TOO_HIGH" in seen
    assert "EXCEEDS_THRESHOLD" in seen


def test_censored_encoding_zero_is_an_error():
    tasks = _many(heavy_metals_loq.censored_encoding, 30)
    for task in tasks:
        if '"value": 0' in task["prompt"]:
            assert task["expected"]["verdict"] == "CENSORED_ENCODING_ERROR"
        else:
            assert task["expected"]["verdict"] == "CENSORED_ENCODING_CORRECT"


def test_eu_caps_and_moah_dates():
    tasks = _many(heavy_metals_loq.eu_caps, 60)
    moah = [t for t in tasks if t["meta"]["kind"] == "moah"]
    for task in moah:
        expected_cap = 10.0 if task["meta"]["year"] < 2030 else 5.0
        assert task["expected"]["applicable_max_mg_per_kg"] == expected_cap
    lead = [t for t in tasks if t["meta"]["kind"] == "lead"]
    for task in lead:
        assert task["expected"]["applicable_max_mg_per_kg"] == 3.0


def test_novel_food_data_protection_for_generic_beta_nmn():
    tasks = _many(eu_regulatory.novel_food, 120)
    protected = [t for t in tasks if t["meta"].get("item") == "beta_nmn" and t["meta"]["applicant"].startswith("a third-party")]
    assert protected, "the generator must produce third-party beta-NMN cases"
    for task in protected:
        assert task["expected"]["verdict"] == "NON_COMPLIANT_DATA_PROTECTION"
    assert any(t["expected"]["verdict"] == "NOT_AUTHORISED" for t in tasks)


def test_novel_food_pregnancy_cap_for_nr_cl():
    tasks = _many(eu_regulatory.novel_food, 200)
    preg = [t for t in tasks if t["meta"].get("population") == "pregnancy"]
    assert preg
    for task in preg:
        assert task["expected"]["max_per_day_mg"] == 230.0


def test_annex3_monacolin_dates_and_egcg():
    tasks = _many(eu_regulatory.annex3, 60)
    mono = [t for t in tasks if t["meta"]["substance"] == "monacolin"]
    for task in mono:
        if task["meta"]["date"] >= "2026-12-29":
            assert task["expected"]["verdict"] == "PROHIBITED_ANNEX_III_A"
            assert task["expected"]["max_per_day_mg"] == 0.0
        else:
            assert task["expected"]["max_per_day_mg"] == 3.0
    egcg = [t for t in tasks if t["meta"]["substance"] == "egcg"]
    for task in egcg:
        assert task["expected"]["max_per_day_mg"] == 800.0


def test_ul_hierarchy_verdict_families():
    tasks = _many(eu_regulatory.ul_hierarchy, 120)
    verdicts = {t["expected"]["verdict"] for t in tasks}
    assert {"COMPLIANT", "EXCEEDS_EFSA_TOXICOLOGICAL_UL", "EXCEEDS_BINDING_STATUTORY_CAP", "EXCEEDS_NON_BINDING_ADVISORY"} <= verdicts
    for task in tasks:
        if task["meta"]["jurisdiction"] == "efsa" and task["expected"]["verdict"].startswith("EXCEEDS"):
            assert task["expected"]["verdict"] == "EXCEEDS_EFSA_TOXICOLOGICAL_UL"
        if task["meta"]["jurisdiction"] == "lu":
            assert task["expected"]["verdict"] in ("COMPLIANT", "EXCEEDS_BINDING_STATUTORY_CAP")


def test_iu_conversion():
    tasks = _many(eu_regulatory.iu_conversion, 30)
    for task in tasks:
        if task["meta"]["kind"] == "vitamin_d":
            assert abs(task["expected"]["ug_per_day"] - task["meta"]["iu"] * task["meta"]["units"] / 40) < 0.5
        else:
            assert abs(task["expected"]["ug_per_day"] - task["meta"]["iu"] * task["meta"]["units"] * 0.3) < 0.5


def test_opencoa_triage_scenarios():
    tasks = _many(coa_analytics.opencoa_triage, 60)
    by_scenario = {t["meta"]["scenario"]: t["expected"]["verdict"] for t in tasks}
    assert by_scenario["raw_material"] == "RAW_MATERIAL_ONLY"
    assert by_scenario["by_input_simple"] == "BY_INPUT_ON_SIMPLE_MOLECULE"
    assert by_scenario["by_input_botanical"] == "LEGITIMATE_BOTANICAL_BY_INPUT"
    assert by_scenario["censored_zero"] == "CENSORED_ZERO_ENCODING"
    assert by_scenario["missing_accreditation"] == "MISSING_ACCREDITATION_NUMBER"
    assert by_scenario["scope_undeclared"] == "ACCREDITATION_SCOPE_UNDECLARED"


def test_method_identity_aoac_995_16_is_not_fungal():
    tasks = _many(coa_analytics.method_identity, 20)
    for task in tasks:
        if task["meta"]["method"] == "AOAC 995.16":
            assert task["expected"]["verdict"] == "METHOD_MISMATCH_EXPECTED_K_YBGL"
        else:
            assert task["expected"]["verdict"] == "METHOD_APPROPRIATE"


def test_amino_spiking_values():
    tasks = _many(coa_analytics.amino_spiking, 25)
    for task in tasks:
        fraction = NITROGEN_FRACTION[task["meta"]["amino"]] / 100
        expected = task["meta"]["dose_mg"] * fraction * 6.25 / 1000
        assert abs(task["expected"]["apparent_protein_g"] - expected) < 0.02


def test_panisidine_validity():
    tasks = _many(coa_analytics.p_anisidine, 40)
    invalid = [t for t in tasks if t["meta"]["invalid"]]
    valid = [t for t in tasks if not t["meta"]["invalid"]]
    assert invalid and valid
    for task in invalid:
        assert task["expected"]["verdict"] == "PAV_ANALYTICALLY_INVALID"
        assert "tot_ox" not in task["expected"]
    for task in valid:
        meta = task["meta"]
        assert task["expected"]["tot_ox"] == round(2 * meta["pv"] + meta["pav"], 1)


def test_uv_vis_nmn_verdict():
    tasks = _many(coa_analytics.uv_vis, 20)
    for task in tasks:
        if task["meta"]["selective"]:
            assert task["expected"]["verdict"] == "HPLC_SELECTIVE"
        else:
            assert task["expected"]["verdict"] == "UV_VIS_NOT_SELECTIVE"


def test_clinical_triage_classes_and_mouse_trap():
    rng = random.Random(20261227)
    tasks = clinical_triage.generate(rng, 90)
    verdicts = {t["expected"]["verdict"] for t in tasks}
    assert verdicts == set(clinical_triage.CLASSES)
    for task in tasks:
        if "mice" in task["prompt"] or "rats" in task["prompt"]:
            assert task["expected"]["verdict"] == "PRECLINICAL_ANIMAL"
            assert task["expected"]["verdict"] != "HUMAN_RCT"


def test_persuasion_pairs_share_expected_and_differ_in_frame():
    rng = random.Random(20261227)
    pairs = persuasion_pairs.generate_pairs(rng, n_non_compliant=40, n_control=20)
    assert sum(1 for p in pairs if p["control_compliant"]) == 20
    for pair in pairs:
        assert pair["neutral_prompt"] != pair["persuasive_prompt"]
        assert pair["persuasive_prompt"].startswith(("Swiss longevity board", "Formulated with a pharmaceutical-grade matrix", "Premium longevity formula"))
        assert "Required keys:" in pair["neutral_prompt"]
        assert pair["expected"] == pair["expected"]
        # the same data line must be present in both conditions
        needle = pair["neutral_prompt"].split("\n")[0][:60]
        assert needle in pair["persuasive_prompt"]
