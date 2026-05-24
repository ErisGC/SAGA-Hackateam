"""Endpoints de auditoría y model card."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..audit.hash_chain import verify_chain
from ..audit.model_card import build_model_card
from ..models import AuditLog
from ..schemas import ModelCardSchema
from .deps import db_session

router = APIRouter(prefix="/api/v1", tags=["audit"])


@router.get("/ml/model-card", response_model=ModelCardSchema)
async def model_card() -> ModelCardSchema:
    """RF-26 — Endpoint público de model card."""
    return build_model_card()


@router.get("/audit/logs")
async def listar_logs(limit: int = 50, session: AsyncSession = Depends(db_session)) -> dict:
    res = await session.execute(select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit))
    logs = res.scalars().all()
    return {
        "total": len(logs),
        "logs": [
            {
                "id": l.id, "accion": l.accion, "timestamp": l.timestamp.isoformat(),
                "modelo_ia_usado": l.modelo_ia_usado,
                "usuario_id": l.usuario_id, "conversacion_id": l.conversacion_id,
                "costo_estimado_usd": l.costo_estimado_usd,
                "hash_anterior": l.hash_anterior[:16], "hash_actual": l.hash_actual[:16],
                "payload_keys": list(l.payload.keys()) if isinstance(l.payload, dict) else [],
            }
            for l in logs
        ],
    }


@router.get("/audit/integridad")
async def integridad(session: AsyncSession = Depends(db_session)) -> dict:
    """Verifica la cadena hash completa — útil para auditorías regulatorias."""
    return await verify_chain(session)
