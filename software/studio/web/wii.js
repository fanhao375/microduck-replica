import { t as tr } from './i18n/core.js';
import { html } from './i18n/ui.js';
import { KEY_CN } from './pad-keys-logic.js';

// The separate Linux adapter defines physical bindings. A custom evdev map supersedes them.
export function wiiVersion(live) {
  if (live?.mapping_custom || live?.mapping_unknown || (live?.state && live.state !== 'attached')) return 0;
  switch (live?.device?.name) {
    case 'Microduck Wii Remote': return 1;
    case 'Microduck Wii Remote v2': return 2;
    default: return 0;
  }
}

export function wiiStageHint(live, posture) {
  if (!wiiVersion(live)) return '';
  switch (posture) {
    case 'limp': return tr('扶稳鸭子，按住 B 再按 ＋ 站起，随后松开两个键。');
    case 'holding': return tr('站稳后按住 B 再按 ＋ 开始走路。松开两个键，再用十字键。');
    case 'policy': return tr('默认用 ↑↓ 前进后退，←→ 转弯。按住 B 再按 ＋ 回到站姿。');
    case 'walking': return tr('松开十字键停下。按住 B 再按 ＋ 回到站姿。');
    case 'sitting': return tr('扶稳鸭子，点遥控里的「站起来」。');
    default: return '';
  }
}

// Show the virtual inputs on the mirror and the current configured actions on the keys page.
const plain = [['A', 'south'], ['1', 'lb'], ['2', 'rb'], ['−', 'lt'], ['＋', 'rt']];
const shifted = [['B + A', 'west'], ['B + 1', 'north'], ['B + 2', 'east'], ['B + −', 'dd']];
const chords = [['↑', 'du'], ['←', 'dl'], ['→', 'dr'], ['1', 'l3']];

export function WiiLegend({ live, stop, callouts, hi }) {
  const v = wiiVersion(live);
  if (!v) return null;
  const b = live.buttons || {}, ax = live.axes || {};
  const key = (label, active, role) => html`<kbd class=${(active ? 'pd-on ' : '') + (hi?.includes(role) ? 'pd-hi' : '')}>${label}</kbd>`;
  const row = ([label, role]) => html`<dt>${key(label, b[role] || ax[role] > .3, role)}</dt>
    <dd>${tr(KEY_CN[role])}${callouts?.[role] ? ' · ' + tr(callouts[role].text) : ''}</dd>`;
  const stopKey = v === 1 ? '− / Home' : 'Home';
  const drive = Math.max(Math.abs(ax.ly || 0), Math.abs(ax.rx || 0));
  return html`<div class="pd-wii" role="group" aria-label=${live.device.name}>
    <dl>
      <dt>${stop ? html`<button type="button" class=${'pd-estop' + (b.select ? ' pd-on' : '')} ...${stop}>${stopKey}</button>`
        : key(stopKey, b.select, 'select')}</dt><dd>卸力（急停）</dd>
      <dt>${key('B + ＋', b.start, 'start')}</dt><dd>站起来 / 开始走</dd>
      <dt>${key('↑', ax.ly < -.05, 'ls')} ${key('↓', ax.ly > .05, 'ls')}</dt><dd>${v === 1 ? tr('走路') : tr('左摇杆上下')}</dd>
      <dt>${key('←', ax.rx < -.05, 'rs')} ${key('→', ax.rx > .05, 'rs')}</dt><dd>${v === 1 ? tr('转弯') : tr('右摇杆左右')}</dd>
      ${v === 2 && plain.map(row)}
    </dl>
    ${v === 2 && html`<p class="pd-small-p">
      ${drive > .05 && html`<b>${tr('摇杆偏移')} ${Math.round(drive * 100)}%</b> `}
      按住方向再点 ＋ 或 − 调整摇杆偏移（10%–100%）。松开方向后恢复 10%。
    </p>
    <dl>
      <dt>${key('B + ←→', Math.abs(ax.lx) > .05, 'ls')}</dt><dd>左摇杆左右</dd>
      <dt>${key('B + ↑↓', Math.abs(ax.ry) > .05, 'rs')}</dt><dd>右摇杆上下</dd>
      ${shifted.map(row)}
    </dl>
    <p class="pd-small-p">先按 B 和 −，在 0.3 秒内加第三键。每次用完松开所有按键。实际动作以按键设置为准。</p>
    <dl>
      ${chords.map(([label, role]) => row(['B + − + ' + label, role]))}
      <dt>${key('B + − + 2', false, 'select')}</dt><dd class="pd-danger">按住 2 秒关机。提前松开会急停。</dd>
    </dl>`}
  </div>`;
}
