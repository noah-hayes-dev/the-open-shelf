// Waqt shelf. Reads books.json, draws the shelf, keeps progress on the device.
// No network, no dependencies: the same rule the rest of Waqt follows.

const STATE_KEY = 'waqt.shelf.v1';

const el = (tag, cls, html) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (html != null) n.innerHTML = html;
  return n;
};

const PLAY = '<svg viewBox="0 0 24 24" width="18" height="18" fill="#fff" aria-hidden="true"><path d="M9 6.6c0-.5.5-.8.9-.5l7 4.9c.4.3.4.8 0 1.1l-7 4.9c-.4.3-.9 0-.9-.5V6.6Z"/></svg>';
const DONE = '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="#0b6b58" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5 9.5 17 19 7.5"/></svg>';
const SAVED = '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="#0b6b58" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5 9.5 17 19 7.5"/></svg>';

const catalogue = {};
const savedList = () => { try { return JSON.parse(localStorage.getItem('waqt.saved') || '[]'); } catch { return []; } };

function minutes(dur) {
  // "1h 31m" | "15m" | "47h 43m" -> minutes
  const m = /^(?:(\d+)h)?\s*(?:(\d+)m)?$/.exec((dur || '').trim());
  if (!m) return 0;
  return (parseInt(m[1] || '0', 10) * 60) + parseInt(m[2] || '0', 10);
}

// how long he has left to listen, not how long the recording runs: at 1.5x the
// last twenty minutes of a book are thirteen of his
function speed() {
  const v = parseFloat(localStorage.getItem('waqt.speed'));
  return v > 0 ? v : 1;
}

function left(dur, progress) {
  const total = minutes(dur);
  // a book whose length is not written down says nothing rather than "0m left"
  if (!total) return '';
  const rem = Math.max(0, Math.round((total * (1 - (progress || 0))) / speed()));
  if (rem >= 60) return `${Math.floor(rem / 60)}h ${String(rem % 60).padStart(2, '0')}m left`;
  return `${rem}m left`;
}

function state() {
  try { return JSON.parse(localStorage.getItem(STATE_KEY) || '{}'); } catch { return {}; }
}

function save(s) {
  try { localStorage.setItem(STATE_KEY, JSON.stringify(s)); } catch {}
}

function openBook(slug, play) {
  const b = catalogue[slug];
  if (b && b.path) {
    const s = state();
    s.last = slug;
    save(s);
    // the card at the top of the shelf has a play triangle on it, so it plays
    location.href = `./player.html?book=${encodeURIComponent(b.path)}${play ? '&play=1' : ''}`;
    return;
  }
  // nothing recorded yet: say so, rather than doing nothing at all
  notRecorded(b);
}

let soon = null;
function notRecorded(b) {
  if (soon) soon.remove();
  const wrap = el('div', 'soon-wrap');
  const card = el('div', 'soon-card');
  card.append(
    el('div', 'soon-t', b ? b.title : 'This book'),
    el('div', 'soon-s', 'Not recorded yet. It is on the list.')
  );
  const close = el('button', 'soon-x', 'Close');
  close.type = 'button';
  close.onclick = () => { wrap.remove(); soon = null; };
  card.append(close);
  wrap.append(card);
  wrap.onclick = (e) => { if (e.target === wrap) close.onclick(); };
  document.body.append(wrap);
  soon = wrap;
}

// A shelf of fifty-two is small enough to scroll, but nobody should have to.
// The icon opens one line, and typing narrows the shelf as he types.
function wireFind(books) {
  const bar = document.getElementById('findBar');
  const input = document.getElementById('findInput');
  const btn = document.getElementById('searchBtn');
  const count = document.getElementById('shelfCount');
  let noHit = null;

  const savedBtn = document.getElementById('offlineBtn');
  let onlySaved = false;

  const apply = () => {
    const q = input.value.trim().toLowerCase();
    let shown = 0;
    for (const cell of document.querySelectorAll('.book')) {
      const hit = (!q || (cell.dataset.find || '').includes(q))
        && (!onlySaved || cell.dataset.saved === '1');
      cell.style.display = hit ? '' : 'none';
      if (hit) shown++;
    }
    count.textContent = (q || onlySaved) ? `${shown} of ${books.length}` : String(books.length);
    // his own band narrows the same way, and steps out of the way when nothing in it matches
    const band = document.getElementById('mine');
    if (band) {
      let inBand = 0;
      for (const c of band.querySelectorAll('.book')) if (c.style.display !== 'none') inBand++;
      band.style.display = q && !inBand ? 'none' : '';
      const cnt = band.querySelector('.count');
      if (cnt) cnt.textContent = q ? String(inBand) : String(band.querySelectorAll('.book').length);
    }
    if (q && !shown) {
      if (!noHit) {
        noHit = el('p', 'no-hit', 'Nothing on this shelf matches that.');
        document.querySelector('main').append(noHit);
      }
    } else if (noHit) { noHit.remove(); noHit = null; }
  };

  const open = (on) => {
    bar.hidden = !on;
    btn.setAttribute('aria-expanded', String(on));
    if (on) { input.focus(); } else { input.value = ''; apply(); input.blur(); }
  };

  // the badge counts what is on the phone; tapping it shows just those
  if (savedBtn) {
    savedBtn.onclick = () => {
      onlySaved = !onlySaved;
      savedBtn.classList.toggle('on', onlySaved);
      savedBtn.setAttribute('aria-pressed', String(onlySaved));
      apply();
    };
  }

  btn.onclick = () => open(bar.hidden);
  input.addEventListener('input', apply);
  input.addEventListener('keydown', (e) => { if (e.key === 'Escape') open(false); });
}

function shelfNote(msg, retry) {
  const note = document.getElementById('shelfNote');
  if (!note) return;
  if (!msg) { note.remove(); return; }
  note.textContent = msg;
  if (retry) {
    const b = el('button', null, 'Try again');
    b.type = 'button';
    b.onclick = () => location.reload();
    note.append(document.createElement('br'), b);
  }
}

async function main() {
  let books;
  try {
    const res = await fetch('./books.json');
    if (!res.ok) throw new Error(String(res.status));
    books = await res.json();
  } catch {
    // the one time this happens is a first visit with no signal: say so in words
    // he can act on instead of leaving a white page
    shelfNote('The shelf needs the connection once. After that it opens with no signal.', true);
    return;
  }
  if (!Array.isArray(books) || !books.length) {
    shelfNote('The shelf is empty. That is not right, so nothing has been touched.');
    return;
  }
  const s = state();
  wireFind(books);
  shelfNote('');
  for (const b of books) catalogue[b.slug] = b;

  // progress seeded by the shelf file until this device has its own
  const progressOf = (b) => (s.progress && b.slug in s.progress) ? s.progress[b.slug] : b.progress;

  // the badge counts what is actually on this phone, not what could be
  const onPhone = new Set(savedList());
  // books he has heard to the end, so the shelf can say so instead of quietly
  // looking untouched
  const finished = new Set(Object.keys(s.done || {}));
  const btn = document.getElementById('offlineBtn');
  document.getElementById('offlineCount').textContent = String(onPhone.size);
  btn.style.display = onPhone.size ? 'inline-flex' : 'none';
  document.getElementById('shelfCount').textContent = String(books.length);

  // ---- continue card ----
  const started = books
    .map(b => ({ b, p: progressOf(b) }))
    .filter(x => x.p != null && x.p > 0.01 && x.p < 0.995)
    .sort((a, b) => b.p - a.p);

  const card = document.getElementById('continueCard');
  if (started.length) {
    // the one he had open a moment ago, when that is still unfinished; otherwise
    // the one he is furthest into
    const last = started.find(x => x.b.slug === s.last);
    const { b, p } = last || started[0];
    card.innerHTML = '';
    card.append(
      Object.assign(el('img', 'c-cover'), { src: b.cover, alt: '' }),
      (() => {
        const body = el('div', 'c-body');
        body.append(
          el('div', 'c-label', 'Continue'),
          el('div', 'c-title', b.title),
          el('div', 'c-meta', [b.author, left(b.dur, p)].filter(Boolean).join(' · ')),
          (() => { const bar = el('div', 'c-bar'); bar.append(el('i', null, '')); bar.firstChild.style.width = `${Math.round(p * 100)}%`; return bar; })()
        );
        return body;
      })(),
      (() => { const btn = el('span', 'c-play', PLAY); btn.setAttribute('role', 'button'); btn.setAttribute('aria-label', `Play ${b.title}`); return btn; })()
    );
    card.onclick = () => openBook(b.slug, true);
  } else {
    card.remove();
  }

  // ---- grid ----
  const grid = document.getElementById('grid');
  const frag = document.createDocumentFragment();
  books.forEach((b, i) => {
    const p = progressOf(b);
    const cell = el('button', 'book');
    cell.type = 'button';
    cell.setAttribute('aria-label', `${b.title} by ${b.author}, ${b.dur}${finished.has(b.slug) ? ', finished' : ''}`);

    const cv = el('div', 'cv');
    const img = el('img');
    img.alt = '';
    // the first screenful is fetched at once: nothing above the fold should wait
    // on a lazy-loading decision
    img.loading = i < 6 ? 'eager' : 'lazy';
    img.decoding = 'async';
    // one quiet retry, then a plain card with the book on it, so a dropped
    // request never leaves a hole in the shelf
    let tried = 0;
    img.addEventListener('error', () => {
      if (tried++ === 0) { img.src = `${b.cover}?again=1`; return; }
      img.remove();
      cv.classList.add('nocover');
      cv.append(el('span', 'cv-t', b.title), el('span', 'cv-a', b.author));
    });
    // the listener goes on before the address, so a failure the browser already
    // knows about cannot land before anyone is listening for it
    img.src = b.cover;
    cv.append(img);
    if (p != null && p > 0.01 && p < 0.995) {
      const bar = el('div', 'bar');
      const i = el('i');
      i.style.width = `${Math.round(p * 100)}%`;
      bar.append(i);
      cv.append(bar);
    }
    if (finished.has(b.slug) && !(p != null && p > 0.01 && p < 0.995)) {
      const fin = el('span', 'fin', DONE);
      fin.setAttribute('aria-label', 'Finished');
      cv.append(fin);
    }
    if (onPhone.has(b.slug)) cv.append(el('span', 'off', SAVED));
    if (!b.ready) cell.classList.add('soon');

    cell.append(cv, el('div', 't', b.title), el('div', 'a', b.author));
    cell.id = `b-${b.slug}`;
    cell.dataset.find = `${b.title} ${b.author}`.toLowerCase();
    cell.dataset.saved = onPhone.has(b.slug) ? '1' : '';
    cell.onclick = () => openBook(b.slug);
    frag.append(cell);
  });
  grid.append(frag);

  // ---- his own books, only when the private file is part of this build ----
  let mine = null;
  try {
    const r = await fetch('./private.json', { cache: 'no-store' });
    if (r.ok) mine = await r.json();
  } catch {}
  if (!mine || !Array.isArray(mine.books) || !mine.books.length) return;

  const rule = el('div', 'rule');
  const band = el('section', 'mine');
  band.id = 'mine';
  const head = el('div', 'shelf-head');
  head.innerHTML =
    '<span class="lock" aria-hidden="true"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="4.5" y="10.5" width="15" height="9.5" rx="2.4"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/></svg></span>' +
    '<h2>Yours</h2><span class="pill">Private</span><span class="count">' + mine.books.length + '</span>';
  const pg = el('div', 'grid');
  for (const b of mine.books) {
    catalogue[b.slug] = b;
    const cell = el('button', 'book');
    cell.type = 'button';
    cell.setAttribute('aria-label', `${b.title} by ${b.author}`);
    const cv = el('div', 'cv');
    const img = el('img');
    img.src = b.cover; img.alt = ''; img.loading = 'lazy';
    cv.append(img);
    cell.append(cv, el('div', 't', b.title), el('div', 'a', b.author));
    cell.dataset.find = `${b.title} ${b.author}`.toLowerCase();
    cell.dataset.saved = onPhone.has(b.slug) ? '1' : '';
    cell.onclick = () => openBook(b.slug);
    pg.append(cell);
  }
  band.append(head, pg);
  document.querySelector('main').append(rule, band);
}

main();
