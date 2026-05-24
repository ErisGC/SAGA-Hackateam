"""Endpoints REST del GEO Analyzer."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..api.deps import client_ip, db_session
from ..audit.hash_chain import write_audit
from .analyzer import analizar

router = APIRouter(prefix="/api/v1/geo-analyzer", tags=["geo-analyzer"])


class GeoAnalyzeRequest(BaseModel):
    keyword: str = Field(..., min_length=2, max_length=200, description="Keyword o pregunta a analizar")
    serfinanza_url: str = Field(
        "https://www.bancoserfinanza.com/",
        description="URL del sitio oficial de Serfinanza",
    )
    competidores: list[str] = Field(
        ...,
        min_length=1,
        max_length=5,
        description="Lista de URLs de competidores que aparecen en los primeros resultados de búsqueda",
    )


@router.post("/analyze")
async def analyze_endpoint(
    req: GeoAnalyzeRequest,
    ip: str = Depends(client_ip),
    session: AsyncSession = Depends(db_session),
) -> dict:
    """Escanea Serfinanza + competidores y devuelve recomendaciones GEO/SEO."""
    if not req.competidores:
        raise HTTPException(status_code=400, detail="Debes proveer al menos un competidor")

    resultado = await analizar(req.keyword, req.serfinanza_url, req.competidores)

    # Audit log de la decisión IA
    await write_audit(
        session,
        accion="GEO_ANALYZE",
        payload={
            "keyword": req.keyword,
            "serfinanza_url": req.serfinanza_url,
            "competidores": req.competidores,
            "modelo_usado": resultado.get("llm", {}).get("modelo_usado"),
            "veredicto": (resultado.get("recomendaciones") or {}).get("veredicto_general"),
        },
        usuario_id=None,
        modelo_ia_usado=resultado.get("llm", {}).get("modelo_usado"),
        ip_origen=ip,
    )

    return resultado


@router.get("/sugerir-competidores")
async def sugerir_competidores(keyword: str = "") -> dict:
    """Sugerencias precargadas de competidores típicos de Serfinanza en Colombia.
    Útil para que el usuario no parta desde cero."""
    base = [
        "https://www.bancodebogota.com/",
        "https://www.davivienda.com/",
        "https://www.bancolombia.com/",
        "https://www.bbva.com.co/",
        "https://www.bancoavvillas.com.co/",
        "https://www.bancopopular.com.co/",
        "https://www.scotiabankcolpatria.com/",
        "https://www.itau.co/",
    ]
    return {
        "keyword": keyword,
        "sugerencias": base,
        "nota": (
            "Estas son las 8 URLs típicas que dominan los primeros resultados de Google "
            "para queries bancarias en Colombia. Edita la lista según tu keyword específica."
        ),
    }
