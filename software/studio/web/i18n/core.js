// Source-language keys keep Chinese usable when a translation is missing.
import ru from './ru.js';
import en from './en.js';
export const locales = Object.freeze({ 'zh-CN': '中文', ru: 'Русский', en: 'English' });
const catalogs = { ru, en };
export const storageKey = 'microduck.locale';
const normalize = (value) => /^ru(?:-|$)/i.test(value || '') ? 'ru' : /^en(?:-|$)/i.test(value || '') ? 'en' : /^zh(?:-|$)/i.test(value || '') ? 'zh-CN' : null;
export function detectLocale(storage, languages = []) {
  try { const saved = storage?.getItem(storageKey); if (Object.hasOwn(locales, saved)) return saved; } catch { /* private browsing */ }
  return languages.map(normalize).find(Boolean) || 'zh-CN';
}
function initialLocale() {
  let storage;
  try { storage = globalThis.localStorage; } catch { /* blocked storage */ }
  const requested = globalThis.location && new URLSearchParams(location.search).get('lang');
  return Object.hasOwn(locales, requested) ? requested : detectLocale(storage, globalThis.navigator?.languages || []);
}
let locale = initialLocale();
export const getLocale = () => locale;
// Older servers send human-readable Chinese messages instead of message IDs.
// Match only complete catalogued sentences at explicitly marked display sites.
// Only these messages embed other Studio messages. Keep all other arguments
// (addresses, names, measurements and user input) verbatim.
const embeddedMessages = new Map([
  ['主程序还在启动，{0}', [0]],
  ['主程序不在，{0}', [0]],
  ['{0}，只能关电源', [0]],
  ['{0}，用手柄 − 或关电源', [0]],
  ['按了 8 秒还没确认卸力（后来那次{0}）', [0]],
  ['主程序没接受卸力：{0}', [0]],
  ['还差{0}：{1}', [1]],
  ['标定模式，{0}', [0]],
  ['运动模式，{0}', [0]],
  ['标定模式，{0}（phase={1}）', [0]],
  ['运动模式，{0}（phase={1}）', [0]],
  ['标定模式，{0}（phase={1}）：{2}', [0, 2]],
  ['运动模式，{0}（phase={1}）：{2}', [0, 2]],
  ['标定模式，主程序一直报「启动中」（phase={0}，已经 {1} 秒了）：{2}', [2]],
  ['第 {0}/4 步（{1}）：{2}', [1, 2]],
  ['第 {0}/4 步（{1}）：{2}　原文：{3}', [1, 2]],
  ['该充电了；{0}', [0]],
  ['确定标成已完成？{0}', [0]],
  ['确定跳过？{0}', [0]],
  ['这一步现在读不到（{0}）：Studio 核对不了，就按你说的算', [0]],
  ['有新改动还没写进主程序：{0}', [0]],
  ['还没真按一次 Select 测过（现在测不了：{0}）。只用网页的话：空格就是急停，跟顶上红按钮同一条路，不用测；可以跳过这步', [0]],
  ['还没真按一次 Select 测过（现在测不了：{0}）', [0]],
  ['测过，但现在急停不管用：{0}', [0]],
  ['现在测不了：{0} 这一条没通过（{1}）', [0, 1]],
  ['手柄连着：{0}', [0]],
  ['主程序在跑（运动模式）：{0}', [0]],
  ['padd 在跑（它把手柄的键转给主程序）：{0}', [0]],
  ['没开 UDP 手柄（netpad）：{0}', [0]],
  ['padd 打开了这个手柄（读得到按键）：{0}', [0]],
]);
// Only these backend fields are enumerations of checklist items or joints.
// The final ellipsis means the board sent a shortened list.
const messageLists = new Map([
  ['还差{0}：{1}', 0],
  ['{0} 读数没更新', 0],
  ['主程序说 {0} 颗还没标：{1}', 1],
  ['主程序文件里 {0} 颗没标：{1}', 1],
  ['还有 {0} 颗没在一键中位校过：{1}', 1],
]);
function translateList(value) {
  const suffix = value.endsWith('…') ? '…' : '';
  return value.slice(0, value.length - suffix.length).split('、').map(item => t(item)).join(', ') + suffix;
}
const escapeRegex = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const messagePatterns = [...new Set(Object.values(catalogs).flatMap(Object.keys))].filter(key => /\{\d+\}/.test(key)).map(key => {
  const indexes = [...key.matchAll(/\{(\d+)\}/g)].map(match => Number(match[1]));
  const parts = key.split(/\{\d+\}/);
  return { key, prefix: parts[0], regex: new RegExp('^' + parts.map(escapeRegex).join('([\\s\\S]*?)') + '$'), indexes };
}).sort((a, b) => b.prefix.length - a.prefix.length || b.key.length - a.key.length);
const messageCache = new Map();
function legacyMessage(source, catalog) {
  if (source.length > 4096 || (!/[\u3400-\u9fff]/u.test(source) && !source.startsWith('bus transaction failed:'))) return source;
  if (messageCache.has(source)) return messageCache.get(source);
  let result = source;
  for (const pattern of messagePatterns) {
    if (!Object.hasOwn(catalog, pattern.key)) continue;
    if (!source.startsWith(pattern.prefix)) continue;
    const match = pattern.regex.exec(source);
    if (!match) continue;
    const args = {};
    const embedded = embeddedMessages.get(pattern.key);
    pattern.indexes.forEach((index, i) => {
      const value = match[i + 1];
      args[index] = messageLists.get(pattern.key) === index ? translateList(value)
        : embedded?.includes(index) ? t(value) : value;
    });
    result = catalog[pattern.key].replace(/\{(\d+)\}/g, (all, index) => args[index] ?? all);
    break;
  }
  if (messageCache.size >= 256) messageCache.delete(messageCache.keys().next().value);
  messageCache.set(source, result);
  return result;
}
export function setLocale(next) {
  if (!Object.hasOwn(locales, next)) throw new RangeError(`Unsupported locale: ${next}`);
  locale = next;
  messageCache.clear();
  try { globalThis.localStorage?.setItem(storageKey, next); } catch { /* selection still works this session */ }
  if (globalThis.document) document.documentElement.lang = next;
}
// Only text explicitly marked by the caller is translated. Never walk the DOM,
// modify server payloads, or translate arbitrary props (SSID, passwords, IDs).
export function t(source, ...values) {
  if (Array.isArray(source) && Object.hasOwn(source, 'raw')) {
    source = source.reduce((out, part, index) => out + part + (index < values.length ? `{${index}}` : ''), '');
  }
  if (typeof source !== 'string') return source;
  const key = source.trim();
  const catalog = catalogs[locale];
  const target = catalog ? (Object.hasOwn(catalog, key) ? catalog[key] : values.length ? key : legacyMessage(key, catalog)) : key;
  const translated = source.slice(0, source.indexOf(key)) + target + source.slice(source.indexOf(key) + key.length);
  return values.length ? translated.replace(/\{(\d+)\}/g, (all, index) => index < values.length ? String(values[index]) : all) : translated;
}
if (globalThis.document) document.documentElement.lang = locale;
