"""Endpoints del Trust Layer — confirmación / cancelación / undo de acciones."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..audit.hash_chain import write_audit
from ..config import settings
from ..models import Accion, EstadoAccion, NivelRiesgo, Usuario
from ..schemas import ConfirmarAccionRequest, UndoRequest
from ..tools import REGISTRY as TOOLS
from .deps import client_ip, db_session

router = APIRouter(prefix="/api/v1/acciones", tags=["acciones"])


@router.post("/{accion_id}/confirmar")
async def confirmar(
    accion_id: str,
    body: ConfirmarAccionRequest,
    request_ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict:
    res = await session.execute(select(Accion).where(Accion.id == accion_id))
    accion = res.scalars().first()
    if not accion:
        raise HTTPException(status_code=404, detail="Acción no encontrada")
    if accion.estado != EstadoAccion.PROPUESTA:
        raise HTTPException(status_code=409, detail=f"Acción en estado {accion.estado.value}, no puede confirmarse")

    res_u = await session.execute(select(Usuario).where(Usuario.id == body.usuario_id).options(selectinload(Usuario.productos)))
    usuario = res_u.scalars().first()
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    if not body.confirmado:
        accion.estado = EstadoAccion.CANCELADA
        await write_audit(
            session, accion="ACCION_CANCELADA",
            payload={"accion_id": accion.id, "tipo": accion.tipo, "motivo": "usuario rechazó preview"},
            conversacion_id=accion.conversacion_id, usuario_id=usuario.id, ip_origen=request_ip,
        )
        return {"estado": accion.estado.value, "mensaje": "Acción cancelada por el usuario"}

    # 2FA mock para riesgo alto
    if accion.nivel_riesgo == NivelRiesgo.ALTO:
        if not body.otp or body.otp != "123456":
            raise HTTPException(status_code=401, detail="OTP requerido para riesgo alto (use 123456 para demo)")
        if usuario.tipo.value == "ASESOR" and not body.supervisor_aprueba:
            raise HTTPException(status_code=403, detail="Asesor requiere aprobación de supervisor para riesgo alto")

    accion.confirmacion_recibida = True
    accion.estado = EstadoAccion.CONFIRMADA

    # ejecutar la tool
    tool_fn = TOOLS.get(accion.tipo)
    if not tool_fn:
        raise HTTPException(status_code=400, detail=f"Tool '{accion.tipo}' no registrada")

    perfil = {
        "nombre": usuario.nombre,
        "perfil_tier": usuario.perfil_tier.value if usuario.perfil_tier else None,
        "productos": [{"tipo": p.tipo, "numero_enmascarado": p.numero_enmascarado} for p in usuario.productos],
    }
    resultado = tool_fn(accion.parametros, perfil)
    accion.estado = EstadoAccion.EJECUTADA
    accion.executed_at = datetime.utcnow()
    accion.resultado = resultado

    await write_audit(
        session, accion="ACCION_EJECUTADA",
        payload={
            "accion_id": accion.id, "tipo": accion.tipo, "nivel_riesgo": accion.nivel_riesgo.value,
            "resultado": resultado, "preview_mostrado": accion.preview_mostrado,
        },
        conversacion_id=accion.conversacion_id, usuario_id=usuario.id, ip_origen=request_ip,
    )

    return {
        "estado": accion.estado.value,
        "resultado": resultado,
        "puede_deshacer_hasta": (datetime.utcnow() + timedelta(seconds=settings.undo_window_seconds)).isoformat(),
    }


@router.post("/undo")
async def deshacer(
    body: UndoRequest,
    request_ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict:
    res = await session.execute(select(Accion).where(Accion.id == body.accion_id))
    accion = res.scalars().first()
    if not accion:
        raise HTTPException(status_code=404, detail="Acción no encontrada")
    if accion.estado != EstadoAccion.EJECUTADA:
        raise HTTPException(status_code=409, detail=f"Solo se puede deshacer una acción EJECUTADA (actual: {accion.estado.value})")
    if accion.usuario_id != body.usuario_id:
        raise HTTPException(status_code=403, detail="No autorizado")

    if accion.executed_at:
        elapsed = (datetime.utcnow() - accion.executed_at).total_seconds()
        if elapsed > settings.undo_window_seconds:
            raise HTTPException(status_code=410, detail="Ventana de undo (5 min) expirada")

    accion.estado = EstadoAccion.DESHECHA
    accion.undone_at = datetime.utcnow()
    await write_audit(
        session, accion="ACCION_DESHECHA",
        payload={"accion_id": accion.id, "tipo": accion.tipo},
        conversacion_id=accion.conversacion_id, usuario_id=body.usuario_id, ip_origen=request_ip,
    )
    return {"estado": accion.estado.value, "deshecha_en": accion.undone_at.isoformat()}


@router.get("/{accion_id}")
async def detalle(accion_id: str, session: AsyncSession = Depends(db_session)) -> dict:
    res = await session.execute(select(Accion).where(Accion.id == accion_id))
    accion = res.scalars().first()
    if not accion:
        raise HTTPException(status_code=404, detail="Acción no encontrada")
    return {
        "id": accion.id,
        "tipo": accion.tipo,
        "nivel_riesgo": accion.nivel_riesgo.value,
        "estado": accion.estado.value,
        "preview": accion.preview_mostrado,
        "parametros": accion.parametros,
        "resultado": accion.resultado,
        "created_at": accion.created_at.isoformat(),
        "executed_at": accion.executed_at.isoformat() if accion.executed_at else None,
        "undone_at": accion.undone_at.isoformat() if accion.undone_at else None,
    }
