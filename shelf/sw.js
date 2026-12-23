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

// A saved file answers a byte range out of what is already on the phone: cut the
// stored copy, say which bytes these are, and the audio element carries on as if
// the network had answered. With nothing saved, the request goes where it would
// have gone anyway.
async function rangeFromCache(req, range) {
  const cached = await caches.match(req.url, { ignoreVary: true });
  if (!cached) return fetch(req);
  const buf = await cached.arrayBuffer();
  const size = buf.byteLength;
  const m = /bytes=(\d*)-(\d*)/.exec(range) || [];
  let start = m[1] ? parseInt(m[1], 10) : 0;
  let end = m[2] ? parseInt(m[2], 10) : size - 1;
  if (!isFinite(start) || start < 0 || start >= size) start = 0;
  if (!isFinite(end) || end >= size) end = size - 1;
  if (end < start) end = size - 1;
  const chunk = buf.slice(start, end + 1);
  return new Response(chunk, {
    status: 206,
    statusText: 'Partial Content',
    headers: {
      'Content-Type': cached.headers.get('Content-Type') || 'audio/mpeg',
      'Content-Range': `bytes ${start}-${end}/${size}`,
      'Content-Length': String(chunk.byteLength),
      'Accept-Ranges': 'bytes',
    },
  });
}

// cache first: a saved book must play with the radio off, and a fresh copy can wait
// until the next save
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  // Skipping to the middle of a chapter asks for a byte range. A saved book has to
  // answer those itself, or it stops playing the moment the signal does.
  const range = req.headers.get('range');
  if (range) {
    e.respondWith(rangeFromCache(req, range));
    return;
  }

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
