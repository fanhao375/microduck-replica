import { t as tr } from './i18n/core.js';
import { html, useState, useEffect, useRef } from './i18n/ui.js';

const colors = [
  ['白', '#ffffff'], ['暖白', '#ffba77'], ['红', '#ff0000'], ['橙', '#ff6800'], ['黄', '#ffff00'],
  ['绿', '#00ff00'], ['青', '#00ffff'], ['蓝', '#0000ff'], ['紫', '#9c23ff'], ['粉', '#ff3299']
];
const effects = {
  solid: '常亮', breathe: '呼吸', heartbeat: '心跳', comet: '流星',
  blink: '闪烁', double: '双闪', fade: '双色渐变', alternate: '双色交替',
  rainbow: '彩虹流光', prism: '七彩轮换', aurora: '极光', neon: '霓虹',
  sunset: '日落', tide: '深海潮汐', firefly: '萤火虫', candle: '烛光'
};
const palettes = {
  aurora: ['#00ff9b', '#00baff', '#7714ff', '#15ffd5'],
  sunset: ['#ff4c25', '#ffb636', '#ff3175', '#6418a7'],
  tide: ['#0048ff', '#0091d1'],
  neon: ['#ff008c', '#7423ff', '#00eafa', '#ff30eb'],
  prism: ['#ff0000', '#ff6800', '#ffff00', '#00ff00', '#00ffff', '#003dff', '#b000ff'],
  rainbow: ['#ff0000', '#ffff00', '#00ff00', '#00ffff', '#0000ff', '#ff00ff'],
  candle: ['#ff7515', '#b0380c', '#ffa842'],
  firefly: ['#435306', '#d2ff1a', '#607a05']
};
const maxHz = { double: 1, heartbeat: 1, alternate: 1, prism: 0.3, neon: 0.5, tide: 0.5, sunset: 0.5, aurora: 0.5 };
const initial = { mode: 'solid', color: '#ffffff', end: '#007fff', level: 20, hz: 0.5 };
const storageKey = 'microduck.j6.favorites.v1';

function channels(hex) {
  return [1, 3, 5].map(offset => parseInt(hex.slice(offset, offset + 2), 16));
}

function isDual(mode) {
  return mode === 'fade' || mode === 'alternate';
}

function swatches({ mode, color, end }) {
  return palettes[mode] || (isDual(mode) ? [color, end] : [color]);
}

function gradient(palette) {
  return palette.length === 1 ? palette[0] : 'linear-gradient(105deg,' + palette.join(',') + ')';
}

function commandFor(settings) {
  const { mode, level, end, hz } = settings;
  const command = { action: mode, rgb: channels(swatches(settings)[0]), level };
  if (mode !== 'solid') command.hz = Math.min(hz, maxHz[mode] || 2);
  if (isDual(mode)) command.secondary = channels(end);
  return command;
}

function readFavorites() {
  try {
    const items = JSON.parse(localStorage.getItem(storageKey) || '[]');
    return items.filter(item => item && Object.keys(effects).includes(item.mode) &&
      [item.color, item.end].every(color => /^#[0-9a-f]{6}$/i.test(color)) &&
      Number.isInteger(item.level) && item.level > 0 && item.level <= 100 &&
      Number.isFinite(item.hz) && item.hz >= 0.1 && item.hz <= 2).slice(0, 5).map(({ mode, color, end, level, hz }) => ({ mode, color, end, level, hz }));
  } catch { return []; }
}

function sample(mode, palette, phase) {
  const angle = Math.PI * 2 * phase;
  const wave = (1 - Math.cos(angle)) / 2;
  const scale = (color, factor) => color.map(channel => Math.round(channel * factor));
  const blend = (start, end, factor) =>
    start.map((value, index) => Math.round(value * (1 - factor) + end[index] * factor));
  const first = palette[0];
  if (mode === 'solid') return first;
  if (mode === 'blink') return scale(first, phase < 0.5 ? 1 : 0);
  if (mode === 'breathe') return scale(first, 0.04 + 0.96 * wave ** 1.5);
  if (mode === 'double') return scale(first, phase < 0.14 || (phase >= 0.32 && phase < 0.46) ? 1 : 0);
  if (mode === 'heartbeat') {
    const beat = Math.exp(-(((phase - 0.16) / 0.075) ** 2));
    const echo = Math.exp(-(((phase - 0.5) / 0.095) ** 2));
    return scale(first, 0.04 + 0.96 * Math.max(beat, 0.6 * echo));
  }
  if (mode === 'comet') return scale(first, Math.min(phase / 0.06, 1) * Math.exp(-5 * Math.max(phase - 0.06, 0)));
  if (mode === 'fade') return blend(first, palette[1], wave);
  if (mode === 'alternate') return phase < 0.5 ? first : palette[1];
  if (mode === 'firefly') return scale([210, 255, 26], 0.02 + 0.98 * wave ** 4);
  if (mode === 'candle') {
    const heat = 0.72 + 0.15 * Math.sin(angle) + 0.08 * Math.sin(3 * angle) + 0.05 * Math.sin(7 * angle);
    return [Math.round(255 * heat), Math.round(117 * heat ** 2), Math.round(21 * heat ** 3)];
  }
  const position = phase * palette.length;
  const index = Math.floor(position);
  const fraction = position - index;
  let factor = fraction * fraction * (3 - 2 * fraction);
  if (mode === 'neon') factor = factor ** 3;
  return blend(palette[index], palette[(index + 1) % palette.length], mode === 'rainbow' ? fraction : factor);
}

function Preview({ settings }) {
  const face = useRef(null);
  const { mode, color, end, level, hz } = settings;
  const speed = Math.min(hz, maxHz[mode] || 2);
  const palette = swatches(settings);
  useEffect(() => {
    const node = face.current;
    const rgb = swatches(settings).map(channels);
    const start = performance.now();
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let last = -Infinity;
    let animation;
    function update(now) {
      if (now - last >= 15) {
        const phase = ((now - start) * speed / 1000) % 1;
        const value = reduced ? rgb[0] : sample(mode, rgb, phase);
        const peak = Math.max(...value) / 255;
        const tint = value.map(channel => Math.round(channel / (peak || 1)));
        node.style.setProperty('--tint', 'rgb(' + tint.join(',') + ')');
        node.style.setProperty('--power', Math.sqrt(peak * level / 100));
        last = now;
      }
      if (mode !== 'solid' && !reduced) animation = requestAnimationFrame(update);
    }
    update(start);
    return () => cancelAnimationFrame(animation);
  }, [mode, color, end, level, speed]);
  return html`<div class="j6-preview" ref=${face}>
    <span class="j6-caption">灯效预览</span>
    <div class="j6-lens" aria-hidden="true">
      <div class="j6-glow"></div>
      <div class="j6-orb"></div>
    </div>
    <div class="j6-legend">
      <strong>${tr(effects[mode])}</strong>
      <div>${level}% · ${mode === 'solid' ? color.toUpperCase() : speed.toFixed(1) + ' Hz'}</div>
      <div class="j6-strip" style=${{ background: gradient(palette) }}></div>
    </div>
  </div>`;
}

function Range({ name, value, max, step = 1, label, display, onChange }) {
  return html`<label class="j6-range">
    <span class="j6-row"><strong>${name}</strong><output>${display}</output></span>
    <input type="range" min=${step} max=${max} step=${step} value=${value} aria-label=${label || name}
      onInput=${event => onChange(Number(event.target.value))}/>
  </label>`;
}

function useLamp(api) {
  const [state, setState] = useState(null);
  const [busy, setBusy] = useState(false);
  const requestId = useRef(0);
  const writing = useRef(false);
  const missing = state?.installed === false;

  async function send(command) {
    if (writing.current) return;
    const current = ++requestId.current;
    if (command) {
      writing.current = true;
      setBusy(true);
    }
    try {
      const result = await api('/api/light', command, command?.action === 'enable' ? 265000 : 5500);
      if (current !== requestId.current) return;
      const next = result.ok ? result : {
        installed: result.installed, canEnable: result.can_enable, error: tr(result.error || '灯控不可用，请刷新中控。')
      };
      setState(old => JSON.stringify(old) === JSON.stringify(next) ? old : next);
    } catch {
      if (current === requestId.current) setState({ error: tr('灯的状态未知，请重新检查。') });
    } finally {
      if (current === requestId.current) {
        writing.current = false;
        setBusy(false);
      }
    }
  }

  useEffect(() => {
    if (missing) return; // Retry manually after installing the optional service.
    // The duck owns playback. Navigating or hiding this page only stops reads.
    const refresh = () => { if (!document.hidden) send(); };
    refresh();
    const timer = setInterval(refresh, 5000);
    document.addEventListener('visibilitychange', refresh);
    window.addEventListener('pageshow', refresh);
    return () => {
      ++requestId.current;
      clearInterval(timer);
      document.removeEventListener('visibilitychange', refresh);
      window.removeEventListener('pageshow', refresh);
    };
  }, [missing]);
  return { state, busy, send };
}

function hex(rgb) {
  return '#' + rgb.map(channel => channel.toString(16).padStart(2, '0')).join('');
}

export function CameraLight({ api }) {
  const { state, busy, send } = useLamp(api);
  const [level, setLevel] = useState(initial.level);
  const active = state?.active;
  const white = active && state.action === 'solid' && state.rgb.every(v => v === 255);
  useEffect(() => {
    if (white) setLevel(state.level);
  }, [white, state?.level]);
  if (!state || state.installed === false) return null;
  const fill = value => send({ action: 'solid', rgb: [255, 255, 255], level: value });
  const name = state.error || (!active ? tr('已关') :
    white ? tr('白光已开') : (tr(effects[state.action]) || tr('四色试灯')) + ' · ' + state.level + '%');
  return html`<div class="j6-fill" role="group" aria-label="摄像头补光">
    <div class="j6-fill-label" data-on=${!!active}>
      <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
        <path d="M9 18v-1.2C9 14 5.5 13 5.5 8.8a6.5 6.5 0 0 1 13 0C18.5 13 15 14 15 16.8V18ZM10 21h4"/>
      </svg>
      <strong>补光</strong><span role="status">${name}</span>
    </div>
    ${!active || white ? html`<label class="j6-fill-level">亮度
      <input type="range" min="1" max="100" aria-label="补光亮度" value=${level} disabled=${busy || !state?.ok}
        onInput=${event => setLevel(Number(event.target.value))}
        onChange=${event => { if (white) fill(Number(event.target.value)); }} />
      <output>${level}%</output></label>` : null}
    <div class="j6-fill-buttons">
      ${state?.error ? html`<button class="btn-light" onClick=${() => send()} disabled=${busy}>重新检查</button>` :
        !white ? html`<button class="btn-dark" disabled=${busy || !state?.ok}
          onClick=${() => fill(level)}>${active ? tr('切换白光') : tr('开启补光')}</button>` : null}
      ${active || state?.error ? html`<button class="btn-stop" disabled=${busy}
        onClick=${() => send({ action: 'off' })}>${white ? tr('关闭补光') : tr('关灯')}</button>` : null}
    </div>
  </div>`;
}

export function LightPage({ api }) {
  const [settings, setSettings] = useState(initial);
  const { state, busy, send } = useLamp(api);
  const [favorites, setFavorites] = useState(readFavorites);
  const [saveError, setSaveError] = useState('');
  const [editingEnd, setEditingEnd] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const { mode, color, end, level } = settings;
  const fixed = palettes[mode];
  const limit = maxHz[mode] || 2;
  const hz = Math.min(settings.hz, limit);
  const second = isDual(mode) && editingEnd;
  const selected = second ? end : color;
  const black = swatches(settings).includes('#000000');
  const saved = favorites.some(item => JSON.stringify(commandFor(item)) === JSON.stringify(commandFor(settings)));
  const change = patch => setSettings(old => ({ ...old, ...patch }));
  const setColor = value => change(second ? { end: value } : { color: value });

  function save(items) {
    try {
      localStorage.setItem(storageKey, JSON.stringify(items));
      setFavorites(items);
      setSaveError('');
    } catch {
      setSaveError(tr('浏览器无法保存收藏。'));
    }
  }

  function chooseMode(key) {
    setEditingEnd(false);
    change({ mode: key });
  }

  function surprise() {
    const pick = list => list[Math.floor(Math.random() * list.length)];
    const next = pick(Object.keys(effects).filter(key => key !== mode && !['blink', 'double', 'alternate'].includes(key)));
    const start = pick(colors.slice(2))[1];
    const finish = pick(colors.filter(pair => pair[1] !== start))[1];
    setEditingEnd(false);
    change({ mode: next, color: start, end: finish, hz: pick([0.2, 0.3, 0.5, 0.8]) });
  }

  useEffect(() => {
    if (!state?.active) return;
    if (state.action === 'test') {
      change({ level: state.level });
    } else if (effects[state.action]) {
      setEditingEnd(false);
      change({ mode: state.action, color: hex(state.rgb), level: state.level,
        ...(state.secondary ? { end: hex(state.secondary) } : {}),
        ...(state.hz ? { hz: state.hz } : {}) });
    }
  }, [state]);

  const status = !state ? tr('正在检查 J6…') : state.error || (!state.active ? tr('J6 可用 · 未输出') :
    (state.action === 'test' ? tr('四色试灯') : tr(effects[state.action]) || tr('灯光输出')) +
      ' · ' + state.level + '% · ' + tr('已开启'));
  const disabled = !state?.ok || busy;
  return html`<section class="j6" aria-label="灯">
    <header class="j6-heading">
      <h1>灯 <small>J6 · RGB v1</small></h1>
      <div class="j6-state">
        <span class=${state?.error ? 'j6-error' : ''} role="status">${status}</span>
        <button class="btn-light" disabled=${busy} onClick=${() => send()}>重新检查</button>
      </div>
    </header>
    ${state?.canEnable ? html`<section class="j6-setup board">
      <div>
        <strong>首次使用 J6 灯板</strong>
        <p>安装本机灯控服务，完成后保持关灯。未接灯板可直接预览。</p>
        <label><input type="checkbox" checked=${confirmed} disabled=${busy}
          onChange=${e => setConfirmed(e.target.checked)} />我已将 RGB v1 灯板接到瑞莎 ZERO 3W 的 HAT D1 · J6</label>
      </div>
      <button class="btn-light" disabled=${busy || !confirmed} onClick=${() => send({action: 'enable', confirmed: true})}>
        ${busy ? tr('正在启用…') : tr('启用灯控')}
      </button>
    </section>` : null}
    <div class="j6-panel board">
      <${Preview} settings=${settings} />
      <div class="j6-controls">
        <div class="j6-row">
          <strong>灯效</strong>
          <button class="j6-link" onClick=${surprise}>
            <svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M2 5h2c5 0 6 10 11 10h3m-3-3 3 3-3 3M2 15h2c2 0 3-1 4-3m4-5c1-1 2-2 3-2h3m-3-3 3 3-3 3"/>
            </svg>换一组
          </button>
        </div>
        <div class="j6-effects" role="group" aria-label="灯效">
          ${Object.entries(effects).map(([key, name]) => html`
            <button key=${key} aria-pressed=${mode === key} onClick=${() => chooseMode(key)}>
              <i aria-hidden="true" style=${{ background: gradient(swatches({ mode: key, color, end })) }}></i>${tr(name)}
            </button>`)}
        </div>
        ${fixed ? html`<div class="j6-palette-fixed">
          <div class="j6-row"><strong>灯效配色</strong><span>${tr(effects[mode])}</span></div>
          <div class="j6-strip" style=${{ background: gradient(fixed) }}></div>
        </div>` : html`<div class="j6-color">
          <div class="j6-row">
            ${isDual(mode) ? html`<div class="j6-switch">
              <button aria-pressed=${!second} onClick=${() => setEditingEnd(false)}><i style=${{ background: color }}></i>颜色一</button>
              <button aria-pressed=${second} onClick=${() => setEditingEnd(true)}><i style=${{ background: end }}></i>颜色二</button>
            </div>` : html`<strong>颜色</strong>`}
            <label class="j6-custom">自定义<input type="color" aria-label="自定义颜色" value=${selected}
              onInput=${event => setColor(event.target.value)} /></label>
          </div>
          <div class="j6-palette">${colors.map(([name, value]) => html`
            <button key=${value} title=${tr(name)} aria-label=${tr(name)} aria-pressed=${value === selected}
              style=${{ backgroundColor: value }} onClick=${() => setColor(value)}></button>`)}</div>
        </div>`}
        <${Range} name="亮度" value=${level} max=${100} display=${level + '%'} onChange=${value => change({ level: value })} />
        ${mode !== 'solid' ? html`<${Range} name="频率" label="灯效频率" value=${hz} max=${limit} step=${0.1}
          display=${hz.toFixed(1) + ' Hz · ' + Number((1 / hz).toFixed(2)) + ' ' + tr('秒一轮')} onChange=${value => change({ hz: value })} />` : null}
        ${black ? html`<span class="j6-error">黑色没有光，请选其他颜色或直接关灯。</span>` : null}
        <div class="j6-buttons">
          <button class="btn-dark" disabled=${disabled || black}
            onClick=${() => send(commandFor(settings))}>${state?.active ? tr('应用灯效') : tr('开灯')}</button>
          <button class="btn-stop" disabled=${busy || state?.installed === false} onClick=${() => send({ action: 'off' })}>关灯</button>
        </div>
      </div>
    </div>
    <section class="j6-faves board" aria-label="收藏">
      <div class="j6-row">
        <strong>我的收藏 <small>${favorites.length} / 5</small></strong>
        <button class="btn-light" disabled=${saved || black || favorites.length >= 5}
          onClick=${() => save([...favorites, settings])}>${saved ? tr('已收藏') : favorites.length >= 5 ? tr('收藏已满') : tr('收藏当前灯效')}</button>
      </div>
      ${saveError ? html`<p role="alert" class="j6-error">${saveError}</p>` : null}
      ${favorites.length ? html`<div class="j6-saved">
        ${favorites.map((item, index) => html`<div key=${index}>
          <button onClick=${() => { setSettings(item); setEditingEnd(false); }}>
            <i style=${{ background: gradient(swatches(item)) }}></i>
            <span>${tr(effects[item.mode])}<small>${item.level}%</small></span>
          </button>
          <button aria-label=${tr('移除收藏 ') + (index + 1)} onClick=${() => save(favorites.filter((_, slot) => slot !== index))}>×</button>
        </div>`)}
      </div>` : html`<p>保存到当前浏览器。选择灯效只改变预览，点「开灯」才会发给鸭子。</p>`}
    </section>
    <footer class="j6-row j6-footer">
      <span>切换或关闭页面后灯仍会亮，请手动关灯。断电后再插拔 J6。</span>
      <button class="j6-link" disabled=${disabled} onClick=${() => send({ action: 'test', level })}>四色循环试灯</button>
    </footer>
  </section>`;
}
