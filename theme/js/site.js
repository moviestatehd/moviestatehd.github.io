/* Shell behaviour: theme switch only. No network calls, no dependencies. */
(function () {
  var root = document.documentElement;
  var KEY = 'mshd-theme';

  function apply(mode) {
    root.setAttribute('data-theme', mode === 'light' ? 'light' : 'dark');
    var meta = document.querySelector('meta[name="theme-color"]:not([media])');
    if (meta) meta.setAttribute('content', mode === 'light' ? '#f6f6f9' : '#06070a');
  }

  // ?theme=dark|light lets a preview or a shared link open in a fixed theme
  var forced = null;
  try { forced = new URLSearchParams(location.search).get('theme'); } catch (e) {}
  if (forced === 'dark' || forced === 'light') { apply(forced); return; }

  var saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) {}
  if (saved) apply(saved);
  else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) apply('light');

  document.addEventListener('click', function (ev) {
    var btn = ev.target.closest && ev.target.closest('#themeBtn');
    if (!btn) return;
    var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    apply(next);
    try { localStorage.setItem(KEY, next); } catch (e) {}
  });
})();

/* Trailer facade: load the YouTube player only when the visitor asks for it. */
document.addEventListener('click', function (e) {
  var btn = e.target.closest('.trailer__play');
  if (!btn) return;
  var frame = btn.closest('.trailer__frame');
  var id = frame && frame.getAttribute('data-video');
  if (!id) return;
  var iframe = document.createElement('iframe');
  iframe.src = 'https://www.youtube-nocookie.com/embed/' + id + '?autoplay=1&rel=0&modestbranding=1';
  iframe.title = 'Trailer';
  iframe.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture';
  iframe.allowFullscreen = true;
  frame.innerHTML = '';
  frame.appendChild(iframe);
});

/* Where-to-watch country tabs. */
document.addEventListener('click', function (e) {
  var tab = e.target.closest('.watch__tab');
  if (!tab) return;
  var wrap = tab.closest('.watch');
  if (!wrap) return;
  var region = tab.getAttribute('data-region');
  wrap.querySelectorAll('.watch__tab').forEach(function (t) {
    t.setAttribute('aria-selected', t === tab ? 'true' : 'false');
  });
  wrap.querySelectorAll('.watch__panel').forEach(function (p) {
    if (p.getAttribute('data-region') === region) p.removeAttribute('hidden');
    else p.setAttribute('hidden', '');
  });
});

/* Copy-link button. */
document.addEventListener('click', function (e) {
  var btn = e.target.closest('.share__btn--copy');
  if (!btn) return;
  var url = btn.getAttribute('data-copy') || location.href;
  var done = function () {
    btn.setAttribute('data-copied', 'true');
    var old = btn.textContent;
    btn.textContent = 'Copied';
    setTimeout(function () { btn.textContent = old; btn.removeAttribute('data-copied'); }, 1600);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(url).then(done, function () {});
  }
});

/* Gallery lightbox — one overlay per page, arrows, Escape, and the page stops scrolling behind it. */
(function () {
  var lb = document.getElementById('lightbox');
  if (!lb) return;
  var img = lb.querySelector('.lightbox__img');
  var list = [];
  var at = 0;

  function paint() {
    var src = list[at];
    if (!src) return;
    img.src = src;
    var alt = src.split('/').pop();
    img.alt = 'Still ' + (at + 1) + ' of ' + list.length;
    void alt;
  }

  function open(buttons, index) {
    list = buttons.map(function (b) { return b.getAttribute('data-full'); });
    at = index;
    paint();
    lb.removeAttribute('hidden');
    document.body.style.overflow = 'hidden';
    var closeBtn = lb.querySelector('.lightbox__close');
    if (closeBtn) closeBtn.focus({ preventScroll: true });
  }

  function close() {
    lb.setAttribute('hidden', '');
    img.removeAttribute('src');
    document.body.style.overflow = '';
  }

  function step(delta) {
    if (!list.length) return;
    at = (at + delta + list.length) % list.length;
    paint();
  }

  document.addEventListener('click', function (e) {
    var trigger = e.target.closest && e.target.closest('.gallery__btn');
    if (trigger) {
      var buttons = Array.prototype.slice.call(document.querySelectorAll('.gallery__btn'));
      open(buttons, Math.max(0, buttons.indexOf(trigger)));
      return;
    }
    if (lb.hasAttribute('hidden')) return;
    var act = e.target.closest && e.target.closest('[data-lb]');
    if (act) {
      var what = act.getAttribute('data-lb');
      if (what === 'close') close();
      else step(what === 'next' ? 1 : -1);
      return;
    }
    if (e.target === lb) close();
  });

  document.addEventListener('keydown', function (e) {
    if (lb.hasAttribute('hidden')) return;
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowRight') step(1);
    else if (e.key === 'ArrowLeft') step(-1);
  });
})();

/* Review body: "Read more" opens the full text in place. */
document.addEventListener('click', function (e) {
  var toggle = e.target.closest && e.target.closest('[data-review-toggle]');
  if (!toggle) return;
  var card = toggle.closest('.review');
  if (!card) return;
  card.setAttribute('data-open', '1');
  toggle.setAttribute('aria-expanded', 'true');
});

/* "More like this" views: similar / same year / popular now. */
document.addEventListener('click', function (e) {
  var tab = e.target.closest('.tabs__tab');
  if (!tab) return;
  var group = tab.parentNode;
  var wrap = tab.closest('.more') || document;
  var view = tab.getAttribute('data-view');
  group.querySelectorAll('.tabs__tab').forEach(function (t) {
    t.setAttribute('aria-selected', t === tab ? 'true' : 'false');
  });
  wrap.querySelectorAll('.tabs__panel').forEach(function (p) {
    if (p.getAttribute('data-view') === view) p.removeAttribute('hidden');
    else p.setAttribute('hidden', '');
  });
});
