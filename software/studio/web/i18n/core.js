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
// A saved name may have been entered in a different interface language.
export function translatedNames(source) {
  return [...new Set([t(source), source, ...Object.values(catalogs).map(c => c[source])].filter(Boolean))];
}
// Older servers send human-readable Chinese messages instead of message IDs.
// Match only complete catalogued sentences at explicitly marked display sites.
// Only these messages embed other Studio messages. Keep all other arguments
// (addresses, names, measurements and user input) verbatim.
const embeddedMessages = new Map([
  ['{0} 已识别，可继续选择下一项', [0]],
  ['这个输入已用于 {0}，请先重录或清除原绑定', [0]],
  ['{0}：沿用主程序里每颗舵机原有的中位（方向照舵机页的写）', [0]],
  ['IMU 页校过了（{0}），写的时候用这份新方向', [0]],
  ['IMU 方向是导入的（{0}），写的时候用这份', [0]],
  ['主程序里的 IMU 方向已经确认过（{0}）', [0]],
  ['IMU 芯片换过了（现在用 {0}，记下来的是 {1}）：重校一次', [0]],
  ['文件里是「{0}」的方向，这只鸭子现在用的是「{1}」：不能导入', [0, 1]],
  ['{0}：IMU 按默认装法写（{1}：{2}）。装得不一样的，站起来会往一边倒——写完以后在 IMU 页站着校一次，再写一次主程序', [0, 1, 2]],
  ['{0}，但没法按默认装法写：{1}', [0, 1]],
  ['IMU 按默认装法写（{0}：{1}）：第 2 步标了已完成 / 跳过，主程序里方向没确认、IMU 页也没校过', [0, 1]],
  ['现在{0}：先站起来、点「开始走」', [0]],
  ['现在{0}，坐不了', [0]],
  ['现在{0}，没在走', [0]],
  ['现在{0}，「开始走」用不了', [0]],
  ['策略停了（现在{0}）', [0]],
  ['读不出它现在的姿势（{0}）', [0]],
  ['芯片 x {0}，芯片 y {1}，芯片 z {2}', [0, 1, 2]],
  ['芯片 x {0}，芯片 y {1}，芯片 z {2}（再偏 {3}°）', [0, 1, 2]],
  ['粗校算出来：{0}。对照模块实际怎么装的，对得上再写（做反了主程序验不出左右）', [0]],
  ['新方向离最近的标准装法（{0}）也差 {1}°：模块是斜着装的？', [0]],
  ['读不到走路模型（{0}）：P 按主程序的默认 5，D0、限力 1000', [0]],
  ['舵机参数文件 {0} 不合法（{1}）：主程序遇到它会停在「等总线」、不上力；Studio 先按主程序默认上力。改好或删掉这个文件', [1]],
  ['→ {0}', [0]],
  ['→ {0}（手机 {1}）', [0]],
  ['→ {0}（电脑 {1}）', [0]],
  ['← {0} 成功 · {1} ms', [0]],
  ['← {0} 成功 · {1} ms · {2}', [0, 2]],
  ['← {0} 没成功：{1} · {2} ms', [0, 1]],
  ['导出诊断包（{0}）', [0]],
  ['页面 {0} 秒没消息且连接未确认，当作断了（{1}）', [1]],
  ['（上一条「{0}」在 1 分钟内又出现了 {1} 次，已合并）', [0]],
  ['尚未实际站稳：{0}', [0]],
  ['语音蓝牙操作未完成：{0}', [0]],
  ['蓝牙录音组件操作未完成：{0}', [0]],
  ['蓝牙操作失败：{0}', [0]],
  ['安装组件出错：{0}', [0]],
  ['技能：{0}', [0]],
  ['停了：{0}', [0]],
  ['没做完：{0}', [0]],
  ['动作「{0}」：{1}', [1]],
  ['没改成：{0}', [0]],
  ['没改成（{0}）', [0]],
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
  ['该充电了。{0}', [0]],
  ['{0}要是数字（收到 {1}）', [0]],
  ['{0}要是整数（收到 {1}）', [0]],
  ['{0}要在 {1}–{2} 之间（收到 {3}）', [0]],
  ['连续 {0} 秒低于 {1} V；先停下、坐下，准备充电。{2}', [2]],
  ['电量约 {0}%{1}', [1]],
  ['现在：{0} V（{1}）', [1]],
  ['主程序报的电池电压（{0}，{1}）：{2} V（{3}）→ 每芯 {4} V → 约 {5}%', [0, 1, 3]],
  ['最近 5 分钟最轻松的那会儿（{0}，{1}）：{2} V（15 颗去掉最高最低各 3 颗的平均，{3}）→ 每芯 {4} V → 约 {5}%', [0, 1, 3]],
  ['最近 5 分钟一直没停下来：按走路时的电压 {0} V（{1}）粗估约 {2}%。走路会把电压拉低，所以偏低；停下站一会儿（30 秒）就会按站着的电压重估', [1]],
  ['{0} 颗电压：最低 {1} V（{2}）· 最高 {3} V（{4}）', [2, 4]],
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
// Only these backend fields are lists of checklist items, controls or joints.
// The final ellipsis means the board sent a shortened list.
const messageLists = new Map([
  ['先完成必需项：{0}', 0],
  ['要写成 +1 的有 {0}：核对一下方向对不对（舵机页设过的用舵机页的，其余沿用主程序文件里的）', 0],
  ['要写成 +1 的有 {0}：核对一下方向对不对（舵机页没改过方向，沿用主程序文件里的）', 0],
  ['舵机页改过方向的会写进去：{0}；其余沿用主程序文件里的', 0],
  ['还差{0}：{1}', 0],
  ['{0} 读数没更新', 0],
  ['主程序说 {0} 颗还没标：{1}', 1],
  ['主程序文件里 {0} 颗没标：{1}', 1],
  ['还有 {0} 颗没在一键中位校过：{1}', 1],
]);
function translateList(value) {
  const suffix = value.endsWith('…') ? '…' : '';
  return value.slice(0, value.length - suffix.length).split('、').map(item => {
    const direction = item.match(/ → [−+]1$/)?.[0] || '';
    return t(item.slice(0, item.length - direction.length)) + direction;
  }).join(', ') + suffix;
}
const escapeRegex = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const messagePatterns = [...new Set(Object.values(catalogs).flatMap(Object.keys))].filter(key => /\{\d+\}/.test(key)).map(key => {
  const indexes = [...key.matchAll(/\{(\d+)\}/g)].map(match => Number(match[1]));
  const parts = key.split(/\{\d+\}/);
  // The command can contain an SSID with parentheses. Match the final client suffix.
  const capture = key.startsWith('→ ') ? '([\\s\\S]*)' : '([\\s\\S]*?)';
  return { key, prefix: parts[0], regex: new RegExp('^' + parts.map(escapeRegex).join(capture) + '$'), indexes };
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
