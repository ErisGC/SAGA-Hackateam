# Cumplimiento de Rúbrica + Brief de la Funcionaria — SAGA

> Este documento mapea cada criterio de evaluación contra el código entregado.
> Es el referente para defender el sistema frente al jurado.

---

## Parte A — Los 3 Dolores del Brief de la Funcionaria (audio)

Transcripción del audio (segundos relevantes):

| Segundo | Cita textual | Dolor identificado |
|---|---|---|
| 0:21 | *"La innovación con IA va a revolucionar la forma en la que hacemos las cosas"* | Capacidad inteligente, no audit estática |
| 0:54 | *"Hoy si nosotros no aparecemos digitalmente no existimos"* | Presencia digital crítica |
| 1:11 | *"Las personas no empiezan su búsqueda en el banco, empiezan en Google, en buscadores, en IA generativa"* | Funnel inicia ANTES del sitio |
| 1:42 | *"No es solo herramienta que audita SEO, eso ya existe (SemRush, Google Console). Buscamos capacidades inteligentes"* | NO es solo auditoría — es IA |
| 2:22 | *"El banco tiene tres puntos débiles: SEO, presencia en IA, y analítica/medición"* | **Los 3 dolores explícitos** |
| 3:00 | *"El equipo de marketing se va a dormir, una herramienta nuestra escanea la web del banco toda la noche, y al día siguiente entran y ven qué sugirió la IA"* | **La metáfora central: trabajo nocturno autónomo** |

### Mapeo Brief → Código

| Dolor mencionado por la funcionaria | Módulo implementado | URL/endpoint que lo evidencia |
|---|---|---|
| **D1 · SEO clásico del sitio** | `app/brand_intel/seo_auditor.py` | `POST /api/v1/brand-intel/seo/audit` |
| **D2 · Presencia en motores de IA** | `app/brand_intel/llm_visibility.py` + `app/funnel/geo.py` | `POST /api/v1/brand-intel/llm/scan` |
| **D3 · Analítica que encuentra oportunidades** | `app/funnel/geo.py::geo_opportunities` + Funnel Intelligence | `GET /api/v1/funnel/intelligence/geo-opportunities` |
| **"Capacidades inteligentes" no audit estática** | LLM en cada paso: clasificación, recomendación, generación contenido | `POST /api/v1/agent/respond` |
| **"Marketing se duerme, herramienta trabaja"** | `app/brand_intel/scheduler.py` (corre cada noche 03:00) | Logs del server: `[BRAND_INTEL] Scheduler iniciado` |
| **"Al día siguiente ven qué sugirió"** | Morning Brief consolidado | `GET /api/v1/brand-intel/morning-brief/latest` |

### Las capacidades inteligentes que entregamos (no solo auditoría)

| Capacidad | Cómo se diferencia de SemRush / Google Console |
|---|---|
| **Genera contenido publicable** (FAQ, title tags, meta descriptions, copy) | SemRush dice "agrega contenido", SAGA lo escribe y lo deja para aprobar |
| **Detecta gaps GEO desde el funnel de visitantes reales** | Otros usan keywords abstractas; SAGA escucha lo que los visitantes anónimos preguntan al chat |
| **Monitorea presencia en ChatGPT/Gemini** (no solo Google) | Google Console solo mide Google. SAGA mide motores de IA generativa. |
| **Adapta el mensaje al perfil del cliente** (Caribbean Spanish, tier de tarjeta) | SemRush es un dashboard. SAGA conversa. |
| **Trust Layer + Habeas Data + Audit chain** | Necesario para banca; herramientas SaaS USA no cumplen |

---

## Parte B — Rúbrica oficial (REQUERIMIENTOS_SAGA_v2.md, sección 3)

### Criterio 1 — Demo robusta y end-to-end que resiste variaciones realistas en vivo

**Lo que pide la rúbrica:**
> "La demo cubre 3 flujos completos de principio a fin. Los jueces pueden pedir
> variaciones en vivo. Test set de 50 preguntas validadas. Existe plan B
> (video grabado, datos pre-cargados). El sistema degrada graciosamente."

**Cómo se cumple:**

| Requisito | Implementación | Verificable en |
|---|---|---|
| 3 flujos demo end-to-end | Demo A (cliente WhatsApp), Demo B (asesor cockpit), Demo C (Brand Intel + jurado) | `DEMO_PLAN.md` |
| Resistencia a variaciones | Brain classifier acepta 12 categorías × 28 intenciones × regionalismos | `backend/app/brain/classifier.py` |
| Test set 50 preguntas | Generado + validado en pipeline de entrenamiento | `backend/tests/test_set_50.json` |
| Plan B con video | `DEMO_PLAN.md` documenta cómo grabar y dónde subirlo | Sección "Plan de contingencia" |
| Datos pre-cargados | Seeds determinísticos: 1000 clientes mkt, 500 sesiones funnel, 21 promos, demos | `backend/app/*/seed.py` |
| Degradación graciosa | Triple fallback en Brain + LLM + Mensajería + Modelo entrenado | `GET /api/v1/health` muestra `modo_degradacion` |
| Smoke test E2E | 21 verificaciones automáticas | `python backend/scripts/smoke_test_e2e.py` |

### Criterio 2 — Problema real validado con camino concreto a despliegue

**Lo que pide la rúbrica:**
> "El problema lo articuló Serfinanza, no nosotros. Existe ruta clara
> post-hackathon. Hay modelo de negocio defendible. Hay benchmarks de mercado."

**Cómo se cumple:**

| Requisito | Sección del proyecto |
|---|---|
| Problema articulado por el banco | 6 dolores en `REQUERIMIENTOS_SAGA_v2.md §1.2` + 3 dolores adicionales del audio (esta tabla, Parte A) |
| Ruta post-hackathon | `README.md` sección "Roadmap post-hackathon" — 5 fases con plazos |
| Modelo de negocio | `README.md` sección "Modelo de negocio" — pricing outcome-based estilo Altur |
| Benchmarks de mercado | `REQUERIMIENTOS_SAGA_v2.md §2` — análisis de Decagon, Sierra, Casca, Altur, etc. |
| Compatibilidad con stack del banco | Documentado: API REST OpenAPI 3.1, Docker, on-premise, swap a Copilot Studio |
| Cumplimiento regulatorio | Ley 1581 (Habeas Data), Ley 1266 (HD Financiero), Superintendencia Financiera — implementados |

### Criterio 3 — Uso sofisticado y bien justificado de IA con manejo claro de límites

**Lo que pide la rúbrica:**
> "Cada componente IA tiene razón explícita de existir. Cada componente tiene
> plan documentado para alucinaciones, errores, casos borde, fallbacks. El
> sistema admite cuándo NO sabe. Hay verificación numérica obligatoria. Hay
> audit trail completo."

**Cómo se cumple (componente por componente):**

| Componente IA | Razón de existir | Manejo de límite | Fallback |
|---|---|---|---|
| **Brain Classifier (modelo entrenado o Gemini o reglas)** | Clasificar intención conversacional con JSON estructurado | Triple fallback automático según disponibilidad | Reglas siempre disponibles, cero red, cero GPU |
| **RAG híbrido (TF-IDF + BM25 + RRF)** | Recuperar contexto verificable de los PDFs oficiales | Umbral mínimo de score, sino "no encontré información" | Mensaje claro al usuario sin inventar |
| **Numeric Verifier** | Validar que cifras de respuesta están en el contexto | Si una cifra no se verifica, bloquea respuesta | "Déjame verificar con asesor humano" |
| **LLM generativo (síntesis respuesta)** | Producir respuestas naturales basadas en contexto | Prompt con reglas absolutas + grounding obligatorio | Template determinístico que solo cita chunks |
| **AI Matching Engine (recomendador producto)** | Sugerir mejor producto por intent + perfil | Catálogo cerrado de 6 productos, no inventa | Fallback al producto de entrada (Clásica) |
| **Caribbean Spanish Engine** | Normalizar regionalismos antes del retrieval | Diccionario explícito de 50+ términos + sinónimos | Si no entiende, pide reformular |
| **Detector prompt injection** | Bloquear jailbreak attempts | 14 patrones adversariales detectados | Responde con mensaje seguro y registra intento |
| **LLM Visibility Monitor** | Medir presencia de Serfinanza en ChatGPT/Gemini | Gemini real o simulación determinística | Simulación creíble sin red |
| **SEO Auditor** | Analizar sitio del banco y proponer mejoras | Snapshot HTML (no scraping real) — fiable en demo | Issues marcadas por severidad (crítico/alto/medio) |
| **Content Generator** | Producir contenido publicable optimizado SEO+GEO | RAG obligatorio + system prompt anti-alucinación | Template determinístico desde chunks |

**Manejo de límites GLOBAL — degradación graciosa en 5 niveles:**

| Nivel | Qué cae | Qué sigue funcionando |
|---|---|---|
| 1 | Todo OK | Todo |
| 2 | Modelo Brain LoRA no cargó | Gemini few-shot |
| 3 | Gemini caído | Reglas determinísticas |
| 4 | Twilio/Telegram caídos | Mensajería en modo simulación (devuelve qué SE HABRÍA enviado) |
| 5 | Backend caído | Service worker PWA sirve la última versión cacheada |

**Audit trail de cada decisión de IA:**
- Hash chain SHA-256 encadenado en `app/audit/hash_chain.py`
- Cada respuesta queda en `AuditLog` con: pregunta, chunks recuperados, modelo usado, verificaciones, costo USD
- Endpoint `/api/v1/audit/integridad` verifica la cadena completa (útil para Superfinanciera)

**Model Card pública:**
- Endpoint `/api/v1/ml/model-card` con 7 componentes IA + limitaciones + contacto del responsable

---

## Parte C — Cumplimiento de los 31 RFs del documento

### Conocimiento y respuestas (RF-01 a RF-05) ✓

| RF | Implementación |
|---|---|
| RF-01 Respuestas en lenguaje natural sobre KB | `app/agents/orchestrator.py` |
| RF-02 Citas verificables (doc + página + sección) | `app/schemas.py::Cita`, mostrado en cada respuesta |
| RF-03 Negarse cuando no sabe | Umbral RAG + mensaje "no tengo info oficial" |
| RF-04 Verificación numérica obligatoria | `app/rag/numeric_verifier.py` |
| RF-05 Multi-agente para queries compuestas | Orquestador activa 2-3 especialistas si dudoso |

### Personalización (RF-06 a RF-10) ✓

| RF | Implementación |
|---|---|
| RF-06 Identifica perfil y modula respuesta | `agent._ajustar_por_perfil()` |
| RF-07 Platinum recibe beneficios premium en respuesta | Si tier=PLATINUM agrega sala VIP/concierge |
| RF-08 Asesor junior recibe pasos + scripts + advertencias | `agent._generar_variantes_asesor()` |
| RF-09 Asesor senior respuesta ejecutiva | Variante "ejecutiva" |
| RF-10 Memoria conversación 10+ turnos | Tabla `conversaciones` + `mensajes` |

### Multi-canal (RF-11 a RF-15) ✓

| RF | Implementación |
|---|---|
| RF-11 Cliente vía WhatsApp | Webhook `/api/v1/messaging/whatsapp/webhook` |
| RF-12 Cliente vía web mobile responsive | `/` con Tailwind mobile-first |
| RF-13 Asesor vía web | `/asesor` cockpit |
| RF-14 Persistencia entre canales | `usuario_id` único, conversaciones todas en BD |
| RF-15 Asesor pega texto y SAGA responde + variantes | Endpoint `WEB_ASESOR` devuelve `variantes_asesor` |

### Trust Layer (RF-16 a RF-21) ✓

| RF | Implementación |
|---|---|
| RF-16 3 niveles de riesgo | `app/trust/risk.py::TOOL_RISK_MAP` |
| RF-17 Bajo: confirmación simple | `api/actions.py::confirmar` |
| RF-18 Medio: confirmación + resumen | Preview obligatorio |
| RF-19 Alto: confirmación + 2FA + supervisor | OTP 123456 + flag supervisor |
| RF-20 Reversible 5 minutos | `app/config.py::undo_window_seconds=300` |
| RF-21 Preview completo pre-acción | `trust/risk.py::generar_preview()` |

### Auditoría y transparencia (RF-22 a RF-26) ✓

| RF | Implementación |
|---|---|
| RF-22 AuditLog inmutable | Hash chain SHA-256 |
| RF-23 Historial accesible al cliente | `/api/v1/chat/conversaciones/{id}` |
| RF-24 Export JSON portable | `/api/v1/users/{id}/export` |
| RF-25 Derecho al olvido | `/api/v1/users/{id}/forget` |
| RF-26 Model card pública | `/api/v1/ml/model-card` |

### Casos obligatorios del reto (RF-27 a RF-31) ✓

Verificados automáticamente en `smoke_test_e2e.py` — los 5 pasan.

---

## Parte D — Cómo verificar TODO esto en 3 minutos

```bash
# 1. Arranca el server
cd backend && python -m uvicorn app.main:app --port 8000

# 2. (en otra terminal) Verifica los 21 puntos críticos
python backend/scripts/smoke_test_e2e.py

# Resultado esperado:
# ✓ TODOS PASARON (21/21 · 100%)
# Sistema listo para demo.
```

## Parte E — Lo que falta SOLO recibir del compañero

| Pieza | Estado | Qué hacer al recibir |
|---|---|---|
| `brain-lora.zip` (modelo entrenado) | Esperando | Doble clic `install_brain_model.bat` |

Eso es literalmente todo. El install_brain_model.bat:
1. Descomprime en `backend/models/brain-lora/`
2. Instala dependencias de inferencia
3. **Ejecuta `verify_brain_model.py` automáticamente** → te dice si funciona
4. Te dice qué reiniciar
