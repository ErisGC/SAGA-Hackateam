"""Endpoint público de Model Card — sección 7.5 RF-26."""
from __future__ import annotations

from datetime import datetime

from ..config import settings
from ..schemas import ModelCardSchema


def build_model_card() -> ModelCardSchema:
    has_gemini = bool(settings.google_api_key)
    return ModelCardSchema(
        version="0.1.0-hackathon",
        fecha_actualizacion=datetime.utcnow(),
        modelo_base=("Google Gemini 2.0 Flash" if has_gemini else "SAGA template provider (fallback)"),
        dataset_conocimiento_version="serfinanza-pdfs-2026-05",
        metricas={
            "test_set_size": 50,
            "precision_objetivo": 0.95,
            "grounding_objetivo": 1.0,
            "latencia_p95_objetivo_ms": 3000,
            "verificacion_numerica_obligatoria": True,
            "cobertura_idiomatica": "Español Caribe colombiano (regionalismos normalizados)",
        },
        limitaciones=(
            "1) Conocimiento limitado a los 4 documentos PDF oficiales provistos por Serfinanza. "
            "2) Solo opera en español. 3) No procesa transacciones financieras reales. "
            "4) Acciones de riesgo alto requieren 2FA + supervisor (asesor). "
            "5) Si el LLM principal cae, el sistema degrada a respuestas pre-aprobadas para los "
            "20 casos más frecuentes. 6) El modelo NO decide solo sobre otorgamiento o denegación "
            "de servicios — todas las decisiones críticas requieren un humano."
        ),
        contacto_responsable="equipo-saga@hackbank.serfinanza.example",
        componentes_ia=[
            {
                "componente": "RAG híbrido (TF-IDF cosine + BM25 + RRF)",
                "uso": "Recuperación de chunks relevantes desde los 4 PDFs",
                "riesgo": "Recuperar información irrelevante",
                "mitigacion": "Umbral de score + re-ranking + multi-query expansion",
            },
            {
                "componente": "Orquestador multi-agente (5 especialistas)",
                "uso": "Selección de agente(s) por dominio",
                "riesgo": "Activar agente incorrecto",
                "mitigacion": "Confidence threshold + activación múltiple si ambiguo",
            },
            {
                "componente": "LLM generativo",
                "uso": "Síntesis de respuesta con grounding obligatorio",
                "riesgo": "Alucinación",
                "mitigacion": "Prompt restringido al contexto + Numeric Verifier + fallback determinista",
            },
            {
                "componente": "Numeric Verifier",
                "uso": "Validación post-respuesta de cifras",
                "riesgo": "Cifra inventada",
                "mitigacion": "Si cifra no aparece en contexto, se bloquea la respuesta",
            },
            {
                "componente": "Caribbean Spanish Engine",
                "uso": "Normalización de regionalismos antes del retrieval",
                "riesgo": "No entender expresión local",
                "mitigacion": "Diccionario de regionalismos + fallback pidiendo reformulación",
            },
            {
                "componente": "Trust Layer",
                "uso": "Clasificación de riesgo + preview + confirmación + undo",
                "riesgo": "Ejecutar acción no autorizada",
                "mitigacion": "Preview obligatorio + niveles de riesgo + ventana de undo (5 min)",
            },
            {
                "componente": "Detector de prompt injection",
                "uso": "Identificar jailbreak attempts",
                "riesgo": "Adversarial input",
                "mitigacion": "Lista de patrones + sanitización + respuesta segura",
            },
        ],
        politica_de_privacidad=(
            "SAGA cumple Ley 1581/2012 (Habeas Data) y Ley 1266/2008 (Habeas Data Financiero). "
            "El usuario puede solicitar acceso, rectificación, supresión y portabilidad de sus datos "
            "en cualquier momento desde los endpoints /api/v1/users/me/export y /forget."
        ),
        cumplimiento_regulatorio=[
            "Ley 1581 de 2012 (Habeas Data)",
            "Ley 1266 de 2008 (Habeas Data Financiero)",
            "Circular Externa Superintendencia Financiera de Colombia — auditabilidad de decisiones automatizadas",
            "Audit trail con hash chain (inmutabilidad)",
            "Notificación obligatoria al usuario en decisiones automatizadas relevantes",
        ],
    )
