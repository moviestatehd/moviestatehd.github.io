/** Search page: empty state, typing state, clearing, and layout at both widths. */
import { spawn } from 'node:child_process';
import { setTimeout as sleep } from 'node:timers/promises';
import { writeFileSync } from 'node:fs';

const PORT = 9344;
const BASE = 'http://127.0.0.1:8898/search/';

const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars',
  `--remote-debugging-port=${PORT}`, '--user-data-dir=/tmp/cdp-search', 'about:blank',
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
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.text + ' ' + (r.exceptionDetails.exception?.description || ''));
  return r.result.value;
}

let fails = 0;
function check(label, ok, detail = '') {
  console.log(`  ${ok ? '✓' : '✗'} ${label}${detail ? ' — ' + detail : ''}`);
  if (!ok) fails++;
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

  for (const [wlabel, w, h] of [['ফোন', 390, 844], ['ডেস্কটপ', 1280, 900]]) {
    await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 });
    await send('Page.navigate', { url: BASE + '?t=' + Date.now() });
    await sleep(1800);

    console.log(`\n  ══ ${wlabel} (${w}px) ══`);

    const emptyState = await evaluate(`(() => {
      const b = document.getElementById('browse');
      const f = document.getElementById('found');
      return {
        browseVisible: !!b && !b.hidden,
        foundHidden: !!f && f.hidden,
        cards: b ? b.querySelectorAll('.card').length : 0,
        chips: b ? b.querySelectorAll('.chip').length : 0,
        height: document.body.scrollHeight,
        overflow: document.documentElement.scrollWidth - innerWidth,
        browseHeight: b ? Math.round(b.getBoundingClientRect().height) : 0,
      };
    })()`);
    check('খালি অবস্থায় জেনার + কার্ড দেখায়', emptyState.browseVisible && emptyState.foundHidden);
    check('১২টি কার্ড', emptyState.cards === 12, `${emptyState.cards}টি`);
    check('জেনার চিপ আছে', emptyState.chips >= 10, `${emptyState.chips}টি`);
    check('পেজ আর ফাঁকা নয়', emptyState.browseHeight > 900, `ব্রাউজ ব্লক ${emptyState.browseHeight}px`);
    check('অনুভূমিক ওভারফ্লো নেই', emptyState.overflow <= 0, `${emptyState.overflow}px`);

    if (w === 1280) {
      const shot = await send('Page.captureScreenshot', {
        format: 'png',
        clip: { x: 0, y: 0, width: w, height: Math.min(emptyState.height, 2400), scale: 1 },
        captureBeyondViewport: true,
      });
      writeFileSync('shots/preview/search-empty-d.png', Buffer.from(shot.data, 'base64'));
    } else {
      const shot = await send('Page.captureScreenshot', {
        format: 'png',
        clip: { x: 0, y: 0, width: w, height: Math.min(emptyState.height, 2400), scale: 1 },
        captureBeyondViewport: true,
      });
      writeFileSync('shots/preview/search-empty-m.png', Buffer.from(shot.data, 'base64'));
    }

    // type a query
    const typed = await evaluate(`(async () => {
      const sleep = (ms) => new Promise(r => setTimeout(r, ms));
      const input = document.getElementById('q');
      input.value = 'dune';
      input.dispatchEvent(new Event('input', { bubbles: true }));
      await sleep(1200);
      const b = document.getElementById('browse');
      const f = document.getElementById('found');
      const cards = document.querySelectorAll('#results .card');
      const first = cards[0];
      return {
        browseHidden: !!b && b.hidden,
        foundVisible: !!f && !f.hidden,
        results: cards.length,
        count: (document.getElementById('count') || {}).textContent || '',
        hasRating: !!(first && first.querySelector('.card__rating')),
        hasGenres: !!(first && first.querySelector('.card__genres')),
        hasVotes: !!(first && first.querySelector('.card__votes')),
        firstTitle: first ? first.querySelector('.card__title').textContent : '',
        firstHref: first ? first.getAttribute('href') : '',
        overflow: document.documentElement.scrollWidth - innerWidth,
        url: location.search,
      };
    })()`);
    check('টাইপ করলে ব্রাউজ ব্লক লুকায়', typed.browseHidden && typed.foundVisible);
    check('ফলাফল এসেছে', typed.results > 0, `${typed.results}টি`);
    check('গণনা লেখা দেখায়', /matching/.test(typed.count), typed.count);
    check('ফলাফলের কার্ডে রেটিং', typed.hasRating);
    check('ফলাফলের কার্ডে জেনার', typed.hasGenres);
    check('ফলাফলের কার্ডে ভোট', typed.hasVotes);
    check('লিংক ঠিক', /^\/movie\//.test(typed.firstHref || ''), typed.firstHref);
    check('টাইপ করার পরেও ওভারফ্লো নেই', typed.overflow <= 0, `${typed.overflow}px`);
    check('URL-এ q বসে', /q=dune/.test(typed.url), typed.url);

    // clear
    const cleared = await evaluate(`(async () => {
      const sleep = (ms) => new Promise(r => setTimeout(r, ms));
      const input = document.getElementById('q');
      input.value = '';
      input.dispatchEvent(new Event('input', { bubbles: true }));
      await sleep(500);
      const b = document.getElementById('browse');
      const f = document.getElementById('found');
      return { browseVisible: !!b && !b.hidden, foundHidden: !!f && f.hidden, url: location.search };
    })()`);
    check('মুছলে আবার ব্রাউজ ফিরে আসে', cleared.browseVisible && cleared.foundHidden);
    check('URL পরিষ্কার', !/q=/.test(cleared.url), cleared.url || '(খালি)');
  }

  console.log(`\n  ফল: ${fails === 0 ? 'সব পাস' : fails + 'টি ব্যর্থ'}`);
  chrome.kill();
  process.exit(fails === 0 ? 0 : 1);
}

run().catch((e) => { console.error('  ত্রুটি:', e.message); chrome.kill(); process.exit(1); });
