/* SAGA — Navegación unificada por rol.
 *
 * Auto-mount: cualquier página que incluya este script renderiza un nav
 * coherente con el rol del usuario activo, en el elemento <div id="saga-nav">.
 *
 * Si la página actual NO es accesible al rol activo (ej. cliente intentando
 * entrar a /brand-intel), redirige automáticamente al hub.
 */
(function () {
  const NAV_MOUNT_ID = "saga-nav";

  // Definición de items por rol (orden = orden visual)
  const ITEMS = {
    CLIENTE: [
      { path: "/", label: "Mi banco", icon: "💬" },
      { path: "/whatsapp-sim", label: "WhatsApp", icon: "📱" },
    ],
    ASESOR: [
      { path: "/asesor", label: "Cockpit", icon: "👤" },
      { path: "/recomendador", label: "Recomendador", icon: "💼" },
      { path: "/marketing", label: "Marketing", icon: "📊" },
      { path: "/brand-intel", label: "Brand Intel", icon: "🌙" },
      { path: "/geo-analyzer", label: "GEO Analyzer", icon: "🌐" },
      { path: "/admin", label: "Cumplimiento", icon: "🔐" },
      { path: "/", label: "Vista cliente", icon: "👀", subtle: true },
    ],
    ADMIN: [
      { path: "/brand-intel", label: "Brand Intel", icon: "🌙" },
      { path: "/geo-analyzer", label: "GEO Analyzer", icon: "🌐" },
      { path: "/marketing", label: "Marketing", icon: "📊" },
      { path: "/recomendador", label: "Recomendador", icon: "💼" },
      { path: "/admin", label: "Cumplimiento", icon: "🔐" },
      { path: "/asesor", label: "Cockpit asesor", icon: "👤", subtle: true },
      { path: "/", label: "Vista cliente", icon: "👀", subtle: true },
    ],
  };

  function _isCurrent(path) {
    const here = location.pathname.replace(/\/$/, "") || "/";
    const p = path.replace(/\/$/, "") || "/";
    return here === p;
  }

  function _renderHeader(role, user, items) {
    const here = location.pathname;
    const dotColor = role === "ADMIN" ? "bg-amber-400" : role === "ASESOR" ? "bg-emerald-400" : "bg-sky-400";
    const tag = !role ? "Hub" :
                role === "ADMIN" ? "👑 Administrador" :
                role === "ASESOR" ? "👤 Asesor del banco" :
                "💬 Cliente";
    const navHtml = (items || []).map((it) => {
      const active = _isCurrent(it.path);
      const cls = active
        ? "px-3 py-1.5 rounded-lg bg-white/20 text-white text-sm font-semibold whitespace-nowrap"
        : (it.subtle
            ? "px-3 py-1.5 rounded-lg text-white/60 hover:text-white/100 text-sm whitespace-nowrap"
            : "px-3 py-1.5 rounded-lg text-white/90 hover:bg-white/10 text-sm whitespace-nowrap");
      return `<a href="${it.path}" class="${cls}">${it.icon} ${it.label}</a>`;
    }).join("");

    const userName = user ? user.nombre : "sin sesión";
    return `
      <header class="bg-[#0b2545] text-white sticky top-0 z-40 shadow">
        <div class="max-w-7xl mx-auto px-3 py-2 flex items-center gap-2">
          <a href="/" class="flex items-center gap-2 mr-2 shrink-0">
            <div class="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-400 to-rose-500 grid place-items-center font-black text-[#0b2545] text-sm">S</div>
            <span class="font-bold text-sm hidden sm:inline">SAGA</span>
          </a>
          <div class="hidden sm:flex items-center gap-1 overflow-x-auto flex-1">${navHtml}</div>
          <div class="ml-auto flex items-center gap-2 shrink-0">
            <div class="hidden md:flex flex-col items-end text-[10px] leading-tight">
              <span class="opacity-70">${tag}</span>
              <span class="font-semibold">${_escape(userName)}</span>
            </div>
            <span class="inline-block w-2 h-2 rounded-full ${dotColor}"></span>
            <button id="sagaSwitcherBtn" class="text-white/90 hover:text-white text-[11px] underline">cambiar</button>
            ${user ? `<button id="sagaLogoutBtn" class="text-white/70 hover:text-white text-[11px]" title="Cerrar sesión">✕</button>` : ""}
          </div>
        </div>
        <!-- Nav mobile -->
        <div class="sm:hidden border-t border-white/10 px-2 py-1 flex gap-1 overflow-x-auto">${navHtml}</div>
      </header>

      <!-- Modal selector -->
      <div id="sagaSwitcherModal" class="hidden fixed inset-0 bg-black/50 z-50 grid place-items-center px-4">
        <div class="bg-white rounded-2xl max-w-md w-full shadow-xl overflow-hidden">
          <div class="px-5 py-3 border-b">
            <div class="text-xs text-slate-500 uppercase tracking-wide font-semibold">Cambiar de usuario</div>
            <div class="text-base font-bold mt-0.5">¿Como quién quieres entrar?</div>
          </div>
          <div id="sagaSwitcherList" class="max-h-[60vh] overflow-y-auto"></div>
          <div class="px-5 py-3 bg-slate-50 flex justify-end">
            <button id="sagaSwitcherClose" class="px-3 py-1.5 text-sm rounded-lg border border-slate-300">Cancelar</button>
          </div>
        </div>
      </div>
    `;
  }

  function _renderSwitcherList() {
    const all = window.SagaSession.getAllUsers();
    const current = window.SagaSession.getActiveId();
    const groups = {
      CLIENTE: { label: "Clientes (vista cliente)", users: [], icon: "💬", color: "bg-sky-100 text-sky-800" },
      ASESOR: { label: "Asesores del banco", users: [], icon: "👤", color: "bg-emerald-100 text-emerald-800" },
      ADMIN: { label: "Administradores / Marketing", users: [], icon: "👑", color: "bg-amber-100 text-amber-800" },
    };
    all.forEach(u => groups[u.tipo]?.users.push(u));

    return Object.entries(groups).map(([role, g]) => {
      if (!g.users.length) return "";
      const rows = g.users.map(u => {
        const active = u.id === current;
        const meta = u.perfil_tier || u.nivel_experiencia || "—";
        return `
          <button data-uid="${u.id}" class="saga-switch-btn w-full text-left px-4 py-2 hover:bg-slate-50 flex items-center gap-3 ${active ? 'bg-emerald-50' : ''}">
            <span class="text-lg">${g.icon}</span>
            <div class="flex-1">
              <div class="text-sm font-semibold">${_escape(u.nombre)}</div>
              <div class="text-[10px] text-slate-500">${_escape(u.ciudad || '')} · ${_escape(meta)}</div>
            </div>
            ${active ? '<span class="text-emerald-700 text-xs">✓ activo</span>' : ''}
          </button>`;
      }).join("");
      return `
        <div class="border-b border-slate-100">
          <div class="px-4 py-1.5 text-[10px] uppercase tracking-wide text-slate-500 font-bold bg-slate-50">${g.label}</div>
          ${rows}
        </div>`;
    }).join("");
  }

  function _bindSwitcher() {
    const btn = document.getElementById("sagaSwitcherBtn");
    const modal = document.getElementById("sagaSwitcherModal");
    const list = document.getElementById("sagaSwitcherList");
    const closeBtn = document.getElementById("sagaSwitcherClose");
    const logoutBtn = document.getElementById("sagaLogoutBtn");
    if (!btn || !modal || !list || !closeBtn) return;

    btn.onclick = () => {
      list.innerHTML = _renderSwitcherList();
      list.querySelectorAll(".saga-switch-btn").forEach(b => {
        b.onclick = () => {
          const uid = b.dataset.uid;
          window.SagaSession.setActive(uid);
          modal.classList.add("hidden");
          // Si el rol nuevo NO puede ver esta página, redirige a su default
          if (!window.SagaSession.canAccess(location.pathname)) {
            const dest = window.SagaSession.defaultPathForRole(window.SagaSession.getRole());
            location.href = dest;
          } else {
            location.reload();
          }
        };
      });
      modal.classList.remove("hidden");
    };
    closeBtn.onclick = () => modal.classList.add("hidden");
    if (logoutBtn) {
      logoutBtn.onclick = () => {
        if (confirm("¿Cerrar sesión? Volverás a la pantalla de inicio.")) {
          window.SagaSession.clear();
          location.href = "/";
        }
      };
    }
  }

  function _escape(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) =>
      ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
  }

  async function mount() {
    const target = document.getElementById(NAV_MOUNT_ID);
    if (!target) return;   // página no usa nav unificado

    await window.SagaSession.init();
    const role = window.SagaSession.getRole();
    const user = window.SagaSession.getActiveUser();

    // Bloqueo previo: si esta página no es accesible para el rol → redirigir
    if (!window.SagaSession.canAccess(location.pathname)) {
      target.innerHTML = `
        <header class="bg-[#0b2545] text-white py-3 px-4 text-center text-sm">
          <span>🔒 Esta vista requiere un perfil ASESOR o ADMIN. </span>
          <a href="/" class="underline font-semibold">Volver al inicio</a>
        </header>
      `;
      // dale 1 segundo y redirige al hub
      setTimeout(() => { location.href = "/"; }, 1500);
      return;
    }

    const items = ITEMS[role] || ITEMS.CLIENTE;
    target.innerHTML = _renderHeader(role, user, items);
    _bindSwitcher();
  }

  // Auto-mount al cargar
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mount);
  } else {
    mount();
  }

  // Expose para que las páginas lo llamen tras async ops si quieren
  window.SagaNav = { mount };
})();
