"""Agente conversacional inteligente.

Pipeline:
1. Brain classifier produce el JSON estructurado (categoria, intencion, sentimiento, urgencia, …)
2. Si la intención exige información oficial → RAG sobre los 4 PDFs del banco
3. Adapta el tono según sentimiento + urgencia
4. Detecta acciones del Trust Layer (bloqueo tarjeta, generar extracto, etc.)
5. Devuelve respuesta lista para enviar al canal (WhatsApp / Telegram / Web)
"""
from __future__ import annotations

import time
from typing import Any

from ..promotions.catalog import (
    buscar_promos,
    formato_corto,
    inferir_categoria,
    promos_para_tier,
    promos_por_categoria,
)
from ..rag.retriever import retriever
from .classifier import classify, get_brain_provider
from .schema import AgentRespondInput, AgentRespondOutput, BrainOutput


# Intenciones que disparan acción del Trust Layer (mapeo brain→tool)
INTENT_TO_TOOL: dict[str, str] = {
    "perdida_tarjeta": "bloqueo_tarjeta",
    "bloqueo_tarjeta": "bloqueo_tarjeta",
    "generacion_extracto": "generar_extracto",
    "debito_automatico": "radicar_debito_automatico",
    "simulacion_cdt": "simulador_cdt",
}

# Intenciones que requieren escalado humano
INTENTS_ESCALADO = {"queja_reclamo", "reporte_fraude"}


# Modificadores de tono por sentimiento
TONE_PREFIX: dict[str, str] = {
    "frustracion": "Entiendo tu frustración y lamento la demora. ",
    "ansiedad": "Tranquilo, te ayudo paso a paso. ",
    "enojo": "Lamento mucho que estés pasando esto. Vamos a resolverlo. ",
    "gratitud": "¡Con gusto! ",
    "alegria": "¡Excelente! ",
    "neutral": "",
}

URGENCY_SUFFIX: dict[str, str] = {
    "alta": "\n\n⏰ Estoy priorizando tu caso por urgencia alta.",
    "media": "",
    "baja": "",
}


def _enrich_with_rag(mensaje: str, classification: BrainOutput) -> tuple[str, list[dict]]:
    """Si la intención requiere data verificable del banco, agrega contexto del RAG."""
    if not retriever.chunks:
        retriever.build()
    chunks, meta = retriever.retrieve(mensaje, top_k=3)
    if not meta["passed_threshold"] or not chunks:
        return classification.respuesta_optima, []

    citas: list[dict] = []
    bloques: list[str] = []
    for rc in chunks[:3]:
        citas.append({
            "documento": rc.chunk.documento_nombre_amigable,
            "seccion": rc.chunk.seccion or "",
            "pagina": rc.chunk.pagina,
            "fragmento": rc.chunk.contenido[:200].strip(),
            "score": round(rc.score, 4),
        })
        bloques.append(rc.chunk.contenido[:300])

    # Para intenciones de consulta agregamos el contexto al final si el respuesta_optima es genérica
    respuesta_base = classification.respuesta_optima
    if classification.intencion in (
        "consulta_requisitos", "consulta_tasa", "consulta_extracto",
        "consulta_rendimiento", "registro_app", "actualizacion_datos",
        "consulta_cupo", "pago_minimo", "pago_total",
    ):
        contexto = " ".join(bloques)[:400]
        if classification.confidence < 0.85:   # si el modelo no es tan confiado, prioriza RAG
            respuesta_base = (
                respuesta_base.strip()
                + " "
                + "Información oficial: "
                + contexto.strip()[:300]
            )
    return respuesta_base, citas


def _build_action(classification: BrainOutput) -> dict | None:
    tool = INTENT_TO_TOOL.get(classification.intencion)
    if not tool:
        return None
    return {
        "tool": tool,
        "razonamiento_brain": (
            f"Intent={classification.intencion} · urgencia={classification.urgencia} "
            f"· sentimiento={classification.sentimiento}"
        ),
    }


def _format_for_channel(text: str, canal: str) -> str:
    """Ajusta formato según canal (WhatsApp permite *negrita*, Telegram Markdown)."""
    if canal == "TELEGRAM":
        # Markdown V2 de Telegram requiere escape de caracteres especiales
        return text
    if canal == "WHATSAPP":
        # WhatsApp soporta *bold*, _italic_, ~strike~, ```mono```
        return text
    return text


INTENT_TO_CATEGORIA_PROMO = {
    "promocion_supermercado": "supermercado",
    "promocion_restaurante": "restaurante",
    "promocion_viajes": "viajes",
    "promocion_electronica": "electronica",
    "promocion_entretenimiento": "entretenimiento",
}

# Categorías del mensaje original donde es razonable sugerir promos proactivamente
PROACTIVE_PROMO_FROM_CATEGORIA = {
    # cuando habla de viajes (intent VIAJES_MILLAS u otro), sugerimos promos viajes
    "tarjeta": None,   # No proactivo en queries genéricas de tarjeta
}


def _format_promos_list(promos, max_n: int = 5) -> str:
    lines = []
    for p in promos[:max_n]:
        lines.append(f"• {formato_corto(p)}")
    return "\n".join(lines)


def _resolve_tier(req: AgentRespondInput) -> str | None:
    """Si el contexto de la sesión / historial revela un tier, lo usamos."""
    for m in req.historial[-6:]:
        c = (m.get("contenido") or "").upper()
        for t in ("PLATINUM", "GOLD", "CLASICA"):
            if t in c:
                return t
    txt = req.mensaje.upper()
    for t in ("PLATINUM", "GOLD", "CLASICA"):
        if t in txt:
            return t
    return None


def _build_promo_response(req: AgentRespondInput, classification: BrainOutput) -> tuple[str, list[dict]]:
    """Construye una respuesta concreta de promociones desde el catálogo."""
    tier = _resolve_tier(req)
    intent = classification.intencion

    # Caso 1: intent específico (promocion_supermercado, promocion_viajes…)
    cat_promo = INTENT_TO_CATEGORIA_PROMO.get(intent)
    if cat_promo:
        promos = promos_por_categoria(cat_promo, tier=tier)
    elif intent == "consulta_promocion":
        # Si en el texto se nombra el comercio o categoría, inferir
        cat_inf = inferir_categoria(req.mensaje)
        if cat_inf:
            promos = promos_por_categoria(cat_inf, tier=tier)
        else:
            # general: top 5 más relevantes para su tier
            promos = promos_para_tier(tier)[:8]
    else:
        promos = []

    if not promos:
        return ("Por el momento no encontré promociones que apliquen a tu tarjeta y categoría. "
                "Puedes ver todas las vigentes en la App Serfinanza → menú 'Beneficios y Promos'.", [])

    intro = "🎁 Estas son las promociones vigentes"
    if tier:
        intro += f" para tu tarjeta *{tier.title()}*"
    if cat_promo or inferir_categoria(req.mensaje):
        cat_inf = cat_promo or inferir_categoria(req.mensaje)
        intro += f" en *{cat_inf}*"
    intro += ":\n\n"

    cuerpo = _format_promos_list(promos, max_n=6)
    suffix = "\n\n¿Quieres detalle de alguna en particular?"
    # Citas a la fuente oficial
    citas = [{
        "documento": "Beneficios y Promociones Serfinanza",
        "seccion": "Catálogo vigente (Mayo–Junio 2026)",
        "pagina": 0,
        "fragmento": "Información actualizada desde bancoserfinanza.com/beneficios-y-promociones/",
        "score": 1.0,
    }]
    return intro + cuerpo + suffix, citas


def _maybe_proactive_promo_hint(req: AgentRespondInput, classification: BrainOutput) -> str:
    """Si el mensaje habla de algo con promo asociada, agregamos un hint discreto al final."""
    if classification.categoria == "promociones":
        return ""
    # Mensaje sobre viajes / electrónica / restaurantes y el cliente no preguntó por promo
    cat_inferida = inferir_categoria(req.mensaje)
    if not cat_inferida:
        return ""
    tier = _resolve_tier(req)
    promos = promos_por_categoria(cat_inferida, tier=tier)
    if not promos:
        return ""
    top = promos[0]
    return (
        f"\n\n💡 De paso: hoy tenemos *{top.comercio} — {top.titulo}*"
        f" vigente para tarjeta {'/'.join(top.tiers_aplica)}. "
        f"Si te interesa, dime *'promociones'* y te las muestro todas."
    )


async def responder(req: AgentRespondInput) -> AgentRespondOutput:
    """Función principal del agente."""
    t0 = time.time()
    classification = await classify(req.mensaje)

    # Si la consulta es de promociones, armamos la respuesta directamente desde el catálogo
    if classification.categoria == "promociones":
        respuesta_base, citas = _build_promo_response(req, classification)
    else:
        respuesta_base, citas = _enrich_with_rag(req.mensaje, classification)

    prefix = TONE_PREFIX.get(classification.sentimiento, "")
    suffix = URGENCY_SUFFIX.get(classification.urgencia, "")
    respuesta_final = (prefix + respuesta_base).strip() + suffix

    # Sugerencia proactiva de promo si aplica (solo si no es ya consulta de promo)
    respuesta_final += _maybe_proactive_promo_hint(req, classification)

    # cierre conversacional natural según urgencia
    if classification.urgencia != "alta" and not respuesta_final.endswith(("?", "!", ".")):
        respuesta_final += "."

    if classification.intencion in INTENTS_ESCALADO:
        respuesta_final += "\n\nVoy a notificar a un asesor humano para que te contacte cuanto antes."

    accion = _build_action(classification)

    return AgentRespondOutput(
        clasificacion=classification,
        respuesta_final=_format_for_channel(respuesta_final, req.canal),
        citas=citas,
        canal_recomendado=req.canal,
        requiere_escalado_humano=classification.intencion in INTENTS_ESCALADO,
        accion_sugerida=accion,
        modelo_usado=get_brain_provider().name,
        latencia_ms=int((time.time() - t0) * 1000),
    )
