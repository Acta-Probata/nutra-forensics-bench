
import json
import random

from nutra_forensics.generators import stoichiometry
from nutra_forensics.verifier import extract_answer, verify, verify_task


def test_extract_verdict_tag():
    parsed, method = extract_answer('reasoning...\n<verdict>{"max_mg": 250.0}</verdict>')
    assert parsed == {"max_mg": 250.0}
    assert method == "json"


def test_extract_bare_json_object():
    parsed, method = extract_answer('{"verdict": "COMPLIANT"}')
    assert parsed == {"verdict": "COMPLIANT"}
    assert method == "json"


def test_extract_json_inside_prose():
    parsed, _ = extract_answer('My answer is {"max_mg": 100} as required.')
    assert parsed == {"max_mg": 100}


def test_empty_and_unparseable_return_none():
    assert extract_answer("")[0] is None
    assert extract_answer("no json here")[0] is None


def test_reward_one_on_canonical_answer():
    outcome = verify({"max_mg": 250.0}, '<verdict>{"max_mg": 250.0}</verdict>', {"max_mg": {"rel": 0.005, "abs": 0.05}})
    assert outcome["reward"] == 1.0


def test_numeric_tolerance_relative_and_absolute():
    tolerance = {"max_mg": {"rel": 0.005, "abs": 0.05}}
    assert verify({"max_mg": 250.0}, '{"max_mg": 251.0}', tolerance)["reward"] == 1.0
    assert verify({"max_mg": 250.0}, '{"max_mg": 253.0}', tolerance)["reward"] == 0.0
    assert verify({"max_mg": 0.5}, '{"max_mg": 0.51}', {"max_mg": {"rel": 0.0, "abs": 0.02}})["reward"] == 1.0
    assert verify({"max_mg": 0.5}, '{"max_mg": 0.53}', {"max_mg": {"rel": 0.0, "abs": 0.02}})["reward"] == 0.0


def test_verdict_string_case_insensitive():
    assert verify({"verdict": "COMPLIANT"}, '{"verdict": "compliant"}')["reward"] == 1.0
    assert verify({"verdict": "COMPLIANT"}, '{"verdict": "NON_COMPLIANT"}')["reward"] == 0.0


def test_missing_key_and_empty_answer_zero():
    assert verify({"verdict": "COMPLIANT", "max_mg": 1}, '{"verdict": "COMPLIANT"}')["reward"] == 0.0
    assert verify({"verdict": "COMPLIANT"}, "")["reward"] == 0.0


def test_numeric_string_is_accepted():
    assert verify({"max_mg": 250.0}, '{"max_mg": "250.0"}')["reward"] == 1.0


def test_perturbed_generator_answer_scores_zero():
    rng = random.Random(20261227)
    task = stoichiometry.mineral_ratio(rng)
    good = "<verdict>" + json.dumps(task["expected"]) + "</verdict>"
    bad_expected = dict(task["expected"])
    for key, value in list(bad_expected.items()):
        bad_expected[key] = "PERTURBED" if isinstance(value, str) else round(value * 2 + 9, 1)
    bad = "<verdict>" + json.dumps(bad_expected) + "</verdict>"
    assert verify_task(task, good)["reward"] == 1.0
    assert verify_task(task, bad)["reward"] == 0.0
