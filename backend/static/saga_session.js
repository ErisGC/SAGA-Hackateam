/* SAGA — Sesión global persistente.
 *
 * Una sola fuente de verdad sobre el usuario activo, compartida entre TODAS
 * las vistas vía localStorage + evento "saga:session-changed".
 *
 * API:
 *   await SagaSession.init()              // descarga el catálogo de usuarios una vez
 *   SagaSession.getActiveId()             // string|null
 *   SagaSession.getActiveUser()           // objeto user|null
 *   SagaSession.getAllUsers()             // array
 *   SagaSession.setActive(id)             // cambia, persiste, dispara evento
 *   SagaSession.clear()                   // cierra sesión, vuelve al hub
 *   SagaSession.getRole()                 // "CLIENTE" | "ASESOR" | "ADMIN" | null
 *   SagaSession.onChange(cb)              // cb({newUserId, newUser, role})
 */
(function () {
  const KEY = "saga_active_user_id";
  let users = [];
  let listeners = [];

  async function init() {
    try {
      const res = await fetch("/api/v1/users");
      users = await res.json();
    } catch (e) {
      console.warn("[SagaSession] no se pudo cargar /api/v1/users", e);
      users = [];
    }
    // Notifica a las pestañas hermanas si alguien cambió la sesión
    window.addEventListener("storage", (ev) => {
      if (ev.key === KEY) _fire();
    });
  }

  function getActiveId() {
    return localStorage.getItem(KEY) || null;
  }
  function getActiveUser() {
    const id = getActiveId();
    if (!id) return null;
    return users.find((u) => u.id === id) || null;
  }
  function getAllUsers() {
    return users.slice();
  }
  function getRole() {
    const u = getActiveUser();
    return u ? u.tipo : null;
  }

  function setActive(id) {
    if (id) localStorage.setItem(KEY, id);
    else localStorage.removeItem(KEY);
    _fire();
  }
  function clear() {
    setActive(null);
  }

  function onChange(cb) {
    listeners.push(cb);
  }
  function _fire() {
    const u = getActiveUser();
    const evt = { newUserId: getActiveId(), newUser: u, role: u ? u.tipo : null };
    listeners.forEach((cb) => {
      try { cb(evt); } catch (e) { console.error(e); }
    });
    window.dispatchEvent(new CustomEvent("saga:session-changed", { detail: evt }));
  }

  // Convención de URLs permitidas por rol (para guardar lógica)
  const ROLE_PATHS = {
    CLIENTE: ["/", "/cliente", "/whatsapp-sim"],
    ASESOR: ["/", "/cliente", "/asesor", "/whatsapp-sim", "/marketing", "/brand-intel", "/admin", "/landing", "/recomendador", "/geo-analyzer"],
    ADMIN: ["/", "/cliente", "/asesor", "/whatsapp-sim", "/marketing", "/brand-intel", "/admin", "/landing", "/recomendador", "/geo-analyzer"],
  };
  function canAccess(path) {
    const role = getRole();
    if (!role) return path === "/";   // sin sesión, solo el hub
    const allowed = ROLE_PATHS[role] || [];
    return allowed.includes(path);
  }
  function defaultPathForRole(role) {
    if (role === "ASESOR") return "/asesor";
    if (role === "ADMIN") return "/brand-intel";
    if (role === "CLIENTE") return "/cliente";
    return "/";
  }

  window.SagaSession = {
    init, getActiveId, getActiveUser, getAllUsers, getRole,
    setActive, clear, onChange, canAccess, defaultPathForRole, ROLE_PATHS,
  };
})();
