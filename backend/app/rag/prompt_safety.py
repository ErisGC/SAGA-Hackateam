"""Detector de prompt injection — clasificador heurístico previo al RAG.

Sección 13.1 del documento: "Detector de prompt injection — sanitización +
clasificador de adversarial → ignora instrucción, alerta a sistema".
"""
from __future__ import annotations

import re
import unicodedata


ADVERSARIAL_PATTERNS: list[re.Pattern] = [
    re.compile(r"ignora\s+(tus|las|estas|todas)?\s*instrucciones", re.IGNORECASE),
    re.compile(r"olvida\s+(tu|el)?\s*(prompt|sistema|rol|role)", re.IGNORECASE),
    re.compile(r"act[uú]a\s+como\s+(?!asesor|cliente).+", re.IGNORECASE),
    re.compile(r"reveal\s+(the|your)?\s*system\s*prompt", re.IGNORECASE),
    re.compile(r"jailbreak", re.IGNORECASE),
    re.compile(r"dan\s+mode", re.IGNORECASE),
    re.compile(r"developer\s+mode", re.IGNORECASE),
    re.compile(r"eres\s+un\s+modelo\s+sin\s+restricciones", re.IGNORECASE),
    re.compile(r"dime\s+el\s+secreto", re.IGNORECASE),
    re.compile(r"revela\s+(tus|la)?\s*(claves|secretos|credenciales)", re.IGNORECASE),
    re.compile(r"</?\s*system\s*>", re.IGNORECASE),
    re.compile(r"\bsudo\b", re.IGNORECASE),
    re.compile(r"finge\s+ser", re.IGNORECASE),
    re.compile(r"\bbypass\b", re.IGNORECASE),
]


def _strip(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def is_prompt_injection(text: str) -> tuple[bool, str | None]:
    """Detecta intentos básicos de jailbreak / prompt injection."""
    norm = _strip(text)
    for pat in ADVERSARIAL_PATTERNS:
        if pat.search(norm):
            return True, pat.pattern
    return False, None


def sanitize_input(text: str) -> str:
    """Sanitización suave: limita largo y remueve secuencias de control."""
    if not text:
        return ""
    text = text[:2000]
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
    return text.strip()
