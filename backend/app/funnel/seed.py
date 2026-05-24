"""Seed sintético del funnel — simula 500 sesiones con queries reales.

Inspirado en patrones reales de búsqueda bancaria en Colombia. Esto da material
para que el dashboard de Marketing Intelligence arranque con data inmediatamente.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .intent import detect_intent_from_text, is_question_an_objection, match_product
from .models import AIQuery, IntentSnapshot, Lead, VisitorEvent, VisitorSession

SEED = 2026

KEYWORDS_ENTRADA = [
    "mejor tarjeta para viajar en colombia",
    "tarjeta sin cuota de manejo",
    "tarjeta de credito sin cuota",
    "tarjeta para acumular millas",
    "tarjeta platinum requisitos",
    "tarjeta primera vez estudiante",
    "credito de libre inversion",
    "credito para freelancers",
    "credito sin nomina",
    "tarjeta de credito para independientes",
    "cdt mejor tasa colombia",
    "supercdt serfinanza",
    "ahorrar a corto plazo",
    "cuanto rinde un cdt a 360 dias",
    "cuenta de ahorros que mas rinde",
    "credito hipotecario joven profesional",
    "app banco serfinanza",
    "como ingresar a serfinanza virtual",
    "que tarjeta aprueba mas facil",
    "tarjeta sin requisitos para jovenes",
    "credito vivienda primera vez",
]

PREGUNTAS_CHAT = [
    # Viajes / millas
    "Cuál es la mejor tarjeta para viajar a Europa?",
    "Cuántas millas dan por cada compra?",
    "Tienen sala VIP en aeropuertos?",
    "La tarjeta funciona en el exterior?",
    "Cuánto pagaré por las millas Avianca?",
    # Cuota / baja cuota
    "Hay tarjeta sin cuota de manejo?",
    "La cuota de manejo es muy alta para mí",
    "Cuánto cuesta la Gold al mes?",
    "Cómo evito pagar cuota de manejo?",
    "Hay alguna gratis?",
    # Estudiantes / primera tarjeta
    "Soy estudiante puedo aplicar?",
    "Es mi primera tarjeta cuál me recomiendan?",
    "Sin historial crediticio me aprueban?",
    # Independientes
    "Soy freelancer me aprueban?",
    "Trabajo por mi cuenta sirve?",
    "Soy mototaxista, tengo opción?",
    "Aprueban Rappi y Didi?",
    # Premium
    "Cómo califico a la Platinum?",
    "Qué beneficios da la Platinum?",
    "La Black es solo para empresarios?",
    # Requisitos / aprobación
    "Cuántos requisitos piden?",
    "Tienen muchos requisitos?",
    "Datacrédito afecta?",
    "Por qué me rechazan?",
    # CDT / Ahorro
    "Cuánto rinde un CDT de 10 millones?",
    "Tasa del SuperCDT?",
    "Mejor opción para ahorrar a un año?",
    "Cuánto dan a 360 días?",
    # Objeciones específicas
    "Es muy caro el crédito",
    "La tasa de interés es muy alta",
    "Me da miedo endeudarme",
    "Es seguro?",
    # Sin cobertura (gaps GEO)
    "Tienen seguro de mascotas?",
    "Hay tarjeta con beneficios en restaurantes Bogotá?",
    "Cuál tarjeta es buena para gamers?",
    "Hipoteca para extranjeros?",
    "Tienen cripto?",
    "Tarjeta verde para inversiones sostenibles?",
]


CIUDADES = ["Barranquilla", "Bogotá", "Medellín", "Cali", "Cartagena", "Bucaramanga"]
DISPOSITIVOS = ["mobile-android", "mobile-ios", "desktop", "tablet"]
UTM_SOURCES = ["google", "facebook", "tiktok", "instagram", "direct", "chatgpt", None]


async def already_seeded(session: AsyncSession) -> bool:
    res = await session.execute(select(func.count()).select_from(VisitorSession))
    return (res.scalar() or 0) >= 200


async def seed_funnel(session: AsyncSession, n_sesiones: int = 500) -> None:
    rng = random.Random(SEED + 1)
    ahora = datetime.utcnow()

    sesiones: list[VisitorSession] = []
    events: list[VisitorEvent] = []
    queries: list[AIQuery] = []
    snapshots: list[IntentSnapshot] = []
    leads: list[Lead] = []

    for i in range(n_sesiones):
        kw = rng.choice(KEYWORDS_ENTRADA)
        ts_inicio = ahora - timedelta(seconds=rng.randint(0, 30 * 86400))
        intent_kw, _ = detect_intent_from_text(kw)
        sess = VisitorSession(
            keyword_entrada=kw,
            referer=rng.choice(["https://google.com", "https://chatgpt.com", "https://facebook.com", None]),
            ubicacion=rng.choice(CIUDADES),
            dispositivo=rng.choice(DISPOSITIVOS),
            user_agent="Mozilla/5.0 (synthetic)",
            utm_source=rng.choice(UTM_SOURCES),
            utm_campaign=rng.choice(["jovenes_2026", "viajes_q2", "credito_freelance", None]),
            click_id=f"cid-{rng.randint(10000,99999)}" if rng.random() < 0.4 else None,
            iniciada_en=ts_inicio,
            ultima_actividad=ts_inicio + timedelta(minutes=rng.randint(1, 25)),
        )
        sesiones.append(sess)

    session.add_all(sesiones)
    await session.flush()

    for sess in sesiones:
        # genera 3-12 eventos por sesión
        n_ev = rng.randint(3, 12)
        for _ in range(n_ev):
            tipo = rng.choices(
                ["PAGE_VIEW", "SCROLL", "SIMULATOR_USE", "CTA_CLICK", "CHAT_OPEN", "FORM_FOCUS", "ABANDON"],
                weights=[40, 25, 8, 12, 8, 5, 2],
            )[0]
            paginas = [
                "/tarjetas/clasica", "/tarjetas/gold", "/tarjetas/platinum",
                "/creditos/libre-inversion", "/cdt/supercdt", "/ahorro",
                "/app/registro", "/blog/viajes-millas", "/landing",
            ]
            events.append(VisitorEvent(
                session_id=sess.session_id,
                tipo=tipo,
                pagina=rng.choice(paginas),
                timestamp=sess.iniciada_en + timedelta(seconds=rng.randint(5, 1500)),
                metadata_json={},
            ))
            if tipo == "ABANDON":
                sess.abandonada = True
                break

        # 1-3 queries de chat por sesión (algunas)
        if rng.random() < 0.55:
            n_q = rng.randint(1, 3)
            for _ in range(n_q):
                q_text = rng.choice(PREGUNTAS_CHAT)
                intent_q, _ = detect_intent_from_text(q_text)
                # Marca gaps GEO: si la query trata de temas sin cobertura, tiene_contenido=False
                gaps = ["seguro de mascotas", "gamers", "extranjeros", "cripto", "verde"]
                tiene = not any(g in q_text.lower() for g in gaps)
                queries.append(AIQuery(
                    session_id=sess.session_id,
                    query=q_text,
                    intent_detectado=intent_q,
                    es_objecion=is_question_an_objection(q_text),
                    tiene_contenido=tiene,
                    timestamp=sess.iniciada_en + timedelta(seconds=rng.randint(60, 1200)),
                ))

    session.add_all(events)
    session.add_all(queries)
    await session.flush()

    # Genera snapshots
    for sess in sesiones:
        # texto agregado para clasificar el intent
        blob = (sess.keyword_entrada or "") + " " + " ".join(
            q.query for q in queries if q.session_id == sess.session_id
        )
        intent_p, _ = detect_intent_from_text(blob)
        sensibilidad = 0.7 if any("cuota" in (q.query or "").lower() for q in queries if q.session_id == sess.session_id) else 0.4
        n_ev = sum(1 for e in events if e.session_id == sess.session_id)
        intencion = min(1.0, n_ev * 0.07 + (0.2 if not sess.abandonada else 0))
        if intent_p == "TC_PREMIUM":
            segm = "PREMIUM"
        elif intent_p == "ESTUDIANTES":
            segm = "JOVEN"
        elif intent_p == "INDEPENDIENTES":
            segm = "PYME"
        else:
            segm = "PERSONAL"
        producto, razon = match_product(intent_p, sensibilidad, segm)
        snapshots.append(IntentSnapshot(
            session_id=sess.session_id,
            interes_principal=intent_p,
            objeciones=[],
            sensibilidad_precio=sensibilidad,
            intencion_score=intencion,
            segmento_estimado=segm,
            producto_recomendado=producto,
            canal_preferido="WEB",
            razonamiento=f"[seed] kw='{sess.keyword_entrada}' intent={intent_p} {razon}",
            actualizado_en=sess.ultima_actividad,
        ))
    session.add_all(snapshots)
    await session.flush()

    # 25% se convierten en leads
    for sess in sesiones:
        if rng.random() < 0.25:
            sess.convertida = True
            leads.append(Lead(
                session_id=sess.session_id,
                nombre=rng.choice(["Natalia Pérez", "Andrés Gómez", "Camila Ruiz",
                                    "Sebastián Martínez", "Valentina Castro", "Daniel López"]),
                telefono=f"+57300{rng.randint(1000000,9999999)}",
                email=f"lead{rng.randint(1000,9999)}@example.com",
                canal_preferido="WHATSAPP",
                consentimientos={"habeas_data": True, "marketing": rng.random() < 0.6},
                creado_en=sess.ultima_actividad,
                es_cliente_existente=rng.random() < 0.22,
                cliente_mkt_id=f"C{rng.randint(0,999):05d}" if rng.random() < 0.22 else None,
                estado=rng.choice(["NUEVO", "CONTACTADO", "INTERESADO"]),
            ))
    session.add_all(leads)
    await session.flush()
