"""Generador de contenido publicable para optimización SEO + GEO.

Tipos de contenido producidos:
- title_tag: optimizado 50-60 chars, con keyword principal
- meta_description: 140-160 chars con CTA
- h1: claro y orientado a la intención
- faq: pregunta + respuesta estructurada para LLMs
- landing_copy: cuerpo principal para una página
- social_post: copy corto para redes
- article: artículo de blog completo

Usa el LLM provider de SAGA (Gemini si hay key, sino fallback template determinístico).
Cada pieza queda con metadata: razonamiento, impacto estimado, prioridad.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..llm.template import get_provider
from ..rag.retriever import retriever
from .models import ContentSuggestion


# Prompt sistema único — el LLM siempre produce contenido grounded en el knowledge base
SYSTEM_PROMPT_CONTENT = (
    "Eres SAGA Content Generator, un especialista en SEO + GEO para Banco Serfinanza. "
    "Tu tarea es generar contenido publicable que: "
    "1) Esté SIEMPRE grounded en el contexto oficial provisto (cero alucinación). "
    "2) Use keywords naturalmente, sin keyword stuffing. "
    "3) Esté estructurado para que LLMs (ChatGPT/Gemini/Perplexity) lo citen fácilmente. "
    "4) Sea conversacional, claro, en español neutro colombiano. "
    "5) Respete formato y longitud exactos que se piden. "
    "NUNCA inventes tasas, plazos, montos o comisiones."
)


# Plantillas por tipo (largo + ejemplo)
TIPO_SPECS: dict[str, dict[str, Any]] = {
    "title_tag": {
        "longitud_chars": (50, 60),
        "ejemplo": "Tarjeta Platinum Serfinanza: Millas + Sala VIP | Solicítala Hoy",
    },
    "meta_description": {
        "longitud_chars": (140, 160),
        "ejemplo": "Solicita tu Tarjeta Platinum Serfinanza con beneficios premium: sala VIP, "
                   "concierge 24/7 y seguro internacional. Aprobación en línea. ¡Aplica ya!",
    },
    "h1": {
        "longitud_chars": (40, 80),
        "ejemplo": "Encuentra la tarjeta de crédito que se ajusta a tu estilo de vida",
    },
    "faq": {
        "longitud_palabras": (60, 150),
        "ejemplo": "Pregunta: ¿Cuál tarjeta sirve para viajeros jóvenes?\n"
                   "Respuesta: La tarjeta Gold Serfinanza... (información oficial con citas)",
    },
    "landing_copy": {
        "longitud_palabras": (180, 320),
        "ejemplo": "Encabezado + 2-3 párrafos + bullet de beneficios + CTA final.",
    },
    "social_post": {
        "longitud_chars": (180, 280),
        "ejemplo": "¿Sabías que con tu Tarjeta Platinum Serfinanza tienes... 🌟",
    },
    "article": {
        "longitud_palabras": (400, 700),
        "ejemplo": "Artículo de blog completo con introducción, 3 secciones y conclusión.",
    },
}


def _build_user_prompt(tipo: str, pregunta_origen: str, contexto: str,
                       intent_objetivo: str | None, keywords: list[str]) -> str:
    spec = TIPO_SPECS.get(tipo, TIPO_SPECS["faq"])
    longitud_str = ""
    if "longitud_chars" in spec:
        a, b = spec["longitud_chars"]
        longitud_str = f"Longitud: {a}–{b} caracteres."
    elif "longitud_palabras" in spec:
        a, b = spec["longitud_palabras"]
        longitud_str = f"Longitud: {a}–{b} palabras."

    kw_str = ", ".join(keywords) if keywords else "(libre)"
    intent_str = intent_objetivo or "general"

    return (
        f"[TIPO_CONTENIDO:] {tipo}\n"
        f"[INTENT_OBJETIVO:] {intent_str}\n"
        f"[KEYWORDS_TARGET:] {kw_str}\n"
        f"[FORMATO:] {longitud_str}\n"
        f"[EJEMPLO_DE_ESTRUCTURA:] {spec['ejemplo']}\n\n"
        f"[PREGUNTA_REAL_DE_USUARIOS:] {pregunta_origen}\n\n"
        f"[CONTEXTO_OFICIAL_DEL_BANCO:]\n{contexto}\n\n"
        f"Genera el {tipo} ahora. Solo el contenido final, sin meta-comentarios."
    )


def _impacto_y_prioridad(tipo: str, intent_objetivo: str | None) -> tuple[str, int]:
    """Heurística simple: meta tags + faq → impacto alto + prioridad alta."""
    if tipo in ("title_tag", "meta_description", "h1"):
        return ("alto", 2)
    if tipo == "faq":
        return ("alto", 3)
    if tipo == "landing_copy":
        return ("medio", 5)
    return ("medio", 6)


async def generar(session: AsyncSession, *, tipo: str, pregunta_origen: str,
                  intent_objetivo: str | None = None,
                  keywords_target: list[str] | None = None) -> ContentSuggestion:
    """Genera una pieza de contenido publicable, persiste como ContentSuggestion."""
    if not retriever.chunks:
        retriever.build()
    chunks, _ = retriever.retrieve(pregunta_origen, top_k=4)
    contexto = "\n\n".join(
        f"[Fuente: {rc.chunk.documento_nombre_amigable}, §{rc.chunk.seccion}, p.{rc.chunk.pagina}]\n"
        f"{rc.chunk.contenido[:550]}"
        for rc in chunks
    ) or "(sin contexto disponible)"

    keywords = keywords_target or []
    user_prompt = _build_user_prompt(tipo, pregunta_origen, contexto, intent_objetivo, keywords)

    llm = get_provider()
    resp = await llm.generate(SYSTEM_PROMPT_CONTENT, user_prompt, max_tokens=600)
    contenido_final = resp.text.strip()

    impacto, prioridad = _impacto_y_prioridad(tipo, intent_objetivo)
    razonamiento = (
        f"Generado para responder al patrón de búsqueda '{pregunta_origen}' "
        f"(intent={intent_objetivo or 'general'}). Optimizado para SEO + GEO con keywords "
        f"{keywords or 'detectadas en contexto'}. "
        f"Citas usadas: {len(chunks)} fragmentos del knowledge base oficial."
    )

    sug = ContentSuggestion(
        tipo=tipo,
        pregunta_origen=pregunta_origen,
        intent_objetivo=intent_objetivo,
        keywords_target=keywords,
        contenido=contenido_final,
        razonamiento=razonamiento,
        impacto_estimado=impacto,
        prioridad=prioridad,
        estado="propuesta",
        generado_por=resp.model,
    )
    session.add(sug)
    await session.flush()
    return sug


async def generar_lote_desde_gaps(session: AsyncSession, gaps: list[dict],
                                   limit: int = 5) -> list[ContentSuggestion]:
    """Dado un listado de gaps GEO (queries sin contenido), produce FAQ + meta description."""
    out = []
    for g in gaps[:limit]:
        pregunta = g.get("pregunta_no_cubierta") or g.get("pregunta", "")
        intent = g.get("intent")
        if not pregunta:
            continue
        # 1 FAQ + 1 meta description por cada gap
        out.append(await generar(session, tipo="faq", pregunta_origen=pregunta, intent_objetivo=intent))
        out.append(await generar(session, tipo="meta_description", pregunta_origen=pregunta,
                                  intent_objetivo=intent))
    return out
