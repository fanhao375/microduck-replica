import { html as originalHtml } from '../vendor/preact-htm.module.js';
import { getLocale, t } from './core.js';
export * from '../vendor/preact-htm.module.js';
const caches = new Map();
function compile(parts) {
  const strings = [''], slots = [];
  const append = text => { strings[strings.length - 1] += text; };
  const insert = slot => { slots.push(slot); strings.push(''); };
  parts.forEach((part, index) => {
    let end = 0;
    for (const match of part.matchAll(/[^<>"'=]*[\u3400-\u9fff][^<>"'=]*/gu)) {
      const source = match[0].trim(), offset = match[0].indexOf(source);
      append(part.slice(end, match.index) + match[0].slice(0, offset));
      // A translation is a value, never markup. Quotes and angle brackets in a
      // catalog cannot create elements/attributes or interfere with HTM parsing.
      insert({text:t(source)});
      append(match[0].slice(offset + source.length));
      end = match.index + match[0].length;
    }
    append(part.slice(end));
    if (index < parts.length - 1) insert({index});
  });
  Object.defineProperty(strings, 'raw', {value:[...strings]});
  return {strings, slots};
}
export function html(parts, ...values) {
  const locale = getLocale();
  // 中文：原样交给 htm，跟没有翻译层时一模一样（不拆文本节点、不多做一次编译）。
  if (locale === 'zh-CN') return originalHtml(parts, ...values);
  if (!caches.has(locale)) caches.set(locale, new WeakMap());
  const cache = caches.get(locale);
  if (!cache.has(parts)) cache.set(parts, compile(parts));
  const {strings, slots} = cache.get(parts);
  return originalHtml(strings, ...slots.map(slot => 'index' in slot ? values[slot.index] : slot.text));
}
