"""Generador de paz y salvo (mock PDF)."""
from __future__ import annotations

import os
import random
from datetime import datetime
from typing import Any

from ..config import settings
from .extracto import _try_pdf


def generar_paz_y_salvo_pdf(parametros: dict[str, Any], perfil: dict[str, Any]) -> dict[str, Any]:
    nombre = perfil.get("nombre", "Cliente Serfinanza")
    documento = parametros.get("documento_id") or "C.C. 1.045.xxx.xxx"
    producto = parametros.get("producto") or "Tarjeta de Crédito Serfinanza"

    lines = [
        "# Banco Serfinanza S.A.",
        "## Certificado de Paz y Salvo",
        f"Por medio del presente Banco Serfinanza S.A. certifica que el(la) señor(a)",
        f"<b>{nombre}</b>, identificado(a) con {documento}, se encuentra al día con todas",
        f"sus obligaciones financieras derivadas del producto: <b>{producto}</b>.",
        "",
        "Este certificado se expide en la ciudad de Barranquilla a los "
        f"{datetime.utcnow().strftime('%d de %B de %Y')} y tiene validez de 30 días calendario.",
        "",
        "Atentamente,",
        "Banco Serfinanza S.A. — NIT 890.500.180-0",
        "Documento generado por SAGA (Sistema Asesor Generativo Aumentado).",
    ]
    fname = f"paz_y_salvo_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{random.randint(1000,9999)}.pdf"
    fpath = os.path.join(settings.generated_dir, fname)
    ok = _try_pdf(fpath, lines)
    if not ok:
        fname = fname.replace(".pdf", ".txt")
        fpath = os.path.join(settings.generated_dir, fname)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    return {
        "tool": "paz_y_salvo",
        "estado": "EJECUTADA",
        "archivo": fname,
        "url_descarga": f"/files/{fname}",
        "validez_dias": 30,
        "mensaje_confirmacion": f"✅ Paz y salvo de {producto} generado. Validez: 30 días.",
    }
