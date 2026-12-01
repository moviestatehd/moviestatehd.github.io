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
