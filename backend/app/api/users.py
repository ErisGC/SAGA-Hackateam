"""Endpoints de gestión de usuarios + cumplimiento Habeas Data."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..audit.hash_chain import write_audit
from ..models import (
    Accion,
    AuditLog,
    Conversacion,
    Mensaje,
    Producto,
    Usuario,
)
from ..schemas import ExportData, PerfilUsuario
from .deps import client_ip, db_session

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("", response_model=list[PerfilUsuario])
async def listar_usuarios(session: AsyncSession = Depends(db_session)) -> list[PerfilUsuario]:
    res = await session.execute(select(Usuario).options(selectinload(Usuario.productos)))
    usuarios = res.scalars().all()
    out: list[PerfilUsuario] = []
    for u in usuarios:
        out.append(
            PerfilUsuario(
                id=u.id,
                nombre=u.nombre,
                tipo=u.tipo.value,
                perfil_tier=u.perfil_tier.value if u.perfil_tier else None,
                nivel_experiencia=u.nivel_experiencia.value if u.nivel_experiencia else None,
                telefono=u.telefono,
                ciudad=u.ciudad,
                productos=[
                    {"tipo": p.tipo, "numero_enmascarado": p.numero_enmascarado, "datos": p.datos}
                    for p in u.productos
                ],
            )
        )
    return out


@router.get("/{usuario_id}", response_model=PerfilUsuario)
async def obtener_usuario(usuario_id: str, session: AsyncSession = Depends(db_session)) -> PerfilUsuario:
    res = await session.execute(
        select(Usuario).where(Usuario.id == usuario_id).options(selectinload(Usuario.productos))
    )
    u = res.scalars().first()
    if not u:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return PerfilUsuario(
        id=u.id,
        nombre=u.nombre,
        tipo=u.tipo.value,
        perfil_tier=u.perfil_tier.value if u.perfil_tier else None,
        nivel_experiencia=u.nivel_experiencia.value if u.nivel_experiencia else None,
        telefono=u.telefono,
        ciudad=u.ciudad,
        productos=[
            {"tipo": p.tipo, "numero_enmascarado": p.numero_enmascarado, "datos": p.datos}
            for p in u.productos
        ],
    )


@router.get("/{usuario_id}/export", response_model=ExportData)
async def exportar_datos(usuario_id: str, session: AsyncSession = Depends(db_session)) -> ExportData:
    """Portabilidad de datos en JSON (Ley 1581 art. 8)."""
    res = await session.execute(
        select(Usuario).where(Usuario.id == usuario_id).options(selectinload(Usuario.productos))
    )
    u = res.scalars().first()
    if not u:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    res_conv = await session.execute(
        select(Conversacion).where(Conversacion.usuario_id == usuario_id).options(selectinload(Conversacion.mensajes))
    )
    convs = res_conv.scalars().all()

    res_act = await session.execute(select(Accion).where(Accion.usuario_id == usuario_id))
    acciones = res_act.scalars().all()

    res_log = await session.execute(select(AuditLog).where(AuditLog.usuario_id == usuario_id))
    logs = res_log.scalars().all()

    return ExportData(
        usuario={
            "id": u.id, "nombre": u.nombre, "tipo": u.tipo.value, "telefono": u.telefono,
            "email": u.email, "ciudad": u.ciudad,
            "perfil_tier": u.perfil_tier.value if u.perfil_tier else None,
            "nivel_experiencia": u.nivel_experiencia.value if u.nivel_experiencia else None,
            "consentimientos": u.consentimientos,
            "productos": [{"tipo": p.tipo, "numero_enmascarado": p.numero_enmascarado} for p in u.productos],
        },
        conversaciones=[
            {
                "id": c.id, "canal": c.canal.value,
                "iniciada_en": c.iniciada_en.isoformat(),
                "ultima_actividad": c.ultima_actividad.isoformat(),
                "mensajes": [
                    {
                        "rol": m.rol.value, "contenido": m.contenido,
                        "citas": m.citas, "agente_usado": m.agente_usado,
                        "confianza": m.confianza, "timestamp": m.timestamp.isoformat(),
                    } for m in c.mensajes
                ],
            } for c in convs
        ],
        acciones=[
            {
                "id": a.id, "tipo": a.tipo, "nivel_riesgo": a.nivel_riesgo.value,
                "estado": a.estado.value, "parametros": a.parametros, "resultado": a.resultado,
                "created_at": a.created_at.isoformat(),
                "executed_at": a.executed_at.isoformat() if a.executed_at else None,
            } for a in acciones
        ],
        audit_logs=[
            {
                "id": l.id, "accion": l.accion, "timestamp": l.timestamp.isoformat(),
                "modelo_ia_usado": l.modelo_ia_usado, "hash_actual": l.hash_actual,
            } for l in logs
        ],
        fecha_exportacion=datetime.utcnow(),
    )


@router.delete("/{usuario_id}/forget")
async def derecho_al_olvido(usuario_id: str, request_obj_ip: str = Depends(client_ip),
                            session: AsyncSession = Depends(db_session)) -> Response:
    """Derecho al olvido — Ley 1581. Elimina todos los datos del usuario excepto el audit log
    que queda pero anonimiza al usuario (cumplimiento regulatorio prevalece sobre eliminación)."""
    res = await session.execute(select(Usuario).where(Usuario.id == usuario_id))
    u = res.scalars().first()
    if not u:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    nombre_antes = u.nombre
    # eliminar conversaciones (cascade elimina mensajes), productos, acciones
    await session.execute(delete(Conversacion).where(Conversacion.usuario_id == usuario_id))
    await session.execute(delete(Producto).where(Producto.usuario_id == usuario_id))
    await session.execute(delete(Accion).where(Accion.usuario_id == usuario_id))
    # anonimizar audit logs (no eliminar — regulación requiere conservar)
    res_logs = await session.execute(select(AuditLog).where(AuditLog.usuario_id == usuario_id))
    for l in res_logs.scalars().all():
        l.usuario_id = None
        l.payload = {"anonimizado": True, "razon": "Derecho al olvido Ley 1581"}
    await session.delete(u)
    await write_audit(
        session,
        accion="DERECHO_AL_OLVIDO_EJECUTADO",
        payload={"usuario_eliminado": nombre_antes, "fecha": datetime.utcnow().isoformat()},
        ip_origen=request_obj_ip,
    )
    return Response(status_code=204)
