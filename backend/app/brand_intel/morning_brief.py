"""Morning Brief — reporte consolidado nocturno.

Pipeline (corre cada noche o on-demand desde el dashboard):
1. Audita el sitio del banco (SEO snapshot)
2. Mide visibilidad en LLMs (10 preguntas)
3. Detecta gaps GEO desde el funnel
4. Genera 3-5 piezas de contenido publicable
5. Consolida todo en un MorningBrief con resumen ejecutivo + top recomendaciones
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..funnel.geo import geo_opportunities, top_objections, top_questions
from .content_generator import generar_lote_desde_gaps
from .llm_visibility import run_visibility_scan
from .models import ContentSuggestion, LlmMention, MorningBrief, SeoSnapshot
from .seo_auditor import run_audit


async def run_nightly_pipeline(session: AsyncSession, *,
                                generar_contenido: bool = True,
                                n_preguntas_llm: int | None = None) -> MorningBrief:
    """Ejecuta todo el pipeline nocturno y produce un MorningBrief.

    Args:
        generar_contenido: si True, genera ContentSuggestions; si False, solo recopila datos.
        n_preguntas_llm: limita las preguntas al LLM externo (None = todas).
    """
    # ---- 1. Auditoría SEO -----------------------------------------------------
    snap_actual = await run_audit(session)

    # Snapshot del día anterior para calcular delta
    res = await session.execute(
        select(SeoSnapshot).where(SeoSnapshot.url == snap_actual.url,
                                    SeoSnapshot.id != snap_actual.id)
        .order_by(desc(SeoSnapshot.fecha)).limit(1)
    )
    snap_ayer = res.scalars().first()
    seo_delta = snap_actual.seo_health_score - (snap_ayer.seo_health_score if snap_ayer else snap_actual.seo_health_score)

    # ---- 2. Visibilidad en LLMs ---------------------------------------------
    menciones = await run_visibility_scan(session, max_preguntas=n_preguntas_llm)
    n_consultas = len(menciones)
    n_mencionados = sum(1 for m in menciones if m.serfinanza_mencionado)
    score_promedio = sum(m.score_visibilidad for m in menciones) / max(n_consultas, 1)

    # Score histórico (últimos 7 días)
    hace_7d = datetime.utcnow() - timedelta(days=7)
    res_hist = await session.execute(
        select(func.avg(LlmMention.score_visibilidad))
        .where(LlmMention.fecha < hace_7d)
    )
    score_hist = res_hist.scalar() or score_promedio
    score_delta = round(score_promedio - score_hist, 3)

    # Competidores dominantes
    comp_counter: Counter = Counter()
    for m in menciones:
        for c in m.competidores_mencionados:
            comp_counter[c] += 1
    competidores_top = [c for c, _ in comp_counter.most_common(5)]

    # ---- 3. Gaps GEO del funnel ---------------------------------------------
    try:
        gaps = await geo_opportunities(session, limit=10)
    except Exception:
        gaps = []

    # ---- 4. Generación de contenido sobre los gaps ---------------------------
    sugerencias_creadas: list[ContentSuggestion] = []
    if generar_contenido and gaps:
        try:
            sugerencias_creadas = await generar_lote_desde_gaps(session, gaps, limit=3)
        except Exception as e:
            print(f"[BRAND_INTEL] Error generando contenido: {e}")

    # ---- 5. Construcción del resumen ejecutivo + top recomendaciones --------
    top_recomendaciones: list[dict[str, Any]] = []

    # 5a. Issues críticos del sitio
    for issue in (snap_actual.issues_critical or [])[:3]:
        top_recomendaciones.append({
            "prioridad": 1, "categoria": "SEO Técnico",
            "titulo": issue,
            "accion": "Coordinar con equipo de desarrollo web — alto impacto en SEO y GEO",
        })

    # 5b. Si la visibilidad en LLMs cae
    if score_delta < -0.05:
        top_recomendaciones.append({
            "prioridad": 2, "categoria": "Presencia en IA",
            "titulo": f"La visibilidad en motores IA cayó {abs(score_delta) * 100:.0f}% vs últimos 7 días",
            "accion": f"Competidores dominando: {', '.join(competidores_top[:3])}. "
                       "Considera publicar contenido GEO sobre las preguntas top.",
        })

    # 5c. Categorías donde nunca aparecemos
    categorias_sin_mencion = {m.categoria for m in menciones if not m.serfinanza_mencionado}
    for cat in list(categorias_sin_mencion)[:2]:
        top_recomendaciones.append({
            "prioridad": 3, "categoria": "Gap categórico",
            "titulo": f"Serfinanza no aparece en respuestas de LLMs sobre '{cat}'",
            "accion": "Generar landing dedicada + FAQ + Schema.org BankOrCreditUnion para esta categoría.",
        })

    # 5d. Gaps del funnel (queries reales sin cobertura)
    for gap in gaps[:3]:
        pregunta = gap.get("pregunta_no_cubierta", "")
        top_recomendaciones.append({
            "prioridad": 4, "categoria": "Contenido faltante",
            "titulo": f"Sin contenido oficial para: '{pregunta[:60]}'",
            "accion": f"Aprobar y publicar la FAQ generada (ID disponible en /api/v1/brand-intel/content-suggestions).",
        })

    top_recomendaciones.sort(key=lambda x: x["prioridad"])
    top_recomendaciones = top_recomendaciones[:10]

    # 5e. Resumen ejecutivo (1-2 párrafos)
    resumen = (
        f"📊 Sitio bancoserfinanza.com → Health SEO {snap_actual.seo_health_score}/100 "
        f"({'+' if seo_delta >= 0 else ''}{seo_delta} vs ayer). "
        f"{len(snap_actual.issues_critical)} issues críticos, "
        f"{len(snap_actual.issues_high)} altos, "
        f"{len(snap_actual.issues_medium)} medios.\n\n"
        f"🤖 Presencia en motores IA → Serfinanza apareció en {n_mencionados}/{n_consultas} "
        f"preguntas representativas. Score visibilidad {score_promedio:.2f} "
        f"({'+' if score_delta >= 0 else ''}{score_delta:+.2f} vs últimos 7 días). "
        f"Competidores dominantes: {', '.join(competidores_top[:3]) or 'ninguno'}.\n\n"
        f"💡 Gaps GEO detectados desde el funnel: {len(gaps)} queries reales sin contenido oficial. "
        f"Se generaron {len(sugerencias_creadas)} sugerencias publicables para revisión."
    )

    brief = MorningBrief(
        seo_health_actual=snap_actual.seo_health_score,
        seo_health_delta_24h=seo_delta,
        n_consultas_llm_24h=n_consultas,
        n_menciones_serfinanza=n_mencionados,
        score_visibilidad_llm=round(score_promedio, 3),
        score_visibilidad_delta_7d=score_delta,
        n_sugerencias_propuestas=len(sugerencias_creadas),
        n_gaps_geo_detectados=len(gaps),
        resumen_ejecutivo=resumen,
        top_recomendaciones=top_recomendaciones,
        competidores_dominantes=competidores_top,
    )
    session.add(brief)
    await session.flush()
    return brief
