"""Schema canónico de salida del clasificador.

Este es el contrato único que produce el modelo fine-tuned, el fallback Gemini
y las reglas determinísticas. Garantiza que todo downstream (agente, dashboard,
audit log) trabaje con la misma forma de datos.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


# --- Vocabularios cerrados (mismos que se usan al entrenar el modelo) ----------

CATEGORIAS = [
    "credito", "tarjeta", "ahorro", "cdt", "app", "extracto",
    "pago", "transferencia", "seguros", "datos_personales", "fraude",
    "promociones", "general", "fuera_de_scope",
]

INTENCIONES = [
    "rechazo_credito", "consulta_requisitos", "consulta_tasa", "consulta_cupo",
    "solicitud_aumento_cupo", "perdida_tarjeta", "bloqueo_tarjeta",
    "consulta_saldo", "consulta_extracto", "generacion_extracto",
    "pago_minimo", "pago_total", "diferimiento", "debito_automatico",
    "apertura_producto", "simulacion_cdt", "consulta_rendimiento",
    "registro_app", "olvido_clave", "olvido_usuario", "problema_otp",
    "actualizacion_datos", "queja_reclamo", "reporte_fraude",
    "consulta_promocion", "promocion_supermercado", "promocion_restaurante",
    "promocion_viajes", "promocion_electronica", "promocion_entretenimiento",
    "agradecimiento", "saludo", "despedida", "indefinido",
]

SENTIMIENTOS = ["neutral", "alegria", "frustracion", "ansiedad", "enojo", "gratitud"]
URGENCIAS = ["baja", "media", "alta"]


class BrainOutput(BaseModel):
    """Salida estructurada — formato pediido por el usuario."""

    categoria: str = Field(..., description="Una de CATEGORIAS")
    intencion: str = Field(..., description="Una de INTENCIONES")
    sentimiento: Literal["neutral", "alegria", "frustracion", "ansiedad", "enojo", "gratitud"] = "neutral"
    urgencia: Literal["baja", "media", "alta"] = "media"
    geo_keywords: list[str] = Field(default_factory=list, max_length=8)
    faq_opportunity: bool = False
    article_opportunity: bool = False
    respuesta_optima: str = Field(..., min_length=10, max_length=800)
    # campos auxiliares (no pedidos pero útiles para tracing — no rompen el contrato externo)
    confidence: float = Field(0.6, ge=0.0, le=1.0)
    source: str = "rules"   # "hf-lora" | "gemini-fewshot" | "rules"

    @field_validator("categoria")
    @classmethod
    def _cat_valida(cls, v: str) -> str:
        if v not in CATEGORIAS:
            return "general"
        return v

    @field_validator("intencion")
    @classmethod
    def _int_valida(cls, v: str) -> str:
        if v not in INTENCIONES:
            return "indefinido"
        return v

    @field_validator("geo_keywords", mode="before")
    @classmethod
    def _kw_clean(cls, v):
        if not v:
            return []
        if isinstance(v, str):
            return [k.strip() for k in v.split(",") if k.strip()][:8]
        return [str(k).strip() for k in list(v)[:8] if str(k).strip()]


class AgentRespondInput(BaseModel):
    """Input para el endpoint conversacional /api/v1/agent/respond."""
    mensaje: str = Field(..., min_length=1, max_length=2000)
    canal: Literal["WHATSAPP", "TELEGRAM", "WEB", "TEST"] = "WEB"
    usuario_telefono: str | None = None
    historial: list[dict] = []   # [{"rol":"USER"|"ASSISTANT", "contenido":"..."}, ...]
    forzar_modelo: Literal["auto", "hf", "gemini", "rules"] = "auto"


class AgentRespondOutput(BaseModel):
    """Output del agente — respuesta final lista para enviar al canal."""
    clasificacion: BrainOutput
    respuesta_final: str
    citas: list[dict] = []
    canal_recomendado: str = "WHATSAPP"
    requiere_escalado_humano: bool = False
    accion_sugerida: dict | None = None
    modelo_usado: str
    latencia_ms: int
