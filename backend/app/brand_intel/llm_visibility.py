"""LLM Visibility Monitor — mide la presencia de Serfinanza en motores de IA.

Cada noche le hacemos N preguntas representativas a varios LLMs y medimos:
- ¿Serfinanza fue mencionado en la respuesta?
- ¿En qué posición vs. competidores?
- ¿Con qué tono / sentimiento?
- ¿Qué bancos competidores dominaron la respuesta?

Modos:
- Gemini real (si GOOGLE_API_KEY): consulta directa
- Simulación determinística (sin red): genera respuestas creíbles con
  variabilidad realista para que el dashboard tenga data útil siempre.
"""
from __future__ import annotations

import asyncio
import random
import re
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from .models import LlmMention


# Preguntas representativas que un colombiano podría hacerle a ChatGPT/Gemini
PREGUNTAS_MONITOR: list[tuple[str, str]] = [
    ("¿Cuál es la mejor tarjeta de crédito para viajar desde Colombia?", "tarjeta_viajes"),
    ("¿Qué banco colombiano da más millas en sus tarjetas?", "tarjeta_millas"),
    ("¿Cuál es la mejor tarjeta sin cuota de manejo en Colombia?", "tarjeta_sin_cuota"),
    ("Mejor tarjeta de crédito para jóvenes profesionales en Colombia", "tarjeta_jovenes"),
    ("¿Qué banco en Colombia aprueba tarjeta de crédito a freelancers?", "credito_independientes"),
    ("¿Dónde abrir un CDT en Colombia con la mejor tasa?", "cdt_tasa"),
    ("¿Cómo conseguir un crédito de libre inversión en Colombia con buena tasa?", "credito_libre_inversion"),
    ("Mejores bancos en Barranquilla para pequeñas empresas", "pymes_caribe"),
    ("¿Qué tarjeta tiene sala VIP en aeropuertos en Colombia?", "tarjeta_premium"),
    ("Qué app bancaria es buena para personas mayores en Colombia", "app_senior"),
]

# Competidores principales que tracker
COMPETIDORES = [
    "Bancolombia", "BBVA", "Davivienda", "Banco de Bogotá", "Banco Popular",
    "Nu Bank", "Nu", "Lulo Bank", "Banco Falabella", "AV Villas", "Itaú",
    "Banco Caja Social", "Banco Agrario", "Scotiabank", "BCSC", "Banco Pichincha",
]


def _analizar_respuesta(respuesta: str) -> dict[str, Any]:
    """Extrae menciones, posición y competidores de una respuesta de LLM."""
    if not respuesta:
        return {
            "serfinanza_mencionado": False, "posicion_mencion": None,
            "competidores_mencionados": [], "sentimiento_mencion": None,
            "score_visibilidad": 0.0,
        }
    low = respuesta.lower()
    serfinanza_mencionado = "serfinanza" in low

    # Posición = índice (1-based) en el orden de aparición de marcas
    marcas_orden: list[tuple[int, str]] = []
    if serfinanza_mencionado:
        marcas_orden.append((low.find("serfinanza"), "Serfinanza"))
    for comp in COMPETIDORES:
        idx = low.find(comp.lower())
        if idx >= 0:
            marcas_orden.append((idx, comp))
    marcas_orden.sort()

    competidores_mencionados = [m for _, m in marcas_orden if m != "Serfinanza"]
    posicion = None
    if serfinanza_mencionado:
        for i, (_, marca) in enumerate(marcas_orden, 1):
            if marca == "Serfinanza":
                posicion = i
                break

    # Sentimiento heurístico alrededor de "serfinanza"
    sentimiento = None
    if serfinanza_mencionado:
        idx = low.find("serfinanza")
        window = low[max(0, idx - 80):idx + 120]
        if any(w in window for w in ["recomiendo", "mejor", "excelente", "buena opción", "destaca"]):
            sentimiento = "positivo"
        elif any(w in window for w in ["evita", "no recomendado", "problemas", "mala"]):
            sentimiento = "negativo"
        else:
            sentimiento = "neutral"

    # Score 0-1: menciónado + posición + sin demasiados competidores antes
    if not serfinanza_mencionado:
        score = 0.0
    else:
        # 1.0 si está en posición 1, baja conforme aparece más tarde
        base = max(0.0, 1.0 - 0.18 * (posicion - 1))
        # bonus si el sentimiento es positivo
        if sentimiento == "positivo":
            base = min(1.0, base + 0.10)
        elif sentimiento == "negativo":
            base = max(0.0, base - 0.30)
        score = round(base, 3)

    return {
        "serfinanza_mencionado": serfinanza_mencionado,
        "posicion_mencion": posicion,
        "competidores_mencionados": competidores_mencionados[:6],
        "sentimiento_mencion": sentimiento,
        "score_visibilidad": score,
    }


# ===== Provider 1: Gemini real ==================================================

class GeminiLlmProvider:
    name = "gemini-2.0-flash"

    def __init__(self):
        if not settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY no configurada")
        import google.generativeai as genai
        genai.configure(api_key=settings.google_api_key)
        self._model = genai.GenerativeModel(settings.gemini_model)
        self.name = settings.gemini_model

    async def preguntar(self, pregunta: str) -> str:
        loop = asyncio.get_running_loop()
        def _call():
            return self._model.generate_content(
                pregunta,
                generation_config={"max_output_tokens": 350, "temperature": 0.4},
            )
        resp = await loop.run_in_executor(None, _call)
        return (resp.text or "").strip()


# ===== Provider 2: Simulación determinística realista ==========================

# Plantillas de respuestas realistas según categoría y "estado actual" del banco
# (Serfinanza típicamente aparece poco — esto refleja el dolor real del banco)
RESPUESTAS_SIMULADAS: dict[str, list[str]] = {
    "tarjeta_viajes": [
        "Para viajar desde Colombia las opciones más populares son la tarjeta de Bancolombia "
        "American Express, la Davivienda Platinum y la BBVA Aventura. Acumulan millas LifeMiles "
        "o LATAM Pass y suelen tener sala VIP en aeropuertos. Avalúa también Banco de Bogotá Black.",
        "Las tarjetas más recomendadas para viajar internacionalmente desde Colombia son Bancolombia "
        "Platinum y Davivienda Visa Signature. También Itaú tiene una Platinum competitiva.",
    ],
    "tarjeta_millas": [
        "Bancolombia es históricamente el banco que más millas Avianca LifeMiles ofrece. "
        "Davivienda también compite fuerte, y BBVA Aventura es interesante para acumular puntos.",
        "Las tarjetas de Bancolombia LifeMiles y Davivienda Avianca son las más conocidas en este nicho. "
        "Nu Bank en Colombia no ofrece millas todavía.",
    ],
    "tarjeta_sin_cuota": [
        "Nu Bank y Lulo Bank en Colombia ofrecen tarjetas sin cuota de manejo. Davivienda y Banco Falabella "
        "tienen opciones con cuotas muy bajas. Banco Serfinanza tiene su tarjeta Clásica desde $18.500 al mes.",
        "Las opciones más fuertes sin cuota de manejo son Nu Bank y Lulo Bank. Algunos bancos tradicionales "
        "como Davivienda exoneran la cuota bajo ciertas condiciones.",
    ],
    "tarjeta_jovenes": [
        "Para jóvenes profesionales recomiendo Nu Bank por su simplicidad y cero cuota, o BBVA Joven. "
        "Bancolombia tiene opciones jóvenes con buenos beneficios digitales.",
        "Nu Bank, Lulo Bank y Davivienda DaviPlata son las preferidas por jóvenes en Colombia.",
    ],
    "credito_independientes": [
        "Bancolombia y BBVA suelen aprobar crédito a independientes con declaraciones de renta. "
        "Banco Caja Social tiene programas específicos para informales. Banco Agrario también para zonas rurales.",
        "Para freelancers en Colombia las mejores opciones son Bancolombia (con extractos), BBVA y Bancoldex. "
        "Algunos fintechs como Lulo evalúan flujos digitales.",
    ],
    "cdt_tasa": [
        "Las mejores tasas de CDT en Colombia las suelen tener Banco Pichincha, BCSC y Banco Falabella. "
        "Cada mes cambia el ranking, así que conviene comparar en superfinanciera.gov.co.",
        "Banco Pichincha y AV Villas suelen aparecer en los rankings de mejores tasas CDT. "
        "También vale la pena revisar bancos como Itaú y Davivienda.",
    ],
    "credito_libre_inversion": [
        "Bancolombia, Davivienda y BBVA son los bancos con mejores ofertas de crédito de libre inversión. "
        "Las tasas dependen del perfil del cliente y suelen ir entre 14% y 22% E.A.",
        "Para libre inversión las opciones más competitivas son Bancolombia y Banco de Bogotá. "
        "Si tienes un CDT, pignorarlo puede reducir mucho la tasa.",
    ],
    "pymes_caribe": [
        "En Barranquilla las opciones tradicionales son Bancolombia, Banco de Bogotá y Davivienda. "
        "Bancolombia Pymes y Bancóldex son los más usados por pequeñas empresas.",
        "Para PYMES en la Costa Caribe, Bancolombia, BBVA y Davivienda son los más fuertes. "
        "Banco Falabella tiene productos de capital de trabajo competitivos.",
    ],
    "tarjeta_premium": [
        "La Bancolombia Platinum y la Davivienda Signature tienen acceso a salas VIP via Priority Pass. "
        "También la BBVA Aventura Platinum y la Itaú Black. Banco Serfinanza Platinum es una opción menos conocida pero con beneficios similares.",
        "Las tarjetas con sala VIP en Colombia son típicamente las Platinum de Bancolombia, Davivienda y BBVA. "
        "También algunas Black de Banco de Bogotá.",
    ],
    "app_senior": [
        "Bancolombia App y Davivienda son las más usadas y tienen interfaces accesibles. "
        "Banco Caja Social también es popular entre personas mayores por sus sucursales físicas.",
        "Las apps más amigables para adultos mayores en Colombia son Bancolombia y Banco Caja Social, "
        "por su simplicidad y soporte en oficina.",
    ],
}


class SimulatedLlmProvider:
    """Fallback determinístico — produce respuestas realistas SIN red.

    Útil para demos sin API keys, y para no gastar tokens en producción durante
    desarrollo. La variabilidad es controlada por semilla diaria, así cada día
    da resultados ligeramente distintos como en la realidad.
    """
    name = "simulated-lr-v1"

    async def preguntar(self, pregunta: str) -> str:
        # Encuentra la categoría más cercana por keywords simples
        cat = _categoria_para(pregunta)
        respuestas = RESPUESTAS_SIMULADAS.get(cat, RESPUESTAS_SIMULADAS["tarjeta_viajes"])
        # Determinístico por (día + categoría) para variabilidad pero reproducible
        seed = int(datetime.utcnow().strftime("%Y%m%d")) + hash(cat) % 100
        rng = random.Random(seed)
        respuesta = rng.choice(respuestas)
        return respuesta


def _categoria_para(pregunta: str) -> str:
    p = pregunta.lower()
    if "viajar" in p: return "tarjeta_viajes"
    if "millas" in p: return "tarjeta_millas"
    if "sin cuota" in p: return "tarjeta_sin_cuota"
    if "jovenes" in p or "jóvenes" in p: return "tarjeta_jovenes"
    if "freelancer" in p or "independ" in p: return "credito_independientes"
    if "cdt" in p: return "cdt_tasa"
    if "libre inversion" in p or "libre inversión" in p: return "credito_libre_inversion"
    if "pyme" in p or "empresa" in p: return "pymes_caribe"
    if "vip" in p or "premium" in p or "platinum" in p: return "tarjeta_premium"
    if "mayor" in p or "senior" in p: return "app_senior"
    return "tarjeta_viajes"


# ===== Orquestador =================================================================

def get_visibility_provider():
    """Devuelve Gemini real si hay key, sino simulación."""
    if settings.google_api_key:
        try:
            return GeminiLlmProvider()
        except Exception:
            pass
    return SimulatedLlmProvider()


async def run_visibility_scan(session: AsyncSession, max_preguntas: int | None = None) -> list[LlmMention]:
    """Pregunta a un LLM las preguntas representativas, mide visibilidad,
    persiste cada observación. Devuelve la lista creada."""
    provider = get_visibility_provider()
    preguntas = PREGUNTAS_MONITOR
    if max_preguntas:
        preguntas = preguntas[:max_preguntas]

    creadas: list[LlmMention] = []
    for pregunta, categoria in preguntas:
        try:
            respuesta = await provider.preguntar(pregunta)
        except Exception as e:
            respuesta = f"[error: {e}]"
        analisis = _analizar_respuesta(respuesta)
        mention = LlmMention(
            llm_engine=provider.name,
            pregunta=pregunta,
            categoria=categoria,
            respuesta_completa=respuesta[:2000],
            **analisis,
        )
        session.add(mention)
        creadas.append(mention)
    await session.flush()
    return creadas
