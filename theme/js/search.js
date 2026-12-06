/* Static search. One JSON file, no API, no key, works offline after first load.
   Ranking: exact title > starts with > word starts with > contains, then by vote-free popularity order
   already baked into the file (index-set is ranked).

   Results use the same card markup as the rest of the site, so a search hit looks
   exactly like a hit on the home page, a genre shelf or a year shelf. */
(function () {
  var input = document.getElementById('q');
  var box = document.getElementById('results');
  var empty = document.getElementById('empty');
  var browse = document.getElementById('browse');
  var found = document.getElementById('found');
  var count = document.getElementById('count');
  if (!input) return;

  var INDEX = null;
  var loading = null;

  function load() {
    if (INDEX) return Promise.resolve(INDEX);
    if (loading) return loading;
    loading = fetch('/assets/data/search-index.json', { cache: 'force-cache' })
      .then(function (r) { return r.json(); })
      .then(function (data) { INDEX = data; return data; })
      .catch(function () { INDEX = []; return INDEX; });
    return loading;
  }

  function norm(s) {
    return (s || '').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function votesTxt(n) {
    n = Number(n) || 0;
    if (n < 1000) return String(n);
    return (n / 1000).toFixed(1).replace('.0k', 'k') + 'k';
  }

  function score(item, q) {
    var t = norm(item.t);
    if (t === q) return 100;
    if (t.indexOf(q) === 0) return 80;
    if (t.split(/\s+/).some(function (w) { return w.indexOf(q) === 0; })) return 60;
    if (t.indexOf(q) > -1) return 40;
    if (String(item.y) === q) return 35;
    if ((item.g || []).some(function (g) { return norm(g).indexOf(q) > -1; })) return 20;
    return 0;
  }

  function card(item) {
    var img = item.i ? 'https://image.tmdb.org/t/p/w342' + item.i : '/assets/brand/poster-placeholder.svg';
    var title = esc(item.t);
    var meta = ['<span>' + esc(item.y) + '</span>'];
    if (item.d) meta.push('<span>' + item.d + ' min</span>');
    var rating = Number(item.r) || 0;
    var ratingHtml = rating
      ? '<span class="card__rating" title="' + (Number(item.v) || 0) + ' TMDB votes">' +
        '<svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true">' +
        '<path d="M12 2l3 6.6 7 .9-5 4.8 1.3 7L12 18l-6.3 3.3L7 14.3 2 9.5l7-.9z" fill="currentColor"/>' +
        '</svg>' + rating.toFixed(1) + '</span>'
      : '';
    var genres = (item.g || []).slice(0, 2);
    var genreHtml = genres.length ? '<span class="card__genres">' + esc(genres.join(' · ')) + '</span>' : '';

    var a = document.createElement('a');
    a.className = 'card';
    a.href = item.p;
    a.title = item.t + ' (' + item.y + ')';
    a.innerHTML =
      '<span class="card__media">' +
        '<img src="' + img + '" alt="' + title + ' poster" width="342" height="513" loading="lazy" decoding="async">' +
        '<span class="card__scrim"></span>' +
        '<span class="card__badge">HD</span>' +
        ratingHtml +
        '<span class="card__play" aria-hidden="true"><svg viewBox="0 0 24 24" width="18" height="18">' +
        '<path d="M8 5v14l11-7z" fill="currentColor"/></svg></span>' +
      '</span>' +
      '<span class="card__body">' +
        '<span class="card__title">' + title + '</span>' +
        '<span class="card__meta">' + meta.join('<span class="dot">·</span>') +
          '<span class="dot">·</span><span class="card__votes">' + votesTxt(item.v) + ' votes</span>' +
        '</span>' +
        genreHtml +
      '</span>';
    return a;
  }

  function showBrowse(on) {
    if (browse) browse.hidden = !on;
    if (found) found.hidden = on;
  }

  function render(q) {
    if (!box) return;
    var raw = (q || '').trim();
    q = norm(raw).trim();

    // Nothing typed: the page keeps its own content (genres and most rated) instead of
    // sitting empty, which is what it used to do.
    if (!q) {
      box.innerHTML = '';
      if (empty) empty.hidden = true;
      if (count) count.textContent = '';
      showBrowse(true);
      return;
    }

    showBrowse(false);
    load().then(function (data) {
      var hits = [];
      for (var i = 0; i < data.length; i++) {
        var s = score(data[i], q);
        if (s) hits.push([s, i, data[i]]);
      }
      hits.sort(function (a, b) { return b[0] - a[0] || a[1] - b[1]; });
      var top = hits.slice(0, 60);
      box.innerHTML = '';
      top.forEach(function (h) { box.appendChild(card(h[2])); });
      if (empty) empty.hidden = top.length > 0;
      if (count) {
        count.textContent = top.length
          ? top.length + (top.length === 1 ? ' film' : ' films') + ' matching \u201c' + raw + '\u201d'
          : '';
      }
    });
  }

  var params = new URLSearchParams(location.search);
  var initial = params.get('q') || '';
  if (initial) input.value = initial;

  input.addEventListener('input', function () {
    var q = input.value;
    render(q);
    try {
      var url = new URL(location.href);
      if (q) url.searchParams.set('q', q); else url.searchParams.delete('q');
      history.replaceState(null, '', url);
    } catch (e) {}
  });

  if (initial) render(initial);
  else load();
})();
