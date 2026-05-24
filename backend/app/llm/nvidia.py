"""Adaptador NVIDIA NIM — API compatible OpenAI, hosted en integrate.api.nvidia.com.

Para activarlo:
1. Crear cuenta gratis en https://build.nvidia.com
2. Generar API key personal
3. Exportar NVIDIA_API_KEY=nvapi-xxxx (o ponerlo en backend/.env)
4. Opcional: SAGA_NVIDIA_MODEL para cambiar de modelo
   (default: meta/llama-3.1-70b-instruct, también disponibles 405B, Mistral Large, Nemotron, …)

Sin la key, el sistema cae automáticamente al provider de fallback (template determinista).
"""
from __future__ import annotations

import httpx

from ..config import settings
from .base import LLMResponse


class NvidiaProvider:
    name = "nvidia-nim"

    def __init__(self) -> None:
        if not settings.nvidia_api_key:
            raise RuntimeError("NVIDIA_API_KEY no configurada")
        self.api_key = settings.nvidia_api_key
        self.model = settings.nvidia_model
        self.base_url = settings.nvidia_base_url.rstrip("/")
        self.name = f"nvidia-nim/{self.model}"

    async def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 800) -> LLMResponse:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "top_p": 0.95,
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        choice = (data.get("choices") or [{}])[0]
        text = (choice.get("message") or {}).get("content", "").strip()
        usage = data.get("usage") or {}
        tokens_in = int(usage.get("prompt_tokens", 0) or len(system_prompt.split()) + len(user_prompt.split()))
        tokens_out = int(usage.get("completion_tokens", 0) or len(text.split()))
        # NVIDIA NIM en tier gratuito = $0 (rate-limited). Estimación nominal igual:
        cost = 0.0
        return LLMResponse(
            text=text,
            model=self.name,
            version="1.0",
            cost_usd=cost,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            is_fallback=False,
        )
