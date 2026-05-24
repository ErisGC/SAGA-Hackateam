# Instalación del modelo Brain entrenado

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
