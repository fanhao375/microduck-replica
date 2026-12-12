import { t as tr } from './i18n/core.js';
// Inline overview diagnostics. Visibility requests cached snapshots, never UART ownership.
import {html, useState, useEffect, useRef} from './i18n/ui.js';
import {ServoMonitor, ImuHealth} from './communication-health.js';

export function RuntimeDiagnostics({st, sv, imu, link, active = false, live = false,
  summaryLive = live && st?.robotd_ok !== false, svElapsed = 0, imuElapsed = 0}) {
  const [open, setOpen] = useState(false), [tab, setTab] = useState('servos');
  const [selected, setSelected] = useState(null);
  const [inView, setInView] = useState(false);
  const [visible, setVisible] = useState(document.visibilityState === 'visible');
  const box = useRef(null);
  useEffect(() => {
    const visibility = () => setVisible(document.visibilityState === 'visible');
    document.addEventListener('visibilitychange', visibility);
    let observer;
    const measure = () => { const r=box.current?.getBoundingClientRect();setInView(!!r && r.bottom>0 && r.top<innerHeight); };
    if (typeof IntersectionObserver === 'function') {
      observer = new IntersectionObserver(entries => setInView(entries.some(e=>e.isIntersecting)));
      observer.observe(box.current);
    } else {
      measure();window.addEventListener('scroll', measure, {passive:true});window.addEventListener('resize', measure);
    }
    return () => {observer?.disconnect();document.removeEventListener('visibilitychange',visibility);
      window.removeEventListener('scroll',measure);window.removeEventListener('resize',measure);};
  }, []);
  useEffect(() => {
    link.setDiagnosticsVisible?.(!!(open && active && inView && visible));
    return () => link.setDiagnosticsVisible?.(false);
  }, [open, active, inView, visible, link]);
  const imuWord=({ok:tr('正常'),unverified:tr('方向待确认'),frozen:tr('读数冻住'),missing:tr('未读到')})[st?.imu?.status] || tr('待确认');
  return html`<section class="board runtime-diagnostics" id="runtime-diagnostics" aria-label="诊断信息" ref=${box}>
    <button type="button" class="runtime-diag-toggle" data-diagnostics-toggle aria-expanded=${open} onClick=${()=>setOpen(!open)}>
      <span class="runtime-diag-title"><b>诊断信息</b><small>舵机与 IMU · 只读查看</small></span>
      <span class=${'runtime-diag-summary'+(summaryLive?'':' stale')}>
        <span>舵机 <b>${summaryLive?st?.servos?.online ?? '—':'—'} / ${st?.servos?.total ?? 15}</b></span>
        <span>IMU <b>${summaryLive?imuWord:live?tr('数据未更新'):tr('等待连接')}</b></span>
      </span><span class="runtime-diag-expand">${open?tr('收起'):tr('展开详情')} ${open?'▴':'▾'}</span>
    </button>
    ${open ? html`<div class="runtime-diag-body">
      <div class="runtime-diag-toolbar"><div class="comm-view-tabs" role="tablist" aria-label="诊断类型">
        <button role="tab" aria-selected=${tab==='servos'} onClick=${()=>setTab('servos')}>舵机诊断</button>
        <button role="tab" aria-selected=${tab==='imu'} onClick=${()=>setTab('imu')}>IMU 诊断</button>
      </div><a href=${tab==='servos'?'#/servos':'#/imu'}>${tab==='servos'?tr('前往舵机校准'):tr('前往 IMU 标定')} →</a></div>
      ${tab==='servos' ? html`<div class="runtime-diag-servos">
        <${ServoMonitor} sv=${sv} selected=${selected} onSelect=${setSelected} live=${live} elapsed=${svElapsed} />
      </div>` : html`<${ImuHealth} imu=${imu} live=${live} elapsed=${imuElapsed} />`}
    </div>`:null}
  </section>`;
}
