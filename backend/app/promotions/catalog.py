"""Catálogo estructurado de promociones vigentes.

Esto es la versión "ejecutable" del PDF 6. Permite:
- Filtrar por tier (Clásica / Gold / Platinum)
- Filtrar por categoría (supermercado / restaurante / viajes / etc.)
- Recuperar promo top por intent
- Mostrar vigencia y restricciones

Para actualizarlas: editar este archivo Y `knowledge/pdf6_promociones.md`.
SAGA detecta los cambios al reiniciar (sin reentrenar el modelo).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal


Tier = Literal["CLASICA", "GOLD", "PLATINUM"]
Categoria = Literal[
    "supermercado", "restaurante", "viajes", "electronica",
    "entretenimiento", "salud", "vestuario", "estacional",
]


@dataclass
class Promo:
    id: str
    comercio: str
    titulo: str
    descripcion: str
    categoria: Categoria
    tiers_aplica: list[Tier]
    vigencia_inicio: date
    vigencia_fin: date
    descuento_pct: int | None = None
    cashback_pct: int | None = None
    cuotas_sin_interes: int | None = None
    tope_descuento_cop: int | None = None
    compra_minima_cop: int | None = None
    restricciones: list[str] = field(default_factory=list)
    cupon_url: str | None = None

    def vigente(self, ref: date | None = None) -> bool:
        ref = ref or date.today()
        return self.vigencia_inicio <= ref <= self.vigencia_fin


# Catálogo realista (mismas promos que están en pdf6_promociones.md).
# Actualizar mensualmente.
CATALOGO: list[Promo] = [
    # --- Supermercados ---
    Promo(
        id="OLIM-10-GOLD", comercio="Olímpica", titulo="10% descuento + 12 cuotas sin interés",
        descripcion="Descuento 10% al pagar con Serfinanza Gold o Platinum. Diferimiento a 12 cuotas sin interés en compras superiores a $300.000 COP.",
        categoria="supermercado", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 5, 1), vigencia_fin=date(2026, 6, 30),
        descuento_pct=10, cuotas_sin_interes=12, tope_descuento_cop=200_000,
        restricciones=["Tope $200.000 COP / mes", "Cobertura nacional"],
    ),
    Promo(
        id="EXITO-CASHBACK-5", comercio="Éxito", titulo="5% de cashback en compras del mes",
        descripcion="Cashback del 5% sobre el total facturado en el mes, abonado en el extracto siguiente.",
        categoria="supermercado", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 5, 1), vigencia_fin=date(2026, 5, 31),
        cashback_pct=5, tope_descuento_cop=150_000,
        restricciones=["Tope $150.000 COP / mes"],
    ),
    Promo(
        id="D1-ARA-6CUOTAS", comercio="D1 y Ara", titulo="6 cuotas sin interés",
        descripcion="6 cuotas sin interés en compras superiores a $150.000 COP.",
        categoria="supermercado", tiers_aplica=["CLASICA", "GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 6, 30),
        cuotas_sin_interes=6, compra_minima_cop=150_000,
    ),
    Promo(
        id="JYB-8-PERM", comercio="Justo & Bueno", titulo="8% descuento permanente",
        descripcion="8% de descuento al pagar con tarjeta Serfinanza.",
        categoria="supermercado", tiers_aplica=["CLASICA", "GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 12, 31),
        descuento_pct=8, tope_descuento_cop=100_000,
    ),

    # --- Restaurantes ---
    Promo(
        id="FRISBY-2X1-JUE", comercio="Frisby", titulo="2x1 los jueves",
        descripcion="Paga uno, llévate dos en combos personales. No aplica combos familiares.",
        categoria="restaurante", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 12, 31),
        restricciones=["Solo jueves", "Una promo por cliente por día", "Combos personales únicamente"],
    ),
    Promo(
        id="CORRAL-25-PLAT", comercio="El Corral", titulo="25% descuento en cenas",
        descripcion="25% de descuento en consumos superiores a $80.000 COP entre 6 PM y 10 PM.",
        categoria="restaurante", tiers_aplica=["PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 7, 31),
        descuento_pct=25, compra_minima_cop=80_000,
        restricciones=["No aplica domingos ni festivos", "Horario 6 PM – 10 PM"],
    ),
    Promo(
        id="CW-20-SOST", comercio="Crepes & Waffles", titulo="20% en línea Sostenibles",
        descripcion="20% de descuento en la línea Sostenibles.",
        categoria="restaurante", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 12, 31),
        descuento_pct=20,
    ),
    Promo(
        id="KFC-MCD-3CUOTAS", comercio="KFC y McDonald's", titulo="3 cuotas sin interés",
        descripcion="3 cuotas sin interés en pedidos superiores a $50.000 COP.",
        categoria="restaurante", tiers_aplica=["CLASICA", "GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 5, 1), vigencia_fin=date(2026, 12, 31),
        cuotas_sin_interes=3, compra_minima_cop=50_000,
    ),
    Promo(
        id="SUBWAY-15", comercio="Subway", titulo="15% de descuento en combos",
        descripcion="15% de descuento en combos individuales.",
        categoria="restaurante", tiers_aplica=["CLASICA", "GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 5, 1), vigencia_fin=date(2026, 6, 30),
        descuento_pct=15,
    ),

    # --- Viajes ---
    Promo(
        id="AVI-30K-MILLAS", comercio="Avianca", titulo="30.000 millas LifeMiles de bonificación",
        descripcion="30.000 millas LifeMiles al gastar $5.000.000 COP en 3 meses con tarjeta Platinum.",
        categoria="viajes", tiers_aplica=["PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 6, 30),
        compra_minima_cop=5_000_000,
        restricciones=["Acumulación trimestral", "Clientes Platinum nuevos: automático; actuales: inscripción"],
    ),
    Promo(
        id="LATAM-24CUOTAS-INT", comercio="LATAM", titulo="24 cuotas sin interés en tiquetes internacionales",
        descripcion="24 cuotas sin interés en tiquetes internacionales.",
        categoria="viajes", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 7, 31),
        cuotas_sin_interes=24, compra_minima_cop=1_500_000,
    ),
    Promo(
        id="DESPEGAR-15", comercio="Despegar", titulo="15% descuento + 18 cuotas sin interés",
        descripcion="15% en paquetes vacacionales nacionales + 18 cuotas sin interés.",
        categoria="viajes", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 5, 31),
        descuento_pct=15, cuotas_sin_interes=18, tope_descuento_cop=500_000,
    ),
    Promo(
        id="BOOKING-10-CB", comercio="Booking.com", titulo="10% cashback",
        descripcion="10% de cashback abonado en el extracto siguiente.",
        categoria="viajes", tiers_aplica=["PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 12, 31),
        cashback_pct=10,
    ),
    Promo(
        id="DECAMERON-20", comercio="Decameron", titulo="20% + 12 cuotas sin interés",
        descripcion="20% en paquetes todo incluido Decameron Colombia y Panamá + 12 cuotas.",
        categoria="viajes", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 5, 1), vigencia_fin=date(2026, 6, 30),
        descuento_pct=20, cuotas_sin_interes=12,
    ),

    # --- Electrónica ---
    Promo(
        id="FALA-36CUOTAS-BLANCA", comercio="Falabella", titulo="36 cuotas sin interés línea blanca",
        descripcion="36 cuotas sin interés en electrodomésticos línea blanca (refrigeradores, lavadoras, etc).",
        categoria="electronica", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 6, 30),
        cuotas_sin_interes=36, compra_minima_cop=1_000_000,
    ),
    Promo(
        id="ALKOSTO-24-8", comercio="Alkosto / Ktronix", titulo="24 cuotas + 8% descuento",
        descripcion="8% de descuento + 24 cuotas sin interés en TV, audio y video.",
        categoria="electronica", tiers_aplica=["CLASICA", "GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 5, 31),
        descuento_pct=8, cuotas_sin_interes=24, compra_minima_cop=1_500_000,
    ),
    Promo(
        id="MELI-12CUOTAS", comercio="Mercado Libre", titulo="12 cuotas sin interés permanente",
        descripcion="12 cuotas sin interés en compras superiores a $200.000 COP.",
        categoria="electronica", tiers_aplica=["CLASICA", "GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 12, 31),
        cuotas_sin_interes=12, compra_minima_cop=200_000,
    ),

    # --- Entretenimiento ---
    Promo(
        id="CINE-2X1-MAR", comercio="Cine Colombia", titulo="2x1 boletas los martes",
        descripcion="2x1 en boletas estándar. No aplica 3D ni Premium.",
        categoria="entretenimiento", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 12, 31),
        restricciones=["Solo martes", "Sala estándar únicamente"],
    ),
    Promo(
        id="ROYAL-30", comercio="Royal Films", titulo="30% en boletas y combos",
        descripcion="30% de descuento en boletas + combos.",
        categoria="entretenimiento", tiers_aplica=["CLASICA", "GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 12, 31),
        descuento_pct=30,
    ),
    Promo(
        id="NETFLIX-3MESES", comercio="Netflix y Spotify", titulo="3 meses gratis con tarjeta nueva",
        descripcion="3 meses gratis de Netflix Estándar o Spotify Premium al adquirir tarjeta Gold/Platinum nueva.",
        categoria="entretenimiento", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 12, 31),
        restricciones=["Solo tarjetas nuevas, no renovaciones"],
    ),
    Promo(
        id="CRUNCHY-50", comercio="Crunchyroll", titulo="50% off primer año Mega Fan",
        descripcion="50% de descuento en el primer año de Crunchyroll Mega Fan.",
        categoria="entretenimiento", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 1, 1), vigencia_fin=date(2026, 6, 30),
        descuento_pct=50,
    ),

    # --- Estacionales ---
    Promo(
        id="MADRE-2026", comercio="Día de la Madre", titulo="20% adicional en flores, joyería y restaurantes",
        descripcion="20% de descuento adicional en flores, joyería y restaurantes el 12 de mayo y los 7 días previos.",
        categoria="estacional", tiers_aplica=["GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 5, 5), vigencia_fin=date(2026, 5, 12),
        descuento_pct=20,
    ),
    Promo(
        id="PADRE-2026", comercio="Día del Padre", titulo="15% en electrodomésticos línea marrón",
        descripcion="15% de descuento en TV, audio y video el tercer domingo de junio y los 7 días previos.",
        categoria="estacional", tiers_aplica=["CLASICA", "GOLD", "PLATINUM"],
        vigencia_inicio=date(2026, 6, 14), vigencia_fin=date(2026, 6, 21),
        descuento_pct=15,
    ),
]


# ============== Búsqueda y filtrado =====================

def promos_para_tier(tier: str | None) -> list[Promo]:
    if not tier:
        return [p for p in CATALOGO if p.vigente()]
    t = tier.upper()
    return [p for p in CATALOGO if t in p.tiers_aplica and p.vigente()]


def promos_por_categoria(categoria: str, tier: str | None = None) -> list[Promo]:
    promos = promos_para_tier(tier)
    return [p for p in promos if p.categoria == categoria]


def buscar_promos(query: str, tier: str | None = None, k: int = 5) -> list[Promo]:
    """Búsqueda simple por keywords en comercio + descripción."""
    import unicodedata
    def _norm(s: str) -> str:
        nfkd = unicodedata.normalize("NFKD", s.lower())
        return "".join(c for c in nfkd if not unicodedata.combining(c))

    q = _norm(query)
    tokens = [t for t in q.split() if len(t) >= 3]
    promos = promos_para_tier(tier)
    scored = []
    for p in promos:
        haystack = _norm(p.comercio + " " + p.descripcion + " " + p.titulo + " " + p.categoria)
        score = sum(1 for t in tokens if t in haystack)
        if score > 0:
            scored.append((score, p))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:k]]


# Mapeo categoría → keywords para mapear desde el intent del usuario
KEYWORDS_TO_CATEGORIA = {
    "supermercado": ["mercado", "supermercado", "olimpica", "exito", "d1", "ara", "justo y bueno", "comida casa"],
    "restaurante": ["restaurante", "comer", "cenar", "comida", "frisby", "corral", "crepes", "subway", "kfc", "mcdonald"],
    "viajes": ["viaje", "viajar", "tiquete", "vuelo", "vacaciones", "avianca", "latam", "decameron", "booking", "despegar", "millas"],
    "electronica": ["tv", "celular", "lavadora", "electrodomestico", "alkosto", "falabella", "mercado libre", "ktronix", "audio", "computador"],
    "entretenimiento": ["cine", "pelicula", "netflix", "spotify", "crunchyroll", "musica"],
    "estacional": ["dia de la madre", "dia del padre", "navidad", "black friday"],
}


def inferir_categoria(query: str) -> str | None:
    import unicodedata
    nfkd = unicodedata.normalize("NFKD", query.lower())
    q = "".join(c for c in nfkd if not unicodedata.combining(c))
    for cat, kws in KEYWORDS_TO_CATEGORIA.items():
        if any(kw in q for kw in kws):
            return cat
    return None


def formato_corto(p: Promo) -> str:
    """Texto humano breve para WhatsApp / Telegram (sin Markdown pesado)."""
    bits = []
    if p.descuento_pct:
        bits.append(f"{p.descuento_pct}% off")
    if p.cashback_pct:
        bits.append(f"{p.cashback_pct}% cashback")
    if p.cuotas_sin_interes:
        bits.append(f"{p.cuotas_sin_interes} cuotas s/i")
    headline = " · ".join(bits) if bits else p.titulo
    tiers = "/".join(p.tiers_aplica)
    return f"*{p.comercio}* — {headline} (tarjeta {tiers}). Vigente hasta {p.vigencia_fin.strftime('%d/%m/%Y')}."
