"""Modelos SQLAlchemy para Brand Intelligence."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


def _uuid() -> str:
    return uuid.uuid4().hex[:16]


class SeoSnapshot(Base):
    """Auditoría técnica del sitio del banco — un snapshot por ejecución nocturna."""
    __tablename__ = "bi_seo_snapshots"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    url: Mapped[str] = mapped_column(String(300), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    # Métricas SEO técnicas
    title_text: Mapped[str | None] = mapped_column(String(300), nullable=True)
    title_length: Mapped[int] = mapped_column(Integer, default=0)
    meta_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta_description_length: Mapped[int] = mapped_column(Integer, default=0)
    h1_count: Mapped[int] = mapped_column(Integer, default=0)
    h1_text: Mapped[list[str]] = mapped_column(JSON, default=list)
    h2_count: Mapped[int] = mapped_column(Integer, default=0)
    img_count: Mapped[int] = mapped_column(Integer, default=0)
    img_without_alt: Mapped[int] = mapped_column(Integer, default=0)
    link_count_internal: Mapped[int] = mapped_column(Integer, default=0)
    link_count_external: Mapped[int] = mapped_column(Integer, default=0)
    word_count: Mapped[int] = mapped_column(Integer, default=0)

    # Open Graph + Schema.org (lo que ChatGPT/Gemini usan para entender el sitio)
    has_og_title: Mapped[bool] = mapped_column(Boolean, default=False)
    has_og_description: Mapped[bool] = mapped_column(Boolean, default=False)
    has_og_image: Mapped[bool] = mapped_column(Boolean, default=False)
    has_schema_org: Mapped[bool] = mapped_column(Boolean, default=False)
    has_canonical: Mapped[bool] = mapped_column(Boolean, default=False)

    # Score consolidado 0-100
    seo_health_score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    issues_critical: Mapped[list[str]] = mapped_column(JSON, default=list)
    issues_high: Mapped[list[str]] = mapped_column(JSON, default=list)
    issues_medium: Mapped[list[str]] = mapped_column(JSON, default=list)

    raw_html_chars: Mapped[int] = mapped_column(Integer, default=0)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)


class LlmMention(Base):
    """Una observación de visibilidad en un LLM externo.

    Cada noche le hacemos N preguntas a ChatGPT/Gemini/Perplexity y guardamos
    si Serfinanza apareció (citado, recomendado, mencionado).
    """
    __tablename__ = "bi_llm_mentions"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    llm_engine: Mapped[str] = mapped_column(String(40), index=True)   # gemini-2.0-flash, chatgpt-4o-mini, perplexity, simulated
    pregunta: Mapped[str] = mapped_column(Text)
    categoria: Mapped[str] = mapped_column(String(40), index=True)     # tarjeta_viajes, credito_libre_inversion, ...
    respuesta_completa: Mapped[str] = mapped_column(Text)

    serfinanza_mencionado: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    posicion_mencion: Mapped[int | None] = mapped_column(Integer, nullable=True)   # 1=primera marca mencionada, 2=segunda, etc.
    competidores_mencionados: Mapped[list[str]] = mapped_column(JSON, default=list)
    sentimiento_mencion: Mapped[str | None] = mapped_column(String(20), nullable=True)
    score_visibilidad: Mapped[float] = mapped_column(Float, default=0.0)   # 0.0 a 1.0


class ContentSuggestion(Base):
    """Sugerencia de contenido para publicar — generada por IA y revisada por marketing."""
    __tablename__ = "bi_content_suggestions"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    tipo: Mapped[str] = mapped_column(String(40), index=True)
    # tipos: title_tag · meta_description · h1 · faq · landing_copy · social_post · article
    pregunta_origen: Mapped[str | None] = mapped_column(Text, nullable=True)
    intent_objetivo: Mapped[str | None] = mapped_column(String(60), nullable=True)
    keywords_target: Mapped[list[str]] = mapped_column(JSON, default=list)

    contenido: Mapped[str] = mapped_column(Text)
    razonamiento: Mapped[str] = mapped_column(Text, default="")
    impacto_estimado: Mapped[str] = mapped_column(String(20), default="medio")   # bajo / medio / alto
    prioridad: Mapped[int] = mapped_column(Integer, default=5)   # 1=urgente ... 10=mínima

    estado: Mapped[str] = mapped_column(String(20), default="propuesta", index=True)
    # propuesta · aprobada · publicada · descartada
    generado_por: Mapped[str] = mapped_column(String(60), default="saga-bi-v1")


class MorningBrief(Base):
    """Reporte consolidado que se genera cada mañana."""
    __tablename__ = "bi_morning_briefs"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    seo_health_actual: Mapped[int] = mapped_column(Integer, default=0)
    seo_health_delta_24h: Mapped[int] = mapped_column(Integer, default=0)

    n_consultas_llm_24h: Mapped[int] = mapped_column(Integer, default=0)
    n_menciones_serfinanza: Mapped[int] = mapped_column(Integer, default=0)
    score_visibilidad_llm: Mapped[float] = mapped_column(Float, default=0.0)
    score_visibilidad_delta_7d: Mapped[float] = mapped_column(Float, default=0.0)

    n_sugerencias_propuestas: Mapped[int] = mapped_column(Integer, default=0)
    n_gaps_geo_detectados: Mapped[int] = mapped_column(Integer, default=0)

    resumen_ejecutivo: Mapped[str] = mapped_column(Text)
    top_recomendaciones: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    competidores_dominantes: Mapped[list[str]] = mapped_column(JSON, default=list)
    generado_por: Mapped[str] = mapped_column(String(60), default="saga-bi-v1")
