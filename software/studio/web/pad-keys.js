import { wiiVersion } from './wii.js';
import { t as tr } from './i18n/core.js';
// 「手柄 → 按键设置」（#/pad-keys）：像游戏的按键设置——左边一行一个功能（走路 / 动作 / 开关 / 系统），写着现在是哪个键、
// 跟出厂不一样的标「改过」，点「改」再按手柄上的键（或者从下拉里挑）；右边是手柄图，每个键拉一条线写它现在做什么，选中哪一行就描黄哪个键。
// 下面：修饰键（LB / RB / LT / RT，按住它再按别的键 = 组合键）、四个摇杆轴、恢复默认 / 导出 / 导入、按键测试。
//
// 谁说了算：鸭子上的 padd（配套驱动 control.68 起）按卡上的 /etc/robot/feetech-ft5/pad-keys.json 走，网页关着手柄也照这个来；
// 这一页只改那个文件（/api/pad-keys → 小助手），每改一处马上存、padd 1 秒内用上。两边都校验（规则跟 padd 的 keymap.rs、
// Studio 的 pad_keys.py 一样，纯函数 validate 在下面，tests/pad_keys_ui_unit.mjs 直接测）。
// Start（进 / 出模型接管）和 Select（卸力 / 按住关机）锁死：不能改、不能进组合键。R3 留给语音（duck-echo），也不能放功能。
// 「改」：按手柄上的键或者从下拉里挑，选了就换（那个键原来的功能改成不用），提示里能撤销。
// 现在的设置先整理一遍再显示和存（normalize）：padd 还没有设置文件时自带的那份可能有一个功能在两个键上（旧「动作」页绑的 +
// 出厂的十字左 / L3），control.68 的 padd 不认这样的文件，所以只留一个；padd 回执 features 有 multi_key（control.69 起）就不整理。
// 「改」和「按键测试」的时候页面每秒在 padd 那边续一次「按键测试」：按什么键鸭子都不动（Select 照样卸力），手柄放下 3 秒自己恢复。
import { html, useState, useEffect, useRef, useCallback } from './i18n/ui.js';
import { GamepadSvg, kindOf } from './pad.js';
import { actionList } from './actions.js';
import { SCHEMA, MODIFIER_KEYS, AXES, STICK_USES, KEY_CN, STICK_CN, AXIS_CN, TOGGLE_CN, LOCKED, factory, specCn, functionLabel,
  validate, specOf, captureStep, pressedOf, wouldDo, functionRows, calloutsOf, clone, BIND_KEYS, VOICE_KEYS, normalize,
  replaceKey } from './pad-keys-logic.js';

// 键名、功能名在 pad-keys-logic.js 里是中文（跟 padd / pad_keys.py 对得上），只在显示时翻译。
const specTr = (spec) => String(spec).split('+').map((p) => tr(KEY_CN[p] || p)).join(' + ');
const NUM = (v, d) => (typeof v === 'number' && Number.isFinite(v) ? v : d);

export function PadKeysPage({ api, link, pd }) {
  const [view, setView] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [names, setNames] = useState({});
  const [actions, setActions] = useState([]);
  const [sel, setSel] = useState(null);           // 选中的行（功能 id 或 'stick:lx' / 'lock:start'）
  const [edit, setEdit] = useState(null);         // {f}：正在改哪一行
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const capture = useRef({});
  const fileInput = useRef(null);

  const load = useCallback(async () => {
    try {
      const r = await api('/api/pad-keys');
      if (r.ok) { setView(r.data); setLoadError(null); } else setLoadError(r.error || tr('读不到按键设置'));
    } catch { setLoadError(tr('连不上鸭子')); }
  }, []);
  useEffect(() => {
    load();
    const t = setInterval(load, 3000);
    (async () => {
      try {
        const r = await api('/api/models');
        if (r.ok && r.data) {
          const list = actionList(r.data).filter((x) => x.skill && x.kind !== 'walk');
          setActions(list.map((x) => ({ skill: x.skill, name: x.name, emotion: x.kind === 'emotion' })));
          setNames(Object.fromEntries(list.map((x) => [x.skill, x.name])));
        }
      } catch { /* 动作名读不到就用技能名 */ }
    })();
    return () => clearInterval(t);
  }, []);

  // 有人在看：让后端打开 padd 旁路（实时按键）。按键测试 / 改键时每秒续一次 padd 的「按键测试」
  useEffect(() => {
    const watch = () => link.cmd('pad.op', { op: 'watch' }, 3000);
    watch();
    const t = setInterval(watch, 2000);
    return () => clearInterval(t);
  }, []);
  const holdTest = testing || !!edit;
  useEffect(() => {
    if (!holdTest) return undefined;
    const renew = () => api('/api/pad-keys', { op: 'test', on: true }, 3000).catch(() => {});
    renew();
    const t = setInterval(renew, 1000);
    return () => { clearInterval(t); api('/api/pad-keys', { op: 'test', on: false }, 3000).catch(() => {}); };
  }, [holdTest]);

  const supported = !!view?.supported;
  const fileCfg = view?.file?.config;
  const multiKey = !!view?.multi_key;
  const tidy = normalize(fileCfg || view?.effective?.config || factory(), names, multiKey);
  const cfg = tidy.cfg;
  const fac = view?.factory || factory();
  const live = pd?.live || {};
  const pressed = pressedOf(live);

  // undo：撤销时存回去的那份（null = 删掉设置文件；不给 = 这条提示不带「撤销」）
  const save = async (next, ok, undo) => {
    if (next !== null) try { validate(next, names, multiKey); } catch (e) { setMsg({ kind: 'bad', text: e.message }); return false; }
    setBusy(true);
    try {
      const r = await api('/api/pad-keys', { op: 'save', config: next }, 15000);
      if (r.ok) { setView(r.data); setMsg({ kind: 'ok', text: tr(ok || '已保存') + (r.applied ? tr('，手柄已经按新的走了') : tr('，等手柄服务读到（1 秒内）')), undo }); return true; }
      setMsg({ kind: 'bad', text: r.error || tr('没存成') });
    } catch { setMsg({ kind: 'bad', text: tr('连不上鸭子，没存成') }); } finally { setBusy(false); }
    return false;
  };

  // 「改」：按手柄上的键（实时按键 10 次 / 秒）
  useEffect(() => {
    if (!edit || edit.spec) { capture.current = {}; return; }
    const got = captureStep(capture.current, pressed, cfg.modifiers || []);
    if (got) choose(got.spec);
  });
  // 选了键就换：这个键原来的功能改成不用、这个功能原来的键空出来，不问不拦；提示里带「撤销」（存回改之前页面上的那份）
  const choose = (spec) => {
    if (!edit) return;
    const parts = spec ? spec.split('+') : [];
    if (parts.some((p) => VOICE_KEYS.includes(p))) { setMsg({ kind: 'bad', text: tr('R3 是语音键（duck-echo：按一下开 / 关听你说话），换一个键') }); return; }
    if (spec && !BIND_KEYS.includes(parts[parts.length - 1])) { setMsg({ kind: 'bad', text: tr`${specTr(spec)} 不能设置` }); return; }
    const { cfg: next, text } = replaceKey(cfg, edit.f, spec, names);
    setEdit(null);
    save(next, text, cfg);
  };

  const toggleModifier = (m) => {
    const mods = cfg.modifiers || [];
    if (mods.includes(m)) {
      const used = Object.keys(cfg.keys).filter((s) => s.startsWith(m + '+'));
      if (used.length) { setMsg({ kind: 'bad', text: tr`${tr(KEY_CN[m])} 还有组合键在用（${used.map(specTr).join('、')}），先把它们改掉` }); return; }
      save({ ...clone(cfg), modifiers: mods.filter((x) => x !== m) }, tr`${tr(KEY_CN[m])} 不再是修饰键`);
    } else {
      const own = cfg.keys[m];
      save({ ...clone(cfg), modifiers: [...mods, m] }, tr`${tr(KEY_CN[m])} 设成修饰键` + (own ? tr`（按住它再按别的键是组合；没组合时它照旧「${tr(functionLabel(own, names))}」）` : ''));
    }
  };
  const setStick = (a, patch) => {
    const next = clone(cfg);
    next.sticks[a] = { ...next.sticks[a], ...patch };
    save(next, tr`${tr(AXIS_CN[a])} 已改`);
  };
  const exportFile = () => {
    const blob = new Blob([JSON.stringify(cfg, null, 1) + '\n'], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `pad-keys-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  const importFile = async (file) => {
    if (!file) return;
    let data;
    try { data = JSON.parse(await file.text()); } catch { setMsg({ kind: 'bad', text: tr('这个文件不是按键设置（读不出 JSON）') }); return; }
    if (data && typeof data === 'object' && data.config && data.schema === undefined) data = data.config;
    await save(data, tr`导入了 ${file.name}`);
  };
  const [armReset, setArmReset] = useState(false);
  const resetDefault = async () => {
    if (!armReset) { setArmReset(true); setTimeout(() => setArmReset(false), 4000); return; }
    setArmReset(false);
    setBusy(true);
    try {
      const r = await api('/api/pad-keys', { op: 'default' }, 15000);
      if (r.ok) { setView(r.data); setMsg({ kind: 'ok', text: tr('已恢复出厂按键') }); } else setMsg({ kind: 'bad', text: r.error || tr('没恢复成') });
    } finally { setBusy(false); }
  };

  const rows = functionRows(cfg, actions);
  const groups = ['走路', '动作', '情绪', '开关', '系统'];
  const selSpec = sel && !sel.startsWith('stick:') && !sel.startsWith('lock:') ? specOf(cfg, sel) : null;
  const hi = sel?.startsWith('stick:') ? [sel.slice(6)[0] === 'l' ? 'ls' : 'rs'] : sel?.startsWith('lock:') ? [sel.slice(5)] : selSpec ? selSpec.split('+') : [];
  const kind = live.device?.kind || pd?.status?.active?.kind || 'xbox';
  const src = view?.effective?.source;
  const diff = (f) => (specOf(cfg, f) || null) !== (specOf(fac, f) || null);
  const testLines = testing ? wouldDo(cfg, pressed, live.axes || {}, names) : [];
  const dis = busy || !supported;

  const row = (r) => {
    const spec = specOf(cfg, r.id);
    const editing = edit?.f === r.id;
    return html`<div class=${'pk-row' + (sel === r.id ? ' sel' : '') + (spec && spec.split('+').some((k) => pressed.has(k)) && testing ? ' live' : '')} key=${r.id}>
      <button type="button" class="pk-row-main" onClick=${() => setSel(r.id)} aria-pressed=${sel === r.id ? 'true' : 'false'}>
        <span class="pk-name">${tr(r.label)}${r.kind === 'hold' ? html`<em>按住</em>` : r.kind === 'level' ? html`<em>按着</em>` : null}</span>
        <span class=${'pk-cap' + (spec ? '' : ' none')}>${spec ? specTr(spec) : tr('不用')}</span>
        ${diff(r.id) ? html`<span class="pk-mark" title=${tr`出厂是 ${specOf(fac, r.id) ? specTr(specOf(fac, r.id)) : tr('不用')}`}>改过</span>` : html`<span class="pk-mark-sp"></span>`}
      </button>
      <button type="button" class="pk-btn" disabled=${dis} onClick=${() => { setSel(r.id); setEdit(editing ? null : { f: r.id }); setMsg(null); }}>${editing ? tr('取消') : tr('改')}</button>
      ${editing ? html`<div class="pk-edit" role="group" aria-label=${tr`改「${r.label}」的键`}>
        <p class="pk-listen">按手柄上的键${(cfg.modifiers || []).length ? tr('（按住修饰键再按别的键 = 组合）') : ''}…… 鸭子这时不会动。选了就换：那个键原来的功能改成不用。</p>
          <div class="pk-acts"><label>或者选：<select aria-label="选一个键" onChange=${(e) => e.target.value && choose(e.target.value === '-' ? null : e.target.value)}>
            <option value="">—</option>
            <option value="-">不用</option>
            ${BIND_KEYS.map((k) => html`<option value=${k}>${tr(KEY_CN[k])}${cfg.keys[k] && cfg.keys[k] !== r.id ? tr`（现在：${tr(functionLabel(cfg.keys[k], names))}）` : ''}</option>`)}
            ${r.kind === 'press' ? (cfg.modifiers || []).flatMap((m) => BIND_KEYS.filter((k) => k !== m).map((k) => html`<option value=${`${m}+${k}`}>${specTr(`${m}+${k}`)}${cfg.keys[`${m}+${k}`] ? tr`（现在：${tr(functionLabel(cfg.keys[`${m}+${k}`], names))}）` : ''}</option>`)) : null}
          </select></label></div>
      </div>` : null}
    </div>`;
  };

  return html`<section class="pk-page" aria-label="手柄按键设置" aria-busy=${busy}>
    <header class="pk-head">
      <div><h1>手柄按键设置</h1>
        <p>每个功能放在哪个键上。改了马上存进鸭子、手柄 1 秒内就按新的来；网页关着也一样。Start、Select 锁定不能改，R3 留给语音（duck-echo）。选了键就换，那个键原来的功能改成不用，提示里能撤销。</p></div>
      <div class="pk-acts">
        <a class="pk-btn" href="#/pad">← 回手柄</a>
        <button type="button" class=${'pk-btn' + (testing ? ' on' : '')} disabled=${!supported} onClick=${() => setTesting(!testing)}>${testing ? tr('结束按键测试') : tr('按键测试')}</button>
      </div>
    </header>
    ${loadError ? html`<div class="pk-note bad" role="alert">${tr(loadError)}</div>` : null}
    ${view && !supported ? html`<div class="pk-note warn" role="status">${tr(view.why)}</div>` : null}
    ${src === 'fallback' ? html`<div class="pk-note bad" role="alert">卡上的按键设置文件有问题，手柄现在按默认的走：${tr(view.effective.error)}</div>` : null}
    ${view?.file?.error && src !== 'fallback' ? html`<div class="pk-note bad" role="alert">卡上的按键设置文件认不出来：${tr(view.file.error)}</div>` : null}
    ${src === 'legacy' ? html`<div class="pk-note" role="status">还没有自己的按键设置：手柄现在跟以前一样（A / X / LB / RB / 十字下跟主程序配置里的 [pad] 走）。改任何一处就存成自己的设置。</div>` : null}
    ${view?.last_toggle ? html`<div class=${'pk-note ' + (view.last_toggle.ok ? 'ok' : 'bad')} role="status">刚才手柄上按的开关：${tr(TOGGLE_CN[view.last_toggle.toggle])}${view.last_toggle.on == null ? '' : view.last_toggle.on ? tr(' → 开') : tr(' → 关')}${view.last_toggle.ok ? '' : tr`，没成：${tr(view.last_toggle.why)}`}</div>` : null}
    ${tidy.notes.length && supported ? html`<div class="pk-note warn" role="status" data-tidy>
      ${src === 'file' ? tr('卡上的按键设置') : tr('手柄服务现在自带的按键')}有几处要整理（下次「改」任何一处时会一起存进去；R3 留给语音${multiKey ? '' : tr('、一个功能只放一个键')}）：
      <ul>${tidy.notes.map((t) => html`<li>${tr(t)}</li>`)}</ul>
      <button type="button" class="pk-btn" disabled=${dis} onClick=${() => save(cfg, tr('整理好了'), fileCfg || null)}>现在就整理并存好</button></div>` : null}
    ${msg ? html`<div class=${'pk-note ' + msg.kind} role=${msg.kind === 'bad' ? 'alert' : 'status'} data-msg>${tr(msg.text)}
      ${msg.undo !== undefined ? html` <button type="button" class="pk-btn" disabled=${dis} onClick=${() => save(msg.undo, tr('已撤销'))}>撤销</button>` : null}</div>` : null}
    ${testing ? html`<div class="pk-note test" role="status"><b>按键测试中：</b>按手柄上的任何键，这里显示它会做什么，鸭子不动（Select 照样能卸力）。
      ${testLines.length ? html`<ul>${testLines.map((t) => html`<li>${tr(t)}</li>`)}</ul>` : html`<span class="pk-dim">（现在什么都没按）</span>`}
      ${live.state !== 'attached' ? html`<span class="pk-dim">还没看到实体手柄的按键（${tr(live.why) || live.state || tr('等手柄')}）。</span>` : null}</div>` : null}

    <div class="pk-grid">
      <section class="pk-list" aria-label="功能">
        ${groups.map((g) => html`<div class="pk-group"><h2>${tr(g)}</h2>${rows.filter((r) => r.group === g).map(row)}</div>`)}
        <div class="pk-group"><h2>锁定的键</h2>
          ${LOCKED.map((l) => html`<div class=${'pk-row locked' + (sel === 'lock:' + l.key ? ' sel' : '')}><button type="button" class="pk-row-main" onClick=${() => setSel('lock:' + l.key)}>
            <span class="pk-name">${tr(l.does)}</span><span class="pk-cap">${l.label}</span><span class="pk-mark lock">锁定</span></button></div>`)}
        </div>
      </section>
      <section class="pk-side" aria-label="手柄图">
        <div class="pd-page pk-diagram"><${GamepadSvg} kind=${kind} live=${live} callouts=${calloutsOf(cfg, names, { compact: !wiiVersion(live) })} hi=${hi} /></div>
        ${wiiVersion(live)
          ? html`<p class="pk-dim">左列是 Wii 按法，右列是虚拟手柄输入。黄色框标出选中的键。</p>`
          : html`<p class="pk-dim">图是${tr(kindOf(kind).label)}的样子；黑的是现在按着的键，黄框是左边选中的那一行。</p>`}
        <div class="pk-box"><h2>修饰键</h2>
          <p class="pk-dim">设成修饰键的键：按住它再按别的键 = 组合键（组合只能放按一下就做的功能）。有组合在用时，它自己的功能改成「松开、而且中间没按组合」才做；没组合用它就跟原来一样按下就做。</p>
          <div class="pk-acts">${MODIFIER_KEYS.map((m) => html`<label class="pk-check"><input type="checkbox" disabled=${dis} checked=${(cfg.modifiers || []).includes(m)} onChange=${() => toggleModifier(m)} />${tr(KEY_CN[m])}</label>`)}</div>
          ${Object.keys(cfg.keys).some((s) => s.includes('+')) ? html`<ul class="pk-combos">${Object.entries(cfg.keys).filter(([s]) => s.includes('+')).map(([s, f]) => html`<li><span class="pk-cap">${specTr(s)}</span>${tr(functionLabel(f, names))}</li>`)}</ul>` : null}
        </div>
        <div class="pk-box"><h2>摇杆</h2>
          <p class="pk-dim">每个轴管什么（至少要有一个管「走路前后」）。反向、最大速度只管走路时；头模式 / 身体模式照旧。</p>
          <table class="pk-sticks"><thead><tr><th>轴</th><th>管什么</th><th>反向</th><th>最大速度</th><th>死区</th></tr></thead><tbody>
          ${AXES.map((a) => { const s = cfg.sticks[a]; return html`<tr class=${sel === 'stick:' + a ? 'sel' : ''} onClick=${() => setSel('stick:' + a)}>
            <td>${tr(AXIS_CN[a])}${Math.abs(live.axes?.[a] ?? 0) >= 0.1 ? html` <b class="pk-live">${(live.axes[a]).toFixed(2)}</b>` : null}</td>
            <td><select aria-label=${tr`${tr(AXIS_CN[a])} 管什么`} disabled=${dis} value=${s.use} onChange=${(e) => setStick(a, { use: e.target.value })}>${STICK_USES.map((u) => html`<option value=${u}>${tr(STICK_CN[u])}</option>`)}</select></td>
            <td><input type="checkbox" aria-label=${tr`${tr(AXIS_CN[a])} 反向`} disabled=${dis} checked=${s.invert} onChange=${(e) => setStick(a, { invert: e.target.checked })} /></td>
            <td><input type="number" aria-label=${tr`${tr(AXIS_CN[a])} 最大速度`} disabled=${dis} min="0.1" max="1" step="0.1" value=${NUM(s.scale, 1)} onChange=${(e) => setStick(a, { scale: Number(e.target.value) })} /></td>
            <td><input type="number" aria-label=${tr`${tr(AXIS_CN[a])} 死区`} disabled=${dis} min="0" max="0.5" step="0.05" value=${NUM(s.deadzone, 0.1)} onChange=${(e) => setStick(a, { deadzone: Number(e.target.value) })} /></td></tr>`; })}
          </tbody></table>
        </div>
      </section>
    </div>
    <footer class="pk-foot">
      <button type="button" class="pk-btn" disabled=${dis} onClick=${resetDefault}>${armReset ? tr('再点一次：全部恢复出厂') : tr('恢复默认')}</button>
      <button type="button" class="pk-btn" disabled=${!view} onClick=${exportFile}>导出</button>
      <button type="button" class="pk-btn" disabled=${dis} onClick=${() => fileInput.current?.click()}>导入</button>
      <input ref=${fileInput} type="file" accept=".json,application/json" hidden aria-label="选择按键设置文件" onChange=${(e) => { importFile(e.target.files[0]); e.target.value = ''; }} />
      <span class="pk-dim">导出的 JSON 拿到另一只鸭子的这一页「导入」就是同一套按键。</span>
    </footer>
  </section>`;
}
