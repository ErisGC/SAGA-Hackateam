/* SAGA — Recomendador de productos (AI Matching Engine front-end). */

const API = "/api/v1";
const $ = (s) => document.querySelector(s);
const escape = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const money = (n) => "$" + Number(n || 0).toLocaleString("es-CO");

// Mostrar valor del slider en vivo
$("#sensibilidad").addEventListener("input", () => {
  $("#sensLabel").textContent = parseFloat($("#sensibilidad").value).toFixed(1);
});

async function recomendar() {
  const payload = {
    ingresos_mensuales: Number($("#ingresos").value || 0),
    intent: $("#intent").value,
    segmento: $("#segmento").value,
    sensibilidad_precio: parseFloat($("#sensibilidad").value),
    es_independiente: $("#esIndependiente").checked,
  };

  $("#btnRecom").disabled = true;
  $("#btnRecom").textContent = "Calculando…";
  try {
    const res = await fetch(`${API}/funnel/recommend-direct`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      $("#resultEmpty").textContent = "❌ Error: " + (await res.text());
      $("#resultEmpty").classList.remove("hidden");
      return;
    }
    const data = await res.json();
    renderResult(data);
    renderAlternativas(data.alternativas || []);
  } catch (e) {
    $("#resultEmpty").textContent = "❌ Error de red: " + e.message;
    $("#resultEmpty").classList.remove("hidden");
  } finally {
    $("#btnRecom").disabled = false;
    $("#btnRecom").textContent = "🎯 Recomendar producto";
  }
}

function pillByProductId(pid) {
  if (pid.startsWith("CREDITO") || pid === "MICROCREDITO_INDEPENDIENTES") return ['bg-rose-100','text-rose-800','Crédito'];
  if (pid.startsWith("TARJETA")) return ['bg-indigo-100','text-indigo-800','Tarjeta'];
  if (pid.startsWith("SUPER_CDT") || pid === "CDT") return ['bg-emerald-100','text-emerald-800','Inversión'];
  return ['bg-slate-100','text-slate-800','Producto'];
}

function renderResult(data) {
  $("#resultEmpty").classList.add("hidden");
  $("#resultBody").classList.remove("hidden");

  const r = data.recomendacion_principal;
  const [bg, fg, label] = pillByProductId(r.producto_id);
  const aptoBadge = r.apto
    ? '<span class="pill bg-emerald-100 text-emerald-800">✓ cliente apto</span>'
    : '<span class="pill bg-rose-100 text-rose-800">⚠ no apto por ingresos</span>';
  const cuotaTxt = r.cuota_manejo_cop > 0
    ? `<div class="text-sm"><b>Cuota de manejo:</b> ${money(r.cuota_manejo_cop)} / mes</div>`
    : '<div class="text-sm"><b>Cuota de manejo:</b> sin cuota</div>';

  $("#resultBody").innerHTML = `
    <div class="flex items-center gap-2 flex-wrap">
      <span class="pill ${bg} ${fg}">${label}</span>
      ${aptoBadge}
      <span class="text-[10px] text-slate-500 ml-auto font-mono">${escape(r.producto_id)}</span>
    </div>
    <h2 class="text-2xl font-bold mt-2">${escape(r.nombre)}</h2>
    <p class="text-sm text-slate-700 mt-1">${escape(r.descripcion)}</p>
    <div class="mt-3 bg-slate-50 rounded-lg p-3 text-sm">
      <div><b>Ventaja diferencial:</b> ${escape(r.ventaja_diferencial)}</div>
      ${cuotaTxt}
      <div class="text-sm"><b>Mínimo de ingresos:</b> ${money(r.perfil_min_ingresos)}</div>
    </div>
    <div class="mt-3 text-xs">
      <div class="text-slate-700"><b>Razonamiento del matching:</b> ${escape(data.razonamiento_matching)}</div>
      <div class="text-slate-700 mt-1"><b>Evaluación de aptitud:</b> ${escape(data.razonamiento_aptitud)}</div>
    </div>
    <div class="mt-3 flex gap-2">
      <button id="btnEnviarWhatsapp" class="bg-emerald-600 text-white px-3 py-1.5 rounded-lg text-xs font-semibold">📲 Generar mensaje para WhatsApp</button>
      <button id="btnCopiar" class="border border-slate-300 px-3 py-1.5 rounded-lg text-xs">Copiar info</button>
    </div>
    <div id="msgPreview" class="hidden mt-3 p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-slate-800 whitespace-pre-wrap"></div>
  `;

  $("#btnEnviarWhatsapp").onclick = () => {
    const msg = `Hola, le tenemos una recomendación de Banco Serfinanza:\n\n` +
                `📦 *${r.nombre}*\n${r.descripcion}\n\n` +
                `✨ Beneficio principal: ${r.ventaja_diferencial}\n` +
                (r.cuota_manejo_cop > 0 ? `💰 Cuota de manejo: ${money(r.cuota_manejo_cop)} / mes\n` : `💰 Sin cuota de manejo\n`) +
                `\n¿Le gustaría que un asesor le ayude con el siguiente paso?`;
    $("#msgPreview").textContent = msg;
    $("#msgPreview").classList.remove("hidden");
  };
  $("#btnCopiar").onclick = () => {
    const txt = `${r.nombre} (${r.producto_id})\n${r.descripcion}\nVentaja: ${r.ventaja_diferencial}\nCuota: ${money(r.cuota_manejo_cop)}/mes\nMín ingresos: ${money(r.perfil_min_ingresos)}\nMatching: ${data.razonamiento_matching}\nAptitud: ${data.razonamiento_aptitud}`;
    navigator.clipboard.writeText(txt).then(() => {
      $("#btnCopiar").textContent = "✓ copiado";
      setTimeout(() => { $("#btnCopiar").textContent = "Copiar info"; }, 1500);
    });
  };
}

function renderAlternativas(alts) {
  if (!alts.length) {
    $("#altPanel").classList.add("hidden");
    return;
  }
  $("#altPanel").classList.remove("hidden");
  $("#altList").innerHTML = alts.map(a => {
    const [bg, fg, label] = pillByProductId(a.producto_id);
    return `
      <div class="prod-card border border-slate-200 rounded-xl p-3">
        <span class="pill ${bg} ${fg}">${label}</span>
        <div class="font-bold mt-1 text-sm">${escape(a.nombre)}</div>
        <div class="text-xs text-slate-600 mt-0.5">${escape(a.descripcion)}</div>
        <div class="mt-2 text-[11px] text-slate-700">${escape(a.ventaja_diferencial)}</div>
        <div class="mt-1 text-[11px] text-slate-500">Cuota: ${a.cuota_manejo_cop > 0 ? money(a.cuota_manejo_cop) + "/mes" : "sin cuota"}</div>
      </div>`;
  }).join("");
}

async function cargarCatalogo() {
  try {
    const res = await fetch(`${API}/funnel/catalogo`);
    const data = await res.json();
    $("#catalogoList").innerHTML = (data.productos || []).map(p => {
      const [bg, fg, label] = pillByProductId(p.producto_id);
      return `
        <div class="border border-slate-200 rounded-lg p-3 text-xs">
          <div class="flex items-center justify-between">
            <span class="pill ${bg} ${fg}">${label}</span>
            <span class="text-[10px] text-slate-500 font-mono">${escape(p.producto_id)}</span>
          </div>
          <div class="font-bold mt-1 text-sm">${escape(p.nombre)}</div>
          <div class="text-slate-600 mt-0.5">${escape(p.descripcion)}</div>
          <div class="text-slate-500 mt-1">Cuota ${p.cuota_manejo_cop > 0 ? money(p.cuota_manejo_cop) : "$0"} · Mín ingresos ${money(p.perfil_min_ingresos)}</div>
        </div>`;
    }).join("");
  } catch (e) {
    console.warn("[catalogo]", e);
  }
}

$("#btnRecom").addEventListener("click", recomendar);

(async () => {
  await cargarCatalogo();
})();

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/service-worker.js").catch(() => {});
}
