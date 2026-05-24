"""Fallback determinista — sintetiza una respuesta a partir de los chunks recuperados
sin alucinar (la sección 13.3 nivel 3 del documento documenta este modo).

Estrategia: usar los fragmentos textuales recuperados y construir una respuesta
estructurada con citas. Esto garantiza 0% alucinación: si el dato no está en el
contexto, no puede aparecer en la respuesta.
"""
from __future__ import annotations

import re
import textwrap

from .base import LLMResponse


def _trim_fragment(text: str, max_chars: int = 380) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_chars:
        return text
    cutoff = text.rfind(". ", 0, max_chars)
    if cutoff == -1:
        cutoff = max_chars
    return text[: cutoff + 1].strip()


def _extract_top_sentences(context_blob: str, query: str, n: int = 3) -> list[str]:
    """Devuelve las n oraciones del contexto más relevantes a la query (overlap de tokens)."""
    sentences = re.split(r"(?<=[.!?])\s+", context_blob)
    q_tokens = {t.lower() for t in re.findall(r"\w+", query) if len(t) > 2}
    scored = []
    for s in sentences:
        toks = {t.lower() for t in re.findall(r"\w+", s)}
        overlap = len(q_tokens & toks)
        scored.append((overlap, s))
    scored.sort(key=lambda x: -x[0])
    out = [s for _, s in scored[:n] if s.strip()]
    return out


class TemplateProvider:
    """Fallback LLM — produce respuestas estructuradas desde el contexto sin alucinar."""

    name = "saga-template-v1"

    async def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 800) -> LLMResponse:
        # Convención: el orquestador pasa el contexto y la pregunta en user_prompt
        # estructurado como bloques marcados con [PREGUNTA:] y [CONTEXTO:]
        query_match = re.search(r"\[PREGUNTA:\](.+?)(?=\[|$)", user_prompt, re.DOTALL)
        contexto_match = re.search(r"\[CONTEXTO:\](.+?)(?=\[PERFIL:|$)", user_prompt, re.DOTALL)
        perfil_match = re.search(r"\[PERFIL:\](.+?)$", user_prompt, re.DOTALL)
        query = (query_match.group(1).strip() if query_match else "").strip()
        contexto = (contexto_match.group(1).strip() if contexto_match else "").strip()
        perfil = (perfil_match.group(1).strip() if perfil_match else "").strip()

        if not contexto:
            text = (
                "No tengo información oficial sobre eso en mi base de conocimiento. "
                "Puedo conectarte con un asesor humano para que te ayude."
            )
            return LLMResponse(
                text=text, model=self.name, version="1.0", cost_usd=0.0,
                tokens_in=len(user_prompt.split()), tokens_out=len(text.split()), is_fallback=True,
            )

        top_sentences = _extract_top_sentences(contexto, query, n=4)
        cuerpo = " ".join(_trim_fragment(s) for s in top_sentences)

        # personalización ligera por perfil
        intro = ""
        if "PLATINUM" in perfil:
            intro = "Como cliente Platinum, te confirmo lo siguiente:\n\n"
        elif "GOLD" in perfil:
            intro = "Hola, te comparto la información oficial:\n\n"
        elif "JUNIOR" in perfil:
            intro = (
                "Aquí está la información oficial que necesitas + script sugerido para tu cliente:\n\n"
            )
        elif "SENIOR" in perfil:
            intro = "Resumen ejecutivo:\n\n"
        else:
            intro = "Aquí tienes la información oficial de Banco Serfinanza:\n\n"

        cierre = (
            "\n\n¿Quieres que te ayude con algo más sobre tu cuenta, tu tarjeta, "
            "tus CDT o la App Serfinanza?"
        )

        text = textwrap.fill(intro + cuerpo + cierre, width=120, replace_whitespace=False)
        return LLMResponse(
            text=text,
            model=self.name,
            version="1.0",
            cost_usd=0.0,
            tokens_in=len(user_prompt.split()),
            tokens_out=len(text.split()),
            is_fallback=True,
        )


def get_provider():
    """Devuelve el mejor provider disponible.
    Prioridad: NVIDIA NIM > Gemini > Template determinista (fallback)."""
    from ..config import settings as _settings

    if _settings.nvidia_api_key:
        try:
            from .nvidia import NvidiaProvider

            return NvidiaProvider()
        except Exception:
            pass
    if _settings.google_api_key:
        try:
            from .gemini import GeminiProvider

            return GeminiProvider()
        except Exception:
            return TemplateProvider()
    return TemplateProvider()
