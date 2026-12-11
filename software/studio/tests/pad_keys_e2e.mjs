// 「手柄 → 按键设置」在真浏览器里：列表 + 手柄图、选中描黄、按手柄抓一个组合键、冲突时互换、按键测试、摇杆规则；
// 手柄页的入口、动作页的链接；桌面和手机宽度各截图。由 tests/test_pad_keys_e2e.py 起假主程序、假 padd 回执和 Studio 后调用。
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
const press = (buttons, axes = {}) => writeFileSync(live, JSON.stringify({ state: 'attached', buttons, axes }));
const fileCfg = () => { try { return JSON.parse(readFileSync(keysFile, 'utf-8')); } catch { return null; } };
const rowBtn = (label, which) => `[...document.querySelectorAll('.pk-row')].find((r) => r.querySelector('.pk-name')?.firstChild?.textContent.trim() === ${JSON.stringify(label)})?.querySelector(${JSON.stringify(which)})`;
const report = {};
press({});
await send('Page.enable'); await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: arg('url') + '#/pad-keys' });
await wait(`document.querySelector('.pk-page') && document.querySelectorAll('.pk-row').length > 20 && !document.querySelector('.pk-btn[disabled]')`, '按键设置页（能改）');
report.groups = await js(`[...document.querySelectorAll('.pk-group h2')].map((h) => h.textContent)`);
report.current = await js(`document.querySelector('nav.nav a[aria-current="page"]')?.textContent`);
report.legacyNote = await js(`document.body.innerText.includes('还没有自己的按键设置')`);
report.multiKey = await js(`fetch('/api/pad-keys').then((r) => r.json()).then((j) => j.data?.multi_key)`);
report.tidyShown = await js(`!!document.querySelector('[data-tidy]')`);
report.callouts = await js(`[...document.querySelectorAll('[data-callout]')].map((g) => g.getAttribute('data-callout')).sort()`);
report.factoryRows = await js(`Object.fromEntries([...document.querySelectorAll('.pk-row')].map((r) => [r.querySelector('.pk-name').firstChild.textContent.trim(), r.querySelector('.pk-cap')?.textContent]))`);
// 选中「倒立」：十字左描黄
await js(`${rowBtn('倒立', '.pk-row-main')}.click()`);
await wait(`document.querySelector('[data-callout="dl"].pk-callout-hi')`, '十字左描黄');
await shot('pad-keys-list-diagram', true);
// LB 设成修饰键，然后「改」追激光：先按住 LB，再按 A → LB + A
await js(`[...document.querySelectorAll('.pk-check')].find((l) => l.textContent.includes('LB')).querySelector('input').click()`);
await wait(`document.querySelector('.pk-note.ok')?.textContent.includes('LB 设成修饰键')`, 'LB 修饰键存好');
// 实时按键先流起来（页面每 2 秒续一次 padd 旁路）：按一下 A 看图上亮了再开始「改」
press({ south: true });
await wait(`document.querySelector('[data-callout="south"].pk-callout-on')`, '图上 A 亮了', 15000).catch(() => {});
press({});
await wait(`!document.querySelector('[data-callout="south"].pk-callout-on')`, '图上松开了', 15000);
await sleep(300);
await js(`${rowBtn('追激光', '.pk-btn')}.click()`);
await wait(`document.querySelector('.pk-listen')`, '等按键');
await sleep(400); press({ lb: true }); await sleep(600); press({ lb: true, south: true }); await sleep(600);
await wait(`document.querySelector('.pk-note.ok')?.textContent.includes('追激光')`, '组合键存好');
press({}); await sleep(1200);
report.comboSaved = fileCfg()?.keys?.['lb+south'];
report.modifiers = fileCfg()?.modifiers;
await js(`${rowBtn('追激光', '.pk-row-main')}.click()`);
await sleep(500);
await shot('pad-keys-combo', true);
// 「改」前滚翻 → 从下拉选 A（现在是捡东西）：选了就换（捡东西改成不用、X 空出来），带撤销
await js(`${rowBtn('前滚翻', '.pk-btn')}.click()`);
await wait(`document.querySelector('.pk-edit select')`, '下拉');
await sleep(1000);
report.editStill = await js(`[!!document.querySelector('.pk-edit select'), document.querySelector('.pk-note')?.textContent || '']`);
if (!report.editStill[0]) throw Error('edit closed: ' + JSON.stringify(report.editStill) + JSON.stringify(errors));
await js(`(() => { const s = document.querySelector('.pk-edit select'); s.value = 'south'; s.dispatchEvent(new Event('change', { bubbles: true })); })()`);
await wait(`document.querySelector('.pk-note.ok')?.textContent.includes('前滚翻')`, '换好');
report.conflictText = await js(`document.querySelector('.pk-note.ok').textContent`);
report.r3Option = await js(`!!document.querySelector('.pk-edit select option[value="r3"]')`);
report.afterSwap = { south: fileCfg()?.keys?.south, west: fileCfg()?.keys?.west ?? null };
await js(`[...document.querySelectorAll('.pk-note.ok .pk-btn')].find((b) => b.textContent === '撤销').click()`);
await wait(`document.querySelector('.pk-note.ok')?.textContent.includes('已撤销')`, '撤销');
await sleep(400);
report.afterUndo = { south: fileCfg()?.keys?.south, west: fileCfg()?.keys?.west ?? null };
report.lockedRows = await js(`[...document.querySelectorAll('.pk-row.locked .pk-cap')].map((c) => c.textContent)`);
report.r3Callout = await js(`document.querySelector('[data-callout="r3"]')?.textContent || ''`);
// 摇杆：把左摇杆上下改成「不用」→ 拒（没有轴管走路前后），文件不变
const before = JSON.stringify(fileCfg());
await js(`(() => { const s = document.querySelector('select[aria-label="左摇杆 上下 管什么"]'); s.value = 'none'; s.dispatchEvent(new Event('change', { bubbles: true })); })()`);
await wait(`document.querySelector('.pk-note.bad')?.textContent.includes('走路前后')`, '摇杆规则拒绝');
report.stickRefused = JSON.stringify(fileCfg()) === before;
// 按键测试：按住 LB + A、左摇杆往前推
await js(`[...document.querySelectorAll('.pk-head .pk-btn')].find((b) => b.textContent === '按键测试').click()`);
press({ lb: true, south: true }, { ly: 0.8 });
await wait(`document.querySelector('.pk-note.test li')`, '按键测试的说明');
await sleep(500);
report.testLines = await js(`[...document.querySelectorAll('.pk-note.test li')].map((l) => l.textContent)`);
report.testHold = await js(`fetch('/api/pad-keys').then((r) => r.json()).then((j) => j.ok)`);
await shot('pad-keys-key-test', false);
press({});
await js(`[...document.querySelectorAll('.pk-head .pk-btn')].find((b) => b.textContent === '结束按键测试').click()`);
// 手柄页：两块旧的折叠没了，换成「按键设置」入口
await send('Page.navigate', { url: arg('url') + '#/pad' });
await wait(`document.querySelector('[data-pad-keys-open]')`, '手柄页入口');
report.padOldPanels = await js(`[...document.querySelectorAll('details summary')].map((s) => s.textContent).filter((t) => t.includes('按键绑定') || t.includes('按键表'))`);
await js(`document.querySelector('[data-pad-keys-open]').scrollIntoView({ block: 'center' })`);
await sleep(500);
await shot('pad-page-entry', false);
// 动作页：手柄按键那一块变成链接；键名照按键设置
await send('Page.navigate', { url: arg('url') + '#/actions' });
await wait(`document.querySelector('.ac-keys-link')`, '动作页链接');
report.actionsKeycaps = await js(`document.querySelectorAll('.ac-keycap').length`);
report.actionsLink = await js(`document.querySelector('.ac-keys-link a')?.getAttribute('href')`);
await wait(`[...document.querySelectorAll('.ac-item')].find((b) => b.textContent.includes('前滚翻'))?.querySelector('.ac-cap')?.textContent === 'X'`, '动作页键名照按键设置', 15000).catch(() => {});
report.actionsRouladeKey = await js(`[...document.querySelectorAll('.ac-item')].find((b) => b.textContent.includes('前滚翻'))?.querySelector('.ac-cap')?.textContent`);
report.actionsEmotions = await js(`document.querySelectorAll('.ac-list-sub ~ .ac-item').length`);
report.actionsEmotionsMissing = await js(`document.querySelectorAll('.ac-list-sub ~ .ac-item .ac-pill.bad').length`);
// 两栏一样高、不超过窗口；列表在自己的框里滚；筛「情绪」只剩 13 个情绪，左边还是原来选中的
report.actionsLayout = await js(`(() => { const s = document.querySelector('.ac-stage').getBoundingClientRect().height, l = document.querySelector('.ac-list').getBoundingClientRect().height, box = document.querySelector('.ac-scroll');
  return { same: Math.abs(s - l) < 1, fits: l <= innerHeight, scrolls: box.scrollHeight > box.clientHeight + 10 }; })()`);
await js(`[...document.querySelectorAll('.ac-filter button')].find((b) => b.textContent.startsWith('情绪')).click()`);
await wait(`document.querySelectorAll('.ac-scroll .ac-item').length === 13`, '只看情绪', 5000).catch(() => {});
report.actionsEmotionFilter = await js(`[document.querySelectorAll('.ac-scroll .ac-item').length, document.querySelector('.ac-stage h2')?.firstChild?.textContent]`);
await js(`[...document.querySelectorAll('.ac-filter button')].find((b) => b.textContent.startsWith('全部')).click()`);
// 上面把前滚翻换到 A 又撤销了（前滚翻 = X、捡东西 = A），动作页的键名照按键设置走
await shot('actions-page', true);
// 手机宽度
await send('Page.navigate', { url: arg('url') + '#/pad-keys' });
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await wait(`document.querySelectorAll('.pk-row').length > 20`, '手机上的按键设置');
await sleep(800);
report.mobileFits = await js('document.documentElement.scrollWidth <= innerWidth + 1');
await shot('pad-keys-mobile', false);
console.log(JSON.stringify({ errors, ...report }));
ws.close();
