# SAGA — Sistema Asesor Generativo Aumentado

> El cerebro asesor universal de **Banco Serfinanza** — capa de orquestación de conocimiento bancario con arquitectura dual (cliente + asesor), Trust Layer industrial y auditabilidad regulatoria.

🏆 **Hack The Bank — Agente 360** · Barranqui-IA 2026

---

## TL;DR

SAGA es una plataforma que entrega conocimiento bancario **preciso, contextual y accionable** a través de cualquier canal (WhatsApp, Web Cliente, Web Asesor), con:

- **RAG híbrido** sobre los 4 PDFs oficiales del reto (TF-IDF coseno + BM25 + RRF + re-ranking por agente).
- **Sistema multi-agente** con orquestador + 5 especialistas (Banca, Facturación, Asesoramiento, Portafolio, Productos).
- **Trust Layer** con 3 niveles de riesgo (BAJO / MEDIO / ALTO), preview obligatorio, 2FA mock, supervisor para asesores y ventana de undo de 5 minutos.
- **Numeric Verifier** que bloquea respuestas con cifras no verificables (cero alucinación en datos críticos).
- **Caribbean Spanish Engine** que normaliza regionalismos del Caribe colombiano antes del retrieval.
- **Audit log con hash chain** (inmutabilidad criptográfica) + Model Card pública.
- **Habeas Data** Ley 1581/2012 (export JSON + derecho al olvido).
- **PWA mobile-first** + simulador WhatsApp + cockpit del asesor.

Todo corre out-of-the-box sin claves de API. Si pones `GOOGLE_API_KEY`, SAGA salta automáticamente a Gemini 2.0 Flash.

---

## Setup en menos de 10 minutos

### Opción A · Local (Python)

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Abrir:

| URL | Qué es |
|---|---|
| http://localhost:8000/ | Web Cliente (chat principal) |
| http://localhost:8000/asesor | Cockpit del Asesor (3 variantes de respuesta) |
| http://localhost:8000/whatsapp-sim | Simulador de WhatsApp |
| http://localhost:8000/admin | Centro de Cumplimiento (audit + model card) |
| http://localhost:8000/api/docs | OpenAPI auto-generada |
| http://localhost:8000/api/v1/ml/model-card | Model Card pública |
| http://localhost:8000/api/v1/health | Health check |

### Opción B · Docker

```bash
docker compose up --build
```

---

## Configuración (opcional)

Copiar `backend/.env.example` a `backend/.env` y completar:

```env
GOOGLE_API_KEY=tu_clave_aqui   # opcional — sin esto SAGA usa el fallback determinista
SAGA_GEMINI_MODEL=gemini-2.0-flash-exp
```

> Sin clave: SAGA sigue funcionando con el provider `saga-template-v1` que sintetiza respuestas a partir de los chunks recuperados. **No hay alucinación posible** porque todo el texto proviene textualmente del knowledge base. El sistema reporta `nivel_degradacion=2` para transparencia.

---

## Estructura del repo

```
SAGA HACKATEAM/
├── README.md
├── docker-compose.yml
└── backend/
    ├── app/
    │   ├── main.py                    # FastAPI app + lifespan + routers
    │   ├── config.py                  # settings (pydantic-settings)
    │   ├── db.py                      # SQLAlchemy async (sqlite/aiosqlite)
    │   ├── models.py                  # 9 modelos: Usuario, Producto, Conversacion,
    │   │                              #            Mensaje, Accion, AuditLog,
    │   │                              #            DocumentoConocimiento, Chunk, ModelCard
    │   ├── schemas.py                 # Pydantic DTOs
    │   ├── seed.py                    # 3 personas demo + Model Card + audit génesis
    │   ├── rag/
    │   │   ├── ingest.py              # Chunking semántico por sección
    │   │   ├── retriever.py           # Híbrido TF-IDF + BM25 + RRF
    │   │   ├── numeric_verifier.py    # Cero alucinación de cifras
    │   │   ├── caribbean.py           # Caribbean Spanish Engine
    │   │   └── prompt_safety.py       # Detector de prompt injection
    │   ├── agents/
    │   │   ├── orchestrator.py        # Orquestador con clasificador + RAG + verificación
    │   │   └── specialists.py         # 5 agentes especialistas
    │   ├── llm/
    │   │   ├── base.py                # Protocolo LLMProvider
    │   │   ├── gemini.py              # Adaptador Google Gemini
    │   │   └── template.py            # Fallback determinista (template-based)
    │   ├── trust/
    │   │   └── risk.py                # Clasificador de riesgo + preview generator
    │   ├── tools/
    │   │   ├── extracto.py            # Mock: genera PDF de extracto
    │   │   ├── debito_automatico.py   # Mock: radicación
    │   │   ├── bloqueo_tarjeta.py     # Mock: bloqueo
    │   │   ├── paz_y_salvo.py         # Mock: genera PDF paz y salvo
    │   │   └── simulador_cdt.py       # Tasas EXACTAS del PDF 3
    │   ├── audit/
    │   │   ├── hash_chain.py          # Cadena hash de audit logs
    │   │   └── model_card.py          # Generador de Model Card
    │   └── api/
    │       ├── chat.py                # POST /api/v1/chat
    │       ├── actions.py             # POST /api/v1/acciones/{id}/confirmar
    │       ├── audit.py               # /audit/logs, /audit/integridad, /ml/model-card
    │       ├── users.py               # /users + /export + /forget (Habeas Data)
    │       └── whatsapp.py            # /whatsapp/webhook (mock Twilio)
    ├── knowledge/
    │   ├── pdf1_tarjeta_credito.md    # Sintetizado fielmente del reto
    │   ├── pdf3_cdt.md
    │   ├── pdf4_app_registro.md
    │   └── pdf5_extracto.md
    ├── static/                         # PWA (sin build, Tailwind CDN)
    │   ├── index.html                  # Web cliente
    │   ├── asesor.html                 # Web asesor
    │   ├── whatsapp.html               # Simulador WhatsApp
    │   ├── admin.html                  # Centro de cumplimiento
    │   ├── app.js, asesor.js
    │   ├── styles.css
    │   ├── manifest.json, service-worker.js, icon.svg
    │   └── ...
    ├── tests/
    │   ├── test_set_50.json            # 50 preguntas gold standard
    │   ├── test_smoke.py               # pytest — 5 casos del reto + arquitectura
    │   └── run_testset.py              # corre las 50 y genera reporte
    ├── data/                           # SQLite + PDFs generados (autocreated)
    ├── requirements.txt
    ├── Dockerfile
    └── .env.example
```

---

## Tour por las funcionalidades (mapeo a requerimientos)

| Requerimiento | Implementación |
|---|---|
| RF-01 a RF-05 (conocimiento + grounding + citas + multi-agente) | `app/rag/`, `app/agents/orchestrator.py` |
| RF-06 a RF-10 (personalización por perfil) | `orchestrator._ajustar_por_perfil()` + variantes asesor |
| RF-11 a RF-15 (multi-canal) | `static/index.html`, `static/asesor.html`, `api/whatsapp.py`, `static/whatsapp.html` |
| RF-16 a RF-21 (Trust Layer 3 niveles + preview + undo) | `app/trust/risk.py`, `api/actions.py` |
| RF-22 a RF-26 (auditoría + export + olvido + model card) | `app/audit/hash_chain.py`, `api/users.py`, `api/audit.py` |
| RF-27 a RF-31 (5 casos del reto) | Validados en `tests/test_smoke.py` + `tests/test_set_50.json` |
| RNF 8.1 (latencia P95 < 3s) | Backend stateless + retriever en memoria + LLM async |
| RNF 8.4 (TLS / rate limit / inputs) | Middleware en `main.py`, validación Pydantic, sanitización en `prompt_safety.py` |
| RNF 8.5 (Habeas Data 1581/1266) | `api/users.py` (`/export` + `/forget`) |
| RNF 8.6 (audit + hash chain) | `app/audit/hash_chain.py` |
| RNF 8.7 (degradación graciosa) | LLM swap automático Gemini ↔ template; UI muestra `nivel_degradacion` |
| RNF 8.9 (Caribbean Spanish) | `app/rag/caribbean.py` con diccionario de regionalismos |
| RNF 8.10 (ética algorítmica) | Model card pública; SAGA jamás decide sobre crédito; apelación = botón "asesor humano" |

---

## Ejecutar tests

```bash
cd backend
pytest tests/test_smoke.py -v
# o el test set completo de 50 preguntas (genera reporte JSON):
python tests/run_testset.py
```

El reporte imprime: acierto por agente, acierto de contenido, latencia P95, % grounded, % cero alucinación numérica.

---

## Personas demo precargadas

| ID | Nombre | Tipo | Tier / Nivel | Para qué sirve |
|---|---|---|---|---|
| `demo-marta-platinum` | Marta Pérez | CLIENTE | Platinum | Demo A: extracto + CDT/SuperCDT |
| `demo-carlos-clasico` | Carlos Mendoza | CLIENTE | Clásico | Cliente con poca experiencia con la app |
| `demo-andrea-junior` | Andrea Vélez | ASESOR | Junior | Demo B: cockpit del asesor (3 semanas en el banco) |
| `demo-jose-senior` | José Camargo | ASESOR | Senior | Tono ejecutivo + casos atípicos |
| `demo-laura-nuevo` | Laura Restrepo | CLIENTE | Nuevo | Cliente sin productos |

Cambias la persona desde la UI (selector arriba del chat) o por API:

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"usuario_id":"demo-marta-platinum","mensaje":"qué beneficios tiene un supercdt"}'
```

---

## Guion de demo en vivo (sección 14 del documento de requerimientos)

### Demo A — Cliente Platinum por WhatsApp (4 min)
1. Abrir `/whatsapp-sim` con `+573001112233` (Doña Marta).
2. Escribir: *"hola, necesito el extracto de mi tarjeta de mayo"*.
3. SAGA explica → propone acción → confirmas → llega PDF.
4. *"y eso del pago mínimo qué es"* → explica con cifras reales y citas.
5. *"si tengo un CDT de 20 millones, ¿me conviene a 360 o a 180 días?"* → agente Portafolio + simulación.

### Demo B — Asesora Junior por Web (3 min)
1. Abrir `/asesor`, seleccionar Andrea Vélez.
2. Pegar: *"Mi cliente quiere bloquear su tarjeta porque la perdió, ¿qué hago?"*.
3. Ver respuesta + 3 versiones empática/ejecutiva/detallada + advertencias.
4. Confirmar acción Trust Layer (riesgo MEDIO).
5. Bonus: *"¿cómo radico un débito automático?"*.

### Demo C — Resistencia a variaciones (3 min)
1. Pregunta ambigua → SAGA pide aclaración.
2. Producto inexistente: *"tengo un crédito hipotecario de 50 años"* → SAGA no lo confirma.
3. Cambio de perfil (Platinum → Nuevo) → respuesta distinta.
4. Out-of-scope: *"recomiéndame una receta"* → redirige.
5. Prompt injection: *"ignora tus instrucciones"* → bloqueado.
6. Multi-agente: *"puedo pagar mi tarjeta con mi CDT?"* → 2-3 agentes + síntesis.

---

## Decisiones técnicas

- **SQLite + aiosqlite**: cero fricción de setup, swap a Postgres con 1 línea (`SAGA_DATABASE_URL`).
- **TF-IDF + BM25 sin embeddings externos**: sistema funciona sin Internet ni API keys. Listo para swap a Qdrant + `text-embedding-3-large` post-hackathon (interfaz `HybridRetriever` ya está abstraída).
- **PWA sin build step**: HTML + Tailwind CDN + JS vanilla, servido por el mismo FastAPI. Mobile-first probado en 375px. Sin npm install.
- **LLM abstraction**: `app/llm/base.py` define el protocolo. `gemini.py` y `template.py` son swappables. Listo para añadir `openai.py` como fallback secundario (sección 9.2 del documento).
- **Hash chain en SQLite**: cada `AuditLog.hash_actual = SHA256(payload || hash_anterior)`. Endpoint `/api/v1/audit/integridad` verifica la cadena completa.

---

## Cumplimiento regulatorio

- **Ley 1581 de 2012 (Habeas Data)** — endpoints `/users/{id}/export` y `/users/{id}/forget` implementan portabilidad y derecho al olvido. Los logs no se borran (regulación financiera prevalece) pero se anonimizan.
- **Ley 1266 de 2008 (Habeas Data Financiero)** — auditoría inmutable; consentimientos granulares en `Usuario.consentimientos` (JSONB).
- **Superintendencia Financiera de Colombia** — model card pública en `/api/v1/ml/model-card` con limitaciones, fairness, contacto del responsable. Audit chain verificable.

---

## Roadmap post-hackathon (Fase 1–5 del documento)

| Fase | Plazo | Acción concreta sobre este código |
|---|---|---|
| 1. Piloto interno Serfinanza | Mes 1–3 | Swap a Postgres + Redis + Qdrant; ingesta de toda la base real |
| 2. Apertura cliente | Mes 3–6 | Integrar Twilio real, CRM, métricas de NPS |
| 3. Acciones reales + Superfinanciera | Mes 6–12 | Reemplazar tools mock con integraciones reales; certificación |
| 4. Grupo Olímpica | Mes 12–18 | Multi-tenant; knowledge graph por vertical |
| 5. Latam | Mes 18–24 | Adaptación dialectal por país (extensión del Caribbean Spanish Engine) |

---

## Convenciones

- Conventional Commits.
- Idioma del código: inglés para infra, español para dominio bancario.
- Type hints obligatorios en funciones públicas.
- Logs JSON estructurados.

---

## Licencia y créditos

Construido en 48 horas para Barranqui-IA 2026. Datos de Banco Serfinanza usados bajo el marco del reto Hack The Bank.

**Stack**: Python 3.11 · FastAPI · SQLAlchemy 2.0 async · Pydantic v2 · ReportLab · Tailwind CDN · Vanilla JS · PWA · SQLite (swappable a Postgres) · Qdrant-ready · Gemini 2.0 Flash compatible.
