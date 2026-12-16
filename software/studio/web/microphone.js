import { html, useEffect, useRef, useState } from './vendor/preact-htm.module.js';
import { MicrophoneSettings } from './settings-microphone.js';
import { TwoStep } from './confirm.js';

const LABELS = { onboard:'板载麦克风', external_j2:'外接 · 仅 J2', external_j9:'外接 · 仅 J9',
  external:'外接 · J2＋J9', both:'板载＋外接（J2＋J9）', bluetooth:'蓝牙耳机' };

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
  const [scanLive, setScanLive] = useState(null);   // 搜索中：{count, elapsed}，边搜边显示
  const scanLiveRef = useRef(null);
  const [waiting, setWaiting] = useState(false);     // 配对 / 连接中，服务端在等耳机自己连过来
  const [stopping, setStopping] = useState(false);   // 已点「停止搜索」/ 要去连接，正在等搜索收尾
  const handing = useRef(false);                     // 搜索中点了连接：连接请求已发，服务端正在停搜索
  useEffect(() => { scanLiveRef.current = scanLive; }, [scanLive]);
  const [busy, setBusy] = useState('');
  const [testBusy, setTestBusy] = useState(false);
  const [error, setError] = useState('');
  const [readError, setReadError] = useState('');
  const [btReadError, setBtReadError] = useState('');
  const [owned, setOwned] = useState(false);
  const [notice, setNotice] = useState('');
  const alive = useRef(true);
  const ownedTest = useRef(false);
  const running = useRef(0);      // 进行中的蓝牙操作数（搜索中接着连接时是 2）
  const btEpoch = useRef(0);   // 蓝牙操作开始时加一：之前发出的状态读取作废，以操作返回值为准
  const compState = useRef(null);   // 蓝牙录音组件上一次的状态：装的时候轮询加快，装好时提示一次
  const btKick = useRef(() => {});
  function own(value) { ownedTest.current = value; if (alive.current) setOwned(value); }
  function showBt(data) {
    const next = componentOf(data)?.state ?? null, before = compState.current;
    compState.current = next;
    setBt(data);
    if (next === 'ready' && before && before !== 'ready') setNotice('蓝牙录音组件已装好，可以搜索耳机了。');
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
    // 蓝牙状态每次都要起一次 root 小助手：进页面、切回可见时读一次，之外 10 秒一次（装组件期间 2 秒）；操作进行中不读
    async function refreshBt() {
      if (document.hidden || running.current) { btTimer = setTimeout(refreshBt, 10000); return; }
      const mine = btController = new AbortController(), epoch = btEpoch.current;
      let remoteScanning = false;
      try {
        const bluetooth = await api('/api/voice-bluetooth', undefined, 12000, mine.signal);
        if (!alive.current || mine.signal.aborted || epoch !== btEpoch.current) return;
        if (!bluetooth.ok) throw Error(bluetooth.error || '无法读取语音蓝牙状态');
        showBt(bluetooth.data); setBtReadError('');
        // 页面重新打开时服务端可能还在搜（或刚搜完）：接着显示，不要变成一个空列表
        // （本页没发起、但服务端正在跑的搜索：当成搜索中，每秒跟进，结束后换成最终结果）
        if (bluetooth.data.waiting) remoteScanning = true;   // 别的页面发起的连接正在等耳机：每秒跟进
        const scan = bluetooth.data.scan;
        if (scan?.running) {
          remoteScanning = true;
          setDevices(scan.devices || []); setSearched(true);
          setScanLive({ elapsed:Math.round(scan.elapsed_s || 0), remote:true });
        } else if (scan && scanLiveRef.current?.remote) {
          setDevices(scan.devices || []); setScanLive(null); setStopping(false);
        }
      } catch (e) {
        if (alive.current && !mine.signal.aborted && epoch === btEpoch.current) {
          setBt(null); setBtReadError(e.message || '语音蓝牙状态读取失败，请重试');
        }
      } finally {
        if (alive.current && btController === mine)
          btTimer = setTimeout(refreshBt, remoteScanning ? 1000 : compState.current === 'installing' ? 2000 : 10000);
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

  // handoff：搜索中点了「配对 / 连接」。服务端在同一个请求里停搜索、接着连接，
  // 所以这时搜索请求还没回来也照样发；running 计数，两个请求都结束才算空闲
  async function bluetooth(action, address, handoff = false) {
    if (running.current && !handoff) return;
    running.current++; btEpoch.current++; setBusy(action); setError(''); setNotice('');
    let poller = null;
    if (action === 'scan') {
      // 边搜边显示：每秒读一次搜索进度，找到一副耳机就马上出现在列表里，直到搜索结束
      setDevices([]); setSearched(true); setScanLive({ elapsed:0 });
      let reading = false, polling = true;
      poller = { stop() { polling = false; clearInterval(this.id); } };
      poller.id = setInterval(async () => {
        if (reading || !alive.current || !polling) return;
        reading = true;
        try {
          const live = await api('/api/voice-bluetooth', undefined, 3000);
          const scan = live?.ok && live.data?.scan;
          // 搜索结束后才回来的这次进度作废：不能用半截列表盖掉最终结果
          if (alive.current && polling && scan?.running) {
            setDevices(scan.devices || []);
            setScanLive({ elapsed:Math.round(scan.elapsed_s || 0) });
          }
        } catch (e) { /* 读不到这一次就等下一秒 */ }
        finally { reading = false; }
      }, 1000);
    } else if (action === 'pair' || action === 'connect') {
      // 板子不主动连耳机（实测会让蓝牙芯片崩溃），服务端等耳机自己连过来：每秒看一次，等的时候提示用户
      let reading = false, polling = true, seen = false;
      poller = { stop() { polling = false; clearInterval(this.id); if (alive.current) setWaiting(false); } };
      poller.id = setInterval(async () => {
        if (reading || !alive.current || !polling) return;
        reading = true;
        try {
          const live = await api('/api/voice-bluetooth', undefined, 3000);
          // 点的时候页面已经先亮出提示（耳机没连着）：服务端开始等之前别把它收回去，看到等过之后再跟着服务端走
          if (!alive.current || !polling || !live?.ok) return;
          if (live.data?.waiting === address) { seen = true; setWaiting(true); }
          else if (seen) setWaiting(false);
        } catch (e) { /* 读不到这一次就等下一秒 */ }
        finally { reading = false; }
      }, 1000);
    }
    try {
      // 服务端：小助手最多 95 秒 + 前后切换收音来源；页面要等得比它久，不然会先报失败、服务端却成功了
      const result = await api('/api/voice-bluetooth', address ? { action, address } : { action }, 140000);
      if (!result.ok) throw Error(result.error || '语音蓝牙操作失败');
      if (!alive.current) return;
      showBt(result.data); setBtReadError('');
      if (action === 'scan') { setDevices(result.data.devices || []); setSearched(true); }
      else if (action === 'disconnect' || action === 'forget') {
        if (action === 'forget') setDevices(rows => rows.filter(d => d.address !== address));
        else setDevices(rows => rows.map(d => d.address === address ? { ...d, connected:false, microphone_ready:false } : d));
        const source = LABELS[result.data.microphone_source];
        setNotice((action === 'forget' ? '已忘记耳机，需要重新搜索配对。'
          : '耳机已断开，配对已保留。要再用时点「连接并使用」，按提示把耳机放回充电仓再取出。')
          + (source ? `当前收音：${source}。` : ''));
        if (result.data.warning) setError(result.data.warning);
      }
      else if (action === 'reboot') {
        setNotice('鸭子几秒后重启，大约 1 分钟后刷新本页。耳机要从充电仓取出才会重新连上鸭子。');
      }
      else if (result.data.paired_only) {
        setNotice('耳机已配对。');                     // pick() 接着发连接，等耳机自己连回来
      }
      else {
        setDevices(rows => rows.map(d => d.address === result.data.configured?.address
          ? { ...d, ...result.data.configured } : d));
        setNotice('通话服务已连接，已选择蓝牙输入。开启监听或复读自测后开始收音。');
      }
      return result.data;
    } catch (e) {
      if (alive.current) {
        if (action === 'scan') setSearched(false);   // 搜索失败不是「搜完了没找到」，别再显示「未搜到」
        if (!(action === 'scan' && handing.current)) setError(e.message || '语音蓝牙操作失败');
      }
    }
    finally {
      if (poller) { poller.stop(); if (alive.current && action === 'scan') { setScanLive(null); setStopping(false); } }
      running.current--;
      // 操作结束马上再读一次状态，别等下一轮 10 秒轮询（连上以后卡片迟迟不出来就是这样）。
      // 搜索中接着连接时，搜索先回来：这时连接还在进行，别把「正在连接」清掉
      if (alive.current && !running.current) { setBusy(''); btKick.current(); }
    }
  }

  // 「停止搜索」：后端只举旗，搜索在 1 秒内收尾，已经搜到的保留在列表里
  async function stopScan() {
    setStopping(true);
    try { await api('/api/voice-bluetooth', { action:'stop-scan' }, 5000); } catch (e) { /* 搜索照样会在 16 秒内结束 */ }
  }

  // 搜索中点「配对并使用」：直接发配对 / 连接，服务端在同一个请求里先停搜索、等它收尾，再连接
  // （不必等满 16 秒，也不会在停搜索和连接之间被别的操作插队）
  async function pick(device) {
    if (handing.current) return;                // 已经在停搜索、准备连接另一副：忽略重复点击
    const action = device.paired ? 'connect' : 'pair';
    const scanning = busy === 'scan' || !!scanLiveRef.current?.remote;
    // 耳机没连着：板子不主动连（新旧固件都会让芯片崩溃），要用户把耳机放回充电仓再取出——一点就提示，不等小助手起来（约 7 秒）
    let data;
    if (!scanning) {
      if (action === 'connect' && !device.connected && !device.microphone_ready && !running.current) setWaiting(true);
      data = await bluetooth(action, device.address);
    } else {
      handing.current = true; setStopping(true);
      // 页面重开前发起的搜索：本页没有它的请求，结束时没人清进度；这里直接收起
      if (scanLiveRef.current?.remote) setScanLive(null);
      try { data = await bluetooth(action, device.address, true); }
      finally { handing.current = false; if (alive.current) setStopping(false); }
    }
    // 配对好了：板子已经断开配对用的连接，紧接着发连接，提示用户放回充电仓再取出，等耳机自己连回来
    if (action === 'pair' && data?.paired_only && alive.current) {
      setWaiting(true);
      await bluetooth('connect', device.address);
    }
  }

  // 装蓝牙录音组件：中控在后台装，这里马上返回，之后靠轮询看结果
  async function installComponent() {
    if (running.current) return;
    running.current++; btEpoch.current++; setBusy('install'); setError(''); setNotice('');
    try {
      const result = await api('/api/voice-components', { action:'install' }, 10000);
      if (!result.ok) throw Error(result.error || '蓝牙录音组件没有开始安装');
      if (!alive.current) return;
      const component = { ...componentOf(bt), ...result.data };
      compState.current = component.state;
      setBt(value => ({ ...value, component }));
    } catch (e) { if (alive.current) setError(e.message || '蓝牙录音组件没有开始安装'); }
    finally {
      running.current--;
      if (alive.current) { setBusy(''); btKick.current(); }
    }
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

  // 服务端在等耳机连过来：本页发起的，或别的页面发起的（这时本页的请求会被「操作正在进行」挡回来）
  const waitingNow = waiting || (!busy && !!bt?.waiting);
  const connected = bt?.configured;
  // 「连上了」只认通话服务（BlueALSA 里有这副耳机的录音端）。耳机进了充电仓、通话服务没了，
  // 芯片有时还报着底层链路连着：那不算连着，「断开连接」也不该能点
  const linkReady = !!connected?.microphone_ready;
  const linkStale = !!connected?.connected && !linkReady;
  // 「已配对的耳机」直接读 BlueZ 的配对记录，不靠搜索（像手机的「我的设备」）；已保存的那副在上面的卡片里
  const paired = (bt?.paired || []).filter(d => d.address !== connected?.address);
  const known = new Set([connected?.address, ...(bt?.paired || []).map(d => d.address)].filter(Boolean));
  // 搜索结果只列还没配对的（「附近可配对的耳机」），已配对的不重复出现
  const nearby = devices.filter(d => !known.has(d.address));
  const component = componentOf(bt);
  const componentReady = component?.state === 'ready';
  const installing = component?.state === 'installing';
  const btBlocked = !!busy || installing;
  const source = audio?.microphone_source === 'bluetooth' && !bt ? '蓝牙耳机（连接状态待确认）'
    : audio?.microphone_source === 'bluetooth' && !linkReady
    ? '蓝牙耳机（没连上，开始收音时会改用板载麦克风）'
    : LABELS[audio?.microphone_source] || '等待确认';
  const level = audio?.microphone_level_dbfs;
  const active = !!audio?.self_test;
  // 连接按钮：搜索中也能点（会先停搜索）；别的操作进行中、自测中、正在停搜索、组件没装好时不能点
  // 搜索中：本页发起的，或页面重开前就在跑、由状态轮询接上的
  const scanning = busy === 'scan' || !!scanLive?.remote;
  const pickBlocked = (btBlocked && busy !== 'scan') || active || stopping || !componentReady;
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
      <p>新耳机：让耳机进入配对模式并靠近鸭子，搜索后点「配对并使用」。配对过的耳机从充电仓取出就会自己连上鸭子。连接并使用后，声音从耳机麦克风输入，继续由鸭子的喇叭播放。</p>
      <div class="microphone-toolbar">
        <button class="btn-dark" disabled=${btBlocked || scanning || active || !componentReady}
          onClick=${() => bluetooth('scan')}>${scanning
            ? `正在搜索…已找到 ${nearby.length} 副${scanLive?.elapsed ? `（${scanLive.elapsed} 秒）` : ''}`
            : '搜索蓝牙耳机'}</button>
        ${scanning ? html`<button class="btn-light" disabled=${stopping} onClick=${stopScan}>${stopping
          ? '正在停止搜索…' : '停止搜索'}</button>` : null}
        <span role="status">${waitingNow ? '等耳机连过来…' : busy === 'reboot' ? '正在准备重启…' : busy === 'pair' ? '正在配对耳机…' : busy === 'connect' ? '正在连接通话麦克风…'
          : busy === 'disconnect' ? '正在断开耳机…' : busy === 'forget' ? '正在移除耳机配对…'
          : !bt ? '连接状态待确认' : btSelected && capture === 'failed' ? (linkReady ? '耳机已连接，录音失败' : '耳机没连上，录音失败')
          : btSelected && capture === 'recovering' ? '正在恢复蓝牙收音…'
          : connected?.microphone_ready ? btSelected && capture === 'active' ? '正在接收蓝牙音频' : '通话服务已连接，等待开启收音'
          : linkStale ? '耳机的通话服务已断开（可能在充电仓里）'
          : connected?.paired ? '耳机已配对，通话麦克风未连接' : '尚未连接蓝牙麦克风'}</span>
      </div>
      ${waitingNow ? html`<p class="microphone-notice" role="status">请把两只耳机放回充电仓、合盖 5 秒，再取出戴上，耳机会自己连上鸭子。</p>` : null}
      ${btReadError ? html`<p role="alert">${btReadError}</p>` : null}
      ${bt?.chip_stuck ? html`<div class="microphone-notice" role="alert">
        <p>鸭子的蓝牙芯片停止响应了，连接耳机、放回充电仓都没用，只能重启鸭子恢复（大约 1 分钟）。重启前请先停止动作并卸力。</p>
        <div class="microphone-toolbar">
          <${TwoStep} label="重启鸭子" ask="确认重启" disabled=${btBlocked || scanning || active}
            onConfirm=${() => bluetooth('reboot')} />
        </div>
      </div>` : null}
      ${installing ? html`<p role="status">正在安装蓝牙录音组件，大约半分钟…</p>` : null}
      ${component && !componentReady && !installing ? html`
        <p>${component.state === 'stopped'
          ? '系统里已经有蓝牙录音组件，但耳机通话麦克风的服务没开。点一下就按耳机麦克风配好并启动，大约半分钟；安装时别让鸭子走路。'
          : '蓝牙录音组件还没装上。不用联网，点一下就装，大约半分钟；安装时别让鸭子走路。'}</p>
        ${component.waiting ? html`<p role="status">${component.waiting}${component.auto ? '。条件满足后会自动安装。' : '。'}</p>` : null}
        ${component.error ? html`<p role="alert">上次安装没成功：${component.error}</p>` : null}
        <div class="microphone-toolbar">
          <button class="btn-dark" disabled=${!!busy} onClick=${installComponent}>${busy === 'install' ? '正在开始安装…'
            : component.error ? '重新安装' : '安装蓝牙录音组件'}</button>
        </div>` : null}
      ${connected ? html`<div class="voice-device-row">
        <div><strong>${connected.name}</strong><p class="num">${linkReady ? '已配对 · 已连接 · 通话服务就绪'
          : connected.paired ? '已配对 · 等待连接' : '已保存的耳机'}</p></div>
        <div class="voice-device-actions">
          <button class="btn-light" disabled=${pickBlocked}
            onClick=${() => pick({ ...connected, paired:true })}>连接并使用</button>
          <button class="btn-light" disabled=${btBlocked || scanning || !linkReady}
            onClick=${() => bluetooth('disconnect', connected.address)}>断开连接</button>
          <${TwoStep} label="忘记耳机" ask="确认忘记" disabled=${btBlocked || scanning}
            onConfirm=${() => bluetooth('forget', connected.address)} />
        </div>
      </div>` : null}
      ${connected ? html`<p>断开会保留配对；忘记后需要重新配对。当前使用蓝牙收音时，会先停止自测并切回板载输入。</p>` : null}
      ${paired.length ? html`<h3 class="voice-list-title">已配对的耳机</h3>
        <ul class="voice-device-list" aria-label="已配对的语音蓝牙耳机">
        ${paired.map(d => html`<li key=${d.address} class="voice-device-row">
          <div><strong>${d.name}</strong><p class="num">${d.address} · ${d.microphone_ready ? '已连接 · 通话服务就绪'
            : d.connected ? '已连接 · 通话服务未就绪' : '未连接'}</p></div>
          <div class="voice-device-actions">
            <button class="btn-light" disabled=${pickBlocked}
              onClick=${() => pick({ ...d, paired:true })}>连接并使用</button>
            <${TwoStep} label="忘记" ask="确认忘记" disabled=${btBlocked || scanning}
              onConfirm=${() => bluetooth('forget', d.address)} />
          </div>
        </li>`)}
        </ul>` : null}
      ${nearby.length ? html`<h3 class="voice-list-title">附近可配对的耳机</h3>
        <ul class="voice-device-list" aria-label="搜索到的语音蓝牙设备">
        ${nearby.map(d => html`<li key=${d.address} class="voice-device-row">
          <div><strong>${d.name}</strong><p class="num">${d.address}</p></div>
          <button class="btn-light" disabled=${pickBlocked}
            onClick=${() => pick(d)}>${d.paired ? '连接并使用' : '配对并使用'}</button>
        </li>`)}
        </ul>` : scanning ? html`<p role="status">正在搜索附近的耳机，找到一副就会显示在这里…</p>`
        : searched && devices.length ? html`<p>附近搜到的耳机都已经配对过，在上面的列表里直接连接。</p>`
        : searched ? html`<p>未搜到支持通话麦克风的耳机。请重新进入配对模式，再搜索一次。</p>` : null}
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
      ${audio?.notice && !audio?.error ? html`<p class="microphone-notice" role="status">${audio.notice}</p>` : null}
    </section>
    ${notice && !audio?.error ? html`<p class="microphone-notice" role="status">${notice}</p>` : null}
    ${(error || readError) ? html`<p role="alert">${error || readError}</p>` : null}
  </div>`;
}
