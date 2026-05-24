"""Endpoints REST del módulo de Marketing.

Todos los endpoints requieren autenticación de tipo ASESOR o ADMIN
(ver `require_asesor_o_admin`). Cada consulta queda registrada en el AuditLog.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..api.deps import client_ip, db_session
from ..audit.hash_chain import write_audit
from ..models import Usuario
from pydantic import BaseModel

from . import queries
from .access import require_asesor_o_admin
from .impact import (
    benchmarks_dict,
    calcular_roi,
    citas_dict,
    comparativas_dict,
    riesgo_de_no_actuar,
    RoiInput,
)


router = APIRouter(prefix="/api/v1/marketing", tags=["marketing"])


async def _log_acceso(session: AsyncSession, user: Usuario, endpoint: str, params: dict, ip: str | None) -> None:
    await write_audit(
        session,
        accion="ACCESO_MARKETING",
        payload={"endpoint": endpoint, "params": params, "rol": user.tipo.value, "nombre": user.nombre},
        usuario_id=user.id,
        ip_origen=ip,
    )


@router.get("/overview")
async def overview(
    dias: int = Query(30, ge=1, le=365),
    user: Usuario = Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    data = await queries.overview(session, dias=dias)
    await _log_acceso(session, user, "overview", {"dias": dias}, ip)
    return data


@router.get("/segmentacion")
async def segmentacion(
    user: Usuario = Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    data = await queries.segmentacion(session)
    await _log_acceso(session, user, "segmentacion", {}, ip)
    return data


@router.get("/comportamiento")
async def comportamiento(
    dias: int = Query(90, ge=1, le=365),
    user: Usuario = Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    data = await queries.comportamiento(session, dias=dias)
    await _log_acceso(session, user, "comportamiento", {"dias": dias}, ip)
    return data


@router.get("/cartera")
async def cartera(
    user: Usuario = Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    data = await queries.cartera(session)
    await _log_acceso(session, user, "cartera", {}, ip)
    return data


@router.get("/engagement")
async def engagement(
    dias: int = Query(90, ge=1, le=365),
    user: Usuario = Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    data = await queries.engagement(session, dias=dias)
    await _log_acceso(session, user, "engagement", {"dias": dias}, ip)
    return data


@router.get("/cross-sell")
async def cross_sell(
    limite: int = Query(20, ge=1, le=200),
    user: Usuario = Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    data = await queries.cross_sell(session, limite=limite)
    await _log_acceso(session, user, "cross-sell", {"limite": limite}, ip)
    return data


# ============================================================================
#  Impacto SAGA — métricas comparativas + ROI calculator + benchmarks bancos
# ============================================================================

@router.get("/impact/comparativas")
async def impact_comparativas(
    categoria: str | None = None,
    user=Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    """Tabla de métricas comparativas SAGA vs baseline (sin SAGA).
    Cada métrica trae su fuente atribuida (transparencia para el jurado).
    """
    rows = comparativas_dict()
    if categoria:
        rows = [r for r in rows if r["categoria"] == categoria]
    await _log_acceso(session, user, "impact/comparativas", {"categoria": categoria}, ip)
    return {"total": len(rows), "comparativas": rows}


@router.get("/impact/benchmarks-bancos")
async def impact_benchmarks(
    pais: str | None = None,
    user=Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    """Benchmarks de bancos reales que ya implementaron IA — Colombia, Latam y referencias globales."""
    rows = benchmarks_dict()
    if pais:
        rows = [r for r in rows if pais.lower() in r["pais"].lower()]
    await _log_acceso(session, user, "impact/benchmarks-bancos", {"pais": pais}, ip)
    return {"total": len(rows), "benchmarks": rows}


@router.get("/impact/citas-industria")
async def impact_citas(
    user=Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    """Citas de consultoras (McKinsey, Gartner, BCG, Forrester) que respaldan el modelo."""
    await _log_acceso(session, user, "impact/citas", {}, ip)
    return {"total": len(citas_dict()), "citas": citas_dict()}


@router.get("/impact/riesgo-no-actuar")
async def impact_riesgo(
    user=Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    """Costos cualitativos y cuantitativos de NO adoptar SAGA."""
    rows = riesgo_de_no_actuar()
    await _log_acceso(session, user, "impact/riesgo", {}, ip)
    return {"total": len(rows), "riesgos": rows}


class RoiCalcRequest(BaseModel):
    clientes_activos: int = 500_000
    consultas_mes: int = 150_000
    costo_actual_por_consulta_usd: float = 4.50
    salario_promedio_asesor_usd_mes: float = 1_200.0
    n_asesores_actual: int = 80
    porcentaje_consultas_repetitivas: float = 0.65
    crecimiento_mensual_consultas_pct: float = 8.0


@router.post("/impact/roi-calculator")
async def impact_roi(
    body: RoiCalcRequest,
    user=Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    """Calculadora ROI personalizada — recibe parámetros del banco, devuelve modelo financiero."""
    out = calcular_roi(RoiInput(**body.model_dump()))
    await _log_acceso(session, user, "impact/roi", {"clientes": body.clientes_activos,
                                                       "consultas_mes": body.consultas_mes}, ip)
    from dataclasses import asdict
    return asdict(out)


@router.get("/clientes")
async def listar_clientes(
    segmento: str | None = None,
    ciudad: str | None = None,
    genero: str | None = None,
    estrato_min: int | None = None,
    ingresos_min: float | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: Usuario = Depends(require_asesor_o_admin),
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
):
    data = await queries.listar_clientes(
        session,
        segmento=segmento, ciudad=ciudad, genero=genero,
        estrato_min=estrato_min, ingresos_min=ingresos_min,
        limit=limit, offset=offset,
    )
    await _log_acceso(session, user, "clientes", {"segmento": segmento, "ciudad": ciudad, "genero": genero}, ip)
    return data
