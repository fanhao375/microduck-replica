// 走路体检页的端到端：连本机无头 Edge（CDP），打开 Studio（假 robotd，模型接管站着），
// 真点「左移」录一段、结束、看报告、填落点，再录「右移」和第二次「左移」，看两种对比出没出来。
// 每一步的结果用 JSON 打到 stdout，由 tests/test_walkcheck_e2e.py 判断。
//   node tests/walkcheck_e2e.mjs --url http://127.0.0.1:18141/ --cdp 9391 [--shots <截图目录>]
import { writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

const arg = (k, d) => { const i = process.argv.indexOf(`--${k}`); return i > 0 ? process.argv[i + 1] : d; };
const BASE = arg('url');
const CDP = arg('cdp');
const SHOTS = arg('shots', '');
if (SHOTS) mkdirSync(SHOTS, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => process.stderr.write(`[walkcheck-e2e] ${a.join(' ')}\n`);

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
const waitFor = async (expr, what, timeout = 15000) => {
  const end = Date.now() + timeout;
  while (Date.now() < end) { if (await js(expr)) return true; await sleep(100); }
  throw new Error(`${timeout / 1000} 秒没等到：${what}。页面现在：${(await text('.check-page')).slice(0, 600)}`);
};
const click = (sel) => js(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) throw new Error('找不到 ${sel}'); e.click(); return true; })()`);
const type = (sel, v) => js(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) throw new Error('找不到 ${sel}');
  e.value = ${JSON.stringify(String(v))}; e.dispatchEvent(new Event('input', { bubbles: true })); return true; })()`);
async function shot(name) {
  if (!SHOTS) return;
  const res = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
  writeFileSync(join(SHOTS, name), Buffer.from(res.result.data, 'base64'));
  log('截图', name);
}
async function view(w, h, mobile) {
  await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile });
}
// 录一段：点动作、等一会儿、结束，等这一段的报告出来
async function record(action, ms) {
  const before = await js(`document.querySelector('.check-report')?.dataset.id || ''`);
  await click(`.check-start[data-action="${action}"]`);
  await waitFor(`!!document.querySelector('.check-stop')`, `开始录 ${action}`);
  await sleep(ms);
  const live = await text('.check-rec h3');
  await click('.check-stop');
  await waitFor(`(document.querySelector('.check-report')?.dataset.id || '') !== ${JSON.stringify(before)} && !document.querySelector('.check-stop')`, `${action} 的报告`);
  return live;
}

await send('Runtime.enable');
await send('Page.enable');
await send('Page.bringToFront');
await send('Emulation.setFocusEmulationEnabled', { enabled: true });
await view(1440, 1000, false);
const out = { errors, steps: {} };

await send('Page.navigate', { url: `${BASE}#/check` });
await waitFor(`document.querySelectorAll('.check-start').length > 5 && !document.querySelector('.check-start').disabled`, '动作按钮');
out.steps.open = { actions: await js(`[...document.querySelectorAll('.check-start')].map((b) => b.innerText.trim())`),
  nav: await js(`[...document.querySelectorAll('nav:not(.tabbar) a')].map((a) => a.getAttribute('href'))`),
  head: await text('.check-page .sv-head'), empty: await text('.check-list') };
await shot('check-empty.png');

const live1 = await record('left', 1600);
out.steps.left = { live: live1, report: await text('.check-report'), list: await text('.check-list'),
  tables: await js(`document.querySelectorAll('.check-report .check-table').length`),
  rows: await js(`document.querySelectorAll('.check-report .check-all tbody tr').length`) };

await type('.check-land label:nth-of-type(1) input', '-8.5');
await type('.check-land label:nth-of-type(2) input', '41');
await type('.check-land .check-note input', '平躺校完第一次');
await click('.check-save');
await waitFor(`/落点 往前 -8\\.5 cm 往左 \\+41\\.0 cm/.test(document.querySelector('.check-list').innerText.replace(/\\s+/g, ' '))`, '落点进了列表');
out.steps.land = { list: await text('.check-list'), fwd: await js(`document.querySelector('.check-land label:nth-of-type(1) input').value`) };

await record('right', 1600);
out.steps.right = { report: await text('.check-report'), cmp: await js(`[...document.querySelectorAll('.check-cmp h4')].map((h) => h.innerText.replace(/\\s+/g, ' ').trim())`) };
await record('left', 1600);
out.steps.left2 = { cmp: await js(`[...document.querySelectorAll('.check-cmp h4')].map((h) => h.innerText.replace(/\\s+/g, ' ').trim())`),
  cmpRows: await js(`[...document.querySelectorAll('.check-cmp')].map((c) => c.querySelectorAll('tbody tr').length)`),
  count: await js(`document.querySelectorAll('.check-list .tune-rec').length`) };
await js(`document.querySelector('.check-all').open = true`);
await shot('check-report.png');

// 丢掉一段：不进列表
await click('.check-start[data-action="stand"]');
await waitFor(`!!document.querySelector('.check-drop')`, '开始录站着不动');
await sleep(400);
await click('.check-drop');
await waitFor(`!document.querySelector('.check-drop') && !!document.querySelector('.check-start')`, '丢掉以后回到动作按钮');
out.steps.drop = { count: await js(`document.querySelectorAll('.check-list .tune-rec').length`), msg: await text('.banner') };

// 对背板基准：假主程序放的是站着的帧，当「立着贴竖直面」录两次；当「平躺」录一次（应该报不能用）
const hasApply = () => js(`!!document.querySelector('.check-ref-apply')`);
await record('wall', 1500);
out.steps.wall1 = { report: await text('.check-report'), apply: await hasApply() };
await record('wall', 1500);
out.steps.wall2 = { report: await text('.check-report'), apply: await hasApply(), list: await text('.check-list') };
await shot('check-ref.png');
await record('lie', 1500);
out.steps.lie = { report: await text('.check-report'), apply: await hasApply() };

// 手机宽度：整页不横向滚（表格在卡片里自己滚）
await view(390, 844, true);
await sleep(400);
out.steps.mobile = { sw: await js('document.documentElement.scrollWidth'), cw: await js('document.documentElement.clientWidth') };
await shot('check-mobile.png');


process.stdout.write(JSON.stringify(out));
ws.close();
