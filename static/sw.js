/* Life Pause Journal Service Worker: offline-capable app shell and artwork cache. */
const CACHE_NAME = "life-pause-v0.32.2";
const SHELL_ASSETS = [
  "/",
  "/manifest.webmanifest",
  "/static/css/app.css?v=0.32.2",
  "/static/js/offline.js?v=0.32.2",
  "/static/js/mysword-offline.js?v=0.32.2",
  "/static/js/vendor/sql-wasm.js",
  "/static/js/vendor/sql-wasm.wasm",
  "/static/js/neon-realtime.bundle.js?v=0.32.2",
  "/static/js/app.js?v=0.32.2",
  "/static/assets/art/icon.svg",
  "/static/assets/art/origami_dawn.jpg",
  "/static/assets/art/kinetic_ink.jpg",
  "/static/assets/art/prism_horizon.jpg",
  "/static/assets/art/luminous_contour.jpg",
  "/static/assets/art/sunlit_botanical.jpg",
  "/static/assets/art/coastal_horizon.jpg",
  "/static/assets/art/golden_desert.jpg",
  "/static/assets/art/emerald_meadow.jpg",
  "/static/assets/art/midnight_nebula.jpg",
  "/static/assets/art/editorial_terrazzo.jpg"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.startsWith("/api/") || event.request.method !== "GET") {
    return;
  }
  if (url.pathname.startsWith("/static/assets/art/")) {
    event.respondWith(
      caches.match(event.request).then((cached) =>
        cached || fetch(event.request).then((res) => {
          if (res.ok) {
            const clone = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }
          return res;
        })
      )
    );
    return;
  }
  event.respondWith(
    fetch(event.request)
      .then((res) => {
        if (res.ok) {
          const clone = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
        }
        return res;
      })
      .catch(() => caches.match(event.request).then((hit) => hit || caches.match("/")))
  );
});
