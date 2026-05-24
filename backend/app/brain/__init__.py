"""Brain module — clasificador conversacional + agente inteligente.

Produce salida estructurada para cada mensaje del cliente:
{
  "categoria":          "credito" | "tarjeta" | "ahorro" | ...,
  "intencion":          "rechazo_credito" | "duda_tasa" | ...,
  "sentimiento":        "neutral" | "frustracion" | "alegria" | "ansiedad",
  "urgencia":           "baja" | "media" | "alta",
  "geo_keywords":       [...],
  "faq_opportunity":    bool,
  "article_opportunity":bool,
  "respuesta_optima":   "texto base orientado al banco"
}

Pipeline de inferencia (triple fallback con degradación graciosa):
  1. Modelo HuggingFace fine-tuned LOCAL (si `models/brain-lora/` existe)
  2. Google Gemini con few-shot estructurado (si GOOGLE_API_KEY)
  3. Reglas heurísticas determinísticas (siempre disponible)
"""
