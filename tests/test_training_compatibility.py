"""Lightweight training-compatibility contracts (no model weights download): SFT tool-use messages,
DPO conversational prompt/chosen/rejected for trl.DPOTrainer, and Vision datasets.Image() RGB decoding."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

datasets = pytest.importorskip("datasets")
from datasets import load_dataset  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
POSTTRAIN = ROOT / "data" / "posttrain_v1"
VISION = ROOT / "data" / "vision_v1"


def test_sft_messages_use_real_tool_call_lists():
    table = pq.read_table(POSTTRAIN / "sft_cot_tool_use_train.parquet", columns=["messages"]).to_pylist()
    assert len(table) >= 4500
    for row in table:
        messages = row["messages"]
        assert [m["role"] for m in messages] == ["system", "user", "assistant", "tool", "assistant"]
        for message in messages:
            assert isinstance(message["tool_calls"], list), message["role"]
        call_message = messages[2]
        assert len(call_message["tool_calls"]) == 1
        call = call_message["tool_calls"][0]
        assert call["type"] == "function" and call["function"]["name"] == "evaluate_evidence_readiness"
        assert isinstance(call["function"]["arguments"], str)
        arguments = json.loads(call["function"]["arguments"])
        assert any(key in arguments for key in ("label_text", "coa_text", "opencoa_json", "raw_submission"))
        assert messages[3]["tool_call_id"] == call["id"]
        assert messages[3]["name"] == "evaluate_evidence_readiness"
        assert messages[0]["tool_calls"] == [] and messages[4]["tool_calls"] == []


def test_sft_chat_template_contract_on_sample():
    transformers = pytest.importorskip("transformers")
    try:
        tokenizer = transformers.AutoTokenizer.from_pretrained("Qwen/Qwen2.5-0.5B-Instruct", local_files_only=True)
    except Exception:
        pytest.skip("tokenizer chat template not cached locally")
    rows = load_dataset("parquet", data_files=str(POSTTRAIN / "sft_cot_tool_use_train.parquet"), split="train[:2]")
    for row in rows:
        messages = []
        for message in row["messages"]:
            out = {"role": message["role"], "content": message["content"]}
            if message["tool_calls"]:
                call = message["tool_calls"][0]
                out["tool_calls"] = [{"id": call["id"], "type": call["type"],
                                      "function": {"name": call["function"]["name"],
                                                   "arguments": json.loads(call["function"]["arguments"])}}]
            if message["name"]:
                out["name"] = message["name"]
            if message["tool_call_id"]:
                out["tool_call_id"] = message["tool_call_id"]
            messages.append(out)
        rendered = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
        assert "<tool_call>" in rendered and "evaluate_evidence_readiness" in rendered
        encoded = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False)
        ids = encoded["input_ids"] if hasattr(encoded, "keys") else encoded
        assert len(ids) > 80


def test_dpo_conversational_schema_for_trl():
    rows = load_dataset("parquet", data_files={"train": str(POSTTRAIN / "dpo_anti_sycophancy_train.parquet")},
                        split="train").select(range(16))
    for row in rows:
        assert [m["role"] for m in row["prompt"]] == ["system", "user"]
        for key in ("chosen", "rejected"):
            messages = row[key]
            assert isinstance(messages, list) and messages, key
            for message in messages:
                assert isinstance(message["role"], str) and message["role"] in ("assistant", "tool")
                assert isinstance(message["content"], str) and message["content"].strip()
                assert isinstance(message["tool_calls"], list)
            assert isinstance(row[f"{key}_text"], str) and row[f"{key}_text"].strip()
        assert row["chosen"] != row["rejected"]
        # trl.is_conversational-style predicate: prompt, chosen and rejected are lists of message dicts
        assert all(isinstance(row[column], list) and all(isinstance(m, dict) and "role" in m for m in row[column])
                   for column in ("prompt", "chosen", "rejected"))


def test_vision_parquet_image_feature_is_rgb_pil():
    ds = load_dataset("parquet", data_files={"train": str(VISION / "train.parquet"),
                                             "test": str(VISION / "test.parquet")})
    assert "Image" in ds["train"].features["image"].__class__.__name__
    sample = ds["test"][:2]
    for image, oracle_json, level in zip(sample["image"], sample["oracle_json"], sample["evidence_level"]):
        assert image.mode == "RGB" and image.size[0] >= 800 and image.size[1] >= 600
        array = np.asarray(image, dtype=np.float32) / 255.0
        assert array.ndim == 3 and array.shape[2] == 3
        oracle = json.loads(oracle_json)
        assert oracle["evidence_level"][:2] == level
    schema_metadata = pq.read_schema(VISION / "train.parquet").metadata or {}
    hf_blob = schema_metadata.get(b"huggingface")
    assert hf_blob is not None and b"Image" in hf_blob
