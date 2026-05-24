"""Clasificador de riesgo + generador de preview para Trust Layer.

Niveles:
- BAJO: consultas y documentos read-only (extractos, paz y salvo)
- MEDIO: cambios de configuración (débito automático, fecha de corte, notificaciones)
- ALTO: transacciones financieras (transferencias, avances, cancelaciones)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ClasificacionRiesgo:
    nivel: str  # BAJO | MEDIO | ALTO
    requiere_2fa: bool
    requiere_supervisor: bool
    razon: str


TOOL_RISK_MAP: dict[str, str] = {
    "generar_extracto": "BAJO",
    "paz_y_salvo": "BAJO",
    "simulador_cdt": "BAJO",
    "tutorial_app": "BAJO",
    "comparador_tarjetas": "BAJO",
    "calcular_pago_minimo": "BAJO",
    "radicar_debito_automatico": "MEDIO",
    "actualizar_datos": "MEDIO",
    "cambiar_fecha_corte": "MEDIO",
    "bloqueo_tarjeta": "MEDIO",   # bloqueo es reversible y protege al cliente — MEDIO
    "transferencia": "ALTO",
    "avance_efectivo": "ALTO",
    "cancelar_producto": "ALTO",
}


def clasificar(tool: str, parametros: dict[str, Any], usuario_tipo: str = "CLIENTE") -> ClasificacionRiesgo:
    nivel = TOOL_RISK_MAP.get(tool, "MEDIO")
    requiere_2fa = nivel == "ALTO"
    requiere_supervisor = nivel == "ALTO" and usuario_tipo == "ASESOR"
    return ClasificacionRiesgo(
        nivel=nivel,
        requiere_2fa=requiere_2fa,
        requiere_supervisor=requiere_supervisor,
        razon=f"Tool '{tool}' clasificado como {nivel} por el catálogo Trust Layer.",
    )


def generar_preview(tool: str, parametros: dict[str, Any], perfil: dict[str, Any]) -> str:
    """Genera un mensaje de preview legible para mostrar al usuario antes de confirmar."""
    nombre = perfil.get("nombre", "cliente")
    if tool == "generar_extracto":
        prod = parametros.get("producto", "tu tarjeta principal")
        mes = parametros.get("mes", "el último mes facturado")
        return f"📄 Voy a generar tu extracto de {mes} para {prod}. Esto NO afecta tu cuenta. ¿Confirmas?"
    if tool == "radicar_debito_automatico":
        monto = parametros.get("monto", "monto por confirmar")
        dia = parametros.get("dia_mes", "día por confirmar")
        plan = parametros.get("plan", "Plan de Ahorro Serfinanza")
        return (
            f"⚙️ Voy a radicar débito automático para {plan}:\n"
            f"  • Monto mensual: {monto}\n"
            f"  • Día del mes: {dia}\n"
            f"  • Origen: cuenta de ahorros principal\n"
            f"Podrás cancelarlo o modificarlo desde la app cuando quieras. ¿Confirmas?"
        )
    if tool == "bloqueo_tarjeta":
        tarjeta = parametros.get("tarjeta", "tu tarjeta principal")
        motivo = parametros.get("motivo", "no especificado")
        return (
            f"🔒 Voy a bloquear {tarjeta} (motivo: {motivo}).\n"
            f"  • El bloqueo es inmediato.\n"
            f"  • Cargos no reconocidos posteriores al bloqueo NO son tu responsabilidad.\n"
            f"  • Podrás solicitar reposición ($25.000 COP, 5-7 días hábiles).\n"
            f"¿Confirmas el bloqueo?"
        )
    if tool == "paz_y_salvo":
        prod = parametros.get("producto", "el producto especificado")
        return f"📄 Voy a generar el paz y salvo de {prod}. Esto NO afecta tu cuenta. ¿Confirmas?"
    if tool == "simulador_cdt":
        monto = parametros.get("monto", 20_000_000)
        plazo = parametros.get("plazo_dias", 360)
        return f"🧮 Voy a simular un CDT/SuperCDT por ${monto:,.0f} COP a {plazo} días con tasas vigentes Serfinanza. ¿Lo ejecuto?"
    return f"Voy a ejecutar la acción '{tool}' con parámetros {parametros}. ¿Confirmas?"
