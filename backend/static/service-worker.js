/* SAGA Service Worker — v3 (limpieza forzada)
 *
 * v3 ESTRATEGIA: el SW se vuelve un proxy transparente. NO cachea HTML ni JS de
 * negocio para que el demo siempre cargue la última versión.
 *
 * Solo cachea: manifest.json, icon.svg, librerías CDN (resources externos no se
 * tocan porque ya son immutable por defecto).
 *
 * Al instalarse v3, BORRA todas las cachés viejas (v1, v2) y toma control
 * inmediato vía skipWaiting + clients.claim, de forma que pestañas abiertas
 * reciban la nueva versión sin tener que cerrarlas.
 */
const CACHE_VERSION = "saga-v3-no-cache";

self.addEventListener("install", (ev) => {
  // Tomamos control de inmediato, sin esperar a que se cierren pestañas
  self.skipWaiting();
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil((async () => {
    // BORRAR todas las cachés viejas (v1, v2, cualquier nombre que NO sea el actual)
    const names = await caches.keys();
    await Promise.all(
      names
        .filter((n) => n !== CACHE_VERSION)
        .map((n) => caches.delete(n))
    );
    // Tomar control de todas las pestañas abiertas inmediatamente
    await self.clients.claim();
    // Notificar a los clientes que hay versión nueva para que recarguen
    const clientsList = await self.clients.matchAll({ type: "window" });
    clientsList.forEach((client) => {
      try { client.postMessage({ type: "SAGA_SW_UPDATED", version: CACHE_VERSION }); } catch (e) {}
    });
  })());
});

// Estrategia: SIEMPRE network-first sin cache. Si la red falla, mensaje de offline.
// No cacheamos HTML/JS/CSS porque queremos ver los cambios inmediatamente.
self.addEventListener("fetch", (ev) => {
  const url = new URL(ev.request.url);

  // No interceptar requests cross-origin (CDN Tailwind, Chart.js)
  if (url.origin !== self.location.origin) return;

  // API: pasa directo (no cache)
  if (url.pathname.startsWith("/api/")) {
    return;   // browser maneja sin SW
  }

  // Todo lo demás: network-first sin cache
  ev.respondWith((async () => {
    try {
      const fresh = await fetch(ev.request, { cache: "no-store" });
      return fresh;
    } catch (err) {
      // Sin red: respuesta de fallback minimal
      return new Response(
        "<h1>SAGA · Sin conexión</h1><p>Verifica que el servidor esté corriendo en :8000.</p>",
        { headers: { "content-type": "text/html; charset=utf-8" }, status: 503 }
      );
    }
  })());
});
