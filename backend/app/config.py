"""Configuración central — variables de entorno y constantes globales."""
from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "SAGA — Sistema Asesor Generativo Aumentado"
    app_version: str = "0.1.0"
    environment: str = os.getenv("SAGA_ENV", "hackathon")

    base_dir: Path = Path(__file__).resolve().parent.parent
    data_dir: Path = Path(__file__).resolve().parent.parent / "data"
    knowledge_dir: Path = Path(__file__).resolve().parent.parent / "knowledge"
    static_dir: Path = Path(__file__).resolve().parent.parent / "static"
    generated_dir: Path = Path(__file__).resolve().parent.parent / "data" / "generated"

    database_url: str = os.getenv(
        "SAGA_DATABASE_URL",
        f"sqlite+aiosqlite:///{(Path(__file__).resolve().parent.parent / 'data' / 'saga.db').as_posix()}",
    )

    google_api_key: str | None = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    gemini_model: str = os.getenv("SAGA_GEMINI_MODEL", "gemini-2.0-flash-exp")

    # NVIDIA NIM — opcional, gratis en build.nvidia.com
    nvidia_api_key: str | None = os.getenv("NVIDIA_API_KEY")
    nvidia_model: str = os.getenv("SAGA_NVIDIA_MODEL", "meta/llama-3.1-70b-instruct")
    nvidia_base_url: str = os.getenv("SAGA_NVIDIA_BASE", "https://integrate.api.nvidia.com/v1")

    secret_key: str = os.getenv("SAGA_SECRET_KEY", "saga-hackathon-2026-do-not-use-in-prod")
    jwt_alg: str = "HS256"
    jwt_ttl_minutes: int = 15
    refresh_ttl_minutes: int = 60 * 24 * 7

    rag_top_k_vector: int = 20
    rag_top_k_bm25: int = 20
    rag_top_final: int = 5
    # RRF scores son ~1/(60+rank) por lista; con 2-3 listas valor típico 0.02-0.05.
    # Bajamos umbral para mantener recall alto en el knowledge base de 4 PDFs.
    rag_min_score: float = 0.01

    undo_window_seconds: int = 300

    rate_limit_per_minute: int = 60

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.generated_dir.mkdir(parents=True, exist_ok=True)
