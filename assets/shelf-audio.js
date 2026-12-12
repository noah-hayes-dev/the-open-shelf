/* One player per book page. The chapter list drives a single audio element,
   so a book with 263 parts still loads as one page and plays one file at a time. */
(function () {
  // the chapter player uses #a; the plain narration pages just have one <audio>
  var audio = document.getElementById('a') || document.querySelector('audio');
  if (!audio) return;

  // A play is not a page view. Tell the counter once per page load, the first
  // time someone actually starts the audio; a page that is only opened never
  // fires this. (Podcast apps fetch the file directly and are not counted here.)
  var counted = false;
  audio.addEventListener('play', function () {
    if (counted) return;
    counted = true;
    try {
      fetch('https://nabta-scores.qkkqjk.workers.dev/play?g=shelf-plays', {
        method: 'POST', keepalive: true
      }).catch(function () {});
    } catch (e) {}
  });

  var list = document.querySelector('details.chaps ol');
  if (!list) return;
  var btns = [].slice.call(list.querySelectorAll('button[data-src]'));
  if (!btns.length) return;
  var now = document.getElementById('now');
  var slug = (location.pathname.match(/\/library\/b\/([^/]+)\//) || [])[1] || 'book';
  var key = 'shelf:' + slug;
  var cur = -1;

  function paint() {
    btns.forEach(function (b, i) { b.setAttribute('aria-current', i === cur ? 'true' : 'false'); });
    if (now && cur > -1) {
      now.textContent = 'Playing part ' + (cur + 1) + ' of ' + btns.length +
        ' \u00b7 ' + btns[cur].querySelector('.t').textContent;
    }
  }

  function play(i, autoplay) {
    if (i < 0 || i >= btns.length) return;
    cur = i;
    audio.src = btns[i].getAttribute('data-src');
    audio.load();
    try { localStorage.setItem(key, String(i)); } catch (e) {}
    paint();
    if (autoplay !== false) {
      var p = audio.play();
      if (p && p.catch) p.catch(function () {});
    }
  }

  list.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('button[data-src]') : null;
    if (!b) return;
    e.preventDefault();
    var i = parseInt(b.getAttribute('data-i'), 10);
    if (i === cur) { if (audio.paused) audio.play(); else audio.pause(); return; }
    play(i, true);
  });

  audio.addEventListener('ended', function () { if (cur + 1 < btns.length) play(cur + 1, true); });

  try {
    var saved = parseInt(localStorage.getItem(key) || '-1', 10);
    if (saved > 0 && saved < btns.length) play(saved, false);
  } catch (e) {}
})();
