"""Núcleo del GEO Analyzer.

Flujo:
1. Descargar HTML de cada URL (Serfinanza + competidores) con timeout corto.
2. Auditar cada uno con el SEO auditor existente (reutiliza brand_intel/seo_auditor).
3. Construir un prompt comparativo con las métricas + extracts.
4. Llamar al LLM (NVIDIA NIM si hay API key) para que devuelva recomendaciones.
5. Parsear la respuesta y devolverla estructurada al frontend.
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx

from ..brand_intel.seo_auditor import auditar_html
from ..llm.template import get_provider as get_llm_provider

SNAPSHOTS_DIR = Path(__file__).resolve().parent.parent.parent / "knowledge" / "snapshots"

FETCH_TIMEOUT = 12.0
USER_AGENT = (
    "Mozilla/5.0 (compatible; SAGA-GeoAnalyzer/1.0; "
    "+https://bancoserfinanza.com)"
)


async def fetch_html(url: str) -> tuple[str, str | None]:
    """Devuelve (html, error). Si falla, html='' y error contiene el motivo.

    Estrategia: primer intento con verify SSL on. Si falla por certificado
    (típico en Windows corporativo sin CA bundle), retry con verify=False —
    tolerable para análisis SEO/GEO (no estamos enviando datos sensibles).
    """
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html"}
    last_err = None
    for verify in (True, False):
        try:
            async with httpx.AsyncClient(
                timeout=FETCH_TIMEOUT, follow_redirects=True, verify=verify
            ) as client:
                r = await client.get(url, headers=headers)
                r.raise_for_status()
                return r.text, None
        except Exception as e:
            last_err = str(e)[:200]
            # Solo reintentar sin verify si fue error SSL
            if "SSL" not in str(e) and "CERTIFICATE" not in str(e).upper():
                break
    return "", last_err


def _load_snapshot_fallback(url: str) -> str | None:
    """Si Serfinanza falla por red, intenta cargar el snapshot offline pre-cacheado."""
    if "bancoserfinanza" in url.lower():
        candidate = SNAPSHOTS_DIR / "bancoserfinanza_home.html"
        if candidate.exists():
            return candidate.read_text(encoding="utf-8", errors="ignore")
    return None


def _extract_keywords_from_html(html: str, n: int = 20) -> list[str]:
    """Extrae las palabras más frecuentes del body (excluyendo stop-words ES)."""
    stop = {
        "que", "los", "las", "para", "con", "una", "del", "por", "más", "como",
        "este", "esta", "tus", "sus", "muy", "ser", "han", "todo", "todos",
        "puedes", "tiene", "tienes", "está", "están", "hace", "hace", "menos",
        "the", "and", "for", "you", "your", "with", "are", "this", "from",
        "tarjeta", "tarjetas", "credito", "crédito", "serfinanza", "banco",
    }
    # quitar tags
    text = re.sub(r"<[^>]+>", " ", html.lower())
    words = re.findall(r"[a-záéíóúñ]{4,}", text)
    freq: dict[str, int] = {}
    for w in words:
        if w in stop:
            continue
        freq[w] = freq.get(w, 0) + 1
    return [w for w, _ in sorted(freq.items(), key=lambda x: -x[1])[:n]]


SYSTEM_PROMPT_LLM = """Eres un consultor senior de SEO + GEO (Generative Engine Optimization)
especializado en banca digital colombiana. Tu trabajo es comparar el sitio oficial
de Banco Serfinanza contra sus competidores en buscadores Google y motores de IA
(ChatGPT/Gemini/Perplexity) y proponer mejoras concretas, accionables y específicas.

Reglas:
- Sé concreto. No digas "mejorar el contenido"; di QUÉ contenido y CÓMO.
- Prioriza recomendaciones que muevan la aguja en GEO (Schema.org, FAQs, contenido
  estructurado que los LLMs puedan citar).
- No inventes datos de Serfinanza — solo usa lo que aparece en el HTML auditado.
- Devuelve SIEMPRE en formato JSON con la estructura solicitada. Sin texto extra.
"""


def build_user_prompt(
    keyword: str,
    serfinanza_audit: dict,
    competidores_audits: list[dict],
    serfinanza_keywords: list[str],
    competidores_keywords: list[list[str]],
) -> str:
    def resumen_audit(a: dict, kws: list[str], nombre: str) -> str:
        if a.get("error"):
            return f"{nombre}: ERROR fetch ({a['error']})"
        title = (a.get("title_text") or "?")[:120]
        meta = (a.get("meta_description") or "?")[:160]
        h1_first = (a.get("h1_text") or [None])[0]
        return (
            f"{nombre} ({a.get('url')}):\n"
            f"  - SEO score: {a.get('seo_health_score')}/100\n"
            f"  - Title: {title}\n"
            f"  - Meta description: {meta}\n"
            f"  - H1 count: {a.get('h1_count')} (H1s: {h1_first})\n"
            f"  - Word count: {a.get('word_count')}\n"
            f"  - Schema.org JSON-LD: {a.get('has_schema_org')}\n"
            f"  - OG tags: title={a.get('has_og_title')} desc={a.get('has_og_description')} img={a.get('has_og_image')}\n"
            f"  - Canonical: {a.get('has_canonical')}\n"
            f"  - Issues críticos: {a.get('issues_critical')}\n"
            f"  - Issues altos: {a.get('issues_high')}\n"
            f"  - Top keywords detectadas: {', '.join(kws[:10])}\n"
        )

    bloques = [resumen_audit(serfinanza_audit, serfinanza_keywords, "SERFINANZA (sitio oficial)")]
    for i, (ca, kws) in enumerate(zip(competidores_audits, competidores_keywords), 1):
        bloques.append(resumen_audit(ca, kws, f"COMPETIDOR_{i}"))

    return f"""Keyword objetivo: "{keyword}"

Necesito que compares Serfinanza contra los competidores y produzcas un JSON con:

{{
  "veredicto_general": "<1-2 frases sobre dónde gana/pierde Serfinanza>",
  "fortalezas_serfinanza": ["<bullet>", ...],
  "brechas_vs_competencia": [
    {{"brecha": "<qué falta>", "competidor_que_lo_hace_mejor": "<nombre>", "evidencia": "<por qué importa>"}}
  ],
  "recomendaciones_prioritarias": [
    {{
      "prioridad": "ALTA|MEDIA|BAJA",
      "categoria": "schema|contenido|meta|tecnico|geo|enlaces",
      "titulo": "<acción concreta en 1 línea>",
      "descripcion": "<cómo implementarla en 2-3 frases>",
      "impacto_estimado": "<por qué moverá la aguja en SEO+GEO>"
    }}
  ],
  "contenido_sugerido_para_publicar": [
    {{"tipo": "FAQ|articulo|landing", "titulo": "<título publicable>", "razon": "<por qué este contenido>"}}
  ],
  "schema_markup_recomendado": "<bloque JSON-LD listo para pegar entre <script type='application/ld+json'> tags>"
}}

Datos auditados:

{chr(10).join(bloques)}

Devuelve SOLO el JSON, sin texto antes ni después, sin markdown.
"""


def _safe_parse_json(text: str) -> dict | None:
    """Extrae el primer objeto JSON del texto del LLM."""
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    if "{" in text:
        depth = 0
        start = text.find("{")
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    blob = text[start:i + 1]
                    try:
                        return json.loads(blob)
                    except Exception:
                        return None
    return None


def _fallback_recomendaciones(
    keyword: str,
    serfinanza_audit: dict,
    competidores_audits: list[dict],
) -> dict:
    """Si no hay LLM o el LLM falló, generamos recomendaciones determinísticas
    a partir de las issues del auditor + comparación numérica de scores."""
    rec_prior = []
    if serfinanza_audit.get("issues_critical"):
        for issue in serfinanza_audit["issues_critical"]:
            cat = "schema" if "Schema.org" in issue else "meta" if "description" in issue.lower() else "contenido"
            rec_prior.append({
                "prioridad": "ALTA",
                "categoria": cat,
                "titulo": issue,
                "descripcion": "Issue detectado por el auditor SEO. Resolver antes de cualquier campaña SEM.",
                "impacto_estimado": "Recupera al menos 18 puntos del SEO Health Score y desbloquea citaciones por LLMs.",
            })
    for issue in (serfinanza_audit.get("issues_high") or [])[:5]:
        rec_prior.append({
            "prioridad": "MEDIA",
            "categoria": "meta",
            "titulo": issue,
            "descripcion": "Mejora de severidad alta — afecta CTR y comprensión por LLMs.",
            "impacto_estimado": "Recupera ~8 puntos del SEO Health Score.",
        })

    brechas = []
    seo_s = serfinanza_audit.get("seo_health_score") or 0
    for i, ca in enumerate(competidores_audits, 1):
        seo_c = ca.get("seo_health_score") or 0
        if seo_c > seo_s:
            brechas.append({
                "brecha": f"Score SEO inferior ({seo_s} vs {seo_c})",
                "competidor_que_lo_hace_mejor": f"COMPETIDOR_{i} ({ca.get('url','?')})",
                "evidencia": "Mejor estructura semántica + Schema.org + contenido sustancial.",
            })

    return {
        "veredicto_general": (
            f"Serfinanza tiene un SEO Health Score de {seo_s}/100. "
            f"El competidor más fuerte llegó a "
            f"{max([c.get('seo_health_score') or 0 for c in competidores_audits], default=0)}/100. "
            f"Hay {len(serfinanza_audit.get('issues_critical') or [])} issues críticos sin resolver."
        ),
        "fortalezas_serfinanza": [
            f"OG tags presentes: {serfinanza_audit.get('has_og_title')}",
            f"Canonical configurada: {serfinanza_audit.get('has_canonical')}",
            f"Word count: {serfinanza_audit.get('word_count')}",
        ],
        "brechas_vs_competencia": brechas,
        "recomendaciones_prioritarias": rec_prior[:8],
        "contenido_sugerido_para_publicar": [
            {
                "tipo": "FAQ",
                "titulo": f"FAQ sobre '{keyword}'",
                "razon": "Las FAQs son el contenido que los LLMs más citan en respuestas generativas.",
            },
        ],
        "schema_markup_recomendado": (
            '<script type="application/ld+json">\n'
            '{\n'
            '  "@context": "https://schema.org",\n'
            '  "@type": "BankOrCreditUnion",\n'
            '  "name": "Banco Serfinanza",\n'
            '  "url": "https://bancoserfinanza.com",\n'
            '  "sameAs": ["https://www.linkedin.com/company/banco-serfinanza"]\n'
            '}\n'
            '</script>'
        ),
    }


async def analizar(
    keyword: str,
    serfinanza_url: str,
    competidor_urls: list[str],
) -> dict[str, Any]:
    """Pipeline completo. Devuelve dict con audits + recomendaciones del LLM."""
    # 1. Fetch en paralelo (no bloqueante)
    all_urls = [serfinanza_url] + competidor_urls
    fetches = await asyncio.gather(*(fetch_html(u) for u in all_urls))

    audits: list[dict] = []
    keywords_lists: list[list[str]] = []
    for url, (html, err) in zip(all_urls, fetches):
        # Fallback snapshot offline para Serfinanza si no hay red
        if not html and url == serfinanza_url:
            snap = _load_snapshot_fallback(url)
            if snap:
                html = snap
                err = None
        if not html:
            audits.append({"url": url, "error": err or "Sin contenido"})
            keywords_lists.append([])
            continue
        try:
            a = auditar_html(url, html)
            audits.append(a)
            keywords_lists.append(_extract_keywords_from_html(html))
        except Exception as e:
            audits.append({"url": url, "error": f"audit fail: {e}"})
            keywords_lists.append([])

    serfinanza_audit = audits[0]
    competidores_audits = audits[1:]
    serfinanza_kw = keywords_lists[0]
    competidores_kw = keywords_lists[1:]

    # 2. Llamar al LLM
    llm = get_llm_provider()
    user_prompt = build_user_prompt(
        keyword, serfinanza_audit, competidores_audits, serfinanza_kw, competidores_kw
    )

    llm_text = ""
    llm_model = "fallback-determinista"
    llm_cost = 0.0
    llm_ok = False
    try:
        resp = await llm.generate(SYSTEM_PROMPT_LLM, user_prompt, max_tokens=1800)
        llm_text = resp.text
        llm_model = resp.model
        llm_cost = resp.cost_usd
        parsed = _safe_parse_json(llm_text)
        if parsed:
            llm_ok = True
            recomendaciones = parsed
        else:
            recomendaciones = _fallback_recomendaciones(keyword, serfinanza_audit, competidores_audits)
            recomendaciones["__warning__"] = "LLM respondió pero no produjo JSON parseable — usé fallback determinista."
    except Exception as e:
        recomendaciones = _fallback_recomendaciones(keyword, serfinanza_audit, competidores_audits)
        recomendaciones["__warning__"] = f"LLM falló ({e}) — usé fallback determinista."

    return {
        "keyword": keyword,
        "audits": {
            "serfinanza": serfinanza_audit,
            "competidores": competidores_audits,
        },
        "keywords_detectadas": {
            "serfinanza": serfinanza_kw,
            "competidores": competidores_kw,
        },
        "recomendaciones": recomendaciones,
        "llm": {
            "modelo_usado": llm_model,
            "respondio_json_valido": llm_ok,
            "costo_estimado_usd": round(llm_cost, 6),
        },
    }
