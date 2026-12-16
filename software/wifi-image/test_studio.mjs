// Exercise the real Studio settings UI without connecting to a board.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const browser = await chromium.launch({ executablePath: process.env.CHROME });
try {
  for (const clean of [false, true]) await exercise(clean);
} finally {
  await browser.close();
}

async function exercise(clean) {
  const page = await browser.newPage({ viewport: { width: 375, height: 812 } });
  page.setDefaultTimeout(5000);
  page.on('dialog', d => d.accept());
  page.on('pageerror', e => console.error(e));
  const origin = 'http://localhost:8000';
  const calls = [], pending = { slot: 'B', digest: 'c'.repeat(64) };
  const headers = { 'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Credentials': 'true',
    'Access-Control-Allow-Methods': 'GET, POST', 'Access-Control-Allow-Headers': 'X-CSRF, Content-Type' };
  const stage = clean ? '/stage-clean' : '/stage', activate = clean ? '/activate-clean' : '/activate';
  let idle = false;
  await page.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url()), path = url.pathname;
    if (url.origin === origin) {
      if (path === '/') return route.fulfill({ contentType: 'text/html', body: '<main></main>' });
      if (!path.endsWith('.js')) return route.abort();
      return route.fulfill({ contentType: 'text/javascript',
        body: await readFile(new URL('../studio/web' + path, import.meta.url)) });
    }
    assert.equal(url.origin, 'http://localhost:8445');
    if (req.method() === 'OPTIONS') return route.fulfill({ headers });
    calls.push(path);
    if (path !== '/capability') assert.equal(req.headers()['x-csrf'], 'test');
    if (path === stage) assert.equal(req.postDataBuffer().length, 500);
    if ([activate, '/restart'].includes(path)) assert.equal(req.postData(), pending.digest);
    const data = {
      '/capability': { protocol: 'duck-ota-v1' }, '/status': { active: 'A', default: 'A', clean_install: true },
      [stage]: { ...pending, clean }, [activate]: { active: 'A', default: 'B', pending },
      '/restart': idle ? { rebooting: true } : { ok: false, error: 'idle' }
    };
    return route.fulfill({ headers, json: { ok: true, ...data[path] } });
  });
  await page.goto(origin + '/?lang=ru');
  await page.evaluate(async () => {
    const { html, render } = await import('./vendor/preact-htm.module.js');
    const { UpdateSettings } = await import('./settings-updates.js');
    const api = async () => ({ ok: true, available: true });
    window.show = ota => render(html`<${UpdateSettings} api=${api} csrf="test" ota=${ota} />`,
      document.querySelector('main'));
    window.show(false);
  });
  await page.waitForSelector('[data-updates]');
  assert.equal(await page.locator('[data-wifi-image]').count(), 0);
  assert.deepEqual(calls, []);
  await page.evaluate(() => window.show(true));
  const ui = page.locator('[data-wifi-image]');
  await ui.locator('[data-clean]').waitFor();
  assert.equal(await ui.locator('[data-clean]').isChecked(), false);
  if (clean) await ui.locator('[data-clean]').check();
  await ui.locator('input[type=file]').setInputFiles({ name: 'test.img.duck', mimeType: 'application/octet-stream',
    buffer: Buffer.alloc(500) });
  await ui.locator('[data-stage]').click();
  await ui.locator('[data-activate]').click();
  await ui.locator('[data-restart]').click();
  await ui.locator('[role=alert]').waitFor();
  idle = true;
  await ui.locator('[data-restart]').click();
  await ui.locator('[role=status]').waitFor();
  assert.deepEqual(calls, ['/capability', '/status', stage, activate, '/restart', '/restart']);
  console.log('PASS', stage, await ui.locator('[role=status]').innerText());
  await page.close();
}
