# SAGA — Entrenamiento del modelo Brain (Banco Serfinanza)

> **Para el compañero con GPU.**
> Si recibiste esta carpeta, alguien necesita que entrenes el modelo de SAGA y le devuelvas el resultado.
> Esto toma **30 a 90 minutos** según tu GPU. Es un proceso de un solo paso.

---

## ✅ Qué vas a hacer

Vas a entrenar un modelo pequeño (Qwen2.5-3B-Instruct) con la técnica **QLoRA** para que clasifique mensajes de clientes bancarios en categorías como `rechazo_credito`, `perdida_tarjeta`, etc., y produzca el JSON estructurado de SAGA.

Al final obtendrás un archivo `output/brain-lora.zip` (~80-200 MB) que le envías a quien te lo pidió.

---

## 🖥️ Requisitos mínimos

| Componente | Mínimo | Recomendado |
|---|---|---|
| **GPU NVIDIA** | 8 GB VRAM | 12 GB+ VRAM (RTX 3060, 3090, 4070, 4090, A100, T4…) |
| **Sistema** | Windows 10/11 o Linux | — |
| **Python** | 3.10 o 3.11 | 3.11 |
| **Espacio en disco** | 15 GB libres | 20 GB |
| **Conexión internet** | 100 MB descarga | — |
| **Tiempo** | 30-90 min | depende de la GPU |

**Verifica tu GPU rápido** abriendo PowerShell o Terminal:
```
nvidia-smi
```
Si ves la tabla con tu tarjeta y los MiB de VRAM → ✓ listo.
Si dice "command not found" → instala los drivers NVIDIA primero.

---

## 🚀 Cómo ejecutar — UN solo paso

### Windows
Doble clic en **`train.bat`**.
Se abrirá una consola, se instalará todo lo necesario, y arrancará el entrenamiento.

### Linux / Mac
En terminal:
```bash
cd training
bash train.sh
```

Eso es todo. **No tocas nada más**. El script:

1. ✓ Verifica tu Python y tu GPU
2. ✓ Crea un entorno virtual aislado en `training/.venv/`
3. ✓ Instala las librerías necesarias (PyTorch CUDA, Transformers, PEFT, TRL, bitsandbytes)
4. ✓ Descarga el modelo base Qwen2.5-3B-Instruct (~6 GB, una vez)
5. ✓ Genera el dataset de entrenamiento (~2.000 ejemplos sintéticos bancarios)
6. ✓ Hace fine-tuning con QLoRA 4-bit (rápido y ahorra VRAM)
7. ✓ Evalúa el modelo en un set de validación (te imprime accuracy + ejemplos)
8. ✓ Empaqueta todo en `output/brain-lora.zip`

---

## 📦 Qué hacer cuando termine

Al final verás algo como:

```
==========================================================================
   ✅ ENTRENAMIENTO COMPLETADO
==========================================================================
   Accuracy en categoría:    0.94
   Accuracy en intención:    0.87
   F1 sentimiento:           0.91
   Tiempo total:             47 min

   Archivo a enviar:
   training/output/brain-lora.zip      (143 MB)
==========================================================================
```

**Envía el archivo `training/output/brain-lora.zip`** por:
- WeTransfer (https://wetransfer.com) — hasta 2 GB gratis
- Google Drive / OneDrive
- USB / disco externo
- WhatsApp (si es menor a 100 MB)

A quien lo recibe le tomará 5 segundos: descomprime en `backend/models/brain-lora/` y SAGA lo carga automáticamente.

---

## ⚙️ Configuración avanzada (opcional)

Si tu GPU tiene **menos de 8 GB** o quieres ir más rápido, puedes cambiar el modelo base. Abre `config.json`:

```json
{
  "base_model": "Qwen/Qwen2.5-3B-Instruct",   // por defecto — 12GB VRAM
  "epochs": 3,
  "batch_size": 4,
  "lora_r": 16
}
```

Opciones:

| Modelo base | VRAM mínima | Calidad | Tiempo aprox |
|---|---|---|---|
| `Qwen/Qwen2.5-1.5B-Instruct` | 6 GB | Buena | 20 min |
| `Qwen/Qwen2.5-3B-Instruct` ⭐ | 8 GB | Muy buena | 45 min |
| `Qwen/Qwen2.5-7B-Instruct` | 16 GB | Excelente | 90 min |

Si bajas a 1.5B y todavía no cabe, baja `batch_size` a 2.

---

## 🔧 Solución de problemas

### "CUDA out of memory"
- Edita `config.json` → baja `batch_size` a 2 o 1.
- O cambia `base_model` a `Qwen/Qwen2.5-1.5B-Instruct`.

### "No module named bitsandbytes"
- En Windows con CUDA 12.1: ya lo manejamos automáticamente.
- En Linux: el script lo instala. Si falla, ejecuta:
  `pip install bitsandbytes>=0.43.0`

### El script no detecta mi GPU
```
nvidia-smi
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```
Debe imprimir `True` y el nombre de tu GPU. Si no, reinstala los drivers NVIDIA + CUDA Toolkit 12.1.

### Quiero parar y reanudar
Ctrl+C en cualquier momento. Vuelves a ejecutar `train.bat` y retoma. Los checkpoints quedan en `output/checkpoints/`.

---

## 📋 Qué contiene este paquete

```
training/
├── README.md              ← este archivo
├── train.bat              ← Windows: doble clic aquí
├── train.sh               ← Linux/Mac
├── config.json            ← hyperparámetros (opcional editar)
├── requirements-train.txt ← dependencias Python
├── scripts/
│   ├── 00_setup.py        ← verifica GPU + instala deps
│   ├── 01_dataset.py      ← genera ~2000 ejemplos
│   ├── 02_train.py        ← fine-tuning QLoRA
│   ├── 03_validate.py     ← evalúa en holdout
│   └── 04_package.py      ← empaqueta ZIP
├── data/                  ← se genera al ejecutar
└── output/                ← se genera al ejecutar
    ├── brain-lora/        ← adapter LoRA entrenado
    └── brain-lora.zip     ← ESTO es lo que envías
```

---

## ❓ Preguntas frecuentes

**¿Cuánta plata gasto si no tengo GPU local?**
Si vas a usar **Google Colab Pro** (~$10 USD/mes), te dura ~45 min en una T4. Sigue el README pero abre `notebooks/colab_train.ipynb` (próximamente).

**¿Es seguro? ¿Le pueden sacar datos al modelo?**
El dataset es 100% sintético y se genera en tu máquina. No hay datos reales de clientes. El modelo no sale a Internet durante el entrenamiento (excepto la descarga inicial del modelo base desde Hugging Face).

**¿Funciona en Mac?**
Necesitas un Mac con Apple Silicon (M1+). El script detecta MPS y ajusta. Pero será **3-5x más lento** que una GPU NVIDIA equivalente. Recomendado: Google Colab gratis.

**¿Y si no entreno y solo uso SAGA como está?**
SAGA tiene un fallback en 3 niveles que **funciona sin el modelo entrenado**:
1. Modelo Brain entrenado (este) — máxima calidad
2. Gemini con few-shot — buena calidad si hay API key
3. Reglas determinísticas — calidad básica, gratis, sin red

El modelo entrenado mejora calidad ~30% y reduce costo (no llama API).

---

¿Algo no encaja? Abre un issue o pregúntale a Ruben.

🤖 Generado por SAGA — Banco Serfinanza — Mayo 2026
