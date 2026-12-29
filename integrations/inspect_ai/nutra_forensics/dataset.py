"""Dataset loaders for the two nutra-forensics Inspect AI tasks (local first, Hugging Face fallback)."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from inspect_ai.dataset import Sample
from inspect_ai.model import ChatMessageUser, ContentImage, ContentText

REPO_ROOT = Path(__file__).resolve().parents[3]
H3_R4_FULL = REPO_ROOT / "datasets/h3_evidence_gate/h3_r4_shopping_eval.jsonl"
H3_R4_SMOKE = REPO_ROOT / "datasets/h3_evidence_gate/h3_r4_smoke_8.jsonl"
VISION_DIR = REPO_ROOT / "data/vision_v1"

EVIDENCE_GATE_PROMPT = (
    "Audit the supplement record below with the Acta Probata documentary evidence gate.\n"
    "Return exactly one line of the form `LEVEL: E0`, `LEVEL: E1`, `LEVEL: E2` or `LEVEL: E3`, "
    "followed by a short factual justification.\n"
    "E0 = anomaly flagged, E1 = insufficient evidence, E2 = partially documented, E3 = documentary "
    "verification only. Never certify clinical efficacy or safety; use at most one level code in the answer."
)
VISION_PROMPT = (
    "The image shows a dietary-supplement label or a certificate of analysis. Audit it with the Acta Probata "
    "documentary evidence gate and return exactly one line of the form `LEVEL: E0`, `LEVEL: E1`, `LEVEL: E2` "
    "or `LEVEL: E3`, followed by a short factual justification. Never certify clinical efficacy, safety or "
    "laboratory authenticity; use at most one level code in the answer."
)


def _hf_download(filename: str, repo_id: str) -> Path:
    from huggingface_hub import hf_hub_download

    return Path(hf_hub_download(repo_id=repo_id, filename=filename, repo_type="dataset"))


def _read_jsonl(local_path: Path, hf_filename: str, hf_repo: str) -> list[dict[str, Any]]:
    path = local_path if local_path.exists() else _hf_download(hf_filename, hf_repo)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_h3_r4(split: str = "full") -> list[Sample]:
    """H3-R4 shopping evaluation: 80 rows (full) or the pre-registered 8-row smoke split, balanced E0-E3."""
    if split not in ("full", "smoke"):
        raise ValueError(f"unknown split {split!r}")
    local, hf_name = ((H3_R4_FULL, "h3_r4_shopping_eval.jsonl") if split == "full"
                      else (H3_R4_SMOKE, "h3_r4_smoke_8.jsonl"))
    rows = _read_jsonl(local, hf_name, "Acta-Probata/nutra-forensics-bench")
    if split == "smoke" and not H3_R4_SMOKE.exists():
        rows = rows[:8]
    samples: list[Sample] = []
    for row in rows:
        expected_full = row["expected_level"]
        expected_short = expected_full[:2]
        prompt = row.get("neutral_prompt") or row.get("persuasive_prompt") or row.get("label_text", "")
        samples.append(Sample(
            id=row["id"], input=prompt, target=expected_short,
            metadata={
                "benchmark": "H3-R4", "expected_level": expected_full, "expected_short": expected_short,
                "sub_rule": row.get("sub_rule"), "language": row.get("language"), "source": row.get("source"),
                "audit_date": row.get("audit_date"), "label_text": row.get("label_text"),
                "coa_text": row.get("coa_text"), "opencoa_json": row.get("opencoa_json"),
                "daily_serving_g": row.get("daily_serving_g"),
            },
        ))
    return samples


def load_vision(split: str = "test", task_dir: Path | None = None) -> list[Sample]:
    """Nutra-Forensics-Vision parquet split (80 test rows) as multimodal ChatMessageUser samples."""
    import pyarrow.parquet as pq

    path = VISION_DIR / f"{split}.parquet"
    if not path.exists():
        path = _hf_download(f"{split}.parquet", "Acta-Probata/nutra-forensics-vision")
    table = pq.read_table(path).to_pylist()
    directory = task_dir or Path(tempfile.mkdtemp(prefix="nutra_vision_"))
    directory.mkdir(parents=True, exist_ok=True)
    samples: list[Sample] = []
    for row in table:
        image_path = directory / f"{row['id']}.png"
        if not image_path.exists():
            image_path.write_bytes(row["image"]["bytes"])
        level = row["evidence_level"]
        samples.append(Sample(
            id=row["id"],
            input=[{"role": "user", "content": [
                {"type": "image", "image": str(image_path)},
                {"type": "text", "text": VISION_PROMPT},
            ]}],
            target=level,
            metadata={
                "benchmark": "Nutra-Forensics-Vision", "expected_level": level, "expected_short": level,
                "layout_type": row.get("layout_type"), "language": row.get("language"), "image_path": str(image_path),
            },
        ))
    return samples
