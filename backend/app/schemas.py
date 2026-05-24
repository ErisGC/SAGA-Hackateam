"""Pydantic schemas — DTOs de entrada/salida para la API."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class Cita(BaseModel):
    documento: str
    pagina: int
    seccion: str | None = None
    fragmento: str = ""
    score: float = 0.0


class PerfilUsuario(BaseModel):
    id: str
    nombre: str
    tipo: Literal["CLIENTE", "ASESOR", "ADMIN"]
    perfil_tier: Literal["PLATINUM", "GOLD", "CLASICO", "NUEVO"] | None = None
    nivel_experiencia: Literal["JUNIOR", "SENIOR"] | None = None
    telefono: str | None = None
    ciudad: str | None = None
    productos: list[dict[str, Any]] = []


class ChatRequest(BaseModel):
    usuario_id: str
    mensaje: str = Field(..., min_length=1, max_length=2000)
    canal: Literal["WHATSAPP", "WEB_CLIENTE", "WEB_ASESOR"] = "WEB_CLIENTE"
    conversacion_id: str | None = None
    metadata: dict[str, Any] = {}


class AccionPropuesta(BaseModel):
    id: str
    tipo: str
    nivel_riesgo: Literal["BAJO", "MEDIO", "ALTO"]
    parametros: dict[str, Any]
    preview: str
    requiere_2fa: bool = False
    requiere_supervisor: bool = False


class RespuestaAsesorVariantes(BaseModel):
    empatica: str
    ejecutiva: str
    detallada: str


class ChatResponse(BaseModel):
    conversacion_id: str
    mensaje_id: str
    respuesta: str
    citas: list[Cita]
    agente_usado: str
    agentes_activados: list[str] = []
    confianza: float
    latencia_ms: int
    perfil_aplicado: dict[str, Any]
    accion_propuesta: AccionPropuesta | None = None
    variantes_asesor: RespuestaAsesorVariantes | None = None
    advertencias: list[str] = []
    verificacion_numerica: dict[str, Any] = {}
    nivel_degradacion: int = 1
    modelo_usado: str
    razonamiento_orquestador: str | None = None


class ConfirmarAccionRequest(BaseModel):
    accion_id: str
    usuario_id: str
    confirmado: bool
    otp: str | None = None
    supervisor_aprueba: bool | None = None


class UndoRequest(BaseModel):
    accion_id: str
    usuario_id: str


class ExportData(BaseModel):
    usuario: dict[str, Any]
    conversaciones: list[dict[str, Any]]
    acciones: list[dict[str, Any]]
    audit_logs: list[dict[str, Any]]
    fecha_exportacion: datetime


class ModelCardSchema(BaseModel):
    version: str
    fecha_actualizacion: datetime
    modelo_base: str
    dataset_conocimiento_version: str
    metricas: dict[str, Any]
    limitaciones: str
    contacto_responsable: str
    componentes_ia: list[dict[str, Any]]
    politica_de_privacidad: str
    cumplimiento_regulatorio: list[str]
