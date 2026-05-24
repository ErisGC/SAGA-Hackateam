"""Bloqueo de tarjeta (mock)."""
from __future__ import annotations

import random
import string
from datetime import datetime
from typing import Any


def bloquear_tarjeta(parametros: dict[str, Any], perfil: dict[str, Any]) -> dict[str, Any]:
    tarjeta = parametros.get("tarjeta") or "Tarjeta Platinum **** 7823"
    motivo = parametros.get("motivo") or "Reportado por el cliente"
    ticket = "BLQ-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return {
        "tool": "bloqueo_tarjeta",
        "estado": "EJECUTADA",
        "ticket": ticket,
        "tarjeta": tarjeta,
        "motivo": motivo,
        "bloqueado_en": datetime.utcnow().isoformat(),
        "costo_reposicion_cop": 25_000,
        "tiempo_entrega_reposicion": "5 a 7 días hábiles",
        "mensaje_confirmacion": (
            f"🔒 Tu {tarjeta} quedó bloqueada inmediatamente (ticket {ticket}). "
            "Cargos no reconocidos posteriores no son tu responsabilidad. "
            "Te llegará la nueva tarjeta a tu dirección registrada en 5 a 7 días hábiles "
            "(reposición $25.000 COP)."
        ),
    }
