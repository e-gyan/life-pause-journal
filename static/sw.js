/* Life Pause Journal Service Worker for swift PWA shell loading. */
const CACHE_NAME = "life-pause-v0.5.0";
const SHELL_ASSETS = [
  "/",
  "/static/css/app.css",
  "/static/js/app.js",
  "/static/assets/art/icon.svg",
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
  if (url.pathname.startsWith("/api/")) {
    return;
  }
  event.respondWith(
    caches.match(event.request).then((cached) => {
      const networkFetch = fetch(event.request)
        .then((res) => {
          if (res.ok && event.request.method === "GET") {
            const clone = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }
          return res;
        })
        .catch(() => cached);
      return cached || networkFetch;
    })
  );
});
