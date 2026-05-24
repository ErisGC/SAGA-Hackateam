/* SAGA · Landing pública del banco
 *
 * Captura comportamiento del visitante (sin pedir datos) y construye un
 * perfil vivo. Cuando la intención es alta, ofrece dejar datos para enviar
 * recomendación contextual por WhatsApp.
 */

const API = "/api/v1/funnel";

const state = {
  sessionId: localStorage.getItem("saga_session_id") || null,
  perfilVivo: null,
  chatOpen: false,
  abandonScheduled: null,
};

const $ = (s) => document.querySelector(s);
const escape = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));

// Lee UTM y keyword desde URL o referrer
function leeParametrosEntrada() {
  const params = new URLSearchParams(location.search);
  const ref = document.referrer || "";
  let keyword = params.get("q") || params.get("query") || null;
  if (!keyword && ref.includes("google.com")) keyword = "(detect:google)";
  if (!keyword) keyword = "(directo)";
  return {
    keyword_entrada: keyword,
    referer: ref || null,
    ubicacion: navigator.language || "es-CO",
    dispositivo: /Mobi|Android|iPhone/.test(navigator.userAgent)
      ? (/iPhone|iPad/.test(navigator.userAgent) ? "mobile-ios" : "mobile-android")
      : "desktop",
    user_agent: navigator.userAgent.slice(0, 220),
    utm_source: params.get("utm_source"),
    utm_campaign: params.get("utm_campaign"),
    click_id: params.get("click_id") || params.get("gclid") || params.get("fbclid"),
  };
}

async function api(path, body, method = "POST") {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function crearSesion() {
  const entrada = leeParametrosEntrada();
  $("#kwLabel").textContent = entrada.keyword_entrada;
  $("#utmLabel").textContent = entrada.utm_source || "directo";
  const r = await api("/session", entrada);
  state.sessionId = r.session_id;
  localStorage.setItem("saga_session_id", r.session_id);
  await track("PAGE_VIEW", { pagina: location.pathname });
}

async function track(tipo, extras = {}) {
  if (!state.sessionId) return;
  try {
    const r = await api("/track", {
      session_id: state.sessionId,
      tipo,
      pagina: extras.pagina || location.pathname,
      valor: extras.valor || null,
      metadata: extras.metadata || {},
    });
    state.perfilVivo = r.intent;
    renderPerfilVivo();
    return r;
  } catch (e) {
    console.warn("track error", e);
  }
}

function renderPerfilVivo() {
  const p = state.perfilVivo;
  if (!p) return;
  $("#livePerfil").classList.remove("hidden");
  $("#perfilContent").innerHTML = `
    <div>· interés: <b>${escape(p.interes_principal)}</b></div>
    <div>· segmento: <b>${escape(p.segmento_estimado)}</b></div>
    <div>· producto sugerido: <b>${escape(p.producto_recomendado || "-")}</b></div>
    <div>· intención: <b>${(p.intencion_score * 100).toFixed(0)}%</b></div>
    ${p.objeciones && p.objeciones.length ? `<div>· objeciones: ${p.objeciones.map(escape).join(", ")}</div>` : ""}
  `;
  // Si la intención supera el 60%, animar el FAB
  if (p.intencion_score >= 0.6) {
    $("#chatFab").animate(
      [{ transform: "scale(1)" }, { transform: "scale(1.1)" }, { transform: "scale(1)" }],
      { duration: 800, iterations: 2 }
    );
  }
}

// Eventos comportamentales
window.addEventListener("scroll", (() => {
  let last = 0;
  return () => {
    const pct = (window.scrollY + window.innerHeight) / document.documentElement.scrollHeight;
    if (pct - last > 0.25) {
      last = pct;
      track("SCROLL", { valor: pct });
    }
  };
})());

// Click en CTAs / productos
document.addEventListener("click", (e) => {
  const cta = e.target.closest("[data-cta]");
  if (cta) {
    track("CTA_CLICK", { metadata: { cta: cta.dataset.cta }, pagina: location.pathname });
  }
  const prod = e.target.closest("[data-prod]");
  if (prod) {
    track("PAGE_VIEW", { metadata: { producto: prod.dataset.prod }, pagina: `/tarjetas/${prod.dataset.prod.toLowerCase()}` });
  }
});

// Simulador
$("#simBtn")?.addEventListener("click", async () => {
  const ing = parseFloat($("#simIngreso").value) || 0;
  const cupo = parseFloat($("#simCupo").value) || 0;
  const plazo = parseInt($("#simPlazo").value) || 24;
  if (!ing || !cupo) {
    $("#simResultado").classList.remove("hidden");
    $("#simResultado").textContent = "Por favor ingresa tus ingresos y el cupo deseado.";
    return;
  }
  await track("SIMULATOR_USE", { metadata: { ingresos: ing, cupo, plazo } });
  const tasa = 0.249;
  const cuotaMensual = cupo * (tasa / 12) * (1 + tasa / 12) ** plazo / ((1 + tasa / 12) ** plazo - 1);
  const ratio = cuotaMensual / ing;
  const recomendacion = ratio > 0.3
    ? "⚠️ La cuota supera el 30% de tus ingresos. Te recomendamos un cupo menor o plazo mayor."
    : ratio > 0.15
      ? "✓ Aprobación probable. Recomendado: Tarjeta Gold."
      : "✓ Aprobación muy probable. Calificas a Tarjeta Platinum.";
  $("#simResultado").classList.remove("hidden");
  $("#simResultado").innerHTML = `
    <div class="font-bold">Cuota estimada: $${cuotaMensual.toLocaleString("es-CO", { maximumFractionDigits: 0 })} COP / mes</div>
    <div class="mt-1">Tasa: 24,90% E.A.  ·  Plazo: ${plazo} meses</div>
    <div class="mt-2 font-semibold">${recomendacion}</div>
  `;
});

// Detectar intent alta → mostrar formulario lead
async function maybeOpenLeadForm() {
  if (!state.perfilVivo) return;
  if (state.perfilVivo.intencion_score >= 0.5 && state.chatOpen) {
    $("#chatLeadForm").classList.remove("hidden");
  }
}

// CHAT
$("#chatFab").addEventListener("click", openChat);
$("#chatClose").addEventListener("click", closeChat);

function openChat() {
  state.chatOpen = true;
  $("#chatPanel").classList.remove("hidden");
  if ($("#chatBody").children.length === 0) {
    track("CHAT_OPEN");
    const greeting = state.perfilVivo?.interes_principal === "VIAJES_MILLAS"
      ? "👋 Veo que estás buscando tarjetas para viajar. ¿Te interesa más acumular millas o evitar cuota de manejo?"
      : "👋 Hola, soy SAGA. ¿En qué te ayudo hoy? Puedo recomendarte la tarjeta o el producto que mejor encaje contigo.";
    addMsg("bot", greeting);
  }
  maybeOpenLeadForm();
}
function closeChat() { state.chatOpen = false; $("#chatPanel").classList.add("hidden"); }

function addMsg(role, html) {
  const d = document.createElement("div");
  d.className = role === "bot" ? "chat-msg-bot" : "chat-msg-user";
  d.innerHTML = html;
  $("#chatBody").appendChild(d);
  $("#chatBody").scrollTop = $("#chatBody").scrollHeight;
}

$("#chatSend").addEventListener("click", sendChat);
$("#chatInput").addEventListener("keydown", (e) => { if (e.key === "Enter") sendChat(); });

async function sendChat() {
  const msg = $("#chatInput").value.trim();
  if (!msg) return;
  $("#chatInput").value = "";
  addMsg("user", escape(msg));
  try {
    const r = await api("/chat", { session_id: state.sessionId, mensaje: msg });
    addMsg("bot", r.respuesta);
    state.perfilVivo = state.perfilVivo || {};
    state.perfilVivo.interes_principal = r.intent_detectado;
    state.perfilVivo.producto_recomendado = r.producto_recomendado;
    state.perfilVivo.intencion_score = r.intencion_score;
    renderPerfilVivo();
    // Mostrar recomendación
    if (r.producto_recomendado) {
      const recR = await api(`/recommend?session_id=${state.sessionId}`, null, "POST");
      $("#chatRecomm").classList.remove("hidden");
      $("#chatRecommBody").innerHTML = `
        <b>${escape(recR.producto.nombre)}</b><br>
        ${escape(recR.producto.descripcion)}<br>
        <span class="text-emerald-700 font-semibold">${escape(recR.producto.ventaja_diferencial)}</span>
      `;
    }
    if (r.next_best_action === "PEDIR_DATOS" || r.intencion_score >= 0.45) {
      $("#chatLeadForm").classList.remove("hidden");
    }
  } catch (e) {
    addMsg("bot", "Ups, tuve un problema. Intenta de nuevo en un momento.");
  }
}

// FORM_FOCUS → cuando empiezan a llenar el form
$("#leadNombre").addEventListener("focus", () => track("FORM_FOCUS"));

$("#leadSubmit").addEventListener("click", async () => {
  const nombre = $("#leadNombre").value.trim();
  const tel = $("#leadTel").value.trim();
  const email = $("#leadEmail").value.trim();
  if (!nombre || (!tel && !email)) {
    alert("Necesito al menos tu nombre y WhatsApp o email."); return;
  }
  try {
    const r = await api("/identify", {
      session_id: state.sessionId,
      nombre, telefono: tel || null, email: email || null,
      canal_preferido: "WHATSAPP",
      acepta_habeas_data: $("#leadHab").checked,
      acepta_marketing: true,
    });
    $("#chatLeadForm").innerHTML = `
      <div class="font-bold text-emerald-700">✅ ¡Listo, ${escape(nombre)}!</div>
      ${r.es_cliente_existente
        ? `<div class="text-xs text-slate-700 mt-1">Vemos que ya eres cliente Serfinanza (${escape(r.cliente_mkt_id||"")}). Tu asesor te contactará con beneficios exclusivos.</div>`
        : `<div class="text-xs text-slate-700 mt-1">Te enviaremos por WhatsApp la mejor opción para ti.</div>`}
      <div class="text-[10px] text-slate-500 mt-2">Lead ID: ${escape(r.lead_id)}</div>
    `;
    addMsg("bot", `🎉 ¡Perfecto, ${escape(nombre)}! Te acabo de enviar la información por WhatsApp.`);
  } catch (e) {
    alert("Error: " + e.message);
  }
});

// Abandono: si pasa 20s sin actividad y el chat está cerrado, marcamos abandono
let abandonTimer;
function resetAbandonTimer() {
  clearTimeout(abandonTimer);
  abandonTimer = setTimeout(() => {
    if (!state.chatOpen && state.perfilVivo && !state.perfilVivo.lead_capturado) {
      track("ABANDON", { metadata: { motivo: "inactividad_20s" } });
    }
  }, 20_000);
}
["mousemove", "scroll", "keydown", "click"].forEach(ev =>
  window.addEventListener(ev, resetAbandonTimer, { passive: true })
);
resetAbandonTimer();

// INIT
(async () => {
  if (!state.sessionId) {
    await crearSesion();
  } else {
    // refresca PAGE_VIEW
    await track("PAGE_VIEW");
  }
})();
