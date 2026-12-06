/** Layout gate: render the movie page at phone and desktop widths and report overflow. */
import { spawn } from 'node:child_process';
import { setTimeout as sleep } from 'node:timers/promises';

const PORT = 9334;
const URL = 'http://127.0.0.1:8898/' + (process.argv[2] || 'movie/spider-man-no-way-home-2021/');

const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars',
  `--remote-debugging-port=${PORT}`, '--user-data-dir=/tmp/cdp-layout', 'about:blank',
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
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.text);
  return r.result.value;
}

const PROBE = `(() => {
  const de = document.documentElement;
  const vw = de.clientWidth;
  const wide = [];
  document.querySelectorAll('body *').forEach((el) => {
    const r = el.getBoundingClientRect();
    if (r.width > vw + 1 && r.height > 0) {
      const cs = getComputedStyle(el);
      if (cs.position === 'fixed' || cs.overflowX === 'auto' || cs.overflowX === 'scroll') return;
      wide.push(el.tagName.toLowerCase() + '.' + (el.className || '').toString().split(' ')[0] + ' w=' + Math.round(r.width));
    }
  });
  return {
    vw,
    scrollW: de.scrollWidth,
    overflow: de.scrollWidth - vw,
    sections: [...document.querySelectorAll('section.sect')].map((s) => (s.id || s.querySelector('h2')?.textContent || '').trim()).filter(Boolean),
    wide: wide.slice(0, 8),
    hasLightbox: !!document.getElementById('lightbox'),
    reviews: document.querySelectorAll('.review').length,
    cast: document.querySelectorAll('.castgrid__item').length,
    stills: document.querySelectorAll('.gallery__btn').length,
    reviewCols: (() => { const r = document.querySelector('.reviews'); return r ? getComputedStyle(r).gridTemplateColumns.split(' ').length : 0; })(),
    castCols: (() => { const c = document.querySelector('.castgrid'); if (!c) return 0;
      const cs = getComputedStyle(c); return cs.display === 'flex' ? -1 : cs.gridTemplateColumns.split(' ').length; })(),
  };
})()`;

ws = new WebSocket(await target());
await new Promise((r) => { ws.onopen = r; });
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && waiters.has(msg.id)) {
    const w = waiters.get(msg.id);
    waiters.delete(msg.id);
    msg.error ? w.rej(new Error(msg.error.message)) : w.res(msg.result);
  }
};

await send('Page.enable');
await send('Runtime.enable');

const results = [];
for (const [label, width, height, mobile] of [['ফোন ৩৯০', 390, 844, true], ['ডেস্কটপ ১৪৪০', 1440, 900, false]]) {
  await send('Emulation.setDeviceMetricsOverride', {
    width, height, deviceScaleFactor: 1, mobile,
  });
  const cacheBust = URL + (URL.includes('?') ? '&' : '?') + 'cb=' + Date.now();
  await send('Page.navigate', { url: cacheBust });
  await sleep(2200);
  results.push([label, await evaluate(PROBE)]);
}

for (const [label, r] of results) {
  console.log(`\n  ${label}: ভিউপোর্ট ${r.vw}px · scrollWidth ${r.scrollW}px · ওভারফ্লো ${r.overflow}px`);
  console.log(`    সেকশন: ${r.sections.join(' → ')}`);
  console.log(`    কাস্ট ${r.cast} · স্টিল ${r.stills} · রিভিউ ${r.reviews} · লাইটবক্স ${r.hasLightbox ? 'আছে' : 'নেই'}`);
  console.log(`    কলাম — রিভিউ ${r.reviewCols === -1 ? 'রেল' : r.reviewCols} · কাস্ট ${r.castCols === -1 ? 'রেল (স্ক্রল)' : r.castCols}`);
  console.log(`    চওড়া এলিমেন্ট: ${r.wide.length ? r.wide.join(', ') : 'কিছু নেই'}`);
}

chrome.kill();
process.exit(0);
