"""Caribbean Spanish Engine — normalización lingüística para regionalismos del Caribe colombiano.

Mapea expresiones coloquiales a su forma bancaria estándar antes del retrieval.
Cumple RNF-9.2 (sección 8.9).
"""
from __future__ import annotations

import re
import unicodedata

REGIONALISMOS: dict[str, str] = {
    "fiao": "credito",
    "fiao'": "credito",
    "fiado": "credito",
    "una poquita": "un poco",
    "ñapa": "beneficio adicional",
    "echar pa'lante": "avanzar",
    "echar palante": "avanzar",
    "vaina": "asunto",
    "vaina'": "asunto",
    "manito": "amigo",
    "mano": "amigo",
    "qué fue": "que paso",
    "qué hubo": "que tal",
    "ajá": "claro",
    "chévere": "bueno",
    "bacano": "excelente",
    "berraco": "complicado",
    "berraquera": "excelente",
    "joda": "molestia",
    "cuchipanda": "fiesta",
    "tinto": "cafe",
    "guayabo": "resaca",
    "lambón": "adulador",
    "parce": "amigo",
    "parcero": "amigo",
    "rumbear": "festejar",
    "tirar paso": "bailar",
    "mondá": "asunto",
    "monda": "asunto",
    "qué pecao": "que lastima",
    "que pecao": "que lastima",
    "no joda": "increible",
    "erda": "vaya",
    "eche": "claro",
    "ombe": "hombre",
    "ome": "hombre",
    "marica": "amigo",
    "compai": "amigo",
    "compay": "amigo",
    "ñero": "amigo",
    "pelao": "joven",
    "pelaa": "joven",
    "chamba": "trabajo",
    "platica": "dinero",
    "plata": "dinero",
    "biyuyo": "dinero",
    "guita": "dinero",
    "mecato": "dinero",
    "lukas": "dinero",
    "moras": "atrasos",
    "tumbado": "estafado",
    "tumbar": "estafar",
    "amarrado": "tacaño",
    "guayabito": "endeudado",
    "encartao": "complicado",
    "encartado": "complicado",
}

SINONIMOS_BANCARIOS: dict[str, list[str]] = {
    "extracto": ["estado de cuenta", "factura", "movimientos", "resumen mensual"],
    "tarjeta de credito": ["tc", "plástica", "plastica", "tarjeta"],
    "cdt": ["certificado de deposito", "deposito a termino", "inversion a plazo"],
    "cuota de manejo": ["cobro mensual", "mantenimiento tarjeta"],
    "fecha de corte": ["cierre", "corte mensual"],
    "pago minimo": ["minimo a pagar", "pago obligatorio"],
    "pago total": ["saldo total", "pago completo"],
    "avance en efectivo": ["retiro tarjeta", "cash advance"],
    "tasa de interes": ["intereses", "tasa", "rate"],
    "app serfinanza": ["aplicacion", "aplicación", "app", "movil", "móvil"],
    "serfinanza virtual": ["banca en linea", "banca virtual", "banca por internet", "web"],
    "debito automatico": ["pago automatico", "domiciliacion"],
    "bloqueo de tarjeta": ["cancelar tarjeta", "anular tarjeta", "perdida tarjeta", "robo tarjeta"],
    "paz y salvo": ["certificado de no deuda", "certificacion de pago"],
    "simulador": ["calcular", "simulacion", "estimacion"],
    "supercdt": ["super cdt", "cdt premium", "cdt platinum"],
    "actualizar datos": ["cambiar informacion", "modificar perfil", "actualizacion"],
    "pignoracion": ["garantia con cdt", "aval con cdt"],
}


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalize_caribbean(text: str) -> str:
    """Reemplaza regionalismos por su forma estándar bancaria."""
    if not text:
        return text
    out = text.lower()
    # Sustituciones multi-palabra primero (orden por longitud descendente).
    for slang in sorted(REGIONALISMOS.keys(), key=len, reverse=True):
        std = REGIONALISMOS[slang]
        pattern = r"\b" + re.escape(slang) + r"\b"
        out = re.sub(pattern, std, out, flags=re.IGNORECASE)
    return out


def expand_query(query: str) -> list[str]:
    """Devuelve variantes expandidas de la query con sinónimos bancarios."""
    base = normalize_caribbean(query)
    base_clean = _strip_accents(base)
    variants = {base, base_clean}
    for canonical, syns in SINONIMOS_BANCARIOS.items():
        if canonical in base_clean:
            for s in syns:
                variants.add(base_clean.replace(canonical, s))
        for s in syns:
            if s in base_clean:
                variants.add(base_clean.replace(s, canonical))
    return [v for v in variants if v]


def detect_intent_bancaria(text: str) -> bool:
    """Detector simple de intención bancaria — usado por el clasificador out-of-scope."""
    keywords = {
        "tarjeta", "cdt", "credito", "crédito", "ahorros", "cuenta",
        "extracto", "saldo", "pago", "cuota", "tasa", "intereses",
        "app", "serfinanza", "banco", "virtual", "transferencia",
        "debito", "débito", "bloqueo", "bloquear", "perdi", "perdí",
        "robaron", "robo", "paz y salvo", "certificado", "supercdt",
        "pignoracion", "pignoración", "actualizar", "datos", "perfil",
        "registrarme", "ingresar", "login", "clave", "usuario", "otp",
        "platinum", "gold", "clasica", "clásica", "mastercard",
        "concierge", "sala vip", "puntos", "millas", "facturacion",
        "facturación", "diferir", "diferida", "cupo", "avance",
        "pignorar", "deposito", "depósito", "rendimiento",
        # --- fraude / no-reconocimiento ---
        "cobro", "cobraron", "cobraste", "cobraran", "cargo", "cargaron",
        "fraude", "fraudulento", "clonaron", "clonacion", "clonación",
        "reconozco", "reconozca", "desconozco", "desconocido", "extraño", "extrano",
        "no fui yo", "no autoricé", "no autorice",
        "movimiento", "transaccion", "transacción", "transacciones",
        # --- quejas / reclamos ---
        "queja", "reclamo", "reclamar", "reclamación", "molesto", "molesta",
        "no sirve", "demora", "tardando", "inaceptable", "frustrado",
        # --- promociones ---
        "promo", "promos", "promocion", "promoción", "promociones",
        "descuento", "descuentos", "beneficio", "beneficios", "oferta", "ofertas",
        "cashback", "2x1", "puntos serfinanza",
        # --- comercios aliados ---
        "olimpica", "olímpica", "exito", "éxito", "d1", "ara", "justo y bueno",
        "frisby", "corral", "crepes", "kfc", "mcdonald", "subway",
        "avianca", "latam", "decameron", "despegar", "booking",
        "falabella", "alkosto", "ktronix", "mercado libre",
        "cine colombia", "royal films", "netflix", "spotify", "crunchyroll",
        "mercado", "supermercado", "restaurante", "viaje", "viajes",
        "cine", "electrodomestico", "electrodoméstico", "entretenimiento",
        # --- saludos / despedidas ---
        "hola", "buenas", "buenos dias", "buenas tardes", "gracias",
    }
    text_norm = _strip_accents(text.lower())
    return any(k in text_norm for k in keywords)
