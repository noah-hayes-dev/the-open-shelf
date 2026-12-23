// Waqt's offline layer. Everything the app needs is on the device already; this keeps
// a copy of whatever the reader has saved so the shelf and the player open with no
// signal at all.

const SHELL = 'waqt-shell-v1';
const BOOKS = 'waqt-books-v1';

const SHELL_FILES = [
  './',
  './index.html',
  './shelf.css',
  './shelf.js',
  './books.json',
  './player.html',
  './player.css',
  './player.js',
  './fonts/inter.woff2',
  './fonts/serif.woff2',
  './manifest.json',
  './icon-192.png',
  './icon-512.png',
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(SHELL_FILES)).catch(() => {}));
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(
      keys.filter(k => k !== SHELL && k !== BOOKS).map(k => caches.delete(k))
    )).then(() => self.clients.claim())
  );
});

// cache first: a saved book must play with the radio off, and a fresh copy can wait
// until the next save
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  // Skipping to the middle of a chapter asks for a byte range. Those must reach the
  // network or the saved copy, never be stored as if they were the whole file.
  if (req.headers.has('range')) return;

  // Book files belong to the save button, which files them once, under BOOKS.
  // Storing them a second time here would double what the phone has to hold.
  if (/\/(demo|private|books)\//.test(url.pathname)) {
    e.respondWith(caches.match(req).then(hit => hit || fetch(req)));
    return;
  }

  e.respondWith(
    caches.match(req).then(hit => hit || fetch(req).then(res => {
      if (res.ok && res.status === 200) {
        const copy = res.clone();
        caches.open(SHELL).then(c => c.put(req, copy)).catch(() => {});
      }
      return res;
    }).catch(() => hit))
  );
});
