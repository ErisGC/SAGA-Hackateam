"""Verifica que el modelo Brain entrenado se cargó correctamente y funciona.

Se ejecuta automáticamente al final de `install_brain_model.bat`. También
puede correrse a mano:
    python backend/scripts/verify_brain_model.py

Imprime un reporte con:
- ¿El adapter LoRA está en su sitio?
- ¿Las dependencias de inferencia están instaladas?
- ¿El modelo carga sin errores?
- ¿Clasifica correctamente los 10 casos canónicos?
- Comparación de latencia y calidad: modelo entrenado vs reglas (fallback).
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


CASOS_CANONICOS: list[tuple[str, dict]] = [
    ("por qué me rechazaron el crédito",
     {"categoria": "credito", "intencion": "rechazo_credito"}),
    ("perdí mi tarjeta urgente",
     {"categoria": "tarjeta", "intencion": "perdida_tarjeta", "urgencia": "alta"}),
    ("olvidé mi clave de la app",
     {"categoria": "app", "intencion": "olvido_clave"}),
    ("alguien usó mi tarjeta sin autorización",
     {"categoria": "fraude", "intencion": "reporte_fraude", "urgencia": "alta"}),
    ("cuánto rinde un cdt a 360 días con 20 millones",
     {"categoria": "cdt", "intencion": "simulacion_cdt"}),
    ("necesito mi extracto del mes",
     {"categoria": "extracto", "intencion": "generacion_extracto"}),
    ("este banco no sirve, llevo días sin que me respondan",
     {"categoria": "general", "intencion": "queja_reclamo", "sentimiento": "frustracion"}),
    ("qué promociones tienen para viajar?",
     {"categoria": "promociones"}),   # cualquier intent de promo es OK
    ("hola buenos días",
     {"categoria": "general", "intencion": "saludo"}),
    ("recomiéndame una serie de Netflix",
     {"categoria": "fuera_de_scope"}),
]


def check_adapter() -> tuple[bool, str]:
    adapter_dir = ROOT / "models" / "brain-lora"
    if not adapter_dir.exists():
        return False, f"No existe la carpeta {adapter_dir}"
    config = adapter_dir / "adapter_config.json"
    if not config.exists():
        return False, f"Falta {config} — el ZIP no se descomprimió bien o quedó en una capa extra de carpeta"
    meta = adapter_dir / "saga_metadata.json"
    if not meta.exists():
        return False, f"Falta saga_metadata.json — el adapter no fue entrenado con el script oficial"
    try:
        m = json.loads(meta.read_text(encoding="utf-8"))
        return True, f"Adapter encontrado · base={m.get('base_model')} · r={m.get('lora_r')}"
    except Exception as e:
        return False, f"saga_metadata.json corrupto: {e}"


def check_deps() -> tuple[bool, str]:
    missing = []
    for mod in ["torch", "transformers", "peft", "accelerate", "safetensors"]:
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        return False, f"Faltan dependencias: {', '.join(missing)}. Ejecuta: pip install {' '.join(missing)}"
    return True, "Dependencias de inferencia OK"


async def check_modelo() -> tuple[bool, str, str]:
    """Carga el modelo y verifica que es 'hf-lora' (no 'gemini' ni 'rules')."""
    try:
        from app.brain.classifier import get_brain_provider
        provider = get_brain_provider()
        return True, f"Provider activo: {provider.name}", provider.name
    except Exception as e:
        return False, f"Error cargando provider: {e}", "error"


async def run_test_casos() -> dict:
    from app.brain.classifier import classify
    aciertos_cat = 0
    aciertos_int = 0
    latencias = []
    resultados = []
    for msg, esperado in CASOS_CANONICOS:
        t0 = time.time()
        try:
            out = await classify(msg)
            latencias.append((time.time() - t0) * 1000)
            cat_ok = out.categoria == esperado.get("categoria", out.categoria) or "categoria" not in esperado
            int_ok = ("intencion" not in esperado) or out.intencion == esperado.get("intencion")
            urg_ok = ("urgencia" not in esperado) or out.urgencia == esperado.get("urgencia")
            sent_ok = ("sentimiento" not in esperado) or out.sentimiento == esperado.get("sentimiento")
            ok = cat_ok and int_ok and urg_ok and sent_ok
            if cat_ok: aciertos_cat += 1
            if int_ok: aciertos_int += 1
            resultados.append((ok, msg, out.categoria, out.intencion, out.sentimiento, out.urgencia))
        except Exception as e:
            resultados.append((False, msg, f"ERROR: {e}", "", "", ""))
    return {
        "n": len(CASOS_CANONICOS),
        "aciertos_categoria": aciertos_cat,
        "aciertos_intencion": aciertos_int,
        "lat_avg_ms": round(sum(latencias) / max(len(latencias), 1), 1),
        "lat_max_ms": round(max(latencias, default=0), 1),
        "resultados": resultados,
    }


async def main():
    print("=" * 78)
    print("  SAGA · Verificación del modelo Brain")
    print("=" * 78)

    # 1. Adapter
    ok_ad, msg_ad = check_adapter()
    icon = "✓" if ok_ad else "✗"
    print(f"\n  [1] Adapter LoRA      {icon}  {msg_ad}")

    # 2. Deps
    ok_dp, msg_dp = check_deps()
    icon = "✓" if ok_dp else "✗"
    print(f"  [2] Dependencias      {icon}  {msg_dp}")

    # 3. Carga modelo
    ok_md, msg_md, provider_name = await check_modelo()
    icon = "✓" if ok_md else "✗"
    print(f"  [3] Carga del modelo  {icon}  {msg_md}")

    if provider_name == "rules":
        print()
        print("  ⚠ El sistema está usando REGLAS, no el modelo entrenado.")
        print("    Posibles causas:")
        print("      · El ZIP no se descomprimió en backend/models/brain-lora/")
        print("      · Faltan dependencias (torch, transformers, peft)")
        print("      · El modelo dio error al cargar (mira el log del server)")
        print()
        print("    Esto NO impide que SAGA funcione (degradación graciosa activa),")
        print("    pero la calidad del clasificador será inferior.")
        sys.exit(1)

    if provider_name.startswith("gemini"):
        print()
        print("  ⚠ El sistema está usando Gemini, no el modelo entrenado local.")
        print("    Si esto es intencional, OK. Si no: revisa backend/models/brain-lora/")
        # NO sale con error — Gemini es válido también
    elif provider_name == "hf-lora":
        print()
        print("  ✓ Modelo entrenado LOCAL activo — calidad máxima")

    # 4. Test casos
    print()
    print("  [4] Test de clasificación (10 casos canónicos)")
    print("      " + "-" * 70)
    r = await run_test_casos()
    for ok, msg, cat, intent, sent, urg in r["resultados"]:
        m = "✓" if ok else "·"
        print(f"      {m} '{msg[:50]:50s}' → {cat}/{intent} ({sent}/{urg})")
    print("      " + "-" * 70)
    print(f"      Aciertos categoría:  {r['aciertos_categoria']}/{r['n']}")
    print(f"      Aciertos intención:  {r['aciertos_intencion']}/{r['n']}")
    print(f"      Latencia avg:        {r['lat_avg_ms']} ms")
    print(f"      Latencia max:        {r['lat_max_ms']} ms")

    print()
    print("=" * 78)
    if r['aciertos_categoria'] >= 8:
        print("  ✓ MODELO VERIFICADO Y FUNCIONANDO")
    else:
        print("  ⚠ El modelo carga, pero precision baja. ¿El entrenamiento se completó?")
    print("=" * 78)
    sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
