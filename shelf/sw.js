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

// Precache one file at a time. Adding the whole list at once is all or nothing:
// a single missing file used to leave the cache empty and say nothing, which is
// how two absent fonts went unnoticed. A miss now costs that file only, and the
// names of what was missed are printed where a person can find them.
self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(SHELL).then(async (c) => {
      const results = await Promise.allSettled(SHELL_FILES.map(f => c.add(f)));
      const missed = SHELL_FILES.filter((f, i) => results[i].status === 'rejected');
      if (missed.length) console.warn('waqt: precache missed ' + missed.join(', '));
    }).catch(err => console.warn('waqt: precache failed', err))
  );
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

// The shelf itself asks the network first and falls back to the copy on the phone,
// so a new shelf.js or player.js is live the next time he opens it. A saved book
// still answers from the phone: that is the part that has to work with the radio off.
// If the network is slow, the phone's copy answers after a moment instead of a wait.
function freshFirst(req) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (v) => { if (!settled) { settled = true; resolve(v); } };
    // the address of a page carries what it is showing (player.html?book=...), while
    // the phone holds the page itself: match on the file, not on the query
    const fromPhone = () => caches.match(req, { ignoreSearch: true }).then(hit => { if (hit) finish(hit); return hit; });
    const timer = setTimeout(fromPhone, 1200);
    fetch(req).then(res => {
      clearTimeout(timer);
      if (res && res.ok && res.status === 200) {
        const copy = res.clone();
        // file it under the file's own address, so opening the player for ten
        // different books does not leave ten copies of player.html on the phone
        const key = req.url.split('?')[0].split('#')[0];
        caches.open(SHELL).then(c => c.put(key, copy)).catch(() => {});
      }
      finish(res);
    }).catch(() => {
      clearTimeout(timer);
      fromPhone().then(hit => { if (!hit) finish(new Response('', { status: 504, statusText: 'Offline' })); });
    });
  });
}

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

  e.respondWith(freshFirst(req));
});
