/** Interaction gate: the gallery lightbox and the review expander must really work. */
import { spawn } from 'node:child_process';
import { setTimeout as sleep } from 'node:timers/promises';

const PORT = 9335;
const URL = 'http://127.0.0.1:8898/' + (process.argv[2] || 'movie/spider-man-no-way-home-2021/');

const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars',
  `--remote-debugging-port=${PORT}`, '--user-data-dir=/tmp/cdp-interact', 'about:blank',
], { stdio: 'ignore' });

let ws, id = 0;
const waiters = new Map();
const fail = [];

async function target() {
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const page = (await r.json()).find((t) => t.type === 'page');
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(250);
  }
  throw new Error('no page target');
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

const ok = (cond, label, extra) => {
  console.log(`  ${cond ? '✓' : '✗'} ${label}${extra !== undefined ? ' — ' + extra : ''}`);
  if (!cond) fail.push(label);
};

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
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
await send('Page.navigate', { url: URL });
await sleep(2200);

// gallery
const before = await evaluate(`document.getElementById('lightbox').hasAttribute('hidden')`);
ok(before, 'লাইটবক্স শুরুতে লুকানো');

await evaluate(`document.querySelectorAll('.gallery__btn')[2].click()`);
await sleep(400);
const opened = await evaluate(`(() => {
  const lb = document.getElementById('lightbox');
  const img = lb.querySelector('.lightbox__img');
  return { hidden: lb.hasAttribute('hidden'), src: (img.getAttribute('src') || '').slice(0, 60),
           lock: document.body.style.overflow, alt: img.getAttribute('alt') };
})()`);
ok(!opened.hidden, 'স্টিলে ক্লিকে লাইটবক্স খোলে');
ok(/image\.tmdb\.org/.test(opened.src), 'বড় ছবির ঠিকানা বসে', opened.src);
ok(opened.lock === 'hidden', 'খোলা থাকলে পেছনের পেজ স্ক্রল বন্ধ');
ok(/Still 3 of 8/.test(opened.alt || ''), 'ছবির alt ঠিক', opened.alt);

await evaluate(`document.querySelector('[data-lb="next"]').click()`);
await sleep(300);
const nextAlt = await evaluate(`document.querySelector('.lightbox__img').getAttribute('alt')`);
ok(/Still 4 of 8/.test(nextAlt), 'পরের ছবিতে যায়', nextAlt);

await evaluate(`document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))`);
await sleep(300);
const closed = await evaluate(`({ hidden: document.getElementById('lightbox').hasAttribute('hidden'), lock: document.body.style.overflow })`);
ok(closed.hidden, 'Escape-এ বন্ধ হয়');
ok(closed.lock === '', 'স্ক্রল আবার চালু');

// review expander
const rev = await evaluate(`(() => {
  const card = document.querySelector('.review');
  const body = card.querySelector('.review__body');
  const clamped = getComputedStyle(body).webkitLineClamp;
  card.querySelector('[data-review-toggle]').click();
  return { clamped, open: card.getAttribute('data-open'), lines: getComputedStyle(body).webkitLineClamp };
})()`);
ok(rev.clamped === '4', 'রিভিউ শুরুতে ৪ লাইনে সীমিত', rev.clamped);
ok(rev.open === '1', '“Read more”-এ পুরো লেখা খোলে');

// trailer facade
const tr = await evaluate(`(() => {
  const btn = document.querySelector('.trailer__play');
  btn.click();
  const iframe = document.querySelector('.trailer__frame iframe');
  return iframe ? iframe.getAttribute('src').slice(0, 70) : '';
})()`);
ok(/youtube-nocookie\.com\/embed\//.test(tr), 'ট্রেইলারে ক্লিকে প্লেয়ার বসে', tr);

// "More like this" tabs
const tabs = await evaluate(`(() => {
  const all = Array.from(document.querySelectorAll('.tabs__tab'));
  if (all.length < 2) return null;
  const before = Array.from(document.querySelectorAll('.tabs__panel')).filter(p => !p.hasAttribute('hidden')).map(p => p.getAttribute('data-view'));
  all[1].click();
  const after = Array.from(document.querySelectorAll('.tabs__panel')).filter(p => !p.hasAttribute('hidden')).map(p => p.getAttribute('data-view'));
  const sel = all[1].getAttribute('aria-selected');
  return { count: all.length, before, after, sel };
})()`);
ok(tabs && tabs.count === 3, '“More like this”-এ তিনটি ভিউ', tabs && tabs.count);
ok(tabs && tabs.before.length === 1 && tabs.after.length === 1 && tabs.before[0] !== tabs.after[0], 'ট্যাবে ক্লিকে প্যানেল বদলায়', tabs && tabs.after);
ok(tabs && tabs.sel === 'true', 'নির্বাচিত ট্যাব চিহ্নিত হয়');

console.log(`\n  ফল: ${fail.length === 0 ? 'সব পাস' : fail.length + ' ব্যর্থ'}`);
chrome.kill();
process.exit(fail.length ? 1 : 0);
