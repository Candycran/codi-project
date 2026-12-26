/* Codi service worker: caches the app shell and static files for offline and PWA use. */

const CACHE_NAME = 'codi-shell-v6';
const SHELL = [
  '/',
  '/manifest.webmanifest',
  '/static/css/codi.css',
  '/static/theme.js',
  '/static/js/api.js',
  '/static/js/views.js',
  '/static/js/voice.js',
  '/static/js/app.js',
  '/static/assets/orb.png',
  '/static/assets/icon-192.png',
  '/static/assets/icon-512.png',
  '/static/assets/icon-maskable-512.png',
];

// Cross-origin assets Codi may cache: the Tailwind CDN script and Google Fonts.
const CACHEABLE_HOSTS = new Set(['cdn.tailwindcss.com', 'fonts.googleapis.com', 'fonts.gstatic.com']);
const MAX_RUNTIME_ENTRIES = 80;

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(SHELL.map((url) => new Request(url, { cache: 'reload' }))))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

async function putInCache(request, response) {
  const cache = await caches.open(CACHE_NAME);
  await cache.put(request, response);
  const keys = await cache.keys();
  if (keys.length > MAX_RUNTIME_ENTRIES) {
    await cache.delete(keys[0]);
  }
}

function updateCache(event, request, response) {
  if (!response) return;
  event.waitUntil(putInCache(request, response.clone()).catch(() => {}));
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);

  // Same-origin traffic: never cache API calls or WebSocket upgrades.
  if (url.origin === self.location.origin) {
    if (url.pathname.startsWith('/api/') || url.pathname === '/ws') return;

    if (request.mode === 'navigate') {
      event.respondWith(
        fetch(request)
          .then((response) => {
            if (url.pathname === '/' && response && response.ok) {
              updateCache(event, '/', response.clone());
            }
            return response;
          })
          .catch(() => caches.match('/').then((cached) => cached || Response.error()))
      );
      return;
    }

    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok) updateCache(event, request, response);
          return response;
        })
        .catch(() => caches.match(request).then((cached) => cached || Response.error()))
    );
    return;
  }

  // Other cross-origin requests are not cached at all.
  if (!CACHEABLE_HOSTS.has(url.hostname)) return;

  // CDN scripts and fonts: cache-first with a network fallback.
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached;
      return fetch(request)
        .then((response) => {
          if (response && (response.ok || response.type === 'opaque')) updateCache(event, request, response);
          return response;
        })
        .catch(() => cached || Response.error());
    })
  );
});
