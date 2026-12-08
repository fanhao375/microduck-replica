// 走路体检「按固定指令走」的端到端：连本机无头 Edge（CDP），打开 Studio（假 robotd，模型接管站着），
// 填动作 / 速度 / 时长、点开始（确认框点「确定」）、等它自己走完出报告；再开始一次、中途点「停」。
// 每一步的结果用 JSON 打到 stdout，由 tests/test_walkcheck_drive_e2e.py 拿假 robotd 收到的 robot.move 核对。
// 最后让假 configd 说实体手柄连着，看「开始」灰掉。
//   node tests/walkcheck_drive_e2e.mjs --url http://127.0.0.1:18143/ --cdp 9393 --fake 17094 [--shots <截图目录>]
import { writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import net from 'node:net';

const arg = (k, d) => { const i = process.argv.indexOf(`--${k}`); return i > 0 ? process.argv[i + 1] : d; };
const BASE = arg('url');
const CDP = arg('cdp');
const SHOTS = arg('shots', '');
const FAKE = Number(arg('fake'));
if (SHOTS) mkdirSync(SHOTS, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => process.stderr.write(`[walkcheck-drive-e2e] ${a.join(' ')}\n`);

const page = await (await fetch(`http://127.0.0.1:${CDP}/json/new?about:blank`, { method: 'PUT' })).json();
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r, { once: true }));
let id = 0;
const waiting = new Map();
const errors = [];
ws.addEventListener('message', (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map((a) => a.value ?? a.description).join(' '));
});
const send = (method, params = {}) => new Promise((r) => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const js = async (expression) => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) throw new Error(`页面里出错：${r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text}`);
  return r.result?.result?.value;
};
const text = (sel) => js(`(document.querySelector(${JSON.stringify(sel)})?.innerText || '').replace(/\\s+/g, ' ').trim()`);
const waitFor = async (expr, what, timeout = 20000) => {
  const end = Date.now() + timeout;
  while (Date.now() < end) { if (await js(expr)) return true; await sleep(100); }
  throw new Error(`${timeout / 1000} 秒没等到：${what}。页面现在：${(await text('.check-page')).slice(0, 600)}`);
};
const click = (sel) => js(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) throw new Error('找不到 ${sel}'); e.click(); return true; })()`);
const setVal = (sel, v, ev = 'input') => js(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) throw new Error('找不到 ${sel}');
  e.value = ${JSON.stringify(String(v))}; e.dispatchEvent(new Event(${JSON.stringify(ev)}, { bubbles: true })); return true; })()`);
async function shot(name) {
  if (!SHOTS) return;
  const res = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
  writeFileSync(join(SHOTS, name), Buffer.from(res.result.data, 'base64'));
  log('截图', name);
}
const view = (w, h, mobile) => send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile });

await send('Runtime.enable');
await send('Page.enable');
await send('Page.bringToFront');
await send('Emulation.setFocusEmulationEnabled', { enabled: true });
await view(1440, 1000, false);
const out = { errors, steps: {} };

await send('Page.navigate', { url: `${BASE}#/check` });
await waitFor(`!!document.querySelector('.check-fixed-go') && !document.querySelector('.check-fixed-go').disabled`, '「开始」能点');
// 确认框：记下问了什么，点「确定」
await js(`window.__asked = []; window.confirm = (m) => { window.__asked.push(m); return true; }; true`);
out.steps.form = { options: await js(`[...document.querySelectorAll('.check-fixed select option')].map((o) => o.innerText.trim())`),
  pct: await js(`document.querySelectorAll('.check-fixed input')[0].value`), secs: await js(`document.querySelectorAll('.check-fixed input')[1].value`),
  tip: await text('.check-fixed > p'), startButtons: await js(`document.querySelectorAll('.check-start').length`) };
await shot('drive-form.png');

// 第一次：前进 50%、保持 1 秒，自己走完
await setVal('.check-fixed select', 'forward', 'change');
await js(`(() => { const i = document.querySelectorAll('.check-fixed input'); i[0].value = '50'; i[0].dispatchEvent(new Event('input', { bubbles: true }));
  i[1].value = '1'; i[1].dispatchEvent(new Event('input', { bubbles: true })); return true; })()`);
await sleep(100);
await click('.check-fixed-go');
await waitFor(`!!document.querySelector('.check-halt')`, '「停」按钮');
await sleep(1300);
out.steps.running = { head: await text('.check-rec h3'), row: await text('.check-halt-row') };
await shot('drive-running.png');
await waitFor(`!document.querySelector('.check-halt') && !!document.querySelector('.check-report')`, '走完出报告', 30000);
await sleep(300);
out.steps.done = { asked: await js('window.__asked'), report: await text('.check-report'), list: await text('.check-list') };
await shot('drive-report.png');

// 第二次：保持 5 秒，中途点「停」
await js(`(() => { const i = document.querySelectorAll('.check-fixed input'); i[1].value = '5'; i[1].dispatchEvent(new Event('input', { bubbles: true })); return true; })()`);
await sleep(100);
const before = await js(`document.querySelector('.check-report')?.dataset.id || ''`);
await click('.check-fixed-go');
await waitFor(`!!document.querySelector('.check-halt')`, '第二次的「停」按钮');
await sleep(1500);
out.steps.haltAt = Date.now() / 1000;
await click('.check-halt');
await waitFor(`(document.querySelector('.check-report')?.dataset.id || '') !== ${JSON.stringify(before)} && !document.querySelector('.check-halt')`, '停了以后的报告', 20000);
out.steps.halted = { report: await text('.check-report') };

// 实体手柄连上（假 configd 的 pad.status 回连着）：「开始」灰掉、写明为什么；关掉以后又能点
const fakeSet = (params) => new Promise((resolve, reject) => {
  const s = net.connect(FAKE, '127.0.0.1', () => s.write(`${JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'fake.set', params })}\n`));
  let buf = '';
  s.on('data', (d) => { buf += d; if (buf.includes('\n')) { s.end(); resolve(JSON.parse(buf)); } });
  s.on('error', reject);
});
await fakeSet({ pad_connected: true });
await waitFor(`!!document.querySelector('.check-fixed-go')?.disabled`, '手柄连上以后「开始」灰掉', 30000);
out.steps.pad = { tip: await text('.check-fixed > p'), disabled: await js(`document.querySelector('.check-fixed-go').disabled`) };
await js(`window.scrollTo(0, 0)`);
await shot('drive-form-pad-connected.png');
await fakeSet({ pad_connected: false });
await waitFor(`!document.querySelector('.check-fixed-go')?.disabled`, '手柄关掉以后「开始」又能点', 30000);
out.steps.padOff = { tip: await text('.check-fixed > p') };

// 手机宽度：表单和报告不横着滚
await view(390, 844, true);
await sleep(400);
out.steps.mobile = { sw: await js('document.documentElement.scrollWidth'), cw: await js('document.documentElement.clientWidth') };
await shot('drive-mobile.png');

process.stdout.write(JSON.stringify(out));
ws.close();
