"""Endpoint principal de chat — orquesta RAG + multi-agente + Trust Layer."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..agents.orchestrator import orquestador
from ..audit.hash_chain import write_audit
from ..models import Accion, Canal, Conversacion, EstadoAccion, Mensaje, NivelRiesgo, Rol, Usuario
from ..schemas import AccionPropuesta, ChatRequest, ChatResponse
from ..trust.risk import clasificar as clasificar_riesgo, generar_preview
from .deps import client_ip, db_session

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    request_ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> ChatResponse:
    res = await session.execute(
        select(Usuario).where(Usuario.id == req.usuario_id).options(selectinload(Usuario.productos))
    )
    usuario = res.scalars().first()
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    perfil = {
        "nombre": usuario.nombre,
        "tipo": usuario.tipo.value,
        "perfil_tier": usuario.perfil_tier.value if usuario.perfil_tier else None,
        "nivel_experiencia": usuario.nivel_experiencia.value if usuario.nivel_experiencia else None,
        "ciudad": usuario.ciudad,
        "productos": [{"tipo": p.tipo, "numero_enmascarado": p.numero_enmascarado} for p in usuario.productos],
    }

    # Conversación
    if req.conversacion_id:
        res_conv = await session.execute(select(Conversacion).where(Conversacion.id == req.conversacion_id))
        conv = res_conv.scalars().first()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversación no encontrada")
        conv.ultima_actividad = datetime.utcnow()
    else:
        conv = Conversacion(usuario_id=usuario.id, canal=Canal(req.canal))
        session.add(conv)
        await session.flush()

    # Mensaje USER
    msg_user = Mensaje(conversacion_id=conv.id, rol=Rol.USER, contenido=req.mensaje)
    session.add(msg_user)
    await session.flush()

    # Orquestar
    result = await orquestador.responder(req.mensaje, perfil, req.canal)

    # Mensaje ASSISTANT
    msg_assist = Mensaje(
        conversacion_id=conv.id,
        rol=Rol.ASSISTANT,
        contenido=result.respuesta,
        citas=[c.model_dump() for c in result.citas],
        agente_usado=result.agente_principal,
        confianza=result.confianza,
        latencia_ms=result.latencia_ms,
    )
    session.add(msg_assist)
    await session.flush()

    # Acción propuesta — registrar como PROPUESTA si aplica
    accion_propuesta: AccionPropuesta | None = None
    if result.accion_sugerida:
        tool = result.accion_sugerida["tool"]
        clasif = clasificar_riesgo(tool, {}, usuario_tipo=usuario.tipo.value)
        preview = generar_preview(tool, {}, perfil)
        accion = Accion(
            conversacion_id=conv.id,
            usuario_id=usuario.id,
            tipo=tool,
            parametros={},
            nivel_riesgo=NivelRiesgo(clasif.nivel),
            estado=EstadoAccion.PROPUESTA,
            preview_mostrado=preview,
        )
        session.add(accion)
        await session.flush()
        accion_propuesta = AccionPropuesta(
            id=accion.id,
            tipo=tool,
            nivel_riesgo=clasif.nivel,
            parametros={},
            preview=preview,
            requiere_2fa=clasif.requiere_2fa,
            requiere_supervisor=clasif.requiere_supervisor,
        )

    # Audit log
    await write_audit(
        session,
        accion="CHAT_RESPONDIDO",
        payload={
            "input": req.mensaje,
            "canal": req.canal,
            "perfil": perfil,
            "respuesta": result.respuesta,
            "agente_principal": result.agente_principal,
            "agentes_activados": result.agentes_activados,
            "citas": [c.model_dump() for c in result.citas],
            "confianza": result.confianza,
            "verificacion_numerica": result.verificacion_numerica,
            "razonamiento": result.razonamiento,
            "out_of_scope": result.out_of_scope,
            "injection_detectada": result.injection_detectada,
            "accion_sugerida": result.accion_sugerida,
            "nivel_degradacion": result.nivel_degradacion,
        },
        conversacion_id=conv.id,
        usuario_id=usuario.id,
        modelo_ia_usado=result.llm.model,
        version=result.llm.version,
        costo_estimado_usd=result.llm.cost_usd,
        ip_origen=request_ip,
    )

    return ChatResponse(
        conversacion_id=conv.id,
        mensaje_id=msg_assist.id,
        respuesta=result.respuesta,
        citas=result.citas,
        agente_usado=result.agente_principal,
        agentes_activados=result.agentes_activados,
        confianza=result.confianza,
        latencia_ms=result.latencia_ms,
        perfil_aplicado=perfil,
        accion_propuesta=accion_propuesta,
        variantes_asesor=result.variantes_asesor,
        advertencias=result.advertencias,
        verificacion_numerica=result.verificacion_numerica,
        nivel_degradacion=result.nivel_degradacion,
        modelo_usado=result.llm.model,
        razonamiento_orquestador=result.razonamiento,
    )


@router.get("/conversaciones/{conversacion_id}")
async def historial(conversacion_id: str, session: AsyncSession = Depends(db_session)) -> dict:
    res = await session.execute(
        select(Conversacion).where(Conversacion.id == conversacion_id).options(selectinload(Conversacion.mensajes))
    )
    conv = res.scalars().first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")
    return {
        "id": conv.id,
        "canal": conv.canal.value,
        "contexto": conv.contexto or {},
        "mensajes": [
            {
                "id": m.id, "rol": m.rol.value, "contenido": m.contenido,
                "citas": m.citas, "agente_usado": m.agente_usado,
                "confianza": m.confianza, "timestamp": m.timestamp.isoformat(),
            }
            for m in conv.mensajes
        ],
    }


# ============================================================================
# Persistencia + escalamiento humano (cliente → asesor)
# ============================================================================

@router.get("/conversaciones/usuario/{usuario_id}/ultima")
async def ultima_conversacion(
    usuario_id: str,
    canal: str = "WEB_CLIENTE",
    session: AsyncSession = Depends(db_session),
) -> dict:
    """Devuelve la conversación más reciente del usuario en el canal indicado.

    Usado por la web cliente al recargar para reanudar el chat en lugar de
    arrancar de cero. Devuelve `{"conversacion": null}` si no hay historial.
    """
    try:
        canal_enum = Canal(canal)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Canal inválido: {canal}")

    res = await session.execute(
        select(Conversacion)
        .where(Conversacion.usuario_id == usuario_id, Conversacion.canal == canal_enum)
        .order_by(Conversacion.ultima_actividad.desc())
        .options(selectinload(Conversacion.mensajes))
        .limit(1)
    )
    conv = res.scalars().first()
    if not conv:
        return {"conversacion": None}
    return {
        "conversacion": {
            "id": conv.id,
            "canal": conv.canal.value,
            "iniciada_en": conv.iniciada_en.isoformat(),
            "ultima_actividad": conv.ultima_actividad.isoformat(),
            "contexto": conv.contexto or {},
            "mensajes": [
                {
                    "id": m.id, "rol": m.rol.value, "contenido": m.contenido,
                    "citas": m.citas or [], "agente_usado": m.agente_usado,
                    "confianza": m.confianza, "timestamp": m.timestamp.isoformat(),
                }
                for m in conv.mensajes
            ],
        }
    }


@router.post("/conversaciones/{conversacion_id}/escalar")
async def escalar_a_asesor(
    conversacion_id: str,
    request_ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict:
    """Marca una conversación como escalada a un asesor humano.

    Guarda en `conversacion.contexto`:
      - escalado_a_asesor: True
      - escalado_en: ISO timestamp
      - resumen_para_asesor: último mensaje + contexto del cliente
      - estado_asesor: "PENDIENTE" | "EN_ATENCION" | "RESUELTO"
    """
    res = await session.execute(
        select(Conversacion).where(Conversacion.id == conversacion_id).options(
            selectinload(Conversacion.mensajes), selectinload(Conversacion.usuario)
        )
    )
    conv = res.scalars().first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")

    ctx = dict(conv.contexto or {})
    if ctx.get("escalado_a_asesor"):
        return {"ok": True, "ya_escalado": True, "conversacion_id": conv.id, "estado_asesor": ctx.get("estado_asesor", "PENDIENTE")}

    # Construir resumen automático del caso para el asesor
    msgs_user = [m for m in conv.mensajes if m.rol == Rol.USER]
    msgs_bot = [m for m in conv.mensajes if m.rol == Rol.ASSISTANT]
    ultimo_user = msgs_user[-1].contenido if msgs_user else ""
    ultimo_bot = msgs_bot[-1].contenido if msgs_bot else ""
    resumen = {
        "cliente_nombre": conv.usuario.nombre if conv.usuario else "Cliente",
        "cliente_tier": conv.usuario.perfil_tier.value if (conv.usuario and conv.usuario.perfil_tier) else None,
        "total_mensajes": len(conv.mensajes),
        "ultimo_mensaje_cliente": ultimo_user[:500],
        "ultima_respuesta_saga": ultimo_bot[:500],
    }

    ctx.update({
        "escalado_a_asesor": True,
        "escalado_en": datetime.utcnow().isoformat(),
        "estado_asesor": "PENDIENTE",
        "resumen_para_asesor": resumen,
    })
    conv.contexto = ctx
    conv.ultima_actividad = datetime.utcnow()
    await session.flush()

    # Mensaje sistema en la conversación para que el cliente vea la confirmación
    msg_sys = Mensaje(
        conversacion_id=conv.id,
        rol=Rol.ASSISTANT,
        contenido="✓ Tu caso fue escalado a un asesor humano del banco. Te responderá por este mismo chat en cuanto tome el caso.",
        agente_usado="sistema_escalamiento",
    )
    session.add(msg_sys)

    await write_audit(
        session, accion="ESCALAMIENTO_ASESOR",
        payload={"resumen": resumen, "conversacion_id": conv.id},
        conversacion_id=conv.id, usuario_id=conv.usuario_id, ip_origen=request_ip,
    )

    return {"ok": True, "conversacion_id": conv.id, "estado_asesor": "PENDIENTE", "resumen": resumen}


@router.get("/escaladas")
async def listar_escaladas(
    estado: str = "PENDIENTE",
    asesor_id: str | None = None,
    session: AsyncSession = Depends(db_session),
) -> list[dict]:
    """Lista conversaciones escaladas. Filtros opcionales:
    - estado: PENDIENTE | EN_ATENCION | RESUELTO (default PENDIENTE)
    - asesor_id: filtra por el asesor que tomó el caso
    """
    res = await session.execute(
        select(Conversacion)
        .options(selectinload(Conversacion.mensajes), selectinload(Conversacion.usuario))
        .order_by(Conversacion.ultima_actividad.desc())
    )
    out = []
    for conv in res.scalars().all():
        ctx = conv.contexto or {}
        if not ctx.get("escalado_a_asesor"):
            continue
        if ctx.get("estado_asesor") != estado:
            continue
        if asesor_id and ctx.get("asesor_asignado") != asesor_id:
            continue
        out.append({
            "id": conv.id,
            "canal": conv.canal.value,
            "cliente_id": conv.usuario_id,
            "cliente_nombre": conv.usuario.nombre if conv.usuario else "",
            "cliente_tier": conv.usuario.perfil_tier.value if (conv.usuario and conv.usuario.perfil_tier) else None,
            "ultima_actividad": conv.ultima_actividad.isoformat(),
            "escalado_en": ctx.get("escalado_en"),
            "estado_asesor": ctx.get("estado_asesor"),
            "asesor_asignado": ctx.get("asesor_asignado"),
            "resumen": ctx.get("resumen_para_asesor", {}),
            "total_mensajes": len(conv.mensajes),
        })
    return out


@router.post("/conversaciones/{conversacion_id}/tomar")
async def tomar_caso(
    conversacion_id: str,
    payload: dict,
    request_ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict:
    """El asesor toma el caso. payload: {asesor_id: str}"""
    asesor_id = payload.get("asesor_id")
    if not asesor_id:
        raise HTTPException(status_code=400, detail="Falta asesor_id en el payload")

    res = await session.execute(select(Conversacion).where(Conversacion.id == conversacion_id))
    conv = res.scalars().first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")

    ctx = dict(conv.contexto or {})
    if not ctx.get("escalado_a_asesor"):
        raise HTTPException(status_code=400, detail="Esta conversación no está escalada")
    ctx["estado_asesor"] = "EN_ATENCION"
    ctx["asesor_asignado"] = asesor_id
    ctx["tomado_en"] = datetime.utcnow().isoformat()
    conv.contexto = ctx
    conv.ultima_actividad = datetime.utcnow()

    # Mensaje sistema visible para el cliente
    msg_sys = Mensaje(
        conversacion_id=conv.id,
        rol=Rol.ASSISTANT,
        contenido="👤 Un asesor humano del banco se acaba de unir al chat. En breve te responde personalmente.",
        agente_usado="sistema_escalamiento",
    )
    session.add(msg_sys)

    await write_audit(
        session, accion="ASESOR_TOMA_CASO",
        payload={"asesor_id": asesor_id, "conversacion_id": conv.id},
        conversacion_id=conv.id, usuario_id=conv.usuario_id, ip_origen=request_ip,
    )
    return {"ok": True, "conversacion_id": conv.id, "estado_asesor": "EN_ATENCION", "asesor_asignado": asesor_id}


@router.post("/conversaciones/{conversacion_id}/asesor-reply")
async def asesor_reply(
    conversacion_id: str,
    payload: dict,
    request_ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict:
    """Asesor humano escribe en la conversación del cliente.
    payload: {asesor_id: str, mensaje: str, cerrar_caso?: bool}
    """
    asesor_id = payload.get("asesor_id")
    texto = (payload.get("mensaje") or "").strip()
    cerrar = bool(payload.get("cerrar_caso"))
    if not asesor_id or not texto:
        raise HTTPException(status_code=400, detail="Faltan asesor_id o mensaje")

    res = await session.execute(select(Conversacion).where(Conversacion.id == conversacion_id))
    conv = res.scalars().first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")

    ctx = dict(conv.contexto or {})
    if not ctx.get("escalado_a_asesor"):
        raise HTTPException(status_code=400, detail="Esta conversación no está escalada")
    if ctx.get("asesor_asignado") and ctx.get("asesor_asignado") != asesor_id:
        raise HTTPException(status_code=403, detail="La conversación está asignada a otro asesor")
    # Si nadie la había tomado, este asesor la toma implícitamente
    if not ctx.get("asesor_asignado"):
        ctx["asesor_asignado"] = asesor_id
        ctx["estado_asesor"] = "EN_ATENCION"
        ctx["tomado_en"] = datetime.utcnow().isoformat()

    # Guardar el mensaje del asesor como ASSISTANT con tag agente_usado="asesor_humano:{id}"
    msg = Mensaje(
        conversacion_id=conv.id,
        rol=Rol.ASSISTANT,
        contenido=texto,
        agente_usado=f"asesor_humano:{asesor_id}",
    )
    session.add(msg)

    if cerrar:
        ctx["estado_asesor"] = "RESUELTO"
        ctx["resuelto_en"] = datetime.utcnow().isoformat()
        msg_close = Mensaje(
            conversacion_id=conv.id,
            rol=Rol.ASSISTANT,
            contenido="✓ El asesor cerró el caso. Si necesitas algo más, escribe de nuevo y SAGA te atiende.",
            agente_usado="sistema_escalamiento",
        )
        session.add(msg_close)

    conv.contexto = ctx
    conv.ultima_actividad = datetime.utcnow()

    await write_audit(
        session, accion="ASESOR_REPLY",
        payload={"asesor_id": asesor_id, "mensaje": texto, "cerrar_caso": cerrar},
        conversacion_id=conv.id, usuario_id=conv.usuario_id, ip_origen=request_ip,
    )
    return {"ok": True, "conversacion_id": conv.id, "estado_asesor": ctx["estado_asesor"]}
