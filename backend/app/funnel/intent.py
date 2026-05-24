"""Detector de intención + AI Matching Engine.

El clasificador funciona en dos niveles:
1. Keywords (rápido, determinístico, sin LLM)
2. Refinamiento por comportamiento (eventos: uso de simulador, scroll, páginas)

El matching engine produce la recomendación de producto a partir del IntentSnapshot.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


# Catálogo de intenciones y sus señales léxicas
INTENT_KEYWORDS: dict[str, list[str]] = {
    "VIAJES_MILLAS": [
        "viaje", "viajar", "vacaciones", "millas", "puntos", "lifemiles",
        "avianca", "latam", "sala vip", "internacional", "exterior", "dolar",
        "dólar", "turismo", "tiquetes", "vuelo", "vuelos", "extranjero",
    ],
    "CASHBACK": [
        "cashback", "devolucion", "devolución", "reembolso", "compras",
        "supermercado", "gasolina",
    ],
    "BAJA_CUOTA": [
        "sin cuota", "cuota baja", "cuota de manejo", "barata", "economica",
        "económica", "gratis", "sin pago",
    ],
    "TC_BASICA": [
        "primera tarjeta", "mi primera", "nueva tarjeta", "tarjeta basica",
        "tarjeta básica", "tarjeta inicial", "clasica", "clásica",
    ],
    "TC_PREMIUM": [
        "platinum", "black", "premium", "exclusiva", "vip", "gold",
        "alto cupo", "concierge",
    ],
    "AHORRO": [
        "ahorrar", "ahorro", "guardar", "meta", "ahorro programado",
        "rendimiento", "cuenta de ahorros",
    ],
    "CDT": [
        "cdt", "depósito a término", "deposito a termino", "supercdt",
        "inversion plazo", "inversión a plazo", "tasa fija",
    ],
    "CREDITO_CONSUMO": [
        "crédito de consumo", "credito de consumo", "libre inversión",
        "libre inversion", "préstamo personal", "prestamo personal",
        "remodelar", "viaje pago", "comprar vehiculo", "comprar vehículo",
    ],
    "INDEPENDIENTES": [
        "freelancer", "independiente", "rappi", "mototaxista", "uber",
        "didi", "comerciante", "informal", "sin nomina", "sin nómina",
        "trabajo propio",
    ],
    "REQUISITOS": [
        "requisitos", "aprueban", "aprobacion", "aprobación", "score",
        "rechazado", "datacredito", "datacrédito", "centrales",
    ],
    "ESTUDIANTES": [
        "estudiante", "universitario", "primer empleo", "joven profesional",
        "recien graduado", "recién graduado", "sin experiencia",
    ],
    "HIPOTECA": [
        "hipoteca", "hipotecario", "casa", "vivienda", "apartamento",
        "comprar casa", "leasing",
    ],
}

# Patrones de objeción (capturan dudas/frenos típicos)
OBJECTION_PATTERNS: dict[str, list[str]] = {
    "cuota_alta": ["cuota muy alta", "muy cara", "cuota cara", "costosa",
                   "no quiero pagar", "sin cuota"],
    "muchos_requisitos": ["muchos requisitos", "difícil aprobar", "dificil aprobar",
                          "complicado", "rechazado", "no me aprueban"],
    "no_aprueban_freelancers": ["no aprueban freelancer", "soy independiente",
                                "sin nomina", "sin nómina", "no tengo contrato"],
    "tasa_alta": ["tasa muy alta", "interés alto", "interes alto", "usura"],
    "miedo_endeudarse": ["miedo endeudarme", "no quiero deuda", "endeudar"],
    "desconfianza": ["es seguro", "es confiable", "estafa", "fraude"],
}


def _norm(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def detect_intent_from_text(text: str) -> tuple[str, dict[str, int]]:
    """Devuelve (intent_principal, scores por intent)."""
    txt = _norm(text)
    scores: dict[str, int] = {}
    for intent, kws in INTENT_KEYWORDS.items():
        s = sum(1 for kw in kws if _norm(kw) in txt)
        if s:
            scores[intent] = s
    if not scores:
        return "GENERAL", {}
    principal = max(scores.items(), key=lambda x: x[1])[0]
    return principal, scores


def detect_objections(text: str) -> list[str]:
    txt = _norm(text)
    out = []
    for tag, kws in OBJECTION_PATTERNS.items():
        if any(_norm(k) in txt for k in kws):
            out.append(tag)
    return out


def is_question_an_objection(text: str) -> bool:
    """Heurística para clasificar una pregunta como objeción."""
    return bool(detect_objections(text))


@dataclass
class IntentResult:
    interes_principal: str
    objeciones: list[str]
    sensibilidad_precio: float
    intencion_score: float
    segmento_estimado: str
    producto_recomendado: str
    canal_preferido: str
    razonamiento: str


# Catálogo de productos del banco para el matching engine
CATALOGO_PRODUCTOS = {
    "TARJETA_TRAVEL_GOLD": {
        "nombre": "Tarjeta Travel Gold",
        "descripcion": "Tarjeta Mastercard Gold con millas Avianca + seguro de viaje internacional",
        "intent_objetivo": ["VIAJES_MILLAS"],
        "ventaja_diferencial": "1,5 puntos x cada $1.000 + sala VIP + seguro internacional",
        "cuota_manejo_cop": 28_900,
        "perfil_min_ingresos": 3_000_000,
    },
    "TARJETA_PLATINUM": {
        "nombre": "Tarjeta Platinum Mastercard",
        "descripcion": "Tarjeta premium con concierge 24/7 + sala VIP ilimitada + seguro USD 100K",
        "intent_objetivo": ["VIAJES_MILLAS", "TC_PREMIUM"],
        "ventaja_diferencial": "Concierge 24/7, sala VIP Priority Pass, seguro internacional USD 100.000",
        "cuota_manejo_cop": 39_900,
        "perfil_min_ingresos": 8_000_000,
    },
    "TARJETA_CLASICA": {
        "nombre": "Tarjeta Clásica Serfinanza",
        "descripcion": "Tu primera tarjeta — cupo desde $500.000 y aprobación ágil",
        "intent_objetivo": ["TC_BASICA", "BAJA_CUOTA", "ESTUDIANTES"],
        "ventaja_diferencial": "Cuota de manejo $18.500, ideal para empezar a construir historial",
        "cuota_manejo_cop": 18_500,
        "perfil_min_ingresos": 1_000_000,
    },
    "CREDITO_LIBRE_INVERSION": {
        "nombre": "Crédito de Libre Inversión",
        "descripcion": "Hasta 60 meses de plazo con tasa preferencial para clientes",
        "intent_objetivo": ["CREDITO_CONSUMO"],
        "ventaja_diferencial": "Tasa desde 14% E.A. con CDT pignorado, hasta 60 cuotas",
        "cuota_manejo_cop": 0,
        "perfil_min_ingresos": 1_500_000,
    },
    "SUPER_CDT": {
        "nombre": "SuperCDT Serfinanza",
        "descripcion": "12,80% E.A. a 360 días — la mejor tasa del mercado para inversión a plazo",
        "intent_objetivo": ["CDT", "AHORRO"],
        "ventaja_diferencial": "Hasta 130 puntos básicos por encima del CDT regular + gestor patrimonial",
        "cuota_manejo_cop": 0,
        "perfil_min_ingresos": 5_000_000,
    },
    "MICROCREDITO_INDEPENDIENTES": {
        "nombre": "Microcrédito Tu Trabajo",
        "descripcion": "Crédito diseñado para independientes, freelancers y trabajadores informales",
        "intent_objetivo": ["INDEPENDIENTES", "CREDITO_CONSUMO"],
        "ventaja_diferencial": "Sin certificación laboral, evaluación por transacciones",
        "cuota_manejo_cop": 0,
        "perfil_min_ingresos": 800_000,
    },
}


def match_product(intent: str, sensibilidad_precio: float, segmento: str) -> tuple[str, str]:
    """Devuelve (producto_id, razonamiento) — el mejor match dado el perfil vivo."""
    # Mapeo por intent principal
    candidatos = [
        pid for pid, p in CATALOGO_PRODUCTOS.items()
        if intent in p["intent_objetivo"]
    ]
    if not candidatos:
        # Fallback general
        return ("TARJETA_CLASICA", "Sin match específico — sugerimos producto de entrada")
    if len(candidatos) == 1:
        return (candidatos[0], f"Match único por intent={intent}")
    # Múltiples candidatos: discriminar por sensibilidad precio + segmento
    if sensibilidad_precio > 0.6:
        # quiere algo barato
        ordenados = sorted(candidatos, key=lambda p: CATALOGO_PRODUCTOS[p]["cuota_manejo_cop"])
        return (ordenados[0], f"Cliente sensible a precio — priorizamos cuota baja")
    if segmento == "PREMIUM":
        ordenados = sorted(candidatos, key=lambda p: -CATALOGO_PRODUCTOS[p]["cuota_manejo_cop"])
        return (ordenados[0], f"Segmento PREMIUM — priorizamos beneficios premium")
    # Default: el segundo más barato (típicamente el Gold)
    ordenados = sorted(candidatos, key=lambda p: CATALOGO_PRODUCTOS[p]["cuota_manejo_cop"])
    pick = ordenados[1] if len(ordenados) > 1 else ordenados[0]
    return (pick, f"Match intermedio por intent={intent}")
