import { t as tr } from './i18n/core.js';
// 「玩法」页（开关以主程序的回答为准、点了以后马上回读，激光颜色，马上生效的标注）：追激光 / 跟随 / 自主 / 合唱的开关和主要设置都在这一页；最下面是 0.23.2 带来的
// 「小习惯」开关（默认关）。手柄页、顶栏原来的按钮照旧能用，这里是主入口。
//
// 开关：追激光、自主、合唱（开始 / 停止）发主程序指令（pad.op，跟手柄页同一套），重启鸭子后是关的；
// 跟随、允许合唱也走 pad.op（后端交给小助手改配置）；小习惯和各项设置走 /api/play（小助手 play-set 改主程序配置）。
// 设置只写跟默认不一样的项；「恢复默认」= 把写进去的那一段删掉，配置回到原来逐字节一样（恢复旧配套驱动要求这样）。
// 纯计算（表单 ↔ 要发的值）单独导出，tests/play_ui_unit.mjs 直接测。
//
// 开关的现状：/api/play 回的 switches 是后端每次现问主程序的（追激光 / 自主问 robot.mode，跟随 / 允许合唱看配置
// 文件，合唱看实时状态），一项读不到（null）才退回手柄页的快照。点了开关：先显示「正在打开 / 正在关闭」，每 0.3 秒回读，
// 看到新状态（最多 5 秒）再放下。别处（手柄页、顶栏、手柄键）改的，每秒一次的回读也跟上。只看手柄页快照的话，
// 追激光已经开了页面还会显示「关着」。
import { html, useState, useEffect, useRef } from './i18n/ui.js';

// 每段页面上能改的设置（键、范围、默认值以后端 /api/play 回来的为准）
export const FIELDS = {
  laser: [
    { k: 'color', type: 'choice', label: tr('激光颜色'), needs: 'laser_color',
      options: [['red', tr('红')], ['green', tr('绿')], ['any', tr('都追')]] },
    { k: 'walk', type: 'choice', label: tr('看到光点'), options: [[true, tr('走过去')], [false, tr('只转头看')]] },
    { k: 'stop_m', type: 'num', label: tr('停在离光点多远（米）'), step: 0.05 },
    { k: 'vx_max', type: 'num', label: tr('最快走多快（米/秒）'), step: 0.01 },
  ],
  follow: [
    { k: 'target', type: 'choice', label: tr('跟谁'), options: [['any', tr('人和鸭子都跟')], ['person', tr('只跟人')], ['duck', tr('只跟鸭子')]] },
    { k: 'walk', type: 'choice', label: tr('看到了'), options: [[true, tr('走过去')], [false, tr('只转头看')]] },
    { k: 'person_stop_m', type: 'num', label: tr('离人保持多远（米）'), step: 0.05 },
    { k: 'duck_stop_m', type: 'num', label: tr('离鸭子保持多远（米）'), step: 0.05 },
    { k: 'vx_max', type: 'num', label: tr('最快走多快（米/秒）'), step: 0.01 },
  ],
  autonomous: [
    { k: 'pad_idle_s', type: 'num', label: tr('手柄松开多久，交回给它自己（秒）'), step: 5 },
  ],
  idle: [
    { k: 'after_s', type: 'num', label: tr('停下多久开始东张西望（秒）'), step: 0.5 },
  ],
  // 摄像头自动曝光的上限（摄像头页上改；mediad 每秒重读）
  camera_ae: [
    { k: 'max_exposure_lines', type: 'num', int: true, label: tr('最长快门（行；1 行约 0.019 毫秒，1760 行以内不掉帧）'), step: 10 },
    { k: 'max_digital_gain', type: 'num', label: tr('数字增益上限（倍；越大越亮也越花）'), step: 1 },
  ],
};
// 设置里同时管着开关的那一项：「恢复默认」只恢复设置，不动开关
export const SWITCH_KEY = { follow: 'enabled', idle: 'enabled' };

/** 这一段在这个主程序上能改的项：要某项能力（needs）而主程序没报的不显示、不发。 */
export function fieldsOf(section, features) {
  return (FIELDS[section] || []).filter((f) => !f.needs || !!features?.[f.needs]);
}

/** 一段的表单初值（字符串，给输入框用）。 */
export function playForm(section, sv, features) {
  const out = {};
  for (const f of fieldsOf(section, features)) out[f.k] = f.type === 'num' ? String(sv?.values?.[f.k] ?? '') : sv?.values?.[f.k];
  return out;
}

/** 开关现在是开还是关：点了还没回读到的用「正在…」的目标，否则主程序的回答（switches），读不到才用手柄页快照。 */
export function switchOn(key, view, ms, pending) {
  if (pending && key in pending) return pending[key];
  const v = view?.switches?.[key];
  return typeof v === 'boolean' ? v : !!ms?.[key];
}

/** 表单 → 要发给后端的这一段完整设置；不对回 {ok:false, reason}。 */
export function playValues(section, form, sv, features) {
  const values = {};
  for (const f of fieldsOf(section, features)) {
    const v = form?.[f.k];
    if (f.type === 'num') {
      const n = Number(String(v ?? '').trim());
      const [lo, hi] = sv?.ranges?.[f.k] || [-Infinity, Infinity];
      if (String(v ?? '').trim() === '' || !Number.isFinite(n) || n < lo - 1e-9 || n > hi + 1e-9) {
        return { ok: false, reason: tr`「${f.label}」要在 ${lo}–${hi} 之间` };
      }
      if (f.int && !Number.isInteger(n)) return { ok: false, reason: tr`「${f.label}」要是整数` };
      values[f.k] = f.int ? n : Math.round(n * 1000) / 1000;
    } else {
      values[f.k] = v;
    }
  }
  const sw = SWITCH_KEY[section];
  if (sw && sv?.values && sw in sv.values) values[sw] = sv.values[sw];
  return { ok: true, values };
}

/** 「恢复默认」要发的：开关照现在的，别的都回默认（后端把默认项删掉）。 */
export function resetValues(section, sv) {
  const sw = SWITCH_KEY[section];
  return sw && sv?.values && sv.values[sw] !== sv?.defaults?.[sw] ? { [sw]: sv.values[sw] } : {};
}

/** 这一段是不是跟默认不一样（「恢复默认」按钮亮不亮）。 */
export function differsFromDefault(section, sv) {
  const sw = SWITCH_KEY[section];
  return Object.keys(sv?.written || {}).some((k) => k !== sw);
}

const LIVE = tr('马上生效');
const RESTART = tr('重启鸭子后生效');
const BOOT = tr('下次开机生效');

function Badge({ live, boot }) {
  return html`<span class=${'pl-badge' + (live ? '' : ' warn')}>${live ? LIVE : boot ? BOOT : RESTART}</span>`;
}

function Settings({ section, sv, busy, onSave, disabled, why, features }) {
  const [form, setForm] = useState(() => playForm(section, sv, features));
  const [touched, setTouched] = useState(false);
  const stamp = JSON.stringify([sv?.values || {}, fieldsOf(section, features).map((f) => f.k)]);
  const last = useRef(stamp);
  useEffect(() => { if (stamp !== last.current && !touched) setForm(playForm(section, sv, features)); last.current = stamp; }, [stamp]);
  if (sv?.customized) {
    return html`<p class="pl-bad" data-customized=${section}>${sv.customized}</p>
      <p class="pl-dim">只锁这里的设置：上面的开关照常能用。</p>`;
  }
  const parsed = playValues(section, form, sv, features);
  const set = (k, v) => { setTouched(true); setForm({ ...form, [k]: v }); };
  return html`<div class="pl-fields">
    ${fieldsOf(section, features).map((f) => f.type === 'choice'
      ? html`<div class="pl-field"><span>${f.label}</span><div class="pl-seg" role="radiogroup" aria-label=${f.label}>
          ${f.options.map(([v, label]) => html`<button type="button" role="radio" aria-checked=${form[f.k] === v ? 'true' : 'false'}
            class=${form[f.k] === v ? 'on' : ''} disabled=${busy || disabled} onClick=${() => set(f.k, v)}>${label}</button>`)}
        </div></div>`
      : html`<label class="pl-field"><span>${f.label}</span>
          <input type="number" step=${f.step} min=${sv?.ranges?.[f.k]?.[0]} max=${sv?.ranges?.[f.k]?.[1]} value=${form[f.k]}
            aria-label=${f.label} disabled=${busy || disabled} onInput=${(e) => set(f.k, e.target.value)} />
          <em>默认 ${sv?.defaults?.[f.k]}，范围 ${sv?.ranges?.[f.k]?.[0]}–${sv?.ranges?.[f.k]?.[1]}</em></label>`)}
    ${touched && !parsed.ok ? html`<p class="pl-bad">${tr(parsed.reason)}</p>` : null}
    ${disabled && why ? html`<p class="pl-dim">${tr(why)}</p>` : null}
    <div class="pl-row">
      <button class="pl-btn blue" type="button" disabled=${busy || disabled || !touched || !parsed.ok}
        onClick=${async () => { if (await onSave(section, parsed.values)) setTouched(false); }}>保存设置</button>
      <button class="pl-btn" type="button" disabled=${busy || !differsFromDefault(section, sv)}
        onClick=${async () => { if (await onSave(section, resetValues(section, sv), tr('已恢复默认'))) setTouched(false); }}>恢复默认</button>
    </div>
  </div>`;
}

function Card({ title, what, on, pending, onToggle, toggleLabel, busy, avail, why, children, extra, id }) {
  const state = pending ? (on ? tr('正在打开…') : tr('正在关闭…')) : (on ? tr('开着') : tr('关着'));
  return html`<article class="pl-card" data-card=${id || title}>
    <div class="pl-card-head">
      <div><h2>${title}<span class=${'pl-state' + (on ? ' on' : '') + (pending ? ' pending' : '')} data-state=${id || title}>${state}</span></h2><p>${what}</p></div>
      ${onToggle ? html`<button class=${'pl-switch' + (on ? ' on' : '')} type="button" role="switch" aria-checked=${on ? 'true' : 'false'}
        aria-busy=${pending ? 'true' : 'false'} aria-label=${toggleLabel || title} disabled=${busy || pending || (!avail && !on)}
        title=${!avail ? why : undefined} onClick=${onToggle}><span></span></button>` : null}
    </div>
    ${!avail && why ? html`<p class="pl-bad">${tr(why)}</p>` : null}
    ${extra || null}
    ${children}
  </article>`;
}

/** 摄像头页上的「画面亮度上限」：[camera_ae] 的两项，跟玩法页同一套保存 / 恢复默认。 */
export function CameraAeSettings({ api }) {
  const [view, setView] = useState(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null);
  const load = async () => {
    try { const r = await api('/api/play'); if (r.ok) setView(r.data); } catch (e) { /* 下次再读 */ }
  };
  useEffect(() => { load(); }, []);
  const sv = view?.sections?.camera_ae;
  const f = view?.features || {};
  if (!sv) return null;
  const save = async (section, values, ok) => {
    setBusy(true); setNote(null);
    try {
      const r = await api('/api/play', { section, values }, 30000);
      if (!r?.ok) throw new Error(r?.error || tr('没成功'));
      if (r.data) setView(r.data);
      setNote({ kind: 'ok', text: ok || tr('已保存，马上生效') });
      return true;
    } catch (e) { setNote({ kind: 'bad', text: e.message }); return false; } finally { setBusy(false); }
  };
  return html`<div class="board sensor-board camera-ae" data-camera-ae>
    <h3>画面亮度上限 <${Badge} live=${true} /></h3>
    <p class="pl-dim">屋里暗、画面发灰时，摄像头会把快门开长、增益加大，最多到这里。快门默认 1700 行（原来 1200，
      仍是每秒 30 帧）；数字增益默认 16 倍。追激光时画面太暗可以把快门开到 1760。</p>
    ${note ? html`<div class=${'pl-note ' + note.kind} role=${note.kind === 'bad' ? 'alert' : 'status'}>${tr(note.text)}</div>` : null}
    <${Settings} section="camera_ae" sv=${sv} busy=${busy} onSave=${save} disabled=${!f.camera_ae} features=${f}
      why=${tr('现在的配套驱动不支持：在「设置 → 配套驱动」装新版（control.69）后才能改')} />
  </div>`;
}

const DRIVER_WHY = tr('现在的配套驱动不支持：在「设置 → 配套驱动」装新版（control.69）');
const SETTLE_MS = 5000;     // 点了开关以后最多等这么久看到新状态
const FAST_MS = 300;        // 等的时候多久回读一次

export function PlayPage({ api, link, pd }) {
  const [view, setView] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null);
  const [pending, setPending] = useState({});     // 点了、还没回读到的开关：{key: 目标}
  const mounted = useRef(true);
  const load = async () => {
    try {
      const r = await api('/api/play');
      if (!r.ok) throw new Error(r.error || tr('读不到玩法设置'));
      if (mounted.current) { setView(r.data); setError(''); }
      return r.data;
    } catch (e) { if (mounted.current) setError(e.message || tr('连接失败，刷新再试')); return null; }
  };
  useEffect(() => {
    mounted.current = true; load();
    const t = setInterval(() => { if (document.visibilityState !== 'hidden') load(); }, 1000);
    return () => { mounted.current = false; clearInterval(t); };
  }, []);

  // 点了开关：回读到主程序真的变成 target（或者等满 SETTLE_MS）才放下「正在…」
  const settle = async (key, target) => {
    const until = performance.now() + SETTLE_MS;
    while (mounted.current && performance.now() < until) {
      const data = await load();
      if (data?.switches?.[key] === target) break;
      await new Promise((r) => setTimeout(r, FAST_MS));
    }
    if (mounted.current) setPending((p) => { const n = { ...p }; delete n[key]; return n; });
  };

  const run = async (fn, ok, expect) => {
    if (busy) return false;
    setBusy(true); setNote(null);
    if (expect) setPending((p) => ({ ...p, [expect.key]: expect.on }));
    let done = false;
    try {
      const r = await fn();
      if (!r?.ok) throw new Error(r?.reason || r?.error || tr('没成功'));
      if (r.data?.sections && mounted.current) setView(r.data);
      if (mounted.current) setNote({ kind: 'ok', text: ok });
      done = true;
      return true;
    } catch (e) {
      if (mounted.current) setNote({ kind: 'bad', text: e.message });
      return false;
    } finally {
      if (mounted.current) {
        setBusy(false);
        if (expect && done) settle(expect.key, expect.on);
        else { if (expect) setPending((p) => { const n = { ...p }; delete n[expect.key]; return n; }); load(); }
      }
    }
  };
  const padOp = (args, ok, key) => run(() => link.cmd('pad.op', args, 20000), ok, key ? { key, on: args.on } : null);
  const save = (section, values, ok) => run(() => api('/api/play', { section, values }, 30000),
    ok || ((view?.sections?.[section]?.live ?? true) ? tr('已保存，马上生效') : tr('已保存，重启鸭子后生效')));

  const f = view?.features || {};
  const ms = pd?.motion?.mode_states || {};
  const on = (key) => switchOn(key, view, ms, pending);
  const live = (name) => !!view?.sections?.[name]?.live;
  const block = pd?.motion?.block || null;
  const s = view?.sections || {};
  const ch = pd?.motion?.chorale_info;
  // 东张西望：control.66 起不写就是关；更早的 0.23.2 配套驱动上不写就是开（官方默认），只有写了 false 才关
  const idleOn = 'idle' in pending ? pending.idle : (f.quiet_defaults ? !!s.idle?.values?.enabled : s.idle?.written?.enabled !== false);
  const after = (name, what) => (live(name) ? tr`${what}，马上生效` : tr`${what}，重启鸭子后生效`);

  return html`<section class="pl-page" aria-label="玩法" aria-busy=${busy}>
    <header class="pl-head"><h1>玩法</h1>
      <p>鸭子会玩的几样都在这里：打开、关掉，调几个主要的设置。设置只写跟默认不一样的项，「恢复默认」会把写进主程序配置的那一段删掉。
        要恢复旧配套驱动前，先把这里都恢复默认、关掉。</p>
      ${view?.build ? html`<p class="pl-dim">配套驱动：${view.build}</p>` : null}
    </header>
    ${error ? html`<div class="pl-note bad" role="alert">${tr(error)}</div>` : null}
    ${view?.config_error ? html`<div class="pl-note bad" role="alert">${tr(view.config_error)}</div>` : null}
    ${note ? html`<div class=${'pl-note ' + note.kind} role=${note.kind === 'bad' ? 'alert' : 'status'}>${tr(note.text)}</div>` : null}
    ${block ? html`<div class="pl-note warn" role="status">现在开不了新的玩法：${block}</div>` : null}

    <div class="pl-grid">
      <${Card} id="laser" title="追激光" what=${(f.laser_color ? tr('拿激光笔（红色或绿色，在下面「激光颜色」里选）在地上点') : tr('拿红色激光笔在地上点'))
          + tr('，鸭子转头看、走过去。要先在摄像头页把视频来源设成「摄像头」。重启鸭子后是关的。')}
        on=${on('laser_track')} pending=${'laser_track' in pending} avail=${!!f.laser_track} why=${DRIVER_WHY}
        busy=${busy || (!on('laser_track') && !!block)}
        onToggle=${() => padOp({ op: 'laser_track', on: !on('laser_track') }, on('laser_track') ? tr('追激光已关') : tr('追激光已开'), 'laser_track')}>
        <h3>设置 <${Badge} live=${true} /></h3>
        ${s.laser ? html`<${Settings} section="laser" sv=${s.laser} busy=${busy} onSave=${save} disabled=${!f.laser_track} why=${DRIVER_WHY} features=${f} />` : null}
      </${Card}>

      <${Card} id="follow" title="跟随" what="摄像头看到人或别的鸭子，头跟着转，在走路时走过去。开着时重启鸭子也保持开着。"
        on=${on('follow')} pending=${'follow' in pending} avail=${!!f.follow} why=${DRIVER_WHY} busy=${busy || (!on('follow') && !!block)}
        onToggle=${() => padOp({ op: 'follow', on: !on('follow') }, on('follow') ? tr('跟随已关') : tr('跟随已开，主程序 1 秒内生效'), 'follow')}
        extra=${on('follow') && pd?.motion?.follow_info?.camera ? html`<p class="pl-dim">摄像头：${pd.motion.follow_info.camera}</p>` : null}>
        <h3>设置 <${Badge} live=${true} /></h3>
        ${s.follow ? html`<${Settings} section="follow" sv=${s.follow} busy=${busy} onSave=${save} disabled=${!f.follow} why=${DRIVER_WHY} features=${f} />` : null}
      </${Card}>

      <${Card} id="autonomous" title="自主" what="没人操控时鸭子自己活动；手柄一碰就由手柄接管。先按 Start 站好再打开。没接 ToF 时只会原地张望、转身，不会往前走。重启鸭子后是关的。"
        on=${on('autonomous')} pending=${'autonomous' in pending} avail=${!!f.autonomous} why=${DRIVER_WHY}
        busy=${busy || (!on('autonomous') && !!block)}
        onToggle=${() => padOp({ op: 'autonomous', on: !on('autonomous') }, on('autonomous') ? tr('自主已关') : tr('自主已开'), 'autonomous')}>
        <h3>设置 <${Badge} live=${true} /></h3>
        ${s.autonomous ? html`<${Settings} section="autonomous" sv=${s.autonomous} busy=${busy} onSave=${save} disabled=${!f.autonomous} why=${DRIVER_WHY} features=${f} />` : null}
      </${Card}>

      <${Card} id="chorale" title="合唱" what=${tr('几只鸭子放在一起（蓝牙够得着），点开始后找到彼此就一起唱，各唱一个声部。每只都要打开「允许合唱」')
          + (live('chorale') ? '。' : tr('并重启。'))}
        on=${on('chorale')} pending=${'chorale' in pending} avail=${!!f.chorale && on('chorale_accept')} busy=${busy || (!on('chorale') && !!block)}
        why=${!f.chorale ? DRIVER_WHY : (live('chorale') ? tr('先打开下面的「允许合唱」') : tr('先打开下面的「允许合唱」并重启鸭子'))} toggleLabel="合唱开始 / 停止"
        onToggle=${() => padOp({ op: 'chorale', on: !on('chorale') }, on('chorale') ? tr('合唱已停') : tr('在找附近的鸭子，找到就一起唱'), 'chorale')}
        extra=${on('chorale') && ch ? html`<p class="pl-dim">${ch.part ? tr`在唱${({ bass: tr('低音'), tenor: tr('男高音'), alto: tr('女低音'), soprano: tr('女高音') })[ch.part] || ch.part}部` : tr('在找附近的鸭子')}${ch.voices ? tr`，共 ${ch.voices} 只` : ''}</p>` : null}>
        <div class="pl-sub">
          <div><strong>允许合唱</strong> <${Badge} live=${live('chorale')} /><p>关着时这只鸭子听不见别的鸭子的合唱邀请，也不发。</p></div>
          <button class=${'pl-switch' + (on('chorale_accept') ? ' on' : '')} type="button" role="switch" aria-checked=${on('chorale_accept') ? 'true' : 'false'}
            aria-busy=${'chorale_accept' in pending ? 'true' : 'false'} aria-label="允许合唱"
            disabled=${busy || 'chorale_accept' in pending || (!f.chorale && !on('chorale_accept'))}
            onClick=${() => padOp({ op: 'chorale_accept', on: !on('chorale_accept') },
              after('chorale', on('chorale_accept') ? tr('允许合唱已关') : tr('允许合唱已开')), 'chorale_accept')}><span></span></button>
        </div>
      </${Card}>
    </div>

    <section class="pl-habits" aria-label="小习惯">
      <h2>小习惯（默认关）</h2>
      <p>官方 0.23.2 配套驱动自带的、鸭子没人叫它也会自己做的事。这一版里默认都关着，想要哪个再打开。</p>
      <${Card} id="idle" title="东张西望" what="站着不动 2 秒后，头自己左右看、歪头、脖子前后探、嘴一张一合，身体轻轻起伏「呼吸」，久了还会打哈欠。有人操控就停。"
        on=${idleOn} pending=${'idle' in pending} avail=${!!f.quiet_defaults} busy=${busy || !f.quiet_defaults}
        why=${tr('现在的配套驱动（') + (view?.build || tr('不知道')) + tr('）上东张西望一直开着、关不掉：在「设置 → 配套驱动」装新版（control.69）后默认关')}
        onToggle=${() => run(() => api('/api/play', { section: 'idle', values: { ...(s.idle?.written || {}), enabled: !idleOn } }, 30000),
          after('idle', idleOn ? tr('东张西望已关') : tr('东张西望已开')), { key: 'idle', on: !idleOn })}>
        <h3>设置 <${Badge} live=${live('idle')} /></h3>
        ${s.idle ? html`<${Settings} section="idle" sv=${s.idle} busy=${busy} onSave=${save} disabled=${!f.quiet_defaults} why=${DRIVER_WHY} features=${f} />` : null}
      </${Card}>
      <${Card} id="greet" title="开机打招呼" what="主程序起来时叫一声，听到就知道它起来了。卡上原来的 control.48 也有，所以这一项默认开着；嫌吵可以关。它本来就是开机那一下的事：下次开机生效。"
        on=${s.audio?.values?.greet !== false} avail=${true} busy=${busy}
        onToggle=${() => save('audio', { greet: s.audio?.values?.greet === false }, s.audio?.values?.greet === false ? tr('开机打招呼已开，下次开机生效') : tr('开机打招呼已关，下次开机生效'))}>
        ${s.audio?.customized ? html`<p class="pl-bad">${s.audio.customized}</p>` : null}
      </${Card}>
      <ul class="pl-facts">
        <li><strong>开机音量</strong>：0.23.2 每次开机把喇叭音量调到 100%；control.66 起不再动音量，保持板子自己的设置（在别处设过音量的照用那个）。没有开关。</li>
        <li><strong>坐着开机先站起来</strong>：鸭子坐着时按 Start（或在 Studio 接管），会先用起立模型站起来再走。卡上原来的 control.48 也这样，是按了 Start 才做，不算自己动。</li>
        <li><strong>被抱起来就暂停</strong>：0.23.2 默认开，但这张卡上没有识别模型，本来就不起作用；control.66 起默认关。</li>
        <li><strong>被摸会咕咕叫</strong>：0.23.2 和卡上原来的 control.48 都默认关，也没有模型。</li>
      </ul>
    </section>
  </section>`;
}
