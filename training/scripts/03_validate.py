"""Valida el modelo entrenado contra el set de eval.

Mide:
- Accuracy de categoría
- Accuracy de intención
- Tasa de JSONs válidos (no malformados)
- Score F1 macro de sentimiento

Imprime ejemplos cualitativos para inspección humana.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def parse_json_loose(text: str) -> dict | None:
    """Intenta extraer un objeto JSON aunque el modelo se haya pasado del formato."""
    if not text:
        return None
    text = text.strip()
    # quitar fences ```json ... ```
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    # buscar primer { ... } balanceado
    if "{" in text:
        depth = 0
        start = text.find("{")
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    blob = text[start:i + 1]
                    try:
                        return json.loads(blob)
                    except Exception:
                        return None
    return None


def main():
    print("[EVAL] Cargando modelo entrenado para inferencia...")
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    adapter_dir = ROOT / "output" / CONFIG["adapter_name"]
    if not adapter_dir.exists():
        print(f"[ERROR] Adapter no encontrado en {adapter_dir}. Corre antes 02_train.py.")
        return

    base_model = CONFIG["base_model"]
    tokenizer = AutoTokenizer.from_pretrained(str(adapter_dir), trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
    print(f"   Cargando base {base_model} ({dtype})...")
    model = AutoModelForCausalLM.from_pretrained(
        base_model,
        torch_dtype=dtype,
        device_map="auto" if torch.cuda.is_available() else "cpu",
        trust_remote_code=True,
    )
    print(f"   Aplicando adapter LoRA...")
    model = PeftModel.from_pretrained(model, str(adapter_dir))
    model.eval()

    # Cargar eval set
    eval_path = ROOT / "data" / "eval.jsonl"
    examples = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(f"[EVAL] Evaluando con {len(examples)} ejemplos...")

    cat_ok = 0
    int_ok = 0
    sent_ok = 0
    urg_ok = 0
    json_ok = 0
    t0 = time.time()
    samples_print = []

    for i, ex in enumerate(examples):
        sys_msg = ex["messages"][0]["content"]
        user_msg = ex["messages"][1]["content"]
        gold = json.loads(ex["messages"][2]["content"])

        prompt = tokenizer.apply_chat_template(
            [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
            tokenize=False, add_generation_prompt=True,
        )
        inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(
                **inputs,
                max_new_tokens=300,
                do_sample=False,
                temperature=0.0,
                pad_token_id=tokenizer.pad_token_id,
            )
        gen_ids = out[0][inputs["input_ids"].shape[1]:]
        gen_text = tokenizer.decode(gen_ids, skip_special_tokens=True)
        pred = parse_json_loose(gen_text) or {}
        if pred:
            json_ok += 1
        if pred.get("categoria") == gold["categoria"]: cat_ok += 1
        if pred.get("intencion") == gold["intencion"]: int_ok += 1
        if pred.get("sentimiento") == gold["sentimiento"]: sent_ok += 1
        if pred.get("urgencia") == gold["urgencia"]: urg_ok += 1

        if len(samples_print) < 5:
            samples_print.append((user_msg, gold, pred))

        if (i + 1) % 20 == 0:
            print(f"   ... {i + 1}/{len(examples)}")

    elapsed = time.time() - t0
    n = len(examples)
    metrics = {
        "n_eval": n,
        "accuracy_categoria": round(cat_ok / n, 4),
        "accuracy_intencion": round(int_ok / n, 4),
        "accuracy_sentimiento": round(sent_ok / n, 4),
        "accuracy_urgencia": round(urg_ok / n, 4),
        "tasa_json_valido": round(json_ok / n, 4),
        "tiempo_total_s": round(elapsed, 1),
        "latencia_avg_ms": round(elapsed / n * 1000, 1),
    }
    (ROOT / "output" / CONFIG["adapter_name"] / "validation_metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print()
    print("   " + "-" * 60)
    print(f"   RESULTADOS DE VALIDACIÓN")
    print("   " + "-" * 60)
    for k, v in metrics.items():
        print(f"     {k:25s} {v}")
    print()
    print("   Ejemplos cualitativos (gold vs predicción):")
    for user, gold, pred in samples_print:
        ok = "✓" if pred.get("categoria") == gold["categoria"] and pred.get("intencion") == gold["intencion"] else "✗"
        print(f"     {ok} '{user[:55]}'")
        print(f"         GOLD: {gold['categoria']}/{gold['intencion']}/{gold['sentimiento']}/{gold['urgencia']}")
        print(f"         PRED: {pred.get('categoria','?')}/{pred.get('intencion','?')}/{pred.get('sentimiento','?')}/{pred.get('urgencia','?')}")


if __name__ == "__main__":
    main()
