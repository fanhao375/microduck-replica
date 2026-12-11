import test from 'node:test';
import assert from 'node:assert/strict';
import { t, getLocale, setLocale, detectLocale, storageKey } from '../web/i18n/core.js';
import { html } from '../web/i18n/ui.js';
import ru from '../web/i18n/ru.js';
import en from '../web/i18n/en.js';

test('locale detection respects saved choice, regional variants and blocked storage', () => {
  assert.equal(detectLocale({getItem:key=>key===storageKey?'zh-CN':null}, ['ru-RU']), 'zh-CN');
  assert.equal(detectLocale(null, ['ru-BY','en-US']), 'ru');
  assert.equal(detectLocale({getItem:()=>{throw Error('blocked');}}, ['ru']), 'ru');
  assert.equal(detectLocale({getItem:()=>'__proto__'}, ['zh-TW']), 'zh-CN');
  assert.equal(detectLocale(null, ['en-US']), 'en');
  assert.equal(detectLocale(null, ['en-GB']), 'en');
  assert.equal(detectLocale({getItem:()=> 'en'}, ['ru-RU']), 'en');
  assert.equal(detectLocale(null, ['de-DE']), 'zh-CN');
  assert.equal(detectLocale(null, ['en-US', 'ru-RU']), 'en');
  assert.throws(()=>setLocale('xx'), RangeError);
});
test('catalog preserves every interpolation and source fallback', () => {
  assert.deepEqual(Object.keys(en).sort(), Object.keys(ru).sort());
  for (const [source, target] of [...Object.entries(ru), ...Object.entries(en)]) {
    assert.ok(target.trim(), source);
    assert.deepEqual([...source.matchAll(/\{\d+\}/g)].map(x=>x[0]).sort(), [...target.matchAll(/\{\d+\}/g)].map(x=>x[0]).sort(), source);
  }
  setLocale('ru');
  assert.equal(t('设置'), 'Настройки');
  assert.equal(t('  设置\n'), '  Настройки\n');
  assert.equal(t('new unknown message'), 'new unknown message');
  assert.equal(t('未知的新消息'), '未知的新消息');
  assert.equal(t(null), null);
  assert.equal(t`危险：${'test'}\n确定把 ${10} 的寄存器 ${31} 写成 ${2048}？`, 'Опасно: test\nЗаписать 2048 в регистр 31 привода 10?');
  setLocale('zh-CN');
  assert.equal(t`ID ${10} 已经有舵机在用，会撞号`, 'ID 10 已经有舵机在用，会撞号');
});

test('English text, interpolation, fallback and server-message caches stay language-specific', () => {
  const source='ID 10 已经有舵机在用，会撞号';
  setLocale('en');
  assert.equal(t('设置'), 'Settings');
  assert.equal(t('  设置\n'), '  Settings\n');
  assert.equal(t('未知的新消息'), '未知的新消息');
  assert.equal(t`危险：${'test'}\n确定把 ${10} 的寄存器 ${31} 写成 ${2048}？`, 'Danger: test\nWrite 2048 to register 31 of servo 10?');
  assert.equal(t(source), 'ID 10 is already used by a servo; this would cause an ID conflict');
  assert.equal(t('删除「设置」？'), 'Delete “设置”?');
  setLocale('ru');
  assert.equal(t(source), 'ID 10 уже занят приводом, возникнет конфликт');
  setLocale('en');
  assert.equal(t(source), 'ID 10 is already used by a servo; this would cause an ID conflict');
  const saved=en['设置'];
  try { delete en['设置']; assert.equal(t('设置'), '设置'); }
  finally { en['设置']=saved; setLocale('zh-CN'); }
});
test('static HTM text and accessibility labels translate, user data and handlers do not', () => {
  const ssid='设置', password='关闭', userText='<img src=x onerror=alert(1)>', onClick=()=>{};
  const view=()=>html`<button title="重新连接" aria-label="设置" value=${password} data-ssid=${ssid} onClick=${onClick}>设置 ${ssid} ${userText}</button>`;
  setLocale('ru');
  const ruNode=view();
  assert.equal(ruNode.props.title,'Подключиться снова');
  assert.equal(ruNode.props['aria-label'],'Настройки');
  assert.equal(ruNode.props.value,password);
  assert.equal(ruNode.props['data-ssid'],ssid);
  assert.equal(ruNode.props.onClick,onClick);
  assert.ok(ruNode.props.children.includes(ssid));
  assert.ok(ruNode.props.children.includes(userText));
  assert.ok(ruNode.props.children.some(x=>x==='Настройки'));
  setLocale('zh-CN');
  assert.equal(view().props.title,'重新连接');
  setLocale('ru');
  assert.equal(view().props.title,'Подключиться снова');
  assert.equal(getLocale(),'ru');
  setLocale('en');
  const enNode=view();
  assert.equal(enNode.props.title,'Reconnect');
  assert.equal(enNode.props['aria-label'],'Settings');
  assert.equal(enNode.props.value,password);
  assert.equal(enNode.props['data-ssid'],ssid);
  assert.equal(enNode.props.onClick,onClick);
  assert.ok(enNode.props.children.includes(ssid));
  assert.ok(enNode.props.children.includes(userText));
  assert.ok(enNode.props.children.includes('Settings'));
  setLocale('zh-CN');
});
test('legacy server messages preserve inserted values and do not mutate payloads', () => {
  setLocale('ru');
  const payload={reason:'ID 10 已经有舵机在用，会撞号',name:'设置',op:'stand'};
  const original=JSON.stringify(payload);
  assert.equal(t(payload.reason),'ID 10 уже занят приводом, возникнет конфликт');
  assert.equal(t('删除「设置」？'),'Удалить «设置»?');
  assert.equal(JSON.stringify(payload),original);
  setLocale('zh-CN');
});

test('catalog punctuation is text rather than HTM markup', () => {
  setLocale('ru');
  const saved=ru['设置'];
  try {
    ru['设置']='" onClick="bad"><img src=x>';
    const node=html`<span title="设置">设置</span>`;
    assert.equal(node.type,'span');
    assert.equal(node.props.title,ru['设置']);
    assert.equal(node.props.children,ru['设置']);
    assert.equal(node.props.onClick,undefined);
  } finally { ru['设置']=saved; setLocale('zh-CN'); }
});
