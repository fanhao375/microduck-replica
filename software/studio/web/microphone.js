import { t as tr } from './i18n/core.js';
import { html, useEffect, useRef, useState } from './i18n/ui.js';
import { MicrophoneSettings } from './settings-microphone.js';
import { TwoStep } from './confirm.js';

const LABELS = { onboard:tr('板载麦克风'), external_j2:tr('外接 · 仅 J2'), external_j9:tr('外接 · 仅 J9'),
  external:tr('外接 · J2＋J9'), both:tr('板载＋外接（J2＋J9）'), bluetooth:tr('蓝牙耳机') };

// 蓝牙录音组件的状态；旧中控不回 component，退回看 available
function componentOf(bt) {
  if (!bt) return null;
  return bt.component || { state: bt.available ? 'ready' : 'unknown' };
}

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
  const compState = useRef(null);   // 蓝牙录音组件上一次的状态：装的时候轮询加快，装好时提示一次
  const btKick = useRef(() => {});
  function own(value) { ownedTest.current = value; if (alive.current) setOwned(value); }
  function showBt(data) {
    const next = componentOf(data)?.state ?? null, before = compState.current;
    compState.current = next;
    setBt(data);
    if (next === 'ready' && before && before !== 'ready') setNotice(tr('蓝牙录音组件已装好，可以搜索耳机了。'));
  }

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
        if (!microphone.ok) throw Error(microphone.error || tr('无法读取麦克风状态'));
        setAudio(microphone.data); setReadError('');
        if (ownedTest.current && !microphone.data.self_test) own(false);
        if (ownedTest.current && Date.now() - lastRenew > 8000) {
          lastRenew = Date.now();
          const renewed = await api('/api/microphone-test', { action:'keepalive' }, 5000);
          if (!renewed.ok) { own(false); throw Error(renewed.error || tr('复读自测已结束')); }
        }
      } catch (e) {
        if (alive.current && !mine.signal.aborted) { setAudio(null); setReadError(e.message || tr('状态读取失败，请重试')); }
      } finally {
        if (alive.current && controller === mine) timer = setTimeout(refresh, ownedTest.current ? 700 : 2000);
      }
    }
    // 蓝牙状态每次都要起一次 root 小助手：进页面、切回可见时读一次，之外 10 秒一次（装组件期间 2 秒）；操作进行中不读
    async function refreshBt() {
      if (document.hidden || running.current) { btTimer = setTimeout(refreshBt, 10000); return; }
      const mine = btController = new AbortController(), epoch = btEpoch.current;
      try {
        const bluetooth = await api('/api/voice-bluetooth', undefined, 12000, mine.signal);
        if (!alive.current || mine.signal.aborted || epoch !== btEpoch.current) return;
        if (!bluetooth.ok) throw Error(bluetooth.error || tr('无法读取语音蓝牙状态'));
        showBt(bluetooth.data); setBtReadError('');
      } catch (e) {
        if (alive.current && !mine.signal.aborted && epoch === btEpoch.current) {
          setBt(null); setBtReadError(e.message || tr('语音蓝牙状态读取失败，请重试'));
        }
      } finally {
        if (alive.current && btController === mine)
          btTimer = setTimeout(refreshBt, compState.current === 'installing' ? 2000 : 10000);
      }
    }
    btKick.current = () => { clearTimeout(btTimer); btController?.abort(); refreshBt(); };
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
      if (!result.ok) throw Error(result.error || tr('语音蓝牙操作失败'));
      if (!alive.current) return;
      showBt(result.data); setBtReadError('');
      if (action === 'scan') { setDevices(result.data.devices || []); setSearched(true); }
      else if (action === 'disconnect' || action === 'forget') {
        if (action === 'forget') setDevices(rows => rows.filter(d => d.address !== address));
        else setDevices(rows => rows.map(d => d.address === address ? { ...d, connected:false, microphone_ready:false } : d));
        const source = LABELS[result.data.microphone_source];
        setNotice((action === 'forget' ? tr('已忘记耳机，需要重新搜索配对。') : tr('耳机已断开，配对已保留，可直接重新连接。'))
          + (source ? tr`当前收音：${source}。` : ''));
      }
      else {
        setDevices(rows => rows.map(d => d.address === result.data.configured?.address
          ? { ...d, ...result.data.configured } : d));
        setNotice(tr('通话服务已连接，已选择蓝牙输入。开启监听或复读自测后开始收音。'));
      }
    } catch (e) { if (alive.current) setError(e.message || tr('语音蓝牙操作失败')); }
    finally { running.current = false; if (alive.current) setBusy(''); }
  }

  // 装蓝牙录音组件：中控在后台装，这里马上返回，之后靠轮询看结果
  async function installComponent() {
    if (running.current) return;
    running.current = true; btEpoch.current++; setBusy('install'); setError(''); setNotice('');
    try {
      const result = await api('/api/voice-components', { action:'install' }, 10000);
      if (!result.ok) throw Error(result.error || tr('蓝牙录音组件没有开始安装'));
      if (!alive.current) return;
      const component = { ...componentOf(bt), ...result.data };
      compState.current = component.state;
      setBt(value => ({ ...value, component }));
    } catch (e) { if (alive.current) setError(e.message || tr('蓝牙录音组件没有开始安装')); }
    finally {
      running.current = false;
      if (alive.current) { setBusy(''); btKick.current(); }
    }
  }

  async function selfTest(action) {
    if (testBusy || running.current) return;
    setTestBusy(true); setError(''); setNotice('');
    try {
      const result = await api('/api/microphone-test', { action }, 8000);
      if (!result.ok) throw Error(result.error || tr('复读自测未完成'));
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
        if (action === 'stop') setNotice(tr('复读自测已停止，已恢复原来的语音设置。'));
      }
    } catch (e) { if (alive.current) setError(e.message || tr('复读自测未完成')); }
    finally { if (alive.current) setTestBusy(false); }
  }

  const connected = bt?.configured;
  const component = componentOf(bt);
  const componentReady = component?.state === 'ready';
  const installing = component?.state === 'installing';
  const btBlocked = !!busy || installing;
  const source = LABELS[audio?.microphone_source] || tr('等待确认');
  const level = audio?.microphone_level_dbfs;
  const active = !!audio?.self_test;
  const btSelected = audio?.microphone_source === 'bluetooth';
  const capture = audio?.capture_state;
  const captureText = capture === 'recovering' ? tr('收音中断，正在恢复…')
    : capture === 'failed' ? tr('录音失败，请重试') : capture === 'starting' ? tr('正在等待音频数据…')
    : active && capture === 'active' ? tr('正在收音与回放') : active ? tr('自测已开启，等待音频状态') : tr('自测未开启');
  return html`<div class="microphone-page">
    <header><h1>麦克风</h1><p>选择收音来源，连接蓝牙耳机，听一遍鸭子喇叭的实际回放。</p></header>
    <${MicrophoneSettings} api=${api} blocked=${!!busy || testBusy} />
    <section class="board microphone-panel" aria-labelledby="voice-bluetooth-title">
      <h2 id="voice-bluetooth-title">语音蓝牙</h2>
      <p>让耳机进入配对模式并靠近鸭子。连接并使用后，声音从耳机麦克风输入，继续由鸭子的喇叭播放。</p>
      <div class="microphone-toolbar">
        <button class="btn-dark" disabled=${btBlocked || active || !componentReady}
          onClick=${() => bluetooth('scan')}>${busy === 'scan' ? tr('正在搜索耳机…') : tr('搜索蓝牙耳机')}</button>
        <span role="status">${busy === 'pair' || busy === 'connect' ? tr('正在连接通话麦克风…')
          : busy === 'disconnect' ? tr('正在断开耳机…') : busy === 'forget' ? tr('正在移除耳机配对…')
          : !bt ? tr('连接状态待确认') : btSelected && capture === 'failed' ? tr('耳机已连接，录音失败')
          : btSelected && capture === 'recovering' ? tr('正在恢复蓝牙收音…')
          : connected?.microphone_ready ? btSelected && capture === 'active' ? tr('正在接收蓝牙音频') : tr('通话服务已连接，等待开启收音')
          : connected?.paired ? tr('耳机已配对，通话麦克风未连接') : tr('尚未连接蓝牙麦克风')}</span>
      </div>
      ${btReadError ? html`<p role="alert">${tr(btReadError)}</p>` : null}
      ${installing ? html`<p role="status">正在安装蓝牙录音组件，大约半分钟…</p>` : null}
      ${component && !componentReady && !installing ? html`
        <p>${component.state === 'stopped'
          ? tr('系统里已经有蓝牙录音组件，但耳机通话麦克风的服务没开。点一下就按耳机麦克风配好并启动，大约半分钟；安装时别让鸭子走路。')
          : tr('蓝牙录音组件还没装上。不用联网，点一下就装，大约半分钟；安装时别让鸭子走路。')}</p>
        ${component.waiting ? html`<p role="status">${component.waiting}${component.auto ? tr('。条件满足后会自动安装。') : '。'}</p>` : null}
        ${component.error ? html`<p role="alert">上次安装没成功：${tr(component.error)}</p>` : null}
        <div class="microphone-toolbar">
          <button class="btn-dark" disabled=${!!busy} onClick=${installComponent}>${tr(busy === 'install' ? tr('正在开始安装…')
            : component.error ? tr('重新安装') : tr('安装蓝牙录音组件'))}</button>
        </div>` : null}
      ${connected ? html`<div class="voice-device-row">
        <div><strong>${connected.name}</strong><p class="num">${connected.microphone_ready ? tr('已配对 · 已连接 · 通话服务就绪')
          : connected.paired ? tr('已配对 · 等待连接') : tr('已保存的耳机')}</p></div>
        <div class="voice-device-actions">
          <button class="btn-light" disabled=${btBlocked || active}
            onClick=${() => bluetooth('connect', connected.address)}>连接并使用</button>
          <button class="btn-light" disabled=${btBlocked || !connected.connected}
            onClick=${() => bluetooth('disconnect', connected.address)}>断开连接</button>
          <${TwoStep} label="忘记耳机" ask="确认忘记" disabled=${btBlocked}
            onConfirm=${() => bluetooth('forget', connected.address)} />
        </div>
      </div>` : null}
      ${connected ? html`<p>断开会保留配对；忘记后需要重新配对。当前使用蓝牙收音时，会先停止自测并切回板载输入。</p>` : null}
      ${devices.length ? html`<ul class="voice-device-list" aria-label="搜索到的语音蓝牙设备">
        ${devices.map(d => html`<li key=${d.address} class="voice-device-row">
          <div><strong>${d.name}</strong><p class="num">${d.address}${d.paired ? tr(' · 已配对') : ''}</p></div>
          <button class="btn-light" disabled=${btBlocked || active}
            onClick=${() => bluetooth(d.paired ? 'connect' : 'pair', d.address)}>${d.paired ? tr('连接并使用') : tr('配对并使用')}</button>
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
          onClick=${() => selfTest('start')}>${tr(audio?.error || capture === 'failed' ? tr('重试复读自测') : tr('开始复读自测'))}</button>
        <button class="btn-stop" disabled=${testBusy || !(active || owned)}
          onClick=${() => selfTest('stop')}>停止自测</button>
        <span role="status">${testBusy ? tr('正在切换自测状态…') : captureText}</span>
      </div>
      <meter min="-96" max="0" value=${active && Number.isFinite(level) ? level : -96} aria-label="麦克风输入电平"></meter>
      <p class="num">${active && Number.isFinite(level) ? tr`输入电平 ${level.toFixed(1)} dBFS` : tr('开始自测后可查看收音电平')}</p>
      <p>说完一句，等待鸭子回放结束后再说下一句。停止自测或离开本页后恢复原来的语音设置。</p>
      ${audio?.error ? html`<p role="alert">${tr(audio.error)}</p>` : null}
      ${audio?.notice && !audio?.error ? html`<p class="microphone-notice" role="status">${tr(audio.notice)}</p>` : null}
    </section>
    ${notice && !audio?.error ? html`<p class="microphone-notice" role="status">${tr(notice)}</p>` : null}
    ${(error || readError) ? html`<p role="alert">${tr(error || readError)}</p>` : null}
  </div>`;
}
