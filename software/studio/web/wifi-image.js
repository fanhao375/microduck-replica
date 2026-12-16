import { html, useEffect, useRef, useState } from './vendor/preact-htm.module.js';

function failure(code) {
  switch (code) {
    case 'idle': return '未重启。无法确认动作已停止且舵机已卸力。请检查设备状态后重试。无需重新上传固件。';
    case 'compatibility': return '新系统的标定配置不兼容。当前系统和数据已保留。';
    case 'capacity': return '系统镜像大于备用分区，请选择更小的兼容镜像。';
    case 'login': return '请先设置网页登录密码，登录后再试。';
    case 'busy': return '另一项写入或检查正在进行，请稍后刷新分区状态。';
    case 'size': return '请选择有效的 .duck 固件包，压缩镜像上限为 6 GiB。';
    case 'signature': return '签名无效。请使用为这只鸭子签名的固件包。';
    case 'space': return '当前分区空间不足。存放固件后还需要 512 MiB 可用空间。';
    case 'checksum': return '校验和不匹配。请检查文件并重新上传。';
    case 'stale': return '备用系统已更改，请刷新分区状态。';
    default: return '操作未完成。请检查连接并刷新分区状态。';
  }
}

function request(url, csrf, body, progress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', url);
    xhr.withCredentials = true;
    xhr.responseType = 'json';
    xhr.timeout = progress ? 0 : 30000;
    xhr.setRequestHeader('X-CSRF', csrf);
    if (progress) {
      xhr.upload.onprogress = event => progress(Math.floor(100 * event.loaded / body.size));
      xhr.upload.onload = () => progress(100);
    }
    xhr.onload = () => xhr.status === 200 && xhr.response?.ok ? resolve(xhr.response)
      : reject(new Error(failure(xhr.response?.error)));
    xhr.onerror = xhr.onabort = xhr.ontimeout = () => reject(new Error(failure()));
    xhr.send(body);
  });
}

export function WifiImage({ csrf, blocked, onWriting }) {
  const [available, setAvailable] = useState(false), [slots, setSlots] = useState(null);
  const [file, setFile] = useState(null), [busy, setBusy] = useState(false);
  const [percent, setPercent] = useState(null), [error, setError] = useState('');
  const [clean, setClean] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const input = useRef(null), lock = useRef(false);
  const base = location.protocol + '//' + location.hostname + ':8445';
  const locked = !csrf || csrf === 'dev' || csrf === 'open';
  const switching = slots && slots.active !== slots.default;
  const target = slots?.active === 'A' ? 'B' : 'A';

  async function run(op, body) {
    if (lock.current || locked) return;
    lock.current = true;
    setBusy(true); setError('');
    try {
      if (op !== 'status') onWriting(true);
      if (op === 'stage') setPercent(0);
      if (op === 'restart') {
        await request(base + '/restart', csrf, slots.pending.digest);
        setRestarting(true);
      } else {
        const path = op === 'stage' && slots?.clean_install && clean ? 'stage-clean'
          : op === 'activate' && slots.pending.clean ? 'activate-clean' : op;
        const result = await request(base + '/' + path, csrf, body, op === 'stage' ? setPercent : null);
        if (op === 'stage') {
          setSlots({ ...slots, pending: result });
          setFile(null);
        } else setSlots(result);
      }
    } catch (reason) {
      setError(reason.message);
      if (op !== 'restart') setSlots(null);
      if (op === 'stage') setFile(null);
    } finally {
      if (op === 'stage' || op === 'status') setClean(false);
      if (op !== 'status') onWriting(false);
      lock.current = false;
      setBusy(false); setPercent(null);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 4000);
    // Probe without cookies or a CSRF token. Stock boards have no image service.
    fetch(base + '/capability', { credentials: 'omit', cache: 'no-store', signal: controller.signal })
      .then(r => r.ok ? r.json() : null).then(result => {
        if (controller.signal.aborted || result?.protocol !== 'duck-ota-v1') return;
        setAvailable(true);
        if (!locked) run('status');
      }).catch(() => {}).finally(() => clearTimeout(timeout));
    return () => { clearTimeout(timeout); controller.abort(); };
  }, [csrf]);

  useEffect(() => {
    if (percent === null) return;
    const warn = event => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [percent !== null]);

  if (!available) return null;
  const disabled = busy || blocked || restarting || locked;
  function choose(event) {
    const image = event.target.files?.[0];
    event.target.value = '';
    if (!image) return;
    const valid = /\.duck$/i.test(image.name) && image.size > 145 && image.size <= 6 * 1024 ** 3 + 145;
    setError(valid ? '' : failure('size'));
    setFile(valid ? image : null);
  }
  return html`<section class="update-offer" data-wifi-image style="overflow-wrap:anywhere">
    <h3>${'通过 Wi-Fi 刷机'}</h3>
    <p>${'请先备份设置，停止动作并卸力。写入会覆盖备用分区。Wi-Fi、配对、Studio 设置和兼容的标定数据保存在独立的数据分区。'}</p>
    ${locked ? html`<p>${failure('login')}</p>` : null}
    ${blocked && !locked ? html`<p role="status">${'请先检查下方的软件更新状态，等待更新或恢复完成。'}</p>` : null}
    ${slots ? html`<p>${`当前分区 ${slots.active}，下次启动分区 ${slots.default}`}</p>` : null}
    ${!switching ? html`
      ${slots?.clean_install ? html`
        <label><input type="checkbox" data-clean autocomplete="off" disabled=${disabled}
          checked=${clean} onChange=${event => setClean(event.target.checked)} />
          ${'全新安装，不沿用当前设置'}</label>
        <p>${clean ? '将使用新的设置。重启后连接鸭子热点并设置 Studio 密码，重新配对和标定。旧数据仍保留在 DATA。' : '默认保留 Wi-Fi、Studio 密码、配对和兼容的标定。更新后请重新登录。'}</p>` : null}
      <div class="update-actions">
        <input type="file" ref=${input} accept=".duck" style="display:none" onChange=${choose} />
        <button type="button" disabled=${disabled || !slots} onClick=${() => input.current.click()}>${'选择 .duck 固件包'}</button>
        <button type="button" class="primary" data-stage disabled=${disabled || !slots || !file}
          onClick=${() => confirm(clean && slots?.clean_install ? `确认在分区 ${target} 全新安装？新系统将使用出厂设置。`
            : `确认覆盖分区 ${target}？请保持供电并勿关闭本页。`) && run('stage', file)}>${'上传并校验'}</button>
      </div>
      ${file ? html`<p>${file.name} · ${Math.ceil(file.size / 1024 ** 2)} MiB</p>` : null}
      ${percent !== null ? html`<p role="status">${percent < 100 ? `正在上传 ${percent}%` : '正在写入并校验，请勿断电。'}</p>
        <progress max="100" value=${percent < 100 ? percent : undefined} />` : null}
      ${slots?.pending?.clean && !busy ? html`<p><strong>${'全新安装，不沿用当前设置'}</strong></p>` : null}
      ${slots?.pending && !busy ? html`<p>${`分区 ${slots.pending.slot} 已校验。系统分区 SHA-256`}<br/><code>${slots.pending.digest}</code></p>` : null}
    ` : null}
    ${error ? html`<p role="alert">${error}</p>` : null}
    ${restarting ? html`<p role="status">${'正在重启，约一分钟后请刷新页面。'}</p>` : html`
      <div class="update-actions">
        ${!locked ? html`<button type="button" disabled=${busy} onClick=${() => run('status')}>${'刷新分区状态'}</button>` : null}
        ${!switching && slots?.pending ? html`<button type="button" data-activate disabled=${disabled || !!file}
          onClick=${() => confirm(slots.pending.clean ? `下次从分区 ${slots.pending.slot} 启动并使用出厂设置？不会自动回退。`
            : `下次从分区 ${slots.pending.slot} 启动？启动失败不会自动回退。`) && run('activate', slots.pending.digest)}>${'选择新系统'}</button>` : null}
        ${switching && slots.pending ? html`<button type="button" class="primary" data-restart disabled=${disabled}
          onClick=${() => confirm('请确认已停止动作并卸力。现在重启鸭子？') && run('restart')}>${'重启鸭子'}</button>` : null}
      </div>`}
  </section>`;
}
