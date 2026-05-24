"""Adaptador Google Gemini. Activo si GOOGLE_API_KEY (o GEMINI_API_KEY) está seteada."""
from __future__ import annotations

import asyncio

from ..config import settings
from .base import LLMResponse


class GeminiProvider:
    name = "gemini-2.0-flash"

    def __init__(self) -> None:
        if not settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY no configurada")
        import google.generativeai as genai

        genai.configure(api_key=settings.google_api_key)
        self._model = genai.GenerativeModel(settings.gemini_model)
        self.name = settings.gemini_model

    async def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 800) -> LLMResponse:
        full = system_prompt + "\n\n" + user_prompt
        # google-generativeai usa API sincrónica; lo corremos en thread
        loop = asyncio.get_running_loop()

        def _call():
            return self._model.generate_content(
                full,
                generation_config={"max_output_tokens": max_tokens, "temperature": 0.2},
            )

        resp = await loop.run_in_executor(None, _call)
        text = (resp.text or "").strip()
        # estimación de costos: $0.0001 / 1K tokens input + $0.0004 / 1K tokens output (orden de magnitud)
        tokens_in = len(full.split())
        tokens_out = len(text.split())
        cost = tokens_in * 1e-7 + tokens_out * 4e-7
        return LLMResponse(
            text=text,
            model=self.name,
            version="2.0",
            cost_usd=cost,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            is_fallback=False,
        )
