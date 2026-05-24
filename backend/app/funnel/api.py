"""Endpoints REST del funnel.

Públicos (sin auth — landing del banco):
- POST /api/v1/funnel/session         crear sesión anónima
- POST /api/v1/funnel/track            registrar evento
- POST /api/v1/funnel/chat             chat pre-login con detección de intent
- POST /api/v1/funnel/recommend        AI Matching → mejor producto
- POST /api/v1/funnel/identify         capturar datos PII → crear Lead

Privados (ASESOR/ADMIN — dashboard marketing):
- GET  /api/v1/funnel/sessions
- GET  /api/v1/funnel/intelligence/top-questions
- GET  /api/v1/funnel/intelligence/top-objections
- GET  /api/v1/funnel/intelligence/geo-opportunities
- POST /api/v1/funnel/intelligence/generate-faq
- POST /api/v1/funnel/whatsapp-followup
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..api.deps import client_ip, db_session
from ..audit.hash_chain import write_audit
from ..marketing.access import require_asesor_o_admin
from ..rag.retriever import retriever
from .geo import (
    generate_faq_snippet,
    geo_opportunities,
    top_objections,
    top_questions,
)
from .identity import resolve_identity
from .intent import (
    CATALOGO_PRODUCTOS,
    detect_intent_from_text,
    is_question_an_objection,
    match_product,
)
from .models import AIQuery, GEOContent, Lead, VisitorEvent, VisitorSession
from .tracker import recompute_intent


router = APIRouter(prefix="/api/v1/funnel", tags=["funnel"])


# ============== Públicos (landing) =====================

class CreateSessionRequest(BaseModel):
    keyword_entrada: str | None = None
    referer: str | None = None
    ubicacion: str | None = None
    dispositivo: str | None = None
    user_agent: str | None = None
    utm_source: str | None = None
    utm_campaign: str | None = None
    click_id: str | None = None


@router.post("/session")
async def crear_sesion(
    req: CreateSessionRequest,
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    s = VisitorSession(**req.model_dump())
    session.add(s)
    await session.flush()
    return {"session_id": s.session_id, "iniciada_en": s.iniciada_en.isoformat()}


class TrackEventRequest(BaseModel):
    session_id: str
    tipo: str
    pagina: str | None = None
    valor: float | None = None
    metadata: dict[str, Any] = {}


@router.post("/track")
async def track_evento(
    req: TrackEventRequest,
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(select(VisitorSession).where(VisitorSession.session_id == req.session_id))
    sess = res.scalars().first()
    if not sess:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")
    sess.ultima_actividad = datetime.utcnow()
    if req.tipo == "ABANDON":
        sess.abandonada = True

    event = VisitorEvent(
        session_id=req.session_id,
        tipo=req.tipo,
        pagina=req.pagina,
        valor=req.valor,
        metadata_json=req.metadata,
    )
    session.add(event)
    await session.flush()
    snap = await recompute_intent(session, req.session_id)
    return {
        "ok": True,
        "intent": {
            "interes_principal": snap.interes_principal,
            "objeciones": snap.objeciones,
            "sensibilidad_precio": snap.sensibilidad_precio,
            "intencion_score": snap.intencion_score,
            "segmento_estimado": snap.segmento_estimado,
            "producto_recomendado": snap.producto_recomendado,
            "razonamiento": snap.razonamiento,
        },
    }


class FunnelChatRequest(BaseModel):
    session_id: str
    mensaje: str = Field(..., min_length=1, max_length=500)


@router.post("/chat")
async def chat_funnel(
    req: FunnelChatRequest,
    session: AsyncSession = Depends(db_session),
):
    """Chat pre-login. Detecta intent, devuelve respuesta corta y next-best-action."""
    res = await session.execute(select(VisitorSession).where(VisitorSession.session_id == req.session_id))
    sess = res.scalars().first()
    if not sess:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")

    intent_principal, _ = detect_intent_from_text(req.mensaje)
    es_objecion = is_question_an_objection(req.mensaje)

    # Verifica si hay contenido oficial relevante en el KB
    if not retriever.chunks:
        retriever.build()
    chunks, meta = retriever.retrieve(req.mensaje, top_k=3)
    tiene_contenido = meta["passed_threshold"]

    # Registra la pregunta
    q = AIQuery(
        session_id=req.session_id,
        query=req.mensaje,
        intent_detectado=intent_principal,
        es_objecion=es_objecion,
        tiene_contenido=tiene_contenido,
    )
    session.add(q)

    # Registra evento CHAT_MESSAGE
    session.add(VisitorEvent(
        session_id=req.session_id,
        tipo="CHAT_MESSAGE",
        metadata_json={"intent": intent_principal, "es_objecion": es_objecion},
    ))
    await session.flush()
    snap = await recompute_intent(session, req.session_id)

    # Respuesta breve y orientada a conversión
    producto = CATALOGO_PRODUCTOS.get(snap.producto_recomendado or "", {})
    if intent_principal == "VIAJES_MILLAS":
        respuesta = (
            "👋 Veo que te interesan los viajes. ¿Te interesa más acumular millas "
            "o evitar cuota de manejo alta? Cuéntame y te muestro la mejor opción."
        )
    elif intent_principal == "BAJA_CUOTA":
        respuesta = (
            "Tenemos opciones con cuota desde $18.500 al mes. ¿Es tu primera tarjeta "
            "o ya tienes alguna con otro banco?"
        )
    elif intent_principal == "INDEPENDIENTES":
        respuesta = (
            "Sí, aprobamos a independientes y freelancers. Evaluamos por movimientos "
            "transaccionales, no por nómina. ¿Quieres simular?"
        )
    elif intent_principal == "TC_PREMIUM":
        respuesta = (
            "Te puedo mostrar la Platinum: sala VIP ilimitada, concierge 24/7, seguro internacional "
            "USD 100.000. Cuota $39.900 que se exonera con facturación mayor a $3M/mes."
        )
    elif es_objecion:
        respuesta = (
            "Entiendo, déjame mostrarte opciones más flexibles. ¿Cuál es tu principal preocupación: "
            "el costo de la cuota, los requisitos, o los intereses?"
        )
    elif producto:
        respuesta = (
            f"Por lo que me cuentas, creo que la opción que mejor se ajusta es "
            f"<b>{producto['nombre']}</b>. {producto.get('ventaja_diferencial','')}. "
            "¿Quieres que te muestre si calificas?"
        )
    else:
        respuesta = (
            "Cuéntame un poco más: ¿buscas una tarjeta, un crédito, una cuenta de ahorros "
            "o quieres invertir en CDT?"
        )

    next_best_action = "OFRECER_SIMULADOR" if snap.intencion_score < 0.5 else "PEDIR_DATOS"

    return {
        "respuesta": respuesta,
        "intent_detectado": intent_principal,
        "es_objecion": es_objecion,
        "tiene_contenido_oficial": tiene_contenido,
        "producto_recomendado": snap.producto_recomendado,
        "intencion_score": snap.intencion_score,
        "next_best_action": next_best_action,
    }


@router.post("/recommend")
async def recommend(
    session_id: str,
    session: AsyncSession = Depends(db_session),
):
    """AI Matching Engine — devuelve el mejor producto para la sesión."""
    res = await session.execute(
        select(VisitorSession).where(VisitorSession.session_id == session_id)
        .options(selectinload(VisitorSession.intent))
    )
    sess = res.scalars().first()
    if not sess:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")
    snap = sess.intent
    if not snap:
        snap = await recompute_intent(session, session_id)
    prod_id = snap.producto_recomendado or "TARJETA_CLASICA"
    producto = CATALOGO_PRODUCTOS.get(prod_id, CATALOGO_PRODUCTOS["TARJETA_CLASICA"])
    return {
        "session_id": session_id,
        "producto_id": prod_id,
        "producto": producto,
        "intencion_score": snap.intencion_score,
        "segmento_estimado": snap.segmento_estimado,
        "razonamiento": snap.razonamiento,
    }


# ----------------------------------------------------------------------------
# Recomendador directo (sin requerir sesión de visitante)
# ----------------------------------------------------------------------------
class RecommendDirectRequest(BaseModel):
    """Inputs simplificados para el cockpit del asesor / página /recomendador."""
    ingresos_mensuales: int = Field(..., ge=0, description="Ingresos mensuales del cliente en COP")
    intent: str = Field("CREDITO_CONSUMO", description="Intent principal: VIAJES_MILLAS, TC_PREMIUM, TC_BASICA, CREDITO_CONSUMO, CDT, AHORRO, INDEPENDIENTES, ESTUDIANTES, BAJA_CUOTA")
    sensibilidad_precio: float = Field(0.4, ge=0.0, le=1.0, description="0=indiferente, 1=muy sensible a precio")
    segmento: str = Field("MEDIO", description="ENTRY | MEDIO | PREMIUM")
    es_independiente: bool = False


@router.post("/recommend-direct")
async def recommend_direct(req: RecommendDirectRequest) -> dict:
    """AI Matching Engine — versión directa para cockpit del asesor.

    Recibe perfil simplificado (ingresos, intent, sensibilidad, segmento) y
    devuelve el mejor producto del catálogo + alternativas. NO requiere sesión
    de visitante anónimo (a diferencia de /recommend).
    """
    intent_efectivo = req.intent
    # Si el cliente es independiente, agregar ese matiz al intent (overrides)
    if req.es_independiente and req.intent in ("CREDITO_CONSUMO", "TC_BASICA"):
        intent_efectivo = "INDEPENDIENTES"

    prod_id, razonamiento = match_product(intent_efectivo, req.sensibilidad_precio, req.segmento)
    producto = CATALOGO_PRODUCTOS.get(prod_id, CATALOGO_PRODUCTOS["TARJETA_CLASICA"])

    # Verificación de aptitud por ingresos
    apto = req.ingresos_mensuales >= producto["perfil_min_ingresos"]
    razonamiento_apto = (
        f"Cliente apto: ingresos ${req.ingresos_mensuales:,} ≥ mínimo ${producto['perfil_min_ingresos']:,}"
        if apto else
        f"⚠ Ingresos ${req.ingresos_mensuales:,} por debajo del mínimo ${producto['perfil_min_ingresos']:,} — considerar alternativa"
    )

    # Alternativas: otros productos del catálogo donde el cliente sí califica
    alternativas = []
    for pid, p in CATALOGO_PRODUCTOS.items():
        if pid == prod_id:
            continue
        if req.ingresos_mensuales >= p["perfil_min_ingresos"]:
            alternativas.append({
                "producto_id": pid,
                "nombre": p["nombre"],
                "descripcion": p["descripcion"],
                "cuota_manejo_cop": p["cuota_manejo_cop"],
                "ventaja_diferencial": p["ventaja_diferencial"],
            })
    # Limitar a 3 alternativas, ordenadas por cuota de manejo (ascendente)
    alternativas = sorted(alternativas, key=lambda a: a["cuota_manejo_cop"])[:3]

    return {
        "recomendacion_principal": {
            "producto_id": prod_id,
            "nombre": producto["nombre"],
            "descripcion": producto["descripcion"],
            "ventaja_diferencial": producto["ventaja_diferencial"],
            "cuota_manejo_cop": producto["cuota_manejo_cop"],
            "perfil_min_ingresos": producto["perfil_min_ingresos"],
            "apto": apto,
        },
        "razonamiento_matching": razonamiento,
        "razonamiento_aptitud": razonamiento_apto,
        "alternativas": alternativas,
        "input_normalizado": {
            "ingresos_mensuales": req.ingresos_mensuales,
            "intent_efectivo": intent_efectivo,
            "sensibilidad_precio": req.sensibilidad_precio,
            "segmento": req.segmento,
            "es_independiente": req.es_independiente,
        },
    }


@router.get("/catalogo")
async def catalogo_productos() -> dict:
    """Devuelve el catálogo completo de productos para que la UI lo muestre."""
    return {"productos": [
        {"producto_id": pid, **p} for pid, p in CATALOGO_PRODUCTOS.items()
    ]}


class IdentifyRequest(BaseModel):
    session_id: str
    nombre: str
    telefono: str | None = None
    email: str | None = None
    canal_preferido: str = "WHATSAPP"
    acepta_habeas_data: bool = True
    acepta_marketing: bool = False


@router.post("/identify")
async def identify(
    req: IdentifyRequest,
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    """Captura datos PII + Identity Resolution + crea Lead."""
    res = await session.execute(
        select(VisitorSession).where(VisitorSession.session_id == req.session_id)
        .options(selectinload(VisitorSession.intent))
    )
    sess = res.scalars().first()
    if not sess:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")
    if not req.acepta_habeas_data:
        raise HTTPException(status_code=400, detail="Se requiere aceptar tratamiento de datos (Ley 1581)")

    es_existente, cliente_id, extra = await resolve_identity(
        session, telefono=req.telefono, email=req.email
    )

    lead = Lead(
        session_id=req.session_id,
        nombre=req.nombre,
        telefono=req.telefono,
        email=req.email,
        canal_preferido=req.canal_preferido,
        consentimientos={
            "habeas_data": req.acepta_habeas_data,
            "marketing": req.acepta_marketing,
            "fecha": datetime.utcnow().isoformat(),
        },
        es_cliente_existente=es_existente,
        cliente_mkt_id=cliente_id,
    )
    session.add(lead)
    sess.convertida = True
    await session.flush()

    await write_audit(
        session,
        accion="LEAD_CAPTURADO",
        payload={
            "session_id": req.session_id, "lead_id": lead.id, "nombre": req.nombre,
            "es_cliente_existente": es_existente, "cliente_mkt_id": cliente_id,
        },
        usuario_id=None,
        ip_origen=ip,
    )

    snap = sess.intent
    return {
        "lead_id": lead.id,
        "es_cliente_existente": es_existente,
        "cliente_mkt_id": cliente_id,
        "datos_enriquecidos": extra,
        "producto_recomendado": snap.producto_recomendado if snap else None,
        "siguiente_paso": "ENVIAR_WHATSAPP_FOLLOWUP",
    }


# ============== Privados (asesor/admin) ====================

@router.get("/sessions")
async def listar_sesiones(
    limit: int = 50,
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(
        select(VisitorSession).options(selectinload(VisitorSession.intent))
        .order_by(VisitorSession.ultima_actividad.desc()).limit(limit)
    )
    out = []
    for s in res.scalars().all():
        snap = s.intent
        out.append({
            "session_id": s.session_id,
            "keyword_entrada": s.keyword_entrada,
            "utm_source": s.utm_source,
            "ubicacion": s.ubicacion,
            "dispositivo": s.dispositivo,
            "iniciada_en": s.iniciada_en.isoformat(),
            "ultima_actividad": s.ultima_actividad.isoformat(),
            "abandonada": s.abandonada,
            "convertida": s.convertida,
            "intent": {
                "interes_principal": snap.interes_principal if snap else None,
                "intencion_score": snap.intencion_score if snap else 0,
                "producto_recomendado": snap.producto_recomendado if snap else None,
                "segmento_estimado": snap.segmento_estimado if snap else None,
            } if snap else None,
        })
    return {"total": len(out), "sesiones": out}


@router.get("/intelligence/top-questions")
async def get_top_questions(
    limit: int = 10,
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    return {"questions": await top_questions(session, limit=limit)}


@router.get("/intelligence/top-objections")
async def get_top_objections(
    limit: int = 10,
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    return {"objections": await top_objections(session, limit=limit)}


@router.get("/intelligence/geo-opportunities")
async def get_geo_opportunities(
    limit: int = 15,
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    return {"oportunidades": await geo_opportunities(session, limit=limit)}


class GenerateFAQRequest(BaseModel):
    pregunta: str
    intent_objetivo: str = "GENERAL"


@router.post("/intelligence/generate-faq")
async def post_generate_faq(
    req: GenerateFAQRequest,
    ip: str = Depends(client_ip),
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    content = await generate_faq_snippet(session, req.pregunta, req.intent_objetivo)
    await write_audit(
        session, accion="GEO_FAQ_GENERADO",
        payload={"pregunta": req.pregunta, "intent": req.intent_objetivo, "geo_id": content.id},
        usuario_id=user.id, ip_origen=ip,
    )
    return {
        "id": content.id, "pregunta": content.pregunta, "respuesta": content.respuesta,
        "intent_objetivo": content.intent_objetivo, "keywords": content.keywords,
        "generado_por": content.generado_por,
    }


@router.get("/intelligence/geo-content")
async def listar_geo_content(
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(select(GEOContent).order_by(GEOContent.creado_en.desc()).limit(50))
    return {"contenido": [
        {
            "id": c.id, "pregunta": c.pregunta, "respuesta": c.respuesta,
            "intent_objetivo": c.intent_objetivo, "keywords": c.keywords,
            "publicado": c.publicado, "creado_en": c.creado_en.isoformat(),
        }
        for c in res.scalars().all()
    ]}


class WhatsappFollowupRequest(BaseModel):
    session_id: str | None = None
    lead_id: str | None = None


@router.post("/whatsapp-followup")
async def whatsapp_followup(
    req: WhatsappFollowupRequest,
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    """Genera el mensaje de seguimiento contextual para WhatsApp.

    En producción, este endpoint dispararía Twilio; aquí devuelve el mensaje
    que se enviaría.
    """
    sess: VisitorSession | None = None
    lead: Lead | None = None
    if req.lead_id:
        r = await session.execute(select(Lead).where(Lead.id == req.lead_id))
        lead = r.scalars().first()
        if lead:
            r2 = await session.execute(
                select(VisitorSession).where(VisitorSession.session_id == lead.session_id)
                .options(selectinload(VisitorSession.intent))
            )
            sess = r2.scalars().first()
    elif req.session_id:
        r = await session.execute(
            select(VisitorSession).where(VisitorSession.session_id == req.session_id)
            .options(selectinload(VisitorSession.intent))
        )
        sess = r.scalars().first()
        r2 = await session.execute(select(Lead).where(Lead.session_id == req.session_id))
        lead = r2.scalars().first()
    if not sess:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")

    snap = sess.intent
    nombre = lead.nombre if lead else "amigo"
    producto = CATALOGO_PRODUCTOS.get(snap.producto_recomendado or "TARJETA_CLASICA")
    mensaje = (
        f"Hola {nombre} 👋\n\n"
        f"Vimos que estabas buscando *{snap.interes_principal.replace('_',' ').lower() if snap else 'productos del banco'}* "
        f"esta semana en nuestra web.\n\n"
        f"Te recomendamos: *{producto['nombre']}*\n"
        f"• {producto.get('ventaja_diferencial','')}\n"
        f"• Cuota: ${producto.get('cuota_manejo_cop',0):,} COP/mes\n\n"
        f"¿Quieres que te ayude a verificar si calificas? Responde 'SÍ' a este chat."
    )
    return {
        "to": lead.telefono if lead else None,
        "lead_id": lead.id if lead else None,
        "mensaje": mensaje,
        "producto": producto,
        "motivo": "Recuperación de abandono — followup contextual",
    }
