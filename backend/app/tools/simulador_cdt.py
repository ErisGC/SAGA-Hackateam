"""Simulador de CDT — usa las tasas EXACTAS del documento PDF 3."""
from __future__ import annotations

from typing import Any


# Tasas extraídas literalmente de pdf3_cdt.md (E.A.)
TASAS_CDT_REGULAR: dict[tuple[int, str], float] = {
    (60, "pequeño"): 0.0850, (60, "mediano"): 0.0900, (60, "grande"): 0.0930,
    (90, "pequeño"): 0.0910, (90, "mediano"): 0.0960, (90, "grande"): 0.0990,
    (180, "pequeño"): 0.1020, (180, "mediano"): 0.1070, (180, "grande"): 0.1100,
    (270, "pequeño"): 0.1080, (270, "mediano"): 0.1130, (270, "grande"): 0.1160,
    (360, "pequeño"): 0.1140, (360, "mediano"): 0.1190, (360, "grande"): 0.1220,
    (540, "pequeño"): 0.1160, (540, "mediano"): 0.1210, (540, "grande"): 0.1240,
    (720, "pequeño"): 0.1180, (720, "mediano"): 0.1230, (720, "grande"): 0.1260,
    (1080, "pequeño"): 0.1200, (1080, "mediano"): 0.1250, (1080, "grande"): 0.1280,
}

TASAS_SUPERCDT: dict[int, float] = {
    180: 0.1150, 270: 0.1200, 360: 0.1280, 540: 0.1300, 720: 0.1320, 1080: 0.1350,
}


def _bucket_monto(monto: int) -> str:
    if monto < 10_000_000:
        return "pequeño"
    if monto < 50_000_000:
        return "mediano"
    return "grande"


def _closest_plazo(plazo: int, opciones: list[int]) -> int:
    return min(opciones, key=lambda x: abs(x - plazo))


def simular_cdt(parametros: dict[str, Any], perfil: dict[str, Any]) -> dict[str, Any]:
    monto = int(parametros.get("monto") or 20_000_000)
    plazo = int(parametros.get("plazo_dias") or 360)
    plazo_reg = _closest_plazo(plazo, [60, 90, 180, 270, 360, 540, 720, 1080])

    bucket = _bucket_monto(monto)
    tasa_reg = TASAS_CDT_REGULAR.get((plazo_reg, bucket), 0.1140)

    # SuperCDT solo aplica si monto >= 20M
    super_disponible = monto >= 20_000_000
    plazo_super = _closest_plazo(plazo, list(TASAS_SUPERCDT.keys())) if super_disponible else None
    tasa_super = TASAS_SUPERCDT.get(plazo_super) if plazo_super else None

    # Rendimiento bruto (simple): monto * tasa * (plazo/360)
    rendimiento_reg = monto * tasa_reg * (plazo_reg / 360)
    rendimiento_super = monto * tasa_super * (plazo_super / 360) if tasa_super else None

    res = {
        "tool": "simulador_cdt",
        "estado": "EJECUTADA",
        "monto": monto,
        "plazo_solicitado_dias": plazo,
        "cdt_regular": {
            "plazo_dias": plazo_reg,
            "tasa_ea_pct": round(tasa_reg * 100, 2),
            "rendimiento_bruto_cop": round(rendimiento_reg, 0),
            "fuente": "PDF 3 — CDT, Sección 2.1, tabla de tasas vigentes Mayo 2026",
        },
    }
    if super_disponible:
        res["supercdt"] = {
            "plazo_dias": plazo_super,
            "tasa_ea_pct": round(tasa_super * 100, 2),
            "rendimiento_bruto_cop": round(rendimiento_super, 0),
            "diferencia_vs_regular_cop": round(rendimiento_super - rendimiento_reg, 0),
            "fuente": "PDF 3 — CDT, Sección 3.1, tabla SuperCDT Mayo 2026",
        }
        res["recomendacion"] = (
            f"Para ${monto:,.0f} COP a {plazo_super} días, el SuperCDT genera "
            f"${(rendimiento_super - rendimiento_reg):,.0f} COP adicionales frente al CDT regular."
        )
    else:
        res["nota"] = (
            f"El SuperCDT requiere un monto mínimo de $20.000.000 COP. "
            f"Con ${monto:,.0f} COP solo aplica el CDT regular."
        )
    return res
