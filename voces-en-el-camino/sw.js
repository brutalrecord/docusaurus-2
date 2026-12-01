// App instalable de Voces en el Camino TV.
// Guarda la página y sus imágenes para que la app abra rápido y sin conexión.
// Los vídeos siguen viniendo de YouTube, así que necesitan internet.
var CACHE = 'voces-v2';
var SHELL = ['./', './index.html', './manifest.webmanifest', './catalogo.json',
  './icons/icon-192.png', './icons/icon-512.png', './icons/apple-touch-icon.png', './icons/favicon-32.png'];

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) {
    return Promise.all(SHELL.map(function (u) { return c.add(u).catch(function () {}); }));
  }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k.indexOf('voces-') === 0 && k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

function fromNetwork(req) {
  return fetch(req).then(function (res) {
    if (res && res.ok && res.type === 'basic') {
      var copy = res.clone();
      caches.open(CACHE).then(function (c) { c.put(req, copy); });
    }
    return res;
  });
}

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // YouTube, fuentes, etc.: el navegador se encarga
  // Las otras webs del repositorio tienen su propia app
  if (url.pathname.indexOf('/luz-en-el-camino/') >= 0 || url.pathname.indexOf('/voz-con-propositos/') >= 0) return;
  var isPage = req.mode === 'navigate' || /\.(html|json|webmanifest)$/.test(url.pathname) || url.pathname.slice(-1) === '/';
  if (isPage) {
    // Primero internet (para ver lo último); si no hay conexión, la copia guardada
    e.respondWith(fromNetwork(req).catch(function () {
      return caches.match(req, { ignoreSearch: true }).then(function (r) { return r || caches.match('./index.html'); });
    }));
  } else {
    // Imágenes e iconos: primero la copia guardada
    e.respondWith(caches.match(req).then(function (r) { return r || fromNetwork(req); }));
  }
});
