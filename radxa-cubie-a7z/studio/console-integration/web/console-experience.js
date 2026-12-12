import { html, useEffect, useRef } from './vendor/preact-htm.module.js';
import { PadPage, padActivity } from './pad.js';
import { VoicePage } from './voice.js';
import { CameraPage, TofPage } from './sensors.js';
import { AudioInteraction } from './audio-interaction.js';

if (typeof document !== 'undefined' && !document.getElementById('console-experience-css')) {
  const sheet = document.createElement('link');
  sheet.id = 'console-experience-css'; sheet.rel = 'stylesheet';
  sheet.href = new URL('./console-experience.css', import.meta.url).href;
  document.head.appendChild(sheet);
}

// This component keeps one PadPage below one fixed parent across all remote tabs.
export function ConsoleRemote({ section = 'control', st, pad, link, api, live }) {
  useEffect(() => { padActivity.useStandaloneRoutes(); }, []);
  return html`<div class="console-experience console-remote">
    <${PadPage} section=${section} st=${st} pad=${pad} link=${link} api=${api} live=${live} previewActive=${false} />
  </div>`;
}

// Audio controls need page visibility, never drive-area activity or a drive lease.
function useAudioActivity(enabled) {
  const state = useRef(null);
  if (!state.current) {
    const value = { enabled, subscribers: new Set() };
    value.activity = {
      get active() { return value.enabled && document.visibilityState === 'visible'; },
      subscribe(fn) { value.subscribers.add(fn); return () => value.subscribers.delete(fn); },
    };
    state.current = value;
  }
  const value = state.current;
  value.enabled = enabled;
  useEffect(() => {
    const notify = () => value.subscribers.forEach(fn => fn({ active: value.activity.active }));
    notify();
    document.addEventListener('visibilitychange', notify);
    return () => { document.removeEventListener('visibilitychange', notify); value.subscribers.forEach(fn => fn({ active: false })); };
  }, [value, enabled]);
  return value.activity;
}

export function ConsoleSensing({ section = 'camera', st, pad, link, api, live, open }) {
  const activity = useAudioActivity(section === 'audio');
  let content;
  if (section === 'camera') content = html`<${CameraPage} api=${api} />`;
  else if (section === 'tof') content = html`<${TofPage} api=${api} />`;
  else if (section === 'voice') content = html`<${VoicePage} st=${st} live=${live} open=${open} link=${link} />`;
  else content = html`<section class="console-audio-page">
    <${AudioInteraction} pad=${pad} link=${link} activity=${activity} />
    <section class="board console-audio-motion"><h2>随乐律动</h2><p>在这里设置监听与音乐分析，在网页遥控中启动和停止律动。</p><a class="btn-light" href="#/remote/control">前往网页遥控</a></section>
  </section>`;
  return html`<div class="console-experience console-sensing">${content}</div>`;
}
