import { t as tr } from './i18n/core.js';
import { html, useEffect, useRef, useState } from './i18n/ui.js';

const SOURCES = {
  onboard: tr('板载麦克风'),
  bluetooth: tr('蓝牙耳机'),
  external_j2: tr('外接 · 仅 J2'),
  external_j9: tr('外接 · 仅 J9'),
  external: tr('外接 · J2＋J9'),
  both: tr('板载＋外接（J2＋J9）'),
};

export function MicrophoneSettings({ api, blocked = false }) {
  const [data, setData] = useState(null);
  const [readError, setReadError] = useState('');
  const [writeError, setWriteError] = useState('');
  const [saving, setSaving] = useState(false);
  const select = useRef(null);

  useEffect(() => {
    let timer, flight, writing = false;
    async function refresh(source) {
      if (document.hidden || writing) return;
      clearTimeout(timer);
      flight?.abort();
      const ctl = new AbortController();
      flight = ctl;
      writing = source !== undefined;
      if (writing) {
        setSaving(true);
        setWriteError('');
      }
      let delay = writing ? 250 : 4000;
      try {
        const result = await api('/api/microphone', writing ? { source } : undefined,
          writing ? 15000 : 2500, ctl.signal);
        if (ctl.signal.aborted) return;
        if (!result.ok || !result.data) throw Error(result.error || tr('无法读取麦克风设置。'));
        setData(result.data);
        setReadError('');
        delay = result.data.listening ? 750 : 2000;
      } catch (error) {
        if (ctl.signal.aborted) return;
        setData(null);
        if (writing) setWriteError(error.message || tr('切换麦克风失败。'));
        else setReadError(error.message || tr('无法读取麦克风设置。'));
      } finally {
        if (flight === ctl) {
          flight = null;
          writing = false;
          setSaving(false);
          if (!document.hidden) timer = setTimeout(refresh, delay);
        }
      }
    }
    function visibilityChanged() {
      clearTimeout(timer);
      if (writing) return;
      flight?.abort();
      flight = null;
      setData(null);
      if (!document.hidden) refresh();
    }
    select.current = refresh;
    document.addEventListener('visibilitychange', visibilityChanged);
    refresh();
    return () => {
      select.current = null;
      clearTimeout(timer);
      flight?.abort();
      flight = null;
      document.removeEventListener('visibilitychange', visibilityChanged);
    };
  }, [api]);

  const level = data?.microphone_level_dbfs;
  return html`<section class="board microphone-settings" aria-labelledby="microphone-title">
    <h2 id="microphone-title">麦克风输入</h2>
    <div class="microphone-sources" role="group" aria-label="选择麦克风输入源">
      ${Object.entries(SOURCES).map(([source, label]) => html`<button type="button" key=${source}
        aria-pressed=${data?.microphone_source === source ? 'true' : 'false'} disabled=${blocked || saving || !data}
        onClick=${() => select.current?.(source)}>${label}</button>`)}
    </div>
    <p role="status">${saving ? tr('正在切换输入源…') : data?.microphone_source
      ? tr('当前输入 · ') + SOURCES[data.microphone_source] : data || readError || writeError ? tr('当前输入未确认') : tr('正在读取输入源…')}</p>
    ${data ? html`<p class="num">${data.capture_state === 'failed' ? tr('录音已中断，可在下方重试自测')
      : data.capture_state === 'recovering' ? tr('正在恢复收音…') : !data.listening ? tr('监听已关闭') : Number.isFinite(level)
      ? tr`输入电平 ${level.toFixed(1)} dBFS` : tr('监听中，等待输入电平…')}</p>` : null}
    ${(writeError || readError || data?.error) && html`<p role="alert">${[...new Set([writeError, readError, data?.error].filter(Boolean).map(msg => tr(msg)))].join(' ')}</p>`}
    <p>只接一颗外置麦克风时，选择它所在的 J2 或 J9；另一个接口会关闭。两口都需要时再选 J2＋J9。蓝牙耳机需先完成配对并连接通话麦克风。选择会在重启后保留。</p>
    <details><summary>比较收音距离</summary>
      <p>在总览的「语音与音乐互动」开启监听。外接麦放在壳外，避开风扇出风口。保持风扇正常运转，先看不说话时的电平，再在 0.5 米、1 米、2 米处用平常音量说“叫一声”。每处试 5 次，两次间等鸭子回应完。</p>
      <p>要比较的输入各试一轮，保持位置、朝向和风扇转速一致。记下每处成功回应的次数，例如“外接，2 米，4/5”。可以把至少成功 4 次的最远距离当作本机参考距离，2 米仍稳定就继续往后测。</p>
    </details>
  </section>`;
}
