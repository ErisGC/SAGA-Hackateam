"""Tracker — actualiza el IntentSnapshot a partir de los eventos.

Cada vez que llega un evento (page_view, scroll, simulator_use, chat_query, ...)
o una pregunta al chat, recalculamos el perfil vivo de la sesión.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .intent import (
    CATALOGO_PRODUCTOS,
    detect_intent_from_text,
    detect_objections,
    match_product,
)
from .models import AIQuery, IntentSnapshot, VisitorEvent, VisitorSession


SIM_VALUE_PESOS = {
    "PAGE_VIEW": 0.05,
    "SCROLL": 0.03,
    "SIMULATOR_USE": 0.25,
    "CTA_CLICK": 0.15,
    "CHAT_OPEN": 0.10,
    "CHAT_MESSAGE": 0.20,
    "FORM_FOCUS": 0.30,
    "ABANDON": -0.20,
}


async def recompute_intent(session: AsyncSession, session_id: str) -> IntentSnapshot:
    """Reescribe IntentSnapshot a partir de eventos + keyword entrada + queries del chat."""
    res = await session.execute(
        select(VisitorSession).where(VisitorSession.session_id == session_id)
        .options(selectinload(VisitorSession.intent))
    )
    sess = res.scalars().first()
    if not sess:
        raise ValueError(f"sesión {session_id} no existe")

    res_ev = await session.execute(
        select(VisitorEvent).where(VisitorEvent.session_id == session_id)
    )
    eventos = res_ev.scalars().all()

    res_q = await session.execute(
        select(AIQuery).where(AIQuery.session_id == session_id)
    )
    queries_chat = res_q.scalars().all()

    # Texto agregado para el clasificador: keyword entrada + comercios/categorías de eventos + queries
    blob_partes: list[str] = []
    if sess.keyword_entrada:
        blob_partes.append(sess.keyword_entrada)
    for e in eventos:
        if e.pagina:
            blob_partes.append(e.pagina.replace("-", " ").replace("/", " "))
        md = e.metadata_json or {}
        if isinstance(md, dict):
            for v in md.values():
                if isinstance(v, str):
                    blob_partes.append(v)
    for q in queries_chat:
        blob_partes.append(q.query)
    blob = " ".join(blob_partes)

    intent_principal, scores = detect_intent_from_text(blob)
    objeciones = detect_objections(blob)

    # Sensibilidad al precio: si hay objeciones de cuota o aparecen señales BAJA_CUOTA
    sensibilidad = 0.3
    if "cuota_alta" in objeciones or "BAJA_CUOTA" in scores:
        sensibilidad = 0.85
    if "TC_PREMIUM" in scores or intent_principal == "TC_PREMIUM":
        sensibilidad = 0.2

    # Score de intención: suma ponderada de tipos de evento
    score_eventos = sum(SIM_VALUE_PESOS.get(e.tipo, 0.0) for e in eventos)
    score_chat = 0.15 * len(queries_chat)
    intencion_score = min(1.0, score_eventos + score_chat)
    if sess.abandonada and not sess.convertida:
        intencion_score = max(0.0, intencion_score - 0.2)

    # Segmento estimado: usa señales explícitas + intent
    if intent_principal == "TC_PREMIUM" or "PREMIUM" in blob.upper():
        segmento = "PREMIUM"
    elif intent_principal == "ESTUDIANTES" or "estudiante" in blob.lower():
        segmento = "JOVEN"
    elif intent_principal == "INDEPENDIENTES":
        segmento = "PYME"
    elif intent_principal in ("CDT", "AHORRO"):
        segmento = "SENIOR"
    else:
        segmento = "PERSONAL"

    producto, razonamiento_match = match_product(intent_principal, sensibilidad, segmento)
    razonamiento = (
        f"Keyword='{sess.keyword_entrada or '(directo)'}'; intent={intent_principal} "
        f"scores={scores}; objeciones={objeciones}; "
        f"eventos={dict(Counter(e.tipo for e in eventos))}; "
        f"queries_chat={len(queries_chat)}; sensib_precio={sensibilidad:.2f}; "
        f"intencion_score={intencion_score:.2f}; match: {razonamiento_match}."
    )

    canal = "WHATSAPP" if any(e.tipo == "FORM_FOCUS" for e in eventos) else "WEB"

    snap = sess.intent
    if snap is None:
        snap = IntentSnapshot(session_id=session_id, interes_principal=intent_principal)
        session.add(snap)
    snap.interes_principal = intent_principal
    snap.objeciones = objeciones
    snap.sensibilidad_precio = round(sensibilidad, 3)
    snap.intencion_score = round(intencion_score, 3)
    snap.segmento_estimado = segmento
    snap.producto_recomendado = producto
    snap.canal_preferido = canal
    snap.razonamiento = razonamiento
    snap.actualizado_en = datetime.utcnow()
    return snap
