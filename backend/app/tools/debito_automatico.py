"""Radicación de débito automático para plan de ahorro (mock)."""
from __future__ import annotations

import random
import string
from datetime import datetime, timedelta
from typing import Any


def radicar_debito_automatico(parametros: dict[str, Any], perfil: dict[str, Any]) -> dict[str, Any]:
    monto = parametros.get("monto") or 250_000
    dia = parametros.get("dia_mes") or 15
    plan = parametros.get("plan") or "Plan de Ahorro Mensual Serfinanza"
    cuenta_origen = parametros.get("cuenta_origen") or "Cuenta de Ahorros **** 8842"
    referencia = "RDA-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=10))
    proximo_cobro = (datetime.utcnow().replace(day=1) + timedelta(days=dia + 30)).strftime("%d/%m/%Y")
    return {
        "tool": "radicar_debito_automatico",
        "estado": "EJECUTADA",
        "referencia": referencia,
        "resumen": {
            "plan": plan,
            "monto_mensual": monto,
            "dia_mes": dia,
            "cuenta_origen": cuenta_origen,
            "proximo_cobro_estimado": proximo_cobro,
        },
        "mensaje_confirmacion": (
            f"✅ Listo, {perfil.get('nombre', 'cliente')}. Tu débito automático para "
            f"{plan} quedó radicado con referencia {referencia}. "
            f"Puedes modificarlo o cancelarlo cuando quieras desde la App Serfinanza."
        ),
    }
