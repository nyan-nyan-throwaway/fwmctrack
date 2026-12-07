/* Offline cache for the app shell. Bump VERSION when you change files. */
const VERSION = 'fwmc-v10';
const SHELL = [
  './', './index.html', './style.css', './manifest.webmanifest',
  './js/store.js', './js/holodex.js', './js/sync.js', './js/app.js',
  './icons/icon-192.png', './icons/icon-512.png', './icons/apple-touch-icon.png',
   "./assets/sprites/fuwa_bounce.webp",   "./assets/sprites/fuwa_excited.webp",   "./assets/sprites/fuwa_idle.webp",   "./assets/sprites/fuwa_sit.webp",   "./assets/sprites/fuwa_sleepy.webp",   "./assets/sprites/fuwa_wag.webp",   "./assets/sprites/fuwa_wave.webp",   "./assets/sprites/moco_bounce.webp",   "./assets/sprites/moco_excited.webp",   "./assets/sprites/moco_idle.webp",   "./assets/sprites/moco_sit.webp",   "./assets/sprites/moco_sleepy.webp",   "./assets/sprites/moco_wag.webp",   "./assets/sprites/moco_wave.webp", 
];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(VERSION).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== VERSION).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return; // Holodex & thumbnails go straight to network
  // network first so updates show up right away; the cache is only the offline fallback
  e.respondWith(
    fetch(e.request, { cache: 'no-cache' }).then(res => {
      if (res.ok) { const copy = res.clone(); caches.open(VERSION).then(c => c.put(e.request, copy)); }
      return res;
    }).catch(() => caches.match(e.request, { ignoreSearch: true }))
  );
});
