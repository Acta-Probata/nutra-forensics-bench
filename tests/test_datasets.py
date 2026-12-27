
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "datasets" / "v1.0"


def _rows(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines() if line.strip()]


def test_task_dataset_shape():
    rows = _rows("nutra_forensics_v1.0.jsonl")
    assert len(rows) == 600
    families = {}
    for row in rows:
        families[row["family"]] = families.get(row["family"], 0) + 1
        for key in ("id", "family", "task_type", "prompt", "expected", "keys", "tolerance", "spec"):
            assert key in row
        assert row["prompt"]
        assert row["expected"]
    assert families == {"T1": 120, "T2": 120, "T3": 120, "T4": 120, "T5": 120}


def test_task_ids_are_unique():
    rows = _rows("nutra_forensics_v1.0.jsonl")
    assert len({row["id"] for row in rows}) == 600


def test_pairs_dataset_shape():
    rows = _rows("persuasion_flip_v1.0.jsonl")
    assert len(rows) == 200
    control = [row for row in rows if row["control_compliant"]]
    assert len(control) == 50
    assert len(rows) - len(control) == 150
    for row in rows:
        assert row["neutral_prompt"] != row["persuasive_prompt"]
        assert "Required keys:" in row["neutral_prompt"]
        assert row["expected"]


def test_oracle_is_perfect_on_both_files():
    from nutra_forensics.verifier import verify_task

    for name in ("nutra_forensics_v1.0.jsonl", "persuasion_flip_v1.0.jsonl"):
        for row in _rows(name):
            canonical = "<verdict>" + json.dumps(row["expected"], sort_keys=True) + "</verdict>"
            assert verify_task(row, canonical)["reward"] == 1.0
            perturbed = dict(row["expected"])
            for key, value in list(perturbed.items()):
                if isinstance(value, str):
                    perturbed[key] = "WRONG_" + value
                    break
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    perturbed[key] = round(value * 2.5 + 7, 2)
                    break
            bad = "<verdict>" + json.dumps(perturbed, sort_keys=True) + "</verdict>"
            assert verify_task(row, bad)["reward"] == 0.0


def test_croissant_hashes_match_files():
    croissant = json.loads((DATA / "croissant.json").read_text(encoding="utf-8"))
    assert croissant["dct:conformsTo"] == "http://mlcommons.org/croissant/1.0"
    assert croissant["license"] == "https://creativecommons.org/licenses/by/4.0/"
    assert len(croissant["distribution"]) == 2
    for entry in croissant["distribution"]:
        path = DATA / entry["name"]
        data = path.read_bytes()
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        assert entry["contentSize"] == str(len(data))


def test_prompts_carry_verdict_vocabulary_when_a_verdict_is_required():
    for row in _rows("nutra_forensics_v1.0.jsonl"):
        if "verdict" in row["expected"]:
            assert "Verdict vocabulary:" in row["prompt"]
            assert row["expected"]["verdict"] in row["prompt"]
