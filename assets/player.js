/* The Listening Shelf player: one audio element, a sticky bar, resume, speed, keyboard. */
(function () {
  var audio = document.getElementById('a');
  if (!audio) return;
  var bar = document.getElementById('bar');
  var elTitle = document.getElementById('barTitle');
  var elSub = document.getElementById('barSub');
  var elPlay = document.getElementById('barPlay');
  var elTime = document.getElementById('barTime');
  var elSeek = document.getElementById('barSeek');
  var elRate = document.getElementById('barRate');
  var elOpen = document.getElementById('barOpen');
  var current = { id: '', page: '' };
  var rates = [1, 1.25, 1.5, 2, 0.75];
  var rateIx = 0;

  function fmt(s) {
    if (!isFinite(s) || s < 0) s = 0;
    s = Math.floor(s);
    var m = Math.floor(s / 60), h = Math.floor(m / 60);
    m = m % 60;
    var ss = ('0' + (s % 60)).slice(-2);
    return h ? h + ':' + ('0' + m).slice(-2) + ':' + ss : m + ':' + ss;
  }
  function key(id) { return 'openshelf:pos:' + id; }
  function save() {
    if (!current.id || !audio.duration) return;
    try { localStorage.setItem(key(current.id), String(Math.floor(audio.currentTime))); } catch (e) {}
  }
  function load(btn, autoplay) {
    var src = btn.getAttribute('data-src');
    var id = btn.getAttribute('data-id');
    if (current.id !== id) {
      save();
      current.id = id;
      current.page = btn.getAttribute('data-page') || '';
      audio.src = src;
      audio.load();
      var pos = 0;
      try { pos = parseInt(localStorage.getItem(key(id)) || '0', 10) || 0; } catch (e) {}
      if (pos > 3) audio.currentTime = pos;
      elTitle.textContent = btn.getAttribute('data-title') || '';
      elSub.textContent = btn.getAttribute('data-sub') || '';
      if (elOpen) { if (current.page) { elOpen.href = current.page; elOpen.style.display = ''; } else { elOpen.style.display = 'none'; } }
    }
    bar.classList.add('on');
    if (autoplay !== false) {
      var p = audio.play();
      if (p && p.catch) p.catch(function () {});
    }
  }
  function paint() {
    elPlay.innerHTML = audio.paused
      ? '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/the-open-shelf/></svg>'
      : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/the-open-shelf/></svg>';
    elPlay.setAttribute('aria-label', audio.paused ? 'Play' : 'Pause');
    elTime.textContent = fmt(audio.currentTime) + ' / ' + fmt(audio.duration);
    if (audio.duration) elSeek.value = String((audio.currentTime / audio.duration) * 1000);
  }

  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('[data-src]') : null;
    if (!btn) return;
    e.preventDefault();
    var isBarBtn = btn === elPlay;
    if (isBarBtn) return;
    if (current.id === btn.getAttribute('data-id')) {
      if (audio.paused) { audio.play(); } else { audio.pause(); }
      bar.classList.add('on');
      return;
    }
    load(btn, true);
  });

  elPlay.addEventListener('click', function () {
    if (!current.id) {
      var first = document.querySelector('[data-src]');
      if (first) { load(first, true); return; }
    }
    if (audio.paused) audio.play(); else audio.pause();
  });
  document.getElementById('barBack').addEventListener('click', function () { audio.currentTime = Math.max(0, audio.currentTime - 15); });
  document.getElementById('barFwd').addEventListener('click', function () { audio.currentTime = Math.min(audio.duration || 0, audio.currentTime + 15); });
  elRate.addEventListener('click', function () {
    rateIx = (rateIx + 1) % rates.length;
    audio.playbackRate = rates[rateIx];
    elRate.textContent = rates[rateIx] + 'x';
  });
  elSeek.addEventListener('input', function () {
    if (audio.duration) audio.currentTime = (parseInt(elSeek.value, 10) / 1000) * audio.duration;
  });
  audio.addEventListener('play', paint);
  audio.addEventListener('pause', function () { paint(); save(); });
  audio.addEventListener('timeupdate', paint);
  audio.addEventListener('loadedmetadata', paint);
  audio.addEventListener('ended', function () { paint(); save(); });
  audio.addEventListener('error', function () {
    if (audio.error) elSub.textContent = 'Audio failed to load';
  });
  window.addEventListener('beforeunload', save);
  setInterval(save, 5000);
  document.addEventListener('keydown', function (e) {
    var t = e.target.tagName;
    if (t === 'INPUT' || t === 'TEXTAREA') return;
    if (e.code === 'Space' && !e.target.closest('a')) { e.preventDefault(); elPlay.click(); }
    else if (e.code === 'ArrowRight' && e.shiftKey) { audio.currentTime += 15; }
    else if (e.code === 'ArrowLeft' && e.shiftKey) { audio.currentTime -= 15; }
  });

  // A page that ships one episode preloads it into the bar without playing.
  var solo = document.querySelector('[data-src][data-autoload]');
  if (solo) { load(solo, false); bar.classList.add('on'); }
  paint();
})();
