"""Endpoints de promociones — públicos (cliente) y privados (admin)."""
from __future__ import annotations

from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends, Query

from ..marketing.access import require_asesor_o_admin
from .catalog import (
    CATALOGO,
    buscar_promos,
    inferir_categoria,
    promos_para_tier,
    promos_por_categoria,
)


router = APIRouter(prefix="/api/v1/promociones", tags=["promociones"])


def _serialize(p):
    d = asdict(p)
    d["vigencia_inicio"] = p.vigencia_inicio.isoformat()
    d["vigencia_fin"] = p.vigencia_fin.isoformat()
    d["vigente_hoy"] = p.vigente()
    return d


@router.get("")
async def listar(
    tier: str | None = Query(None, description="CLASICA | GOLD | PLATINUM"),
    categoria: str | None = Query(None),
    q: str | None = Query(None, description="búsqueda libre"),
    solo_vigentes: bool = True,
):
    """Endpoint público — listar promociones con filtros opcionales."""
    if q:
        promos = buscar_promos(q, tier=tier, k=20)
    elif categoria:
        promos = promos_por_categoria(categoria, tier=tier)
    else:
        promos = promos_para_tier(tier)

    if not solo_vigentes:
        # incluye también las no vigentes (histórico)
        promos = [p for p in CATALOGO if not tier or tier.upper() in p.tiers_aplica]

    return {"total": len(promos), "promociones": [_serialize(p) for p in promos]}


@router.get("/categorias")
async def categorias():
    """Cuenta cuántas promos hay por categoría (todas las activas)."""
    from collections import Counter
    activas = [p for p in CATALOGO if p.vigente()]
    counter = Counter(p.categoria for p in activas)
    return {"total_activas": len(activas), "por_categoria": [
        {"categoria": c, "n_promos": n} for c, n in counter.most_common()
    ]}


@router.get("/inferir")
async def inferir(query: str):
    """Dado un texto, devuelve la categoría inferida + top 5 promos relacionadas."""
    cat = inferir_categoria(query)
    promos = buscar_promos(query, k=5)
    return {
        "categoria_inferida": cat,
        "n_resultados": len(promos),
        "promociones": [_serialize(p) for p in promos],
    }


@router.get("/admin")
async def admin_listar(user=Depends(require_asesor_o_admin)):
    """Vista interna — todas las promos (vigentes y vencidas) ordenadas por vigencia."""
    out = sorted(CATALOGO, key=lambda p: p.vigencia_fin, reverse=True)
    return {"total": len(out), "promociones": [_serialize(p) for p in out]}
