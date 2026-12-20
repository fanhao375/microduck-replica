// 「手柄 → 按键设置」页（pad-keys.js）的纯计算，不引别的模块（tests/pad_keys_ui_unit.mjs 直接测）。规则跟 padd 的 keymap.rs、
// Studio 的 pad_keys.py 一样。
export const SCHEMA = 'microduck-pad-keys/1';
export const KEYS = ['south', 'east', 'west', 'north', 'lb', 'rb', 'du', 'dd', 'dl', 'dr', 'l3', 'r3', 'lt', 'rt'];
export const MODIFIER_KEYS = ['lb', 'rb', 'lt', 'rt'];
export const LOCKED_KEYS = ['start', 'select', 'home'];
// R3 是语音键：duck-echo 直接读手柄映射里的 r3（右摇杆按下），按一下开 / 关听你说话。再在 R3 上放功能，按一下就两样一起做——
// 所以这一页不让放（padd 本身不管，这一条是 Studio 比 padd 严的；pad_keys.py 同样拦）。
export const VOICE_KEYS = ['r3'];
export const BIND_KEYS = KEYS.filter((k) => !VOICE_KEYS.includes(k));
export const AXES = ['lx', 'ly', 'rx', 'ry'];
export const STICK_USES = ['walk_x', 'walk_y', 'walk_yaw', 'head_pitch', 'head_yaw', 'none'];
export const TOGGLES = ['laser_track', 'autonomous', 'chorale', 'follow', 'chorale_accept', 'idle', 'greet'];
export const KEY_CN = { south: 'A', east: 'B', west: 'X', north: 'Y', lb: 'LB', rb: 'RB', du: '十字上', dd: '十字下', dl: '十字左', dr: '十字右',
  l3: 'L3', r3: 'R3', lt: 'LT', rt: 'RT', start: 'Start', select: 'Select', home: 'Home' };
export const SYSTEM = {
  'sys:head_mode': ['头模式（摇杆管头）', '走路', 'press'],
  'sys:body_mode': ['身体模式（摇杆让身体倾斜、下蹲）', '走路', 'press'],
  'sys:slow': ['慢速档（按住时走路速度减半）', '走路', 'level'],
  'sys:walk_roller': ['切走路 / 轮滑（按住 3 秒）', '系统', 'hold'],
  'sys:roller_action': ['轮滑：A 键蹲 / 转圈切换（按住 2 秒）', '系统', 'hold'],
  'sys:roller_stand': ['轮滑起身测试（只在轮滑）', '系统', 'press'],
  'sys:reboot': ['重启全部舵机', '系统', 'press'],
  'sys:mouth_chirp': ['张嘴 + 嘎一声', '动作', 'level'],
  'sys:mouth_wheee': ['张嘴 + 一直「wheee」', '动作', 'level'],
};
export const TOGGLE_CN = { laser_track: '追激光', autonomous: '自主', follow: '跟随', chorale: '合唱（开始 / 停止）',
  chorale_accept: '允许合唱', idle: '东张西望（小习惯）', greet: '开机打招呼（小习惯）' };
export const STICK_CN = { walk_x: '走路前后', walk_y: '横移（左右平移）', walk_yaw: '转向', head_pitch: '头：抬头 / 低头', head_yaw: '头：左右转', none: '不用' };
export const AXIS_CN = { lx: '左摇杆 左右', ly: '左摇杆 上下', rx: '右摇杆 左右', ry: '右摇杆 上下' };
// 官方情绪（主程序 robotd 自己做，do:<名字>；跟 studio/emotions.py 的 CATALOG 一样，顺序也一样；装死不列）
export const EMOTION_CN = { sad: '难过', devastated: '委屈', curious: '好奇', mmh: '疑惑', yes: '点头', yes_fast: '爽快答应', no: '摇头',
  defiant: '不服气', angry: '生气', mock: '调皮', excited: '兴奋', impatient: '不耐烦', laugh: '大笑' };
export const SKILL_CN = { ground_pick: '捡东西', roulade: '前滚翻', kick_left: '踢左脚', kick_right: '踢右脚', sit_toggle: '坐下 / 站起',
  handstand: '倒立', hop_stable: '跳跃', crouch: '深蹲', idle_chest: '抖一抖', ...EMOTION_CN };
export const LOCKED = [
  { key: 'start', label: 'Start', does: '进 / 出模型接管（站起来、开始走、停下）' },
  { key: 'select', label: 'Select', does: '短按卸力（急停）；按住 2 秒坐下、卸力、关机' },
  { key: 'r3', label: 'R3', does: '语音：按一下开 / 关听你说话（duck-echo 在用）' },
];

const stick = (use) => ({ use, invert: false, scale: 1, deadzone: 0.1 });
/** 出厂设置（跟 padd keymap.rs 的 Config::factory、pad_keys.py 的 factory 一样）。 */
export function factory() {
  return { schema: SCHEMA, modifiers: [],
    keys: { south: 'do:ground_pick', west: 'do:roulade', lb: 'do:kick_left', rb: 'do:kick_right', dd: 'do:sit_toggle',
      north: 'sys:head_mode', east: 'sys:body_mode', du: 'sys:walk_roller', dr: 'sys:reboot', rt: 'sys:mouth_chirp',
      lt: 'sys:mouth_wheee', dl: 'do:handstand', l3: 'do:hop_stable' },
    sticks: { lx: stick('walk_y'), ly: stick('walk_x'), rx: stick('walk_yaw'), ry: stick('none') } };
}

export const specCn = (spec) => String(spec).split('+').map((p) => KEY_CN[p] || p).join(' + ');
export function kindOfFunction(f) {
  if (typeof f !== 'string') throw new Error('功能要写成文字');
  if (f.startsWith('do:')) { if (!/^[a-z0-9_]{1,32}$/.test(f.slice(3))) throw new Error(`动作名不对：${f}`); return 'press'; }
  if (f.startsWith('toggle:')) { if (!TOGGLES.includes(f.slice(7))) throw new Error(`不认识的开关：${f}`); return 'press'; }
  if (SYSTEM[f]) return SYSTEM[f][2];
  throw new Error(`不认识的功能：${f}`);
}
export function functionLabel(f, names = {}) {
  if (f.startsWith('do:')) return names[f.slice(3)] || SKILL_CN[f.slice(3)] || f.slice(3);
  if (f.startsWith('toggle:')) return TOGGLE_CN[f.slice(7)] || f;
  return SYSTEM[f]?.[0] || f;
}
const parseSpec = (spec, modifiers) => {
  const parts = String(spec).split('+');
  for (const p of parts) if (LOCKED_KEYS.includes(p)) throw new Error(`${KEY_CN[p]} 是锁定的键（Start 进出模型接管、Select 卸力 / 关机），不能设置`);
  for (const p of parts) if (VOICE_KEYS.includes(p)) throw new Error(`${KEY_CN[p]} 是语音键（duck-echo 按一下开 / 关听你说话），不能再放别的`);
  if (parts.length === 1) { if (!KEYS.includes(parts[0])) throw new Error(`不认识的键：${spec}`); return [null, parts[0]]; }
  if (parts.length !== 2 || !KEYS.includes(parts[0]) || !KEYS.includes(parts[1])) throw new Error(`组合键只能是「修饰键+键」：${spec}`);
  if (!modifiers.includes(parts[0])) throw new Error(`${specCn(spec)}：${KEY_CN[parts[0]]} 没有设成修饰键`);
  if (parts[0] === parts[1]) throw new Error('修饰键不能和自己组合');
  return parts;
};

/** 完整校验（跟 padd、pad_keys.py 同一套规则，外加 R3 留给语音）：不对抛 Error，消息是给人看的。
 * multiKey：padd 认一个功能放在几个键上（control.69 起，回执 features 里有 multi_key）时不拦重复的。 */
export function validate(cfg, names = {}, multiKey = false) {
  if (!cfg || typeof cfg !== 'object' || Array.isArray(cfg)) throw new Error('设置要是一个对象');
  const extra = Object.keys(cfg).filter((k) => !['schema', 'modifiers', 'keys', 'sticks'].includes(k));
  if (extra.length) throw new Error(`不认识的项：${extra.join(', ')}`);
  if (cfg.schema !== SCHEMA) throw new Error(`schema 要是 ${SCHEMA}`);
  const modifiers = cfg.modifiers ?? [];
  if (!Array.isArray(modifiers)) throw new Error('modifiers 要是一个列表');
  for (const m of modifiers) {
    if (LOCKED_KEYS.includes(m)) throw new Error(`${KEY_CN[m]} 锁定了，不能当修饰键`);
    if (!MODIFIER_KEYS.includes(m)) throw new Error(`只有 LB / RB / LT / RT 能当修饰键：${m}`);
  }
  if (new Set(modifiers).size !== modifiers.length) throw new Error('修饰键重复');
  const keys = cfg.keys;
  if (!keys || typeof keys !== 'object' || Array.isArray(keys)) throw new Error('keys 要是一个对象');
  if (Object.keys(keys).length > 64) throw new Error('按键设置太多');
  const seen = {};
  for (const [spec, f] of Object.entries(keys)) {
    const [m] = parseSpec(spec, modifiers);
    const k = kindOfFunction(f);
    if (seen[f] && !multiKey) throw new Error(`「${functionLabel(f, names)}」放在了两个键上（${specCn(seen[f])} 和 ${specCn(spec)}）`);
    seen[f] = spec;
    if (m && k !== 'press') throw new Error(`组合键 ${specCn(spec)} 只能放按一下就做的功能（「${functionLabel(f, names)}」要按住）`);
  }
  for (const m of modifiersInUse(cfg)) {
    if (keys[m] && kindOfFunction(keys[m]) !== 'press') throw new Error(`${KEY_CN[m]} 当了修饰键，它自己的功能只能是按一下就做的（「${functionLabel(keys[m], names)}」要按住）`);
  }
  const sticks = cfg.sticks;
  if (!sticks || typeof sticks !== 'object' || Object.keys(sticks).length !== 4 || AXES.some((a) => !sticks[a])) throw new Error('sticks 要正好写 lx / ly / rx / ry 四个轴');
  const uses = new Set();
  for (const a of AXES) {
    const r = sticks[a];
    if (Object.keys(r).some((k) => !['use', 'invert', 'scale', 'deadzone'].includes(k))) throw new Error(`${AXIS_CN[a]} 的设置认不出来`);
    if (!STICK_USES.includes(r.use)) throw new Error(`${AXIS_CN[a]} 的用途不对`);
    if (typeof r.invert !== 'boolean') throw new Error(`${AXIS_CN[a]} 的「反向」要是开 / 关`);
    if (typeof r.scale !== 'number' || !(r.scale >= 0.1 && r.scale <= 1)) throw new Error(`${AXIS_CN[a]} 的最大速度要在 0.1–1.0 之间`);
    if (typeof r.deadzone !== 'number' || !(r.deadzone >= 0 && r.deadzone <= 0.5)) throw new Error(`${AXIS_CN[a]} 的死区要在 0–0.5 之间`);
    if (r.use !== 'none') { if (uses.has(r.use)) throw new Error(`两个摇杆轴都管「${STICK_CN[r.use]}」`); uses.add(r.use); }
  }
  if (!uses.has('walk_x')) throw new Error('至少要有一个摇杆轴管「走路前后」，不然鸭子走不了');
  return cfg;
}

/** 有组合键用着的修饰键：只有这些键的「自己的动作」改成松开时才做。 */
export function modifiersInUse(cfg) {
  return (cfg.modifiers || []).filter((m) => Object.keys(cfg.keys || {}).some((s) => s.startsWith(m + '+')));
}
/** 功能 → 键（没放就 null）。 */
export const specOf = (cfg, f) => Object.entries(cfg?.keys || {}).find(([, v]) => v === f)?.[0] ?? null;
export const clone = (x) => JSON.parse(JSON.stringify(x));

/** 整理一份设置（卡上的，或者 padd 还没有设置文件时自带的那份）：R3 上的拿掉（语音键）；同一个功能在几个键上的只留一个——
 * 留不是出厂位置的那个（那是主人自己放的，比如旧「动作」页绑的 RB = 跳跃），都一样就留键表里靠前的。回 {cfg, notes}，
 * notes 是给人看的一句一句。multiKey（padd 认一个功能放几个键）：重复的不整理，只拿掉 R3。 */
export function normalize(cfg, names = {}, multiKey = false) {
  const next = clone(cfg);
  const notes = [];
  const fac = factory().keys;
  for (const spec of Object.keys(next.keys || {})) {
    if (spec.split('+').some((p) => VOICE_KEYS.includes(p))) {
      notes.push(`${specCn(spec)} 原来是「${functionLabel(next.keys[spec], names)}」，改成不用（R3 是语音键）`);
      delete next.keys[spec];
    }
  }
  const order = (spec) => { const parts = spec.split('+'); return KEYS.indexOf(parts[parts.length - 1]) + (parts.length > 1 ? 100 : 0); };
  const byF = {};
  for (const [spec, f] of Object.entries(next.keys || {})) (byF[f] = byF[f] || []).push(spec);
  for (const [f, specs] of Object.entries(byF)) {
    if (specs.length < 2 || multiKey) continue;
    specs.sort((a, b) => ((fac[a] === f) - (fac[b] === f)) || order(a) - order(b));
    const [keep, ...drop] = specs;
    for (const spec of drop) delete next.keys[spec];
    notes.push(`「${functionLabel(f, names)}」原来在 ${specs.map(specCn).join(' 和 ')} 上，留下 ${specCn(keep)}，${drop.map(specCn).join('、')} 改成不用`);
  }
  return { cfg: next, notes };
}

/** 换键：功能 f 放到 spec 上（spec = null：不用），spec 原来的功能改成不用，f 原来的键也空出来；不问、不拦（12-08 真机定的）。
 * 回 {cfg, text}：text 是一句「A 原来是「捡东西」，已换成「前滚翻」」这样的说明（页面上带「撤销」）。 */
export function replaceKey(cfg, f, spec, names = {}) {
  const old = specOf(cfg, f);
  const other = spec ? cfg.keys[spec] : null;
  const next = assign(cfg, f, spec, false);
  const label = functionLabel(f, names);
  let text;
  if (!spec) text = `「${label}」改成不用${old ? `（${specCn(old)} 空出来了）` : ''}`;
  else if (other && other !== f) text = `${specCn(spec)} 原来是「${functionLabel(other, names)}」，已换成「${label}」`;
  else text = `「${label}」→ ${specCn(spec)}`;
  if (spec && old && old !== spec) text += `；${specCn(old)} 改成不用`;
  return { cfg: next, text };
}

/** 把功能 f 放到 spec 上（spec = null：不用）。swap=true：spec 原来的功能换到 f 原来的键上；false：原来的功能变「不用」。 */
export function assign(cfg, f, spec, swap = true) {
  const next = clone(cfg);
  const old = specOf(next, f);
  if (old) delete next.keys[old];
  if (spec) {
    const other = next.keys[spec];
    if (other && other !== f) {
      delete next.keys[spec];
      if (swap && old) next.keys[old] = other;
    }
    next.keys[spec] = f;
  }
  return next;
}

/** 「改」的时候按手柄：上一帧和这一帧按着的键（含扳机按过一半）→ 要不要定下一个键 / 组合。第一次调用只记下已经按着的。
 * 规则：一个不是修饰键的键按下去，当时按着修饰键（列在 modifiers 里的）→ 组合；否则就是这个键。修饰键自己按下又松开、
 * 中间没按别的 → 就是这个修饰键本身。回 {spec} 或 null。 */
export function captureStep(state, pressed, modifiers) {
  // 刚点「改」那一刻已经按着的键不算：先松开再按（跟 padd 接上手柄时一样）
  if (!state.prev) { state.prev = new Set(pressed); return null; }
  const prev = state.prev;
  const down = [...pressed].filter((k) => !prev.has(k));
  const up = [...prev].filter((k) => !pressed.has(k));
  let result = null;
  for (const k of down) {
    const held = [...prev].filter((m) => modifiers.includes(m) && m !== k);
    if (!modifiers.includes(k) || held.length) {
      result = held.length ? `${held[0]}+${k}` : k;
      break;
    }
    state.solo = k;             // 修饰键先按下去：等它松开，或者等下一个键
  }
  if (!result) for (const k of up) if (state.solo === k) { result = k; break; }
  if (result) state.solo = null;
  state.prev = new Set(pressed);
  return result ? { spec: result } : null;
}

/** 按着的键（实时）：padd 旁路的 buttons + 扳机按过一半。 */
export function pressedOf(live) {
  const b = live?.buttons || {};
  const out = new Set(KEYS.filter((k) => k !== 'lt' && k !== 'rt' && b[k]));
  for (const t of ['lt', 'rt']) if ((live?.axes?.[t] ?? 0) >= 0.5 || b[t]) out.add(t);
  for (const k of ['start', 'select']) if (b[k]) out.add(k);
  return out;
}

/** 按键测试：现在按着的这些键，鸭子平时会做什么（一行一句）。 */
export function wouldDo(cfg, pressed, axes, names = {}) {
  const out = [];
  const inUse = modifiersInUse(cfg);
  const held = [...pressed];
  for (const k of held) {
    if (k === 'start') { out.push('Start：进 / 出模型接管'); continue; }
    if (k === 'select') { out.push('Select：卸力（按住 2 秒坐下关机）'); continue; }
    const m = held.find((x) => x !== k && inUse.includes(x) && cfg.keys[`${x}+${k}`]);
    if (m) { out.push(`${specCn(`${m}+${k}`)}：${functionLabel(cfg.keys[`${m}+${k}`], names)}`); continue; }
    if (inUse.includes(k)) {
      if (held.some((x) => x !== k && cfg.keys[`${k}+${x}`])) continue;
      out.push(`${KEY_CN[k]}（修饰键）：再按别的键是组合；直接松开${cfg.keys[k] ? `做「${functionLabel(cfg.keys[k], names)}」` : '什么都不做'}`);
      continue;
    }
    out.push(`${KEY_CN[k]}：${cfg.keys[k] ? functionLabel(cfg.keys[k], names) : '不用'}`);
  }
  for (const a of AXES) {
    const v = axes?.[a] ?? 0;
    const s = cfg.sticks?.[a];
    if (s && Math.abs(v) >= Math.max(0.1, s.deadzone)) out.push(`${AXIS_CN[a]} ${v > 0 ? '+' : ''}${v.toFixed(2)}：${STICK_CN[s.use]}${s.use !== 'none' && s.invert ? '（反向）' : ''}`);
  }
  return out;
}

/** 左边的功能列表：固定的 + 「动作」页的动作（出厂的、导入的；官方情绪单放「情绪」一组）+ 设置里有但列表里没有的动作。 */
export function functionRows(cfg, actions) {
  const rows = [];
  const add = (id, label, group, kind) => { if (!rows.some((r) => r.id === id)) rows.push({ id, label, group, kind }); };
  add('sys:slow', SYSTEM['sys:slow'][0], '走路', 'level');
  add('sys:head_mode', SYSTEM['sys:head_mode'][0], '走路', 'press');
  add('sys:body_mode', SYSTEM['sys:body_mode'][0], '走路', 'press');
  for (const a of actions || []) if (a.skill && a.skill !== 'sit_toggle') add('do:' + a.skill, a.name, a.emotion ? '情绪' : '动作', 'press');
  for (const s of ['ground_pick', 'roulade', 'kick_left', 'kick_right', 'handstand', 'hop_stable']) add('do:' + s, SKILL_CN[s], '动作', 'press');
  for (const s of Object.keys(EMOTION_CN)) add('do:' + s, EMOTION_CN[s], '情绪', 'press');   // 动作页读不到也列全 13 个
  for (const f of Object.values(cfg?.keys || {})) if (f.startsWith('do:') && f !== 'do:sit_toggle') add(f, SKILL_CN[f.slice(3)] || f.slice(3), '动作', 'press');
  add('sys:mouth_chirp', SYSTEM['sys:mouth_chirp'][0], '动作', 'level');
  add('sys:mouth_wheee', SYSTEM['sys:mouth_wheee'][0], '动作', 'level');
  for (const t of TOGGLES) add('toggle:' + t, TOGGLE_CN[t], '开关', 'press');
  add('do:sit_toggle', '坐下 / 站起', '系统', 'press');
  for (const f of ['sys:reboot', 'sys:walk_roller', 'sys:roller_action', 'sys:roller_stand']) add(f, SYSTEM[f][0], '系统', SYSTEM[f][2]);
  return rows;
}

/** 图上每个键旁边写什么（callouts）。 */
export function calloutsOf(cfg, names = {}, { compact = true } = {}) {
  const out = {};
  const inUse = modifiersInUse(cfg);
  for (const k of KEYS) {
    const f = cfg.keys[k];
    const combos = Object.keys(cfg.keys).filter((s) => s.startsWith(k + '+')).length;
    let text = f ? functionLabel(f, names) : '不用';
    if (inUse.includes(k)) text = `修饰×${combos} · 松开${f ? functionLabel(f, names) : '无'}`;
    out[k] = { text: compact && text.length > 13 ? text.slice(0, 12) + '…' : text, mark: f ? null : 'off' };
  }
  const axis = (a) => STICK_CN[cfg.sticks[a].use] + (cfg.sticks[a].invert ? '（反）' : '');
  const short = (t) => t.replace('（左右平移）', '').replace('头：', '头');
  out.ls = { text: `↕${short(axis('ly'))} ↔${short(axis('lx'))}` };
  out.rs = { text: `↕${short(axis('ry'))} ↔${short(axis('rx'))}` };
  out.start = { text: '进出模型接管（锁定）', mark: 'lock' };
  out.select = { text: '卸力·按住关机（锁定）', mark: 'lock' };
  out.r3 = { text: '语音（duck-echo）', mark: 'lock' };
  return out;
}
