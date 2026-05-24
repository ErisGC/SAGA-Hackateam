"""SEO Auditor — analiza HTML del sitio y produce score + issues priorizadas.

Sin dependencias externas (regex puro). En producción se cambia por BeautifulSoup,
pero para el reto este enfoque es suficiente y zero-install.

Lee snapshots HTML de `backend/knowledge/snapshots/` — en producción el scraper
real reemplaza esto.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from .models import SeoSnapshot


SNAPSHOTS_DIR = settings.knowledge_dir / "snapshots"


# Reglas SEO calibradas (basadas en mejores prácticas Google + GEO)
SEO_RULES = {
    "title_length": {"min": 30, "max": 65, "ideal": (50, 60)},
    "meta_description_length": {"min": 70, "max": 160, "ideal": (140, 160)},
    "h1_count_ideal": 1,
    "max_imgs_without_alt_ratio": 0.10,
    "min_word_count": 300,
}


def _re_text(pattern: str, html: str, flags=re.IGNORECASE | re.DOTALL) -> str | None:
    m = re.search(pattern, html, flags)
    if not m:
        return None
    text = m.group(1) if m.groups() else m.group(0)
    return re.sub(r"\s+", " ", text).strip()


def _re_all(pattern: str, html: str, flags=re.IGNORECASE | re.DOTALL) -> list[str]:
    return [re.sub(r"\s+", " ", m).strip() for m in re.findall(pattern, html, flags)]


def _strip_tags(html: str) -> str:
    txt = re.sub(r"<script[^>]*>.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    txt = re.sub(r"<style[^>]*>.*?</style>", " ", txt, flags=re.DOTALL | re.IGNORECASE)
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def auditar_html(url: str, html: str) -> dict[str, Any]:
    """Audita un HTML y devuelve dict con todas las métricas + issues priorizadas."""
    title = _re_text(r"<title[^>]*>(.*?)</title>", html) or ""
    meta_desc = _re_text(r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']*)["\']', html) or ""

    h1_tags = _re_all(r"<h1[^>]*>(.*?)</h1>", html)
    h2_tags = _re_all(r"<h2[^>]*>(.*?)</h2>", html)
    img_tags = _re_all(r"<img[^>]*>", html)
    img_without_alt = sum(1 for img in img_tags if not re.search(r'\salt\s*=\s*["\'][^"\']+["\']', img))

    links = _re_all(r'<a[^>]*href=["\']([^"\']+)["\']', html)
    link_internal = sum(1 for l in links if (l.startswith("/") or l.startswith("#") or "bancoserfinanza" in l))
    link_external = len(links) - link_internal

    word_count = len(_strip_tags(html).split())

    has_og_title = bool(re.search(r'<meta[^>]*property=["\']og:title', html, re.IGNORECASE))
    has_og_description = bool(re.search(r'<meta[^>]*property=["\']og:description', html, re.IGNORECASE))
    has_og_image = bool(re.search(r'<meta[^>]*property=["\']og:image', html, re.IGNORECASE))
    has_schema = bool(re.search(r'application/ld\+json', html, re.IGNORECASE))
    has_canonical = bool(re.search(r'<link[^>]*rel=["\']canonical', html, re.IGNORECASE))

    # --- Issues clasificadas por severidad ---
    issues_critical, issues_high, issues_medium = [], [], []

    if not title:
        issues_critical.append("Falta etiqueta <title>")
    elif len(title) < SEO_RULES["title_length"]["min"]:
        issues_high.append(f"Title muy corto ({len(title)} chars) — ideal 50-60")
    elif len(title) > SEO_RULES["title_length"]["max"]:
        issues_high.append(f"Title muy largo ({len(title)} chars) — Google truncará en SERP")

    if not meta_desc:
        issues_critical.append("Falta meta description — Google generará una automática (mala señal GEO)")
    elif len(meta_desc) < SEO_RULES["meta_description_length"]["min"]:
        issues_high.append(f"Meta description muy corta ({len(meta_desc)} chars)")
    elif len(meta_desc) > SEO_RULES["meta_description_length"]["max"]:
        issues_medium.append(f"Meta description excede 160 chars ({len(meta_desc)})")

    if len(h1_tags) == 0:
        issues_critical.append("Falta etiqueta <h1> — crítico para SEO y comprensión de LLMs")
    elif len(h1_tags) > 1:
        issues_high.append(f"Hay {len(h1_tags)} <h1> — debería existir uno solo")

    if img_tags and img_without_alt / len(img_tags) > SEO_RULES["max_imgs_without_alt_ratio"]:
        issues_medium.append(f"{img_without_alt}/{len(img_tags)} imágenes sin atributo alt (accesibilidad + SEO)")

    if not has_og_title:
        issues_high.append("Falta og:title — sin esto las redes y LLMs no entienden el título compartido")
    if not has_og_description:
        issues_high.append("Falta og:description")
    if not has_og_image:
        issues_medium.append("Falta og:image — los previews al compartir se ven mal")

    if not has_schema:
        issues_critical.append("Falta Schema.org JSON-LD (BankOrCreditUnion) — CRÍTICO para GEO/IA generativa")

    if not has_canonical:
        issues_medium.append("Falta link rel='canonical' — riesgo de contenido duplicado")

    if word_count < SEO_RULES["min_word_count"]:
        issues_medium.append(f"Solo {word_count} palabras — Google y LLMs prefieren páginas con contenido sustancial")

    # --- Score ---
    score = 100
    score -= 18 * len(issues_critical)
    score -= 8 * len(issues_high)
    score -= 3 * len(issues_medium)
    score = max(0, min(100, score))

    return {
        "url": url,
        "title_text": title or None,
        "title_length": len(title),
        "meta_description": meta_desc or None,
        "meta_description_length": len(meta_desc),
        "h1_count": len(h1_tags),
        "h1_text": h1_tags[:5],
        "h2_count": len(h2_tags),
        "img_count": len(img_tags),
        "img_without_alt": img_without_alt,
        "link_count_internal": link_internal,
        "link_count_external": link_external,
        "word_count": word_count,
        "has_og_title": has_og_title,
        "has_og_description": has_og_description,
        "has_og_image": has_og_image,
        "has_schema_org": has_schema,
        "has_canonical": has_canonical,
        "seo_health_score": score,
        "issues_critical": issues_critical,
        "issues_high": issues_high,
        "issues_medium": issues_medium,
        "raw_html_chars": len(html),
    }


async def run_audit(session: AsyncSession, snapshot_file: str = "bancoserfinanza_home.html") -> SeoSnapshot:
    """Ejecuta auditoría completa y persiste un snapshot en BD."""
    path = SNAPSHOTS_DIR / snapshot_file
    if not path.exists():
        raise FileNotFoundError(f"Snapshot {path} no existe")
    html = path.read_text(encoding="utf-8")
    audit = auditar_html("https://bancoserfinanza.com/", html)

    snap = SeoSnapshot(
        url=audit["url"],
        title_text=audit["title_text"],
        title_length=audit["title_length"],
        meta_description=audit["meta_description"],
        meta_description_length=audit["meta_description_length"],
        h1_count=audit["h1_count"],
        h1_text=audit["h1_text"],
        h2_count=audit["h2_count"],
        img_count=audit["img_count"],
        img_without_alt=audit["img_without_alt"],
        link_count_internal=audit["link_count_internal"],
        link_count_external=audit["link_count_external"],
        word_count=audit["word_count"],
        has_og_title=audit["has_og_title"],
        has_og_description=audit["has_og_description"],
        has_og_image=audit["has_og_image"],
        has_schema_org=audit["has_schema_org"],
        has_canonical=audit["has_canonical"],
        seo_health_score=audit["seo_health_score"],
        issues_critical=audit["issues_critical"],
        issues_high=audit["issues_high"],
        issues_medium=audit["issues_medium"],
        raw_html_chars=audit["raw_html_chars"],
        metadata_json={"snapshot_file": snapshot_file},
    )
    session.add(snap)
    await session.flush()
    return snap
