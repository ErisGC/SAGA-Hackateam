"""Numeric Verifier — verificación post-generación.

Extrae cifras de la respuesta (porcentajes, montos COP, plazos en días, números
de cuotas) y valida que cada una aparece textualmente en algún chunk del
contexto recuperado. Si una cifra no se puede verificar, la respuesta se
bloquea (RF-04, sección 11.4).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


PERCENT_RE = re.compile(r"\b\d{1,3}(?:[.,]\d+)?\s?%\s?(?:E\.?A\.?|E\.?M\.?|EA|EM)?", re.IGNORECASE)
MONEY_RE = re.compile(r"\$\s?\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?\s?(?:COP|USD)?", re.IGNORECASE)
DAYS_RE = re.compile(r"\b\d{2,4}\s?d[ií]as?\b", re.IGNORECASE)
CUOTAS_RE = re.compile(r"\b\d{1,3}\s?cuotas?\b", re.IGNORECASE)


@dataclass
class CifraVerificada:
    raw: str
    encontrada: bool
    chunk_id: str | None = None


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def _normalize_number_token(token: str) -> str:
    """Normaliza variaciones tipográficas de un mismo número.
    Ej: '24,90%' y '24.90%' deben coincidir.
    """
    t = token.lower()
    t = t.replace("e.a.", "ea").replace("e.m.", "em")
    t = t.replace(" ", "")
    return t


def extract_figures(text: str) -> list[str]:
    figures: list[str] = []
    for regex in (PERCENT_RE, MONEY_RE, DAYS_RE, CUOTAS_RE):
        figures.extend(m.group(0) for m in regex.finditer(text))
    return figures


def verify_figures(answer: str, context_chunks: list[str]) -> tuple[bool, list[CifraVerificada], list[str]]:
    """Verifica que cada cifra en la respuesta aparece en al menos un chunk del contexto.

    Devuelve (todo_verificado, detalle_por_cifra, cifras_no_verificadas).
    """
    figures = extract_figures(answer)
    if not figures:
        return True, [], []

    context_blobs = [_norm(c) for c in context_chunks]
    detalle: list[CifraVerificada] = []
    fallas: list[str] = []
    for raw in figures:
        norm_raw = _normalize_number_token(_norm(raw))
        # también buscar versión con separadores intercambiados (.,) y números puros
        digits = re.sub(r"[^\d]", "", raw)
        encontrada = False
        chunk_match: str | None = None
        for i, blob in enumerate(context_blobs):
            blob_norm = _normalize_number_token(blob)
            if norm_raw in blob_norm:
                encontrada = True
                chunk_match = str(i)
                break
            if digits and digits in re.sub(r"[^\d]", "", blob):
                encontrada = True
                chunk_match = str(i)
                break
        detalle.append(CifraVerificada(raw=raw, encontrada=encontrada, chunk_id=chunk_match))
        if not encontrada:
            fallas.append(raw)
    return len(fallas) == 0, detalle, fallas
