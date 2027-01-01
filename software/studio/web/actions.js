import { t as tr } from './i18n/core.js';
// 「动作」页：鸭子会的所有动作放在一起——选一个看看，点播放让鸭子做，或者绑到手柄键上。
// 照「动作库」设计稿的 Studio 画板做：左边舞台，右边「我的动作」，下面五个手柄键。
// 数据和写操作都走模型库的接口（/api/models、/api/models/op），成功与否以主程序回读为准；
// 让鸭子做一次走遥控页同一条路（pad.op skill），能不能做由那边按鸭子现在的姿态判断。
import { html, useState, useEffect, useRef } from './i18n/ui.js';
import { ConfirmBox } from './confirm.js';
import { actionArgs, actionForm, bindingChoice, createModelReader, operationAvailability } from './models.js';

if (typeof document !== 'undefined' && !document.getElementById('actions-css')) {
  const sheet = document.createElement('link');
  sheet.id = 'actions-css';
  sheet.rel = 'stylesheet';
  sheet.href = new URL('./actions.css', import.meta.url).href;
  document.head.appendChild(sheet);
}

export const KEYS = [
  { button: 'a', label: 'A' }, { button: 'x', label: 'X' }, { button: 'lb', label: 'LB' },
  { button: 'rb', label: 'RB' }, { button: 'dpad_down', label: tr('十字下') },
];
// 镜像自带的单次动作：skill 是 robot.do 认的名字，slot 是模型页里的运行槽（绑键时用）。
export const BUILTIN = [
  { skill: 'roulade', slot: 'roulade', id: 'roulade', name: tr('前滚翻') },
  { skill: 'kick_left', slot: 'kick_left', id: 'kick_left', name: tr('踢左脚') },
  { skill: 'kick_right', slot: 'kick_right', id: 'kick_right', name: tr('踢右脚') },
  { skill: 'ground_pick', slot: 'ground_pick', id: 'ground_pick', name: tr('捡东西') },
  { skill: 'sit_toggle', slot: 'sitstand', id: 'sitstand', name: tr('坐下 / 站起'), toggle: true },
];
// 有渲染缩略图的动作（web/model/stills/）。导入的动作如果用的是这些名字，也用同一张图。
const STILLS = { roulade: 'roulade', kick_left: 'kick_left', kick_right: 'kick_right', ground_pick: 'ground_pick',
  sit_toggle: 'sitstand', sitstand: 'sitstand', walk: 'walk', crouch: 'crouch', idle_chest: 'idle_chest',
  // 「更多动作」两个（more_motions.MOTIONS 的 skill 名）：同一套渲染管线出的仿真定格
  handstand: 'handstand', hop_stable: 'hop_stable' };
const still = (key) => (STILLS[key] ? new URL(`./model/stills/${STILLS[key]}.webp`, import.meta.url).href : null);
const keyLabel = (b) => KEYS.find((k) => k.button === b)?.label || b;
// 键在「手柄 → 按键设置」里（padd 的 pad-keys.json），这里只显示。键名照按键设置页
const PK_CN = { south: 'A', east: 'B', west: 'X', north: 'Y', lb: 'LB', rb: 'RB', du: tr('十字上'), dd: tr('十字下'), dl: tr('十字左'), dr: tr('十字右'),
  l3: 'L3', r3: 'R3', lt: 'LT', rt: 'RT' };
export const specLabel = (spec) => String(spec).split('+').map((p) => PK_CN[p] || p).join('+');
/** 按键设置里放着这个动作的键（没读到按键设置 → null，退回模型库的 [pad] 绑定）。 */
export function padKeysOf(padKeys, skill) {
  const keys = padKeys?.config?.keys;
  if (!keys || !skill) return null;
  const fn = skill === 'sys:roller_stand' ? skill : 'do:' + skill;
  return Object.entries(keys).filter(([, f]) => f === fn).map(([s]) => s);
}
const seconds = (v) => (typeof v === 'number' && Number.isFinite(v) ? tr`${Math.round(v * 10) / 10} 秒` : null);

// 「我的动作」上面的筛选：内置 = 出厂的 5 个 + 走路；导入 = 导入的 + 别处手动加的（跟原来表头「导入 N」的算法一样）；情绪 = 官方情绪。
export const FILTERS = [
  { key: 'all', label: tr('全部') }, { key: 'builtin', label: tr('内置') }, { key: 'imported', label: tr('导入') }, { key: 'emotion', label: tr('情绪') },
];
export const filterOf = (item) => (item.kind === 'builtin' || item.kind === 'walk' ? 'builtin' : item.kind === 'emotion' ? 'emotion' : 'imported');
/** 每一类有几个；只有一类有东西时不显示筛选（全部 = 那一类）。选的那一类空了（比如导入的都删了）就退回全部。 */
export function filterCounts(items, want) {
  const counts = { all: items.length, builtin: 0, imported: 0, emotion: 0 };
  for (const x of items) counts[filterOf(x)] += 1;
  const shown = FILTERS.filter((f) => f.key === 'all' || counts[f.key] > 0);
  const active = shown.length > 2 && shown.some((f) => f.key === want) ? want : 'all';
  return { counts, shown: shown.length > 2 ? shown : [], active };
}

/** 把模型库的回读整理成「我的动作」列表：出厂的 5 个 + 走路 + 导入的 + 别处手动加的 + 主程序自带的官方情绪。 */
export function actionList(view) {
  const binds = view?.bindings || [];
  const keysOf = (skill) => binds.filter((b) => b.skill === skill).map((b) => b.button);
  const loaded = new Set(view?.loaded_skills || []);
  const durations = view?.skill_durations || {};
  const out = [];
  const motion = view?.motion_models || {};
  const roller = motion.mode === 'roller';
  for (const b of BUILTIN) {
    if (roller && b.slot === 'ground_pick') {
      const action = motion.roller_action;
      const spin = action === 'spin';
      const known = spin || action === 'crouch' || action === 'legacy_crouch';
      out.push({ key: 'b:ground_pick', kind: 'builtin', slot: b.slot, skill: b.skill,
        id: spin ? 'roller_spin' : known ? 'roller_crouch' : 'roller',
        name: spin ? tr('轮滑原地转') : known ? tr('轮滑下蹲') : tr('轮滑动作未确认'),
        keys: keysOf(b.skill), image: null, ready: known, state: known ? 'loaded' : 'missing',
        v12: action === 'crouch', error: known ? null : tr('轮滑动作未确认') });
      continue;
    }
    const slot = (view?.slots || []).find((s) => s.slot === b.slot);
    const ready = Boolean(slot?.path) && !slot?.error;
    out.push({ key: 'b:' + b.slot, kind: 'builtin', name: b.name, id: b.id, skill: b.skill, slot: b.slot,
      v12: b.slot === 'sitstand' && motion.sitstand === true,
      image: still(b.skill), keys: keysOf(b.skill), ready, state: ready ? 'loaded' : 'missing',
      duration: b.toggle ? tr('按一下切换') : seconds(durations[b.skill]) ? tr('约 ') + seconds(durations[b.skill]) : null,
      error: slot?.error || (ready ? null : tr('镜像里没装这个动作的模型')) });
  }
  out.push({ key: 'walk', kind: 'walk', name: roller ? tr('轮滑滑行') : tr('走路'),
    id: roller ? 'roller' : 'walk', skill: null, image: still('walk'), keys: [],
    v12: roller && motion.swizzle === true, ready: true, state: 'loaded', duration: roller ? null : tr('一直走') });
  // Recovery must go through padd's IMU and fall checks. Never dispatch robot.do here.
  if (roller && motion.standup) out.push({ key: 'roller_stand', kind: 'builtin', name: tr('轮滑起身'),
    id: 'roller_stand', skill: null, padFunction: 'sys:roller_stand', keys: [], image: null,
    v12: true, ready: true, state: 'loaded' });
  for (const a of view?.actions || []) {
    // 倒立 / 跳（more_motions.py）：参数固定，主程序版本不对就用不了
    const su = a.pack || null;
    out.push({ key: 'a:' + a.id, kind: 'imported', name: a.name, id: a.skill || a.suggest?.name || tr('还没装'), skill: a.skill,
      action: a, image: still(a.skill || a.suggest?.name), keys: a.buttons || [], ready: a.state === 'loaded' && (!su || su.available),
      state: a.state, duration: seconds(a.params?.duration ?? a.suggest?.duration), error: a.error || (su && !su.available ? su.reason : null),
      pack: su });
  }
  for (const m of view?.manual_actions || []) {
    out.push({ key: 'm:' + m.name, kind: 'manual', name: m.name, id: m.name, skill: m.skill, action: m,
      image: still(m.skill), keys: m.buttons || [], ready: m.state === 'loaded' && loaded.has(m.skill),
      state: m.state, duration: seconds(m.params?.duration) });
  }
  // 官方情绪（主程序 robotd 自己做，robot.do <名字>；装死不列）。loaded：true 认到 / false 卡上缺文件 / null 还没读到（照样能点，主程序回话）
  for (const e of view?.emotions || []) {
    const missing = e.loaded === false;
    out.push({ key: 'e:' + e.name, kind: 'emotion', name: e.label, id: e.name, skill: e.name, image: null, keys: keysOf(e.name),
      ready: !missing, state: missing ? 'missing' : 'loaded', duration: seconds(e.seconds) ? tr('约 ') + seconds(e.seconds) : null,
      error: missing ? e.why : null, note: e.note });
  }
  return out;
}

/** 选中某个动作时，点一个键要发什么、要不要先确认。 */
export function keyChoice(view, item, button) {
  if (!item || item.kind === 'walk') return { valid: false, reason: tr('走路用摇杆，不绑动作键。') };
  if (!item.ready) return { valid: false, reason: item.kind === 'imported' ? tr('先把这个动作装到鸭子上，再绑键。') : tr('这个动作现在用不了。') };
  const choice = bindingChoice(view, button, item.kind === 'builtin' ? item.slot : 'skill:' + item.skill);
  if (!choice.valid) return choice;
  const lines = [];
  if (choice.conflict) lines.push(tr`${keyLabel(button)} 现在是：${keyName(view, button)}`, tr`换成：${item.name}`);
  if (button === 'x' && item.skill !== 'roulade') lines.push(tr('X 键按住会连着发，动作会一遍接一遍地做。'));
  return { ...choice, confirm: lines.length ? lines : null, args: { ...choice.args, ...(lines.length ? { replace: true } : {}) } };
}

/** 键帽上写什么：出厂的写中文名，导入的写显示名，关掉的写「没绑」。 */
export function keyName(view, button) {
  const row = (view?.bindings || []).find((b) => b.button === button);
  if (!row) return tr('读不到');
  if (!row.skill) return tr('没绑动作');
  const item = actionList(view).find((x) => x.skill === row.skill);
  return item?.name || row.action_name || row.skill;
}

function uploadAction(file, csrf, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const query = new URLSearchParams({ filename: file.name, kind: 'action' });
    xhr.open('POST', `/api/models/import?${query}`);
    xhr.withCredentials = true;
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.setRequestHeader('X-CSRF', csrf || '');
    xhr.timeout = 180000;
    xhr.upload.onprogress = (e) => onProgress(e.lengthComputable ? Math.round(e.loaded / e.total * 100) : null);
    xhr.onload = () => { try { resolve({ status: xhr.status, ...JSON.parse(xhr.responseText) }); } catch { reject(new Error(tr('服务器没有返回有效结果，请刷新确认是否导入。'))); } };
    xhr.onerror = () => reject(new Error(tr('上传连接中断，请刷新确认后再试。')));
    xhr.ontimeout = () => reject(new Error(tr('上传或校验超时，请刷新确认后再试。')));
    xhr.send(file);
  });
}

function Thumb({ item, big }) {
  if (item.image) return html`<img class=${big ? 'ac-stage-img' : 'ac-thumb'} src=${item.image} alt=${big ? tr`${item.name}的样子` : ''} />`;
  return html`<span class=${big ? 'ac-stage-img ac-none' : 'ac-thumb ac-none'} aria-hidden="true">
    <svg viewBox="0 0 40 40"><path d="M11 24a9 8 0 0 1 18 0z" fill="currentColor" opacity=".55"/><rect x="11" y="24" width="18" height="3" rx="1.5" fill="currentColor" opacity=".8"/></svg></span>`;
}

// installed 表示模型文件在库里。缺文件时，只有服务端确认能从随包副本恢复才允许装上。
const hasInstallSource = (action) => action.installed === true || (action.state === 'none' && action.can_restore === true);

/** 倒立 / 跳：不填参数，装上时由 Studio 按训练时的合同登记。 */
function PackPanel({ item, busy, cap, onOp, onConfirm }) {
  const a = item.action;
  const su = item.pack;
  const sp = su.spec || {};
  const hop = su.kind === 'hop';
  return html`<div class="ac-install">
    <strong>还没装到鸭子上（参数固定）</strong>
    <p>${hop ? tr`跳 ${sp.duration} 秒（指令 1, 0, 0），再用 ${sp.unwind_s} 秒收住、头回中，然后接着走路。` : tr`倒立，最长 ${sp.duration} 秒。`}幅度 1.0。${su.legs_filter_note}。</p>
    <p>${su.how}</p>
    ${su.note ? html`<p>${su.note}</p>` : null}
    ${!su.available ? html`<p class="ac-bad">${su.reason}</p>` : null}
    <div class="ac-row">
      <button class="ac-btn blue" type="button" disabled=${busy || !cap.select || !hasInstallSource(a) || !su.available}
        title=${!su.available ? su.reason : !cap.select ? cap.reason : undefined}
        onClick=${() => onOp({ op: 'action_install', id: a.id }, tr`「${item.name}」装上了。`)}>装上</button>
      <button class="ac-btn danger" type="button" disabled=${busy || !cap.delete || !a.can_delete} title=${a.can_delete ? undefined : a.reason}
        onClick=${() => onConfirm({ lines: [tr`删除「${item.name}」？`, tr('删除后不会再自动放回来。')], label: tr('删除'),
          args: { op: 'delete', id: a.id }, success: tr('动作已删除'), after: 'reset' })}>删除</button>
    </div>
  </div>`;
}

/** 倒立 / 跳的舵机 P（要 control.66）：默认跟走路一样；装上了再改要先卸力（重新登记）。纯计算部分单独导出好测。 */
export function kpForm(kp, text) {
  const walk = Number.isInteger(kp?.walk_p) ? kp.walk_p : null;
  const raw = String(text ?? '').trim();
  if (raw === '' || (walk !== null && Number(raw) === walk)) return { ok: true, p: null };
  const n = Number(raw);
  if (!Number.isInteger(n) || n < (kp?.min ?? 1) || n > (kp?.max ?? 32)) return { ok: false, reason: tr`要填 ${kp?.min ?? 1}–${kp?.max ?? 32} 的整数，留空 = 跟走路一样` };
  return { ok: true, p: n };
}

function PackKp({ item, api, busy, onDone }) {
  const kp = item.pack.kp;
  const walk = Number.isInteger(kp.walk_p) ? kp.walk_p : null;
  const [text, setText] = useState(kp.value == null ? '' : String(kp.value));
  const [note, setNote] = useState(null);
  const [saving, setSaving] = useState(false);
  const parsed = kpForm(kp, text);
  const same = parsed.ok && parsed.p === (kp.value ?? null);
  const label = item.pack.kind === 'handstand' ? tr('倒立刚度 KP') : tr('这个动作的刚度 KP');
  const save = async (p) => {
    setSaving(true); setNote(null);
    try {
      const r = await api('/api/more-motions', { op: 'kp', key: item.pack.key, p }, 70000);
      if (!r.ok) throw new Error(r.error || tr('没改成'));
      setNote({ kind: 'ok', text: p == null ? tr('已改回跟走路一样') : tr`已设成 ${p}` + (item.state === 'loaded' ? tr('，已重新登记') : tr('，装上时一起登记')) });
      if (onDone) onDone();
    } catch (e) {
      setNote({ kind: 'bad', text: e.message });
    } finally { setSaving(false); }
  };
  return html`<div class="ac-install" data-kp>
    <strong>${label}</strong>
    <div class="ac-fields">
      <label>舵机 P（飞特，${kp.min}–${kp.max}）<input type="number" step="1" min=${kp.min} max=${kp.max} value=${text}
        placeholder=${walk == null ? tr('跟走路一样') : tr`跟走路一样（${walk}）`} aria-label=${label}
        disabled=${busy || saving || !kp.supported} onInput=${(e) => setText(e.target.value)} /></label>
    </div>
    <p>走路模型的 P：${walk == null ? tr('读不到') : walk}。这个动作开始时写进舵机，做完、叫停、摔倒、卸力时写回走路的 P（只改舵机的 RAM，断电就回出厂值）。${item.state === 'loaded' ? tr('已经装上的动作改 P 要重新登记，先卸力。') : ''}</p>
    <p class="ac-dim">${kp.note}。</p>
    ${!kp.supported ? html`<p class="ac-bad">现在的主程序不能给动作单独设舵机 P，要在「设置 → 配套驱动」装新版配套驱动（control.69）。</p>` : null}
    ${!parsed.ok ? html`<p class="ac-bad">${parsed.reason}</p>` : null}
    ${note ? html`<p class=${note.kind === 'bad' ? 'ac-bad' : ''} role="status">${note.text}</p>` : null}
    <div class="ac-row">
      <button class="ac-btn blue" type="button" disabled=${busy || saving || !parsed.ok || same || (!kp.supported && parsed.p != null)}
        onClick=${() => save(parsed.p)}>${saving ? tr('正在保存…') : tr('保存')}</button>
      <button class="ac-btn" type="button" disabled=${busy || saving || kp.value == null}
        onClick=${() => { setText(''); save(null); }}>恢复默认</button>
    </div>
  </div>`;
}

function InstallPanel({ item, busy, cap, onOp, onConfirm, onCancel }) {
  const a = item.action;
  const [form, setForm] = useState(() => actionForm(a));
  const [touched, setTouched] = useState(false);
  const set = (k) => (e) => { setTouched(true); setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }); };
  const parsed = actionArgs(form);
  const installed = a.state !== 'none';
  const disabled = busy || !cap.select || !hasInstallSource(a);
  return html`<form class="ac-install" onSubmit=${async (e) => {
    e.preventDefault(); setTouched(true);
    if (disabled || !parsed.ok) return;
    const ok = await onOp({ op: 'action_install', id: a.id, ...parsed.args },
      installed ? tr`「${item.name}」的参数改好了` : tr`「${item.name}」装上了。第一次做请把鸭子架起来。`);
    if (ok && onCancel) onCancel();
  }}>
    <strong>${installed ? tr('改参数') : tr('还没装到鸭子上')}</strong>
    <div class="ac-fields">
      <label>动作名（英文）<input value=${form.name} maxLength="32" placeholder="比如 crouch" aria-label="动作名" onInput=${set('name')} disabled=${busy} /></label>
      <label>做多久（秒）<input type="number" step="0.1" min="0.2" max="60" value=${form.duration} aria-label="时长" onInput=${set('duration')} disabled=${busy} /></label>
    </div>
    <details><summary>高级（一般照动作包里写的就行）</summary>
      <div class="ac-fields">
        <label>指令（3 个数）<input value=${form.command} aria-label="指令" onInput=${set('command')} disabled=${busy} /></label>
        <label>收尾指令<input value=${form.unwind} aria-label="收尾指令" onInput=${set('unwind')} disabled=${busy} /></label>
        <label>收尾多久（秒）<input type="number" step="0.1" min="0" max="10" value=${form.unwind_s} aria-label="收尾秒数" onInput=${set('unwind_s')} disabled=${busy} /></label>
        <label>幅度<input type="number" step="0.05" min="0.05" max="2" value=${form.action_scale} aria-label="幅度" onInput=${set('action_scale')} disabled=${busy} /></label>
        <label>力度比例<input type="number" step="0.05" min="0.2" max="2" value=${form.gain_ratio} aria-label="力度比例" onInput=${set('gain_ratio')} disabled=${busy} /></label>
        <label class="ac-check"><input type="checkbox" checked=${form.chain} onChange=${set('chain')} disabled=${busy} />做的时候再按一次，接着再做一遍</label>
      </div>
      <p>指令是动作进行时喂给模型的 3 个数，「蹲 / 站」这类开关式的写 1, 0, 0。收尾是做完以后用收尾指令再跑几秒，让它自己站回来。幅度要跟训练时一样，一般是 1。</p>
    </details>
    ${touched && !parsed.ok ? html`<p class="ac-bad">${tr(parsed.reason)}</p>` : null}
    <div class="ac-row">
      <button class="ac-btn blue" type="submit" disabled=${disabled} title=${tr(!cap.select ? cap.reason : undefined)}>${installed ? tr('保存参数') : tr('装上')}</button>
      ${onCancel ? html`<button class="ac-btn" type="button" disabled=${busy} onClick=${onCancel}>取消</button>` : null}
      ${!installed ? html`<button class="ac-btn danger" type="button" disabled=${busy || !cap.delete || !a.can_delete} title=${tr(a.can_delete ? undefined : a.reason)}
        onClick=${() => onConfirm({ lines: [tr`删除「${item.name}」？`, tr('删除后要再用，得重新导入动作包。')], label: tr('删除'),
          args: { op: 'delete', id: a.id }, success: tr('动作已删除'), after: 'reset' })}>删除</button>` : null}
    </div>
  </form>`;
}

export function ActionsPage({ api, csrf, link, plazaUrl }) {
  const [view, setView] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [sel, setSel] = useState('b:roulade');
  const [padKeys, setPadKeys] = useState(null);   // 手柄按键设置的现状（padd 在用的那一份）
  const [editing, setEditing] = useState(false);
  const [pending, setPending] = useState('');
  const [message, setMessage] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [doing, setDoing] = useState(false);
  const [swap, setSwap] = useState(0);
  const [filter, setFilter] = useState('all');
  const listBox = useRef(null);
  const lastFilter = useRef('all');
  const mounted = useRef(true);
  const working = useRef(false);
  const fileInput = useRef(null);
  const confirmArea = useRef(null);
  const reader = useRef(null);
  if (!reader.current) reader.current = createModelReader(api);

  const load = async () => {
    if (working.current) return;
    try {
      const r = await reader.current.read();
      if (!r) return;
      if (!r.ok || !r.data) throw new Error(r.error || tr('读不到动作列表。'));
      if (mounted.current) { setView(r.data); setLoadError(''); }
      api('/api/pad-keys').then((k) => { if (mounted.current) setPadKeys(k?.ok && k.data?.supported ? k.data.effective : null); }).catch(() => {});
    } catch (e) {
      if (mounted.current) setLoadError(e.message || tr('连接失败，请刷新重试。'));
    }
  };
  useEffect(() => {
    mounted.current = true; load();
    const timer = setInterval(() => { if (document.visibilityState !== 'hidden') load(); }, 5000);
    return () => { mounted.current = false; clearInterval(timer); };
  }, []);

  // 键帽在页面下面，确认框在上面：弹出时滚到眼前，不然点完键看不到要确认什么。
  useEffect(() => { if (confirm) confirmArea.current?.scrollIntoView({ block: 'center', behavior: 'smooth' }); }, [confirm]);

  const cap0 = operationAvailability(view);
  const cap = loadError ? { ...cap0, select: false, delete: false, import: false, reason: loadError } : cap0;
  const busy = Boolean(pending);
  // 键：按键设置读得到就用它（padd 实际在用的），读不到退回模型库报的 [pad] 绑定
  const items = actionList(view).map((x) => { const k = padKeysOf(padKeys, x.padFunction || x.skill); return k ? { ...x, keys: k, keyNames: k.map(specLabel) } : { ...x, keyNames: x.keys.map(keyLabel) }; });
  const item = items.find((x) => x.key === sel) || items[0];
  // 同名的动作可能来自不同包。只认这次「装上」失败的库条目，换选或回读状态变化后撤销确认。
  const repairTarget = item?.kind === 'imported' && item.state === 'none' && hasInstallSource(item.action)
    && (!item.pack || item.pack.available)
    ? item.action.id : null;
  const repairable = Boolean(repairTarget && message?.repairId === repairTarget);
  const confirmingRepair = confirm?.args?.op === 'action_repair';
  useEffect(() => {
    if (message?.repairId && !repairable) setMessage(null);
    if (confirmingRepair && (!repairable || !cap.select)) setConfirm(null);
  }, [message, repairable, confirmingRepair, cap.select]);
  const pick = (key) => { if (key !== sel) { setSel(key); setEditing(false); setSwap((n) => n + 1); } };
  const groups = filterCounts(items, filter);
  const shownItems = groups.active === 'all' ? items : items.filter((x) => filterOf(x) === groups.active);

  // 列表在自己的框里滚：换了筛选从头看；选中的那个在框里就滚到看得见（只滚这个框，不带着整页跳）。
  // 选中的被筛掉了也不换选中——左边照样显示它。
  useEffect(() => {
    const box = listBox.current;
    if (!box) return;
    if (lastFilter.current !== groups.active) { lastFilter.current = groups.active; box.scrollTop = 0; }
    const row = box.querySelector('.ac-item.sel');
    if (!row) return;
    const r = row.getBoundingClientRect();
    const top = r.top - box.getBoundingClientRect().top + box.scrollTop - 4;
    const bottom = top + r.height + 8;
    if (top < box.scrollTop) box.scrollTop = top;
    else if (bottom > box.scrollTop + box.clientHeight) box.scrollTop = bottom - box.clientHeight;
  }, [groups.active, item?.key, items.length]);

  const onOp = async (args, success, after) => {
    if (working.current) return false;
    if (args.op === 'action_repair' && (!repairable || args.id !== repairTarget || !cap.select)) return false;
    working.current = true; reader.current.invalidate();
    setPending(tr('正在保存，等鸭子确认…')); setMessage(null);
    try {
      const r = await api('/api/models/op', args, 60000);
      if (!r.ok || !r.data) {
        const repairId = args.op === 'action_install' && r.ok === false && r.code === 'action_repairable'
          && args.id === repairTarget ? repairTarget : null;
        if (mounted.current) setMessage({ kind: 'bad', text: r.error || tr('没有成功，请刷新确认现在的状态。'), repairId });
        return false;
      }
      if (mounted.current) { setView(r.data); setMessage({ kind: 'ok', text: success }); if (after === 'reset') setSel('b:roulade'); }
      return true;
    } catch (e) {
      if (mounted.current) setMessage({ kind: 'bad', text: e.name === 'AbortError' ? tr('等确认超时了，请刷新看现在的状态。') : e.message });
      return false;
    } finally {
      working.current = false;
      if (mounted.current) { setPending(''); setConfirm(null); }
    }
  };
  const ask = (c) => setConfirm(c);

  const doImport = async (file) => {
    if (!file || working.current) return;
    if (!/\.(onnx|zip|tar\.gz|tgz)$/i.test(file.name)) { setMessage({ kind: 'bad', text: tr('请选择 .onnx 模型，或 ZIP、tar.gz 动作包。') }); return; }
    working.current = true; reader.current.invalidate(); setMessage(null); setPending(tr('正在上传动作包…'));
    try {
      const before = new Set((view?.actions || []).map((a) => a.id));
      const r = await uploadAction(file, csrf, (p) => mounted.current && setPending(p === 100 ? tr('上传完了，正在检查模型…') : tr`正在上传动作包… ${p ?? ''}%`));
      if (!r.ok || !r.data) throw new Error(r.error || tr('没导入成功。'));
      if (mounted.current) {
        setView(r.data);
        const added = (r.data.actions || []).find((a) => !before.has(a.id));
        if (added) { setSel('a:' + added.id); setSwap((n) => n + 1); }
        setMessage({ kind: 'ok', text: tr('动作放进来了，还没装到鸭子上。确认动作名和时长，点「装上」。') });
      }
    } catch (e) {
      if (mounted.current) setMessage({ kind: 'bad', text: e.message });
    } finally {
      working.current = false;
      if (fileInput.current) fileInput.current.value = '';
      if (mounted.current) setPending('');
    }
  };

  const play = async () => {
    if (!item?.ready || !item.skill || doing) return;
    setDoing(true); setMessage(null);
    const r = await link.cmd('pad.op', { op: 'skill', name: item.skill }, 4000);
    if (mounted.current) {
      setDoing(false);
      setMessage(r.ok ? { kind: 'ok', text: tr`鸭子在做「${item.name}」。` } : { kind: 'bad', text: r.reason || r.error || tr('鸭子没接这个动作。') });
    }
  };

  const stopPack = async () => {
    setMessage(null);
    try {
      const r = await api('/api/more-motions', { op: 'stop' }, 6000);
      if (mounted.current) setMessage(r.ok ? { kind: 'ok', text: tr('已叫停：走路策略关了，鸭子回站姿。再按 Start 接着走。') }
        : { kind: 'bad', text: r.error || tr('没停成，按手柄 Start。') });
    } catch (e) {
      if (mounted.current) setMessage({ kind: 'bad', text: tr('没停成，按手柄 Start。') });
    }
  };

  const a = item?.action;
  const tags = [];
  if (item) {
    tags.push({ cls: '', text: item.kind === 'builtin' ? tr('出厂自带') : item.kind === 'walk' ? tr('出厂自带') : item.kind === 'manual' ? tr('别处加的')
      : item.kind === 'emotion' ? tr('官方情绪') : tr('导入') });
    if (item.v12) tags.push({ cls: '', text: tr('官方 v12') });
    if (item.duration) tags.push({ cls: '', text: item.duration });
    if (item.kind !== 'walk') tags.push(item.keys.length ? { cls: 'key', text: item.keyNames.join('、') + tr(' 键') } : { cls: 'warn', text: tr('还没绑键') });
    if (item.pack) tags.push({ cls: '', text: tr('参数固定') });
    if (item.pack && !item.pack.available) tags.push({ cls: 'bad', text: tr('这个主程序上用不了') });
    if (item.kind === 'imported' && item.state === 'loaded' && !item.pack) tags.push({ cls: 'warn', text: tr('新动作，先架起来试') });
    if (item.kind === 'imported' && item.state === 'none') tags.push({ cls: 'warn', text: tr('还没装到鸭子上') });
    if (item.state === 'failed') tags.push({ cls: 'bad', text: tr('没加载成功') });
  }
  const showInstall = item?.kind === 'imported' && (item.state !== 'loaded' || (editing && !item.pack));
  const builtinCount = items.filter((x) => x.kind === 'builtin' || x.kind === 'walk').length;
  const emotionItems = items.filter((x) => x.kind === 'emotion');
  const importCount = items.length - builtinCount - emotionItems.length;
  const dockSub = item?.key === 'roller_stand' ? tr('仅在轮滑模式确认倒地后，用手柄的轮滑起身键触发。')
    : item?.kind === 'walk' && item.id === 'roller' ? tr('用手柄摇杆滑行。')
    : item?.kind === 'walk' ? tr('走路用「手柄」页的摇杆，按 Start 站起来、再按 Start 开始走。')
    : !item?.ready ? (item?.error || tr('这个动作现在用不了。'))
    : item?.pack ? item.pack.how
    : item?.kind === 'emotion' ? tr`${item.note}点播放鸭子就做：要先按 Start 站好、开始走；做的时候摇杆暂停，叫声从鸭子喇叭出。`
    : tr('点播放，鸭子就做这个动作（要先按 Start 站好）。');

  const listItem = (x) => html`<button type="button" class=${'ac-item' + (x.key === item?.key ? ' sel' : '')} aria-pressed=${x.key === item?.key ? 'true' : 'false'} onClick=${() => pick(x.key)}>
          <${Thumb} item=${x} />
          <span class="ac-item-text"><span class="ac-item-name">${x.name}${x.kind === 'imported' && x.state === 'loaded' && !x.keys.length ? html`<em>新</em>` : null}</span>
            <span class="ac-item-sub">${x.id}${x.v12 ? ' · ' + tr('官方 v12') : ''}${x.duration ? ' · ' + x.duration : ''}</span></span>
          ${x.kind === 'walk' ? html`<span class="ac-pill">摇杆</span>`
            : x.state === 'none' ? html`<span class="ac-pill warn">没装</span>`
            : x.state === 'failed' || x.state === 'missing' ? html`<span class="ac-pill bad">用不了</span>`
            : x.keys.length ? x.keyNames.map((k) => html`<span class="ac-cap">${k}</span>`)
            : html`<span class="ac-pill warn">没绑键</span>`}
        </button>`;

  return html`<section class="ac-page" aria-label="动作" aria-busy=${busy}>
    <header class="ac-head">
      <div><h1>动作</h1><p>选一个看看，点播放让鸭子做，或者绑到手柄键上。</p></div>
      <div class="ac-row">
        ${plazaUrl ? html`<a class="ac-btn" href=${plazaUrl} target="_blank" rel="noopener">动作广场 ↗</a>` : null}
        <button class="ac-btn blue" type="button" disabled=${busy || !cap.import} title=${tr(!cap.import ? (view?.capabilities?.import_reason || cap.reason) : undefined)}
          onClick=${() => fileInput.current?.click()}>导入动作包</button>
        <input ref=${fileInput} type="file" accept=".onnx,.zip,.tar.gz,.tgz" hidden onChange=${(e) => doImport(e.target.files[0])} aria-label="选择动作包" />
      </div>
    </header>
    ${view?.v12_status === 'pending' ? html`<div class="ac-note warn" role="status">${tr('等待普通模式卸力，随后自动更新原厂坐站和轮滑模型。')}</div>` : null}
    ${view?.v12_status === 'v12_applied' ? html`<div class="ac-note ac-row" role="status">
      ${view.motion_models?.sitstand ? tr('已更新四个出厂模型。动作标识以主程序实际加载为准。') : tr('四个模型已写入。请重启鸭子，再核对动作页的 v12 标识。')}
      <button class="ac-btn" type="button" disabled=${busy || !cap.select} onClick=${() => ask({
        lines: [tr('恢复升级前的坐站和三个轮滑模型。重启后生效，保留其他动作和按键。')],
        label: tr('确认恢复模型'), args: { op: 'v12_restore', confirmed: true },
        success: tr('已恢复升级前的四个模型，请重启鸭子。') })}>${tr('恢复升级前的四个模型')}</button>
    </div>` : null}
    ${view?.v12_status === 'v12_preserved' ? html`<div class="ac-note warn" role="status">${tr('未自动替换模型，请检查板型、自定义模型或配置。')}</div>` : null}
    ${view?.v12_status === 'v12_driver' ? html`<div class="ac-note warn" role="status">${tr('自动更新四个模型需要配套驱动 control.69。')}</div>` : null}
    ${view?.v12_status === 'v12_error' ? html`<div class="ac-note bad" role="alert">${tr('模型更新未确认。请先保持卸力，检查日志和剩余空间，再重启复核。')}</div>` : null}
    ${loadError ? html`<div class="ac-note bad" role="alert">${tr(loadError)}</div>` : null}
    ${view && !cap.select && !loadError ? html`<div class="ac-note warn" role="status">${tr(cap.reason)}（看动作、让鸭子做不受影响；换键、装动作要先卸力）</div>` : null}
    ${message ? html`<div class=${`ac-note ${message.kind}${repairable ? ' ac-row' : ''}`} role=${message.kind === 'bad' ? 'alert' : 'status'}>
      ${tr(message.text)}
      ${repairable ? html`<button class="ac-btn" type="button" disabled=${busy || !cap.select}
        title=${tr(!cap.select ? cap.reason : undefined)} onClick=${() => ask({
          lines: [a.installed ? tr`只恢复「${item.name}」的随包模型，原文件会保留备份。`
            : tr`原文件已缺失，只恢复「${item.name}」的随包模型。`, tr('不会安装或播放动作。恢复后请手动点「装上」。')],
          label: tr('确认恢复模型'), args: { op: 'action_repair', id: a.id, confirmed: true },
          success: tr`「${item.name}」的模型已恢复。请手动点「装上」。` })}>恢复随包模型</button>` : null}
    </div>` : null}
    ${pending ? html`<div class="ac-note progress" role="status">${pending}</div>` : null}
    <div ref=${confirmArea}>${confirm && (!confirmingRepair || (repairable && cap.select)) ? html`<${ConfirmBox} lines=${confirm.lines} confirmLabel=${tr(confirm.label)} cancelLabel="取消" busy=${busy}
      onCancel=${() => setConfirm(null)} onConfirm=${() => onOp(confirm.args, confirm.success, confirm.after)} cls="ac-confirm" />` : null}</div>

    <div class="ac-grid">
      <section class="ac-stage" aria-label="舞台">
        ${item ? html`<div class=${`ac-stage-top swap${swap % 2}`}>
          <h2>${item.name}<span>${item.id}</span></h2>
          <div class="ac-tags">${tags.map((t) => html`<span class=${'ac-tag ' + t.cls}>${t.text}</span>`)}</div>
          ${item.kind === 'imported' && item.state !== 'none' && !editing ? html`<div class="ac-row ac-stage-acts">
            ${item.pack ? null : html`<button class="ac-btn ghost" type="button" disabled=${busy || !cap.select} onClick=${() => setEditing(true)}>改参数</button>`}
            <button class="ac-btn ghost" type="button" disabled=${busy || !cap.select} onClick=${() => ask({
              lines: [tr`把「${item.name}」从鸭子上卸下？`, tr('卸下后文件还在，随时可以再装。') + (item.keys.length ? tr`（${item.keyNames.join('、')} 键在按键设置里还放着它，卸下后按了主程序会说没有这个动作）` : '')],
              label: tr('卸下'), args: { op: 'action_uninstall', id: a.id }, success: tr`「${item.name}」卸下了` })}>卸下</button>
          </div>` : null}
        </div>
        <div class=${`ac-stage-pic swap${swap % 2}`}><${Thumb} item=${item} big=${true} /></div>
        ${showInstall && item.pack ? html`<${PackPanel} key=${item.key} item=${item} busy=${busy} cap=${cap} onOp=${onOp} onConfirm=${ask} />`
          : showInstall ? html`<${InstallPanel} key=${item.key + (editing ? ':e' : '')} item=${item} busy=${busy} cap=${cap} onOp=${onOp} onConfirm=${ask}
          onCancel=${item.state === 'loaded' ? () => setEditing(false) : null} />` : html`<div class="ac-dock">
          <button class="ac-play" type="button" aria-label=${tr`让鸭子做 ${item.name}`} disabled=${!item.ready || !item.skill || doing} onClick=${play}>
            <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M6 3.4v13.2L17 10z" fill="#FFF"/></svg></button>
          <div class="ac-dock-text"><strong>${!item.skill ? tr('手柄操作') : doing ? tr('正在发给鸭子…') : tr('让鸭子做这个动作')}</strong><span>${dockSub}</span></div>
          ${item.pack ? html`<button class="ac-btn danger" type="button" onClick=${stopPack}>停止</button>` : null}
          ${item.kind !== 'walk' ? html`<a class="ac-btn ghost" href="#/pad-keys" aria-label=${tr`在按键设置里给「${item.name}」放键`}>设置按键</a>` : null}
        </div>`}
        ${item.pack?.kp ? html`<${PackKp} key=${item.key + ':kp:' + (item.pack.kp.value ?? '')} item=${item} api=${api} busy=${busy}
          onDone=${() => { reader.current.invalidate(); load(); }} />` : null}` : html`<p class="ac-dim">正在读动作列表…</p>`}
      </section>

      <section class="ac-list" aria-label="我的动作">
        <div class="ac-list-head"><h2>我的动作</h2>${groups.shown.length ? null
          : html`<span>内置 ${builtinCount} · 导入 ${importCount}${emotionItems.length ? tr` · 情绪 ${emotionItems.length}` : ''}</span>`}</div>
        ${groups.shown.length ? html`<div class="ac-filter" role="group" aria-label="筛选我的动作">
          ${groups.shown.map((f) => html`<button type="button" class=${f.key === groups.active ? 'on' : ''} aria-pressed=${f.key === groups.active ? 'true' : 'false'}
            aria-label=${tr`${f.label}，${groups.counts[f.key]} 个`} onClick=${() => setFilter(f.key)}>${f.label}<span aria-hidden="true">${groups.counts[f.key]}</span></button>`)}
        </div>` : null}
        <div class="ac-scroll" ref=${listBox}>
          ${shownItems.filter((x) => x.kind !== 'emotion').map(listItem)}
          ${groups.active === 'all' || groups.active === 'imported' ? html`<button class="ac-add" type="button" disabled=${busy || !cap.import} onClick=${() => fileInput.current?.click()}>＋ 导入动作包</button>` : null}
          ${emotionItems.length && (groups.active === 'all' || groups.active === 'emotion') ? html`<div class="ac-list-head ac-list-sub"><h3>官方情绪</h3><span>主程序自带</span></div>
            ${view?.emotions_note ? html`<p class="ac-bad ac-list-note" role="status">${view.emotions_note}</p>` : null}
            ${emotionItems.map(listItem)}` : null}
        </div>
      </section>
    </div>

    <section class="ac-more ac-keys-link" aria-label="手柄按键">
      <div><h2>手柄按键</h2><p>哪个键做哪个动作、组合键、摇杆，都在「手柄 → 按键设置」里改（这里不再单独改）。${padKeys ? '' : tr('（现在读不到按键设置：下面的键是主程序配置 [pad] 里的。）')}</p></div>
      <a class="ac-btn" href="#/pad-keys">打开按键设置</a>
    </section>

    <section class="ac-more">
      <div><h2>走路和站立模型</h2><p>换走路模型、恢复内置模型在这里，做法和原来的「模型」页一样。</p></div>
      <a class="ac-btn" href="#/models">打开</a>
    </section>
  </section>`;
}
