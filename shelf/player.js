// Waqt player. Plays a book folder and follows the timing that ships with it.
// Nothing here transcribes audio: the cue file is the only source of word timing.
// A private book is played by exactly this code; only who can see it differs.

const q = new URLSearchParams(location.search);
const BOOK = (q.get('book') || 'demo/bartleby').replace(/\/+$/, '');
const START_AT = parseFloat(q.get('t') || '0') || 0;
const AUTOPLAY = q.get('play') === '1';

const $ = (id) => document.getElementById(id);
// a chapter can name its own file, or point at where the recording already lives
const src = (p) => (/^https?:/i.test(p) ? p : `${BOOK}/${p}`);
const audio = $('audio');
const words = $('words');
const inner = $('inner');

let book = null;
let cues = [];
let spans = [];
let active = -1;
let chapter = 0;
let position = 0;   // where we are, in seconds, whether or not audio has loaded yet

const fmt = (s) => {
  if (!isFinite(s) || s < 0) s = 0;
  s = Math.floor(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')}` : `${m}:${String(x).padStart(2, '0')}`;
};

const secs = (t) => {
  const [h, m, s] = t.replace(',', '.').split(':');
  return (+h) * 3600 + (+m) * 60 + parseFloat(s);
};

const duration = () =>
  audio.duration || (book && book.chapters[chapter] && book.chapters[chapter].seconds) || 0;

function parseVTT(text) {
  const out = [];
  for (const block of text.replace(/\r/g, '').split(/\n{2,}/)) {
    const lines = block.split('\n').filter(Boolean);
    if (!lines.length) continue;
    const ti = lines.findIndex(l => l.includes('-->'));
    if (ti < 0) continue;
    const [a, b] = lines[ti].split('-->').map(s => s.trim().split(/\s+/)[0]);
    const id = ti > 0 ? lines[0] : '';
    const m = /^p(\d+)/.exec(id);
    out.push({
      start: secs(a),
      end: secs(b),
      text: lines.slice(ti + 1).join(' ').trim(),
      p: m ? +m[1] : out.length,
    });
  }
  return out;
}

function paintWords() {
  inner.innerHTML = '';
  spans = [];
  words.classList.remove('manual');
  words.classList.remove('bare');
  document.querySelector('.player').classList.remove('bare');
  inner.style.transform = '';
  let p = null, n = -1;
  for (const c of cues) {
    if (c.p !== n) { p = document.createElement('p'); inner.append(p); n = c.p; }
    const s = document.createElement('span');
    s.className = 's';
    s.textContent = c.text + ' ';
    p.append(s);
    spans.push(s);
  }
}

// No cue file yet: show the words, and do not pretend to know where the voice is.
function paintText(text) {
  inner.innerHTML = '';
  spans = [];
  active = -1;
  words.classList.add('manual');
  inner.style.transform = '';
  for (const para of text.split(/\n\s*\n/)) {
    const t = para.trim();
    if (!t) continue;
    const p = document.createElement('p');
    p.textContent = t;
    inner.append(p);
  }
}

function setActive(i) {
  if (i === active) return;
  const first = active === -1;
  if (spans[active]) spans[active].className = 's done';
  active = i;
  const s = spans[i];
  if (!s) return;
  s.className = 's on';
  const h = words.clientHeight;
  let y = s.offsetTop - h * 0.34;
  const max = Math.max(0, inner.scrollHeight - h + 28);
  y = Math.max(0, Math.min(y, max));
  if (first) {
    // the first placement is where we already are, so it must not slide
    inner.style.transition = 'none';
    inner.style.transform = `translateY(${-y}px)`;
    requestAnimationFrame(() => { inner.style.transition = ''; });
  } else {
    inner.style.transform = `translateY(${-y}px)`;
  }
}

function reflow() {
  const i = active;
  active = -1;
  setActive(i);
}

function cueAt(t) {
  let lo = 0, hi = cues.length - 1, best = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (cues[mid].start <= t) { best = mid; lo = mid + 1; } else { hi = mid - 1; }
  }
  return best;
}

let paintTrack = () => {};
function paintProgress(t) {
  if (t == null) t = position;
  const d = duration();
  const r = d ? Math.min(1, t / d) : 0;
  $('fill').style.width = `${r * 100}%`;
  $('knob').style.left = `${r * 100}%`;
  $('tNow').textContent = fmt(t);
  // the times on this row are his time, not the recording's: at 1.5x the twenty
  // nine minutes of recording left are nineteen minutes of listening
  // the chosen speed is the truth here, not the audio element's rate: before the
  // first play the element still reports 1, and the numbers would be the
  // recording's minutes again on a book he has opened but not started
  const rate = speed || 1;
  const rest = (d - t) / rate;
  $('tLeft').textContent = d ? `-${fmt(rest)}` : '';
  $('chLeft').textContent = d ? `${Math.max(0, Math.ceil(rest / 60))} min left` : '';
  paintTrack(t);
}

function syncCue(t) {
  if (t == null) t = position;
  const i = cueAt(t);
  if (i >= 0) setActive(i);
}

function seek(t) {
  position = Math.max(0, Math.min(t, duration() || t));
  if (audio.src && audio.readyState >= 1) {
    try { audio.currentTime = position; } catch {}
  }
  paintProgress(position);
  syncCue(position);
}

function startAudio() {
  const c = book.chapters[chapter];
  if (audio.dataset.ch !== String(chapter)) {
    audio.dataset.ch = String(chapter);
    audio.src = src(c.audio);
  }
  const go = () => {
    // a new source resets the rate, so it is set again every time a chapter starts
    try { audio.playbackRate = speed; } catch {}
    try { audio.currentTime = position; } catch {}
    audio.play().then(() => say('')).catch(() => say(NO_SIGNAL));
  };
  if (audio.readyState >= 1) go();
  else audio.addEventListener('loadedmetadata', go, { once: true });
}

// When something cannot play, say why in words a person can act on, and stop
// leaving him tapping a button that does nothing.
function say(msg, plain) {
  const el = $('say');
  if (!msg) { el.hidden = true; el.textContent = ''; return; }
  if (el.textContent === msg && !el.hidden) return;
  el.textContent = msg;
  el.classList.toggle('plain', !!plain);
  el.hidden = false;
}

const NO_SIGNAL = 'No connection, and this one is not on the phone yet.';

function setPlayIcon(playing) {
  $('playIcon').outerHTML = playing
    ? '<svg id="playIcon" viewBox="0 0 24 24" width="26" height="26" fill="#fff"><rect x="7" y="5.5" width="3.6" height="13" rx="1.2"/><rect x="13.4" y="5.5" width="3.6" height="13" rx="1.2"/></svg>'
    : '<svg id="playIcon" viewBox="0 0 24 24" width="26" height="26" fill="#fff"><path d="M8.4 5.3c0-.8.9-1.3 1.6-.9l9 6.1c.6.4.6 1.3 0 1.7l-9 6.1c-.7.4-1.6-.1-1.6-.9V5.3Z"/></svg>';
  $('play').setAttribute('aria-label', playing ? 'Pause' : 'Play');
}

let started = false;
function loadChapter(i, at = 0, play = false) {
  if (started && book && chapter !== i) remember();
  chapter = i;
  const c = book.chapters[i];
  $('chName').textContent = c.title;
  position = at || 0;
  audio.dataset.ch = '';
  const cueSrc = q.get('cues') || c.cues;
  const cueUrl = q.get('cues') ? cueSrc : src(cueSrc || '');

  // the timing can travel inside book.json, so a book is one file to ship and
  // one file to save
  if (Array.isArray(cueSrc)) {
    cues = cueSrc.map((x, i) => ({ start: x.s, end: x.e, text: x.t, p: i }));
    paintWords();
    active = -1;
    paintProgress(position);
    syncCue(position);
    if (play) startAudio();
    return Promise.resolve();
  }

  // a recording with no words yet: the cover gets the room, and nothing
  // pretends to be the sentence being spoken
  if (!cueSrc && !c.text) {
    cues = [];
    inner.innerHTML = '';
    spans = [];
    if (book.about) {
      const p = document.createElement('p');
      p.className = 'bare-about';
      p.textContent = book.about;
      inner.append(p);
    }
    words.classList.add('bare');
    document.querySelector('.player').classList.add('bare');
    words.classList.remove('manual');
    paintProgress(position);
    if (play) startAudio();
    return Promise.resolve();
  }

  if (!cueSrc && c.text) {
    return fetch(src(c.text))
      .then(r => (r.ok ? r.text() : ''))
      .then(t => {
        cues = [];
        paintText(t);
        paintProgress(position);
        if (play) startAudio();
      });
  }

  return fetch(cueSrc ? cueUrl : '')
    .then(r => (r.ok ? r.text() : ''))
    .then(t => {
      cues = t ? parseVTT(t) : [];
      paintWords();
      active = -1;
      paintProgress(position);
      syncCue(position);
      if (play) startAudio();
    });
}

function closeSheet() {
  const s = document.querySelector('.sheet');
  const c = document.querySelector('.scrim');
  if (s) s.remove();
  if (c) c.remove();
}

// A timer for listening in the dark: the book stops on its own and the phone
// goes quiet, without him having to find the screen again.
let sleepAt = 0;
// a fixed number of minutes, or the end of the chapter: the second one is what
// you want when you fall asleep to a book and do not know how long you will last
const SLEEP_STEPS = [0, 15, 30, 45, 'chapter'];
let sleepPick = 0;

// The voice is the speed it was made at; this only changes how fast it is played
// back, and the cues follow the recording, so the words stay with the voice at any
// speed. It is remembered, because a listener who likes 1.25 wants it next time.
const SPEEDS = [0.9, 1, 1.25, 1.5, 1.75, 2];
const speedStore = () => {
  const v = parseFloat(localStorage.getItem('waqt.speed'));
  return SPEEDS.indexOf(v) >= 0 ? v : 1;
};
let speed = speedStore();
const sleepLabel = () => (sleepPick === 'chapter' ? 'End of chapter' : sleepPick ? `${sleepPick} minutes` : 'Off');

function sleepTick() {
  if (!sleepAt) return;
  if (Date.now() >= sleepAt) {
    sleepAt = 0; sleepPick = 0;
    audio.pause();
    say('The sleep timer stopped the book.', true);
  }
}

function chaptersSheet() {
  if (document.querySelector('.sheet')) { closeSheet(); return; }
  const scrim = document.createElement('div');
  scrim.className = 'scrim';
  scrim.onclick = closeSheet;
  const sh = document.createElement('div');
  sh.className = 'sheet';
  sh.innerHTML = '<div class="grab"></div>';
  book.chapters.forEach((c, i) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'sheetrow' + (i === chapter ? ' on' : '');
    b.innerHTML = `<span>${c.title}</span><span class="m">${fmt(c.seconds)}</span>`;
    b.onclick = () => { closeSheet(); loadChapter(i, 0, true); };
    sh.append(b);
  });

  // a book in many parts opens the sheet at the part he is in, not at part one
  const here = sh.querySelector('.sheetrow.on');
  if (here) requestAnimationFrame(() => {
    sh.scrollTop = Math.max(0, here.offsetTop - sh.clientHeight / 2 + here.offsetHeight / 2);
  });

  const sleep = document.createElement('button');
  sleep.type = 'button';
  sleep.className = 'sheetrow sleep' + (sleepPick ? ' on' : '');
  const paint = () => { sleep.innerHTML = `<span>Sleep timer</span><span class="m">${sleepLabel()}</span>`; };
  paint();
  sleep.onclick = () => {
    const i = SLEEP_STEPS.indexOf(sleepPick);
    sleepPick = SLEEP_STEPS[(i + 1) % SLEEP_STEPS.length];
    sleepAt = (typeof sleepPick === 'number' && sleepPick) ? Date.now() + sleepPick * 60000 : 0;
    sleep.classList.toggle('on', !!sleepPick);
    paint();
  };
  sh.append(sleep);

  const rate = document.createElement('button');
  rate.type = 'button';
  rate.className = 'sheetrow' + (speed !== 1 ? ' on' : '');
  const paintRate = () => { rate.innerHTML = `<span>Speed</span><span class="m">${speed}x</span>`; };
  paintRate();
  rate.onclick = () => {
    const i = SPEEDS.indexOf(speed);
    speed = SPEEDS[(i + 1) % SPEEDS.length];
    try { localStorage.setItem('waqt.speed', String(speed)); } catch {}
    try { audio.playbackRate = speed; } catch {}
    rate.classList.toggle('on', speed !== 1);
    paintRate();
    syncPositionState();
  };
  sh.append(rate);

  document.body.append(scrim, sh);
}

const SAVED_KEY = 'waqt.saved';
const CHECK = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="#0b6b58" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5 9.5 17 19 7.5"/></svg>';
const DOWNLOAD = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4.5v9m0 0 3.2-3.2M12 13.5 8.8 10.3"/><path d="M5 15.5V18a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-2.5"/></svg>';

// The shelf and the player read the same small record, so the card at the top of
// the shelf says what is true: how far he got, and which sentence to come back to.
const STATE_KEY = 'waqt.shelf.v1';
const shelfState = () => { try { return JSON.parse(localStorage.getItem(STATE_KEY) || '{}'); } catch { return {}; } };

function remember() {
  if (!book) return;
  const chs = book.chapters || [];
  const total = chs.reduce((n, c) => n + (c.seconds || 0), 0);
  let before = 0;
  for (let i = 0; i < chapter; i++) before += chs[i].seconds || 0;
  const s = shelfState();
  s.last = book.slug;
  s.progress = s.progress || {};
  s.pos = s.pos || {};
  s.done = s.done || {};
  const frac = total ? Math.min(1, (before + position) / total) : 0;
  if (frac >= 0.995) {
    // the whole book is behind him: the shelf says finished, and opening it
    // again starts at the top instead of at the last second of the last chapter
    s.done[book.slug] = 1;
    delete s.progress[book.slug];
    delete s.pos[book.slug];
  } else {
    if (frac > 0.005) { s.progress[book.slug] = frac; delete s.done[book.slug]; }
    else delete s.progress[book.slug];
    s.pos[book.slug] = { c: chapter, t: Math.round(position) };
  }
  try { localStorage.setItem(STATE_KEY, JSON.stringify(s)); } catch {}
}

const savedList = () => { try { return JSON.parse(localStorage.getItem(SAVED_KEY) || '[]'); } catch { return []; } };
const isSaved = (slug) => savedList().includes(slug);

function paintSave() {
  if (!book) return;
  const on = isSaved(book.slug);
  $('saveBtn').classList.toggle('on', on);
  $('saveIcon').innerHTML = on ? CHECK : DOWNLOAD;
  $('saveLabel').textContent = on ? 'Saved on this phone' : 'Save to this phone';
}

// When a book ends, the next thing he might want is the next book. The catalogue
// says which ones can play and which he has already heard.
let nextBook = null;
async function findNext() {
  try {
    const res = await fetch('./books.json', { cache: 'no-store' });
    if (!res.ok) return null;
    const all = await res.json();
    if (!Array.isArray(all)) return null;
    const i = all.findIndex(b => b.slug === book.slug);
    const order = all.slice(i + 1).concat(all.slice(0, i + 1))
      .filter(b => b.ready && b.path && b.slug !== book.slug);
    if (!order.length) return null;
    const st = shelfState();
    const done = st.done || {};
    const going = st.progress || {};
    // an unread one first, then an unfinished one, then anything
    return order.find(b => !done[b.slug] && !(b.slug in going))
      || order.find(b => !done[b.slug])
      || order[0];
  } catch { return null; }
}

function offerNext() {
  findNext().then(nb => {
    if (!nb) return;
    nextBook = nb;
    $('nextUpTitle').textContent = nb.title;
    $('nextUp').hidden = false;
  });
}

// the files that belong to this book, so a save or a removal touches all of them
function bookFiles() {
  // the chapter list first: without it there is nothing to play, even with every
  // audio file already on the phone
  const files = ['book.json'];
  for (const c of book.chapters) {
    if (c.audio) files.push(c.audio);
    if (c.text) files.push(c.text);
    // cues live inside book.json since the timing started travelling with the book;
    // a chapter can still name a cue file instead, and only then is there one more
    // address to save. An array here is not a file, and asking for one stalls the
    // save at "Saved 4 of 5" forever.
    if (typeof c.cues === 'string' && c.cues) files.push(c.cues);
  }
  files.push(book.cover || 'cover.jpg');
  return files;
}

// the phone can fill up, and a book he has finished is the first thing worth
// letting go of. Removing it leaves the book in the library.
function removeSheet() {
  if (document.querySelector('.sheet')) { closeSheet(); return; }
  const scrim = document.createElement('div');
  scrim.className = 'scrim';
  scrim.onclick = closeSheet;
  const sh = document.createElement('div');
  sh.className = 'sheet';
  sh.innerHTML = '<div class="grab"></div>';

  const t = document.createElement('div');
  t.className = 'sheettitle';
  t.textContent = 'On this phone';
  const sub = document.createElement('div');
  sub.className = 'sheetsub';
  sub.textContent = 'Removing it frees the space. The book stays in the library, and saving it again is one tap.';
  const rm = document.createElement('button');
  rm.type = 'button';
  rm.className = 'sheetrow danger';
  rm.innerHTML = '<span>Remove from this phone</span>';
  rm.onclick = () => { closeSheet(); unsaveBook(); };
  const keep = document.createElement('button');
  keep.type = 'button';
  keep.className = 'sheetrow';
  keep.innerHTML = '<span>Keep it</span>';
  keep.onclick = closeSheet;

  sh.append(t, sub, rm, keep);
  document.body.append(scrim, sh);
}

async function unsaveBook() {
  if (!book) return;
  const slug = book.slug;
  const files = bookFiles();
  // the button answers at once; the files come off the phone in the background,
  // because a storage call should never leave him looking at a dead tap
  localStorage.setItem(SAVED_KEY, JSON.stringify(savedList().filter(x => x !== slug)));
  paintSave();
  say('Removed from this phone.', true);
  try {
    const cache = await caches.open('waqt-books-v1');
    for (const f of files) { try { await cache.delete(src(f)); } catch {} }
  } catch {}
}

// A save has to survive a slow connection and give up on a dead one. A fixed
// twenty seconds did neither: a twenty five megabyte part on a poor signal takes
// minutes and was being thrown away, while a stalled request should not hold the
// whole book hostage. So the clock is a stall clock: every chunk that arrives
// resets it, and nothing arriving for twenty seconds ends that one file.
const STALL_MS = 20000;

async function fetchToCache(url, cache) {
  const ctrl = new AbortController();
  let timer = setTimeout(() => ctrl.abort(), STALL_MS);
  const bump = () => { clearTimeout(timer); timer = setTimeout(() => ctrl.abort(), STALL_MS); };
  try {
    const res = await fetch(url, { cache: 'no-store', signal: ctrl.signal });
    if (!res.ok) return false;
    if (!res.body || !res.body.getReader) { await cache.put(url, res); return true; }
    const reader = res.body.getReader();
    const chunks = [];
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      bump();
      if (value) chunks.push(value);
    }
    clearTimeout(timer);
    const type = res.headers.get('content-type') || 'application/octet-stream';
    const blob = new Blob(chunks, { type });
    await cache.put(url, new Response(blob, { headers: { 'Content-Type': type } }));
    return true;
  } catch (e) {
    // a full phone is not a dropped request, and it needs different words
    if (e && (e.name === 'QuotaExceededError' || /quota|space/i.test(e.message || ''))) return 'full';
    return false;
  } finally { clearTimeout(timer); }
}

async function saveBook() {
  if (!book || isSaved(book.slug)) return;
  // nothing to save with no signal, and the tap should say so rather than
  // counting twelve failures
  if (navigator.onLine === false) { say('No connection. Saving needs the signal once.', true); return; }
  const files = bookFiles();

  try {
    const cache = await caches.open('waqt-books-v1');
    let n = 0, ok = 0;
    for (const f of files) {
      n++;
      $('saveLabel').textContent = `Saving ${n} of ${files.length}`;
      const url = src(f);
      // a save that was cut off picks up where it stopped
      try { if (await cache.match(url)) { ok++; continue; } } catch {}
      const got = await fetchToCache(url, cache);
      if (got === 'full') {
        say('There is no room on the phone. Remove a book you have finished, then try again.', true);
        $('saveLabel').textContent = `Saved ${ok} of ${files.length}`;
        return;
      }
      if (got) ok++;
    }
    $('saveBtn').dataset.count = `${ok}/${files.length}`;
    if (ok === files.length) {
      const l = savedList();
      if (!l.includes(book.slug)) l.push(book.slug);
      localStorage.setItem(SAVED_KEY, JSON.stringify(l));
    } else {
      // keep the button live so a tap finishes the job
      $('saveLabel').textContent = `Saved ${ok} of ${files.length}. Tap to finish`;
      return;
    }
  } catch (err) { $('saveBtn').dataset.err = String(err && err.message); }
  paintSave();
}

// the chapter list, from the network if it answers, from the phone if it does not
async function loadBookJson() {
  try {
    const res = await fetch(`${BOOK}/book.json`);
    if (res.ok) return await res.json();
  } catch {}
  try {
    const hit = await caches.match(`${BOOK}/book.json`);
    if (hit) return await hit.json();
  } catch {}
  return null;
}

async function main() {
  book = await loadBookJson();
  if (!book) {
    // nothing to draw and nothing to guess: say what is missing, take the dead
    // controls off the screen, and leave him a way back
    const player = document.querySelector('.player');
    if (player) player.classList.add('empty');
    // no book means no title to show: the one in the page is the last book's
    $('hTitle').textContent = '';
    document.title = 'Waqt';
    say('This book needs the signal once before it can open on its own.', true);
    return;
  }
  document.title = `${book.title} · Waqt`;
  $('hTitle').textContent = book.title;
  const cover = $('cover');
  // the address is set last, so a failure the browser already knows about cannot
  // land before anyone is listening for it
  cover.addEventListener('error', () => {
    const art = document.querySelector('.art');
    cover.remove();
    if (art) { art.classList.add('nocover'); art.textContent = book.title; }
  });
  cover.src = book.cover ? src(book.cover) : `${BOOK}/cover.jpg`;
  $('atmos').style.backgroundImage = `url("${cover.src}")`;

  // where he stopped last time, unless the link itself says where to go
  const st = shelfState();
  const last = st.pos && st.pos[book.slug];
  const finished = !!(st.done && st.done[book.slug]);
  const resume = !q.get('t') && !finished && last && book.chapters[last.c]
    ? [last.c, last.t || 0]
    : [0, START_AT];
  await loadChapter(resume[0], resume[1], AUTOPLAY);
  started = true;
  // a small hook for tests: the book and its first chapter are in place
  document.documentElement.dataset.ready = '1';
  mediaSession();
  paintSave();
  if (q.get('sheet') === '1') chaptersSheet();

  // fonts change line heights, so the scroll position is only right once they land
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(reflow);
  window.addEventListener('resize', reflow);
}

let rememberedAt = 0;
audio.addEventListener('timeupdate', () => {
  position = audio.currentTime;
  paintProgress(position);
  syncCue(position);
  syncPositionState();
  // every few seconds is plenty; this runs several times a second
  if (Math.abs(position - rememberedAt) >= 5) { rememberedAt = position; remember(); }
  sleepTick();
});
audio.addEventListener('playing', () => { say(''); $('nextUp').hidden = true; });
audio.addEventListener('error', () => { if (audio.src) say(NO_SIGNAL); });
audio.addEventListener('play', () => {
  setPlayIcon(true);
  if ('mediaSession' in navigator) navigator.mediaSession.playbackState = 'playing';
});
audio.addEventListener('pause', () => {
  setPlayIcon(false);
  if ('mediaSession' in navigator) navigator.mediaSession.playbackState = 'paused';
  remember();
});
// one chapter ending runs into the next one, so a book plays through with the
// screen off and nobody has to open the chapters sheet in the middle of it
audio.addEventListener('ended', () => {
  // the sleep timer asked for the end of this chapter and no further
  if (sleepPick === 'chapter') {
    sleepPick = 0;
    sleepAt = 0;
    setPlayIcon(false);
    remember();
    say('The sleep timer stopped the book.', true);
    return;
  }
  const last = !book || !book.chapters || chapter >= book.chapters.length - 1;
  if (!last) { loadChapter(chapter + 1, 0, true); return; }
  // the last chapter ran out: take the clock to the end of it, so the record
  // says finished rather than trusting whichever tick landed last
  const secs = (book.chapters[chapter] || {}).seconds || 0;
  if (secs) position = Math.max(position, secs);
  remember();
  setPlayIcon(false);
  // back to the first page, so play starts the book again rather than the last
  // minute of it
  Promise.resolve(loadChapter(0, 0, false)).then(() => {
    paintProgress(0);
    say('The end. Back at the start.', true);
    offerNext();
  });
});
window.addEventListener('pagehide', remember);
document.addEventListener('visibilitychange', () => { if (document.hidden) remember(); });

// The track is where he reaches when he wants to go back a page or two. A tap
// jumps there, a drag finds it, and the time under it follows his finger.
(function wireTrack() {
  const track = $('track');
  if (!track) return;
  track.tabIndex = 0;
  track.setAttribute('role', 'slider');
  track.setAttribute('aria-label', 'Position in this chapter');
  const at = (x) => {
    const r = track.getBoundingClientRect();
    const f = r.width ? Math.min(1, Math.max(0, (x - r.left) / r.width)) : 0;
    return f * (duration() || 0);
  };
  paintTrack = (t) => {
    track.setAttribute('aria-valuemin', '0');
    track.setAttribute('aria-valuemax', String(Math.round(duration() || 0)));
    track.setAttribute('aria-valuenow', String(Math.round(t || 0)));
    track.setAttribute('aria-valuetext', fmt(t || 0));
  };
  let dragging = false;
  track.addEventListener('pointerdown', (ev) => {
    if (!duration()) return;
    dragging = true;
    track.classList.add('scrub');
    try { track.setPointerCapture(ev.pointerId); } catch {}
    seek(at(ev.clientX));
    ev.preventDefault();
  });
  track.addEventListener('pointermove', (ev) => { if (dragging) seek(at(ev.clientX)); });
  const stop = (ev) => {
    if (!dragging) return;
    dragging = false;
    track.classList.remove('scrub');
    try { track.releasePointerCapture(ev.pointerId); } catch {}
    // a drag that ends where the finger is leaves the book playing from there
    if (!audio.paused) audio.play().catch(() => {});
  };
  track.addEventListener('pointerup', stop);
  track.addEventListener('pointercancel', stop);
  track.addEventListener('keydown', (ev) => {
    const step = ev.shiftKey ? 30 : 15;
    if (ev.key === 'ArrowRight') { seek(position + step); ev.preventDefault(); }
    else if (ev.key === 'ArrowLeft') { seek(position - step); ev.preventDefault(); }
    else if (ev.key === 'Home') { seek(0); ev.preventDefault(); }
    else if (ev.key === 'End') { seek(duration()); ev.preventDefault(); }
  });
})();

$('play').onclick = () => (audio.paused ? startAudio() : audio.pause());
$('back15').onclick = () => seek(position - 15);
$('fwd30').onclick = () => seek(position + 30);
$('chaptersBtn').onclick = chaptersSheet;
$('backBtn').onclick = () => { if (history.length > 1) history.back(); else location.href = './index.html'; };
$('saveBtn').onclick = () => (book && isSaved(book.slug) ? removeSheet() : saveBook());

$('nextUp').onclick = () => {
  if (!nextBook) return;
  const st = shelfState();
  st.last = nextBook.slug;
  try { localStorage.setItem(STATE_KEY, JSON.stringify(st)); } catch {}
  location.href = `./player.html?book=${encodeURIComponent(nextBook.path)}&play=1`;
};

// With the screen off, the lock screen is the only place the controls can be.
// It gets the book, the cover and the same three things the player does.
function mediaSession() {
  if (!('mediaSession' in navigator)) return;
  const ms = navigator.mediaSession;
  // the cover is whatever size it really is; claiming a size it is not makes some
  // lock screens draw it cropped
  const paintMeta = () => {
    const img = $('cover');
    const art = img && img.isConnected && img.naturalWidth
      ? [{ src: img.src, sizes: `${img.naturalWidth}x${img.naturalHeight}`, type: 'image/jpeg' }]
      : null;
    try {
      ms.metadata = new MediaMetadata(Object.assign(
        { title: book.title, artist: book.author || 'Waqt', album: 'Waqt' },
        art ? { artwork: art } : {}
      ));
    } catch {}
  };
  paintMeta();
  const coverEl = $('cover');
  if (coverEl) coverEl.addEventListener('load', paintMeta);
  const set = (a, h) => { try { ms.setActionHandler(a, h); } catch {} };
  set('play', () => startAudio());
  set('pause', () => audio.pause());
  set('seekbackward', () => seek(position - 15));
  set('seekforward', () => seek(position + 30));
  set('previoustrack', () => { if (chapter > 0) loadChapter(chapter - 1, 0, true); else seek(0); });
  set('nexttrack', () => { if (chapter < book.chapters.length - 1) loadChapter(chapter + 1, 0, true); });
  syncPositionState();
}

// The lock screen draws its own scrubber from these numbers. Without them it does
// not know how long the chapter is or how far the voice has got, and the bar he
// reaches for with the screen off is empty.
function syncPositionState() {
  const ms = navigator.mediaSession;
  if (!ms || !ms.setPositionState) return;
  const d = duration();
  if (!isFinite(d) || d <= 0) return;
  try {
    ms.setPositionState({
      duration: d,
      playbackRate: audio.playbackRate || 1,
      position: Math.min(Math.max(position, 0), d),
    });
  } catch {}
}

if ('serviceWorker' in navigator) navigator.serviceWorker.register('./sw.js').catch(() => {});

$('track').onclick = (e) => {
  const r = $('track').getBoundingClientRect();
  const p = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
  seek(p * duration());
};

words.addEventListener('click', (e) => {
  const s = e.target.closest('.s');
  if (!s) return;
  const i = spans.indexOf(s);
  if (i >= 0) seek(cues[i].start);
});

document.addEventListener('keydown', (e) => {
  if (e.code === 'Space') { e.preventDefault(); audio.paused ? startAudio() : audio.pause(); }
});

main();
