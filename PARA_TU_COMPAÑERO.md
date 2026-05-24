# SAGA — Para tu compañero (con GPU)

> Hola. Te paso el proyecto SAGA completo + modelo entrenado para que lo corras
> en tu PC con GPU. Mi máquina no aguanta la inferencia del modelo (CPU sin GPU)
> y necesitamos demo confiable para el jurado del hackathon.

---

## 🎯 Qué vas a hacer

Arrancar SAGA en tu máquina y dejarlo corriendo. **No tienes que entrenar nada**
— el modelo (`brain-lora`) ya viene incluido en `backend/models/brain-lora/`.

Cuando esté arriba:
- Abres http://localhost:8000 en tu navegador
- Compartes el link con Ruben por Zoom/AnyDesk/ngrok (lo que prefieran)
- Él hace el demo, tu PC sirve el modelo

---

## 🖥️ Requisitos

| Componente | Mínimo |
|---|---|
| Python | 3.10 u 3.11 (3.12+ también funciona) |
| RAM | 8 GB (idealmente 16 GB) |
| Disco libre | 10 GB (modelo base se descarga del HF Hub) |
| GPU NVIDIA (recomendado) | 6 GB+ VRAM = inferencia 1-3s |
| Sin GPU | Funciona pero lento (60-90s por respuesta nueva) |

Si la primera vez tarda 5 min — es la descarga de Qwen2.5-1.5B desde HuggingFace (~3 GB). Solo pasa una vez.

---

## 🚀 Arrancar — 3 comandos

```bash
# 1. Crear venv aislado e instalar deps base
cd backend
python -m venv .venv
.venv\Scripts\activate                    # Windows
# source .venv/bin/activate               # Linux/Mac

pip install -r requirements.txt
```

```bash
# 2. Instalar deps de inferencia del modelo
# CON GPU NVIDIA (recomendado):
pip install torch --index-url https://download.pytorch.org/whl/cu126
# SIN GPU (solo CPU):
# pip install torch --index-url https://download.pytorch.org/whl/cpu

pip install transformers peft accelerate safetensors sentencepiece
```

```bash
# 3. Arrancar SAGA
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Eso es todo. La primera vez tarda 1-5 min (descarga de Qwen + carga + seed de datos).

---

## ✅ Verificar que arrancó bien

Abre http://localhost:8000/api/v1/health en el navegador. Debe responder:

```json
{
  "status": "ok",
  "brain_provider": "hf-lora",   // ← Si dice esto, el modelo entrenado está activo
  "rag_chunks": 97
}
```

Si dice `"brain_provider": "rules"` → el modelo no cargó. Mira el log de la consola para ver el error.

---

## 🌐 URLs disponibles

| URL | Descripción |
|---|---|
| http://localhost:8000/ | Hub principal — selección de rol |
| http://localhost:8000/cliente | Chat del cliente |
| http://localhost:8000/asesor | Cockpit del asesor |
| http://localhost:8000/marketing | Dashboard con impacto SAGA |
| http://localhost:8000/brand-intel | Morning Brief (Brand Intelligence) |
| http://localhost:8000/admin | Cumplimiento + audit log |
| http://localhost:8000/whatsapp-sim | Simulador WhatsApp |
| http://localhost:8000/landing | Landing pública con tracking IA |
| http://localhost:8000/api/docs | API Swagger UI |

---

## 🔥 Pre-warm (importante para el demo)

El modelo entrenado tarda 30-60s la PRIMERA vez que ve una pregunta nueva.
Tras eso, queda en cache y responde en <500ms.

SAGA tiene un pre-warm automático que cachea las 20 preguntas más comunes del
demo al arrancar. Verás en el log:

```
[PREWARM] 1/20  (45.0s)  'por qué me rechazaron el crédito'
[PREWARM] 2/20  (38.5s)  ...
...
[PREWARM] ✓ Cache caliente. Total: 600s
```

En GPU esto toma **~5 minutos**. En CPU puede tomar **20-40 minutos**.

**No empieces el demo hasta que veas `✓ Cache caliente`.**

---

## 🧪 Verificar end-to-end (opcional)

Cuando esté listo, en otra consola:

```bash
cd backend
python scripts/smoke_test_e2e.py
```

Debe decir `✓ TODOS PASARON (21/21 · 100%)`. Si alguno falla por timeout, es
porque esa pregunta no estaba en cache — déjalo y vuelve a correrlo.

---

## 🔗 Cómo Ruben se conecta a tu PC

3 opciones según lo que tengan:

### A) Misma red local (más simple)
1. Tu PC: averigua tu IP local: `ipconfig` (Windows) → "IPv4 Address" (algo como `192.168.1.42`)
2. Ruben abre `http://192.168.1.42:8000` en su navegador

### B) Diferentes redes — ngrok (free, sin instalar nada)
```bash
# En tu PC, en otra consola:
# Descargar ngrok desde https://ngrok.com/download
ngrok http 8000
```
Te da una URL pública tipo `https://abc123.ngrok-free.app`. Se la pasas a Ruben.

### C) Diferentes redes — Cloudflare Tunnel (free, alternativa)
```bash
cloudflared tunnel --url http://localhost:8000
```

---

## 📦 Estructura del proyecto

```
SAGA HACKATEAM/
├── PARA_TU_COMPAÑERO.md        ← este archivo
├── README.md                   ← documentación general
├── CUMPLIMIENTO_RUBRICA.md     ← mapeo a criterios del hackathon
├── DEMO_PLAN.md                ← guion del pitch
├── IMPACTO_BENCHMARKS.md       ← datos verificables para defender el ROI
├── UML.md                      ← diagramas del sistema
├── install_brain_model.bat     ← (Windows) instalador del modelo (ya está)
├── docker-compose.yml          ← alternativa: docker compose up --build
└── backend/
    ├── app/                    ← código Python (FastAPI + módulos)
    ├── static/                 ← frontend (HTML + JS + Tailwind CDN)
    ├── knowledge/              ← knowledge base (4 PDFs sintéticos + snapshots)
    ├── models/
    │   └── brain-lora/         ← MODELO ENTRENADO (51 MB, ya incluido)
    ├── scripts/                ← smoke test + verify
    ├── requirements.txt
    └── data/                   ← BD SQLite se crea al primer arranque
```

---

## ⚠️ Problemas comunes

### `ModuleNotFoundError: No module named 'app'`
Estás en la carpeta equivocada. Asegúrate de estar EN `backend/`:
```bash
cd backend
python -m uvicorn app.main:app ...
```

### `RuntimeError: CUDA error: out of memory`
Tu GPU no tiene suficiente VRAM. Opciones:
1. Cerrar otras apps que usan GPU (navegador con muchas pestañas, juegos)
2. Editar `backend/app/brain/classifier.py` línea ~88: cambiar `dtype = torch.bfloat16` por `dtype = torch.float16`
3. Si nada funciona, comenta el provider GPU y usa CPU (más lento pero estable)

### El modelo no se carga (queda en `rules`)
Mira el log de la consola. Probables causas:
- Falta torch/transformers/peft → instala las deps de inferencia
- La carpeta `backend/models/brain-lora/` está vacía → verifica
- Falta `saga_metadata.json` dentro de `brain-lora/` → archivo perdido

### Latencia muy alta incluso con GPU
Verifica que torch detecta tu GPU:
```bash
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```
Debe decir `True` + nombre de tu GPU.

---

## 🆘 Si algo se rompe

Reinicio limpio:
```bash
# Mata el proceso (Ctrl+C en la consola del uvicorn)
# Borra la BD (se regenera con datos demo)
del backend\data\saga.db                  # Windows
# rm backend/data/saga.db                 # Linux/Mac
# Vuelve a arrancar
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

---

## 🙏 Gracias

Cuando el demo termine, no tienes que devolver nada — el proyecto es de los dos.
Lo importante es que el modelo que entrenaste lo demos en vivo y se vea cómo
clasifica con 100% accuracy.

— Ruben
