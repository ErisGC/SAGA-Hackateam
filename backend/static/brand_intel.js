/* SAGA · Brand Intelligence dashboard */

const API = "/api/v1";
const state = {
  usuarios: [],
  quien: (window.SagaSession && window.SagaSession.getActiveId())
          || localStorage.getItem("saga_bi_user")
          || "demo-admin-saga",
  charts: {},
};

window.addEventListener("saga:session-changed", (ev) => {
  if (ev.detail && ev.detail.newUserId && ev.detail.newUserId !== state.quien) {
    state.quien = ev.detail.newUserId;
    location.reload();
  }
});

const $ = (s) => document.querySelector(s);
const escape = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
const fmtPct = (n) => `${(n * 100).toFixed(0)}%`;

async function api(path, init = {}) {
  const url = new URL(`${API}${path}`, location.origin);
  url.searchParams.set("usuario_id", state.quien);
  const res = await fetch(url, { headers: { "X-Usuario-Id": state.quien, ...(init.headers || {}) }, ...init });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    const err = new Error(detail.detail || `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

async function loadUsers() {
  const r = await fetch(`${API}/users`);
  state.usuarios = await r.json();
  const sel = $("#quien");
  sel.innerHTML = state.usuarios.map((u) => {
    const tag = u.tipo === "ADMIN" ? "👑 ADMIN"
      : u.tipo === "ASESOR" ? `👤 ASESOR ${u.nivel_experiencia || ""}`
      : `🚫 CLIENTE ${u.perfil_tier || ""}`;
    return `<option value="${u.id}" ${u.id === state.quien ? "selected" : ""}>${escape(u.nombre)} — ${tag}</option>`;
  }).join("");
  sel.onchange = () => {
    state.quien = sel.value;
    localStorage.setItem("saga_bi_user", state.quien);
    if (window.SagaSession) window.SagaSession.setActive(state.quien);
    note();
  };
  note();
}

function note() {
  const u = state.usuarios.find((x) => x.id === state.quien);
  if (!u) return;
  const ok = u.tipo === "ASESOR" || u.tipo === "ADMIN";
  $("#quienNote").innerHTML = ok
    ? `<span class="text-emerald-700">Autorizado como <b>${escape(u.nombre)}</b> (${u.tipo})</span>`
    : `<span class="text-rose-700">⚠ Cliente no autorizado. Selecciona Asesor o Admin.</span>`;
}

function chart(id, cfg) {
  if (state.charts[id]) { state.charts[id].destroy(); }
  state.charts[id] = new Chart(document.getElementById(id), cfg);
}

function renderBrief(b) {
  $("#dash").classList.remove("hidden");
  $("#kSeo").textContent = b.seo_health_actual;
  const seoDelta = b.seo_health_delta_24h;
  $("#kSeoDelta").innerHTML = seoDelta === 0
    ? '<span class="text-slate-500">sin cambio vs ayer</span>'
    : `<span class="${seoDelta > 0 ? 'delta-up' : 'delta-down'}">${seoDelta > 0 ? '▲' : '▼'} ${Math.abs(seoDelta)} vs ayer</span>`;
  $("#kLlm").textContent = b.score_visibilidad_llm.toFixed(2);
  const llmDelta = b.score_visibilidad_delta_7d;
  $("#kLlmDelta").innerHTML = llmDelta === 0
    ? '<span class="text-slate-500">vs 7 días</span>'
    : `<span class="${llmDelta > 0 ? 'delta-up' : 'delta-down'}">${llmDelta > 0 ? '▲' : '▼'} ${Math.abs(llmDelta).toFixed(2)} vs 7d</span>`;
  $("#kMen").textContent = b.n_menciones_serfinanza;
  $("#kMenT").textContent = b.n_consultas_llm_24h;
  $("#kGaps").textContent = b.n_gaps_geo_detectados;
  $("#kSugs").textContent = `${b.n_sugerencias_propuestas} sugerencias generadas`;

  $("#resumen").textContent = b.resumen_ejecutivo;
  $("#briefFecha").textContent = `Brief generado: ${new Date(b.fecha).toLocaleString()}`;

  // Recomendaciones
  $("#recos").innerHTML = b.top_recomendaciones.map(r => {
    const colors = { 1: "border-rose-300 bg-rose-50", 2: "border-amber-300 bg-amber-50",
                     3: "border-indigo-200 bg-indigo-50", 4: "border-slate-200 bg-slate-50" };
    return `
      <div class="border rounded-lg p-3 ${colors[r.prioridad] || colors[4]}">
        <div class="flex items-start gap-2">
          <span class="text-xs font-bold px-2 py-0.5 rounded-full bg-white border border-slate-200">P${r.prioridad}</span>
          <div class="flex-1">
            <div class="text-sm font-semibold">${escape(r.titulo)}</div>
            <div class="text-xs text-slate-700 mt-1">${escape(r.accion)}</div>
            <div class="text-[10px] text-slate-500 mt-1">categoría: ${escape(r.categoria)}</div>
          </div>
        </div>
      </div>`;
  }).join("") || '<div class="text-xs text-slate-500">Sin recomendaciones — todo en orden hoy.</div>';

  // Competidores
  $("#competidores").innerHTML = (b.competidores_dominantes || [])
    .map(c => `<span class="text-[11px] px-2 py-0.5 rounded-full bg-rose-100 text-rose-800">${escape(c)}</span>`).join("")
    || '<span class="text-xs text-slate-500">Sin datos aún</span>';
}

async function loadSeoHist() {
  const r = await api("/brand-intel/seo/snapshots?limit=20");
  const serie = r.serie.slice().reverse();
  chart("cSeoHist", {
    type: "line",
    data: {
      labels: serie.map(s => new Date(s.fecha).toLocaleDateString()),
      datasets: [{
        label: "SEO Health", data: serie.map(s => s.score),
        borderColor: "#0b2545", backgroundColor: "rgba(11,37,69,0.1)",
        fill: true, tension: 0.3,
      }],
    },
    options: {
      plugins: { legend: { display: false } },
      scales: { y: { min: 0, max: 100, ticks: { font: { size: 10 } } } },
    },
  });

  // Issues del último snapshot
  if (serie.length) {
    const last = serie[serie.length - 1];
    const html = [];
    if (last.issues_critical) html.push(`<div><span class="text-[10px] px-2 py-0.5 rounded-full pill-crit font-bold">CRÍTICOS: ${last.issues_critical}</span></div>`);
    if (last.issues_high) html.push(`<div><span class="text-[10px] px-2 py-0.5 rounded-full pill-high font-bold">ALTOS: ${last.issues_high}</span></div>`);
    if (last.issues_medium) html.push(`<div><span class="text-[10px] px-2 py-0.5 rounded-full pill-med font-bold">MEDIOS: ${last.issues_medium}</span></div>`);
    $("#seoIssues").innerHTML = html.join("");
  }
}

async function loadLlmHist() {
  const r = await api("/brand-intel/morning-brief/historico?limit=20");
  const serie = (r.briefs || []).slice().reverse();
  chart("cLlmHist", {
    type: "line",
    data: {
      labels: serie.map(b => new Date(b.fecha).toLocaleDateString()),
      datasets: [{
        label: "Score visibilidad",
        data: serie.map(b => b.score_visibilidad_llm),
        borderColor: "#7c3aed", backgroundColor: "rgba(124,58,237,0.1)",
        fill: true, tension: 0.3,
      }],
    },
    options: {
      plugins: { legend: { display: false } },
      scales: { y: { min: 0, max: 1, ticks: { font: { size: 10 } } } },
    },
  });
}

async function loadMencionesDetalle() {
  const r = await api("/brand-intel/llm/historico?limit=15");
  $("#tMen tbody").innerHTML = r.menciones.map(m => `
    <tr class="border-b border-slate-100">
      <td class="py-2 px-2">${escape(m.pregunta).slice(0, 80)}</td>
      <td class="text-center text-[10px]">${escape(m.categoria)}</td>
      <td class="text-center">${m.mencionado ? '<span class="text-emerald-700">✓</span>' : '<span class="text-rose-700">✗</span>'}</td>
      <td class="text-center">${m.posicion || '-'}</td>
      <td class="text-center font-mono">${m.score.toFixed(2)}</td>
      <td class="px-2 text-[10px]">${(m.competidores || []).slice(0, 4).map(escape).join(", ")}</td>
    </tr>
  `).join("");
}

async function loadSugerencias() {
  const r = await api("/brand-intel/content/suggestions?limit=20");
  $("#sugs").innerHTML = (r.sugerencias || []).map(s => {
    const impactColors = { alto: "bg-emerald-100 text-emerald-800",
                           medio: "bg-amber-100 text-amber-800",
                           bajo: "bg-slate-100 text-slate-700" };
    return `
      <div class="border border-slate-200 rounded-lg p-3 bg-slate-50">
        <div class="flex items-center justify-between gap-2 mb-2">
          <div class="flex items-center gap-2">
            <span class="text-[10px] uppercase font-bold px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-800">${escape(s.tipo)}</span>
            <span class="text-[10px] px-2 py-0.5 rounded-full ${impactColors[s.impacto] || ''}">impacto ${escape(s.impacto)}</span>
            <span class="text-[10px] px-2 py-0.5 rounded-full bg-white border border-slate-300">P${s.prioridad}</span>
            <span class="text-[10px] px-2 py-0.5 rounded-full bg-${s.estado === 'aprobada' ? 'emerald' : s.estado === 'descartada' ? 'rose' : 'slate'}-100">${escape(s.estado)}</span>
          </div>
          <div class="flex gap-1">
            <button data-aprobar="${s.id}" class="text-[10px] px-2 py-1 rounded bg-emerald-600 text-white font-semibold">✓ Aprobar</button>
            <button data-descartar="${s.id}" class="text-[10px] px-2 py-1 rounded border border-slate-300">✗ Descartar</button>
          </div>
        </div>
        <div class="text-[11px] text-slate-500 mb-1">Origen: <i>${escape(s.pregunta_origen || "—")}</i></div>
        <pre class="text-xs whitespace-pre-wrap font-sans bg-white p-2 rounded border border-slate-200">${escape(s.contenido)}</pre>
        <div class="text-[10px] text-slate-500 mt-2 italic">${escape(s.razonamiento)}</div>
      </div>`;
  }).join("") || '<div class="text-xs text-slate-500">Aún no hay sugerencias. Ejecuta el pipeline nocturno arriba.</div>';

  // listeners
  document.querySelectorAll('[data-aprobar]').forEach(b => {
    b.onclick = async () => {
      await api(`/brand-intel/content/${b.dataset.aprobar}/aprobar`, { method: "POST" });
      loadSugerencias();
    };
  });
  document.querySelectorAll('[data-descartar]').forEach(b => {
    b.onclick = async () => {
      await api(`/brand-intel/content/${b.dataset.descartar}/descartar`, { method: "POST" });
      loadSugerencias();
    };
  });
}

async function runPipeline() {
  $("#btnRun").disabled = true;
  $("#btnRun").textContent = "🌙 Ejecutando... (puede tardar 20-60s)";
  try {
    const b = await api("/brand-intel/morning-brief/run?n_preguntas_llm=10&generar_contenido=true",
                        { method: "POST" });
    renderBrief(b);
    await Promise.all([loadSeoHist(), loadLlmHist(), loadMencionesDetalle(), loadSugerencias()]);
  } catch (e) {
    if (e.status === 403 || e.status === 401) {
      $("#locked").classList.remove("hidden");
      $("#dash").classList.add("hidden");
    } else {
      alert("Error: " + e.message);
    }
  } finally {
    $("#btnRun").disabled = false;
    $("#btnRun").textContent = "🌙 Ejecutar pipeline nocturno ahora";
  }
}

async function showLatest() {
  $("#locked").classList.add("hidden");
  try {
    const b = await api("/brand-intel/morning-brief/latest");
    renderBrief(b);
    await Promise.all([loadSeoHist(), loadLlmHist(), loadMencionesDetalle(), loadSugerencias()]);
  } catch (e) {
    if (e.status === 404) {
      $("#dash").classList.add("hidden");
      alert("Aún no hay morning brief generado. Pulsa '🌙 Ejecutar pipeline nocturno ahora' para generar el primero.");
    } else if (e.status === 403 || e.status === 401) {
      $("#locked").classList.remove("hidden");
      $("#dash").classList.add("hidden");
    } else {
      alert("Error: " + e.message);
    }
  }
}

$("#btnRun").addEventListener("click", runPipeline);
$("#btnLatest").addEventListener("click", showLatest);

$("#gtBtn").addEventListener("click", async () => {
  const tipo = $("#gtTipo").value;
  const preg = $("#gtPreg").value.trim();
  if (!preg) return;
  $("#gtOut").classList.remove("hidden");
  $("#gtOut").textContent = "Generando...";
  try {
    const r = await api("/brand-intel/content/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tipo, pregunta_origen: preg }),
    });
    $("#gtOut").textContent =
      `📝 Tipo: ${r.tipo}\n` +
      `🎯 Impacto estimado: ${r.impacto} · Prioridad: P${r.prioridad}\n` +
      `🧠 Razonamiento: ${r.razonamiento}\n\n` +
      `─────────────────────────\n` +
      r.contenido + `\n\n` +
      `ID: ${r.id} (estado: ${r.estado})`;
    loadSugerencias();
  } catch (e) {
    $("#gtOut").textContent = "Error: " + e.message;
  }
});

(async () => {
  await loadUsers();
  showLatest();
})();
