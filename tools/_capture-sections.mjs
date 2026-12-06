/** Capture section screenshots at phone and desktop widths (real rendered pixels). */
import { spawn } from 'node:child_process';
import { setTimeout as sleep } from 'node:timers/promises';
import { writeFileSync } from 'node:fs';

const PORT = 9336;
const URL = 'http://127.0.0.1:8898/movie/spider-man-no-way-home-2021/';
const SHOTS = [
  ['mobile-watch', 390, 844, '#where-to-watch'],
  ['mobile-cast', 390, 844, '#cast'],
  ['mobile-gallery', 390, 844, '#gallery'],
  ['mobile-reviews', 390, 844, '#reviews'],
  ['desk-cast', 1280, 900, '#cast'],
  ['desk-reviews', 1280, 900, '#reviews'],
];

const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars',
  `--remote-debugging-port=${PORT}`, '--user-data-dir=/tmp/cdp-shots', 'about:blank',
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

let lastW = 0;
for (const [name, width, height, sel] of SHOTS) {
  if (width !== lastW) {
    await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    await send('Page.navigate', { url: URL });
    await sleep(2000);
    lastW = width;
  }
  const box = await evaluate(`(() => {
    const el = document.querySelector('${sel}');
    if (!el) return null;
    el.scrollIntoView({ block: 'start' });
    const r = el.getBoundingClientRect();
    // clip is in page coordinates, not viewport coordinates
    return { x: 0, y: Math.max(0, r.top + window.scrollY), width: ${width}, height: Math.min(${height}, r.height) };
  })()`);
  if (!box) { console.log(`  ✗ ${name}: ${sel} নেই`); continue; }
  await sleep(500);
  const shot = await send('Page.captureScreenshot', {
    format: 'png',
    clip: { x: box.x, y: box.y, width: box.width, height: box.height, scale: 1 },
    captureBeyondViewport: true,
  });
  const buf = Buffer.from(shot.data, 'base64');
  writeFileSync(`shots/preview/${name}.png`, buf);
  console.log(`  ✓ ${name}.png ${Math.round(buf.length / 1024)}KB (${Math.round(box.width)}x${Math.round(box.height)})`);
}

chrome.kill();
process.exit(0);
