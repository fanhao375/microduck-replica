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
// Captures (addresses, names, measurements) are inserted verbatim, not translated.
const escapeRegex = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const messagePatterns = [...new Set(Object.values(catalogs).flatMap(Object.keys))].filter(key => /\{\d+\}/.test(key)).map(key => {
  const indexes = [...key.matchAll(/\{(\d+)\}/g)].map(match => Number(match[1]));
  const parts = key.split(/\{\d+\}/);
  return { key, prefix: parts[0], regex: new RegExp('^' + parts.map(escapeRegex).join('([\\s\\S]*?)') + '$'), indexes };
}).sort((a, b) => b.prefix.length - a.prefix.length);
const messageCache = new Map();
function legacyMessage(source, catalog) {
  if (!/[\u3400-\u9fff]/u.test(source) || source.length > 4096) return source;
  if (messageCache.has(source)) return messageCache.get(source);
  let result = source;
  for (const pattern of messagePatterns) {
    if (!Object.hasOwn(catalog, pattern.key)) continue;
    if (!source.startsWith(pattern.prefix)) continue;
    const match = pattern.regex.exec(source);
    if (!match) continue;
    const args = {};
    pattern.indexes.forEach((index, i) => { args[index] = match[i + 1]; });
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
