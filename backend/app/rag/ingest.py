"""Ingesta de los 4 documentos de conocimiento.

Chunking semántico por sección (respeta encabezados markdown), enriquecimiento
de metadata (documento, página estimada, sección), y construcción del índice
en memoria + persistencia ligera en SQLite.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from ..config import settings


@dataclass
class KnowledgeChunk:
    id: str
    documento: str
    documento_nombre_amigable: str
    pagina: int
    seccion: str
    contenido: str
    tipo: str = "texto"  # texto | tabla | lista
    agente_objetivo: str = "generalista"


DOC_META = {
    "pdf1_tarjeta_credito.md": {
        "nombre_amigable": "Tarjeta de Crédito Serfinanza",
        "agente_principal": "productos",
    },
    "pdf3_cdt.md": {
        "nombre_amigable": "Certificado de Depósito a Término (CDT)",
        "agente_principal": "portafolio",
    },
    "pdf4_app_registro.md": {
        "nombre_amigable": "Registro y activación de la App Serfinanza",
        "agente_principal": "banca",
    },
    "pdf5_extracto.md": {
        "nombre_amigable": "Extracto bancario de productos de crédito",
        "agente_principal": "asesoramiento",
    },
    "pdf6_promociones.md": {
        "nombre_amigable": "Beneficios y Promociones Serfinanza",
        "agente_principal": "productos",
    },
}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _split_into_sections(md: str) -> list[tuple[str, str]]:
    """Divide el markdown por encabezados de Sección. Devuelve [(seccion, texto), ...]."""
    blocks: list[tuple[str, str]] = []
    pattern = re.compile(r"^##\s+(.+?)$", re.MULTILINE)
    matches = list(pattern.finditer(md))
    if not matches:
        return [("Documento completo", md)]
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md)
        title = m.group(1).strip()
        body = md[start:end].strip()
        if body:
            blocks.append((title, body))
    return blocks


def _split_section_into_chunks(body: str, target_tokens: int = 350) -> list[str]:
    """Subdivide secciones largas respetando subsecciones (### y párrafos)."""
    sub_pattern = re.compile(r"^###\s+(.+?)$", re.MULTILINE)
    matches = list(sub_pattern.finditer(body))
    if not matches:
        # un solo chunk si la sección es pequeña, varios si es grande
        if _approx_tokens(body) <= target_tokens * 1.5:
            return [body]
        # split por párrafos
        paras = [p.strip() for p in body.split("\n\n") if p.strip()]
        chunks: list[str] = []
        current = ""
        for p in paras:
            if _approx_tokens(current + "\n\n" + p) > target_tokens and current:
                chunks.append(current.strip())
                current = p
            else:
                current = (current + "\n\n" + p).strip()
        if current:
            chunks.append(current.strip())
        return chunks
    out: list[str] = []
    for i, m in enumerate(matches):
        sub_start = m.start()
        sub_end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        out.append(body[sub_start:sub_end].strip())
    return out


def _approx_tokens(text: str) -> int:
    # heurística simple: 1 token ~ 0.75 palabras
    return int(len(text.split()) / 0.75)


def load_knowledge_chunks() -> list[KnowledgeChunk]:
    """Carga los 4 documentos del directorio knowledge/ y produce chunks listos."""
    chunks: list[KnowledgeChunk] = []
    page_estimator = 1
    for fname, meta in DOC_META.items():
        path: Path = settings.knowledge_dir / fname
        if not path.exists():
            continue
        md = path.read_text(encoding="utf-8")
        sections = _split_into_sections(md)
        for sec_title, sec_body in sections:
            page_estimator += 1
            sub_chunks = _split_section_into_chunks(sec_body)
            for j, sub in enumerate(sub_chunks):
                chunk_id = _hash(f"{fname}::{sec_title}::{j}::{sub[:64]}")
                # detección rudimentaria de tipo
                tipo = "tabla" if ("|" in sub and sub.count("|") > 4) else (
                    "lista" if re.search(r"^\s*[-*]\s", sub, re.MULTILINE) else "texto"
                )
                chunks.append(
                    KnowledgeChunk(
                        id=chunk_id,
                        documento=fname,
                        documento_nombre_amigable=meta["nombre_amigable"],
                        pagina=page_estimator,
                        seccion=sec_title,
                        contenido=sub,
                        tipo=tipo,
                        agente_objetivo=meta["agente_principal"],
                    )
                )
    return chunks
