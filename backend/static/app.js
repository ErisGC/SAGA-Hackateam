/* SAGA — lógica del cliente web (chat principal). */

const API = "/api/v1";

const state = {
  personas: [],
  personaId: (window.SagaSession && window.SagaSession.getActiveId())
              || localStorage.getItem("saga_persona_id")
              || "demo-marta-platinum",
  conversacionId: null,
  ultimaAccion: null,
};

// Sincronización con SagaSession global: si cambia el usuario activo en cualquier
// otra pestaña, esta vista lo refleja también.
window.addEventListener("saga:session-changed", (ev) => {
  if (ev.detail && ev.detail.newUserId && ev.detail.newUserId !== state.personaId) {
    state.personaId = ev.detail.newUserId;
    localStorage.setItem("saga_persona_id", state.personaId);
    location.reload();
  }
});

const $ = (sel) => document.querySelector(sel);
const chatEl = $("#chat");
const formEl = $("#chatForm");
const inputEl = $("#input");
const diagPanel = $("#diagPanel");

function escape(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function bubble(role, html, extra = "") {
  const div = document.createElement("div");
  div.className = role === "user" ? "bubble-user" : role === "system" ? "bubble-system" : "bubble-bot";
  div.innerHTML = html + extra;
  const wrap = document.createElement("div");
  wrap.className = "flex";
  if (role === "user") wrap.className += " justify-end";
  else if (role === "system") wrap.className += " justify-center";
  wrap.appendChild(div);
  chatEl.appendChild(wrap);
  chatEl.scrollTop = chatEl.scrollHeight;
  return div;
}

function typingIndicator() {
  const wrap = document.createElement("div");
  wrap.className = "flex";
  wrap.innerHTML = `<div class="bubble-bot"><span class="typing"><span></span><span></span><span></span></span></div>`;
  chatEl.appendChild(wrap);
  chatEl.scrollTop = chatEl.scrollHeight;
  return wrap;
}

function badgeFromTier(tier, tipo, nivel) {
  if (tipo === "ASESOR") return `<span class="badge badge-asesor">Asesor · ${nivel || ""}</span>`;
  if (tier === "PLATINUM") return `<span class="badge badge-platinum">Platinum</span>`;
  if (tier === "GOLD") return `<span class="badge badge-gold">Gold</span>`;
  if (tier === "CLASICO") return `<span class="badge badge-clasico">Clásico</span>`;
  if (tier === "NUEVO") return `<span class="badge badge-nuevo">Nuevo</span>`;
  return "";
}

async function loadPersonas() {
  const res = await fetch(`${API}/users`);
  state.personas = await res.json();
  const sel = $("#personaSelector");
  sel.innerHTML = "";
  state.personas.forEach((p) => {
    const card = document.createElement("button");
    card.className = "persona-card" + (p.id === state.personaId ? " active" : "");
    card.innerHTML = `
      <div class="name">${escape(p.nombre)}</div>
      <div class="meta">${p.tipo === "ASESOR" ? "Asesor" : "Cliente"} · ${escape(p.ciudad || "")}</div>
      ${badgeFromTier(p.perfil_tier, p.tipo, p.nivel_experiencia)}
    `;
    card.onclick = () => {
      state.personaId = p.id;
      localStorage.setItem("saga_persona_id", p.id);
      // Sincronizar con la sesión global (nav + otras pestañas)
      if (window.SagaSession) window.SagaSession.setActive(p.id);
      // Si la nueva persona no es CLIENTE, redirigir a su vista correcta
      if (p.tipo !== "CLIENTE" && window.SagaSession) {
        location.href = window.SagaSession.defaultPathForRole(p.tipo);
        return;
      }
      state.conversacionId = null;
      chatEl.innerHTML = "";
      diagPanel.innerHTML = "";
      loadPersonas();
      welcome();
    };
    sel.appendChild(card);
  });
  const persona = state.personas.find((p) => p.id === state.personaId);
  if (persona) {
    const productosTxt = persona.productos?.length
      ? persona.productos.map((p) => `${p.tipo}:${p.numero_enmascarado}`).join(" · ")
      : "sin productos cargados";
    $("#personaCard").innerHTML = `<b>${escape(persona.nombre)}</b> — ${escape(productosTxt)}`;

    // Enlace al dashboard de marketing — visible sólo para ASESOR/ADMIN
    const esInterno = persona.tipo === "ASESOR" || persona.tipo === "ADMIN";
    const nav1 = document.getElementById("navMarketing");
    const nav2 = document.getElementById("navMarketingM");
    if (nav1) nav1.classList.toggle("hidden", !esInterno);
    if (nav2) nav2.classList.toggle("hidden", !esInterno);
  }
}

function renderCitations(citas) {
  if (!citas?.length) return "";
  return citas
    .map(
      (c) =>
        `<div class="citation">📎 <b>${escape(c.documento)}</b> · §${escape(
          c.seccion || ""
        )} · pág. ${c.pagina} · score ${c.score}</div>`
    )
    .join("");
}

function renderDiagnostico(resp) {
  diagPanel.innerHTML = `
    <div><b>Agente principal:</b> ${escape(resp.agente_usado)}</div>
    <div><b>Agentes activados:</b> ${resp.agentes_activados.join(", ")}</div>
    <div><b>Razonamiento:</b> ${escape(resp.razonamiento_orquestador || "")}</div>
    <div><b>Modelo:</b> ${escape(resp.modelo_usado)} · <b>Latencia:</b> ${resp.latencia_ms} ms · <b>Confianza:</b> ${resp.confianza}</div>
    <div><b>Verificación numérica:</b> ${resp.verificacion_numerica.verificadas}/${resp.verificacion_numerica.figures_total}
      ${resp.verificacion_numerica.bloqueado_por_verificacion ? "<span class='text-rose-700 font-bold'>(BLOQUEADO)</span>" : ""}
    </div>
    <div><b>Citas:</b> ${resp.citas.length}</div>
    <div><b>Nivel de degradación:</b> ${resp.nivel_degradacion}</div>
  `;
  $("#degBadge").textContent = `Nivel ${resp.nivel_degradacion}`;
  $("#degBadge").className =
    "ml-auto text-[10px] px-2 py-0.5 rounded-full " +
    (resp.nivel_degradacion === 1
      ? "bg-emerald-100 text-emerald-800"
      : "bg-amber-100 text-amber-800");
}

function welcome() {
  const p = state.personas.find((x) => x.id === state.personaId);
  if (!p) return;
  const saludo =
    p.tipo === "ASESOR"
      ? `Hola ${p.nombre.split(" ")[0]}, soy SAGA. ¿Sobre qué proceso quieres consultarme?`
      : `Hola ${p.nombre.split(" ")[0]}, soy SAGA, el asesor virtual de Banco Serfinanza. ¿En qué te ayudo?`;
  bubble("assistant", escape(saludo));
}

/** Carga la última conversación persistida (si existe) y la replays en el chat. */
async function cargarHistorial() {
  try {
    const res = await fetch(`${API}/chat/conversaciones/usuario/${state.personaId}/ultima?canal=WEB_CLIENTE`);
    if (!res.ok) return false;
    const data = await res.json();
    const conv = data.conversacion;
    if (!conv || !conv.mensajes?.length) return false;
    state.conversacionId = conv.id;
    state.escalado = !!conv.contexto?.escalado_a_asesor;
    state.estadoAsesor = conv.contexto?.estado_asesor || null;
    chatEl.innerHTML = "";
    conv.mensajes.forEach((m) => {
      const role = m.rol === "USER" ? "user" : (m.agente_usado === "sistema_escalamiento" ? "system" : "assistant");
      const cits = m.citas?.length ? renderCitations(m.citas) : "";
      const esAsesor = m.agente_usado && m.agente_usado.startsWith("asesor_humano");
      const prefix = esAsesor ? '<div class="text-[10px] text-emerald-700 font-bold mb-1">👤 Asesor humano</div>' : "";
      bubble(role, prefix + escape(m.contenido).replace(/\n/g, "<br>"), cits);
    });
    // Banner de estado si está escalado
    if (state.escalado) {
      const txt = state.estadoAsesor === "EN_ATENCION"
        ? "👤 Un asesor humano está atendiendo este caso."
        : state.estadoAsesor === "RESUELTO"
        ? "✓ Caso resuelto por asesor humano. Puedes escribir si necesitas algo más."
        : "⏳ Tu caso está en cola para un asesor humano.";
      bubble("system", txt);
    }
    return true;
  } catch (e) {
    console.warn("[historial] no se pudo cargar:", e);
    return false;
  }
}

/** Marca la conversación actual como escalada a asesor humano. */
async function escalarConversacion() {
  if (!state.conversacionId) {
    bubble("system", "⚠ Primero envía al menos un mensaje para que el asesor tenga contexto.");
    return;
  }
  if (state.escalado) {
    bubble("system", "ℹ Tu caso ya está escalado. Un asesor te responderá por este chat.");
    return;
  }
  try {
    const res = await fetch(`${API}/chat/conversaciones/${state.conversacionId}/escalar`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) {
      bubble("system", "⚠ " + (data.detail || "No se pudo escalar"));
      return;
    }
    state.escalado = true;
    state.estadoAsesor = data.estado_asesor;
    bubble("system", "✓ Tu caso fue escalado a un asesor humano. Te responderá por este chat.");
  } catch (e) {
    bubble("system", "❌ Error de red: " + escape(e.message));
  }
}

let pollHandle = null;
/** Polling suave (cada 4s) cuando el cliente está escalado, para mostrar mensajes del asesor. */
function arrancarPollingAsesor() {
  if (pollHandle) return;
  pollHandle = setInterval(async () => {
    if (!state.escalado || !state.conversacionId) return;
    try {
      const res = await fetch(`${API}/chat/conversaciones/${state.conversacionId}`);
      if (!res.ok) return;
      const data = await res.json();
      // Cuenta mensajes actuales en DOM vs en BD; si hay más en BD, recarga
      const enDom = chatEl.querySelectorAll(".bubble-user, .bubble-bot, .bubble-system").length;
      if (data.mensajes.length > enDom) {
        chatEl.innerHTML = "";
        data.mensajes.forEach((m) => {
          const role = m.rol === "USER" ? "user" : (m.agente_usado === "sistema_escalamiento" ? "system" : "assistant");
          const esAsesor = m.agente_usado && m.agente_usado.startsWith("asesor_humano");
          const prefix = esAsesor ? '<div class="text-[10px] text-emerald-700 font-bold mb-1">👤 Asesor humano</div>' : "";
          const cits = m.citas?.length ? renderCitations(m.citas) : "";
          bubble(role, prefix + escape(m.contenido).replace(/\n/g, "<br>"), cits);
        });
      }
      // Actualizar estado del banner
      const nuevoEstado = data.contexto?.estado_asesor;
      if (nuevoEstado && nuevoEstado !== state.estadoAsesor) {
        state.estadoAsesor = nuevoEstado;
      }
    } catch (e) { /* silencio */ }
  }, 4000);
}

async function enviar(mensaje) {
  bubble("user", escape(mensaje));
  inputEl.value = "";
  const typing = typingIndicator();
  $("#sendBtn").disabled = true;
  try {
    const res = await fetch(`${API}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        usuario_id: state.personaId,
        mensaje,
        canal: "WEB_CLIENTE",
        conversacion_id: state.conversacionId,
      }),
    });
    typing.remove();
    if (!res.ok) {
      bubble("system", `❌ Error ${res.status}: ${escape(await res.text())}`);
      return;
    }
    const data = await res.json();
    state.conversacionId = data.conversacion_id;

    const cits = renderCitations(data.citas);
    bubble("assistant", escape(data.respuesta).replace(/\n/g, "<br>"), cits);

    if (data.advertencias?.length) {
      bubble(
        "system",
        "⚠ <b>Advertencias para asesor:</b><br>" +
          data.advertencias.map((a) => "• " + escape(a)).join("<br>")
      );
    }

    if (data.accion_propuesta) {
      mostrarAccionPropuesta(data.accion_propuesta);
    }

    renderDiagnostico(data);
  } catch (e) {
    typing.remove();
    bubble("system", "❌ Error de red: " + escape(e.message));
  } finally {
    $("#sendBtn").disabled = false;
  }
}

function mostrarAccionPropuesta(accion) {
  state.ultimaAccion = accion;
  const wrap = document.createElement("div");
  wrap.className = "flex";
  wrap.innerHTML = `
    <div class="bubble-action">
      <div class="flex items-center justify-between">
        <div class="text-[10px] uppercase tracking-wide text-slate-500 font-bold">Acción propuesta · Trust Layer</div>
        <span class="text-[10px] px-2 py-0.5 rounded-full risk-${accion.nivel_riesgo.toLowerCase()}">${accion.nivel_riesgo}</span>
      </div>
      <div class="mt-1 text-sm font-semibold">${escape(accion.tipo)}</div>
      <div class="mt-1 text-xs text-slate-700 whitespace-pre-wrap">${escape(accion.preview)}</div>
      <div class="mt-2 flex gap-2">
        <button data-accion="confirmar" class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold">Confirmar</button>
        <button data-accion="cancelar" class="px-3 py-1.5 rounded-lg border border-slate-300 text-xs">Cancelar</button>
      </div>
    </div>
  `;
  chatEl.appendChild(wrap);
  chatEl.scrollTop = chatEl.scrollHeight;

  wrap.querySelector('[data-accion="confirmar"]').onclick = () => abrirTrustModal(accion);
  wrap.querySelector('[data-accion="cancelar"]').onclick = () => confirmarAccion(accion.id, false);
}

function abrirTrustModal(accion) {
  $("#trustTitle").textContent = "Confirmar: " + accion.tipo;
  $("#trustRiskBadge").textContent = "Riesgo " + accion.nivel_riesgo;
  $("#trustRiskBadge").className = "inline-block mt-1 text-[10px] px-2 py-0.5 rounded-full risk-" + accion.nivel_riesgo.toLowerCase();
  $("#trustPreview").textContent = accion.preview;
  $("#otpField").classList.toggle("hidden", !accion.requiere_2fa);
  $("#supervisorField").classList.toggle("hidden", !accion.requiere_supervisor);
  $("#trustModal").classList.remove("hidden");
}

async function confirmarAccion(accionId, confirmado) {
  $("#trustModal").classList.add("hidden");
  const otp = $("#otpInput")?.value || null;
  const supervisor = $("#supervisorChk")?.checked ?? null;
  try {
    const res = await fetch(`${API}/acciones/${accionId}/confirmar`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        accion_id: accionId,
        usuario_id: state.personaId,
        confirmado,
        otp,
        supervisor_aprueba: supervisor,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      bubble("system", "⚠ " + (data.detail || "Error confirmando acción"));
      return;
    }
    if (!confirmado) {
      bubble("system", "✋ Acción cancelada.");
      return;
    }
    const result = data.resultado || {};
    const archivo = result.archivo
      ? `<div class="mt-2"><a class="text-indigo-700 underline text-xs" href="${result.url_descarga}" target="_blank">📥 Descargar ${escape(result.archivo)}</a></div>`
      : "";
    const resumen = result.mensaje_confirmacion
      ? escape(result.mensaje_confirmacion)
      : `<pre class="text-[11px] bg-slate-50 p-2 rounded mt-2 overflow-x-auto">${escape(JSON.stringify(result, null, 2))}</pre>`;
    bubble("assistant", resumen + archivo);
    bubble(
      "system",
      `Puedes deshacer esta acción durante los próximos 5 minutos. <button class="underline text-rose-700" onclick="undoAccion('${accionId}')">deshacer</button>`
    );
  } catch (e) {
    bubble("system", "❌ Error confirmando: " + escape(e.message));
  }
}

window.undoAccion = async (id) => {
  const res = await fetch(`${API}/acciones/undo`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ accion_id: id, usuario_id: state.personaId }),
  });
  const data = await res.json();
  if (res.ok) bubble("system", "↩️ Acción deshecha.");
  else bubble("system", "⚠ " + (data.detail || "No se pudo deshacer"));
};

formEl.addEventListener("submit", (e) => {
  e.preventDefault();
  const txt = inputEl.value.trim();
  if (!txt) return;
  enviar(txt);
});

inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    formEl.requestSubmit();
  }
});

document.querySelectorAll(".quickQ").forEach((b) => {
  b.addEventListener("click", () => enviar(b.textContent));
});

$("#btnReload").onclick = () => location.reload();

$("#trustCancel").onclick = () => {
  if (state.ultimaAccion) confirmarAccion(state.ultimaAccion.id, false);
};
$("#trustConfirm").onclick = () => {
  if (state.ultimaAccion) confirmarAccion(state.ultimaAccion.id, true);
};

// Init
(async () => {
  await loadPersonas();
  // Intentar reanudar la conversación previa; si no hay, mostrar saludo
  const reanudada = await cargarHistorial();
  if (!reanudada) {
    welcome();
  }
  // Botón "Hablar con asesor humano" — se inyecta junto a las quick questions
  const quickRow = document.querySelector(".quickQ")?.parentElement;
  if (quickRow && !document.getElementById("btnEscalar")) {
    const btn = document.createElement("button");
    btn.id = "btnEscalar";
    btn.className = "chip bg-rose-50 text-rose-700 border border-rose-200 font-semibold";
    btn.textContent = "🙋 Hablar con asesor humano";
    btn.onclick = () => escalarConversacion();
    quickRow.appendChild(btn);
  }
  arrancarPollingAsesor();
})();

// PWA
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/service-worker.js").catch(() => {});
}
