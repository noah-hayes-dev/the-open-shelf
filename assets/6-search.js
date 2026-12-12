/* Search over the shelf. Filters the all-books grid as you type and reads
   ?q= so a search started on the home page lands here already filtered.
   It searches titles, authors, categories and the blurb on each book page. */
(function () {
  var input = document.getElementById('q');
  var head = document.getElementById('all');
  if (!input || !head) return;
  var grid = head.nextElementSibling;
  while (grid && grid.tagName !== 'UL') grid = grid.nextElementSibling;
  if (!grid) return;
  var items = [].slice.call(grid.children);
  var form = input.closest('form') || input;
  var note = document.createElement('p');
  note.className = 'qnote';
  note.setAttribute('aria-live', 'polite');
  form.parentNode.insertBefore(note, form.nextSibling);

  function run(raw) {
    var q = (raw || '').trim().toLowerCase();
    var terms = q ? q.split(/\s+/) : [];
    var shown = 0;
    items.forEach(function (li) {
      var hay = (li.getAttribute('data-t') || '').toLowerCase();
      var ok = terms.every(function (t) { return hay.indexOf(t) !== -1; });
      li.classList.toggle('hide', !ok);
      if (ok) shown++;
    });
    note.textContent = q
      ? shown + (shown === 1 ? ' book matches' : ' books match') + ' \u201c' + raw.trim() + '\u201d'
      : '';
  }

  input.addEventListener('input', function () { run(input.value); });
  var start = new URLSearchParams(location.search).get('q');
  if (start) { input.value = start; run(start); }
})();
