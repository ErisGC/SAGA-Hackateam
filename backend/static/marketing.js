/* SAGA · Marketing Dashboard — lógica frontend
 *
 * Carga KPIs y gráficos desde /api/v1/marketing/* usando como autenticación
 * el header X-Usuario-Id. Si el perfil seleccionado no es ASESOR/ADMIN,
 * muestra pantalla de bloqueo.
 */

const API = "/api/v1";

const state = {
  usuarios: [],
  // Prioridad: sesión global > local antiguo > default admin
  quien: (window.SagaSession && window.SagaSession.getActiveId())
          || localStorage.getItem("saga_mkt_user")
          || "demo-admin-saga",
  dias: 90,
  charts: {},
};

// Si cambia la sesión global desde otra vista, recarga
window.addEventListener("saga:session-changed", (ev) => {
  if (ev.detail && ev.detail.newUserId && ev.detail.newUserId !== state.quien) {
    state.quien = ev.detail.newUserId;
    location.reload();
  }
});

const $ = (s) => document.querySelector(s);
const escape = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
const fmtCOP = (n) =>
  new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 }).format(n || 0);
const fmtNum = (n) =>
  new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 }).format(n || 0);

async function api(path, params = {}) {
  const url = new URL(`${API}/marketing/${path}`, location.origin);
  Object.entries(params).forEach(([k, v]) => v != null && url.searchParams.set(k, v));
  url.searchParams.set("usuario_id", state.quien);
  const res = await fetch(url, { headers: { "X-Usuario-Id": state.quien } });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    const err = new Error(detail.detail || `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

async function loadUsuarios() {
  const r = await fetch(`${API}/users`);
  state.usuarios = await r.json();
  const sel = $("#quien");
  sel.innerHTML = state.usuarios
    .map((u) => {
      const tag = u.tipo === "ADMIN" ? "👑 ADMIN" :
                  u.tipo === "ASESOR" ? `👤 ASESOR ${u.nivel_experiencia||""}` :
                  `🚫 CLIENTE ${u.perfil_tier||""}`;
      return `<option value="${u.id}" ${u.id === state.quien ? "selected" : ""}>${escape(u.nombre)} — ${tag}</option>`;
    })
    .join("");
  sel.onchange = () => {
    state.quien = sel.value;
    localStorage.setItem("saga_mkt_user", sel.value);
    if (window.SagaSession) window.SagaSession.setActive(sel.value);
    actualizarAccessNote();
  };
  actualizarAccessNote();
}

function actualizarAccessNote() {
  const u = state.usuarios.find((x) => x.id === state.quien);
  const note = $("#accessNote");
  if (!u) return;
  if (u.tipo === "CLIENTE") {
    note.innerHTML = `⚠ <b>${escape(u.nombre)}</b> es perfil CLIENTE — no podrá ver el dashboard. Selecciona un asesor o admin.`;
    note.className = "text-[11px] text-rose-700 w-full";
  } else {
    note.innerHTML = `Acceso autorizado como <b>${escape(u.nombre)}</b> · rol <b>${u.tipo}</b>`;
    note.className = "text-[11px] text-emerald-700 w-full";
  }
}

function destroyChart(id) {
  if (state.charts[id]) { state.charts[id].destroy(); delete state.charts[id]; }
}
function chart(id, cfg) {
  destroyChart(id);
  const ctx = document.getElementById(id);
  state.charts[id] = new Chart(ctx, cfg);
}

const PALETTE = ["#0b2545","#13315c","#8da9c4","#eef4ed","#f3a712","#d62828","#e76f51","#2a9d8f","#7209b7","#b5179e","#f15bb5"];

function renderKPIs(o) {
  const cards = [
    ["Clientes activos", fmtNum(o.total_clientes), `+${o.ventana_dias}d`],
    ["Créditos vigentes", fmtNum(o.creditos_activos), `${fmtNum(o.creditos_castigados)} castigados`],
    ["Saldo en cartera", `$${fmtCOP(o.saldo_cartera_cop)}`, "COP"],
    ["Tx período", fmtNum(o.transacciones_ultimos_dias), `$${fmtCOP(o.monto_transacciones_cop)}`],
    ["Ticket promedio", `$${fmtCOP(o.ticket_promedio_cop)}`, "COP/tx"],
    ["% Clientes en mora", `${o.pct_clientes_en_mora}%`, `${fmtNum(o.clientes_en_mora)} clientes`],
  ];
  $("#kpiGrid").innerHTML = cards.map(([l, v, d]) =>
    `<div class="kpi-card">
       <div class="kpi-label">${l}</div>
       <div class="kpi-num">${v}</div>
       <div class="kpi-delta">${d}</div>
     </div>`).join("");
}

function pie(id, labels, data, title) {
  chart(id, {
    type: "doughnut",
    data: { labels, datasets: [{ data, backgroundColor: PALETTE, borderWidth: 1 }] },
    options: {
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } }, title: title ? { display: true, text: title, font: { size: 11 } } : { display: false } },
      cutout: "55%",
    },
  });
}

function bar(id, labels, datasets, opts = {}) {
  chart(id, {
    type: "bar",
    data: { labels, datasets },
    options: {
      indexAxis: opts.horizontal ? "y" : "x",
      plugins: { legend: { display: datasets.length > 1, position: "bottom" } },
      scales: { y: { ticks: { font: { size: 10 } }, beginAtZero: true }, x: { ticks: { font: { size: 10 } } } },
    },
  });
}

function line(id, labels, datasets) {
  chart(id, {
    type: "line",
    data: { labels, datasets },
    options: {
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, ticks: { font: { size: 10 } } }, x: { ticks: { font: { size: 9 }, maxTicksLimit: 12 } } },
      tension: 0.25,
    },
  });
}

function fillTabla(selector, rows, columnFns) {
  const tbody = document.querySelector(`${selector} tbody`);
  tbody.innerHTML = rows.map(r => `<tr>${columnFns.map(fn => `<td>${fn(r)}</td>`).join("")}</tr>`).join("");
}

async function cargarTodo() {
  $("#locked").classList.add("hidden");
  $("#dash").classList.add("hidden");
  try {
    state.dias = parseInt($("#ventana").value);
    const [ov, seg, comp, cart, eng, cs] = await Promise.all([
      api("overview", { dias: state.dias }),
      api("segmentacion"),
      api("comportamiento", { dias: state.dias }),
      api("cartera"),
      api("engagement", { dias: state.dias }),
      api("cross-sell", { limite: 10 }),
    ]);
    $("#dash").classList.remove("hidden");

    renderKPIs(ov);

    // Segmentación
    pie("cSegmento", seg.por_segmento.map(s => s.segmento), seg.por_segmento.map(s => s.clientes));
    bar("cEdad", seg.por_rango_edad.map(s => s.rango), [{ data: seg.por_rango_edad.map(s => s.clientes), backgroundColor: PALETTE[1] }]);
    bar("cEstrato", seg.por_estrato.map(s => `Estrato ${s.estrato}`), [{ data: seg.por_estrato.map(s => s.clientes), backgroundColor: PALETTE[4] }]);
    pie("cGenero", seg.por_genero.map(s => s.genero), seg.por_genero.map(s => s.clientes));
    bar("cCiudad", seg.por_ciudad.map(s => s.ciudad), [{ data: seg.por_ciudad.map(s => s.clientes), backgroundColor: PALETTE[6] }], { horizontal: true });
    bar("cOcupacion", seg.por_ocupacion.map(s => s.ocupacion), [{ data: seg.por_ocupacion.map(s => s.clientes), backgroundColor: PALETTE[7] }], { horizontal: true });

    // Comportamiento
    bar("cCategoria", comp.por_categoria.map(c => c.categoria),
      [{ label: "Monto (COP)", data: comp.por_categoria.map(c => c.monto_total_cop), backgroundColor: PALETTE[0] }]);
    pie("cCanal", comp.por_canal.map(c => c.canal), comp.por_canal.map(c => c.transacciones));
    line("cSerie", comp.serie_diaria.map(d => d.dia.slice(5)), [{
      label: "Monto", data: comp.serie_diaria.map(d => d.monto_cop),
      borderColor: PALETTE[0], backgroundColor: "rgba(11,37,69,0.1)", fill: true,
    }]);
    fillTabla("#tComercios", comp.top_comercios, [
      r => escape(r.comercio), r => escape(r.categoria),
      r => `<span class="float-right">${fmtNum(r.transacciones)}</span>`,
      r => `<span class="float-right">$${fmtCOP(r.monto_total_cop)}</span>`,
    ]);
    pie("cDispositivo", comp.por_dispositivo.map(c => c.dispositivo), comp.por_dispositivo.map(c => c.transacciones));

    // Cartera & Mora
    bar("cTipoCred", cart.por_tipo_credito.map(t => t.tipo),
      [{ label: "Saldo (COP)", data: cart.por_tipo_credito.map(t => t.saldo_cop), backgroundColor: PALETTE[2] }]);
    bar("cMora", cart.distribucion_mora.map(b => b.banda),
      [{ label: "Créditos", data: cart.distribucion_mora.map(b => b.creditos), backgroundColor: PALETTE[5] }]);
    fillTabla("#tMoraSegm", cart.mora_por_segmento, [
      r => escape(r.segmento),
      r => `<span class="float-right">${fmtNum(r.creditos)}</span>`,
      r => `<span class="float-right">${fmtNum(r.en_mora)}</span>`,
      r => `<span class="float-right ${r.pct_mora > 15 ? "text-rose-700 font-bold" : ""}">${r.pct_mora}%</span>`,
      r => `<span class="float-right">$${fmtCOP(r.saldo_cop)}</span>`,
    ]);

    // Engagement
    bar("cDigCanal", eng.por_canal.map(c => c.canal),
      [{ label: "Eventos", data: eng.por_canal.map(c => c.eventos), backgroundColor: PALETTE[7] }]);
    bar("cAbError", eng.por_canal.map(c => c.canal), [
      { label: "Tasa abandono %", data: eng.por_canal.map(c => c.tasa_abandono_pct), backgroundColor: PALETTE[5] },
      { label: "Tasa error %", data: eng.por_canal.map(c => c.tasa_error_pct), backgroundColor: PALETTE[6] },
    ]);
    bar("cAcciones", eng.top_acciones.map(a => a.accion),
      [{ label: "Eventos", data: eng.top_acciones.map(a => a.eventos), backgroundColor: PALETTE[8] }], { horizontal: true });

    // Cross-sell
    const csRow = (r) => `
      <tr>
        <td class="font-mono text-[10px]">${r.cliente_id}</td>
        <td>${escape(r.nombre)}</td>
        <td><span class="pill">${escape(r.segmento)}</span></td>
        <td class="text-right">$${fmtCOP(r.ingresos_cop)}</td>
      </tr>`;
    $("#tSinTC tbody").innerHTML = cs.sin_tarjeta_credito.map(csRow).join("");
    $("#tUpgrade tbody").innerHTML = cs.elegibles_credito_consumo.map(csRow).join("");
    $("#tPremium tbody").innerHTML = cs.premium_para_banca_patrimonial.map(csRow).join("");

    await cargarClientes();
  } catch (e) {
    if (e.status === 403 || e.status === 401) {
      $("#locked").classList.remove("hidden");
      $("#lockedDetail").textContent = e.message;
    } else {
      alert("Error cargando datos: " + e.message);
    }
  }
}

async function cargarClientes() {
  const r = await api("clientes", {
    segmento: $("#fSeg").value || null,
    genero: $("#fGen").value || null,
    ingresos_min: $("#fIng").value || null,
    limit: 50,
  });
  $("#fTotal").textContent = `${fmtNum(r.total)} clientes encontrados (mostrando ${r.clientes.length})`;
  $("#tClientes tbody").innerHTML = r.clientes.map(c => `
    <tr>
      <td class="font-mono text-[10px]">${c.cliente_id}</td>
      <td>${escape(c.nombre)}</td>
      <td><span class="pill">${escape(c.segmento)}</span></td>
      <td>${escape(c.ciudad)}</td>
      <td class="text-center">${c.edad}</td>
      <td class="text-center">${escape(c.genero)}</td>
      <td class="text-right">$${fmtCOP(c.ingresos_mensuales)}</td>
      <td>${escape(c.ocupacion)}</td>
    </tr>
  `).join("");
}

$("#btnLoad").addEventListener("click", cargarTodo);
$("#fBtn").addEventListener("click", cargarClientes);

// ====== Funnel Intelligence ======

async function apiFunnel(path) {
  const url = new URL(`/api/v1/funnel${path}`, location.origin);
  url.searchParams.set("usuario_id", state.quien);
  const r = await fetch(url, { headers: { "X-Usuario-Id": state.quien } });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

async function cargarFunnel() {
  try {
    const [tq, to, geo, sessRes] = await Promise.all([
      apiFunnel("/intelligence/top-questions?limit=8"),
      apiFunnel("/intelligence/top-objections?limit=8"),
      apiFunnel("/intelligence/geo-opportunities?limit=10"),
      apiFunnel("/sessions?limit=25"),
    ]);

    $("#fiTopQ").innerHTML = tq.questions.map(q => `
      <div class="border border-slate-200 rounded-lg p-2">
        <div class="text-xs font-semibold">${escape(q.pregunta_representativa)}</div>
        <div class="text-[10px] text-slate-500 mt-0.5">intent: ${escape(q.intent)} · ${q.ocurrencias} ocurrencias</div>
      </div>`).join("") || '<div class="text-xs text-slate-500">Sin datos aún. Visita la landing para generar tráfico.</div>';

    $("#fiTopO").innerHTML = to.objections.map(o => `
      <div class="border border-rose-200 bg-rose-50 rounded-lg p-2">
        <div class="text-xs font-semibold text-rose-800">${escape(o.objecion)}</div>
        <div class="text-[10px] text-slate-600 mt-0.5">${o.ocurrencias} menciones · ${o.ejemplos.length} ejemplos</div>
      </div>`).join("") || '<div class="text-xs text-slate-500">Sin objeciones detectadas.</div>';

    $("#fiGEO").innerHTML = geo.oportunidades.map(g => `
      <div class="border border-amber-200 bg-amber-50 rounded-lg p-2">
        <div class="text-xs font-semibold text-amber-900">${escape(g.pregunta_no_cubierta)}</div>
        <div class="text-[10px] text-slate-600 mt-0.5">intent: ${escape(g.intent)} · ${g.ocurrencias} consultas sin cobertura</div>
        <button class="mt-1 text-[10px] text-emerald-700 underline" onclick="window.geoFill('${escape(g.pregunta_no_cubierta).replace(/'/g, "\\'")}','${escape(g.intent)}')">Generar FAQ →</button>
      </div>`).join("") || '<div class="text-xs text-slate-500">Sin gaps detectados.</div>';

    $("#tSesiones tbody").innerHTML = sessRes.sesiones.map(s => `
      <tr>
        <td class="font-mono text-[10px]">${s.session_id.slice(0, 8)}</td>
        <td>
          <div class="text-xs">${escape(s.keyword_entrada || "-")}</div>
          <div class="text-[10px] text-slate-500">${escape(s.utm_source || "directo")}</div>
        </td>
        <td>${escape(s.ubicacion || "")}</td>
        <td><span class="text-[10px]">${escape(s.dispositivo || "")}</span></td>
        <td>${s.intent ? `<span class="pill">${escape(s.intent.interes_principal)}</span>` : "-"}</td>
        <td>${s.intent ? escape(s.intent.segmento_estimado) : "-"}</td>
        <td class="text-xs">${s.intent ? escape(s.intent.producto_recomendado || "-") : "-"}</td>
        <td class="text-right">${s.intent ? (s.intent.intencion_score * 100).toFixed(0) + "%" : "-"}</td>
        <td>${
          s.convertida ? '<span class="badge-ok text-[10px] px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">CONVERTIDA</span>'
          : s.abandonada ? '<span class="text-[10px] px-2 py-0.5 rounded-full bg-rose-100 text-rose-800">ABANDONÓ</span>'
          : '<span class="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">activa</span>'
        }</td>
      </tr>
    `).join("");
  } catch (e) {
    console.warn("funnel error", e);
  }
}

window.geoFill = (q, intent) => {
  $("#geoQ").value = q;
  $("#geoIntent").value = intent || "GENERAL";
  $("#geoQ").scrollIntoView({ behavior: "smooth", block: "center" });
};

$("#geoBtn").addEventListener("click", async () => {
  const q = $("#geoQ").value.trim();
  if (!q) return;
  $("#geoOut").classList.remove("hidden");
  $("#geoOut").textContent = "Generando FAQ optimizada para LLMs...";
  try {
    const url = new URL("/api/v1/funnel/intelligence/generate-faq", location.origin);
    url.searchParams.set("usuario_id", state.quien);
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Usuario-Id": state.quien },
      body: JSON.stringify({ pregunta: q, intent_objetivo: $("#geoIntent").value }),
    });
    const data = await r.json();
    $("#geoOut").innerHTML = `
🎯 Pregunta: ${escape(data.pregunta)}
🤖 Intent objetivo: ${escape(data.intent_objetivo)}
🔑 Keywords: ${(data.keywords || []).map(escape).join(", ")}
🛠 Generado por: ${escape(data.generado_por)}

────────────────────────
${escape(data.respuesta)}
    `;
  } catch (e) {
    $("#geoOut").textContent = "Error: " + e.message;
  }
});

// ====== Brain Agent Console ======

async function cargarBrainState() {
  try {
    const h = await fetch("/api/v1/health").then(r => r.json());
    const wa = h.messaging?.whatsapp_twilio?.configured;
    const tg = h.messaging?.telegram?.configured;
    $("#brainState").innerHTML =
      `<b>${escape(h.brain_provider)}</b>  ·  ` +
      `WhatsApp ${wa ? '<span class="text-emerald-700">configurado</span>' : '<span class="text-amber-700">modo simulación</span>'}  ·  ` +
      `Telegram ${tg ? '<span class="text-emerald-700">configurado</span>' : '<span class="text-amber-700">modo simulación</span>'}`;
  } catch (e) { console.warn(e); }
}

async function agentClassify(msg) {
  $("#agentRespuesta").textContent = "";
  $("#agentMeta").textContent = "";
  const r = await fetch("/api/v1/agent/classify", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mensaje: msg }),
  }).then(r => r.json());
  $("#agentClassif").textContent = JSON.stringify(r, null, 2);
  return r;
}

async function agentRespond(msg, canal) {
  const r = await fetch("/api/v1/agent/respond", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mensaje: msg, canal }),
  }).then(r => r.json());
  $("#agentClassif").textContent = JSON.stringify(r.clasificacion, null, 2);
  $("#agentRespuesta").textContent = r.respuesta_final;
  let meta = `modelo: ${r.modelo_usado} · latencia: ${r.latencia_ms} ms · citas RAG: ${r.citas.length}`;
  if (r.accion_sugerida) meta += ` · acción: ${r.accion_sugerida.tool}`;
  if (r.requiere_escalado_humano) meta += " · ⚠ requiere escalado humano";
  $("#agentMeta").textContent = meta;
  return r;
}

async function agentSend() {
  const msg = $("#agentMsg").value.trim();
  const to = $("#agentTo").value.trim();
  const canal = $("#agentCanal").value;
  if (!msg || !to) {
    $("#agentSendResult").innerHTML = '<span class="text-rose-700">Falta mensaje o destinatario.</span>';
    return;
  }
  $("#agentSendResult").textContent = "Enviando…";
  const r = await fetch("/api/v1/agent/send", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mensaje: msg, canal, destinatario: to }),
  }).then(r => r.json());
  const envio = r.envio;
  $("#agentSendResult").innerHTML = `
    <div class="border rounded-lg p-2 ${envio.ok ? 'border-emerald-300 bg-emerald-50' : 'border-rose-300 bg-rose-50'}">
      <b>${envio.ok ? '✓ Enviado' : '✗ Error'}</b>
      ${envio.simulated ? '<span class="text-amber-700 font-semibold ml-1">(modo simulación)</span>' : ''}
      <div class="mt-1">provider: <code>${escape(envio.provider)}</code> · sid: <code>${escape(envio.sid || '-')}</code></div>
      <div class="mt-1">mensaje enviado:</div>
      <pre class="text-[10px] bg-white p-2 mt-1 rounded">${escape(r.respuesta_enviada)}</pre>
      ${envio.error ? `<div class="text-rose-700 mt-1">error: ${escape(envio.error)}</div>` : ""}
    </div>`;
}

$("#agentBtnClassify").addEventListener("click", () => agentClassify($("#agentMsg").value.trim()));
$("#agentBtnRespond").addEventListener("click", () => agentRespond($("#agentMsg").value.trim(), $("#agentCanal").value));
$("#agentBtnSend").addEventListener("click", agentSend);
document.querySelectorAll(".agentQuick").forEach(b => b.addEventListener("click", () => {
  $("#agentMsg").value = b.textContent;
  agentRespond(b.textContent, $("#agentCanal").value);
}));

// ====== Impacto SAGA — métricas comparativas + ROI + benchmarks ======

const fmtUSD = (n) => `$${new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(n || 0)}`;
const fmtUSDk = (n) => {
  if (n >= 1_000_000) return `$${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `$${(n / 1_000).toFixed(0)}K`;
  return `$${n.toFixed(0)}`;
};

function badgeCerteza(nivel) {
  const m = {
    verificado: ["bg-emerald-100 text-emerald-800", "🟢 verificado"],
    industria: ["bg-blue-100 text-blue-800", "🟡 industria"],
    proyeccion: ["bg-violet-100 text-violet-800", "🟣 modelo SAGA"],
  };
  const [cls, txt] = m[nivel] || ["bg-slate-100 text-slate-800", nivel];
  return `<span class="text-[9px] px-1.5 py-0.5 rounded-full ${cls} whitespace-nowrap">${txt}</span>`;
}

async function cargarImpacto() {
  try {
    const [comp, bencs, citas, riesgos] = await Promise.all([
      apiFunnel.bind(null)("/impact/comparativas").catch(() => apiImpact("/impact/comparativas")),
      apiImpact("/impact/benchmarks-bancos"),
      apiImpact("/impact/citas-industria"),
      apiImpact("/impact/riesgo-no-actuar"),
    ]);
    renderKpisImpacto(comp.comparativas);
    renderComparativas(comp.comparativas);
    renderBancos(bencs.benchmarks);
    renderCitas(citas.citas);
    renderRiesgos(riesgos.riesgos);
  } catch (e) {
    console.warn("impact load error", e);
  }
}

async function apiImpact(path) {
  const url = new URL(`/api/v1/marketing${path}`, location.origin);
  url.searchParams.set("usuario_id", state.quien);
  const r = await fetch(url, { headers: { "X-Usuario-Id": state.quien } });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}

function renderKpisImpacto(comp) {
  // Top 4 KPIs más impactantes
  const tops = [
    comp.find(c => c.metrica.startsWith("Costo por interacción")),
    comp.find(c => c.metrica.includes("auto-resueltas")),
    comp.find(c => c.metrica.includes("Tiempo promedio")),
    comp.find(c => c.metrica.includes("alucinación")),
  ].filter(Boolean);

  $("#impactKpis").innerHTML = tops.map(c => {
    const delta = c.delta_pct;
    const isReduction = delta < 0;
    const color = isReduction ? "text-emerald-700" : "text-emerald-700";
    const arrow = isReduction ? "▼" : "▲";
    return `
      <div class="kpi-card bg-white border border-amber-200">
        <div class="kpi-label">${escape(c.metrica.slice(0, 38))}</div>
        <div class="mt-1 flex items-baseline gap-2">
          <span class="text-slate-400 text-xs line-through">${c.baseline} ${escape(c.unidad)}</span>
          <span class="text-xl font-black text-slate-900">${c.con_saga}</span>
          <span class="text-[10px] text-slate-500">${escape(c.unidad)}</span>
        </div>
        <div class="text-xs ${color} font-bold mt-1">${arrow} ${Math.abs(delta).toFixed(1)}%</div>
      </div>`;
  }).join("");
}

function renderComparativas(rows) {
  const catColor = {
    operativo: "bg-sky-100 text-sky-800",
    cliente: "bg-emerald-100 text-emerald-800",
    negocio: "bg-amber-100 text-amber-800",
    riesgo: "bg-rose-100 text-rose-800",
  };
  $("#tComparativas").innerHTML = rows.map(c => {
    const delta = c.delta_pct;
    const isUp = delta > 0;
    return `
      <tr class="border-b border-slate-100 align-top">
        <td class="py-2 px-2">
          <div class="font-semibold text-slate-800 text-xs">${escape(c.metrica)}</div>
          <span class="text-[9px] px-1.5 py-0.5 rounded-full ${catColor[c.categoria] || ''} mt-1 inline-block">${escape(c.categoria)}</span>
        </td>
        <td class="text-right px-2 text-slate-400 line-through font-mono text-xs">${c.baseline} ${escape(c.unidad)}</td>
        <td class="text-right px-2 font-black text-slate-900 text-sm">${c.con_saga} <span class="text-[10px] text-slate-500 font-normal">${escape(c.unidad)}</span></td>
        <td class="text-right px-2 font-bold ${isUp ? 'text-emerald-700' : 'text-emerald-700'}">${isUp ? '▲' : '▼'} ${Math.abs(delta).toFixed(0)}%</td>
        <td class="px-2 text-[11px] text-slate-700">${escape(c.interpretacion)}</td>
        <td class="px-2 text-[10px] text-slate-500">
          <div><b>Baseline:</b> ${escape(c.fuente_baseline)}</div>
          <div class="mt-0.5"><b>SAGA:</b> ${escape(c.fuente_saga)}</div>
        </td>
      </tr>`;
  }).join("");
}

function renderBancos(rows) {
  const flagColor = {
    "🇨🇴 Colombia": "bg-yellow-50 border-l-yellow-400",
    "🇨🇴 / Latam": "bg-yellow-50 border-l-yellow-400",
    "🇺🇸 USA": "bg-blue-50 border-l-blue-400",
    "🇸🇪 Suecia": "bg-blue-50 border-l-blue-400",
    "🇲🇽 Latam": "bg-yellow-50 border-l-yellow-400",
    "🌐 SaaS USA": "bg-violet-50 border-l-violet-400",
  };
  $("#tBancos").innerHTML = rows.map(b => `
    <tr class="border-b border-slate-100 align-top ${flagColor[b.pais] || ''} border-l-4">
      <td class="py-2 px-2">
        <div class="font-bold text-sm text-slate-800">${escape(b.banco)}</div>
        <div class="text-[10px] text-slate-500">${escape(b.pais)} · ${b.anio}</div>
      </td>
      <td class="px-2 text-[11px] text-slate-700">${escape(b.iniciativa)}</td>
      <td class="px-2">
        <div class="text-[11px] text-slate-500">${escape(b.metrica)}</div>
        <div class="font-bold text-slate-900 text-xs mt-0.5">${escape(b.valor_str)}</div>
      </td>
      <td class="px-2 text-[10px] text-slate-600 italic">${escape(b.fuente)}</td>
      <td class="text-center px-2">${badgeCerteza(b.nivel_certeza)}</td>
    </tr>
    ${b.nota ? `<tr><td colspan="5" class="px-2 pb-2 text-[10px] text-slate-500 italic">↳ ${escape(b.nota)}</td></tr>` : ''}
  `).join("");
}

function renderCitas(rows) {
  $("#tCitas").innerHTML = rows.map(c => `
    <div class="border border-slate-200 rounded-lg p-3 bg-white">
      <div class="flex items-start justify-between gap-2">
        <div class="flex-1">
          <div class="text-sm font-bold text-indigo-800">${escape(c.fuente)} · ${c.anio}</div>
          <div class="text-xs text-slate-600 mt-1">${escape(c.metrica)}</div>
        </div>
        <div class="text-lg font-black text-slate-900">${escape(c.valor)}</div>
      </div>
      <div class="text-[11px] text-slate-700 mt-2 italic">${escape(c.contexto)}</div>
    </div>
  `).join("");
}

function renderRiesgos(rows) {
  const colors = {
    negocio: "border-l-amber-400 bg-amber-50",
    operativo: "border-l-blue-400 bg-blue-50",
    riesgo: "border-l-rose-500 bg-rose-50",
    competitivo: "border-l-violet-500 bg-violet-50",
  };
  $("#tRiesgo").innerHTML = rows.map(r => `
    <div class="border border-slate-200 border-l-4 rounded-lg p-3 ${colors[r.categoria] || ''}">
      <div class="flex items-start justify-between gap-2">
        <div>
          <div class="font-bold text-sm text-slate-900">⚠ ${escape(r.riesgo)}</div>
          <div class="text-xs text-slate-700 mt-1">${escape(r.magnitud)}</div>
        </div>
        <span class="text-[10px] bg-white px-2 py-0.5 rounded-full whitespace-nowrap">${escape(r.horizonte)}</span>
      </div>
      <div class="text-[10px] text-slate-500 mt-1 italic">Fuente: ${escape(r.fuente)}</div>
    </div>
  `).join("");
}

// Tabs
document.querySelectorAll(".impactTab").forEach(b => {
  b.onclick = () => {
    document.querySelectorAll(".impactTab").forEach(x => {
      x.classList.remove("border-amber-500", "text-amber-700");
      x.classList.add("border-transparent", "text-slate-500");
    });
    b.classList.add("border-amber-500", "text-amber-700");
    b.classList.remove("border-transparent", "text-slate-500");
    document.querySelectorAll(".impactPanel").forEach(p => p.classList.add("hidden"));
    const tab = b.dataset.tab;
    const map = {
      comparativas: "#impactTabComparativas", bancos: "#impactTabBancos",
      roi: "#impactTabRoi", riesgo: "#impactTabRiesgo", citas: "#impactTabCitas",
    };
    $(map[tab]).classList.remove("hidden");
  };
});

// Calculadora ROI
$("#btnCalcRoi").onclick = async () => {
  const body = {
    clientes_activos: parseInt($("#roiClientes").value),
    consultas_mes: parseInt($("#roiConsultas").value),
    costo_actual_por_consulta_usd: parseFloat($("#roiCosto").value),
    n_asesores_actual: parseInt($("#roiAsesores").value),
    salario_promedio_asesor_usd_mes: 1200,
    porcentaje_consultas_repetitivas: 0.65,
    crecimiento_mensual_consultas_pct: 8,
  };
  const r = await fetch("/api/v1/marketing/impact/roi-calculator", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Usuario-Id": state.quien },
    body: JSON.stringify(body),
  }).then(r => r.json());
  $("#roiOutput").classList.remove("hidden");
  $("#roiOutput").innerHTML = `
    <!-- Headline -->
    <div class="grid grid-cols-2 md:grid-cols-4 gap-2">
      <div class="bg-emerald-50 border border-emerald-300 rounded-lg p-3">
        <div class="kpi-label">Ahorro anual</div>
        <div class="text-2xl font-black text-emerald-800">${fmtUSDk(r.ahorro_anual_usd)}</div>
        <div class="text-[10px] text-emerald-700">USD/año</div>
      </div>
      <div class="bg-violet-50 border border-violet-300 rounded-lg p-3">
        <div class="kpi-label">ROI</div>
        <div class="text-2xl font-black text-violet-800">${r.roi_x}x</div>
        <div class="text-[10px] text-violet-700">retorno sobre inversión</div>
      </div>
      <div class="bg-amber-50 border border-amber-300 rounded-lg p-3">
        <div class="kpi-label">Payback</div>
        <div class="text-2xl font-black text-amber-800">${r.payback_months}</div>
        <div class="text-[10px] text-amber-700">meses para recuperar inversión</div>
      </div>
      <div class="bg-sky-50 border border-sky-300 rounded-lg p-3">
        <div class="kpi-label">Asesores liberados</div>
        <div class="text-2xl font-black text-sky-800">${r.asesores_liberados_para_cross_sell}</div>
        <div class="text-[10px] text-sky-700">para cross-sell + retención</div>
      </div>
    </div>
    <!-- Detalle -->
    <div class="grid grid-cols-1 md:grid-cols-2 gap-3 mt-3">
      <div class="bg-white border border-slate-200 rounded-lg p-3">
        <div class="font-semibold text-sm mb-2">💰 Desglose mensual</div>
        <table class="text-xs w-full">
          <tr><td class="py-1">Consultas auto-resueltas / mes</td><td class="text-right font-mono">${r.consultas_auto_resueltas_mes.toLocaleString("es-CO")}</td></tr>
          <tr><td class="py-1">Ahorro directo (servicing)</td><td class="text-right font-mono text-emerald-700">${fmtUSD(r.ahorro_costo_mensual_usd)}</td></tr>
          <tr><td class="py-1">Valor cross-sell mensual</td><td class="text-right font-mono text-emerald-700">${fmtUSD(r.valor_cross_sell_mensual_usd)}</td></tr>
          <tr class="border-t border-slate-300"><td class="py-1 font-bold">Total ahorro mensual</td><td class="text-right font-mono font-bold text-emerald-800">${fmtUSD(r.ahorro_costo_mensual_usd + r.valor_cross_sell_mensual_usd)}</td></tr>
          <tr><td class="py-1 text-slate-500">Inversión SAGA anual</td><td class="text-right font-mono text-slate-500">${fmtUSD(r.inversion_saga_anual_estimada_usd)}</td></tr>
        </table>
      </div>
      <div class="bg-white border border-slate-200 rounded-lg p-3">
        <div class="font-semibold text-sm mb-2">📐 Supuestos del modelo</div>
        <ul class="text-[11px] space-y-1 text-slate-700 list-disc list-inside">
          ${r.supuestos.map(s => `<li>${escape(s)}</li>`).join("")}
        </ul>
      </div>
    </div>
    <div class="text-[10px] text-slate-500 mt-3">
      <b>Citas del modelo:</b> ${r.citas_modelo.map(c => `<span class="bg-slate-100 px-1.5 py-0.5 rounded mr-1">${escape(c)}</span>`).join("")}
    </div>
  `;
};

(async () => {
  await loadUsuarios();
  await cargarImpacto();
  await cargarTodo();
  await cargarFunnel();
  await cargarBrainState();
})();
