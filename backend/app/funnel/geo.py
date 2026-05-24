"""GEO Intelligence — Generative Engine Optimization.

Funciones:
- top_questions(): clusters de queries reales con frecuencia
- top_objections(): frenos detectados en los chats
- geo_opportunities(): keywords sin contenido oficial
- generate_faq_snippet(): produce un FAQ estructurado para LLMs basado en queries reales

El generador de FAQ usa el LLMProvider de SAGA (Gemini si está disponible, sino
fallback determinista) y siempre cita los chunks del knowledge base — mismo
patrón anti-alucinación del chat principal.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from ..llm.template import get_provider
from ..rag.retriever import retriever
from .intent import detect_intent_from_text, detect_objections
from .models import AIQuery, GEOContent


SPANISH_STOPWORDS = {
    "que", "como", "para", "por", "con", "sin", "los", "las", "una", "uno",
    "del", "el", "la", "es", "en", "y", "a", "o", "de", "se", "su",
    "mi", "te", "me", "lo", "al", "tu", "si", "no", "ya", "muy", "mas",
    "que", "donde", "cuando", "porque", "este", "esta", "estas", "estos",
}


def _norm(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _tokens(s: str) -> list[str]:
    t = _norm(s)
    return [w for w in re.findall(r"[a-z]{3,}", t) if w not in SPANISH_STOPWORDS]


def _cluster_queries(queries: list[str], min_freq: int = 2) -> list[dict]:
    """Agrupa queries por bigramas + intent — clustering simple y explicable."""
    if not queries:
        return []
    # Indexa por intent + bigramas característicos
    indices: dict[tuple, list[str]] = {}
    for q in queries:
        intent, _ = detect_intent_from_text(q)
        toks = _tokens(q)
        bigrams = list(zip(toks, toks[1:]))[:3]   # primeros 3 bigramas
        key = (intent, tuple(sorted(bigrams)))
        indices.setdefault(key, []).append(q)
    clusters = []
    for (intent, bigrams), qs in indices.items():
        if len(qs) < min_freq:
            continue
        # Representante: la query más corta del cluster
        rep = min(qs, key=len)
        clusters.append({
            "pregunta_representativa": rep,
            "intent": intent,
            "ocurrencias": len(qs),
            "variaciones": qs[:5],
            "keywords": [" ".join(b) for b in bigrams if all(b)],
        })
    clusters.sort(key=lambda c: -c["ocurrencias"])
    return clusters


async def top_questions(session: AsyncSession, limit: int = 10, dias: int | None = None) -> list[dict]:
    q = select(AIQuery.query).where(AIQuery.es_objecion == False)  # noqa: E712
    if dias:
        from datetime import datetime, timedelta
        desde = datetime.utcnow() - timedelta(days=dias)
        q = q.where(AIQuery.timestamp >= desde)
    rows = (await session.execute(q)).scalars().all()
    clusters = _cluster_queries(rows, min_freq=2)
    return clusters[:limit]


async def top_objections(session: AsyncSession, limit: int = 10) -> list[dict]:
    rows = (await session.execute(
        select(AIQuery.query).where(AIQuery.es_objecion == True)  # noqa: E712
    )).scalars().all()
    # contar por tag de objeción
    counter: Counter = Counter()
    samples: dict[str, list[str]] = {}
    for q in rows:
        tags = detect_objections(q)
        for t in tags:
            counter[t] += 1
            samples.setdefault(t, []).append(q)
    out = []
    label_map = {
        "cuota_alta": "Cuota de manejo demasiado alta",
        "muchos_requisitos": "Requisitos muy estrictos",
        "no_aprueban_freelancers": "No aprueban freelancers / independientes",
        "tasa_alta": "Tasa de interés alta",
        "miedo_endeudarse": "Miedo a endeudarse",
        "desconfianza": "Desconfianza en el producto",
    }
    for tag, n in counter.most_common(limit):
        out.append({
            "tag": tag, "objecion": label_map.get(tag, tag),
            "ocurrencias": n, "ejemplos": samples.get(tag, [])[:3],
        })
    return out


async def geo_opportunities(session: AsyncSession, limit: int = 15) -> list[dict]:
    """Detecta queries sin cobertura: tiene_contenido=False o sin chunks recuperables."""
    rows = (await session.execute(
        select(AIQuery.query, AIQuery.intent_detectado, func.count())
        .where(AIQuery.tiene_contenido == False)  # noqa: E712
        .group_by(AIQuery.query, AIQuery.intent_detectado)
        .order_by(func.count().desc()).limit(limit)
    )).all()
    return [
        {
            "pregunta_no_cubierta": q, "intent": intent or "GENERAL",
            "ocurrencias": int(n),
            "accion_sugerida": "Generar FAQ optimizada + landing dedicada",
        }
        for q, intent, n in rows
    ]


async def generate_faq_snippet(
    session: AsyncSession, pregunta: str, intent_objetivo: str = "GENERAL"
) -> GEOContent:
    """Genera una FAQ optimizada para LLMs a partir de una pregunta real.

    Pipeline: retrieva chunks → construye prompt GEO-friendly → LLM genera respuesta
    estructurada → la guarda como GEOContent reutilizable.
    """
    if not retriever.chunks:
        retriever.build()
    chunks, _ = retriever.retrieve(pregunta, top_k=4)
    contexto = "\n\n".join(
        f"[Fuente: {rc.chunk.documento_nombre_amigable}, §{rc.chunk.seccion}, p.{rc.chunk.pagina}]\n{rc.chunk.contenido[:600]}"
        for rc in chunks
    )

    system = (
        "Eres SAGA-GEO, generador de contenido optimizado para motores generativos "
        "(ChatGPT, Gemini, Perplexity). Tu trabajo: escribir respuestas claras, "
        "estructuradas y citables. Reglas:\n"
        "1. Usa SIEMPRE la información del CONTEXTO oficial — nunca inventes.\n"
        "2. Estructura la respuesta con bullets + cifras concretas.\n"
        "3. Empieza con la respuesta directa (1 oración). Luego desarrolla.\n"
        "4. Termina con citas tipo [Fuente: documento, sección].\n"
        "5. Objetivo de tono: conversacional pero formal, español neutro Colombia.\n"
    )
    user = f"[PREGUNTA:] {pregunta}\n\n[CONTEXTO:]\n{contexto}\n\n[INTENT_OBJETIVO:] {intent_objetivo}"

    llm = get_provider()
    resp = await llm.generate(system, user, max_tokens=400)
    respuesta = resp.text.strip()

    # Keywords sugeridas para SEO/GEO
    tokens = _tokens(pregunta)
    keywords = [k for k in tokens if len(k) > 4][:8]

    content = GEOContent(
        pregunta=pregunta,
        respuesta=respuesta,
        intent_objetivo=intent_objetivo,
        keywords=keywords,
        generado_por=resp.model,
        n_queries_origen=1,
        publicado=False,
    )
    session.add(content)
    return content
