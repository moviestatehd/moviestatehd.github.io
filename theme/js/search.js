/* Static search. One JSON file, no API, no key, works offline after first load.
   Ranking: exact title > starts with > word starts with > contains, then by vote-free popularity order
   already baked into the file (index-set is ranked). */
(function () {
  var input = document.getElementById('q');
  var box = document.getElementById('results');
  var empty = document.getElementById('empty');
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

  function norm(s) { return (s || '').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, ''); }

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
    var a = document.createElement('a');
    a.className = 'card';
    a.href = item.p;
    a.innerHTML =
      '<span class="card__media"><img src="' + img + '" alt="' + item.t.replace(/"/g, '&quot;') +
      ' poster" width="342" height="513" loading="lazy" decoding="async">' +
      '<span class="card__scrim"></span><span class="card__badge">HD</span>' +
      '<span class="card__play" aria-hidden="true"><svg viewBox="0 0 24 24" width="18" height="18">' +
      '<path d="M8 5v14l11-7z" fill="currentColor"/></svg></span></span>' +
      '<span class="card__body"><span class="card__title">' + item.t + '</span>' +
      '<span class="card__meta"><span>' + item.y + '</span></span></span>';
    return a;
  }

  function render(q) {
    if (!box) return;
    q = norm(q).trim();
    box.innerHTML = '';
    if (!q) {
      if (empty) empty.hidden = true;
      return;
    }
    load().then(function (data) {
      var hits = [];
      for (var i = 0; i < data.length; i++) {
        var s = score(data[i], q);
        if (s) hits.push([s, i, data[i]]);
      }
      hits.sort(function (a, b) { return b[0] - a[0] || a[1] - b[1]; });
      var top = hits.slice(0, 60);
      top.forEach(function (h) { box.appendChild(card(h[2])); });
      if (empty) empty.hidden = top.length > 0;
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
