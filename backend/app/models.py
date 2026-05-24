"""Modelos SQLAlchemy — corresponden a la sección 10 del documento de requerimientos."""
from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


class UsuarioTipo(str, enum.Enum):
    CLIENTE = "CLIENTE"
    ASESOR = "ASESOR"
    ADMIN = "ADMIN"


class PerfilTier(str, enum.Enum):
    PLATINUM = "PLATINUM"
    GOLD = "GOLD"
    CLASICO = "CLASICO"
    NUEVO = "NUEVO"


class NivelExperiencia(str, enum.Enum):
    JUNIOR = "JUNIOR"
    SENIOR = "SENIOR"


class Canal(str, enum.Enum):
    WHATSAPP = "WHATSAPP"
    WEB_CLIENTE = "WEB_CLIENTE"
    WEB_ASESOR = "WEB_ASESOR"


class Rol(str, enum.Enum):
    USER = "USER"
    ASSISTANT = "ASSISTANT"
    SYSTEM = "SYSTEM"


class NivelRiesgo(str, enum.Enum):
    BAJO = "BAJO"
    MEDIO = "MEDIO"
    ALTO = "ALTO"


class EstadoAccion(str, enum.Enum):
    PROPUESTA = "PROPUESTA"
    CONFIRMADA = "CONFIRMADA"
    EJECUTADA = "EJECUTADA"
    DESHECHA = "DESHECHA"
    CANCELADA = "CANCELADA"


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    tipo: Mapped[UsuarioTipo] = mapped_column(Enum(UsuarioTipo), nullable=False)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    telefono: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=False)
    perfil_tier: Mapped[PerfilTier | None] = mapped_column(Enum(PerfilTier), nullable=True)
    nivel_experiencia: Mapped[NivelExperiencia | None] = mapped_column(Enum(NivelExperiencia), nullable=True)
    consentimientos: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ciudad: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    productos: Mapped[list["Producto"]] = relationship(back_populates="usuario", cascade="all,delete-orphan")
    conversaciones: Mapped[list["Conversacion"]] = relationship(back_populates="usuario", cascade="all,delete-orphan")


class Producto(Base):
    __tablename__ = "productos"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(40))  # TARJETA | CDT | CREDITO | AHORROS
    numero_enmascarado: Mapped[str] = mapped_column(String(40))
    datos: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    usuario: Mapped[Usuario] = relationship(back_populates="productos")


class Conversacion(Base):
    __tablename__ = "conversaciones"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    canal: Mapped[Canal] = mapped_column(Enum(Canal))
    iniciada_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ultima_actividad: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    contexto: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    usuario: Mapped[Usuario] = relationship(back_populates="conversaciones")
    mensajes: Mapped[list["Mensaje"]] = relationship(
        back_populates="conversacion", cascade="all,delete-orphan", order_by="Mensaje.timestamp"
    )


class Mensaje(Base):
    __tablename__ = "mensajes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    conversacion_id: Mapped[str] = mapped_column(ForeignKey("conversaciones.id", ondelete="CASCADE"), index=True)
    rol: Mapped[Rol] = mapped_column(Enum(Rol))
    contenido: Mapped[str] = mapped_column(Text)
    citas: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    agente_usado: Mapped[str | None] = mapped_column(String(60), nullable=True)
    confianza: Mapped[float | None] = mapped_column(Float, nullable=True)
    latencia_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    conversacion: Mapped[Conversacion] = relationship(back_populates="mensajes")


class Accion(Base):
    __tablename__ = "acciones"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    conversacion_id: Mapped[str] = mapped_column(ForeignKey("conversaciones.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(60))
    parametros: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    nivel_riesgo: Mapped[NivelRiesgo] = mapped_column(Enum(NivelRiesgo))
    estado: Mapped[EstadoAccion] = mapped_column(Enum(EstadoAccion), default=EstadoAccion.PROPUESTA)
    preview_mostrado: Mapped[str | None] = mapped_column(Text, nullable=True)
    resultado: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    confirmacion_recibida: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    conversacion_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    usuario_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    accion: Mapped[str] = mapped_column(String(120))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    modelo_ia_usado: Mapped[str | None] = mapped_column(String(120), nullable=True)
    version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    costo_estimado_usd: Mapped[float] = mapped_column(Float, default=0.0)
    ip_origen: Mapped[str | None] = mapped_column(String(60), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    hash_anterior: Mapped[str] = mapped_column(String(64), default="")
    hash_actual: Mapped[str] = mapped_column(String(64), default="")


class DocumentoConocimiento(Base):
    __tablename__ = "documentos_conocimiento"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    nombre: Mapped[str] = mapped_column(String(160))
    version: Mapped[str] = mapped_column(String(40))
    fecha_subida: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ruta_archivo: Mapped[str] = mapped_column(String(300))
    hash: Mapped[str] = mapped_column(String(64))
    chunks_count: Mapped[int] = mapped_column(Integer, default=0)
    embedding_model: Mapped[str] = mapped_column(String(80), default="tfidf-bm25-saga-v1")


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    documento_id: Mapped[str] = mapped_column(ForeignKey("documentos_conocimiento.id", ondelete="CASCADE"), index=True)
    contenido: Mapped[str] = mapped_column(Text)
    pagina: Mapped[int] = mapped_column(Integer, default=1)
    seccion: Mapped[str | None] = mapped_column(String(160), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)


class ModelCard(Base):
    __tablename__ = "model_cards"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    version: Mapped[str] = mapped_column(String(40))
    fecha_actualizacion: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    modelo_base: Mapped[str] = mapped_column(String(120))
    dataset_conocimiento_version: Mapped[str] = mapped_column(String(40))
    metricas: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    limitaciones: Mapped[str] = mapped_column(Text)
    contacto_responsable: Mapped[str] = mapped_column(String(160))
