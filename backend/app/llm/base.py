"""Interfaz LLM — permite swapear entre Gemini, OpenAI, fallback."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class LLMResponse:
    text: str
    model: str
    version: str
    cost_usd: float
    tokens_in: int
    tokens_out: int
    is_fallback: bool = False


class LLMProvider(Protocol):
    name: str

    async def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 800) -> LLMResponse: ...
