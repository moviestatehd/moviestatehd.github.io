/**
 * Visual audit: hunt real rendering problems on every page type, at phone and desktop widths.
 *
 * The rule for "covered": scroll a content element into the middle of the viewport, then ask the
 * browser what is actually painted at that point. If something else is on top of the text, that is
 * a real overlap, not a screenshot artefact. Sticky headers only cover the top band, so centring the
 * element first keeps the header out of the test.
 */
import { spawn } from 'node:child_process';
import { setTimeout as sleep } from 'node:timers/promises';

const PORT = 9341;
const BASE = 'http://127.0.0.1:8898/';

const PAGES = [
  ['হোম', ''],
  ['মুভি', 'movie/spider-man-no-way-home-2021/'],
  ['মুভি (কম ডেটা)', 'movie/a-man-called-otto-2022/'],
  ['মুভি (পুরোনো)', 'movie/1917-2019/'],
  ['জেনার', 'genre/action/'],
  ['বছর', 'year/2021/'],
  ['সার্চ', 'search/'],
  ['৪০৪', '404.html'],
];

const THEMES = [
  ['লাইট', 'light'],
  ['ডার্ক', 'dark'],
];

const WIDTHS = [
  ['ফোন', 390, 844],
  ['ডেস্কটপ', 1280, 900],
];

const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars',
  `--remote-debugging-port=${PORT}`, '--user-data-dir=/tmp/cdp-visual', 'about:blank',
], { stdio: 'ignore' });

let ws, id = 0;
const waiters = new Map();

async function target() {
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const list = await r.json();
      const page = list.find((t) => t.type === 'page');
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(250);
  }
  throw new Error('chrome did not expose a page target');
}

function send(method, params = {}) {
  return new Promise((res, rej) => {
    const n = ++id;
    waiters.set(n, { res, rej });
    ws.send(JSON.stringify({ id: n, method, params }));
  });
}

async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.text + ' ' + (r.exceptionDetails.exception?.description || ''));
  return r.result.value;
}

const AUDIT = `(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const out = { covered: [], broken: [], overflowX: [], textClip: [], tiny: [], outside: [] };

  // 1. images that never decoded
  document.querySelectorAll('img').forEach(img => {
    if (img.getAttribute('src') && img.complete && img.naturalWidth === 0) {
      out.broken.push({ src: img.currentSrc.slice(-60), alt: (img.alt || '').slice(0, 40) });
    }
  });

  // 2. page-level horizontal overflow, and who causes it
  if (document.documentElement.scrollWidth > innerWidth + 1) {
    const wide = [];
    document.querySelectorAll('body *').forEach(el => {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.right > innerWidth + 1) {
        wide.push({ tag: el.tagName, cls: (el.className || '').toString().slice(0, 34), right: Math.round(r.right) });
      }
    });
    out.overflowX.push({ scroll: document.documentElement.scrollWidth, vw: innerWidth, wide: wide.slice(0, 6) });
  }

  // 3. text that is cut off with no ellipsis and no scroll
  const textSel = 'p, h1, h2, h3, dd, dt, li, .watch__name, .poster-card__title, .rec__title, .sechead__eyebrow';
  document.querySelectorAll(textSel).forEach(el => {
    const cs = getComputedStyle(el);
    if (cs.textOverflow === 'ellipsis' || cs.overflow !== 'visible') return;
    if (el.scrollWidth > el.clientWidth + 3 && el.clientWidth > 0) {
      out.textClip.push({ t: (el.textContent || '').trim().slice(0, 34), sw: el.scrollWidth, cw: el.clientWidth });
    }
  });

  // 4. sections that exist but render as a sliver
  document.querySelectorAll('main > section, main section.sect').forEach(el => {
    if (el.offsetHeight > 0 && el.offsetHeight < 40 && (el.textContent || '').trim().length > 12) {
      out.tiny.push({ h: el.offsetHeight, id: el.id, t: (el.textContent || '').trim().slice(0, 40) });
    }
  });

  // 5. children sticking out of their parent box
  document.querySelectorAll('main section, .watch, .rec, .grid--cards, .rail__track').forEach(p => {
    const pr = p.getBoundingClientRect();
    if (!pr.width) return;
    Array.from(p.children).forEach(c => {
      const cr = c.getBoundingClientRect();
      if (!cr.width) return;
      if (cr.left < pr.left - 2 || cr.right > pr.right + 2) {
        out.outside.push({ parent: (p.className || '').toString().slice(0, 26), child: (c.className || '').toString().slice(0, 26), dl: Math.round(cr.left - pr.left), dr: Math.round(cr.right - pr.right) });
      }
    });
  });

  // 6. is any content element actually painted over?
  const contentSel = 'h2, h3, p, dd, .watch__name, .poster-card__title, .rec__title, .rec__what, .share__btn, .trailer__play, .facts dd, .cast__name';
  const nodes = Array.from(document.querySelectorAll(contentSel)).filter(el => {
    const t = (el.textContent || '').trim();
    if (!t) return false;
    const r = el.getBoundingClientRect();
    return r.width > 8 && r.height > 6;
  }).slice(0, 160);

  for (const el of nodes) {
    el.scrollIntoView({ block: 'center', behavior: 'instant' });
    await sleep(16);
    const r = el.getBoundingClientRect();
    if (r.top < 0 || r.bottom > innerHeight) continue;
    const pts = [[r.left + r.width / 2, r.top + r.height / 2], [r.left + 6, r.top + r.height / 2], [r.right - 6, r.top + r.height / 2]];
    for (const [x, y] of pts) {
      if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) continue;
      const top = document.elementFromPoint(x, y);
      if (!top) continue;
      if (top === el || el.contains(top) || top.contains(el)) continue;
      const cs = getComputedStyle(top);
      if (cs.position === 'fixed' || cs.position === 'sticky') continue;   // the topbar lives here
      if (top.classList.contains('film__bg') || top.classList.contains('lightbox')) continue;
      out.covered.push({
        text: (el.textContent || '').trim().slice(0, 30),
        tag: el.tagName + '.' + (el.className || '').toString().slice(0, 20),
        by: top.tagName + '.' + (top.className || '').toString().slice(0, 26),
        pos: cs.position,
      });
      break;
    }
  }
  window.scrollTo(0, 0);
  return out;
})()`;

const problems = [];

async function run() {
  ws = new WebSocket(await target());
  await new Promise((r) => (ws.onopen = r));
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && waiters.has(m.id)) {
      const { res, rej } = waiters.get(m.id);
      waiters.delete(m.id);
      m.error ? rej(new Error(m.error.message)) : res(m.result);
    }
  };
  await send('Page.enable');
  await send('Runtime.enable');

  for (const [tlabel, scheme] of THEMES) {
  for (const [label, w, h] of WIDTHS) {
    await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 });
    await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] });
    console.log(`\n  ══ ${tlabel} · ${label} (${w}px) ══`);
    for (const [name, path] of PAGES) {
      const url = BASE + path + '?audit=' + Date.now();
      await send('Page.navigate', { url });
      await sleep(1800);
      await evaluate(`(async () => {
        const h = document.body.scrollHeight;
        for (let y = 0; y < h; y += 700) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 60)); }
        window.scrollTo(0, 0);
        return 1;
      })()`);
      const res = await evaluate(AUDIT);
      const n = res.covered.length + res.broken.length + res.overflowX.length + res.textClip.length + res.tiny.length + res.outside.length;
      console.log(`  ${n === 0 ? '✓' : '✗'} ${name.padEnd(18)} ${n === 0 ? 'পরিষ্কার' : n + ' সমস্যা'}`);
      if (n) problems.push({ where: `${tlabel} · ${label} · ${name}`, res });
    }
  }
  }

  console.log('\n  ── বিস্তারিত ──');
  if (!problems.length) console.log('  কোনো সমস্যা পাওয়া যায়নি');
  for (const p of problems) {
    console.log(`\n  ● ${p.where}`);
    const r = p.res;
    if (r.covered.length) { console.log('    ঢেকে রাখা টেক্সট:'); r.covered.slice(0, 6).forEach((c) => console.log(`      “${c.text}” (${c.tag}) ← ${c.by} [${c.pos}]`)); }
    if (r.broken.length) { console.log('    ভাঙা ছবি:'); r.broken.slice(0, 6).forEach((c) => console.log(`      ${c.alt} — …${c.src}`)); }
    if (r.overflowX.length) { console.log('    পেজ চওড়া হয়ে গেছে:'); r.overflowX.forEach((c) => console.log(`      scroll ${c.scroll} > ${c.vw} :: ${c.wide.map((x) => x.tag + '.' + x.cls).join(', ')}`)); }
    if (r.textClip.length) { console.log('    টেক্সট কাটা:'); r.textClip.slice(0, 6).forEach((c) => console.log(`      “${c.t}” ${c.sw}>${c.cw}`)); }
    if (r.tiny.length) { console.log('    চেপে যাওয়া সেকশন:'); r.tiny.slice(0, 4).forEach((c) => console.log(`      h=${c.h} #${c.id} “${c.t}”`)); }
    if (r.outside.length) { console.log('    বাবাকে ছাড়িয়ে যাওয়া চাইল্ড:'); r.outside.slice(0, 6).forEach((c) => console.log(`      ${c.parent} → ${c.child} (left ${c.dl}, right ${c.dr})`)); }
  }

  chrome.kill();
  process.exit(0);
}

run().catch((e) => { console.error('  ত্রুটি:', e.message); chrome.kill(); process.exit(1); });
