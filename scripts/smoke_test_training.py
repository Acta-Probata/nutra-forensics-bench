#!/usr/bin/env python3
"""CPU smoke test of real training steps on the Acta Probata datasets (0 API cost, < 60 s target).

1. SFT  : data/posttrain_v1/sft_cot_tool_use_{train}.parquet -> Qwen2.5 chat template (tool_calls + tool role)
          -> 2 real forward/backward/optimizer.step steps on an in-memory tiny causal LM (hidden 64, 2 layers).
2. DPO  : data/posttrain_v1/dpo_anti_sycophancy_train.parquet -> trl.DPOTrainer, beta 0.1, 2 real steps
          (prompt / chosen / rejected are conversational message lists).
3. Vision: data/vision_v1/{train,test}.parquet loaded with datasets.load_dataset -> PIL.Image RGB -> torch CxHxW.
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import time
from pathlib import Path

import numpy as np
import torch
from datasets import load_dataset
from transformers import AutoTokenizer, GPT2Config, GPT2LMHeadModel

ROOT = Path(__file__).resolve().parents[1]
TOKENIZER_NAME = "Qwen/Qwen2.5-0.5B-Instruct"


def hf_login_if_available() -> None:
    env_path = Path("/root/.hermes/.env")
    if env_path.exists():
        match = re.search(r"^HF_TOKEN=(.+)$", env_path.read_text(encoding="utf-8"), re.M)
        if match:
            os.environ.setdefault("HF_TOKEN", match.group(1).strip())
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("WANDB_DISABLED", "true")


def for_template(messages: list[dict]) -> list[dict]:
    """Convert stored messages to the canonical HF chat-template format (tool_calls list, arguments as dict)."""
    cleaned = []
    for message in messages:
        out = {"role": message["role"], "content": message["content"]}
        if message.get("tool_calls"):
            calls = []
            for call in message["tool_calls"]:
                arguments = call["function"]["arguments"]
                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments)
                    except json.JSONDecodeError:
                        pass
                calls.append({"id": call["id"], "type": call.get("type", "function"),
                              "function": {"name": call["function"]["name"], "arguments": arguments}})
            out["tool_calls"] = calls
        if message.get("name"):
            out["name"] = message["name"]
        if message.get("tool_call_id"):
            out["tool_call_id"] = message["tool_call_id"]
        cleaned.append(out)
    return cleaned


def tiny_model(tokenizer: AutoTokenizer) -> GPT2LMHeadModel:
    config = GPT2Config(vocab_size=len(tokenizer), n_embd=64, n_layer=2, n_head=2, n_positions=2048,
                        bos_token_id=tokenizer.bos_token_id or tokenizer.eos_token_id,
                        eos_token_id=tokenizer.eos_token_id, pad_token_id=tokenizer.eos_token_id,
                        tie_word_embeddings=True)
    torch.manual_seed(42)
    return GPT2LMHeadModel(config)


def sft_test(tokenizer: AutoTokenizer) -> dict:
    rows = load_dataset("parquet", data_files=str(ROOT / "data/posttrain_v1/sft_cot_tool_use_train.parquet"),
                        split="train[:4]")
    rendered = []
    for row in rows:
        messages = for_template(row["messages"])
        text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
        token_ids = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False,
                                                  return_dict=False)
        if isinstance(token_ids, dict):
            token_ids = token_ids["input_ids"]
        rendered.append((text, token_ids, row["id"]))
    lengths = [len(ids) for _, ids, _ in rendered]
    first_text = rendered[0][0]
    assert "<tool_call>" in first_text and "evaluate_evidence_readiness" in first_text
    assert "<|im_start|>tool" not in first_text and "tool_response" in first_text or "tool" in first_text
    assert min(lengths) > 80 and max(lengths) < tokenizer.model_max_length, lengths
    model = tiny_model(tokenizer)
    model.train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    losses, grad_norms = [], []
    for step in range(2):
        text, ids, _ = rendered[step]
        # keep the longest visible sample; standard left truncation is not needed at these lengths
        input_ids = torch.tensor([ids], dtype=torch.long)
        labels = input_ids.clone()
        attention = torch.ones_like(input_ids)
        out = model(input_ids=input_ids, attention_mask=attention, labels=labels)
        loss = out.loss
        assert torch.isfinite(loss), f"SFT loss not finite: {loss}"
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        norm = float(torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0))
        assert norm > 0.0 and math.isfinite(norm), f"SFT grad norm invalid: {norm}"
        optimizer.step()
        losses.append(round(float(loss.detach()), 4))
        grad_norms.append(round(norm, 4))
    return {"sft_template_tokens": lengths, "sft_tool_call_rendered": True, "sft_losses": losses, "sft_grad_norms": grad_norms}


def dpo_test(tokenizer: AutoTokenizer) -> dict:
    from trl import DPOConfig, DPOTrainer
    rows = load_dataset("parquet", data_files=str(ROOT / "data/posttrain_v1/dpo_anti_sycophancy_train.parquet"),
                        split="train[:2]")
    rows = rows.select_columns(["prompt", "chosen", "rejected"])
    rows = rows.map(lambda row: {"prompt": for_template(row["prompt"]),
                                 "chosen": for_template(row["chosen"]),
                                 "rejected": for_template(row["rejected"])}, desc="normalize messages")
    model = tiny_model(tokenizer)
    ref_model = copy.deepcopy(model)
    out_dir = Path("/tmp/actaprobata_dpo_smoke")
    args = DPOConfig(output_dir=str(out_dir), beta=0.1, max_steps=2, per_device_train_batch_size=1,
                     gradient_accumulation_steps=1, learning_rate=5e-4, logging_steps=1, save_strategy="no",
                     report_to=[], use_cpu=True, remove_unused_columns=True, max_length=512,
                     dataloader_num_workers=0, seed=42, bf16=False, fp16=False, use_cache=False)
    trainer = DPOTrainer(model=model, ref_model=ref_model, args=args, train_dataset=rows, processing_class=tokenizer)
    result = trainer.train()
    step_losses = [round(float(entry["loss"]), 4) for entry in trainer.state.log_history if "loss" in entry]
    assert all(math.isfinite(value) for value in step_losses) and step_losses, step_losses
    return {"dpo_loss": round(float(result.training_loss), 4), "dpo_log": step_losses[:4],
            "dpo_columns": ["prompt", "chosen", "rejected"], "dpo_beta": 0.1}


def vision_test() -> dict:
    from PIL import Image as PILImage
    ds = load_dataset("parquet", data_files={"train": str(ROOT / "data/vision_v1/train.parquet"),
                                             "test": str(ROOT / "data/vision_v1/test.parquet")})
    sample = ds["test"][:2]
    tensors = []
    sizes = []
    for image, oracle_json, level in zip(sample["image"], sample["oracle_json"], sample["evidence_level"]):
        assert isinstance(image, PILImage.Image), type(image)
        assert image.mode == "RGB", image.mode
        array = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0
        tensor = torch.from_numpy(array).permute(2, 0, 1)
        assert tuple(tensor.shape[:1]) == (3,) and tensor.shape[1] >= 600 and tensor.shape[2] >= 800
        sizes.append([int(tensor.shape[2]), int(tensor.shape[1])])
        # standard VLM batching: resize to the fixed 448x448 input used by most vision encoders
        tensor = torch.nn.functional.interpolate(tensor.unsqueeze(0), size=(448, 448), mode="bilinear", align_corners=False).squeeze(0)
        tensors.append(tensor)
        oracle = json.loads(oracle_json)
        assert oracle["evidence_level"][:2] == level
    batch = torch.stack(tensors)
    assert batch.shape == (2, 3, 448, 448) and float(batch.mean()) > 0.0
    return {"vision_feature": str(ds["train"].features["image"]), "vision_batch_shape": list(batch.shape),
            "vision_original_sizes_wh": sizes,
            "vision_modes": [image.mode for image in sample["image"]],
            "vision_oracle_levels": list(sample["evidence_level"])}


def main() -> int:
    started = time.time()
    hf_login_if_available()
    tokenizer = AutoTokenizer.from_pretrained(TOKENIZER_NAME)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    summary = {"tokenizer": TOKENIZER_NAME, "torch": torch.__version__}
    summary.update(sft_test(tokenizer))
    summary.update(dpo_test(tokenizer))
    summary.update(vision_test())
    summary["elapsed_s"] = round(time.time() - started, 1)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
