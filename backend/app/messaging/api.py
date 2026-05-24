"""Endpoints REST de mensajería + webhooks.

Endpoints:
- POST /api/v1/agent/classify         clasificación bruta (sin RAG ni tono)
- POST /api/v1/agent/respond          respuesta inteligente completa (clasif + RAG + tono)
- POST /api/v1/agent/send              clasifica + responde + envía al canal
- POST /api/v1/messaging/whatsapp/webhook   webhook entrante Twilio
- POST /api/v1/messaging/telegram/webhook   webhook entrante Telegram
- GET  /api/v1/messaging/status        estado de las integraciones
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy import select

from ..api.deps import client_ip, db_session
from ..audit.hash_chain import write_audit
from ..brain.agent import responder as agent_responder
from ..brain.classifier import classify as brain_classify
from ..brain.schema import (
    AgentRespondInput,
    AgentRespondOutput,
    BrainOutput,
)
from ..models import Canal, Conversacion, Mensaje, Rol, Usuario
from .senders import send as channel_send, status as senders_status


router = APIRouter(prefix="/api/v1", tags=["agent"])


# ---- /agent/classify ---------------------------------------------------------

class ClassifyRequest(BaseModel):
    mensaje: str


@router.post("/agent/classify", response_model=BrainOutput)
async def classify_endpoint(req: ClassifyRequest) -> BrainOutput:
    """Devuelve solo la clasificación estructurada. Útil para debugging / dashboards."""
    return await brain_classify(req.mensaje)


# ---- /agent/respond ----------------------------------------------------------

_CANAL_AGENT_TO_BD = {
    "WHATSAPP": Canal.WHATSAPP,
    "WEB": Canal.WEB_CLIENTE,
    "TELEGRAM": Canal.WHATSAPP,   # mismo bucket — el canal real lo registra el audit
    "TEST": Canal.WEB_CLIENTE,
}


async def _persistir_y_quizas_escalar(
    req: AgentRespondInput,
    out: AgentRespondOutput,
    session: AsyncSession,
) -> dict:
    """Crea (o reusa) Conversación + Mensajes en BD para este intercambio del agent.
    Si el Brain detectó escalado o frustración alta, marca la conversación como
    pendiente para el cockpit del asesor.

    Devuelve metadata: {conversacion_id, usuario_id, escalado: bool}
    """
    # 1) Identificar al usuario: por teléfono (WhatsApp) si viene; sino, anónimo
    usuario: Usuario | None = None
    if req.usuario_telefono:
        digits = "".join(c for c in req.usuario_telefono if c.isdigit())[-10:]
        if digits:
            res = await session.execute(
                select(Usuario).where(Usuario.telefono.like(f"%{digits}%"))
            )
            usuario = res.scalars().first()

    # 2) Determinar canal BD
    canal_bd = _CANAL_AGENT_TO_BD.get(req.canal, Canal.WEB_CLIENTE)

    # 3) Reusar conversación activa (si existe) — última del usuario en este canal
    conv: Conversacion | None = None
    if usuario:
        res_conv = await session.execute(
            select(Conversacion)
            .where(Conversacion.usuario_id == usuario.id, Conversacion.canal == canal_bd)
            .order_by(Conversacion.ultima_actividad.desc())
            .limit(1)
        )
        conv = res_conv.scalars().first()
        # Si la conversación previa ya estaba RESUELTA, abrimos una nueva
        if conv and (conv.contexto or {}).get("estado_asesor") == "RESUELTO":
            conv = None

    if not conv and usuario:
        conv = Conversacion(usuario_id=usuario.id, canal=canal_bd)
        session.add(conv)
        await session.flush()

    if not conv:
        # Usuario anónimo: no persistimos (no hay con qué amarrar)
        return {"conversacion_id": None, "usuario_id": None, "escalado": False}

    # 4) Guardar mensajes USER + ASSISTANT
    msg_user = Mensaje(conversacion_id=conv.id, rol=Rol.USER, contenido=req.mensaje)
    session.add(msg_user)
    citas_dump = [c if isinstance(c, dict) else c.model_dump() for c in out.citas]
    msg_assist = Mensaje(
        conversacion_id=conv.id, rol=Rol.ASSISTANT, contenido=out.respuesta_final,
        citas=citas_dump,
        agente_usado=out.modelo_usado,
        confianza=out.clasificacion.confidence,
        latencia_ms=out.latencia_ms,
    )
    session.add(msg_assist)

    # 5) Auto-escalar si el Brain marcó la conversación
    ctx = dict(conv.contexto or {})
    escalado_ahora = False
    if out.requiere_escalado_humano and not ctx.get("escalado_a_asesor"):
        from datetime import datetime as _dt
        resumen = {
            "cliente_nombre": usuario.nombre,
            "cliente_tier": usuario.perfil_tier.value if usuario.perfil_tier else None,
            "ultimo_mensaje_cliente": req.mensaje[:500],
            "ultima_respuesta_saga": out.respuesta_final[:500],
            "categoria_brain": out.clasificacion.categoria,
            "intencion_brain": out.clasificacion.intencion,
            "sentimiento_brain": out.clasificacion.sentimiento,
            "urgencia_brain": out.clasificacion.urgencia,
            "confianza_brain": out.clasificacion.confidence,
        }
        ctx.update({
            "escalado_a_asesor": True,
            "escalado_en": _dt.utcnow().isoformat(),
            "estado_asesor": "PENDIENTE",
            "resumen_para_asesor": resumen,
            "auto_escalado_por_brain": True,
        })
        conv.contexto = ctx
        escalado_ahora = True
        # Mensaje sistema para que el cliente sepa que ya está en cola
        msg_sys = Mensaje(
            conversacion_id=conv.id,
            rol=Rol.ASSISTANT,
            contenido="✓ Tu caso quedó en cola para un asesor humano del banco. Te contactaremos por este mismo canal.",
            agente_usado="sistema_escalamiento_brain",
        )
        session.add(msg_sys)

    from datetime import datetime as _dt
    conv.ultima_actividad = _dt.utcnow()

    # Total de mensajes (después del flush)
    await session.flush()
    return {
        "conversacion_id": conv.id,
        "usuario_id": usuario.id,
        "escalado": escalado_ahora,
        "estado_asesor": ctx.get("estado_asesor") if ctx.get("escalado_a_asesor") else None,
    }


@router.post("/agent/respond", response_model=AgentRespondOutput)
async def respond_endpoint(
    req: AgentRespondInput,
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> AgentRespondOutput:
    """Pipeline completo: clasificación + RAG + tono. Persiste la conversación
    en BD y auto-escala a la bandeja del asesor si el Brain lo decide.
    """
    out = await agent_responder(req)
    meta = await _persistir_y_quizas_escalar(req, out, session)
    await write_audit(
        session, accion="AGENT_RESPOND",
        payload={
            "mensaje": req.mensaje, "canal": req.canal,
            "clasificacion": out.clasificacion.model_dump(),
            "respuesta": out.respuesta_final,
            "modelo_usado": out.modelo_usado,
            "accion_sugerida": out.accion_sugerida,
            "conversacion_id": meta.get("conversacion_id"),
            "escalado_a_asesor": meta.get("escalado"),
        },
        conversacion_id=meta.get("conversacion_id"),
        usuario_id=meta.get("usuario_id"),
        modelo_ia_usado=out.modelo_usado, ip_origen=ip,
    )
    return out


# ---- /agent/send -------------------------------------------------------------

class SendRequest(BaseModel):
    mensaje: str
    canal: str   # WHATSAPP | TELEGRAM
    destinatario: str   # WhatsApp: +57300xxxxxxx · Telegram: chat_id


@router.post("/agent/send")
async def send_endpoint(
    req: SendRequest,
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Pipeline completo + envío real (o simulado si no hay credenciales)."""
    agent_in = AgentRespondInput(
        mensaje=req.mensaje, canal=req.canal,
        usuario_telefono=req.destinatario if req.canal == "WHATSAPP" else None,
    )
    out = await agent_responder(agent_in)
    send_res = await channel_send(req.canal, req.destinatario, out.respuesta_final)
    await write_audit(
        session, accion="AGENT_SEND",
        payload={
            "mensaje_in": req.mensaje, "canal": req.canal, "to": req.destinatario,
            "clasificacion": out.clasificacion.model_dump(),
            "respuesta_enviada": out.respuesta_final,
            "envio_ok": send_res.ok, "simulated": send_res.simulated,
            "provider": send_res.provider, "sid": send_res.sid, "error": send_res.error,
        },
        usuario_id=None, modelo_ia_usado=out.modelo_usado, ip_origen=ip,
    )
    return {
        "clasificacion": out.clasificacion.model_dump(),
        "respuesta_enviada": out.respuesta_final,
        "envio": {
            "ok": send_res.ok, "canal": send_res.channel, "to": send_res.to,
            "provider": send_res.provider, "simulated": send_res.simulated,
            "sid": send_res.sid, "error": send_res.error,
        },
        "modelo_usado": out.modelo_usado,
        "latencia_ms": out.latencia_ms,
    }


# ---- Webhooks entrantes -------------------------------------------------------

@router.post("/messaging/whatsapp/webhook")
async def whatsapp_inbound(
    request: Request,
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Webhook entrante WhatsApp (Twilio).

    Twilio envía form-urlencoded con campos `From`, `Body`, etc.
    También aceptamos JSON `{from, body}` para tests.
    """
    try:
        payload = await request.json()
    except Exception:
        form = await request.form()
        payload = {k: v for k, v in form.items()}
    sender_raw = payload.get("From") or payload.get("from") or ""
    body = payload.get("Body") or payload.get("body") or ""
    if not sender_raw or not body:
        raise HTTPException(status_code=400, detail="Faltan campos 'From' y 'Body'")
    sender = sender_raw.replace("whatsapp:", "").strip()

    agent_in = AgentRespondInput(mensaje=body, canal="WHATSAPP", usuario_telefono=sender)
    out = await agent_responder(agent_in)
    send_res = await channel_send("WHATSAPP", sender, out.respuesta_final)
    await write_audit(
        session, accion="WHATSAPP_INBOUND",
        payload={
            "from": sender, "body": body,
            "clasificacion": out.clasificacion.model_dump(),
            "respuesta": out.respuesta_final, "envio_ok": send_res.ok,
            "simulated": send_res.simulated,
        },
        usuario_id=None, modelo_ia_usado=out.modelo_usado, ip_origen=ip,
    )
    return {
        "to": sender, "reply": out.respuesta_final,
        "clasificacion": out.clasificacion.model_dump(),
        "envio": {"ok": send_res.ok, "simulated": send_res.simulated, "sid": send_res.sid},
    }


@router.post("/messaging/telegram/webhook")
async def telegram_inbound(
    payload: dict = Body(...),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Webhook entrante Telegram.

    Telegram envía JSON con estructura:
    `{"update_id": ..., "message": {"chat": {"id": 123}, "text": "..."}}`
    """
    msg = payload.get("message") or payload.get("edited_message") or {}
    chat = msg.get("chat", {})
    chat_id = chat.get("id")
    text = msg.get("text", "")
    if not chat_id or not text:
        # Acepta updates sin texto (stickers, etc.) sin error
        return {"ok": True, "skipped": True}

    agent_in = AgentRespondInput(mensaje=text, canal="TELEGRAM")
    out = await agent_responder(agent_in)
    send_res = await channel_send("TELEGRAM", str(chat_id), out.respuesta_final)
    await write_audit(
        session, accion="TELEGRAM_INBOUND",
        payload={
            "from_chat_id": chat_id, "text": text,
            "clasificacion": out.clasificacion.model_dump(),
            "respuesta": out.respuesta_final, "envio_ok": send_res.ok,
            "simulated": send_res.simulated,
        },
        usuario_id=None, modelo_ia_usado=out.modelo_usado, ip_origen=ip,
    )
    return {
        "to": chat_id, "reply": out.respuesta_final,
        "envio": {"ok": send_res.ok, "simulated": send_res.simulated},
    }


@router.get("/messaging/status")
async def status_endpoint() -> dict[str, Any]:
    """Estado de las integraciones de mensajería."""
    return {
        **senders_status(),
        "test_endpoints": {
            "whatsapp": "POST /api/v1/messaging/whatsapp/webhook  (JSON: from, body)",
            "telegram": "POST /api/v1/messaging/telegram/webhook  (Telegram Update JSON)",
        },
    }
