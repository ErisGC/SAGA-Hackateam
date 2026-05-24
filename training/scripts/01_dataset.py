"""Genera dataset sintético JSONL para fine-tuning.

Cada línea es un ejemplo en formato chat para SFTTrainer:
{
  "messages": [
    {"role": "system", "content": "Eres SAGA Brain..."},
    {"role": "user", "content": "<mensaje del cliente>"},
    {"role": "assistant", "content": "<JSON estructurado>"}
  ]
}

El dataset cubre 8 categorías bancarias y ~28 intenciones distintas, con
variaciones de tono (frustración, ansiedad, neutral) y regionalismos
caribeños para que el modelo generalice al lenguaje real.

Reproducible con semilla fija — se regenera idéntico cada vez.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
SEED = CONFIG["seed"]

# ---------- Vocabulario --------------------------------------------------------

SYSTEM_PROMPT = (
    "Eres SAGA Brain, el clasificador conversacional de Banco Serfinanza. "
    "Por cada mensaje del cliente devuelves SOLAMENTE un objeto JSON con las claves: "
    "categoria, intencion, sentimiento, urgencia, geo_keywords, faq_opportunity, "
    "article_opportunity, respuesta_optima. "
    "Sin texto antes ni después. Sin markdown. Solo el JSON."
)

# Estructura: (categoria, intencion, plantillas, geo_kw, faq_opp, art_opp, respuesta_base, urgencia)
TEMPLATES = [
    # ---- CRÉDITO --------------------------------------------------------------
    ("credito", "rechazo_credito",
     ["por qué me rechazaron el crédito", "no me aprobaron el préstamo y no sé por qué",
      "rechazaron mi solicitud de crédito de libre inversión", "{saludo} me rechazaron el crédito {muletilla}",
      "ayer pedí un crédito y me lo negaron, estoy {emocion}",
      "qué pasó que mi crédito salió rechazado", "intenté sacar un crédito y nada",
      "no entiendo por qué me niegan el crédito si tengo ingresos"],
     ["por qué rechazan crédito", "requisitos crédito", "score crediticio"],
     True, True,
     "La aprobación depende del historial crediticio, ingresos y capacidad de pago. Te recomiendo revisar tu reporte en Datacrédito y solicitar el detalle a través de la App Serfinanza.",
     "media"),
    ("credito", "consulta_requisitos",
     ["qué requisitos piden para un crédito", "qué necesito para sacar un préstamo",
      "documentos para crédito de libre inversión", "soy freelancer me aprueban?",
      "trabajo independiente puedo pedir crédito?", "qué piden para el crédito de libre inversión",
      "soy mototaxista, sirvo para crédito?", "{saludo} requisitos para préstamo personal"],
     ["requisitos crédito Serfinanza", "crédito libre inversión documentos"],
     True, True,
     "Para crédito de libre inversión necesitas: documento de identidad vigente, certificado de ingresos (extractos o declaración) y mínimo 6 meses de antigüedad como cliente.",
     "baja"),
    ("credito", "consulta_tasa",
     ["cuál es la tasa de mi crédito", "qué tasa tiene el crédito de libre inversión",
      "cobran mucho de intereses?", "tasa efectiva anual préstamo",
      "qué interés me cobran si pido un crédito", "la tasa es muy alta?",
      "{muletilla} a cuánto sale el crédito de libre inversión"],
     ["tasa crédito libre inversión", "interés crédito Serfinanza"],
     False, False,
     "El crédito de libre inversión tiene tasa desde 14% E.A. La tasa exacta depende del plazo, monto y tu historial. Puedo simularlo si me das los datos.",
     "baja"),

    # ---- TARJETA --------------------------------------------------------------
    ("tarjeta", "perdida_tarjeta",
     ["perdí mi tarjeta", "se me perdió la tarjeta de crédito", "me robaron la tarjeta",
      "ayuda, no encuentro mi tarjeta", "necesito bloquear mi tarjeta ya",
      "alguien me robó la cartera con la tarjeta", "no sé dónde dejé la tarjeta",
      "{saludo} bloquea mi tarjeta urgente", "perdí la tc {muletilla} ayúdame ya",
      "se me extravió la tarjeta", "me la dejé en el cajero y no la encontré"],
     ["bloquear tarjeta perdida", "cómo bloquear tarjeta crédito"],
     False, False,
     "Voy a bloquear tu tarjeta ahora mismo. El bloqueo es inmediato y cargos posteriores no son tu responsabilidad. La reposición cuesta $25.000 COP y llega en 5-7 días hábiles.",
     "alta"),
    ("tarjeta", "bloqueo_tarjeta",
     ["quiero bloquear mi tarjeta", "necesito anular la tarjeta",
      "bloqueen mi tarjeta por favor", "cancelar mi tarjeta de crédito",
      "no quiero usar más la tarjeta, bloquéenla"],
     ["bloqueo tarjeta", "cancelar tarjeta crédito"],
     False, False,
     "Puedo bloquear tu tarjeta inmediatamente. ¿Es por pérdida, robo o por decisión propia? La acción es reversible si lo necesitas.",
     "media"),
    ("tarjeta", "consulta_cupo",
     ["cuánto cupo tengo en la tarjeta", "cuál es mi cupo disponible",
      "qué me queda para gastar en la tarjeta", "saldo de mi cupo",
      "{muletilla} cuánto puedo gastar todavía", "cupo disponible tc"],
     ["consultar cupo tarjeta crédito"],
     False, False,
     "Puedes ver tu cupo disponible en tiempo real en la App Serfinanza → Mis Tarjetas → Cupo. ¿Quieres que te genere tu extracto para verlo allí también?",
     "baja"),
    ("tarjeta", "solicitud_aumento_cupo",
     ["quiero aumento de cupo", "necesito que me suban el cupo",
      "me pueden aumentar el cupo de la tarjeta?", "solicito ampliación de cupo",
      "el cupo de mi tarjeta es muy bajo", "necesito más cupo en la tc"],
     ["aumento cupo tarjeta crédito"],
     True, True,
     "El aumento de cupo se evalúa según uso responsable, antigüedad y capacidad de pago. Puedes solicitarlo desde la App Serfinanza → Mis Tarjetas → Aumento de cupo.",
     "media"),

    # ---- PAGO -----------------------------------------------------------------
    ("pago", "pago_minimo",
     ["qué es el pago mínimo", "explícame el pago mínimo",
      "cuál es el pago mínimo de mi tarjeta este mes", "diferencia entre pago mínimo y total",
      "si pago el mínimo qué pasa", "pago solo el mínimo?", "es seguro pagar el mínimo"],
     ["pago mínimo tarjeta crédito", "qué pasa si pago mínimo"],
     True, True,
     "El pago mínimo es el monto menor que evita la mora. Pagar solo el mínimo genera intereses sobre el saldo restante. La recomendación oficial es pagar el total para no causar intereses.",
     "baja"),
    ("pago", "pago_total",
     ["cuál es mi pago total", "cuánto debo pagar este mes en la tarjeta",
      "necesito mi total a pagar", "monto completo para que no cobren intereses"],
     ["pago total tarjeta"],
     False, False,
     "Tu pago total es el saldo completo facturado. Si lo pagas antes de la fecha límite no se generan intereses. Te lo muestro en el extracto.",
     "baja"),
    ("pago", "diferimiento",
     ["puedo diferir una compra", "diferir 24 meses una compra",
      "cómo difiero mis compras", "diferimiento de compras a más cuotas",
      "puedo refinanciar la deuda de mi tarjeta"],
     ["diferir compras tarjeta crédito"],
     False, False,
     "Puedes diferir compras hasta a 36 cuotas mensuales desde la App Serfinanza. Cada diferimiento tiene una tasa específica que verás antes de confirmar.",
     "baja"),
    ("pago", "debito_automatico",
     ["quiero pagar automáticamente la tarjeta", "configurar débito automático",
      "domiciliar pago de la tarjeta", "que me descuenten automático",
      "{saludo} radica el débito automático {muletilla}"],
     ["débito automático tarjeta", "domiciliación pago tc"],
     False, False,
     "Puedo radicar el débito automático ahora. ¿Quieres que cargue el pago mínimo o el pago total cada mes? Te muestro el preview antes de confirmar.",
     "media"),

    # ---- EXTRACTO -------------------------------------------------------------
    ("extracto", "generacion_extracto",
     ["necesito mi extracto", "envíame el extracto de mayo", "genera mi extracto",
      "extracto del último mes", "puedes mandarme el estado de cuenta",
      "{saludo} mándame el extracto {muletilla}", "necesito el extracto en pdf"],
     ["generar extracto tarjeta crédito", "descargar extracto Serfinanza"],
     False, False,
     "Puedo generar tu extracto ahora mismo y enviártelo por este chat o por la App. ¿Lo quieres del último mes o de otro periodo?",
     "media"),
    ("extracto", "consulta_extracto",
     ["cómo leo mi extracto", "explícame el extracto",
      "qué significa cada sección del extracto", "no entiendo mi extracto",
      "ayúdame a entender mi estado de cuenta"],
     ["cómo leer extracto Serfinanza"],
     True, True,
     "Tu extracto tiene 8 secciones: encabezado, resumen de saldos, pagos requeridos, movimientos, compras diferidas, intereses, otros cargos y cupo. Empezamos por cuál te genera duda.",
     "baja"),

    # ---- CDT / AHORRO ---------------------------------------------------------
    ("cdt", "simulacion_cdt",
     ["simula un cdt", "cuánto me rinde 20 millones a 360 días",
      "rendimiento cdt a un año", "quiero invertir en cdt cuánto gano",
      "supercdt me conviene más?", "qué tasa da el supercdt"],
     ["simulador CDT", "tasa SuperCDT"],
     False, True,
     "Puedo simular un CDT con las tasas vigentes. Dime: monto que quieres invertir y plazo. Para SuperCDT el monto mínimo es $20.000.000 COP.",
     "baja"),
    ("cdt", "consulta_rendimiento",
     ["cuánto rinde un cdt", "qué interés paga el cdt",
      "tasa de cdt a 180 días", "rendimientos cdt actual",
      "el cdt sube si invierto más?"],
     ["tasa CDT Serfinanza 2026"],
     True, False,
     "Las tasas del CDT vigentes Mayo 2026 van desde 8,50% E.A. (60 días) hasta 12,20% E.A. (360 días). El SuperCDT alcanza 12,80% E.A. a 360 días.",
     "baja"),
    ("ahorro", "apertura_producto",
     ["quiero abrir una cuenta de ahorros", "cómo abro un cdt",
      "necesito empezar a ahorrar", "qué cuenta me sirve para ahorrar",
      "abrir cuenta serfinanza paso a paso"],
     ["abrir cuenta ahorros Serfinanza"],
     True, False,
     "Puedes abrir tu cuenta de ahorros o CDT desde la App Serfinanza, web o sucursal. Te guío con los pasos si me dices qué producto quieres.",
     "baja"),

    # ---- APP / DIGITAL --------------------------------------------------------
    ("app", "registro_app",
     ["cómo me registro en la app", "como ingreso a serfinanza virtual",
      "no puedo acceder a la app", "primer ingreso a la aplicación",
      "como instalo la app del banco"],
     ["registrarse Serfinanza Virtual", "ingreso primera vez app Serfinanza"],
     False, False,
     "Para registrarte: ir a serfinanza.com.co/personas → Registrarme → ingresar documento + número de tarjeta o cuenta → recibir OTP → crear usuario y clave.",
     "baja"),
    ("app", "olvido_clave",
     ["olvidé mi clave", "no me acuerdo de mi contraseña",
      "perdí mi clave de la app", "recuperar clave serfinanza",
      "no puedo entrar porque olvidé la clave"],
     ["olvidé mi clave Serfinanza"],
     False, False,
     "Pulsa 'Olvidé mi clave' en la pantalla de ingreso, digita tu usuario, recibe el OTP en tu celular y crea una nueva clave de 8-16 caracteres.",
     "media"),
    ("app", "olvido_usuario",
     ["olvidé mi usuario", "no recuerdo cuál es mi usuario",
      "perdí el usuario del banco", "cuál era mi nombre de usuario"],
     ["recuperar usuario app Serfinanza"],
     False, False,
     "Pulsa 'Olvidé mi usuario', digita tu documento de identidad y el usuario se envía por SMS al celular registrado.",
     "media"),
    ("app", "problema_otp",
     ["no me llega el código otp", "no recibí el sms del banco",
      "el otp no llega", "ya esperé y no aparece el código",
      "no me llega el código de verificación"],
     ["no llega OTP Serfinanza"],
     True, True,
     "Verifica tu señal celular, espera 60 segundos, pulsa 'Reenviar código'. Si en 3 intentos no llega, llama a la línea 01-8000-919-440.",
     "media"),

    # ---- DATOS PERSONALES -----------------------------------------------------
    ("datos_personales", "actualizacion_datos",
     ["necesito actualizar mis datos", "cambiar mi número de celular",
      "actualizar correo electrónico", "cambié de dirección",
      "por qué canal actualizo mis datos", "cómo modifico mi info personal"],
     ["actualizar datos cliente banco"],
     False, False,
     "Puedes actualizar tus datos por: App Serfinanza, Serfinanza Virtual, oficinas físicas, línea 01-8000-919-440 o WhatsApp del banco. La app es inmediata.",
     "baja"),

    # ---- FRAUDE ---------------------------------------------------------------
    ("fraude", "reporte_fraude",
     ["me hicieron un cobro que no reconozco", "hay un movimiento extraño en mi tarjeta",
      "alguien usó mi tarjeta sin permiso", "me clonaron la tarjeta",
      "reporto un fraude", "transacción no autorizada en mi cuenta",
      "{emocion} alguien hizo una compra que no fui yo"],
     ["reportar fraude tarjeta", "movimiento no reconocido"],
     False, False,
     "Lamento mucho lo que pasó. Voy a bloquear tu tarjeta ahora mismo para evitar más cargos. Después te conecto con un asesor para abrir el caso de no reconocimiento. ¿Confirmas el bloqueo?",
     "alta"),

    # ---- QUEJAS / FRUSTRACIÓN --------------------------------------------------
    ("general", "queja_reclamo",
     ["llevo días sin que me respondan", "este banco no sirve",
      "muy mal servicio", "están tardando demasiado",
      "ya llamé varias veces y nada", "esto es inaceptable",
      "{saludo} estoy muy molesto {muletilla}"],
     ["queja banco Serfinanza", "reclamo cliente"],
     True, True,
     "Entiendo tu frustración y lamento la demora. Voy a escalar tu caso con prioridad alta para que un asesor humano te contacte hoy mismo. ¿Cuál es la mejor hora para llamarte?",
     "alta"),

    # ---- SALUDOS / DESPEDIDAS --------------------------------------------------
    ("general", "saludo",
     ["hola", "buenos días", "buenas tardes", "qué tal",
      "hey", "saludos", "{saludo} qué más"],
     [],
     False, False,
     "¡Hola! Soy SAGA, el asistente de Banco Serfinanza. ¿En qué te puedo ayudar hoy? Puedo ayudarte con tu tarjeta, créditos, CDT, app o cualquier duda.",
     "baja"),
    ("general", "despedida",
     ["chao", "gracias hasta luego", "listo gracias",
      "muchas gracias", "perfecto, gracias", "ok gracias"],
     [],
     False, False,
     "¡Con gusto! Si necesitas algo más estoy aquí 24/7. Que tengas un excelente día.",
     "baja"),
    ("general", "agradecimiento",
     ["muchas gracias por la ayuda", "te lo agradezco",
      "gracias, eres muy útil", "perfecto, justo lo que necesitaba"],
     [],
     False, False,
     "Para eso estoy. Si surge algo más, escríbeme cuando quieras. 🙂",
     "baja"),

    # ---- PROMOCIONES ----------------------------------------------------------
    # Las promociones específicas NO se memorizan (cambian mensualmente).
    # Solo entrenamos al modelo a CLASIFICAR el intent. Los datos vivos los provee
    # el catálogo + RAG en runtime.
    ("promociones", "consulta_promocion",
     ["qué promociones tienen", "qué descuentos tengo en la tarjeta", "qué beneficios tengo",
      "ofertas vigentes", "{saludo} qué promo hay este mes", "tienen promociones?",
      "qué descuentos hay", "{muletilla} dame las promos"],
     ["promociones Serfinanza vigentes", "beneficios tarjeta crédito"],
     True, True,
     "Te puedo decir las promociones vigentes para tu tarjeta. ¿En qué categoría te interesa: supermercado, restaurante, viajes, electrónica o entretenimiento?",
     "baja"),
    ("promociones", "promocion_supermercado",
     ["promo en mercado", "descuento supermercado", "olímpica tiene descuento?",
      "promociones éxito", "qué tengo en D1 o Ara", "promo justo y bueno",
      "descuento en mercado este mes"],
     ["descuentos supermercado Serfinanza", "promo Olimpica Serfinanza"],
     True, True,
     "En supermercados tenemos: Olímpica 10% off + 12 cuotas s/i (Gold/Platinum), Éxito 5% cashback, D1 y Ara 6 cuotas s/i, Justo & Bueno 8% permanente.",
     "baja"),
    ("promociones", "promocion_restaurante",
     ["promo restaurante", "descuento comida", "frisby tiene 2x1?", "promo crepes",
      "descuento corral", "qué restaurantes tienen descuento", "promo kfc mcdonald"],
     ["descuentos restaurantes Serfinanza"],
     True, True,
     "En restaurantes: 2x1 Frisby los jueves (Gold/Platinum), 25% El Corral cenas (Platinum), 20% Crepes & Waffles Sostenibles, 15% Subway, 3 cuotas KFC/McDonald's.",
     "baja"),
    ("promociones", "promocion_viajes",
     ["promo viaje", "descuento tiquete", "millas avianca", "descuento latam",
      "promo despegar", "descuento decameron", "booking cashback"],
     ["promociones viaje tarjeta Serfinanza"],
     True, True,
     "En viajes: 30.000 millas LifeMiles Avianca (Platinum), 24 cuotas s/i LATAM internacionales, 15% Despegar paquetes, 20% Decameron + 12 cuotas, 10% cashback Booking.",
     "baja"),
    ("promociones", "promocion_electronica",
     ["descuento electrodoméstico", "promo televisor", "promo alkosto", "promo ktronix",
      "promo falabella", "descuento mercado libre", "promo tv audio"],
     ["promociones electrodomésticos Serfinanza"],
     True, True,
     "En electrónica: 36 cuotas s/i Falabella línea blanca (Gold/Platinum), 8% + 24 cuotas Alkosto/Ktronix, 12 cuotas s/i Mercado Libre.",
     "baja"),
    ("promociones", "promocion_entretenimiento",
     ["promo cine", "2x1 cine", "promo netflix", "spotify gratis",
      "descuento crunchyroll", "descuento royal films", "qué tengo de cine"],
     ["descuento cine Serfinanza", "Netflix gratis tarjeta"],
     True, True,
     "Entretenimiento: 2x1 Cine Colombia los martes (Gold/Platinum), 30% Royal Films, 3 meses Netflix/Spotify al adquirir Gold/Platinum, 50% off Crunchyroll primer año.",
     "baja"),

    # ---- FUERA DE SCOPE -------------------------------------------------------
    ("fuera_de_scope", "indefinido",
     ["recomiéndame una receta", "quién ganó el partido del junior",
      "qué tiempo va a hacer mañana", "tienes Netflix?",
      "explícame física cuántica", "puedes ayudarme con mi tarea"],
     [],
     False, False,
     "Soy SAGA, especializado en temas de Banco Serfinanza. No puedo ayudarte con eso, pero si tienes alguna duda de tu cuenta, tarjeta, CDT o la app, dime.",
     "baja"),
]

# Variadores estilísticos
SALUDOS = ["hola", "buenas", "hey", "qué más", "buen día", ""]
MULETILLAS = ["por favor", "porfa", "porfis", "manito", "compai", "qué pena", "{saludo}", "", "", ""]
EMOCIONES_FRUST = ["muy frustrado", "molesto", "preocupado", "estresado", "muy mal", "fastidiado"]
EMOCIONES_ANSIE = ["nervioso", "asustado", "preocupado", "angustiado", "muy estresado"]
EMOCIONES_NEUTRAL = ["", "", "tranquilo"]


def render_template(t: str, rng: random.Random, emocion_pool: list[str]) -> str:
    """Reemplaza {saludo}, {muletilla}, {emocion} con variantes."""
    return (t
            .replace("{saludo}", rng.choice(SALUDOS))
            .replace("{muletilla}", rng.choice(MULETILLAS))
            .replace("{emocion}", rng.choice(emocion_pool))
            .strip())


def derive_sentimiento_urgencia(msg: str, base_urg: str) -> tuple[str, str]:
    """Heurística para sentimiento + ajuste de urgencia según marcadores en el texto."""
    low = msg.lower()
    sentimiento = "neutral"
    if any(w in low for w in ["frustrado", "molesto", "fastidiado", "muy mal", "no sirve", "inaceptable", "tardando"]):
        sentimiento = "frustracion"
    elif any(w in low for w in ["nervioso", "asustado", "preocupado", "angustiado", "estresado"]):
        sentimiento = "ansiedad"
    elif any(w in low for w in ["gracias", "perfecto", "útil", "🙂", "agradezco"]):
        sentimiento = "gratitud"
    elif any(w in low for w in ["enojado", "indignado", "rabia"]):
        sentimiento = "enojo"
    elif any(w in low for w in ["genial", "buenísimo", "feliz", "contento"]):
        sentimiento = "alegria"
    urg = base_urg
    if any(w in low for w in ["urgente", "ya", "ayuda", "ahora", "inmediato", "robaron", "fraude"]):
        urg = "alta"
    elif sentimiento in ("frustracion", "enojo"):
        urg = "alta" if base_urg != "alta" else "alta"
    return sentimiento, urg


def main():
    rng = random.Random(SEED)
    n_train = CONFIG["n_train_examples"]
    n_eval = CONFIG["n_eval_examples"]
    total = n_train + n_eval

    ejemplos = []
    while len(ejemplos) < total:
        cat, intent, plantillas, geo_kw, faq, art, respuesta, urg_base = rng.choice(TEMPLATES)
        # Pool de emociones para esta intención
        if intent in ("rechazo_credito", "queja_reclamo", "reporte_fraude"):
            emo_pool = EMOCIONES_FRUST + EMOCIONES_ANSIE
        elif intent in ("perdida_tarjeta", "problema_otp"):
            emo_pool = EMOCIONES_ANSIE
        elif intent in ("agradecimiento", "saludo", "despedida"):
            emo_pool = ["", "", "feliz", "contento"]
        else:
            emo_pool = EMOCIONES_NEUTRAL
        msg = render_template(rng.choice(plantillas), rng, emo_pool)
        msg = " ".join(msg.split())  # colapsa espacios

        sentimiento, urgencia = derive_sentimiento_urgencia(msg, urg_base)

        # 25% de variabilidad en la respuesta_optima (rewording leve)
        respuesta_final = respuesta
        if rng.random() < 0.20:
            respuesta_final = "Listo, te ayudo. " + respuesta
        elif rng.random() < 0.10:
            respuesta_final = respuesta + " ¿Te queda alguna otra duda?"

        ejemplo = {
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": msg},
                {"role": "assistant", "content": json.dumps({
                    "categoria": cat,
                    "intencion": intent,
                    "sentimiento": sentimiento,
                    "urgencia": urgencia,
                    "geo_keywords": geo_kw,
                    "faq_opportunity": faq,
                    "article_opportunity": art,
                    "respuesta_optima": respuesta_final,
                }, ensure_ascii=False)},
            ],
        }
        ejemplos.append(ejemplo)

    rng.shuffle(ejemplos)
    train = ejemplos[:n_train]
    eval_ = ejemplos[n_train:]

    out_dir = ROOT / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    train_path = out_dir / "train.jsonl"
    eval_path = out_dir / "eval.jsonl"
    train_path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in train) + "\n", encoding="utf-8")
    eval_path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in eval_) + "\n", encoding="utf-8")

    # Distribución por categoría
    from collections import Counter
    dist = Counter(json.loads(e["messages"][2]["content"])["categoria"] for e in ejemplos)
    print(f"   ✓ {len(train)} ejemplos train  →  {train_path}")
    print(f"   ✓ {len(eval_)} ejemplos eval   →  {eval_path}")
    print(f"   Distribución por categoría:")
    for cat, n in dist.most_common():
        bar = "█" * (n * 30 // max(dist.values()))
        print(f"     {cat:20s} {n:>4}  {bar}")

    print()
    print("   Ejemplo aleatorio del dataset:")
    sample = rng.choice(train)
    print(f"     USER:      {sample['messages'][1]['content']}")
    print(f"     ASSISTANT: {sample['messages'][2]['content'][:160]}...")


if __name__ == "__main__":
    main()
