"""Classifier — clasificación conversacional con triple fallback.

Pipeline:
1. Si `backend/models/brain-lora/adapter_config.json` existe → HuggingFace + PEFT
2. Sino, si `GOOGLE_API_KEY` está seteada → Gemini few-shot
3. Sino → reglas heurísticas (siempre disponible, sin red, sin GPU)

El modelo elegido se decide UNA SOLA VEZ al startup. Se reporta en /health.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from ..config import settings
from .schema import (
    CATEGORIAS,
    INTENCIONES,
    SENTIMIENTOS,
    URGENCIAS,
    BrainOutput,
)


MODELS_DIR = settings.base_dir / "models"
LOCAL_ADAPTER_DIR = MODELS_DIR / "brain-lora"

SYSTEM_PROMPT = (
    "Eres SAGA Brain, el clasificador conversacional de Banco Serfinanza. "
    "Por cada mensaje del cliente devuelves SOLAMENTE un objeto JSON con las claves: "
    "categoria, intencion, sentimiento, urgencia, geo_keywords, faq_opportunity, "
    "article_opportunity, respuesta_optima. Sin texto antes ni después. Sin markdown."
)


# ===== Utilidades comunes ======================================================

def _parse_json_loose(text: str) -> dict | None:
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    if "{" in text:
        depth = 0
        start = text.find("{")
        for i in range(start, len(text)):
            if text[i] == "{": depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except Exception:
                        return None
    return None


# ===== Provider 1: HuggingFace + PEFT (modelo fine-tuned) =====================

class HFLoRAProvider:
    """Adaptador LoRA local cargado con transformers + peft.

    Optimizaciones para CPU:
    - Modelo cargado UNA SOLA VEZ al iniciar (singleton)
    - Inferencia en threadpool (no bloquea event loop async)
    - Greedy decoding (sin sampling, más rápido)
    - max_new_tokens=200 (suficiente para el JSON de respuesta)
    - Cache LRU de últimas 64 consultas (clasificación repetida es instantánea)
    - threading.Lock para serializar acceso al modelo (PyTorch CPU no es thread-safe)
    """

    name = "hf-lora"

    def __init__(self):
        import threading
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        meta_path = LOCAL_ADAPTER_DIR / "saga_metadata.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"saga_metadata.json no encontrado en {LOCAL_ADAPTER_DIR}")
        self.meta = json.loads(meta_path.read_text(encoding="utf-8"))
        base_model = self.meta["base_model"]

        print(f"[BRAIN] Cargando tokenizer desde {LOCAL_ADAPTER_DIR.name}...")
        self.tokenizer = AutoTokenizer.from_pretrained(
            str(LOCAL_ADAPTER_DIR), trust_remote_code=True
        )
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        print(f"[BRAIN] Cargando modelo base {base_model} (puede tardar 30-90s la primera vez)...")
        # CPU sin GPU: usamos float16 para ahorrar RAM (1.5B en fp16 = ~3 GB vs 6 GB en fp32).
        # La velocidad en CPU es similar, pero evita OOM en máquinas de 8/16 GB.
        if torch.cuda.is_available():
            dtype = torch.bfloat16
            device_map = "auto"
        else:
            dtype = torch.float16   # ahorra 50% RAM en CPU
            device_map = "cpu"
        base = AutoModelForCausalLM.from_pretrained(
            base_model, dtype=dtype, device_map=device_map, trust_remote_code=True,
            low_cpu_mem_usage=True,
        )
        print(f"[BRAIN] Aplicando adapter LoRA...")
        self.model = PeftModel.from_pretrained(base, str(LOCAL_ADAPTER_DIR))
        self.model.eval()
        self.device = next(self.model.parameters()).device
        # CRITICAL: limitar threads de PyTorch al # de cores físicos (más threads != más rápido en CPU)
        try:
            import os as _os
            cores = _os.cpu_count() or 4
            torch.set_num_threads(min(cores, 8))
            print(f"[BRAIN] PyTorch threads = {min(cores, 8)} (cores={cores})")
        except Exception:
            pass

        self._inference_lock = threading.Lock()
        self._cache: dict[str, BrainOutput] = {}
        self._cache_order: list[str] = []
        self._cache_max = 64
        print(f"[BRAIN] Modelo listo. Device={self.device}, dtype={dtype}")

    def _cache_get(self, key: str) -> BrainOutput | None:
        return self._cache.get(key)

    def _cache_put(self, key: str, value: BrainOutput) -> None:
        if key in self._cache:
            return
        self._cache[key] = value
        self._cache_order.append(key)
        if len(self._cache_order) > self._cache_max:
            old = self._cache_order.pop(0)
            self._cache.pop(old, None)

    def _generate_sync(self, mensaje: str) -> BrainOutput:
        """Sincrónico (corre en threadpool). Optimizado para CPU."""
        import torch
        prompt = self.tokenizer.apply_chat_template(
            [{"role": "system", "content": SYSTEM_PROMPT},
             {"role": "user", "content": mensaje}],
            tokenize=False, add_generation_prompt=True,
        )
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.device)
        with torch.no_grad(), self._inference_lock:
            out = self.model.generate(
                **inputs,
                max_new_tokens=200,         # suficiente para JSON de respuesta
                do_sample=False,            # greedy = determinístico + rápido
                num_beams=1,                # sin beam search
                use_cache=True,             # KV cache acelera generación
                pad_token_id=self.tokenizer.pad_token_id,
            )
        gen = self.tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        d = _parse_json_loose(gen) or {}
        return BrainOutput(
            categoria=d.get("categoria", "general"),
            intencion=d.get("intencion", "indefinido"),
            sentimiento=d.get("sentimiento", "neutral"),
            urgencia=d.get("urgencia", "media"),
            geo_keywords=d.get("geo_keywords", []),
            faq_opportunity=bool(d.get("faq_opportunity", False)),
            article_opportunity=bool(d.get("article_opportunity", False)),
            respuesta_optima=d.get("respuesta_optima", "Permíteme verificar esa información."),
            confidence=0.92,
            source="hf-lora",
        )

    async def classify(self, mensaje: str) -> BrainOutput:
        import asyncio
        key = mensaje.strip().lower()
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        # Ejecuta en threadpool para no bloquear el event loop async
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, self._generate_sync, mensaje)
        self._cache_put(key, result)
        return result


# ===== Provider 2: Gemini few-shot ============================================

FEWSHOT_EXAMPLES = [
    ("por qué me rechazaron el crédito",
     {"categoria":"credito","intencion":"rechazo_credito","sentimiento":"frustracion","urgencia":"media",
      "geo_keywords":["por qué rechazan crédito","requisitos crédito","score crediticio"],
      "faq_opportunity":True,"article_opportunity":True,
      "respuesta_optima":"La aprobación depende del historial crediticio, ingresos y capacidad de pago."}),
    ("perdí mi tarjeta",
     {"categoria":"tarjeta","intencion":"perdida_tarjeta","sentimiento":"ansiedad","urgencia":"alta",
      "geo_keywords":["bloquear tarjeta perdida"],
      "faq_opportunity":False,"article_opportunity":False,
      "respuesta_optima":"Voy a bloquear tu tarjeta ahora mismo. El bloqueo es inmediato."}),
    ("cuánto rinde un cdt a 360 días",
     {"categoria":"cdt","intencion":"consulta_rendimiento","sentimiento":"neutral","urgencia":"baja",
      "geo_keywords":["tasa CDT Serfinanza"],
      "faq_opportunity":True,"article_opportunity":False,
      "respuesta_optima":"Las tasas CDT van desde 8,50% a 12,20% E.A. El SuperCDT alcanza 12,80% a 360 días."}),
    ("recomiéndame una receta de arroz con coco",
     {"categoria":"fuera_de_scope","intencion":"indefinido","sentimiento":"neutral","urgencia":"baja",
      "geo_keywords":[],"faq_opportunity":False,"article_opportunity":False,
      "respuesta_optima":"Soy SAGA de Banco Serfinanza. ¿Te ayudo con tu tarjeta, crédito, CDT o la app?"}),
]


class GeminiFewShotProvider:
    name = "gemini-fewshot"

    def __init__(self):
        if not settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY no configurada")
        import google.generativeai as genai
        genai.configure(api_key=settings.google_api_key)
        self._model = genai.GenerativeModel(settings.gemini_model)
        # Construye prompt few-shot persistente
        examples_blob = "\n\n".join(
            f"USUARIO: {q}\nJSON: {json.dumps(j, ensure_ascii=False)}"
            for q, j in FEWSHOT_EXAMPLES
        )
        self._fewshot = (
            f"{SYSTEM_PROMPT}\n\nEjemplos:\n{examples_blob}\n\n"
            "Categorías válidas: " + ", ".join(CATEGORIAS) + "\n"
            "Intenciones válidas: " + ", ".join(INTENCIONES) + "\n"
            "Sentimientos válidos: " + ", ".join(SENTIMIENTOS) + "\n"
            "Urgencias válidas: " + ", ".join(URGENCIAS) + "\n\n"
            "Ahora clasifica:\n"
        )

    async def classify(self, mensaje: str) -> BrainOutput:
        import asyncio
        full = self._fewshot + f"USUARIO: {mensaje}\nJSON: "

        def _call():
            return self._model.generate_content(
                full, generation_config={"max_output_tokens": 400, "temperature": 0.1},
            )
        loop = asyncio.get_running_loop()
        resp = await loop.run_in_executor(None, _call)
        text = (resp.text or "").strip()
        d = _parse_json_loose(text) or {}
        return BrainOutput(
            categoria=d.get("categoria", "general"),
            intencion=d.get("intencion", "indefinido"),
            sentimiento=d.get("sentimiento", "neutral"),
            urgencia=d.get("urgencia", "media"),
            geo_keywords=d.get("geo_keywords", []),
            faq_opportunity=bool(d.get("faq_opportunity", False)),
            article_opportunity=bool(d.get("article_opportunity", False)),
            respuesta_optima=d.get("respuesta_optima", "Permíteme verificar esa información."),
            confidence=0.7,
            source="gemini-fewshot",
        )


# ===== Provider 3: reglas (siempre disponible) ================================

import unicodedata

def _norm(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


RULE_MATCHERS: list[tuple[list[str], str, str, str, list[str], bool, bool, str]] = [
    # keywords, categoria, intencion, urgencia, geo_kws, faq_opp, art_opp, respuesta
    (["rechaz", "negaron", "no me aprob"], "credito", "rechazo_credito", "media",
     ["por qué rechazan crédito", "requisitos crédito", "score crediticio"], True, True,
     "La aprobación depende del historial crediticio, ingresos y capacidad de pago. Te recomiendo revisar tu reporte en Datacrédito."),
    (["requisitos", "que necesito", "que piden", "freelancer", "independiente", "sin nomina", "me aprueban"], "credito", "consulta_requisitos", "baja",
     ["requisitos crédito Serfinanza"], True, True,
     "Para crédito de libre inversión: documento de identidad, certificado de ingresos y mínimo 6 meses como cliente."),
    (["tasa", "interes credito", "cuanto cobran"], "credito", "consulta_tasa", "baja",
     ["tasa crédito Serfinanza"], False, False,
     "El crédito de libre inversión tiene tasa desde 14% E.A. Puedo simularlo si me das monto y plazo."),
    (["perdi", "robaron", "extravio", "se me perdio"], "tarjeta", "perdida_tarjeta", "alta",
     ["bloquear tarjeta perdida"], False, False,
     "Voy a bloquear tu tarjeta ahora mismo. Cargos posteriores no son tu responsabilidad."),
    (["bloquea", "anular tarjeta", "cancelar tarjeta"], "tarjeta", "bloqueo_tarjeta", "media",
     ["bloqueo tarjeta"], False, False,
     "Puedo bloquear tu tarjeta inmediatamente. ¿Es por pérdida, robo o decisión propia?"),
    (["cupo", "limite tarjeta"], "tarjeta", "consulta_cupo", "baja",
     ["consultar cupo tarjeta"], False, False,
     "Tu cupo lo ves en la App Serfinanza → Mis Tarjetas → Cupo."),
    (["aumento de cupo", "subir cupo", "mas cupo"], "tarjeta", "solicitud_aumento_cupo", "media",
     ["aumento cupo tarjeta"], True, True,
     "Solicita el aumento desde la App → Mis Tarjetas → Aumento de cupo. Se evalúa por uso y capacidad de pago."),
    (["pago minimo"], "pago", "pago_minimo", "baja",
     ["pago mínimo tarjeta"], True, True,
     "Pago mínimo es lo menor que evita mora. Pagar solo el mínimo genera intereses. Lo recomendado es pagar el total."),
    (["pago total"], "pago", "pago_total", "baja",
     ["pago total tarjeta"], False, False,
     "Tu pago total es el saldo completo. Si lo pagas antes de la fecha límite no se generan intereses."),
    (["diferir", "cuotas"], "pago", "diferimiento", "baja",
     ["diferir compras tarjeta"], False, False,
     "Puedes diferir hasta 36 cuotas desde la App Serfinanza."),
    (["debito automatico", "domiciliar"], "pago", "debito_automatico", "media",
     ["débito automático tarjeta"], False, False,
     "Puedo radicar el débito automático. ¿Pago mínimo o total cada mes?"),
    (["extracto", "estado de cuenta"], "extracto", "generacion_extracto", "media",
     ["generar extracto Serfinanza"], False, False,
     "Puedo generar tu extracto ahora. ¿Del último mes o de otro periodo?"),
    (["simulador cdt", "cuanto me rinde", "rendimiento cdt"], "cdt", "simulacion_cdt", "baja",
     ["simulador CDT Serfinanza"], False, True,
     "Simulo CDT con tasas vigentes. Dime monto y plazo. SuperCDT requiere mínimo $20.000.000 COP."),
    (["cdt", "supercdt"], "cdt", "consulta_rendimiento", "baja",
     ["tasa CDT Serfinanza"], True, False,
     "Tasas CDT van de 8,50% a 12,20% E.A. SuperCDT 12,80% E.A. a 360 días."),
    (["abrir cuenta", "abrir cdt"], "ahorro", "apertura_producto", "baja",
     ["abrir cuenta Serfinanza"], True, False,
     "Abre tu cuenta o CDT desde la App, web o sucursal."),
    (["registrar", "ingresar app", "primer ingreso"], "app", "registro_app", "baja",
     ["registrarse Serfinanza Virtual"], False, False,
     "Registro: serfinanza.com.co/personas → Registrarme → documento → OTP → usuario/clave."),
    (["olvide clave", "olvido clave", "perdi clave", "recuperar clave", "contraseña"], "app", "olvido_clave", "media",
     ["olvidé mi clave Serfinanza"], False, False,
     "Pulsa 'Olvidé mi clave', digita usuario, recibe OTP y crea nueva clave."),
    (["olvide usuario", "no recuerdo usuario"], "app", "olvido_usuario", "media",
     ["recuperar usuario Serfinanza"], False, False,
     "Pulsa 'Olvidé mi usuario' y digita tu documento. Te lo envían por SMS."),
    (["no llega otp", "no recibo codigo", "no llega codigo"], "app", "problema_otp", "media",
     ["no llega OTP Serfinanza"], True, True,
     "Verifica señal, espera 60s y pulsa 'Reenviar'. Si en 3 intentos no llega, llama al 01-8000-919-440."),
    (["actualizar datos", "cambiar celular", "cambiar correo"], "datos_personales", "actualizacion_datos", "baja",
     ["actualizar datos cliente"], False, False,
     "Actualiza por App, web, oficinas, línea o WhatsApp. La app es inmediata."),
    (["fraude", "no reconoce", "no fui yo", "clonaron", "uso tarjeta", "uso sin autorizacion", "cobro extraño", "movimiento extraño"], "fraude", "reporte_fraude", "alta",
     ["reportar fraude tarjeta"], False, False,
     "Lamento mucho lo ocurrido. Bloqueo tu tarjeta ya y te conecto con un asesor para abrir el caso."),
    # --- Promociones (catalogadas por categoría del comercio) ---
    (["promocion supermercado", "descuento supermercado", "olimpica", "exito", "descuento mercado",
      "promo mercado", "mercado descuento"], "promociones", "promocion_supermercado", "baja",
     ["descuentos supermercado Serfinanza", "promo Olimpica Serfinanza"], True, True,
     "Tenemos descuentos vigentes en Olímpica (10%), Éxito (5% cashback), D1/Ara (6 cuotas s/i) y Justo & Bueno (8% permanente)."),
    (["promocion restaurante", "descuento restaurante", "frisby", "corral", "crepes", "comer descuento",
      "2x1 restaurante", "tienen 2x1", "2x1 comida"],
     "promociones", "promocion_restaurante", "baja",
     ["descuentos restaurantes Serfinanza"], True, True,
     "Tenemos 2x1 en Frisby los jueves (Gold/Platinum), 25% en El Corral cenas (Platinum), 20% en Crepes & Waffles Sostenibles, y 15% en Subway."),
    (["promocion viaje", "descuento viaje", "promo tiquete", "promo vuelo", "promo avianca", "promo latam",
      "descuento despegar", "decameron promo", "booking", "millas avianca", "cashback booking",
      "descuento millas"],
     "promociones", "promocion_viajes", "baja",
     ["promociones viaje tarjeta Serfinanza"], True, True,
     "En viajes: 30.000 millas LifeMiles Avianca (Platinum), 24 cuotas s/i LATAM (Gold/Platinum), 15% Despegar, 20% Decameron, 10% cashback Booking."),
    (["promocion electrodomestico", "descuento alkosto", "descuento falabella", "promo ktronix",
      "promo electrodomestico", "tv descuento", "promo mercado libre"], "promociones", "promocion_electronica", "baja",
     ["promociones electrodomésticos Serfinanza"], True, True,
     "Para electrónica: 36 cuotas s/i en línea blanca Falabella (Gold/Platinum), 24 cuotas + 8% en Alkosto/Ktronix, 12 cuotas s/i en Mercado Libre."),
    (["promocion cine", "descuento cine", "netflix gratis", "promo entretenimiento",
      "spotify gratis", "crunchyroll descuento", "2x1 cine"], "promociones", "promocion_entretenimiento", "baja",
     ["descuento cine Serfinanza", "Netflix gratis tarjeta"], True, True,
     "Entretenimiento: 2x1 Cine Colombia los martes, 30% Royal Films siempre, 3 meses Netflix/Spotify al adquirir Gold o Platinum, 50% Crunchyroll primer año."),
    (["promocion", "promociones", "descuento", "que beneficios", "que promo", "que descuentos",
      "ofertas", "que ofertas", "beneficios tengo", "tengo descuento"], "promociones", "consulta_promocion", "baja",
     ["promociones Serfinanza vigentes", "beneficios tarjeta crédito"], True, True,
     "Te puedo decir las promociones vigentes. ¿De qué categoría te interesa: supermercado, restaurante, viajes, electrónica o entretenimiento?"),

    (["queja", "reclamo", "mal servicio", "no sirve", "tardando", "no responden", "muy mal", "pesimo", "horrible"], "general", "queja_reclamo", "alta",
     ["queja Serfinanza"], True, True,
     "Lamento la demora. Escalo tu caso con prioridad alta para que un asesor te contacte hoy."),
    (["hola", "buenos dias", "buenas tardes"], "general", "saludo", "baja",
     [], False, False,
     "¡Hola! Soy SAGA, el asistente de Banco Serfinanza. ¿En qué te puedo ayudar?"),
    (["gracias", "muchas gracias"], "general", "agradecimiento", "baja",
     [], False, False,
     "Para eso estoy. Cualquier cosa, escríbeme. 🙂"),
    (["chao", "hasta luego", "adios"], "general", "despedida", "baja",
     [], False, False,
     "¡Con gusto! Estoy aquí 24/7."),
]


# Marcadores de sentimiento y urgencia
SENT_FRUSTR = ["frustrado", "molesto", "fastidiado", "muy mal", "tardando", "no sirve", "indignado"]
SENT_ANSIE = ["nervioso", "asustado", "preocupado", "angustiado", "estresado"]
SENT_GRATI = ["gracias", "perfecto", "util", "agradezco", "buenisimo"]
SENT_ENOJO = ["enojado", "rabia", "harto", "indignante"]
SENT_ALEG = ["genial", "feliz", "contento", "excelente"]
URG_HIGH = ["urgente", "ya", "ahora", "rapido", "inmediato", "ayuda"]


class RulesProvider:
    name = "rules"

    async def classify(self, mensaje: str) -> BrainOutput:
        low = _norm(mensaje)

        # Fuera de scope rápido — palabras no bancarias muy obvias
        non_bank = ["receta", "junior barranquilla", "netflix", "fisica cuantica", "tarea"]
        if any(k in low for k in non_bank):
            return BrainOutput(
                categoria="fuera_de_scope", intencion="indefinido",
                sentimiento="neutral", urgencia="baja",
                geo_keywords=[], faq_opportunity=False, article_opportunity=False,
                respuesta_optima="Soy SAGA de Banco Serfinanza. ¿Te ayudo con tu cuenta, tarjeta, CDT o la app?",
                confidence=0.9, source="rules",
            )

        cat, intent, urg, gkw, faq, art, resp = "general", "indefinido", "media", [], False, False, "Cuéntame un poco más para ayudarte mejor."
        # Matching tolerante: para keywords multi-palabra, verificamos que TODOS
        # los tokens aparezcan en el mensaje (en cualquier orden, con palabras en medio).
        def _kw_match(kw: str, txt: str) -> bool:
            if kw in txt:
                return True
            toks = [t for t in kw.split() if len(t) >= 3]
            if not toks:
                return False
            return all(t in txt for t in toks)

        best_score = 0
        for kws, c, i, u, g, f, a, r in RULE_MATCHERS:
            matches = sum(1 for k in kws if _kw_match(k, low))
            if matches > best_score:
                best_score = matches
                cat, intent, urg, gkw, faq, art, resp = c, i, u, g, f, a, r

        sent = "neutral"
        if any(k in low for k in SENT_ANSIE): sent = "ansiedad"
        if any(k in low for k in SENT_FRUSTR): sent = "frustracion"
        if any(k in low for k in SENT_ENOJO): sent = "enojo"
        if any(k in low for k in SENT_GRATI): sent = "gratitud"
        if any(k in low for k in SENT_ALEG): sent = "alegria"

        if any(k in low for k in URG_HIGH) and urg != "alta":
            urg = "alta"

        return BrainOutput(
            categoria=cat, intencion=intent, sentimiento=sent, urgencia=urg,
            geo_keywords=gkw, faq_opportunity=faq, article_opportunity=art,
            respuesta_optima=resp, confidence=0.55, source="rules",
        )


# ===== Selector único al startup ==============================================

_provider = None


def get_brain_provider():
    global _provider
    if _provider is not None:
        return _provider
    # 1. Modelo local fine-tuned
    if (LOCAL_ADAPTER_DIR / "adapter_config.json").exists():
        try:
            _provider = HFLoRAProvider()
            print(f"[BRAIN] Modelo LOCAL detectado: {LOCAL_ADAPTER_DIR.name}")
            return _provider
        except Exception as e:
            print(f"[BRAIN] No se pudo cargar adapter local: {e}. Caigo a Gemini.")
    # 2. Gemini
    if settings.google_api_key:
        try:
            _provider = GeminiFewShotProvider()
            print(f"[BRAIN] Gemini few-shot activo")
            return _provider
        except Exception as e:
            print(f"[BRAIN] Gemini no disponible: {e}. Caigo a reglas.")
    # 3. Reglas
    _provider = RulesProvider()
    print(f"[BRAIN] Reglas determinísticas activas (sin GPU, sin Gemini)")
    return _provider


async def classify(mensaje: str) -> BrainOutput:
    t0 = time.time()
    provider = get_brain_provider()
    try:
        result = await provider.classify(mensaje)
    except Exception as e:
        # Si el provider preferido falla, degrada
        print(f"[BRAIN] {provider.name} falló ({e}), caigo a reglas")
        result = await RulesProvider().classify(mensaje)
    return result
