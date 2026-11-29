import { html, useEffect, useRef, useState } from './vendor/preact-htm.module.js';
import { MicrophoneSettings } from './settings-microphone.js';
import { TwoStep } from './confirm.js';

const LABELS = { onboard:'板载麦克风', external_j2:'外接 · 仅 J2', external_j9:'外接 · 仅 J9',
  external:'外接 · J2＋J9', both:'板载＋外接（J2＋J9）', bluetooth:'蓝牙耳机' };

export function MicrophonePage({ api }) {
  const [bt, setBt] = useState(null);
  const [audio, setAudio] = useState(null);
  const [devices, setDevices] = useState([]);
  const [searched, setSearched] = useState(false);
  const [busy, setBusy] = useState('');
  const [testBusy, setTestBusy] = useState(false);
  const [error, setError] = useState('');
  const [readError, setReadError] = useState('');
  const [btReadError, setBtReadError] = useState('');
  const [owned, setOwned] = useState(false);
  const [notice, setNotice] = useState('');
  const alive = useRef(true);
  const ownedTest = useRef(false);
  const running = useRef(false);
  const btEpoch = useRef(0);   // 蓝牙操作开始时加一：之前发出的状态读取作废，以操作返回值为准
  function own(value) { ownedTest.current = value; if (alive.current) setOwned(value); }

  useEffect(() => {
    alive.current = true;
    let timer, controller, btTimer, btController, lastRenew = 0;
    // 麦克风/自测状态：平时 2 秒、自己开着自测时 0.7 秒；续期跟着它走，跟蓝牙状态互不影响
    async function refresh() {
      if (document.hidden || running.current) { timer = setTimeout(refresh, 1000); return; }
      const mine = controller = new AbortController();
      try {
        const microphone = await api('/api/microphone-test', undefined, 5000, mine.signal);
        if (!alive.current || mine.signal.aborted) return;
        if (!microphone.ok) throw Error(microphone.error || '无法读取麦克风状态');
        setAudio(microphone.data); setReadError('');
        if (ownedTest.current && !microphone.data.self_test) own(false);
        if (ownedTest.current && Date.now() - lastRenew > 8000) {
          lastRenew = Date.now();
          const renewed = await api('/api/microphone-test', { action:'keepalive' }, 5000);
          if (!renewed.ok) { own(false); throw Error(renewed.error || '复读自测已结束'); }
        }
      } catch (e) {
        if (alive.current && !mine.signal.aborted) { setAudio(null); setReadError(e.message || '状态读取失败，请重试'); }
      } finally {
        if (alive.current && controller === mine) timer = setTimeout(refresh, ownedTest.current ? 700 : 2000);
      }
    }
    // 蓝牙状态每次都要起一次 root 小助手：进页面、切回可见时读一次，之外 10 秒一次；操作进行中不读
    async function refreshBt() {
      if (document.hidden || running.current) { btTimer = setTimeout(refreshBt, 10000); return; }
      const mine = btController = new AbortController(), epoch = btEpoch.current;
      try {
        const bluetooth = await api('/api/voice-bluetooth', undefined, 12000, mine.signal);
        if (!alive.current || mine.signal.aborted || epoch !== btEpoch.current) return;
        if (!bluetooth.ok) throw Error(bluetooth.error || '无法读取语音蓝牙状态');
        setBt(bluetooth.data); setBtReadError('');
      } catch (e) {
        if (alive.current && !mine.signal.aborted && epoch === btEpoch.current) {
          setBt(null); setBtReadError(e.message || '语音蓝牙状态读取失败，请重试');
        }
      } finally {
        if (alive.current && btController === mine) btTimer = setTimeout(refreshBt, 10000);
      }
    }
    function stopOwned() {
      if (ownedTest.current) {
        own(false);
        api('/api/microphone-test', { action:'stop' }, 5000).catch(() => {});
      }
    }
    function visibility() {
      if (document.hidden) stopOwned();
      else {
        clearTimeout(timer); controller?.abort(); refresh();
        clearTimeout(btTimer); btController?.abort(); refreshBt();
      }
    }
    document.addEventListener('visibilitychange', visibility);
    refresh(); refreshBt();
    return () => {
      alive.current = false; clearTimeout(timer); controller?.abort(); clearTimeout(btTimer); btController?.abort();
      document.removeEventListener('visibilitychange', visibility); stopOwned();
    };
  }, [api]);

  async function bluetooth(action, address) {
    if (running.current) return;
    running.current = true; btEpoch.current++; setBusy(action); setError(''); setNotice('');
    try {
      const result = await api('/api/voice-bluetooth', address ? { action, address } : { action }, 90000);
      if (!result.ok) throw Error(result.error || '语音蓝牙操作失败');
      if (!alive.current) return;
      setBt(result.data); setBtReadError('');
      if (action === 'scan') { setDevices(result.data.devices || []); setSearched(true); }
      else if (action === 'disconnect' || action === 'forget') {
        if (action === 'forget') setDevices(rows => rows.filter(d => d.address !== address));
        else setDevices(rows => rows.map(d => d.address === address ? { ...d, connected:false, microphone_ready:false } : d));
        const source = LABELS[result.data.microphone_source];
        setNotice((action === 'forget' ? '已忘记耳机，需要重新搜索配对。' : '耳机已断开，配对已保留，可直接重新连接。')
          + (source ? `当前收音：${source}。` : ''));
      }
      else {
        setDevices(rows => rows.map(d => d.address === result.data.configured?.address
          ? { ...d, ...result.data.configured } : d));
        setNotice('通话服务已连接，已选择蓝牙输入。开启监听或复读自测后开始收音。');
      }
    } catch (e) { if (alive.current) setError(e.message || '语音蓝牙操作失败'); }
    finally { running.current = false; if (alive.current) setBusy(''); }
  }

  async function selfTest(action) {
    if (testBusy || running.current) return;
    setTestBusy(true); setError(''); setNotice('');
    try {
      const result = await api('/api/microphone-test', { action }, 8000);
      if (!result.ok) throw Error(result.error || '复读自测未完成');
      if (action === 'start') {
        own(true);
        if (!alive.current) {
          own(false);
          api('/api/microphone-test', { action:'stop' }, 5000).catch(() => {});
          return;
        }
      } else own(false);
      if (alive.current) {
        setAudio(result.data);
        if (action === 'stop') setNotice('复读自测已停止，已恢复原来的语音设置。');
      }
    } catch (e) { if (alive.current) setError(e.message || '复读自测未完成'); }
    finally { if (alive.current) setTestBusy(false); }
  }

  const connected = bt?.configured;
  const source = LABELS[audio?.microphone_source] || '等待确认';
  const level = audio?.microphone_level_dbfs;
  const active = !!audio?.self_test;
  const btSelected = audio?.microphone_source === 'bluetooth';
  const capture = audio?.capture_state;
  const captureText = capture === 'recovering' ? '收音中断，正在恢复…'
    : capture === 'failed' ? '录音失败，请重试' : capture === 'starting' ? '正在等待音频数据…'
    : active && capture === 'active' ? '正在收音与回放' : active ? '自测已开启，等待音频状态' : '自测未开启';
  return html`<div class="microphone-page">
    <header><h1>麦克风</h1><p>选择收音来源，连接蓝牙耳机，听一遍鸭子喇叭的实际回放。</p></header>
    <${MicrophoneSettings} api=${api} blocked=${!!busy || testBusy} />
    <section class="board microphone-panel" aria-labelledby="voice-bluetooth-title">
      <h2 id="voice-bluetooth-title">语音蓝牙</h2>
      <p>让耳机进入配对模式并靠近鸭子。连接并使用后，声音从耳机麦克风输入，继续由鸭子的喇叭播放。</p>
      <div class="microphone-toolbar">
        <button class="btn-dark" disabled=${!!busy || active || !bt?.available}
          onClick=${() => bluetooth('scan')}>${busy === 'scan' ? '正在搜索耳机…' : '搜索蓝牙耳机'}</button>
        <span role="status">${busy === 'pair' || busy === 'connect' ? '正在连接通话麦克风…'
          : busy === 'disconnect' ? '正在断开耳机…' : busy === 'forget' ? '正在移除耳机配对…'
          : !bt ? '连接状态待确认' : btSelected && capture === 'failed' ? '耳机已连接，录音失败'
          : btSelected && capture === 'recovering' ? '正在恢复蓝牙收音…'
          : connected?.microphone_ready ? btSelected && capture === 'active' ? '正在接收蓝牙音频' : '通话服务已连接，等待开启收音'
          : connected?.paired ? '耳机已配对，通话麦克风未连接' : '尚未连接蓝牙麦克风'}</span>
      </div>
      ${btReadError ? html`<p role="alert">${btReadError}</p>` : null}
      ${bt && !bt.available ? html`<p role="alert">蓝牙录音组件未就绪，请先安装组件或更新控制器软件。</p>` : null}
      ${connected ? html`<div class="voice-device-row">
        <div><strong>${connected.name}</strong><p class="num">${connected.microphone_ready ? '已配对 · 已连接 · 通话服务就绪'
          : connected.paired ? '已配对 · 等待连接' : '已保存的耳机'}</p></div>
        <div class="voice-device-actions">
          <button class="btn-light" disabled=${!!busy || active}
            onClick=${() => bluetooth('connect', connected.address)}>连接并使用</button>
          <button class="btn-light" disabled=${!!busy || !connected.connected}
            onClick=${() => bluetooth('disconnect', connected.address)}>断开连接</button>
          <${TwoStep} label="忘记耳机" ask="确认忘记" disabled=${!!busy}
            onConfirm=${() => bluetooth('forget', connected.address)} />
        </div>
      </div>` : null}
      ${connected ? html`<p>断开会保留配对；忘记后需要重新配对。当前使用蓝牙收音时，会先停止自测并切回板载输入。</p>` : null}
      ${devices.length ? html`<ul class="voice-device-list" aria-label="搜索到的语音蓝牙设备">
        ${devices.map(d => html`<li key=${d.address} class="voice-device-row">
          <div><strong>${d.name}</strong><p class="num">${d.address}${d.paired ? ' · 已配对' : ''}</p></div>
          <button class="btn-light" disabled=${!!busy || active}
            onClick=${() => bluetooth(d.paired ? 'connect' : 'pair', d.address)}>${d.paired ? '连接并使用' : '配对并使用'}</button>
        </li>`)}
      </ul>` : searched ? html`<p>未搜到支持通话麦克风的耳机。请重新进入配对模式，再搜索一次。</p>` : null}
      ${active ? html`<p>停止复读自测后，可以搜索或连接其他耳机。</p>` : null}
    </section>
    <section class="board microphone-panel" aria-labelledby="microphone-test-title">
      <h2 id="microphone-test-title">复读自测</h2>
      <p>对着选中的麦克风说话，由鸭子喇叭原声回放。自测期间暂停动作口令执行。</p>
      <p>当前收音：<strong>${source}</strong></p>
      <div class="microphone-toolbar">
        <button class="btn-dark" disabled=${!!busy || testBusy || !audio || active}
          onClick=${() => selfTest('start')}>${audio?.error || capture === 'failed' ? '重试复读自测' : '开始复读自测'}</button>
        <button class="btn-stop" disabled=${testBusy || !(active || owned)}
          onClick=${() => selfTest('stop')}>停止自测</button>
        <span role="status">${testBusy ? '正在切换自测状态…' : captureText}</span>
      </div>
      <meter min="-96" max="0" value=${active && Number.isFinite(level) ? level : -96} aria-label="麦克风输入电平"></meter>
      <p class="num">${active && Number.isFinite(level) ? `输入电平 ${level.toFixed(1)} dBFS` : '开始自测后可查看收音电平'}</p>
      <p>说完一句，等待鸭子回放结束后再说下一句。停止自测或离开本页后恢复原来的语音设置。</p>
      ${audio?.error ? html`<p role="alert">${audio.error}</p>` : null}
    </section>
    ${notice && !audio?.error ? html`<p class="microphone-notice" role="status">${notice}</p>` : null}
    ${(error || readError) ? html`<p role="alert">${error || readError}</p>` : null}
  </div>`;
}
