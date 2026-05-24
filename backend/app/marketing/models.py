"""Modelos SQLAlchemy para los 5 datasets de marketing.

Mapean fielmente al archivo HAKATON.txt:
1. usuarios → MktUsuario
2. creditos → MktCredito
3. transacciones → MktTransaccion
4. pagos_mora → MktPagoMora
5. interacciones_digitales → MktInteraccionDigital

Se usa prefijo Mkt* para evitar colisión con el modelo Usuario de SAGA principal.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


def _uuid() -> str:
    return uuid.uuid4().hex[:16]


class MktUsuario(Base):
    """Dataset 1 — usuarios. Base maestra del cliente."""
    __tablename__ = "mkt_usuarios"

    cliente_id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    nombre: Mapped[str] = mapped_column(String(120))
    edad: Mapped[int] = mapped_column(Integer, index=True)
    genero: Mapped[str] = mapped_column(String(2), index=True)   # M / F / O
    ciudad: Mapped[str] = mapped_column(String(60), index=True)
    departamento: Mapped[str] = mapped_column(String(60))
    estrato: Mapped[int] = mapped_column(Integer, index=True)
    estado_civil: Mapped[str] = mapped_column(String(20))
    ocupacion: Mapped[str] = mapped_column(String(40), index=True)
    ingresos_mensuales: Mapped[float] = mapped_column(Float, index=True)
    antiguedad_cliente: Mapped[int] = mapped_column(Integer)
    segmento: Mapped[str] = mapped_column(String(20), index=True)   # PREMIUM / PERSONAL / JOVEN / SENIOR / PYME
    fecha_registro: Mapped[datetime] = mapped_column(DateTime)


class MktCredito(Base):
    """Dataset 2 — créditos. Información financiera principal."""
    __tablename__ = "mkt_creditos"

    credito_id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    cliente_id: Mapped[str] = mapped_column(ForeignKey("mkt_usuarios.cliente_id"), index=True)
    tipo_credito: Mapped[str] = mapped_column(String(20), index=True)   # CONSUMO / MICROCREDITO / TC
    monto_aprobado: Mapped[float] = mapped_column(Float)
    saldo_actual: Mapped[float] = mapped_column(Float)
    cuota_mensual: Mapped[float] = mapped_column(Float)
    tasa_interes: Mapped[float] = mapped_column(Float)
    plazo_meses: Mapped[int] = mapped_column(Integer)
    mora_dias: Mapped[int] = mapped_column(Integer, index=True)
    estado_credito: Mapped[str] = mapped_column(String(20), index=True)   # ACTIVO / CASTIGADO / CANCELADO
    fecha_desembolso: Mapped[datetime] = mapped_column(DateTime)


class MktTransaccion(Base):
    """Dataset 3 — transacciones. El más importante para comportamiento."""
    __tablename__ = "mkt_transacciones"

    transaccion_id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    cliente_id: Mapped[str] = mapped_column(ForeignKey("mkt_usuarios.cliente_id"), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, index=True)
    monto: Mapped[float] = mapped_column(Float)
    tipo_transaccion: Mapped[str] = mapped_column(String(20), index=True)   # COMPRA / RETIRO / PAGO / TRANSFERENCIA
    canal: Mapped[str] = mapped_column(String(20), index=True)              # APP / POS / WEB / CAJERO
    comercio: Mapped[str] = mapped_column(String(80), index=True)
    categoria: Mapped[str] = mapped_column(String(40), index=True)          # Supermercado, Gasolina, etc.
    ciudad: Mapped[str] = mapped_column(String(60))
    dispositivo: Mapped[str] = mapped_column(String(20))                    # Movil / Web / Fisico


class MktPagoMora(Base):
    """Dataset 4 — pagos y mora. Para riesgo y cobranza."""
    __tablename__ = "mkt_pagos_mora"

    pago_id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    cliente_id: Mapped[str] = mapped_column(ForeignKey("mkt_usuarios.cliente_id"), index=True)
    credito_id: Mapped[str] = mapped_column(ForeignKey("mkt_creditos.credito_id"), index=True)
    fecha_pago: Mapped[datetime] = mapped_column(DateTime, index=True)
    valor_pago: Mapped[float] = mapped_column(Float)
    pago_minimo: Mapped[bool] = mapped_column(Boolean, default=False)
    atraso_dias: Mapped[int] = mapped_column(Integer, default=0, index=True)
    promesa_pago: Mapped[bool] = mapped_column(Boolean, default=False)
    incumplio_promesa: Mapped[bool] = mapped_column(Boolean, default=False)
    estado_cartera: Mapped[str] = mapped_column(String(20), index=True)     # VIGENTE / MORA


class MktInteraccionDigital(Base):
    """Dataset 5 — interacciones digitales. Comportamiento omnicanal."""
    __tablename__ = "mkt_interacciones_digitales"

    evento_id: Mapped[str] = mapped_column(String(20), primary_key=True, default=_uuid)
    cliente_id: Mapped[str] = mapped_column(ForeignKey("mkt_usuarios.cliente_id"), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, index=True)
    canal: Mapped[str] = mapped_column(String(20), index=True)              # WEB / APP / CALL_CENTER
    accion: Mapped[str] = mapped_column(String(30), index=True)             # LOGIN / CONSULTA_SALDO / PAGO / SOLICITUD
    tiempo_sesion: Mapped[float] = mapped_column(Float)                     # segundos
    abandono: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[bool] = mapped_column(Boolean, default=False)
    dispositivo: Mapped[str] = mapped_column(String(20))                    # Android / iPhone / Web
