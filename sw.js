// Cross-origin isolation for GitHub Pages (COOP / COEP) + always-fresh HTML/JS so UI updates appear immediately
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", ev => ev.waitUntil(self.clients.claim()));
self.addEventListener("fetch", ev => {
  const r = ev.request;
  if (r.cache === "only-if-cached" && r.mode !== "same-origin") return;
  const isCode = r.mode === "navigate" || r.url.endsWith(".html") || r.url.endsWith(".js") || r.url.endsWith(".json");
  const req = isCode ? new Request(r, { cache: "no-cache" }) : r;
  ev.respondWith(fetch(req).then(res => {
    if (res.status === 0) return res;
    const h = new Headers(res.headers);
    h.set("Cross-Origin-Opener-Policy", "same-origin");
    h.set("Cross-Origin-Embedder-Policy", "require-corp");
    h.set("Cross-Origin-Resource-Policy", "cross-origin");
    return new Response(res.body, { status: res.status, statusText: res.statusText, headers: h });
  }));
});
