"""Modelos del funnel — captura, perfilado y conversión.

Diseño:
- `VisitorSession`: identificador anónimo (cookie/device_id) sin PII
- `VisitorEvent`: eventos comportamentales (page_view, scroll, simulator_use, etc.)
- `IntentSnapshot`: perfil vivo de intención derivado de los eventos
- `Lead`: cuando el visitante acepta dar datos, lo unimos a su sesión
- `AIQuery`: cada pregunta hecha al chat pre-login (input crítico para GEO)
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


def _uuid() -> str:
    return uuid.uuid4().hex[:24]


class VisitorSession(Base):
    """Sesión anónima de un visitante.

    Se crea al primer hit a la landing. El cliente JS guarda `session_id` en
    una cookie. Cuando el visitante se identifica (entrega teléfono/email),
    creamos un `Lead` vinculado a esta `session_id`.
    """
    __tablename__ = "fn_visitor_sessions"

    session_id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    keyword_entrada: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    referer: Mapped[str | None] = mapped_column(String(300), nullable=True)
    ubicacion: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dispositivo: Mapped[str | None] = mapped_column(String(40), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)
    utm_source: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)
    utm_campaign: Mapped[str | None] = mapped_column(String(120), nullable=True)
    click_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    iniciada_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    ultima_actividad: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    abandonada: Mapped[bool] = mapped_column(Boolean, default=False)
    convertida: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    eventos: Mapped[list["VisitorEvent"]] = relationship(
        back_populates="sesion", cascade="all,delete-orphan", order_by="VisitorEvent.timestamp"
    )
    intent: Mapped["IntentSnapshot | None"] = relationship(
        back_populates="sesion", uselist=False, cascade="all,delete-orphan"
    )
    queries: Mapped[list["AIQuery"]] = relationship(
        back_populates="sesion", cascade="all,delete-orphan"
    )


class VisitorEvent(Base):
    """Evento comportamental capturado en la landing."""
    __tablename__ = "fn_visitor_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(ForeignKey("fn_visitor_sessions.session_id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(40), index=True)
    # tipos: PAGE_VIEW · SCROLL · SIMULATOR_USE · CTA_CLICK · CHAT_OPEN · FORM_FOCUS · ABANDON
    pagina: Mapped[str | None] = mapped_column(String(200), nullable=True)
    valor: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    sesion: Mapped[VisitorSession] = relationship(back_populates="eventos")


class IntentSnapshot(Base):
    """Perfil de intención derivado en tiempo real.

    Se reescribe cada vez que cambian los eventos. Una sesión = un snapshot.
    """
    __tablename__ = "fn_intent_snapshots"

    session_id: Mapped[str] = mapped_column(
        ForeignKey("fn_visitor_sessions.session_id", ondelete="CASCADE"), primary_key=True
    )
    interes_principal: Mapped[str] = mapped_column(String(40), index=True)
    # interes: VIAJES · MILLAS · AHORRO · CREDITO_CONSUMO · TC · CDT · INDEPENDIENTES · GENERAL
    objeciones: Mapped[list[str]] = mapped_column(JSON, default=list)
    sensibilidad_precio: Mapped[float] = mapped_column(Float, default=0.5)   # 0..1
    intencion_score: Mapped[float] = mapped_column(Float, default=0.0)        # 0..1
    segmento_estimado: Mapped[str] = mapped_column(String(20), default="DESCONOCIDO")
    producto_recomendado: Mapped[str | None] = mapped_column(String(80), nullable=True)
    canal_preferido: Mapped[str] = mapped_column(String(20), default="WEB")
    razonamiento: Mapped[str] = mapped_column(Text, default="")
    actualizado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    sesion: Mapped[VisitorSession] = relationship(back_populates="intent")


class Lead(Base):
    """Visitante identificado.

    Se crea cuando una `VisitorSession` entrega PII y acepta tratamiento de datos.
    Aquí se hace identity resolution con el dataset de marketing si el teléfono/email
    coincide con un cliente existente.
    """
    __tablename__ = "fn_leads"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("fn_visitor_sessions.session_id", ondelete="CASCADE"), index=True
    )
    nombre: Mapped[str | None] = mapped_column(String(120), nullable=True)
    telefono: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    canal_preferido: Mapped[str] = mapped_column(String(20), default="WHATSAPP")
    consentimientos: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    es_cliente_existente: Mapped[bool] = mapped_column(Boolean, default=False)
    cliente_mkt_id: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    estado: Mapped[str] = mapped_column(String(30), default="NUEVO")
    # estados: NUEVO · CONTACTADO · INTERESADO · APROBADO · RECHAZADO · CONVERTIDO


class AIQuery(Base):
    """Cada pregunta hecha al chat pre-login.

    Input crítico para GEO Intelligence: clusterizamos estas queries para detectar
    top preguntas, top objeciones, y gaps de contenido.
    """
    __tablename__ = "fn_ai_queries"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str | None] = mapped_column(
        ForeignKey("fn_visitor_sessions.session_id", ondelete="SET NULL"), nullable=True, index=True
    )
    query: Mapped[str] = mapped_column(Text)
    intent_detectado: Mapped[str | None] = mapped_column(String(40), index=True, nullable=True)
    es_objecion: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    tiene_contenido: Mapped[bool] = mapped_column(Boolean, default=True)   # gap analysis
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    sesion: Mapped[VisitorSession | None] = relationship(back_populates="queries")


class GEOContent(Base):
    """Snippet de contenido generado para optimización en motores de IA.

    Producido por el FAQ generator a partir de queries reales detectadas como
    gaps de contenido.
    """
    __tablename__ = "fn_geo_content"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    pregunta: Mapped[str] = mapped_column(Text)
    respuesta: Mapped[str] = mapped_column(Text)
    intent_objetivo: Mapped[str] = mapped_column(String(40), index=True)
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    generado_por: Mapped[str] = mapped_column(String(60), default="saga-geo-v1")
    n_queries_origen: Mapped[int] = mapped_column(Integer, default=1)
    publicado: Mapped[bool] = mapped_column(Boolean, default=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
