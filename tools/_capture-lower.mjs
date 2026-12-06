import { spawn } from 'node:child_process';
import { setTimeout as sleep } from 'node:timers/promises';
import { writeFileSync } from 'node:fs';

const PORT = 9444;
const BASE = 'http://127.0.0.1:8898/' + (process.argv[2] || 'movie/spider-man-no-way-home-2021/');
const chrome = spawn('google-chrome', ['--headless=new','--no-sandbox','--disable-gpu','--hide-scrollbars',
  `--remote-debugging-port=${PORT}`,'--user-data-dir=/tmp/cdp-lower','about:blank'], { stdio: 'ignore' });
await sleep(2500);

const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
const page = list.find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let id = 0; const waiters = new Map();
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if (m.id && waiters.has(m.id)) { waiters.get(m.id)(m.result); waiters.delete(m.id); }
});
const send = (method, params = {}) => new Promise(res => { const i = ++id; waiters.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => (await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true })).result?.value;

await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: BASE });
await sleep(2500);
// scroll the whole page once so every lazy image has decoded before any clip is taken
await ev(`(async () => {
  const h = document.body.scrollHeight;
  for (let y = 0; y < h; y += 600) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 90)); }
  window.scrollTo(0, 0);
  await Promise.race([
    Promise.all(Array.from(document.images).filter(i => !i.complete).map(i => new Promise(r => { i.onload = i.onerror = r; }))),
    new Promise(r => setTimeout(r, 4000))
  ]);
  return 1;
})()`);
// A sticky topbar is painted at the viewport top, so with captureBeyondViewport it lands inside
// whatever region is being clipped. Hide it for section previews so the shot shows the real page.
await ev(`(() => { const b = document.querySelector('.topbar'); if (b) b.style.visibility = 'hidden'; return 1; })()`);
await sleep(200);

const targets = [
  ['production', '#production'],
  ['reviews', '#reviews'],
  ['related', 'section.sect:nth-of-type(1)'],
  ['share', '.share'],
];
const all = await ev(`(() => Array.from(document.querySelectorAll('section.sect')).map(s => ({
  id: s.id || '', cls: s.className, h: Math.round(s.getBoundingClientRect().height),
  head: (s.querySelector('h2') ? s.querySelector('h2').textContent : '').slice(0,40)
})))()`);
console.log('  সেকশন তালিকা:');
for (const s of all) console.log(`    ${(s.head||'(শিরোনামহীন)').padEnd(42)} h=${s.h} id=${s.id}`);

const wanted = all.map((s, i) => [s.head.replace(/[^a-z0-9]+/gi,'-').toLowerCase().slice(0,20) || `sect-${i}`, i]);
for (const [name, idx] of wanted) {
  const box = await ev(`(() => { const s = document.querySelectorAll('section.sect')[${idx}]; if (!s) return null;
    const r = s.getBoundingClientRect(); return { x:0, y: Math.max(0, r.top + window.scrollY), width: 1280, height: Math.min(1400, r.height) }; })()`);
  if (!box || box.height < 20) continue;
  const shot = await send('Page.captureScreenshot', { format: 'png', clip: { ...box, scale: 1 }, captureBeyondViewport: true });
  writeFileSync(`shots/preview/low-${name}.png`, Buffer.from(shot.data, 'base64'));
  console.log(`  ✓ low-${name}.png (1280x${Math.round(box.height)})`);
}
ws.close(); chrome.kill();
