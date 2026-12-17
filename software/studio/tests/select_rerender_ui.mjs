// 回归：页面每 250 ms 重绘（app.js 的 useNow）时，下拉框不能被改动。
// 旧的内置 Preact 每次重绘都会把每个 <option> 的 value 清空再写回，数字值的 <select> 也会因
// 30 !== "30" 被重新赋值；macOS 上的 Chrome / Edge 发现展开中的下拉框被改动就会收起，
// 结果 Studio 里所有下拉框都点不中（舵机编号、改 ID 最明显）。
//
// 用法：先把 software/studio/web 当静态目录起一个 HTTP 服务，再开一个带远程调试端口的无头浏览器：
//   python3 -m http.server 8765 --directory software/studio/web &
//   google-chrome --headless=new --remote-debugging-port=9333 about:blank &
//   node software/studio/tests/select_rerender_ui.mjs http://127.0.0.1:8765 9333
import assert from 'node:assert/strict';

const [base, cdp] = process.argv.slice(2);
const target = await (await fetch(`http://127.0.0.1:${cdp}/json/new?about:blank`, {method:'PUT'})).json();
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(resolve => ws.addEventListener('open', resolve, {once:true}));
let id = 0;
const pending = new Map();
ws.addEventListener('message', event => {
  const m = JSON.parse(event.data);
  if (pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
});
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const key = ++id, timer = setTimeout(() => {pending.delete(key); reject(Error(`CDP timeout: ${method}`));}, 10000);
  pending.set(key, m => {clearTimeout(timer); m.error ? reject(Error(JSON.stringify(m.error))) : resolve(m.result);});
  ws.send(JSON.stringify({id:key, method, params}));
});
const js = async expression => {
  const r = await send('Runtime.evaluate', {expression, awaitPromise:true, returnByValue:true});
  if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result?.value;
};

try {
  await send('Page.enable');
  await send('Network.enable');
  await send('Network.setCacheDisabled', {cacheDisabled: true});   // 别拿到浏览器缓存里的旧库
  await send('Page.navigate', {url: `${base}/vendor/licenses/preact-MIT.txt`});   // 同源、不带脚本的静态文件（浏览器按 HTML 文档显示），用来动态 import 内置 Preact
  await new Promise(r => setTimeout(r, 500));
  const result = await js(`(async () => {
    const { html, render, useState, useEffect } = await import(${JSON.stringify(base + '/vendor/preact-htm.module.js')});
    const host = document.createElement('div');
    document.body.appendChild(host);
    let rerender;
    function App() {
      const [tick, setTick] = useState(0);
      rerender = () => setTick(t => t + 1);
      const [num, setNum] = useState(30);       // 舵机编号这类数字值
      const [str, setStr] = useState('b');      // 字符串值
      return html\`<div data-tick=\${tick}>
        <select id="num" value=\${num} onChange=\${e => setNum(+e.target.value)}>\${[29, 30, 31].map(i => html\`<option value=\${i}>\${i}</option>\`)}</select>
        <select id="str" value=\${str} onChange=\${e => setStr(e.target.value)}>\${['a', 'b', 'c'].map(s => html\`<option value=\${s}>\${s}</option>\`)}</select>
      </div>\`;
    }
    render(html\`<\${App} />\`, host);
    await new Promise(r => setTimeout(r, 50));
    const initial = [host.querySelector('#num').value, host.querySelector('#str').value];
    // 记录重绘期间下拉框（select / option）上的任何改动，并拦截对 select.value 的赋值
    const changes = [];
    new MutationObserver(ms => ms.forEach(m => {
      if (m.target.closest?.('select') || m.target.nodeName === 'OPTION') changes.push(m.type + ':' + m.target.nodeName + ':' + (m.attributeName || ''));
    })).observe(host, {subtree: true, childList: true, attributes: true, characterData: true});
    const desc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
    let selectWrites = 0;
    Object.defineProperty(HTMLSelectElement.prototype, 'value', {configurable: true, get() { return desc.get.call(this); }, set(v) { selectWrites++; desc.set.call(this, v); }});
    for (let n = 0; n < 8; n++) { rerender(); await new Promise(r => setTimeout(r, 30)); }
    Object.defineProperty(HTMLSelectElement.prototype, 'value', desc);
    // 用户选择仍然生效
    const num = host.querySelector('#num'), str = host.querySelector('#str');
    num.value = '31'; num.dispatchEvent(new Event('change', {bubbles: true}));
    str.value = 'c'; str.dispatchEvent(new Event('change', {bubbles: true}));
    rerender(); await new Promise(r => setTimeout(r, 50));
    return {initial, changes: changes.length, sample: changes.slice(0, 4), selectWrites, after: [num.value, str.value]};
  })()`);
  assert.deepEqual(result.initial, ['30', 'b'], '初始值要对');
  assert.equal(result.changes, 0, `重绘不该改动下拉框：${JSON.stringify(result.sample)}`);
  assert.equal(result.selectWrites, 0, '重绘不该给 <select> 重新赋值');
  assert.deepEqual(result.after, ['31', 'c'], '选择以后要保持');
  console.log('select_rerender_ui: ok');
} finally {
  ws.close();
  await fetch(`http://127.0.0.1:${cdp}/json/close/${target.id}`).catch(() => {});
}
