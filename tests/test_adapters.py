
import json

from nutra_forensics.adapters import inspect_ai_task, lm_eval_task
from nutra_forensics.adapters.lm_eval_task import utils as lm_utils
from nutra_forensics.verifier import verify


def test_inspect_ai_records_are_deterministic_and_verifiable():
    records = inspect_ai_task.build_records(n_per_family=3, seed=20261227)
    assert len(records) == 15
    again = inspect_ai_task.build_records(n_per_family=3, seed=20261227)
    assert records == again
    for record in records:
        assert record["task_type"]
        assert isinstance(record["target"], dict)
        canonical = "<verdict>" + json.dumps(record["target"]) + "</verdict>"
        assert verify(record["target"], canonical, record["tolerance"])["reward"] == 1.0


def test_inspect_ai_module_imports_without_inspect_ai_installed():
    assert hasattr(inspect_ai_task, "nfb_scorer")
    assert hasattr(inspect_ai_task, "build_records")


def test_lm_eval_utils_doc_to_text_and_target():
    doc = {"input": "question", "target": {"verdict": "COMPLIANT"}}
    assert lm_utils.doc_to_text(doc) == "question"
    assert lm_utils.doc_to_target(doc) == {"verdict": "COMPLIANT"}


def test_lm_eval_utils_compute_metric():
    doc = {"input": "q", "target": {"verdict": "COMPLIANT"}, "tolerance": {}}
    assert lm_utils.compute_metric(doc, '{"verdict": "COMPLIANT"}', verify) == 1.0
    assert lm_utils.compute_metric(doc, '{"verdict": "OTHER"}', verify) == 0.0


def test_lm_eval_yaml_exists_and_declares_the_task():
    from pathlib import Path

    path = Path(lm_eval_task.__file__).parent / "nfb.yaml"
    text = path.read_text(encoding="utf-8")
    assert "task: nutra_forensics" in text
    assert "nutra_forensics_v1.0.jsonl" in text
