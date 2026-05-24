# SAGA — Documentación UML estructural

> Diagramas UML del **estado actual del código** (no de la arquitectura aspiracional). Cada diagrama está en Mermaid: se renderizan automáticamente en GitHub, VS Code, Cursor y cualquier visor Markdown moderno.

Cubre 7 vistas:

1. [Diagrama de componentes (arquitectura macro)](#1-diagrama-de-componentes)
2. [Diagrama de paquetes (organización del código)](#2-diagrama-de-paquetes)
3. [Diagrama de clases (modelo de datos)](#3-diagrama-de-clases--modelo-de-datos)
4. [Diagrama de clases (capa de orquestación y RAG)](#4-diagrama-de-clases--orquestación-y-rag)
5. [Diagrama de secuencia (chat normal)](#5-diagrama-de-secuencia--chat-con-rag-multi-agente)
6. [Diagrama de secuencia (chat con acción Trust Layer)](#6-diagrama-de-secuencia--chat--trust-layer-end-to-end)
7. [Diagrama de estados (ciclo de vida de una acción)](#7-diagrama-de-estados--ciclo-de-vida-de-una-accion)
8. [Diagrama de actividad (pipeline RAG)](#8-diagrama-de-actividad--pipeline-rag-completo)

---

## 1. Diagrama de componentes

Vista macro del sistema. Cada caja corresponde a un módulo/capa real implementado en `backend/app/`.

```mermaid
flowchart TB
  subgraph CANALES["🔌 Canales (frontend / static)"]
    WEB_CLI["Web Cliente<br/>static/index.html + app.js"]
    WEB_ASE["Web Asesor<br/>static/asesor.html + asesor.js"]
    WA_SIM["Simulador WhatsApp<br/>static/whatsapp.html"]
    ADMIN["Panel Admin<br/>static/admin.html"]
  end

  subgraph API["🛡️ Capa de orquestación (FastAPI)"]
    MAIN["main.py<br/>· lifespan<br/>· rate-limit middleware<br/>· static mount"]
    R_CHAT["api/chat.py<br/>POST /api/v1/chat"]
    R_ACT["api/actions.py<br/>/api/v1/acciones/*"]
    R_AUD["api/audit.py<br/>/audit, /model-card"]
    R_USR["api/users.py<br/>/users, /export, /forget"]
    R_WA["api/whatsapp.py<br/>/whatsapp/webhook"]
  end

  subgraph ORQ["🧠 Orquestador Multi-Agente"]
    ORQUEST["agents/orchestrator.py<br/>Orquestador"]
    SPEC["agents/specialists.py<br/>AGENTS dict (5)"]
  end

  subgraph SAFETY["🛑 Capa de seguridad"]
    PS["rag/prompt_safety.py<br/>is_prompt_injection()<br/>sanitize_input()"]
    CARIB["rag/caribbean.py<br/>normalize_caribbean()<br/>detect_intent_bancaria()<br/>expand_query()"]
  end

  subgraph RAG["📚 Capa de Conocimiento (RAG)"]
    INGEST["rag/ingest.py<br/>load_knowledge_chunks()"]
    RETR["rag/retriever.py<br/>HybridRetriever<br/>(TF-IDF + BM25 + RRF)"]
    NUMV["rag/numeric_verifier.py<br/>verify_figures()"]
    KB[("knowledge/*.md<br/>4 PDFs sintetizados")]
  end

  subgraph LLM["🤖 LLM"]
    LBASE["llm/base.py<br/>LLMProvider protocol"]
    LGEM["llm/gemini.py<br/>GeminiProvider"]
    LTPL["llm/template.py<br/>TemplateProvider<br/>(fallback determinista)"]
  end

  subgraph TRUST["⚖️ Trust Layer"]
    RISK["trust/risk.py<br/>clasificar()<br/>generar_preview()"]
  end

  subgraph TOOLS["⚙️ Tools (acciones mock)"]
    TEXT["tools/extracto.py<br/>genera PDF ReportLab"]
    TDEB["tools/debito_automatico.py"]
    TBLQ["tools/bloqueo_tarjeta.py"]
    TPAZ["tools/paz_y_salvo.py<br/>genera PDF ReportLab"]
    TSIM["tools/simulador_cdt.py<br/>tasas exactas PDF 3"]
  end

  subgraph AUDIT["🔐 Auditoría"]
    HASH["audit/hash_chain.py<br/>write_audit() + verify_chain()"]
    MCARD["audit/model_card.py<br/>build_model_card()"]
  end

  subgraph PERS["💾 Persistencia"]
    DB["db.py<br/>SQLAlchemy async + aiosqlite"]
    MODELS["models.py<br/>9 entidades"]
    SQLITE[("SQLite<br/>data/saga.db")]
    FILES[("data/generated/<br/>PDFs generados")]
  end

  WEB_CLI -- "fetch /api/v1/chat" --> R_CHAT
  WEB_ASE -- "fetch /api/v1/chat" --> R_CHAT
  WA_SIM  -- "POST /api/v1/whatsapp/webhook" --> R_WA
  ADMIN   -- "GET /audit, /model-card" --> R_AUD
  WEB_CLI -- "POST /acciones/{id}/confirmar" --> R_ACT
  WEB_ASE -- "POST /acciones/{id}/confirmar" --> R_ACT
  ADMIN   -- "GET /users/{id}/export · DELETE /forget" --> R_USR

  R_CHAT --> ORQUEST
  R_WA   --> ORQUEST
  R_ACT  --> TOOLS
  R_ACT  --> HASH
  R_AUD  --> HASH
  R_AUD  --> MCARD
  R_USR  --> HASH

  ORQUEST --> PS
  ORQUEST --> CARIB
  ORQUEST --> RETR
  ORQUEST --> NUMV
  ORQUEST --> LBASE
  ORQUEST --> SPEC
  ORQUEST --> RISK
  ORQUEST --> HASH

  LBASE -.implementado por.-> LGEM
  LBASE -.implementado por.-> LTPL

  RETR --> KB
  INGEST --> KB

  TOOLS --> FILES
  HASH  --> MODELS
  MCARD --> MODELS
  MODELS --> DB --> SQLITE
```

---

## 2. Diagrama de paquetes

Mapa de dependencias entre los paquetes Python.

```mermaid
flowchart LR
  app[(app)]
  api[api/]
  agents[agents/]
  rag[rag/]
  llm[llm/]
  trust[trust/]
  tools[tools/]
  audit[audit/]

  config["config.py"]
  db["db.py"]
  models["models.py"]
  schemas["schemas.py"]
  seed["seed.py"]
  main["main.py"]

  main --> api
  main --> db
  main --> seed
  main --> config
  main --> rag

  api --> agents
  api --> audit
  api --> models
  api --> schemas
  api --> tools
  api --> trust
  api --> db
  api --> config

  agents --> rag
  agents --> llm
  agents --> schemas
  agents --> config

  rag --> config

  llm --> config

  trust --> models

  tools --> config

  audit --> models

  models --> db
  seed --> models
  seed --> audit

  classDef leaf fill:#eef2ff,stroke:#3730a3
  classDef core fill:#fef3c7,stroke:#92400e
  class config,db,models,schemas leaf
  class agents,rag,llm,trust core
```

**Convención de dependencias (sin ciclos)**:

- `main` orquesta todo y monta routers.
- `api/*` no se importan entre sí (sin acoplamiento horizontal).
- `agents/`, `rag/`, `llm/`, `trust/`, `tools/`, `audit/` son módulos verticales independientes.
- `models`, `db`, `config`, `schemas` son la base compartida (no dependen de nada de negocio).

---

## 3. Diagrama de clases — modelo de datos

Modelos SQLAlchemy 2.0 mapeados en `app/models.py`. Corresponden a la **sección 10** del documento de requerimientos.

```mermaid
classDiagram
  direction LR

  class Usuario {
    +str id PK
    +UsuarioTipo tipo
    +str nombre
    +str telefono
    +str email
    +PerfilTier perfil_tier
    +NivelExperiencia nivel_experiencia
    +dict consentimientos
    +str ciudad
    +datetime created_at
  }

  class Producto {
    +str id PK
    +str usuario_id FK
    +str tipo
    +str numero_enmascarado
    +dict datos
  }

  class Conversacion {
    +str id PK
    +str usuario_id FK
    +Canal canal
    +datetime iniciada_en
    +datetime ultima_actividad
    +dict contexto
  }

  class Mensaje {
    +str id PK
    +str conversacion_id FK
    +Rol rol
    +str contenido
    +list~dict~ citas
    +str agente_usado
    +float confianza
    +int latencia_ms
    +datetime timestamp
  }

  class Accion {
    +str id PK
    +str conversacion_id FK
    +str usuario_id FK
    +str tipo
    +dict parametros
    +NivelRiesgo nivel_riesgo
    +EstadoAccion estado
    +str preview_mostrado
    +dict resultado
    +bool confirmacion_recibida
    +datetime created_at
    +datetime executed_at
    +datetime undone_at
  }

  class AuditLog {
    +str id PK
    +str conversacion_id
    +str usuario_id
    +str accion
    +dict payload
    +str modelo_ia_usado
    +str version
    +float costo_estimado_usd
    +str ip_origen
    +datetime timestamp
    +str hash_anterior
    +str hash_actual
  }

  class DocumentoConocimiento {
    +str id PK
    +str nombre
    +str version
    +datetime fecha_subida
    +str ruta_archivo
    +str hash
    +int chunks_count
    +str embedding_model
  }

  class Chunk {
    +str id PK
    +str documento_id FK
    +str contenido
    +int pagina
    +str seccion
    +dict metadata
  }

  class ModelCard {
    +str id PK
    +str version
    +datetime fecha_actualizacion
    +str modelo_base
    +str dataset_conocimiento_version
    +dict metricas
    +str limitaciones
    +str contacto_responsable
  }

  class UsuarioTipo {
    <<enum>>
    CLIENTE
    ASESOR
  }
  class PerfilTier {
    <<enum>>
    PLATINUM
    GOLD
    CLASICO
    NUEVO
  }
  class NivelExperiencia {
    <<enum>>
    JUNIOR
    SENIOR
  }
  class Canal {
    <<enum>>
    WHATSAPP
    WEB_CLIENTE
    WEB_ASESOR
  }
  class Rol {
    <<enum>>
    USER
    ASSISTANT
    SYSTEM
  }
  class NivelRiesgo {
    <<enum>>
    BAJO
    MEDIO
    ALTO
  }
  class EstadoAccion {
    <<enum>>
    PROPUESTA
    CONFIRMADA
    EJECUTADA
    DESHECHA
    CANCELADA
  }

  Usuario "1" --o "*" Producto : posee
  Usuario "1" --o "*" Conversacion : tiene
  Conversacion "1" --o "*" Mensaje : contiene
  Conversacion "1" --o "*" Accion : registra
  Usuario "1" --o "*" Accion : autoriza
  DocumentoConocimiento "1" --o "*" Chunk : se chunkea en

  AuditLog ..> Conversacion : referencia
  AuditLog ..> Usuario : referencia
  AuditLog "1" --> "1" AuditLog : encadena (hash_anterior)

  Usuario ..> UsuarioTipo
  Usuario ..> PerfilTier
  Usuario ..> NivelExperiencia
  Conversacion ..> Canal
  Mensaje ..> Rol
  Accion ..> NivelRiesgo
  Accion ..> EstadoAccion
```

**Invariantes clave**:

- `Usuario.perfil_tier` solo aplica si `tipo = CLIENTE`; `nivel_experiencia` solo si `tipo = ASESOR`.
- `AuditLog.hash_actual = SHA256(canonical(payload) || hash_anterior)`.
- La cadena hash se valida con `audit.hash_chain.verify_chain()` (endpoint `/api/v1/audit/integridad`).
- Borrar un `Usuario` (derecho al olvido) elimina sus `Conversacion`, `Producto`, `Accion` por cascade, pero **anonimiza** los `AuditLog` en lugar de eliminarlos (regulación financiera prevalece).

---

## 4. Diagrama de clases — orquestación y RAG

Modelos en memoria del runtime conversacional (no persistidos en BD).

```mermaid
classDiagram
  direction TB

  class Orquestador {
    -LLMProvider llm
    +async responder(query, perfil, canal) OrchestratorResult
    -_clasificar_agentes(query_norm) tuple
    -_build_prompt(query, chunks, perfil) tuple
    -_build_citas(chunks) list~Cita~
    -_ajustar_por_perfil(respuesta, perfil) tuple
    -_detectar_accion(query_norm, respuesta, agentes) dict
    -_generar_variantes_asesor(respuesta, query) RespuestaAsesorVariantes
  }

  class AgentSpec {
    +str nombre
    +str descripcion
    +list~str~ documentos_preferidos
    +list~str~ tools
    +str prompt_sistema
    +list~str~ keywords
  }

  class OrchestratorResult {
    +str respuesta
    +list~Cita~ citas
    +str agente_principal
    +list~str~ agentes_activados
    +float confianza
    +list~RetrievedChunk~ chunks_recuperados
    +str razonamiento
    +LLMResponse llm
    +dict verificacion_numerica
    +list~str~ advertencias
    +dict perfil_aplicado
    +dict accion_sugerida
    +RespuestaAsesorVariantes variantes_asesor
    +int nivel_degradacion
    +int latencia_ms
    +bool out_of_scope
    +bool injection_detectada
  }

  class HybridRetriever {
    -list~KnowledgeChunk~ chunks
    -list~list~str~~ _tokens
    -list~Counter~ _tf
    -Counter _df
    -float _avgdl
    -int _N
    -dict _idf
    +build() void
    +retrieve(query, top_k, agente_objetivo) tuple
    -_bm25(q_tokens, idx) float
    -_cosine_tfidf(q_tokens, idx) float
    -_rrf(ranks, k) list
  }

  class KnowledgeChunk {
    +str id
    +str documento
    +str documento_nombre_amigable
    +int pagina
    +str seccion
    +str contenido
    +str tipo
    +str agente_objetivo
  }

  class RetrievedChunk {
    +KnowledgeChunk chunk
    +float score
    +float score_vector
    +float score_bm25
    +int rank_final
  }

  class LLMProvider {
    <<interface>>
    +str name
    +async generate(system_prompt, user_prompt, max_tokens) LLMResponse
  }

  class GeminiProvider {
    -_model GenerativeModel
    +async generate(...) LLMResponse
  }

  class TemplateProvider {
    +async generate(...) LLMResponse
  }

  class LLMResponse {
    +str text
    +str model
    +str version
    +float cost_usd
    +int tokens_in
    +int tokens_out
    +bool is_fallback
  }

  class ClasificacionRiesgo {
    +str nivel
    +bool requiere_2fa
    +bool requiere_supervisor
    +str razon
  }

  class Cita {
    +str documento
    +int pagina
    +str seccion
    +str fragmento
    +float score
  }

  Orquestador ..> AgentSpec
  Orquestador --> LLMProvider : usa
  Orquestador --> HybridRetriever : usa
  Orquestador ..> OrchestratorResult : produce
  HybridRetriever --> KnowledgeChunk : indexa
  HybridRetriever ..> RetrievedChunk : produce
  OrchestratorResult --> RetrievedChunk
  OrchestratorResult --> LLMResponse
  OrchestratorResult --> Cita

  LLMProvider <|.. GeminiProvider
  LLMProvider <|.. TemplateProvider
  GeminiProvider ..> LLMResponse
  TemplateProvider ..> LLMResponse

  Orquestador ..> ClasificacionRiesgo : delega en trust.risk

  note for LLMProvider "Protocolo de Python (Protocol)<br/>get_provider() devuelve Gemini si<br/>hay GOOGLE_API_KEY, sino Template"
  note for HybridRetriever "Instancia global 'retriever'<br/>construida al startup en lifespan"
```

---

## 5. Diagrama de secuencia — chat con RAG multi-agente

Flujo de una pregunta de cliente que **no** implica acción ejecutable. Camino feliz, sin verificación numérica fallida.

```mermaid
sequenceDiagram
  autonumber
  actor Cliente
  participant FE as Web Cliente<br/>(static/app.js)
  participant API as FastAPI<br/>(api/chat.py)
  participant ORQ as Orquestador
  participant SAFE as prompt_safety
  participant CAR as Caribbean<br/>Spanish
  participant SPEC as specialists.AGENTS
  participant RET as HybridRetriever
  participant LLM as LLMProvider
  participant NUM as NumericVerifier
  participant DB as SQLAlchemy<br/>(SQLite)
  participant AUD as audit.hash_chain

  Cliente->>FE: Escribe "¿qué tasa tiene SuperCDT 360 días?"
  FE->>API: POST /api/v1/chat<br/>{usuario_id, mensaje, canal}
  API->>DB: SELECT Usuario + Producto (selectinload)
  DB-->>API: Usuario(Marta, PLATINUM)
  API->>DB: INSERT Conversacion (si no existe)
  API->>DB: INSERT Mensaje(rol=USER)
  API->>ORQ: responder(query, perfil, canal)

  ORQ->>SAFE: sanitize_input + is_prompt_injection
  SAFE-->>ORQ: ok (no injection)
  ORQ->>CAR: detect_intent_bancaria + normalize_caribbean
  CAR-->>ORQ: query_norm "qué tasa tiene supercdt 360 dias"

  ORQ->>SPEC: _clasificar_agentes(query_norm)
  Note over SPEC: scoring por keywords:<br/>{portafolio: 3}
  SPEC-->>ORQ: [AGENTS["portafolio"]], scores

  ORQ->>RET: retrieve(query, top_k=6,<br/>agente_objetivo="portafolio")
  Note over RET: 1) expand_query → variants<br/>2) TF-IDF cosine top-20<br/>3) BM25 top-20<br/>4) Boost por agente<br/>5) RRF fusion<br/>6) Threshold check
  RET-->>ORQ: 6 RetrievedChunk + meta

  ORQ->>ORQ: _build_prompt(query, chunks, perfil)
  ORQ->>LLM: generate(system_prompt, user_prompt)
  Note over LLM: si GOOGLE_API_KEY → Gemini<br/>sino → TemplateProvider
  LLM-->>ORQ: LLMResponse(text, model, cost, ...)

  ORQ->>NUM: verify_figures(respuesta, contexto)
  Note over NUM: regex %, COP, días, cuotas<br/>cada cifra debe existir<br/>textualmente en chunks
  NUM-->>ORQ: ok=true, 5/5 verificadas

  ORQ->>ORQ: _ajustar_por_perfil(respuesta, "PLATINUM")
  Note over ORQ: Si PLATINUM, agrega sala VIP + concierge
  ORQ->>ORQ: _detectar_accion(query_norm, ...)
  Note over ORQ: no hay intent de acción

  ORQ-->>API: OrchestratorResult

  API->>DB: INSERT Mensaje(rol=ASSISTANT, citas, agente, confianza)
  API->>AUD: write_audit(accion="CHAT_RESPONDIDO", payload)
  AUD->>DB: SELECT último AuditLog
  AUD->>AUD: hash_actual = SHA256(payload + hash_anterior)
  AUD->>DB: INSERT AuditLog
  API->>DB: COMMIT (vía deps.db_session)
  API-->>FE: ChatResponse(respuesta, citas, confianza, ...)

  FE->>FE: renderiza burbuja + citas + panel diagnóstico
  FE-->>Cliente: Muestra respuesta + 📎 fuentes + 🎯 score
```

---

## 6. Diagrama de secuencia — chat + Trust Layer end-to-end

Flujo cuando la query implica **una acción ejecutable**: "perdí mi tarjeta", "genérame el extracto", etc.

```mermaid
sequenceDiagram
  autonumber
  actor Cliente
  participant FE as Web Cliente
  participant CHAT as api/chat.py
  participant ORQ as Orquestador
  participant TRUST as trust/risk.py
  participant ACT as api/actions.py
  participant TOOL as tools/<registry>
  participant DB as DB
  participant AUD as hash_chain

  Cliente->>FE: "perdí mi tarjeta"
  FE->>CHAT: POST /api/v1/chat

  CHAT->>ORQ: responder(...)
  ORQ->>ORQ: pipeline RAG completo (ver §5)
  ORQ->>ORQ: _detectar_accion → match "bloqueo_tarjeta"
  ORQ-->>CHAT: OrchestratorResult.accion_sugerida = {tool:"bloqueo_tarjeta"}

  CHAT->>TRUST: clasificar("bloqueo_tarjeta") → ClasificacionRiesgo
  TRUST-->>CHAT: nivel=MEDIO, 2fa=false, supervisor=false
  CHAT->>TRUST: generar_preview("bloqueo_tarjeta", {}, perfil)
  TRUST-->>CHAT: "🔒 Voy a bloquear tu tarjeta principal..."

  CHAT->>DB: INSERT Accion(estado=PROPUESTA, preview, nivel_riesgo)
  CHAT->>AUD: write_audit("CHAT_RESPONDIDO", payload con accion_sugerida)
  CHAT-->>FE: ChatResponse + AccionPropuesta(id, preview, riesgo)

  FE->>FE: Renderiza chip "Acción propuesta · MEDIO"<br/>+ botones [Confirmar][Cancelar]

  alt Cliente confirma
    Cliente->>FE: Click "Confirmar"
    FE->>FE: Abre TrustModal (OTP si ALTO, supervisor si asesor)
    Cliente->>FE: Click "Confirmar" en modal

    FE->>ACT: POST /acciones/{id}/confirmar<br/>{confirmado:true, otp?, supervisor_aprueba?}

    ACT->>DB: SELECT Accion WHERE id
    DB-->>ACT: Accion(estado=PROPUESTA)
    ACT->>ACT: valida estado == PROPUESTA

    alt nivel_riesgo == ALTO
      ACT->>ACT: valida OTP == "123456" (demo)
      ACT->>ACT: valida supervisor_aprueba si tipo==ASESOR
    end

    ACT->>ACT: estado = CONFIRMADA
    ACT->>TOOL: REGISTRY[tipo](parametros, perfil)
    Note over TOOL: bloquear_tarjeta:<br/>genera ticket BLQ-XXXX<br/>devuelve mensaje + fecha
    TOOL-->>ACT: dict(resultado)

    ACT->>DB: UPDATE Accion SET estado=EJECUTADA, executed_at=now, resultado
    ACT->>AUD: write_audit("ACCION_EJECUTADA", payload completo)
    ACT-->>FE: {estado:EJECUTADA, resultado, puede_deshacer_hasta:+5min}

    FE-->>Cliente: Muestra confirmación + botón "↩ deshacer"

    opt Cliente deshace dentro de 5 min
      Cliente->>FE: Click "deshacer"
      FE->>ACT: POST /acciones/undo
      ACT->>DB: SELECT Accion + valida ventana 300s
      ACT->>DB: UPDATE estado=DESHECHA, undone_at=now
      ACT->>AUD: write_audit("ACCION_DESHECHA")
      ACT-->>FE: {estado:DESHECHA}
    end
  else Cliente cancela
    Cliente->>FE: Click "Cancelar"
    FE->>ACT: POST /acciones/{id}/confirmar {confirmado:false}
    ACT->>DB: UPDATE Accion SET estado=CANCELADA
    ACT->>AUD: write_audit("ACCION_CANCELADA")
    ACT-->>FE: {estado:CANCELADA}
  end
```

---

## 7. Diagrama de estados — ciclo de vida de una Accion

Cubre **RF-16 a RF-21** del documento. Implementado en `app/models.py::EstadoAccion` + `app/api/actions.py`.

```mermaid
stateDiagram-v2
  [*] --> PROPUESTA : Orquestador detecta intent<br/>(detectar_accion)<br/>+ Trust.clasificar()<br/>+ Trust.generar_preview()

  PROPUESTA --> CANCELADA : POST /confirmar<br/>{confirmado:false}
  PROPUESTA --> CONFIRMADA : POST /confirmar<br/>{confirmado:true}<br/>+ valida OTP si ALTO<br/>+ valida supervisor si asesor+ALTO

  CONFIRMADA --> EJECUTADA : tools.REGISTRY[tipo]()<br/>devuelve dict resultado<br/>executed_at = now()

  EJECUTADA --> DESHECHA : POST /acciones/undo<br/>dentro de ventana 300s<br/>undone_at = now()

  EJECUTADA --> [*] : tras ventana de 5 min<br/>(estado final)
  DESHECHA --> [*]
  CANCELADA --> [*]

  note left of PROPUESTA
    Cada transición:
    - AuditLog con hash chain
    - Mensaje en Conversacion
    - SLA latencia: <8s P99
  end note

  note right of EJECUTADA
    Tools mock devuelven:
    - extracto: PDF ReportLab
    - paz_y_salvo: PDF ReportLab
    - bloqueo_tarjeta: ticket BLQ-X
    - debito_automatico: RDA-X
    - simulador_cdt: tasas exactas PDF
  end note
```

**Reglas de transición (validadas en `api/actions.py`)**:

| Desde | A | Condición |
|---|---|---|
| `PROPUESTA` | `CANCELADA` | `confirmado=false` |
| `PROPUESTA` | `CONFIRMADA` → `EJECUTADA` | `confirmado=true` + (OTP válido si ALTO) + (supervisor si asesor+ALTO) |
| `EJECUTADA` | `DESHECHA` | `usuario_id` coincide + `now() - executed_at ≤ 300s` |
| Cualquier otro | Error 409 | El estado bloquea transiciones inválidas |

---

## 8. Diagrama de actividad — pipeline RAG completo

Vista interna del pipeline cuando el orquestador procesa una query. Corresponde a la **sección 11** del documento de requerimientos.

```mermaid
flowchart TB
  START(["Query del usuario<br/>+ perfil + canal"]) --> SAN["sanitize_input()<br/>recorta + limpia ctrl-chars"]
  SAN --> INJ{"is_prompt_injection?"}
  INJ -- "Sí" --> SAFE["respuesta segura:<br/>'detecté intento de modificar<br/>mis instrucciones'"]
  SAFE --> OUT_INJ([Return injection_detectada=true])

  INJ -- "No" --> BANC{"detect_intent_bancaria?"}
  BANC -- "No" --> OOS["respuesta de router:<br/>'soy SAGA, especializado en...'"]
  OOS --> OUT_OOS([Return out_of_scope=true])

  BANC -- "Sí" --> NORM["normalize_caribbean()<br/>'manito' → 'amigo'<br/>'fiao' → 'credito'"]
  NORM --> CLF["_clasificar_agentes()<br/>scoring por keywords<br/>activa 1-3 agentes"]

  CLF --> EXP["expand_query()<br/>genera variantes<br/>+ sinónimos bancarios"]
  EXP --> COS["TF-IDF cosine<br/>top-20 chunks"]
  EXP --> BM["BM25<br/>top-20 chunks"]
  EXP --> GRAPH["Knowledge graph boost<br/>chunks del agente_objetivo"]

  COS --> RRF["RRF Fusion<br/>(1 / (60 + rank))"]
  BM --> RRF
  GRAPH --> RRF

  RRF --> THR{"max_score ≥<br/>rag_min_score?"}
  THR -- "No" --> EMPTY["respuesta:<br/>'no encontré información<br/>oficial, ¿te conecto<br/>con un asesor?'"]
  EMPTY --> OUT_EMPTY([Return confianza=0])

  THR -- "Sí" --> PROMPT["_build_prompt()<br/>SYSTEM + 5 reglas<br/>+ CONTEXTO chunks<br/>+ PERFIL usuario<br/>+ PREGUNTA"]
  PROMPT --> LLM["LLMProvider.generate()<br/>Gemini o Template"]
  LLM --> VERIF["verify_figures()<br/>extrae %, COP, días, cuotas<br/>busca textual en chunks"]

  VERIF --> OKVER{"todas las cifras<br/>verificadas?"}
  OKVER -- "No" --> BLOCK["respuesta bloqueada:<br/>'detecté cifras que no<br/>puedo verificar, te<br/>conecto con asesor'"]
  BLOCK --> OUT_BLOCK([Return confianza=0.2])

  OKVER -- "Sí" --> PERF["_ajustar_por_perfil()<br/>si PLATINUM → sala VIP<br/>si JUNIOR → advertencias"]
  PERF --> ACT["_detectar_accion()<br/>intent matching"]
  ACT --> ASE{"canal == WEB_ASESOR?"}
  ASE -- "Sí" --> VAR["_generar_variantes_asesor()<br/>empática / ejecutiva / detallada"]
  ASE -- "No" --> SKIP[ ]
  VAR --> CONF
  SKIP --> CONF["calcula confianza:<br/>min(0.99, 0.3 + 0.5·score + 0.1·verif)"]
  CONF --> OUT([Return OrchestratorResult])

  classDef ok fill:#d1fae5,stroke:#065f46,color:#065f46
  classDef bad fill:#fee2e2,stroke:#991b1b,color:#991b1b
  classDef proc fill:#dbeafe,stroke:#1e40af,color:#1e40af
  classDef dec fill:#fef3c7,stroke:#92400e,color:#92400e

  class SAFE,OOS,EMPTY,BLOCK bad
  class OUT_INJ,OUT_OOS,OUT_EMPTY,OUT_BLOCK,OUT ok
  class SAN,NORM,EXP,COS,BM,GRAPH,RRF,PROMPT,LLM,VERIF,PERF,ACT,VAR,CONF,CLF proc
  class INJ,BANC,THR,OKVER,ASE dec
```

---

## Apéndice — convenciones de los diagramas

| Símbolo | Significado |
|---|---|
| `--o` | Composición (relación fuerte, parent-child con cascade delete) |
| `..>` | Dependencia (uso sin posesión) |
| `<\|..` | Implementación de protocolo (en clases) |
| `🔌 / 🛡️ / 🧠 / 📚 / ⚖️ / ⚙️ / 🔐 / 💾` | Capa arquitectural |
| `[(...)]` | Almacenamiento (BD, archivos) |
| Cajas redondeadas | Estados terminales/inicial |
| Diamantes | Decisiones / condicionales |

---

## Cómo regenerar / editar

- Todos los diagramas son **Mermaid 10+**. Se editan en línea (en este mismo archivo `UML.md`).
- Para preview rápido: abrir en VS Code con extensión "Markdown Preview Mermaid Support" o en GitHub directamente.
- Para exportar a PNG/SVG sin GitHub: `npx -y @mermaid-js/mermaid-cli -i UML.md -o uml.pdf`.

**Última actualización**: refleja el estado del código a la fecha de generación del documento. Si se modifican modelos o se añaden módulos, actualizar este archivo en el mismo commit.
