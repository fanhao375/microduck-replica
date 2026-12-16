// 12-08 真机的样子：还没存过自己的设置，padd 自带的按键里 跳跃 在 RB 和 L3、倒立 在 A 和 十字左（旧「动作」页绑的 + 出厂的）。
// 页面要：说清要整理什么、「改」按手柄上的键（RT）就换、存下的文件没有重复也没有 R3。由 tests/test_pad_keys_e2e.py 的第二个测试调用。
import { mkdirSync, writeFileSync, readFileSync } from 'node:fs';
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

const live = arg('live'); const keysFile = arg('keys');
const press = (buttons) => writeFileSync(live, JSON.stringify({ state: 'attached', buttons, axes: {} }));
const fileCfg = () => { try { return JSON.parse(readFileSync(keysFile, 'utf-8')); } catch { return null; } };
const rowBtn = (label, which) => `[...document.querySelectorAll('.pk-row')].find((r) => r.querySelector('.pk-name')?.firstChild?.textContent.trim() === ${JSON.stringify(label)})?.querySelector(${JSON.stringify(which)})`;
const report = {};
press({});
await send('Page.enable'); await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: arg('url') + '#/pad-keys' });
await wait(`document.querySelector('[data-tidy]') && document.querySelectorAll('.pk-row').length > 20`, '整理提示');
await js(`document.querySelector('[data-tidy]').scrollIntoView({ block: 'start' }); window.scrollBy(0, -80)`); await sleep(300);
// 「改」追激光：按手柄上的 RT
// 实时按键要先流起来（页面每 2 秒续一次 padd 旁路，快照 10 次 / 秒）：先按一下 RT 看图上亮了，再开始「改」
press({ rt: true });
await wait(`document.querySelector('[data-callout="rt"].pk-callout-on')`, '图上 RT 亮了', 15000).catch(() => {});
press({});
await wait(`!document.querySelector('[data-callout="rt"].pk-callout-on')`, '图上松开了', 15000);
await sleep(300);
report.tidy = await js(`[...document.querySelectorAll('[data-tidy] li')].map((l) => l.textContent)`);
report.caps = await js(`Object.fromEntries([...document.querySelectorAll('.pk-row')].map((r) => [r.querySelector('.pk-name').firstChild.textContent.trim(), r.querySelector('.pk-cap')?.textContent]))`);
await js(`document.querySelector('[data-tidy]').scrollIntoView({ block: 'start' }); window.scrollBy(0, -80)`); await sleep(300);
await shot('pad-keys-legacy-tidy', false);
await js(`${rowBtn('追激光', '.pk-btn')}.click()`);
await wait(`document.querySelector('.pk-listen')`, '等按键');
await sleep(800); press({ rt: true }); await sleep(1200); press({});
await wait(`document.querySelector('[data-msg]')`, '按 RT 换好');
report.note = await js(`document.querySelector('[data-msg]').className + ' ' + document.querySelector('[data-msg]').textContent`);
await sleep(800);
report.file = fileCfg();
report.tidyAfter = await js(`!!document.querySelector('[data-tidy]')`);
await js(`${rowBtn('追激光', '.pk-row-main')}.click()`); await sleep(400);
await js(`document.querySelector('.pk-note.ok[data-msg]').scrollIntoView({ block: 'start' }); window.scrollBy(0, -80)`); await sleep(300);
await shot('pad-keys-legacy-after-rt', false);
console.log(JSON.stringify({ errors, ...report }));
ws.close();
