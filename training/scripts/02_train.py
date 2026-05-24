"""Fine-tuning QLoRA del modelo Brain.

Carga el modelo base en 4-bit (bitsandbytes), inyecta adaptadores LoRA en las
proyecciones lineales y entrena solo esos adaptadores. Esto reduce el uso de
VRAM ~5x vs full fine-tuning.

Usa SFTTrainer de TRL con el formato 'messages' (chat template).

Salida: `output/brain-lora/` con el adapter LoRA, tokenizer y metadata.
"""
from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))

# Reduce ruido HF
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "warning")


def _device_summary() -> tuple[str, str]:
    """Devuelve (device, dtype_recomendado)."""
    if torch.cuda.is_available():
        name = torch.cuda.get_device_name(0)
        vram = torch.cuda.get_device_properties(0).total_memory // (1024 ** 3)
        print(f"   GPU: {name} ({vram} GB VRAM)")
        # bf16 si Ampere+ (RTX 30/40, A100, H100)
        cap = torch.cuda.get_device_capability(0)
        dtype = "bfloat16" if cap[0] >= 8 else "float16"
        return "cuda", dtype
    if platform.system() == "Darwin" and getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        print(f"   Apple Silicon — MPS")
        return "mps", "float16"
    print(f"   ⚠ CPU only — el entrenamiento tardará horas")
    return "cpu", "float32"


def main():
    print("[TRAIN] Preparando entrenamiento...")
    device, dtype_str = _device_summary()
    use_4bit = device == "cuda"   # bitsandbytes solo en CUDA

    # Importamos perezosamente para que el setup pueda fallar antes
    from datasets import load_dataset
    from peft import LoraConfig, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        TrainingArguments,
    )
    from trl import SFTConfig, SFTTrainer

    base_model = CONFIG["base_model"]
    print(f"[TRAIN] Modelo base: {base_model}")
    print(f"[TRAIN] Dtype: {dtype_str}  ·  4-bit: {use_4bit}")

    # --- Cargar tokenizer ---
    tokenizer = AutoTokenizer.from_pretrained(base_model, use_fast=True, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    # --- Cargar modelo en 4-bit (QLoRA) ---
    bnb_config = None
    if use_4bit:
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16 if dtype_str == "bfloat16" else torch.float16,
        )

    print("[TRAIN] Descargando modelo base desde Hugging Face (primera vez)...")
    print("        ↓ Esto descarga ~6 GB. Verás progreso de tqdm aquí abajo.")
    print("        ↓ Tarda 3-15 minutos según tu conexión. NO cierres la ventana.")
    print("        ↓ La descarga queda cacheada — solo pasa una vez.")
    print()
    model_kwargs = {
        "trust_remote_code": True,
    }
    if use_4bit:
        model_kwargs["quantization_config"] = bnb_config
        model_kwargs["device_map"] = "auto"
    else:
        model_kwargs["torch_dtype"] = getattr(torch, dtype_str)
        if device == "mps":
            model_kwargs["device_map"] = "mps"
        else:
            model_kwargs["device_map"] = device

    model = AutoModelForCausalLM.from_pretrained(base_model, **model_kwargs)
    model.config.use_cache = False
    model.config.pretraining_tp = 1

    if use_4bit:
        model = prepare_model_for_kbit_training(model)

    # --- Config LoRA ---
    peft_config = LoraConfig(
        r=CONFIG["lora_r"],
        lora_alpha=CONFIG["lora_alpha"],
        lora_dropout=CONFIG["lora_dropout"],
        target_modules=CONFIG["lora_target_modules"],
        bias="none",
        task_type="CAUSAL_LM",
    )

    # --- Dataset ---
    print("[TRAIN] Cargando dataset...")
    data_files = {
        "train": str(ROOT / "data" / "train.jsonl"),
        "eval": str(ROOT / "data" / "eval.jsonl"),
    }
    ds = load_dataset("json", data_files=data_files)
    print(f"   train: {len(ds['train'])}  ·  eval: {len(ds['eval'])}")

    # --- Training args ---
    out_dir = ROOT / "output" / "checkpoints"
    out_dir.mkdir(parents=True, exist_ok=True)

    sft_config = SFTConfig(
        output_dir=str(out_dir),
        num_train_epochs=CONFIG["epochs"],
        per_device_train_batch_size=CONFIG["batch_size"],
        per_device_eval_batch_size=CONFIG["batch_size"],
        gradient_accumulation_steps=CONFIG["gradient_accumulation_steps"],
        learning_rate=CONFIG["learning_rate"],
        warmup_ratio=CONFIG["warmup_ratio"],
        weight_decay=CONFIG["weight_decay"],
        lr_scheduler_type=CONFIG["lr_scheduler_type"],
        logging_steps=CONFIG["logging_steps"],
        save_steps=CONFIG["save_steps"],
        eval_strategy="steps",
        eval_steps=CONFIG["eval_steps"],
        save_total_limit=2,
        bf16=(dtype_str == "bfloat16"),
        fp16=(dtype_str == "float16"),
        optim="paged_adamw_8bit" if use_4bit else "adamw_torch",
        report_to=[],   # sin wandb/tensorboard por defecto
        max_seq_length=CONFIG["max_seq_length"],
        packing=False,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        seed=CONFIG["seed"],
    )

    trainer = SFTTrainer(
        model=model,
        args=sft_config,
        train_dataset=ds["train"],
        eval_dataset=ds["eval"],
        peft_config=peft_config,
        processing_class=tokenizer,
    )

    print()
    print("[TRAIN] ARRANCANDO FINE-TUNING")
    print("        " + "-" * 60)
    trainer.train()
    print("        " + "-" * 60)

    # --- Guardar adapter ---
    final_dir = ROOT / "output" / CONFIG["adapter_name"]
    final_dir.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(final_dir))
    tokenizer.save_pretrained(str(final_dir))

    # Metadata adicional para SAGA — incluye config y schema esperado
    meta = {
        "adapter_name": CONFIG["adapter_name"],
        "base_model": base_model,
        "lora_r": CONFIG["lora_r"],
        "lora_alpha": CONFIG["lora_alpha"],
        "epochs": CONFIG["epochs"],
        "n_train": len(ds["train"]),
        "n_eval": len(ds["eval"]),
        "system_prompt": (
            "Eres SAGA Brain, el clasificador conversacional de Banco Serfinanza. "
            "Por cada mensaje del cliente devuelves SOLAMENTE un objeto JSON con las claves: "
            "categoria, intencion, sentimiento, urgencia, geo_keywords, faq_opportunity, "
            "article_opportunity, respuesta_optima. Sin texto antes ni después. Sin markdown."
        ),
        "schema_version": "saga-brain-v1",
    }
    (final_dir / "saga_metadata.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print()
    print(f"[OK] Modelo entrenado guardado en {final_dir}")
    print(f"     Archivos:")
    for f in sorted(final_dir.iterdir()):
        size_mb = f.stat().st_size / (1024 * 1024)
        print(f"       {f.name:40s} {size_mb:>8.2f} MB")


if __name__ == "__main__":
    main()
