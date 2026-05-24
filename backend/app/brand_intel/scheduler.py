"""Scheduler nocturno simple — asyncio.create_task con interval.

Sin dependencias externas (sin APScheduler ni Celery). Suficiente para el reto
y para producción inicial. Configurable: por defecto corre cada 24 horas a las
3 AM hora local; en modo demo se puede triggerear desde el dashboard.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time, timedelta

from ..db import AsyncSessionLocal
from .morning_brief import run_nightly_pipeline

log = logging.getLogger("saga.brand_intel.scheduler")


_task: asyncio.Task | None = None


async def _wait_until(hour: int = 3, minute: int = 0):
    """Espera hasta la próxima hora:minuto (local time)."""
    now = datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    seconds = (target - now).total_seconds()
    await asyncio.sleep(seconds)


async def _nightly_loop():
    """Loop infinito: cada noche a las 3 AM ejecuta el pipeline."""
    while True:
        try:
            await _wait_until(hour=3, minute=0)
            log.info("[BRAND_INTEL] Ejecutando pipeline nocturno...")
            async with AsyncSessionLocal() as session:
                brief = await run_nightly_pipeline(session, generar_contenido=True)
                await session.commit()
                log.info(f"[BRAND_INTEL] Brief generado: health={brief.seo_health_actual}/100, "
                         f"score_llm={brief.score_visibilidad_llm:.2f}, "
                         f"sugerencias={brief.n_sugerencias_propuestas}")
        except asyncio.CancelledError:
            log.info("[BRAND_INTEL] Scheduler detenido.")
            raise
        except Exception as e:
            log.exception(f"[BRAND_INTEL] Error en pipeline nocturno: {e}")
            # Si falla, espera 1 hora antes de reintentar
            await asyncio.sleep(3600)


def start_scheduler() -> None:
    global _task
    if _task is not None and not _task.done():
        return
    loop = asyncio.get_event_loop()
    _task = loop.create_task(_nightly_loop())
    log.info("[BRAND_INTEL] Scheduler iniciado — pipeline corre cada noche 03:00")


def stop_scheduler() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        _task = None
