// 「玩法」页在真浏览器里画出来：四个玩法 + 小习惯，桌面和手机宽度各截一张，没有浏览器报错。
// 由 tests/test_play_e2e.py 起假主程序和 Studio 后调用。
import { mkdirSync, writeFileSync } from 'node:fs';
const arg = (key) => process.argv[process.argv.indexOf(`--${key}`) + 1];
const shots = arg('shots'); mkdirSync(shots, { recursive: true });
const target = await (await fetch(`http://127.0.0.1:${arg('cdp')}/json/new?about:blank`, { method: 'PUT' })).json();
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve) => ws.addEventListener('open', resolve, { once: true }));
let nextId = 0; const pending = new Map(); const errors = [];
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++nextId; const timer = setTimeout(() => { pending.delete(id); reject(Error(`CDP timeout: ${method}`)); }, 30000);
  pending.set(id, (m) => { clearTimeout(timer); m.error ? reject(Error(JSON.stringify(m.error))) : resolve(m.result); });
  ws.send(JSON.stringify({ id, method, params }));
});
ws.addEventListener('message', (event) => {
  const m = JSON.parse(event.data);
  if (pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map((a) => a.value || a.description).join(' '));
});
const js = async (expression) => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result?.value;
};
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const wait = async (expression, what, timeout = 20000) => {
  const end = Date.now() + timeout;
  while (Date.now() < end) { if (await js(expression)) return; await sleep(150); }
  throw Error(`Timeout: ${what}\n${await js('document.body.innerText.slice(0,3000)')}\nBrowser errors: ${JSON.stringify(errors)}`);
};
const shot = async (name, full = false) => {
  let clip;
  if (full) {
    const h = await js('Math.ceil(document.documentElement.scrollHeight)');
    const w = await js('innerWidth');
    clip = { x: 0, y: 0, width: w, height: Math.min(h, 6000), scale: 1 };
  }
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: full, ...(clip ? { clip } : {}) });
  writeFileSync(`${shots}/${name}.png`, Buffer.from(r.data, 'base64'));
};

await send('Page.enable'); await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1360, height: 900, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: arg('url') + '#/play' });
await wait(`document.querySelector('.pl-page') && document.body.innerText.includes('小习惯（默认关）')`, '玩法页');
await wait(`[...document.querySelectorAll('.pl-switch')].some((b) => b.getAttribute('aria-label') === '东张西望' && !b.disabled)`, '主程序报的能力到了（东张西望可开）');
await wait(`[...document.querySelectorAll('.pl-field input')].length >= 5`, '设置输入框');
const report = await js(`(() => {
  const cards = [...document.querySelectorAll('.pl-card h2')].map((h) => h.firstChild.textContent.trim());
  const nav = [...document.querySelectorAll('nav.nav a')].map((a) => a.textContent.trim());
  const sw = [...document.querySelectorAll('.pl-switch')].map((b) => ({ label: b.getAttribute('aria-label'), on: b.getAttribute('aria-checked'), disabled: b.disabled }));
  const idle = [...document.querySelectorAll('.pl-card')].find((c) => c.textContent.includes('东张西望'));
  return { cards, nav, switches: sw, idleText: idle?.textContent || '', current: document.querySelector('nav.nav a[aria-current="page"]')?.textContent };
})()`);
// 点追激光的开关，标签要在几秒内跟着主程序翻过来（页面不刷新）
const laserState = () => js(`document.querySelector('[data-state="laser"]')?.textContent.trim()`);
const laserTrace = [];
const flip = [await laserState()];
for (const want of ['开着', '关着']) {
  await js(`document.querySelector('[data-card="laser"] .pl-switch').click()`);
  const end = Date.now() + 8000;
  let now = await laserState();
  while (now !== want && Date.now() < end) { laserTrace.push(now); await sleep(100); now = await laserState(); }
  flip.push(now);
}
report.laserFlip = flip; report.laserTrace = laserTrace;
report.laserCustomized = await js(`!!document.querySelector('[data-customized="laser"]') && document.querySelector('[data-card="laser"]').textContent.includes('开关照常能用')`);
report.liveBadges = await js(`(() => {
  const out = {};
  const sub = [...document.querySelectorAll('.pl-sub')].find((d) => d.textContent.includes('允许合唱'));
  out['允许合唱'] = sub?.querySelector('.pl-badge')?.textContent.trim();
  out['东张西望'] = document.querySelector('[data-card="idle"] .pl-badge')?.textContent.trim();
  return out;
})()`);
await sleep(300);
await shot('play-desktop', true);
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await sleep(600);
const mobileFits = await js('document.documentElement.scrollWidth <= innerWidth + 1');
await shot('play-mobile', false);
console.log(JSON.stringify({ errors, mobileFits, ...report }));
ws.close();
