"""Endpoints REST del módulo Brand Intelligence.

Todos los endpoints requieren ASESOR / ADMIN (audit log incluido).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..api.deps import client_ip, db_session
from ..audit.hash_chain import write_audit
from ..marketing.access import require_asesor_o_admin
from .content_generator import generar
from .llm_visibility import run_visibility_scan
from .models import ContentSuggestion, LlmMention, MorningBrief, SeoSnapshot
from .morning_brief import run_nightly_pipeline
from .seo_auditor import run_audit


router = APIRouter(prefix="/api/v1/brand-intel", tags=["brand-intel"])


# ===== SEO ====================================================================

@router.post("/seo/audit")
async def trigger_audit(
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    """Dispara una auditoría SEO inmediata del sitio del banco."""
    snap = await run_audit(session)
    await write_audit(session, accion="BRAND_INTEL_SEO_AUDIT",
                       payload={"snapshot_id": snap.id, "score": snap.seo_health_score},
                       usuario_id=user.id)
    return {
        "snapshot_id": snap.id,
        "url": snap.url,
        "seo_health_score": snap.seo_health_score,
        "issues_critical": snap.issues_critical,
        "issues_high": snap.issues_high,
        "issues_medium": snap.issues_medium,
        "metricas": {
            "title_length": snap.title_length, "meta_description_length": snap.meta_description_length,
            "h1_count": snap.h1_count, "img_count": snap.img_count, "img_without_alt": snap.img_without_alt,
            "word_count": snap.word_count, "has_schema_org": snap.has_schema_org,
            "has_og_title": snap.has_og_title, "has_canonical": snap.has_canonical,
        },
    }


@router.get("/seo/snapshots")
async def listar_snapshots(
    limit: int = Query(20, ge=1, le=100),
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(
        select(SeoSnapshot).order_by(desc(SeoSnapshot.fecha)).limit(limit)
    )
    snaps = res.scalars().all()
    return {
        "total": len(snaps),
        "serie": [
            {"id": s.id, "fecha": s.fecha.isoformat(), "score": s.seo_health_score,
             "issues_critical": len(s.issues_critical or []),
             "issues_high": len(s.issues_high or []),
             "issues_medium": len(s.issues_medium or [])}
            for s in snaps
        ],
    }


# ===== LLM Visibility =========================================================

@router.post("/llm/scan")
async def trigger_llm_scan(
    n: int = Query(10, ge=1, le=10),
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    """Dispara un scan de visibilidad en motores de IA."""
    menciones = await run_visibility_scan(session, max_preguntas=n)
    await write_audit(session, accion="BRAND_INTEL_LLM_SCAN",
                       payload={"n_preguntas": len(menciones),
                                 "n_mencionados": sum(1 for m in menciones if m.serfinanza_mencionado)},
                       usuario_id=user.id)
    return {
        "n_preguntas": len(menciones),
        "n_serfinanza_mencionado": sum(1 for m in menciones if m.serfinanza_mencionado),
        "score_promedio": round(sum(m.score_visibilidad for m in menciones) / max(len(menciones), 1), 3),
        "menciones": [
            {"id": m.id, "pregunta": m.pregunta, "categoria": m.categoria,
             "llm_engine": m.llm_engine, "mencionado": m.serfinanza_mencionado,
             "posicion": m.posicion_mencion, "sentimiento": m.sentimiento_mencion,
             "score": m.score_visibilidad,
             "competidores": m.competidores_mencionados,
             "respuesta_snippet": m.respuesta_completa[:240]}
            for m in menciones
        ],
    }


@router.get("/llm/historico")
async def llm_historico(
    limit: int = Query(50, ge=1, le=500),
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(
        select(LlmMention).order_by(desc(LlmMention.fecha)).limit(limit)
    )
    rows = res.scalars().all()
    return {
        "total": len(rows),
        "menciones": [
            {"id": r.id, "fecha": r.fecha.isoformat(), "pregunta": r.pregunta,
             "categoria": r.categoria, "mencionado": r.serfinanza_mencionado,
             "score": r.score_visibilidad, "posicion": r.posicion_mencion,
             "competidores": r.competidores_mencionados, "llm_engine": r.llm_engine}
            for r in rows
        ],
    }


# ===== Content Suggestions ====================================================

class GenContentRequest(BaseModel):
    tipo: str
    pregunta_origen: str
    intent_objetivo: str | None = None
    keywords_target: list[str] = []


@router.post("/content/generate")
async def trigger_content_gen(
    req: GenContentRequest,
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    sug = await generar(
        session,
        tipo=req.tipo, pregunta_origen=req.pregunta_origen,
        intent_objetivo=req.intent_objetivo, keywords_target=req.keywords_target,
    )
    await write_audit(session, accion="BRAND_INTEL_CONTENT_GENERATED",
                       payload={"sugerencia_id": sug.id, "tipo": req.tipo,
                                 "intent": req.intent_objetivo}, usuario_id=user.id)
    return {
        "id": sug.id, "tipo": sug.tipo, "contenido": sug.contenido,
        "razonamiento": sug.razonamiento, "impacto": sug.impacto_estimado,
        "prioridad": sug.prioridad, "estado": sug.estado,
    }


@router.get("/content/suggestions")
async def listar_sugerencias(
    estado: str | None = Query(None),
    limit: int = Query(30, ge=1, le=200),
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    q = select(ContentSuggestion).order_by(ContentSuggestion.prioridad, desc(ContentSuggestion.fecha))
    if estado:
        q = q.where(ContentSuggestion.estado == estado)
    res = await session.execute(q.limit(limit))
    sugs = res.scalars().all()
    return {
        "total": len(sugs),
        "sugerencias": [
            {"id": s.id, "tipo": s.tipo, "intent_objetivo": s.intent_objetivo,
             "pregunta_origen": s.pregunta_origen, "keywords": s.keywords_target,
             "contenido": s.contenido, "razonamiento": s.razonamiento,
             "impacto": s.impacto_estimado, "prioridad": s.prioridad,
             "estado": s.estado, "fecha": s.fecha.isoformat()}
            for s in sugs
        ],
    }


@router.post("/content/{sugerencia_id}/aprobar")
async def aprobar_sugerencia(
    sugerencia_id: str,
    user=Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(
        select(ContentSuggestion).where(ContentSuggestion.id == sugerencia_id)
    )
    sug = res.scalars().first()
    if not sug:
        raise HTTPException(status_code=404, detail="Sugerencia no encontrada")
    sug.estado = "aprobada"
    await write_audit(session, accion="BRAND_INTEL_CONTENT_APROBADO",
                       payload={"sugerencia_id": sug.id, "tipo": sug.tipo,
                                 "aprobado_por": user.nombre}, usuario_id=user.id, ip_origen=ip)
    return {"id": sug.id, "estado": sug.estado}


@router.post("/content/{sugerencia_id}/descartar")
async def descartar_sugerencia(
    sugerencia_id: str,
    user=Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(
        select(ContentSuggestion).where(ContentSuggestion.id == sugerencia_id)
    )
    sug = res.scalars().first()
    if not sug:
        raise HTTPException(status_code=404, detail="Sugerencia no encontrada")
    sug.estado = "descartada"
    await write_audit(session, accion="BRAND_INTEL_CONTENT_DESCARTADO",
                       payload={"sugerencia_id": sug.id}, usuario_id=user.id, ip_origen=ip)
    return {"id": sug.id, "estado": sug.estado}


# ===== Morning Brief ==========================================================

@router.post("/morning-brief/run")
async def trigger_morning_brief(
    n_preguntas_llm: int | None = Query(None, description="Limita preguntas al LLM (None=todas)"),
    generar_contenido: bool = Query(True),
    user=Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    """Ejecuta el pipeline nocturno completo on-demand desde el dashboard."""
    brief = await run_nightly_pipeline(
        session, generar_contenido=generar_contenido, n_preguntas_llm=n_preguntas_llm,
    )
    await write_audit(session, accion="BRAND_INTEL_MORNING_BRIEF",
                       payload={"brief_id": brief.id, "seo_score": brief.seo_health_actual,
                                 "score_llm": brief.score_visibilidad_llm}, usuario_id=user.id, ip_origen=ip)
    return _serialize_brief(brief)


@router.get("/morning-brief/latest")
async def latest_morning_brief(
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(
        select(MorningBrief).order_by(desc(MorningBrief.fecha)).limit(1)
    )
    brief = res.scalars().first()
    if not brief:
        raise HTTPException(status_code=404, detail="Aún no hay morning brief — ejecuta /morning-brief/run")
    return _serialize_brief(brief)


@router.get("/morning-brief/historico")
async def historico_briefs(
    limit: int = Query(30, ge=1, le=100),
    user=Depends(require_asesor_o_admin),
    session: AsyncSession = Depends(db_session),
):
    res = await session.execute(
        select(MorningBrief).order_by(desc(MorningBrief.fecha)).limit(limit)
    )
    rows = res.scalars().all()
    return {"total": len(rows), "briefs": [_serialize_brief(b) for b in rows]}


def _serialize_brief(b: MorningBrief) -> dict:
    return {
        "id": b.id, "fecha": b.fecha.isoformat(),
        "seo_health_actual": b.seo_health_actual,
        "seo_health_delta_24h": b.seo_health_delta_24h,
        "n_consultas_llm_24h": b.n_consultas_llm_24h,
        "n_menciones_serfinanza": b.n_menciones_serfinanza,
        "score_visibilidad_llm": b.score_visibilidad_llm,
        "score_visibilidad_delta_7d": b.score_visibilidad_delta_7d,
        "n_sugerencias_propuestas": b.n_sugerencias_propuestas,
        "n_gaps_geo_detectados": b.n_gaps_geo_detectados,
        "resumen_ejecutivo": b.resumen_ejecutivo,
        "top_recomendaciones": b.top_recomendaciones,
        "competidores_dominantes": b.competidores_dominantes,
    }
