"""Webhook mock de WhatsApp (Twilio sandbox).

Permite probar el flujo completo cliente → WhatsApp sin necesitar Twilio configurado.
En producción se conecta con la URL del webhook de Twilio.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..agents.orchestrator import orquestador
from ..audit.hash_chain import write_audit
from ..models import Canal, Conversacion, Mensaje, Rol, Usuario
from .deps import client_ip, db_session

router = APIRouter(prefix="/api/v1/whatsapp", tags=["whatsapp"])


@router.post("/webhook")
async def whatsapp_webhook(
    request: Request,
    request_ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict:
    """Acepta un payload tipo Twilio: From=whatsapp:+57..., Body=texto.
    También soporta JSON {'from': '+57...', 'body': 'texto'} para pruebas.
    """
    payload: dict = {}
    try:
        payload = await request.json()
    except Exception:
        form = await request.form()
        payload = {"From": form.get("From"), "Body": form.get("Body")}

    sender = payload.get("from") or payload.get("From") or ""
    body = payload.get("body") or payload.get("Body") or ""
    if not sender or not body:
        raise HTTPException(status_code=400, detail="Faltan 'from' y 'body'")

    # buscar usuario por teléfono (extrae los últimos 10 dígitos)
    digits = "".join(c for c in sender if c.isdigit())[-10:]
    res = await session.execute(select(Usuario).where(Usuario.telefono.like(f"%{digits}%")))
    usuario = res.scalars().first()
    if not usuario:
        return {"reply": "Hola, no encontré tu número en nuestros registros. ¿Podrías verificar tu identidad en la app?"}

    perfil = {
        "nombre": usuario.nombre,
        "tipo": usuario.tipo.value,
        "perfil_tier": usuario.perfil_tier.value if usuario.perfil_tier else None,
    }

    # Conversación de WhatsApp (reusar la activa si existe)
    res_conv = await session.execute(
        select(Conversacion).where(Conversacion.usuario_id == usuario.id, Conversacion.canal == Canal.WHATSAPP).order_by(Conversacion.ultima_actividad.desc())
    )
    conv = res_conv.scalars().first()
    if not conv:
        conv = Conversacion(usuario_id=usuario.id, canal=Canal.WHATSAPP)
        session.add(conv)
        await session.flush()

    msg_user = Mensaje(conversacion_id=conv.id, rol=Rol.USER, contenido=body)
    session.add(msg_user)

    result = await orquestador.responder(body, perfil, "WHATSAPP")
    msg_assist = Mensaje(
        conversacion_id=conv.id, rol=Rol.ASSISTANT, contenido=result.respuesta,
        citas=[c.model_dump() for c in result.citas], agente_usado=result.agente_principal,
        confianza=result.confianza, latencia_ms=result.latencia_ms,
    )
    session.add(msg_assist)
    await write_audit(
        session, accion="CHAT_WHATSAPP",
        payload={"from": sender, "body": body, "respuesta": result.respuesta,
                 "agente_principal": result.agente_principal},
        conversacion_id=conv.id, usuario_id=usuario.id,
        modelo_ia_usado=result.llm.model, version=result.llm.version,
        costo_estimado_usd=result.llm.cost_usd, ip_origen=request_ip,
    )

    return {
        "to": sender,
        "reply": result.respuesta,
        "citas": [c.model_dump() for c in result.citas],
        "accion_sugerida": result.accion_sugerida,
        "agente_usado": result.agente_principal,
        "confianza": result.confianza,
    }
