// Service worker da ASTRA: guarda a "casca" da interface para abrir rápido como app.
// As conversas e o acervo (/api) sempre vão direto ao servidor, nunca ficam guardados.
// Os arquivos do React (/web/assets/...) têm um código no nome que muda a cada versão:
// eles entram no cache na primeira vez que a página os pede.
const CACHE = "astra-v0.5.0";
const CASCA = ["/", "/tv", "/manifest.webmanifest", "/web/icones/icone-192.png", "/web/icones/icone-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CASCA)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((nomes) => Promise.all(nomes.filter((n) => n !== CACHE).map((n) => caches.delete(n))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  // rede primeiro (sempre a versão nova); se o PC estiver fora do ar, usa a cópia guardada
  e.respondWith(
    fetch(e.request)
      .then((r) => {
        if (r.ok) { const copia = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copia)); }
        return r;
      })
      .catch(() => caches.match(e.request))
  );
});
