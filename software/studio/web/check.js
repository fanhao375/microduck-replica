import { t as tr } from './i18n/core.js';
// 走路体检（调校要能量化：调完好没好要有数可比）。
// 点哪个动作就录哪个：先点动作，再推摇杆，做完点「结束」。后端（studio/walkcheck.py）按主程序每拍给的状态录
// （约 50 帧/秒），录完算好数送过来；这里只管显示、填落点、对比。
import { html, useState, useEffect, useRef } from './i18n/ui.js';

const POSTURE = { walking: tr('模型接管，在走'), policy: tr('模型接管，站着'), holding: tr('保持站姿（没开模型）'), homing: tr('正在回站姿') };
const when = (t) => { const d = new Date(t * 1000); const p = (n) => String(n).padStart(2, '0'); return `${d.getMonth() + 1}-${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; };
const has = (v) => typeof v === 'number' && Number.isFinite(v);
const lean = (v, pos, neg) => (!has(v) ? '—' : Math.abs(v) < 0.05 ? tr('正') : `${v > 0 ? pos : neg} ${Math.abs(v).toFixed(1)}°`);
const signed = (v, unit = '°', nd = 1) => (!has(v) ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(nd)}${unit}`);
const pct = (v) => (!has(v) ? '—' : `${v.toFixed(0)}%`);
const ms = (v) => (!has(v) ? '—' : `${v.toFixed(0)} ms`);
const turnText = (v) => (!has(v) ? '—' : Math.abs(v) < 0.5 ? tr('基本没转') : `${v > 0 ? tr('往左') : tr('往右')} ${Math.abs(v).toFixed(1)}°`);
const byKind = (kind, v, diff = false) => (kind === 'pct' ? (diff ? signed(v, tr(' 个点'), 0) : pct(v)) : kind === 'cm' ? signed(v, ' cm', 1) : signed(v));
function saveJson(name, doc) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(doc)], { type: 'application/json' }));
  const a = document.createElement('a');
  a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
// 对背板基准（平躺 / 立着贴竖直面）：要怎么修正 IMU 才对得上，跟 IMU 页微调按钮同一套说法
const AXIS = { back: [tr('往后靠'), tr('往前靠'), tr('前后')], right: [tr('往右靠'), tr('往左靠'), tr('左右')] };
const fixOne = (k, v) => (!has(v) ? '—' : k === 'yaw' ? tr`转向 ${signed(v)}` : Math.abs(v) < 0.05 ? tr`${AXIS[k][2]}不用动` : `${v > 0 ? AXIS[k][0] : AXIS[k][1]} ${Math.abs(v).toFixed(1)}°`);
const refKeys = (kind) => (kind === 'lie' ? ['back', 'yaw'] : ['back', 'right']);
const fixText = (o, kind) => refKeys(kind).map((k) => fixOne(k, o?.[k])).join('、');
const REF_DONE_DEG = 0.3;      // 平均下来小于这个就算对上了（桌面自己就有这么斜）
function summaryText(s) {
  if (!s) return tr('没算出来');
  if (s.ref) return s.ref.ok ? tr`对背板：${fixText(s.ref, s.ref.kind)}` : tr('这一段不能用');
  return [tr`前后 ${lean(s.pitch, tr('前倾'), tr('后仰'))}`, tr`左右 ${lean(s.roll, tr('左倾'), tr('右倾'))}`, tr`转向 ${turnText(s.yaw)}`].join(' · ');
}

function Compare({ title, tip, cmp, other }) {
  if (!cmp || !cmp.rows?.length) return null;
  return html`<div class="check-cmp">
    <h4 class="tune-h">${title} <span class="sv-small">${tr(cmp.rec.label)} ${when(cmp.rec.at)}${cmp.rec.note ? ` · ${cmp.rec.note}` : ''}</span></h4>
    <p class="sv-small">${tip}</p>
    <table class="check-table num"><thead><tr><th></th><th>这一次</th><th>${other}</th><th>差</th></tr></thead>
      <tbody>${cmp.rows.map((r) => html`<tr><td>${tr(r.label)}</td><td>${byKind(r.kind, r.a)}</td><td>${byKind(r.kind, r.b)}</td>
        <td class=${has(r.d) && Math.abs(r.d) >= (r.kind === 'pct' ? 8 : r.kind === 'cm' ? 5 : 1.5) ? 'check-hot' : ''}>${byKind(r.kind, r.d, true)}</td></tr>`)}</tbody></table>
  </div>`;
}

function RefBlock({ data }) {
  const ref = data.report.ref, kind = ref.kind, pp = data.ref_pair, pair = pp?.pair;
  const lie = kind === 'lie';
  const base = lie ? tr('桌面') : tr('桌面和盒子');
  const small = pair && refKeys(kind).every((k) => Math.abs(pair.avg[k]) < REF_DONE_DEG);
  return html`<div class="check-ref">
    <h4 class="tune-h">对背板基准 <span class="sv-small">背板是实物：这个数不靠腿、不靠模型，每次放下去都该一样</span></h4>
    ${ref.ok ? html`<p>这一次：要 <b class="num">${fixText(ref, kind)}</b> 才对得上背板 <span class="sv-small">读数晃动 ${ref.spread.toFixed(2)}°</span></p>`
      : html`<p class="sv-warn">${tr(ref.why)}</p>`}
    ${pp ? html`<p>上一次（${when(pp.rec.at)}）：${pp.rec.summary?.ref?.ok ? html`<span class="num">${fixText(pp.rec.summary.ref, kind)}</span>` : tr('那一段不能用')}</p>` : null}
    ${pair ? html`<p class="check-ref-avg">两次平均，是 IMU 自己的偏差：<b class="num">${fixText(pair.avg, kind)}</b><br />
        <span class="sv-small">两次差的一半 ${refKeys(kind).map((k) => `${pair.half[k].toFixed(2)}°`).join('、')}，是${base}不平加上两次放得不一样</span></p>
      ${small ? html`<p class="sv-small check-ref-done">已经对上了：剩下的比${base}的不平还小，不用改。</p>`
        : html`<p class="sv-small check-ref-note">这是 IMU 自己装歪的度数，只当参考：要改 IMU 方向去 IMU 页。</p>`}`
      : html`<p class="sv-small check-ref-next">${lie ? tr('再放一次：鸭子在桌上原地转 180°（头朝反方向），还是背朝下、背板贴平，再录一段。') : tr('再放一次：鸭子连盒子一起在桌上转 180°，背板还是贴着那个竖直面，再录一段。')}两次一平均，${base}不平的那部分就抵消了。</p>`}
  </div>`;
}

// 步态拆解（后端 walk_gait.py）：每只脚撑地多久、蹬多远，撑地时身体往哪边倾。旧记录没有这一块就不显示。
// 后端还算了抬脚、机身高、撑地占比这些，存在报告里，页面不显示
const mm = (v) => (!has(v) ? '—' : `${Math.abs(v).toFixed(0)} mm`);
const rollText = (v) => (!has(v) ? '—' : Math.abs(v) < 0.05 ? tr('不倾') : `${v > 0 ? tr('往左') : tr('往右')} ${Math.abs(v).toFixed(1)}°`);
function GaitBlock({ g, action }) {
  if (!g) return null;
  const L = g.left, R = g.right;
  const push = action === 'left' || action === 'right' ? [tr('横着蹬'), 'side_mm'] : [action === 'back' ? tr('往前蹬') : tr('往后蹬'), 'push_mm'];
  const row = (label, f, tip) => html`<tr><td>${label}${tip ? html` <span class="sv-small">${tip}</span>` : null}</td><td>${f(L)}</td><td>${f(R)}</td></tr>`;
  return html`<div class="check-gait">
    <h4 class="tune-h">两只脚各走得怎么样 <span class="sv-small">按「哪只脚撑地」拆成一步一步，取中间数</span></h4>
    ${g.verdict?.length ? html`<ul class="check-verdict">${g.verdict.map((v) => html`<li>${tr(v)}</li>`)}</ul>` : null}
    <table class="check-table num"><thead><tr><th></th><th>左脚</th><th>右脚</th></tr></thead><tbody>
      ${row(tr('步数'), (s) => s.steps)}
      ${row(tr('每步撑地'), (s) => ms(s.stance_ms))}
      ${row(push[0], (s) => mm(s[push[1]]), tr('撑地时脚相对身体挪了多远'))}
      ${row(tr('这只撑地时身体'), (s) => rollText(s.roll_deg))}
    </tbody></table>
    <p class="sv-small">按读到的关节角算的，不是量的。</p>
  </div>`;
}

function Report({ data, busy, act, onClose }) {
  const { meta, report: rep } = data;
  const [land, setLand] = useState({ fwd: meta.landing?.fwd_cm ?? '', left: meta.landing?.left_cm ?? '', note: meta.note || '' });
  useEffect(() => { setLand({ fwd: meta.landing?.fwd_cm ?? '', left: meta.landing?.left_cm ?? '', note: meta.note || '' }); }, [meta.id]);
  const num = (s) => (s === '' || s == null ? null : Number(s));
  const saveLand = () => act({ op: 'edit', id: meta.id, note: land.note, fwd_cm: num(land.fwd), left_cm: num(land.left) }, tr('保存'), meta.id);
  const head = html`<h3>${tr(meta.label)} <span class="sv-small">${when(meta.at)} · ${has(meta.seconds) ? meta.seconds.toFixed(1) : '—'} 秒 · ${meta.frames} 帧${meta.keep ? tr(' · 留着') : ''}</span>
    <span class="check-acts">
      <button class="btn-light" disabled=${busy} onClick=${() => act({ op: 'edit', id: meta.id, keep: !meta.keep }, meta.keep ? tr('取消留着') : tr('留着'), meta.id)}>${meta.keep ? tr('不留了') : tr('留着')}</button>
      <button class="btn-light check-export" disabled=${busy} onClick=${() => act({ op: 'export', id: meta.id }, tr('导出'), meta.id)}>导出原始数据</button>
      <button class="btn-light" disabled=${busy} onClick=${() => { if (window.confirm(tr('删掉这一段？'))) act({ op: 'delete', id: meta.id }, tr('删除')); }}>删除</button>
      <button class="btn-light" onClick=${onClose}>收起</button></span></h3>`;
  if (!rep?.ok) return html`<section class="board imu-card check-report">${head}<p class="sv-warn">${tr(rep?.why) || tr('这一段没算出来')}</p></section>`;
  const b = rep.body, k = meta.knobs || {}, off = k.imu?.offsets;
  const stateLine = html`<div><span>当时的状态</span><b class="num">${has(meta.volts?.[0]) ? `${meta.volts[0].toFixed(2)} V` : tr('电压 —')}${has(meta.volts?.[1]) ? ` → ${meta.volts[1].toFixed(2)} V` : ''}</b>
    <span class="sv-small">${off ? tr`IMU 相对标定：${Math.abs(off.back) < 0.05 ? tr('前后没动') : `${off.back > 0 ? tr('往后') : tr('往前')} ${Math.abs(off.back).toFixed(1)}°`}，${Math.abs(off.right) < 0.05 ? tr('左右没动') : `${off.right > 0 ? tr('往右') : tr('往左')} ${Math.abs(off.right).toFixed(1)}°`}，转向 ${signed(off.yaw)}` : ''}${has(k.action_scale) ? tr`${off ? ' · ' : ''}动作缩放 ${k.action_scale.toFixed(2)}` : ''}</span></div>`;
  if (rep.ref) {
    return html`<section class="board imu-card check-report" data-id=${meta.id}>${head}
      ${rep.notes?.length ? html`<p class="sv-warn">${rep.notes.map((n) => tr(n)).join('；')}</p>` : null}
      <${RefBlock} data=${data} />
      <div class="tune-live check-top">${stateLine}</div>
    </section>`;
  }
  const range = (x) => (x ? tr`（${signed(x.lo)} 到 ${signed(x.hi)}${has(x.before) ? tr`；动之前 ${signed(x.before)}` : ''}）` : '');
  const cmd = rep.cmd?.mean;
  return html`<section class="board imu-card check-report" data-id=${meta.id}>${head}
    ${rep.notes?.length ? html`<p class="sv-warn">${rep.notes.map((n) => tr(n)).join('；')}</p>` : null}
    <div class="tune-live check-top">
      <div><span>身体前后</span><b class="num">${lean(b.pitch?.mean, tr('往前倾'), tr('往后仰'))}</b><span class="sv-small">${range(b.pitch)}</span></div>
      <div><span>身体左右</span><b class="num">${lean(b.roll?.mean, tr('往左倾'), tr('往右倾'))}</b><span class="sv-small">${range(b.roll)}</span></div>
      <div><span>转了多少</span><b class="num">${turnText(b.yaw?.deg)}</b><span class="sv-small">${b.yaw ? tr`指令要它转 ${signed(b.yaw.cmd_deg)}${b.yaw.src === 'gyro' ? tr('；这一版主程序没给朝向，是拿角速度积的，会偏小') : ''}` : ''}</span></div>
      <div><span>摇杆指令</span><b class="num">${cmd ? tr`前后 ${signed(cmd[0], '', 2)} · 左右 ${signed(cmd[1], '', 2)} m/s · 转 ${signed(cmd[2], '', 2)} rad/s` : '—'}</b><span class="sv-small">算的是 ${rep.window.seconds.toFixed(1)} 秒（${rep.window.moving ? tr('推摇杆的那一段') : tr('整段')}）· ${rep.quality.hz ?? '—'} 帧/秒</span></div>
      ${meta.drive ? html`<div class="check-src"><span>指令来自</span><b>${meta.drive.src === 'fixed' ? tr`页面固定指令（满杆的 ${meta.drive.pct.toFixed(0)}%，保持 ${meta.drive.hold_s} 秒）` : tr('手柄（或遥控页的摇杆）')}</b>
        <span class="sv-small">${meta.drive.src === 'fixed' ? (meta.drive.aborted ? tr`中途停了：${meta.drive.aborted}` : tr('走完了')) : tr('人推的：每次推得不一样')}</span></div>` : null}
      ${rep.stick ? html`<div class="check-stick"><span>摇杆直不直</span><b class=${rep.stick.ok ? 'check-ok' : 'check-bad'}>${tr(rep.stick.text)}</b><span class="sv-small">${rep.stick.ok ? tr('别的方向都在一成以内') : tr('带了别的方向的段，跟直的段比不出东西：重录一段，或者用上面的「按固定指令走」')}</span></div>` : null}
      ${stateLine}
      ${meta.misses ? html`<div class="check-miss"><span>舵机漏读</span><b class=${!meta.misses.ok ? '' : Object.values(meta.misses.per || {}).some((n) => n > 0) ? 'check-bad' : 'check-ok'}>${tr(meta.misses.text.replace(/^这一段漏读：/, ''))}</b><span class="sv-small">${meta.misses.ok ? tr('主程序这一段里每颗舵机没读到的次数（录之前、录完各问一次相减）') : ''}</span></div>` : null}
      ${rep.odom ? html`<div><span>主程序估的位移</span><b class="num">往前 ${signed(rep.odom.fwd_cm, ' cm')} · 往左 ${signed(rep.odom.left_cm, ' cm')}</b><span class="sv-small">主程序自己算的，没跟尺子核对过，先当参考</span></div>` : null}
    </div>
    <div class="tune-axis check-land">
      <span class="sv-small">量的落点</span>
      <label>往前 <input class="sv-num" type="number" step="0.5" value=${land.fwd} onInput=${(e) => setLand({ ...land, fwd: e.target.value })} /> cm</label>
      <label>往左 <input class="sv-num" type="number" step="0.5" value=${land.left} onInput=${(e) => setLand({ ...land, left: e.target.value })} /> cm</label>
      <label class="check-note">备注 <input type="text" maxlength="80" value=${land.note} onInput=${(e) => setLand({ ...land, note: e.target.value })} placeholder="比如：平躺校完第一次" /></label>
      <button class="btn-light check-save" disabled=${busy} onClick=${saveLand}>保存</button>
      <span class="sv-small">往后、往右填负数。起点贴个十字，走完量鸭子离十字多远</span>
    </div>
    <${GaitBlock} g=${rep.gait} action=${meta.action} />
    <h4 class="tune-h">先查哪 <span class="sv-small">按「比另一边差多少」排的，只是提示，不是结论</span></h4>
    ${rep.suspects?.length ? html`<ol class="check-sus">${rep.suspects.map((s) => html`<li><b>${tr(s.label)}${s.id ? ` ${s.id}` : ''}</b> <span>${s.why.map((w) => tr(w)).join('；')}</span></li>`)}</ol>`
      : html`<p class="sv-small">左右没看出明显差别。</p>`}
    <h4 class="tune-h">左右对比 <span class="sv-small">做到 = 实际摆幅占目标摆幅的百分之几；偏 = 平均离目标几度；慢 = 比目标晚多久</span></h4>
    <table class="check-table num"><thead><tr><th></th><th colspan="3">左</th><th colspan="3">右</th><th title="左右关节读数符号相反，镜像以后相加应该是 0">不对称</th></tr>
      <tr><th></th><th>做到</th><th>偏</th><th>慢</th><th>做到</th><th>偏</th><th>慢</th><th>实际 / 目标</th></tr></thead>
      <tbody>${rep.pairs.map((p) => html`<tr><td>${tr(p.label)} <span class="sv-small">${p.left.id} / ${p.right.id}</span></td>
        <td class=${has(p.left.ratio) && has(p.right.ratio) && p.right.ratio - p.left.ratio >= 8 ? 'check-hot' : ''}>${pct(p.left.ratio)}</td><td>${signed(p.left.err)}</td><td>${ms(p.left.lag_ms)}</td>
        <td class=${has(p.left.ratio) && has(p.right.ratio) && p.left.ratio - p.right.ratio >= 8 ? 'check-hot' : ''}>${pct(p.right.ratio)}</td><td>${signed(p.right.err)}</td><td>${ms(p.right.lag_ms)}</td>
        <td>${signed(p.asym)} / ${signed(p.target_asym)}</td></tr>`)}</tbody></table>
    <details class="check-all"><summary>15 颗全部</summary>
      <table class="check-table num"><thead><tr><th></th><th>离官方站姿</th><th>目标摆幅</th><th>实际摆幅</th><th>做到</th><th>偏</th><th>慢</th></tr></thead>
        <tbody>${rep.joints.map((j) => html`<tr><td>${tr(j.label)} <span class="sv-small">${j.id}</span></td><td>${signed(j.from_stand)}</td><td>${has(j.target_swing) ? `${j.target_swing.toFixed(1)}°` : '—'}</td>
          <td>${has(j.swing) ? `${j.swing.toFixed(1)}°` : '—'}</td><td>${pct(j.ratio)}</td><td>${signed(j.err)}</td><td>${ms(j.lag_ms)}</td></tr>`)}</tbody></table></details>
    <${Compare} title="跟上一次同一个动作比" tip="调了一样东西以后重录同一段，看这里哪些数变了。" cmp=${data.prev} other="上一次" />
    <${Compare} title="跟反方向的动作比" tip="那一次的数已经左右对调过：两边要是对称，「差」应该接近 0。" cmp=${data.mirror} other="反方向那次" />
  </section>`;
}

// 按固定指令走（用户 11-28：手柄推不直，录出来的段不能互相比）。后端走遥控页虚拟摇杆同一条路（pad.op 的 move），
// 自己开始录、升速、保持、减速、结束。页面每 0.25 秒说一次「还在看」，后端 1 秒没听到就归零；离开这一页、页面转后台都叫停
const HB_MS = 250;
const PHASE = { lead: tr('准备'), up: tr('加速'), hold: tr('保持'), down: tr('减速'), tail: tr('停下以后再录一会儿') };
function FixedDrive({ view, st, busy, off, onStart }) {
  const dv = view?.drive;
  const acts = (view?.actions || []).filter((a) => dv?.actions?.includes(a.key));
  const [f, setF] = useState({ action: 'forward', pct: dv?.pct?.[2] ?? 70, secs: dv?.hold?.[2] ?? 4 });
  if (!dv) return null;
  const standing = st?.posture === 'policy';
  const why = off ? tr('等鸭子连上') : !dv.ok ? dv.why : !standing ? tr`要模型接管、鸭子站着不动才能点（现在：${POSTURE[st?.posture] || st?.posture || tr('读不到')}）` : null;
  const num = (v) => Number(v);
  const okNum = num(f.pct) >= dv.pct[0] && num(f.pct) <= dv.pct[1] && num(f.secs) >= dv.hold[0] && num(f.secs) <= dv.hold[1];
  const label = acts.find((a) => a.key === f.action)?.label || f.action;
  const go = () => {
    const total = (num(f.secs) + 2 * dv.ramp_s).toFixed(1);
    if (!window.confirm(tr`鸭子会自己「${label}」${total} 秒（满杆的 ${num(f.pct)}%，前后各 ${dv.ramp_s} 秒加速、减速）。\n周围留出地方，手边准备好卸力（空格键）。开始？`)) return;
    onStart({ op: 'drive_start', action: f.action, pct: num(f.pct), seconds: num(f.secs) });
  };
  return html`<div class="check-fixed">
    <h4 class="tune-h">按固定指令走 <span class="sv-small">不用推摇杆：每次指令都一样，录出来的段才好比</span></h4>
    <div class="check-fixed-row">
      <label>动作 <select value=${f.action} onChange=${(e) => { const v = e.target.value; setF((o) => ({ ...o, action: v })); }}>${acts.map((a) => html`<option value=${a.key}>${tr(a.label)}</option>`)}</select></label>
      <label>速度 <input class="sv-num" type="number" min=${dv.pct[0]} max=${dv.pct[1]} step="5" value=${f.pct} onInput=${(e) => { const v = e.target.value; setF((o) => ({ ...o, pct: v })); }} /> % 满杆</label>
      <label>保持 <input class="sv-num" type="number" min=${dv.hold[0]} max=${dv.hold[1]} step="0.5" value=${f.secs} onInput=${(e) => { const v = e.target.value; setF((o) => ({ ...o, secs: v })); }} /> 秒</label>
      <button class="btn-dark check-fixed-go" disabled=${busy || !!why || !okNum} onClick=${go}>开始</button>
    </div>
    <p class="sv-small">${why || (!okNum ? tr`速度 ${dv.pct[0]}–${dv.pct[1]}%，保持 ${dv.hold[0]}–${dv.hold[1]} 秒` : tr`满杆是 ${dv.full.v} m/s、转向 ${dv.full.w} rad/s（跟手柄一样）。点开始以后自己录、自己停、自己出报告；随时能点「停」。`)}</p>
  </div>`;
}

export function CheckPage({ st, link, live }) {
  const [view, setView] = useState(null);
  const [rec, setRec] = useState(null);          // 正在录的：{label, seconds, frames}
  const [open, setOpen] = useState(null);        // 打开的那一段：get 的结果
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const off = live === false || link.status !== 'open';
  const recRef = useRef(false);
  const load = async () => { const r = await link.cmd('check.op', { op: 'view' }, 10000); if (r.ok) { setView(r.data); setRec(r.data.recording); recRef.current = !!r.data.recording; } return r; };
  const show = async (id) => { const r = await link.cmd('check.op', { op: 'get', id }, 20000); if (r.ok) setOpen(r.data); else setMsg({ ok: false, text: tr`打不开：${r.reason || tr('没说原因')}` }); };
  useEffect(() => { if (!off) load(); }, [off]);
  // 录的时候半秒问一次进度；到 60 秒它会自己结束，这里发现以后刷新列表、打开最新那段
  useEffect(() => {
    if (!rec) return undefined;
    const t = setInterval(async () => {
      const r = await link.cmd('check.op', { op: 'status' }, 5000);
      if (!r.ok) return;
      if (r.data.recording) setRec(r.data.recording);
      else if (recRef.current) { recRef.current = false; setRec(null); const v = await load(); const first = v.ok && v.data.records[0]; if (first) show(first.id); }
    }, 500);
    return () => clearInterval(t);
  }, [!!rec]);
  const act = async (args, what, reopen) => {
    setBusy(true); setMsg(null);
    try {
      const r = await link.cmd('check.op', args, 30000);
      if (!r.ok) { setMsg({ ok: false, text: tr`${what}没成：${r.reason || tr('没说原因')}` }); return r; }
      if (args.op === 'export' && r.data?.doc) { saveJson(r.data.name, r.data.doc); setMsg({ ok: true, text: tr`导出好了：浏览器下载了 ${r.data.name}` }); }
      if (args.op === 'delete') setOpen(null);
      await load();
      if (reopen) await show(reopen);
      return r;
    } finally { setBusy(false); }
  };
  const start = async (key) => {
    setBusy(true); setMsg(null);
    try {
      const r = await link.cmd('check.op', { op: 'start', action: key }, 10000);
      if (r.ok) { setRec(r.data.recording); recRef.current = true; } else setMsg({ ok: false, text: tr`没开始录：${r.reason || tr('没说原因')}` });
    } finally { setBusy(false); }
  };
  const driveStart = async (args) => {
    setBusy(true); setMsg(null);
    try {
      const r = await link.cmd('check.op', args, 15000);
      if (r.ok) { setRec(r.data.recording); recRef.current = true; } else setMsg({ ok: false, text: tr`没开始走：${r.reason || tr('没说原因')}` });
    } finally { setBusy(false); }
  };
  const halt = () => link.cmd('check.op', { op: 'drive_stop' }, 8000);
  // 按固定指令走着：每 0.25 秒说一次「还在看」；页面转后台、离开这一页都叫停（后端 1 秒没听到也会自己归零）
  const driving = !!rec?.drive;
  useEffect(() => {
    if (!driving) return undefined;
    const t = setInterval(() => link.cmd('check.op', { op: 'drive_hb' }, 2000), HB_MS);
    const vis = () => { if (document.visibilityState !== 'visible') halt(); };
    document.addEventListener('visibilitychange', vis);
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', vis); };
  }, [driving]);
  useEffect(() => () => { if (recRef.current) halt(); }, []);
  // 「按固定指令走」能不能点（实体手柄连上 / 关掉）：没在录的时候每 2 秒问一次
  useEffect(() => {
    if (rec || off) return undefined;
    const t = setInterval(async () => {
      const r = await link.cmd('check.op', { op: 'status' }, 5000);
      if (r.ok && r.data?.drive) setView((v) => (v ? { ...v, drive: r.data.drive } : v));
    }, 2000);
    return () => clearInterval(t);
  }, [!!rec, off]);
  const stop = async (discard) => {
    setBusy(true);
    try {
      recRef.current = false;
      const r = await link.cmd('check.op', { op: 'stop', discard }, 30000);
      setRec(null);
      if (!r.ok) setMsg({ ok: false, text: tr`结束没成：${r.reason || tr('没说原因')}` });
      else if (!r.data.saved) setMsg({ ok: !!discard, text: discard ? tr('这一段丢掉了') : tr`这一段没存：${r.data.why || tr('没说原因')}` });
      await load();
      if (r.ok && r.data.saved) await show(r.data.id);
    } finally { setBusy(false); }
  };
  const g = Array.isArray(st?.gravity) && st.gravity.length === 3 ? st.gravity : null;
  const pitch = g ? Math.atan2(g[0], -g[2]) * 180 / Math.PI : null, roll = g ? Math.atan2(g[1], -g[2]) * 180 / Math.PI : null;
  return html`<div class="check-page">
    <header class="sv-head"><h1>走路体检</h1>
      <span class="sv-metrics num"><span>现在 <b>${POSTURE[st?.posture] || st?.posture || '—'}</b></span>
        <span>前后 <b>${lean(pitch, tr('往前倾'), tr('往后仰'))}</b></span><span>左右 <b>${lean(roll, tr('往左倾'), tr('往右倾'))}</b></span></span></header>
    <div class="sv-sub">点哪个动作就录哪个：先点动作，再推摇杆做这个动作，做完点「结束」。录的是每颗舵机的目标和实际位置、身体倾斜、转向和摇杆指令，录完马上出数。调了一样东西以后重录同一段，数会跟上一次的并排比。</div>
    ${msg ? html`<div class=${'banner ' + (msg.ok ? 'warn' : 'bad')} role="status"><span>${tr(msg.text)}</span>
      <a href="#" onClick=${(e) => { e.preventDefault(); setMsg(null); }}>知道了</a></div>` : null}
    <section class="board imu-card check-rec">
      ${rec?.drive ? html`<h3>按固定指令走「${tr(rec.label)}」 <span class="check-live num">${PHASE[rec.drive.phase] || rec.drive.phase} · 还剩 ${rec.drive.left_s.toFixed(1)} 秒</span></h3>
        <div class="check-halt-row">
          <button class="check-halt" onClick=${() => { halt(); }}>停</button>
          <span class="num">满杆的 ${rec.drive.pct.toFixed(0)}% · 保持 ${rec.drive.hold_s} 秒 · 现在给的 前后 ${signed(rec.drive.cmd[0], '', 2)} · 左右 ${signed(rec.drive.cmd[1], '', 2)} m/s · 转 ${signed(rec.drive.cmd[2], '', 2)} rad/s</span>
          <span class="sv-small">点「停」马上归零，这一段照样存下来。别切走这一页：页面转到后台也会停。</span></div>`
      : rec ? html`<h3>正在录「${tr(rec.label)}」 <span class="check-live num">${(rec.seconds || 0).toFixed(1)} 秒 · ${rec.frames} 帧</span></h3>
        <div class="imu-actions">
          <button class="btn-dark check-stop" disabled=${busy} onClick=${() => stop(false)}>结束并保存</button>
          <button class="btn-light check-drop" disabled=${busy} onClick=${() => stop(true)}>丢掉这一段</button>
          <span class="sv-small">到 ${rec.max_s || 60} 秒会自己结束并保存</span></div>`
        : html`<h3>录一段</h3>
        <div class="check-actions"><span class="sv-small check-group">量 IMU</span>${(view?.actions || []).filter((a) => a.ref).map((a) => html`<button class="btn-light check-start" data-action=${a.key} disabled=${busy || off || !view} onClick=${() => start(a.key)}>${tr(a.label)}</button>`)}</div>
        <div class="check-actions"><span class="sv-small check-group">站和走</span>${(view?.actions || []).filter((a) => !a.ref).map((a) => html`<button class="btn-light check-start" data-action=${a.key} disabled=${busy || off || !view} onClick=${() => start(a.key)}>${tr(a.label)}</button>`)}</div>
        <p class="sv-small">顺序：先量 IMU（平躺放两次，第二次原地转 180°，每次录 3 秒），对上了就不再动它；再「站着不动」录 10 秒：不开模型时看的是腿的零位，模型接管时看的是它怎么纠偏；最后录走的动作，每段 5 秒左右，摇杆尽量一次推到位、别来回动。</p>
        <${FixedDrive} view=${view} st=${st} busy=${busy} off=${off} onStart=${driveStart} />`}
    </section>
    ${open ? html`<${Report} data=${open} busy=${busy || off} act=${act} onClose=${() => setOpen(null)} />` : null}
    <section class="board imu-card check-list">
      <h3>记录 <span class="sv-small">没点「留着」的最多留 ${view?.keep_n || 40} 段，超过删最旧的</span></h3>
      ${view?.records?.length ? html`<ul class="tune-list">${view.records.map((r) => html`<li class=${'tune-rec' + (open?.meta.id === r.id ? ' check-on' : '')} data-id=${r.id}>
        <span class="tune-rec-main"><b>${tr(r.label)}</b> <span class="sv-small">${when(r.at)} · ${has(r.seconds) ? r.seconds.toFixed(1) : '—'} 秒</span>
          ${r.keep ? html`<span class="tune-star" title="留着">★</span>` : null}
          <span class="num check-sum">${summaryText(r.summary)}</span>
          ${r.summary?.top ? html`<span class="sv-small">先查 ${r.summary.top}</span>` : null}
          ${r.landing ? html`<span class="sv-small">落点 往前 ${signed(r.landing.fwd_cm, ' cm')} 往左 ${signed(r.landing.left_cm, ' cm')}</span>` : null}
          ${r.note ? html`<span class="tune-note">${tr(r.note)}</span>` : null}</span>
        <span class="tune-rec-acts"><button class="btn-light check-open" disabled=${busy} onClick=${() => show(r.id)}>看</button></span></li>`)}</ul>`
        : html`<p class="sv-small">${view ? tr('还没有。先录一段「站着不动」试试。') : off ? tr('等鸭子连上。') : tr('读取中')}</p>`}
    </section>
  </div>`;
}
