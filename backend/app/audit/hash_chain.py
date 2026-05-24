"""Hash-chained audit log writer.

Cada nuevo AuditLog incluye hash_anterior = hash_actual del log inmediatamente
anterior. Esto garantiza inmutabilidad (sección 8.6).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import AuditLog


# Lock global asyncio para serializar las escrituras al audit log.
# Esto garantiza que SELECT-último + INSERT sea atómico aunque haya múltiples
# requests concurrentes (chat + scheduler + dashboard). Crítico para que la
# cadena hash quede íntegra (requisito Superfinanciera de Colombia).
_WRITE_LOCK = asyncio.Lock()


def _canonical_hash(payload: dict[str, Any], hash_anterior: str) -> str:
    blob = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False) + hash_anterior
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


async def write_audit(
    session: AsyncSession,
    *,
    accion: str,
    payload: dict[str, Any],
    conversacion_id: str | None = None,
    usuario_id: str | None = None,
    modelo_ia_usado: str | None = None,
    version: str | None = None,
    costo_estimado_usd: float = 0.0,
    ip_origen: str | None = None,
) -> AuditLog:
    async with _WRITE_LOCK:
        res = await session.execute(
            select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(1)
        )
        last = res.scalars().first()
        hash_anterior = last.hash_actual if last else ""

        log = AuditLog(
            conversacion_id=conversacion_id,
            usuario_id=usuario_id,
            accion=accion,
            payload=payload,
            modelo_ia_usado=modelo_ia_usado,
            version=version,
            costo_estimado_usd=costo_estimado_usd,
            ip_origen=ip_origen,
            hash_anterior=hash_anterior,
        )
        log.hash_actual = _canonical_hash(payload, hash_anterior)
        session.add(log)
        await session.flush()
        # Commit explícito dentro del lock para liberar al siguiente con datos persistidos
        await session.commit()
        return log


async def verify_chain(session: AsyncSession) -> dict[str, Any]:
    """Verifica integridad de toda la cadena. Útil para auditorías regulatorias."""
    res = await session.execute(select(AuditLog).order_by(AuditLog.timestamp.asc()))
    logs = res.scalars().all()
    expected_prev = ""
    breaks: list[str] = []
    for log in logs:
        if log.hash_anterior != expected_prev:
            breaks.append(f"discontinuidad antes de log {log.id}")
        expected_recomputed = _canonical_hash(log.payload, log.hash_anterior)
        if expected_recomputed != log.hash_actual:
            breaks.append(f"hash inválido en log {log.id}")
        expected_prev = log.hash_actual
    return {
        "total_logs": len(logs),
        "integridad_ok": len(breaks) == 0,
        "rupturas": breaks,
    }
