#!/usr/bin/env python3
"""Text-only Unsloth SFT for Aether v4 on Qwen3.5-9B (16GB-friendly 4-bit).

Tuned for a 16GB GPU budget with QLoRA (e.g. AMD RX 9060 XT on Windows ROCm).
Disables Transformers' caching_allocator_warmup to avoid a contiguous ~7.86 GiB
spike that OOMs on 16GB cards. Default max_seq_length=2048 for VRAM headroom.

Example:
  py scripts/train_aether_v4.py
  py scripts/train_aether_v4.py --max-steps 20   # smoke test

Requires: unsloth, transformers v5+, trl, datasets, torch (ROCm or CUDA).
"""

from __future__ import annotations

import os

# Must be set before importing torch / unsloth (allocator + CE chunking).
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
os.environ.setdefault("UNSLOTH_CE_LOSS_N_CHUNKS", "8")
os.environ.setdefault("UNSLOTH_CE_LOSS_TARGET_GB", "1.5")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TRAIN = ROOT / "data" / "aether_v4_train.jsonl"
DEFAULT_EVAL = ROOT / "data" / "aether_v4_eval.jsonl"
DEFAULT_OUT = ROOT / "outputs" / "aether-qwen3.5-9b-v4"
DEFAULT_GGUF = ROOT / "exports" / "aether-qwen3.5-9b-v4-Q4_K_M.gguf"
DEFAULT_MODEL = "unsloth/Qwen3.5-9B"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fine-tune Aether v4 with Unsloth Qwen3.5-9B")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--train", type=Path, default=DEFAULT_TRAIN)
    p.add_argument("--eval", type=Path, default=DEFAULT_EVAL)
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUT)
    p.add_argument("--gguf-out", type=Path, default=DEFAULT_GGUF)
    p.add_argument("--max-seq-length", type=int, default=2048)
    p.add_argument("--num-train-epochs", type=float, default=2.0)
    p.add_argument("--learning-rate", type=float, default=1e-4)
    p.add_argument("--lora-r", type=int, default=32)
    p.add_argument("--lora-alpha", type=int, default=32)
    p.add_argument("--per-device-train-batch-size", type=int, default=1)
    p.add_argument("--gradient-accumulation-steps", type=int, default=8)
    p.add_argument("--warmup-ratio", type=float, default=0.03)
    p.add_argument("--logging-steps", type=int, default=10)
    p.add_argument("--save-steps", type=int, default=200)
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--max-steps", type=int, default=-1, help="-1 = full epochs")
    p.add_argument("--skip-gguf", action="store_true")
    p.add_argument("--load-in-4bit", action=argparse.BooleanOptionalAction, default=True)
    return p.parse_args()


def load_messages_dataset(path: Path):
    from datasets import Dataset

    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            messages = obj.get("messages")
            if not isinstance(messages, list) or not messages:
                continue
            rows.append(
                {
                    "messages": messages,
                    "chat_template_kwargs": obj.get(
                        "chat_template_kwargs", {"enable_thinking": False}
                    ),
                }
            )
    if not rows:
        raise SystemExit(f"no rows in {path}")
    return Dataset.from_list(rows)


def formatting_prompts_func(examples, tokenizer):
    texts: list[str] = []
    for messages, kwargs in zip(examples["messages"], examples["chat_template_kwargs"]):
        kw = dict(kwargs or {})
        kw.setdefault("enable_thinking", False)
        text = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=False,
            **kw,
        )
        texts.append(text)
    return {"text": texts}


def main() -> int:
    args = parse_args()
    if not args.train.exists():
        raise SystemExit(f"missing train set: {args.train} (run scripts/build_v4_dataset.py first)")

    # Unsloth must import before transformers/trl.
    from unsloth import FastVisionModel
    from unsloth.chat_templates import train_on_responses_only
    import torch
    from trl import SFTConfig, SFTTrainer

    # Avoid Transformers allocating a single contiguous ~7.86 GiB warmup block
    # (caching_allocator_warmup) that OOMs on 16GB RX 9060 XT / ROCm.
    import transformers.modeling_utils as modeling_utils

    modeling_utils.caching_allocator_warmup = lambda *args, **kwargs: None  # noqa: E731

    print(f"loading {args.model} (4bit={args.load_in_4bit}, max_seq={args.max_seq_length})")
    model, tokenizer = FastVisionModel.from_pretrained(
        model_name=args.model,
        max_seq_length=args.max_seq_length,
        load_in_4bit=args.load_in_4bit,
        full_finetuning=False,
    )

    model = FastVisionModel.get_peft_model(
        model,
        finetune_vision_layers=False,
        finetune_language_layers=True,
        finetune_attention_modules=True,
        finetune_mlp_modules=True,
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=0.0,
        bias="none",
        random_state=args.seed,
        use_gradient_checkpointing="unsloth",
        target_modules="all-linear",
    )

    train_ds = load_messages_dataset(args.train)
    eval_ds = load_messages_dataset(args.eval) if args.eval.exists() else None

    def _fmt(batch):
        return formatting_prompts_func(batch, tokenizer)

    train_ds = train_ds.map(_fmt, batched=True, remove_columns=train_ds.column_names)
    if eval_ds is not None:
        eval_ds = eval_ds.map(_fmt, batched=True, remove_columns=eval_ds.column_names)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    use_bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    sft_args = SFTConfig(
        output_dir=str(args.output_dir),
        per_device_train_batch_size=args.per_device_train_batch_size,
        gradient_accumulation_steps=args.gradient_accumulation_steps,
        warmup_ratio=args.warmup_ratio,
        num_train_epochs=args.num_train_epochs,
        max_steps=args.max_steps,
        learning_rate=args.learning_rate,
        logging_steps=args.logging_steps,
        save_steps=args.save_steps,
        save_total_limit=2,
        optim="adamw_8bit",
        weight_decay=0.01,
        lr_scheduler_type="cosine",
        seed=args.seed,
        bf16=use_bf16,
        fp16=not use_bf16,
        max_seq_length=args.max_seq_length,
        dataset_text_field="text",
        report_to="none",
        remove_unused_columns=False,
        eval_strategy="steps" if eval_ds is not None else "no",
        eval_steps=args.save_steps if eval_ds is not None else None,
    )

    FastVisionModel.for_training(model)
    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        args=sft_args,
    )
    trainer = train_on_responses_only(
        trainer,
        instruction_part="<|im_start|>user\n",
        response_part="<|im_start|>assistant\n",
    )

    print("starting training (loss on assistant replies only)")
    trainer.train()

    lora_dir = args.output_dir / "lora"
    merged_dir = args.output_dir / "merged_16bit"
    lora_dir.mkdir(parents=True, exist_ok=True)
    merged_dir.mkdir(parents=True, exist_ok=True)

    print(f"saving LoRA adapters -> {lora_dir}")
    model.save_pretrained(str(lora_dir))
    tokenizer.save_pretrained(str(lora_dir))

    print(f"saving merged 16-bit weights -> {merged_dir}")
    model.save_pretrained_merged(str(merged_dir), tokenizer, save_method="merged_16bit")

    if not args.skip_gguf:
        args.gguf_out.parent.mkdir(parents=True, exist_ok=True)
        gguf_dir = args.output_dir / "gguf"
        gguf_dir.mkdir(parents=True, exist_ok=True)
        print(f"exporting GGUF q4_k_m -> {gguf_dir}")
        model.save_pretrained_gguf(
            str(gguf_dir),
            tokenizer,
            quantization_method="q4_k_m",
        )
        # Prefer a deterministic export path.
        produced = sorted(gguf_dir.glob("*.gguf"))
        if not produced:
            raise SystemExit(f"no GGUF files written under {gguf_dir}")
        # Prefer Q4_K_M-named file if present.
        chosen = next((p for p in produced if "q4" in p.name.lower()), produced[0])
        if args.gguf_out.exists():
            args.gguf_out.unlink()
        shutil.copy2(chosen, args.gguf_out)
        print(f"copied {chosen.name} -> {args.gguf_out}")

    print("done")
    print(f"  lora:   {lora_dir}")
    print(f"  merged: {merged_dir}")
    print(f"  gguf:   {args.gguf_out if not args.skip_gguf else '(skipped)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
