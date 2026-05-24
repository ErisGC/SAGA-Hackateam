/* SAGA — Cockpit Web Asesor.
 * El asesor pega el mensaje del cliente, SAGA devuelve respuesta + 3 variantes + advertencias.
 */

const API = "/api/v1";

const state = {
  asesores: [],
  // Prefer sesión global si está y es un asesor; sino local antiguo; sino default
  asesorId: (function () {
    if (window.SagaSession) {
      const u = window.SagaSession.getActiveUser();
      if (u && u.tipo === "ASESOR") return u.id;
    }
    return localStorage.getItem("saga_asesor_id") || "demo-andrea-junior";
  })(),
  ultimaAccion: null,
};

window.addEventListener("saga:session-changed", (ev) => {
  if (ev.detail && ev.detail.newUser && ev.detail.newUser.tipo === "ASESOR"
      && ev.detail.newUserId !== state.asesorId) {
    state.asesorId = ev.detail.newUserId;
    location.reload();
  }
});

const $ = (s) => document.querySelector(s);
const escape = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function loadAsesores() {
  const res = await fetch(`${API}/users`);
  const all = await res.json();
  state.asesores = all.filter((u) => u.tipo === "ASESOR");
  const sel = $("#asesorSelect");
  sel.innerHTML = state.asesores
    .map(
      (a) =>
        `<option value="${a.id}" ${a.id === state.asesorId ? "selected" : ""}>
          ${escape(a.nombre)} · ${a.nivel_experiencia}
        </option>`
    )
    .join("");
  sel.onchange = () => {
    state.asesorId = sel.value;
    localStorage.setItem("saga_asesor_id", sel.value);
    if (window.SagaSession) window.SagaSession.setActive(sel.value);
    actualizarMeta();
  };
  actualizarMeta();
}

function actualizarMeta() {
  const a = state.asesores.find((x) => x.id === state.asesorId);
  if (!a) return;
  $("#asesorMeta").textContent = `${a.nombre} · ${a.ciudad} · Nivel ${a.nivel_experiencia}`;
}

function renderCitas(citas) {
  if (!citas?.length) return "";
  return citas
    .map(
      (c) =>
        `<div class="citation">📎 <b>${escape(c.documento)}</b> · §${escape(c.seccion || "")} · pág. ${c.pagina} · score ${c.score}</div>`
    )
    .join("");
}

function copy(text, btn) {
  navigator.clipboard.writeText(text).then(() => {
    const original = btn.textContent;
    btn.textContent = "✓ Copiado";
    setTimeout(() => (btn.textContent = original), 1500);
  });
}

function renderVariantes(v) {
  const cont = $("#variantes");
  cont.innerHTML = "";
  if (!v) {
    cont.innerHTML = '<div class="col-span-3 text-xs text-slate-500">No hay variantes para esta consulta.</div>';
    return;
  }
  [
    ["Empática", v.empatica],
    ["Ejecutiva", v.ejecutiva],
    ["Detallada", v.detallada],
  ].forEach(([label, txt]) => {
    const div = document.createElement("div");
    div.className = "variant-card";
    div.innerHTML = `
      <div class="flex items-center justify-between">
        <div class="vlabel">${label}</div>
        <button class="text-[10px] text-indigo-700 underline copy-btn">copiar</button>
      </div>
      <div class="content text-slate-800 whitespace-pre-wrap">${escape(txt)}</div>
    `;
    div.querySelector(".copy-btn").addEventListener("click", (e) => copy(txt, e.target));
    cont.appendChild(div);
  });
}

function renderDiag(r) {
  $("#diag").innerHTML = `
    <div><b>Agente principal:</b> ${escape(r.agente_usado)} · activados: ${r.agentes_activados.join(", ")}</div>
    <div><b>Razonamiento:</b> ${escape(r.razonamiento_orquestador || "")}</div>
    <div><b>Modelo:</b> ${escape(r.modelo_usado)} · <b>Latencia:</b> ${r.latencia_ms} ms · <b>Confianza:</b> ${r.confianza}</div>
    <div><b>Verificación numérica:</b> ${r.verificacion_numerica.verificadas}/${r.verificacion_numerica.figures_total}</div>
  `;
  $("#degBadge").textContent = `Nivel ${r.nivel_degradacion}`;
  $("#degBadge").className =
    "text-[10px] px-2 py-0.5 rounded-full " +
    (r.nivel_degradacion === 1 ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800");
}

// ---------------------------------------------------------------------------
// Generador de 3 variantes a partir de la respuesta del Brain entrenado.
// El Brain devuelve UNA respuesta optimizada; aquí la presentamos en 3 tonos
// diferentes para que el asesor elija la que mejor calce con su cliente.
// ---------------------------------------------------------------------------
function generarVariantes(brainOut, mensajeCliente) {
  const c = brainOut.clasificacion;
  const respuesta = brainOut.respuesta_final || c.respuesta_optima || "";

  // Empática: agrega frase de validación emocional al inicio
  let openerEmp = "Entiendo, ";
  if (c.sentimiento === "frustracion" || c.sentimiento === "enojo") {
    openerEmp = "Lamento mucho lo que estás viviendo. ";
  } else if (c.sentimiento === "ansiedad") {
    openerEmp = "Tranquilo, vamos a resolverlo paso a paso. ";
  } else if (c.sentimiento === "gratitud") {
    openerEmp = "¡Con gusto! ";
  }
  const empatica = openerEmp + respuesta;

  // Ejecutiva: extrae la primera frase + acción concreta + cierre breve
  const primeraOracion = respuesta.split(/(?<=[.!?])\s/)[0] || respuesta.slice(0, 180);
  const accion = brainOut.accion_sugerida?.tool
    ? `\nAcción: ${brainOut.accion_sugerida.tool.replace(/_/g," ")}.`
    : "";
  const ejecutiva = primeraOracion + accion + "\n¿Confirmas?";

  // Detallada: respuesta + citas explícitas + cierre con próximos pasos
  let detallada = respuesta;
  if (brainOut.citas?.length) {
    detallada += "\n\nFuentes oficiales:";
    brainOut.citas.slice(0, 2).forEach(ct => {
      detallada += `\n• ${ct.documento || ""} — ${ct.seccion || ""}`;
    });
  }
  if (c.urgencia === "alta") {
    detallada += "\n\n⏰ Caso de urgencia alta — te confirmo seguimiento en menos de 1 hora.";
  } else {
    detallada += "\n\nQuedo atento si necesitas algo más.";
  }

  return { empatica, ejecutiva, detallada };
}

function generarAdvertencias(brainOut) {
  const adv = [];
  const c = brainOut.clasificacion;
  if (c.urgencia === "alta") {
    adv.push(`Urgencia ALTA detectada · prioriza este caso (intent: ${c.intencion}).`);
  }
  if (c.sentimiento === "frustracion" || c.sentimiento === "enojo") {
    adv.push(`Cliente con sentimiento de ${c.sentimiento} · usa la variante empática y evita lenguaje impersonal.`);
  }
  if (brainOut.requiere_escalado_humano) {
    adv.push(`Brain marcó este caso para escalado humano · el sistema ya lo agregó a la bandeja de pendientes.`);
  }
  if (c.confidence < 0.7) {
    adv.push(`Confianza del Brain baja (${(c.confidence*100).toFixed(0)}%) · verifica manualmente antes de actuar.`);
  }
  if (brainOut.accion_sugerida?.tool === "bloqueo_tarjeta") {
    adv.push(`Acción crítica detectada: bloqueo de tarjeta. Verifica identidad del cliente antes de confirmar.`);
  }
  return adv;
}

async function consultar(msg) {
  $("#sagaAnswer").textContent = "Consultando al Brain entrenado…";
  $("#sagaCitas").innerHTML = "";
  $("#sagaWarn").innerHTML = "";
  $("#variantes").innerHTML = "";
  $("#accionPanel").classList.add("hidden");

  // Llamamos al endpoint que usa el modelo entrenado (hf-lora)
  const res = await fetch(`${API}/agent/respond`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mensaje: msg,
      canal: "WEB",          // canal genérico — no persiste como conversación del asesor
      historial: [],
      forzar_modelo: "auto",
    }),
  });
  if (!res.ok) {
    $("#sagaAnswer").textContent = "Error: " + (await res.text());
    return;
  }
  const data = await res.json();
  const c = data.clasificacion;

  // Respuesta principal con badge del modelo + clasificación
  const colorFuente = c.source === "hf-lora" ? "bg-emerald-600" : (c.source === "gemini-fewshot" ? "bg-blue-600" : "bg-slate-500");
  const urgColor = c.urgencia === "alta" ? "text-red-600" : (c.urgencia === "media" ? "text-amber-600" : "text-slate-500");

  $("#sagaAnswer").innerHTML = `
    <div class="flex flex-wrap gap-1 items-center mb-2 text-[10px]">
      <span class="${colorFuente} text-white px-1.5 py-0.5 rounded font-mono">${escape(c.source)}</span>
      <span class="bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded">${escape(c.categoria)}/${escape(c.intencion)}</span>
      <span class="text-slate-600">· ${escape(c.sentimiento)}</span>
      <span class="${urgColor} font-semibold">· urgencia ${escape(c.urgencia)}</span>
      <span class="text-slate-500">· confianza ${(c.confidence*100).toFixed(0)}%</span>
      ${data.requiere_escalado_humano ? '<span class="bg-orange-100 text-orange-800 px-1.5 py-0.5 rounded font-semibold">👤 escalado a humano</span>' : ''}
    </div>
    <div class="text-sm leading-relaxed text-slate-800 whitespace-pre-wrap">${escape(data.respuesta_final).replace(/\n/g, "<br>")}</div>
  `;
  $("#sagaCitas").innerHTML = renderCitas(data.citas);

  // Advertencias generadas a partir de la clasificación del Brain
  const advs = generarAdvertencias(data);
  if (advs.length) {
    $("#sagaWarn").innerHTML =
      `<div class="bg-amber-50 border border-amber-200 rounded-lg p-2 text-[11px] text-amber-900">
         ⚠ <b>Advertencias para el asesor:</b><br>${advs.map(a => "• " + escape(a)).join("<br>")}
       </div>`;
  }

  // Las 3 variantes derivadas del Brain
  const variantes = generarVariantes(data, msg);
  renderVariantes(variantes);

  // Diagnóstico adaptado al formato del Brain
  $("#diag").innerHTML = `
    <div><b>Modelo:</b> ${escape(data.modelo_usado)} · <b>Latencia:</b> ${data.latencia_ms} ms · <b>Confianza:</b> ${(c.confidence*100).toFixed(0)}%</div>
    <div><b>Clasificación:</b> ${escape(c.categoria)} → ${escape(c.intencion)}</div>
    <div><b>Sentimiento:</b> ${escape(c.sentimiento)} · <b>Urgencia:</b> ${escape(c.urgencia)}</div>
    ${c.geo_keywords?.length ? `<div><b>Keywords sugeridas:</b> ${c.geo_keywords.map(escape).join(", ")}</div>` : ''}
    ${data.requiere_escalado_humano ? '<div class="text-orange-700 font-semibold">↪ Caso marcado para escalado humano</div>' : ''}
    ${data.accion_sugerida ? `<div class="text-cyan-700"><b>Acción sugerida (Trust Layer):</b> ${escape(data.accion_sugerida.tool)}</div>` : ''}
  `;
  $("#degBadge").textContent = c.source === "hf-lora" ? "Brain entrenado" : (c.source === "rules" ? "Reglas" : c.source);
  $("#degBadge").className =
    "text-[10px] px-2 py-0.5 rounded-full " +
    (c.source === "hf-lora" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800");

  // Refrescar bandeja: si el Brain auto-escaló, ya debe aparecer el caso
  if (data.requiere_escalado_humano) {
    setTimeout(cargarBandeja, 800);
  }
}

$("#btnAsk").onclick = () => {
  const msg = $("#clienteMsg").value.trim();
  if (!msg) return;
  consultar(msg);
};

document.querySelectorAll(".quickA").forEach((b) => {
  b.addEventListener("click", () => {
    $("#clienteMsg").value = b.textContent;
    consultar(b.textContent);
  });
});

$("#accConfirmar").onclick = async () => {
  if (!state.ultimaAccion) return;
  const otp = state.ultimaAccion.requiere_2fa ? "123456" : null;
  const supervisor = state.ultimaAccion.requiere_supervisor ? true : null;
  const res = await fetch(`${API}/acciones/${state.ultimaAccion.id}/confirmar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      accion_id: state.ultimaAccion.id,
      usuario_id: state.asesorId,
      confirmado: true,
      otp,
      supervisor_aprueba: supervisor,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    $("#sagaWarn").innerHTML += `<div class="bubble-system">⚠ ${escape(data.detail || "Error confirmando")}</div>`;
    return;
  }
  const r = data.resultado || {};
  $("#accionPanel").innerHTML = `
    <div class="text-emerald-800 font-semibold">✅ Acción ejecutada</div>
    <pre class="text-[11px] bg-white p-2 rounded mt-2 overflow-x-auto border border-slate-200">${escape(JSON.stringify(r, null, 2))}</pre>
    ${r.url_descarga ? `<a class="text-indigo-700 underline text-xs" href="${r.url_descarga}" target="_blank">📥 Descargar ${escape(r.archivo)}</a>` : ""}
  `;
};

$("#accCancelar").onclick = async () => {
  if (!state.ultimaAccion) return;
  await fetch(`${API}/acciones/${state.ultimaAccion.id}/confirmar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      accion_id: state.ultimaAccion.id,
      usuario_id: state.asesorId,
      confirmado: false,
    }),
  });
  $("#accionPanel").classList.add("hidden");
};

// ============================================================================
// BANDEJA · casos escalados de clientes
// ============================================================================

state.casoActivo = null;       // { id, ... } conversación seleccionada
let inboxPoll = null;

async function cargarBandeja() {
  try {
    // Pendientes + en atención (para mostrar también los míos en curso)
    const [pend, mios] = await Promise.all([
      fetch(`${API}/chat/escaladas?estado=PENDIENTE`).then(r => r.ok ? r.json() : []),
      fetch(`${API}/chat/escaladas?estado=EN_ATENCION&asesor_id=${encodeURIComponent(state.asesorId)}`).then(r => r.ok ? r.json() : []),
    ]);
    const items = [...mios, ...pend];
    const counter = $("#inboxCount");
    if (counter) counter.textContent = items.length;
    const listEl = $("#inboxList");
    if (!listEl) return;
    if (!items.length) {
      listEl.innerHTML = `<div class="p-4 text-xs text-slate-500">No hay casos pendientes.</div>`;
      return;
    }
    listEl.innerHTML = items.map(c => {
      const esMio = c.estado_asesor === "EN_ATENCION" && c.asesor_asignado === state.asesorId;
      const dotColor = esMio ? "bg-emerald-500" : "bg-rose-500";
      const tag = esMio
        ? `<span class="text-[9px] bg-emerald-100 text-emerald-800 px-1.5 py-0.5 rounded-full font-bold">en atención</span>`
        : `<span class="text-[9px] bg-rose-100 text-rose-800 px-1.5 py-0.5 rounded-full font-bold">pendiente</span>`;
      const tier = c.cliente_tier ? `<span class="text-[9px] bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded">${escape(c.cliente_tier)}</span>` : "";
      const seleccionado = state.casoActivo && state.casoActivo.id === c.id ? "bg-indigo-50 border-l-4 border-indigo-500" : "hover:bg-slate-50";
      return `
        <button data-cid="${c.id}" class="inbox-item w-full text-left px-3 py-2 border-b border-slate-100 ${seleccionado}">
          <div class="flex items-center gap-2 text-xs">
            <span class="inline-block w-2 h-2 rounded-full ${dotColor}"></span>
            <span class="font-semibold">${escape(c.cliente_nombre)}</span>
            ${tier} ${tag}
          </div>
          <div class="text-[10px] text-slate-500 mt-0.5 line-clamp-2">${escape(c.resumen?.ultimo_mensaje_cliente || "")}</div>
          <div class="text-[9px] text-slate-400 mt-1">${escape(new Date(c.escalado_en).toLocaleString())}</div>
        </button>`;
    }).join("");
    listEl.querySelectorAll(".inbox-item").forEach(btn => {
      btn.onclick = () => abrirCaso(btn.dataset.cid, items.find(x => x.id === btn.dataset.cid));
    });
  } catch (e) {
    console.warn("[bandeja] error:", e);
  }
}

async function abrirCaso(convId, meta) {
  state.casoActivo = meta || { id: convId };
  $("#casoVacio").classList.add("hidden");
  $("#casoDetalle").classList.remove("hidden");
  $("#casoStatus").textContent = "";

  // Resumen del caso
  const r = meta?.resumen || {};
  $("#casoResumen").innerHTML = `
    <div><b>${escape(r.cliente_nombre || "Cliente")}</b>${r.cliente_tier ? ' · <span class="text-[10px]">' + escape(r.cliente_tier) + '</span>' : ''} · ${r.total_mensajes || 0} mensajes previos</div>
    <div class="mt-1"><b>Última pregunta:</b> ${escape(r.ultimo_mensaje_cliente || "—")}</div>
    <div class="mt-0.5 text-slate-600"><b>Última respuesta SAGA:</b> ${escape((r.ultima_respuesta_saga || "").slice(0, 200))}</div>
  `;

  // Cargar historial completo
  await refrescarChatCaso();

  // Si está PENDIENTE, tomarla automáticamente al abrir
  if (meta && meta.estado_asesor === "PENDIENTE") {
    try {
      await fetch(`${API}/chat/conversaciones/${convId}/tomar`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ asesor_id: state.asesorId }),
      });
      $("#casoStatus").textContent = "✓ Caso tomado por ti";
      await cargarBandeja();
      await refrescarChatCaso();
    } catch (e) { console.warn(e); }
  }
}

async function refrescarChatCaso() {
  if (!state.casoActivo) return;
  try {
    const res = await fetch(`${API}/chat/conversaciones/${state.casoActivo.id}`);
    if (!res.ok) return;
    const data = await res.json();
    const chatEl = $("#casoChat");
    chatEl.innerHTML = "";
    data.mensajes.forEach(m => {
      const esCliente = m.rol === "USER";
      const esSys = m.agente_usado === "sistema_escalamiento";
      const esAsesor = m.agente_usado && m.agente_usado.startsWith("asesor_humano");
      let cls, prefix = "";
      if (esCliente) {
        cls = "bg-slate-100 text-slate-900 rounded-2xl px-3 py-2 max-w-[80%] text-xs";
        prefix = '<div class="text-[9px] text-slate-500 mb-0.5">Cliente</div>';
      } else if (esSys) {
        cls = "bg-amber-50 text-amber-800 rounded-lg px-3 py-1.5 max-w-[90%] text-[11px] italic mx-auto";
      } else if (esAsesor) {
        cls = "bg-emerald-100 text-emerald-900 rounded-2xl px-3 py-2 max-w-[80%] text-xs ml-auto";
        prefix = '<div class="text-[9px] text-emerald-700 font-bold mb-0.5">Tú (asesor humano)</div>';
      } else {
        cls = "bg-sky-50 text-sky-900 rounded-2xl px-3 py-2 max-w-[80%] text-xs ml-auto";
        prefix = '<div class="text-[9px] text-sky-700 mb-0.5">SAGA</div>';
      }
      const wrap = document.createElement("div");
      wrap.className = "flex " + (esCliente ? "justify-start" : esSys ? "justify-center" : "justify-end");
      wrap.innerHTML = `<div class="${cls}">${prefix}${escape(m.contenido).replace(/\n/g, "<br>")}</div>`;
      chatEl.appendChild(wrap);
    });
    chatEl.scrollTop = chatEl.scrollHeight;
  } catch (e) { console.warn(e); }
}

async function enviarRespuestaAsesor() {
  if (!state.casoActivo) return;
  const txt = ($("#casoInput").value || "").trim();
  if (!txt) return;
  const cerrar = $("#casoCerrar").checked;
  $("#casoEnviar").disabled = true;
  try {
    const res = await fetch(`${API}/chat/conversaciones/${state.casoActivo.id}/asesor-reply`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ asesor_id: state.asesorId, mensaje: txt, cerrar_caso: cerrar }),
    });
    const data = await res.json();
    if (!res.ok) {
      $("#casoStatus").textContent = "⚠ " + (data.detail || "Error");
      return;
    }
    $("#casoInput").value = "";
    $("#casoCerrar").checked = false;
    $("#casoStatus").textContent = cerrar ? "✓ Caso cerrado y respuesta enviada." : "✓ Respuesta enviada al cliente.";
    await refrescarChatCaso();
    await cargarBandeja();
    if (cerrar) {
      // Vuelve al estado vacío
      state.casoActivo = null;
      $("#casoDetalle").classList.add("hidden");
      $("#casoVacio").classList.remove("hidden");
    }
  } finally {
    $("#casoEnviar").disabled = false;
  }
}

// Wire-up
document.addEventListener("DOMContentLoaded", () => {
  $("#inboxRefresh")?.addEventListener("click", cargarBandeja);
  $("#casoEnviar")?.addEventListener("click", enviarRespuestaAsesor);
  $("#casoInput")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      enviarRespuestaAsesor();
    }
  });
});

(async () => {
  await loadAsesores();
  await cargarBandeja();
  // Polling cada 5s para mantener la bandeja viva y el chat del caso activo
  inboxPoll = setInterval(async () => {
    await cargarBandeja();
    if (state.casoActivo) await refrescarChatCaso();
  }, 5000);
})();

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/service-worker.js").catch(() => {});
}
