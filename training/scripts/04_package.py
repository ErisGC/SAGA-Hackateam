"""Empaqueta el adapter LoRA entrenado en un ZIP listo para enviar.

El ZIP contiene:
- adapter_config.json
- adapter_model.safetensors (los pesos LoRA)
- tokenizer files (tokenizer.json, special_tokens_map.json, ...)
- saga_metadata.json (config + system prompt + schema version)
- validation_metrics.json (métricas en el set de eval)
- INSTALL.md (instrucciones de instalación para SAGA)

Tamaño típico: 50-200 MB (solo el adapter, no el modelo base).
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


INSTALL_MD = """# Instalación del modelo Brain entrenado

## Para Ruben (o quien recibe este ZIP)

1. **Descomprimir** el ZIP en la carpeta `backend/models/` del proyecto SAGA:
   ```
   SAGA HACKATEAM/
   └── backend/
       └── models/
           └── brain-lora/          ← descomprimir aquí
               ├── adapter_config.json
               ├── adapter_model.safetensors
               ├── tokenizer.json
               ├── saga_metadata.json
               └── ...
   ```

2. **Instalar dependencias de inferencia** (una sola vez):
   ```
   pip install torch transformers peft accelerate sentencepiece
   ```
   *Nota:* En CPU funciona pero es lento (~2-5 seg/clasificación).
   En GPU 8GB+: ~50-200 ms.

3. **Reiniciar SAGA**. Verás en el log:
   ```
   INFO | saga | Brain LOCAL detectado: brain-lora (base Qwen/Qwen2.5-3B-Instruct)
   ```

4. **Verificar** que SAGA usa el modelo entrenado:
   ```
   curl http://localhost:8000/api/v1/health
   ```
   Debe mostrar `"brain_provider": "hf-lora"` en lugar de `"gemini-fewshot"` o `"rules"`.

## Si no funciona

- Si SAGA no encuentra el adapter, revisa la ruta: `backend/models/brain-lora/`
  debe contener `adapter_config.json` directamente (sin nivel extra de carpeta).
- Si falta memoria: edita `backend/.env` con `BRAIN_LOAD_4BIT=true` (solo en GPU).
- Si quieres volver al fallback Gemini: borra la carpeta `brain-lora/` o renómbrala.

## Métricas del entrenamiento

Ver `validation_metrics.json` dentro del ZIP para ver accuracy en el set de eval.
"""


def main():
    adapter_dir = ROOT / "output" / CONFIG["adapter_name"]
    if not adapter_dir.exists():
        print(f"[ERROR] No existe {adapter_dir}. Ejecuta antes 02_train.py")
        return

    out_zip = ROOT / "output" / f"{CONFIG['adapter_name']}.zip"

    # Escribir INSTALL.md dentro del adapter dir para que viaje junto
    (adapter_dir / "INSTALL.md").write_text(INSTALL_MD, encoding="utf-8")

    files = []
    total_size = 0
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in sorted(adapter_dir.rglob("*")):
            if f.is_file():
                arcname = f.relative_to(adapter_dir.parent)
                zf.write(f, arcname=arcname)
                size = f.stat().st_size
                total_size += size
                files.append((arcname, size))

    print(f"[OK] ZIP creado en {out_zip}")
    print(f"     Tamaño: {out_zip.stat().st_size / (1024*1024):.1f} MB comprimido / {total_size / (1024*1024):.1f} MB sin comprimir")
    print(f"     Archivos incluidos:")
    for name, size in files:
        print(f"       {str(name):60s} {size / (1024*1024):>7.2f} MB")

    # Resumen final
    metrics_path = adapter_dir / "validation_metrics.json"
    if metrics_path.exists():
        m = json.loads(metrics_path.read_text(encoding="utf-8"))
        print()
        print("=" * 70)
        print("   ✅  ENTRENAMIENTO COMPLETADO")
        print("=" * 70)
        print(f"   Accuracy categoría:     {m.get('accuracy_categoria', 0) * 100:.1f}%")
        print(f"   Accuracy intención:     {m.get('accuracy_intencion', 0) * 100:.1f}%")
        print(f"   Accuracy sentimiento:   {m.get('accuracy_sentimiento', 0) * 100:.1f}%")
        print(f"   Accuracy urgencia:      {m.get('accuracy_urgencia', 0) * 100:.1f}%")
        print(f"   JSON válidos:           {m.get('tasa_json_valido', 0) * 100:.1f}%")
        print(f"   Latencia avg:           {m.get('latencia_avg_ms', 0)} ms / inferencia")
        print()
        print(f"   Archivo a enviar:       {out_zip}")
        print(f"   Tamaño:                 {out_zip.stat().st_size / (1024*1024):.1f} MB")
        print("=" * 70)


if __name__ == "__main__":
    main()
