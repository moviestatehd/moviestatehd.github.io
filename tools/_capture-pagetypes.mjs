/** Full-page shots of every non-movie page type, both widths, sticky bar hidden. */
import { spawn } from 'node:child_process';
import { setTimeout as sleep } from 'node:timers/promises';
import { writeFileSync } from 'node:fs';

const PORT = 9343;
const BASE = 'http://127.0.0.1:8898/';
const OUT = 'shots/preview/';

const PAGES = [
  ['home', ''],
  ['genre', 'genre/action/'],
  ['year', 'year/2021/'],
  ['search', 'search/'],
  ['notfound', '404.html'],
];

const WIDTHS = [
  ['d', 1280, 900],
  ['m', 390, 844],
];

const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars',
  `--remote-debugging-port=${PORT}`, '--user-data-dir=/tmp/cdp-pagetypes', 'about:blank',
], { stdio: 'ignore' });

let ws, id = 0;
const waiters = new Map();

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

  for (const [wlabel, w, h] of WIDTHS) {
    await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 });
    for (const [name, path] of PAGES) {
      await send('Page.navigate', { url: BASE + path + '?shot=' + Date.now() });
      await sleep(1700);
      const size = await evaluate(`(async () => {
        const sleep = (ms) => new Promise(r => setTimeout(r, ms));
        const H = document.body.scrollHeight;
        for (let y = 0; y < H; y += 600) { window.scrollTo(0, y); await sleep(70); }
        window.scrollTo(0, 0);
        await Promise.race([
          Promise.all(Array.from(document.images).filter(i => !i.complete).map(i => new Promise(r => { i.onload = i.onerror = r; }))),
          new Promise(r => setTimeout(r, 3500))
        ]);
        const b = document.querySelector('.topbar'); if (b) b.style.visibility = 'hidden';
        await sleep(150);
        return { w: innerWidth, h: Math.min(document.body.scrollHeight, 4200) };
      })()`);
      const shot = await send('Page.captureScreenshot', {
        format: 'png',
        clip: { x: 0, y: 0, width: size.w, height: size.h, scale: 1 },
        captureBeyondViewport: true,
      });
      const file = `${OUT}pt-${name}-${wlabel}.png`;
      writeFileSync(file, Buffer.from(shot.data, 'base64'));
      console.log(`  ✓ ${file} (${size.w}x${size.h})`);
    }
  }
  chrome.kill();
  process.exit(0);
}

run().catch((e) => { console.error('  ত্রুটি:', e.message); chrome.kill(); process.exit(1); });
