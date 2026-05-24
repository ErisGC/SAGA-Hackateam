"""Generador de extracto en PDF (mock). Usa ReportLab si está disponible, sino .txt."""
from __future__ import annotations

import os
import random
from datetime import datetime
from typing import Any

from ..config import settings


def _try_pdf(path: str, lines: list[str]) -> bool:
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        doc = SimpleDocTemplate(path, pagesize=letter, title="Extracto Serfinanza")
        styles = getSampleStyleSheet()
        flow = []
        for ln in lines:
            if ln.startswith("# "):
                flow.append(Paragraph(f"<b>{ln[2:]}</b>", styles["Title"]))
            elif ln.startswith("## "):
                flow.append(Paragraph(f"<b>{ln[3:]}</b>", styles["Heading2"]))
            else:
                flow.append(Paragraph(ln.replace("\n", "<br/>"), styles["BodyText"]))
            flow.append(Spacer(1, 6))
        doc.build(flow)
        return True
    except Exception:
        return False


def generar_extracto_pdf(parametros: dict[str, Any], perfil: dict[str, Any]) -> dict[str, Any]:
    nombre = perfil.get("nombre", "Cliente Serfinanza")
    mes = parametros.get("mes") or "mayo 2026"
    producto = parametros.get("producto") or "Tarjeta Platinum **** 7823"

    # Cifras sintéticas pero coherentes
    saldo_anterior = random.randint(800_000, 1_500_000)
    compras = random.randint(700_000, 1_400_000)
    pagos = random.randint(500_000, 1_200_000)
    cuota_manejo = 39_900
    saldo_total = saldo_anterior + compras - pagos + cuota_manejo
    pago_minimo = max(int(saldo_total * 0.05), cuota_manejo)
    fecha_corte = "15/05/2026"
    fecha_limite = "04/06/2026"
    cupo_total = 18_000_000
    cupo_disponible = cupo_total - saldo_total

    fmt = lambda n: f"${n:,.0f} COP"

    lines = [
        "# Banco Serfinanza S.A. — Extracto de Tarjeta de Crédito",
        f"Titular: {nombre}",
        f"Producto: {producto}",
        f"Periodo: 15/04/2026 → {fecha_corte}",
        f"Fecha límite de pago: {fecha_limite}",
        "",
        "## Resumen de saldos",
        f"Saldo anterior: {fmt(saldo_anterior)}",
        f"Compras del periodo: {fmt(compras)}",
        f"Pagos del periodo: {fmt(pagos)}",
        f"Cuota de manejo Platinum: {fmt(cuota_manejo)}",
        f"<b>Saldo total a la fecha: {fmt(saldo_total)}</b>",
        "",
        "## Pagos requeridos",
        f"Pago total (no genera intereses): {fmt(saldo_total)}",
        f"Pago mínimo: {fmt(pago_minimo)}",
        "",
        "## Cupo",
        f"Cupo total aprobado: {fmt(cupo_total)}",
        f"Cupo utilizado: {fmt(saldo_total)}",
        f"Cupo disponible: {fmt(cupo_disponible)}",
        "",
        "## Detalle de movimientos (top 5)",
        "  • Mercado Olímpica Buenavista — 03/05/2026 — $185.400",
        "  • Estación Texaco Barranquilla — 06/05/2026 — $120.000",
        "  • Farmatodo Soledad — 09/05/2026 — $48.300",
        "  • Pago tarjeta vía PSE — 12/05/2026 — -" + fmt(pagos),
        "  • Cuota de manejo — 15/05/2026 — $39.900",
        "",
        "## Tasa vigente",
        "Compras corrientes: 24,90% E.A.  ·  Avances en efectivo: 28,40% E.A.",
        "",
        "Documento generado por SAGA — Mocking System para el reto Hack The Bank 2026.",
    ]

    fname = f"extracto_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{random.randint(1000,9999)}.pdf"
    fpath = os.path.join(settings.generated_dir, fname)
    ok = _try_pdf(fpath, lines)
    if not ok:
        # fallback: .txt
        fname = fname.replace(".pdf", ".txt")
        fpath = os.path.join(settings.generated_dir, fname)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    return {
        "tool": "generar_extracto",
        "estado": "EJECUTADA",
        "archivo": fname,
        "ruta": fpath,
        "url_descarga": f"/files/{fname}",
        "resumen": {
            "saldo_total": saldo_total,
            "pago_minimo": pago_minimo,
            "fecha_limite": fecha_limite,
            "producto": producto,
        },
        "leer_extracto_canales": ["App Serfinanza", "Serfinanza Virtual", "WhatsApp del banco"],
    }
