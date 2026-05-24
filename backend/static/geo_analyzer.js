/* SAGA — GEO Analyzer (front-end). */

const API = "/api/v1/geo-analyzer";
const $ = (s) => document.querySelector(s);
const escape = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

const state = {
  competidores: ["https://www.davivienda.com/", "https://www.bancolombia.com/"],
};

function pintarCompetidores() {
  const cont = $("#competidoresList");
  cont.innerHTML = "";
  state.competidores.forEach((url, i) => {
    const row = document.createElement("div");
    row.className = "url-row";
    row.innerHTML = `
      <input type="text" value="${escape(url)}" class="border border-slate-300 rounded-lg px-2 py-1.5 text-xs" data-idx="${i}" />
      <button class="text-rose-600 text-xs" data-del="${i}">✕</button>
    `;
    cont.appendChild(row);
  });
  cont.querySelectorAll("input[data-idx]").forEach(inp => {
    inp.oninput = () => { state.competidores[Number(inp.dataset.idx)] = inp.value.trim(); };
  });
  cont.querySelectorAll("button[data-del]").forEach(btn => {
    btn.onclick = () => {
      state.competidores.splice(Number(btn.dataset.del), 1);
      if (!state.competidores.length) state.competidores.push("");
      pintarCompetidores();
    };
  });
}

$("#btnAddCompetidor").onclick = () => {
  if (state.competidores.length >= 5) {
    alert("Máximo 5 competidores."); return;
  }
  state.competidores.push("");
  pintarCompetidores();
};

$("#btnSugerir").onclick = async () => {
  const res = await fetch(`${API}/sugerir-competidores?keyword=${encodeURIComponent($("#keyword").value)}`);
  const data = await res.json();
  state.competidores = (data.sugerencias || []).slice(0, 4);
  pintarCompetidores();
};

function scoreColor(score) {
  if (score >= 80) return "#10b981";
  if (score >= 50) return "#f59e0b";
  return "#ef4444";
}

function renderAuditCard(label, audit) {
  if (!audit) return "";
  if (audit.error) {
    return `
      <div class="bg-rose-50 border border-rose-200 rounded-xl p-3 text-xs">
        <div class="font-bold text-rose-700">${escape(label)}</div>
        <div class="text-rose-600 break-all">${escape(audit.url || "-")}</div>
        <div class="text-rose-700 mt-1">⚠ ${escape(audit.error)}</div>
      </div>`;
  }
  const score = audit.seo_health_score ?? 0;
  const color = scoreColor(score);
  return `
    <div class="bg-white border border-slate-200 rounded-xl p-3 text-xs">
      <div class="flex items-center justify-between gap-2">
        <div class="font-bold">${escape(label)}</div>
        <span class="pill" style="background:${color}20;color:${color}">${score}/100</span>
      </div>
      <div class="text-slate-500 text-[10px] break-all">${escape(audit.url || "-")}</div>
      <div class="score-bar mt-2"><div style="width:${score}%;background:${color}"></div></div>
      <div class="mt-2 grid grid-cols-2 gap-1 text-[11px] text-slate-700">
        <div>📝 Words: <b>${audit.word_count}</b></div>
        <div>🏷 H1: <b>${audit.h1_count}</b></div>
        <div>📋 Schema: <b>${audit.has_schema_org ? "✓" : "✗"}</b></div>
        <div>🔗 OG: <b>${audit.has_og_title ? "✓" : "✗"}</b></div>
      </div>
      ${audit.issues_critical?.length ? `<div class="mt-2 text-[10px] text-rose-700">⚠ Críticos: ${audit.issues_critical.length}</div>` : ""}
      ${audit.issues_high?.length ? `<div class="text-[10px] text-amber-700">▲ Altos: ${audit.issues_high.length}</div>` : ""}
    </div>`;
}

function priorityColor(p) {
  if (p === "ALTA") return ["bg-rose-100","text-rose-800"];
  if (p === "MEDIA") return ["bg-amber-100","text-amber-800"];
  return ["bg-slate-100","text-slate-700"];
}

function renderResults(data) {
  $("#emptyState").classList.add("hidden");
  $("#loadingState").classList.add("hidden");
  $("#resultsState").classList.remove("hidden");

  const rec = data.recomendaciones || {};
  const llm = data.llm || {};
  const audits = data.audits || {};

  let auditCards = '<div class="grid grid-cols-1 md:grid-cols-2 gap-2">';
  auditCards += renderAuditCard("SERFINANZA", audits.serfinanza);
  (audits.competidores || []).forEach((c, i) => {
    auditCards += renderAuditCard("COMPETIDOR " + (i+1), c);
  });
  auditCards += "</div>";

  const brechas = (rec.brechas_vs_competencia || []).map(b => `
    <li class="text-xs"><b>${escape(b.brecha || "")}</b>
      <span class="text-slate-500">— ${escape(b.competidor_que_lo_hace_mejor || "")}</span>
      <div class="text-slate-600 text-[11px]">${escape(b.evidencia || "")}</div>
    </li>`).join("");

  const recItems = (rec.recomendaciones_prioritarias || []).map(r => {
    const [bg, fg] = priorityColor(r.prioridad);
    return `
      <div class="border border-slate-200 rounded-lg p-3 mb-2">
        <div class="flex items-center gap-2 mb-1">
          <span class="pill ${bg} ${fg}">${escape(r.prioridad || "")}</span>
          <span class="pill bg-slate-100 text-slate-700">${escape(r.categoria || "")}</span>
        </div>
        <div class="font-semibold text-sm">${escape(r.titulo || "")}</div>
        <div class="text-xs text-slate-700 mt-1">${escape(r.descripcion || "")}</div>
        <div class="text-[11px] text-emerald-700 mt-1">💡 ${escape(r.impacto_estimado || "")}</div>
      </div>`;
  }).join("");

  const contenido = (rec.contenido_sugerido_para_publicar || []).map(c => `
    <div class="border border-slate-200 rounded-lg p-3 mb-2">
      <span class="pill bg-indigo-100 text-indigo-800">${escape(c.tipo || "")}</span>
      <div class="font-semibold text-sm mt-1">${escape(c.titulo || "")}</div>
      <div class="text-xs text-slate-600">${escape(c.razon || "")}</div>
    </div>`).join("");

  $("#resultsState").innerHTML = `
    <div class="bg-white rounded-2xl shadow-sm border border-slate-200 p-4">
      <div class="flex items-center gap-2 flex-wrap">
        <div class="text-[10px] uppercase tracking-wide text-slate-500 font-bold">Modelo IA usado</div>
        <span class="pill bg-emerald-100 text-emerald-800 font-mono">${escape(llm.modelo_usado || "?")}</span>
        ${llm.respondio_json_valido ? '<span class="pill bg-emerald-100 text-emerald-800">JSON válido</span>' : '<span class="pill bg-amber-100 text-amber-800">fallback determinista</span>'}
        <span class="ml-auto text-[10px] text-slate-500">Keyword: <b>${escape(data.keyword)}</b></span>
      </div>
      <div class="text-sm leading-relaxed text-slate-800 mt-3">
        <b>Veredicto:</b> ${escape(rec.veredicto_general || "—")}
      </div>
      ${rec.__warning__ ? `<div class="mt-2 text-[11px] text-amber-700">⚠ ${escape(rec.__warning__)}</div>` : ""}
    </div>

    <div class="bg-white rounded-2xl shadow-sm border border-slate-200 p-4">
      <div class="text-[11px] uppercase tracking-wide text-slate-500 font-bold mb-2">Auditoría comparativa</div>
      ${auditCards}
    </div>

    ${brechas ? `
      <div class="bg-white rounded-2xl shadow-sm border border-slate-200 p-4">
        <div class="text-[11px] uppercase tracking-wide text-slate-500 font-bold mb-2">Brechas vs competencia</div>
        <ul class="list-disc list-inside space-y-2">${brechas}</ul>
      </div>` : ""}

    <div class="bg-white rounded-2xl shadow-sm border border-slate-200 p-4">
      <div class="text-[11px] uppercase tracking-wide text-slate-500 font-bold mb-2">Recomendaciones priorizadas</div>
      ${recItems || '<div class="text-xs text-slate-500">Sin recomendaciones específicas.</div>'}
    </div>

    ${contenido ? `
      <div class="bg-white rounded-2xl shadow-sm border border-slate-200 p-4">
        <div class="text-[11px] uppercase tracking-wide text-slate-500 font-bold mb-2">Contenido sugerido para publicar</div>
        ${contenido}
      </div>` : ""}

    ${rec.schema_markup_recomendado ? `
      <div class="bg-slate-900 text-slate-100 rounded-2xl p-4 text-xs">
        <div class="flex items-center justify-between mb-2">
          <div class="text-emerald-400 uppercase tracking-wide font-bold text-[10px]">Schema.org JSON-LD listo para pegar</div>
          <button id="copySchema" class="text-emerald-300 underline text-[11px]">copiar</button>
        </div>
        <pre class="overflow-x-auto whitespace-pre-wrap font-mono text-[11px]">${escape(rec.schema_markup_recomendado)}</pre>
      </div>` : ""}
  `;

  const copy = document.getElementById("copySchema");
  if (copy) {
    copy.onclick = () => {
      navigator.clipboard.writeText(rec.schema_markup_recomendado || "").then(() => {
        copy.textContent = "✓ copiado";
        setTimeout(() => copy.textContent = "copiar", 1500);
      });
    };
  }
}

$("#btnAnalizar").onclick = async () => {
  const keyword = $("#keyword").value.trim();
  const serfinanzaUrl = $("#serfinanzaUrl").value.trim();
  const competidores = state.competidores.filter(u => u && u.startsWith("http"));
  if (!keyword || !serfinanzaUrl || !competidores.length) {
    alert("Completa keyword, URL de Serfinanza y al menos 1 competidor con http(s)://"); return;
  }

  $("#emptyState").classList.add("hidden");
  $("#resultsState").classList.add("hidden");
  $("#loadingState").classList.remove("hidden");
  $("#loadingMsg").textContent = "Descargando " + (competidores.length + 1) + " sitios y auditándolos…";
  $("#btnAnalizar").disabled = true;
  $("#btnAnalizar").textContent = "Analizando…";

  try {
    const res = await fetch(`${API}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        keyword,
        serfinanza_url: serfinanzaUrl,
        competidores,
      }),
    });
    if (!res.ok) {
      $("#loadingState").classList.add("hidden");
      $("#emptyState").classList.remove("hidden");
      alert("Error: " + (await res.text()));
      return;
    }
    const data = await res.json();
    renderResults(data);
  } catch (e) {
    $("#loadingState").classList.add("hidden");
    $("#emptyState").classList.remove("hidden");
    alert("Error de red: " + e.message);
  } finally {
    $("#btnAnalizar").disabled = false;
    $("#btnAnalizar").textContent = "🎯 Analizar y recomendar mejoras";
  }
};

pintarCompetidores();

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/service-worker.js").catch(() => {});
}
