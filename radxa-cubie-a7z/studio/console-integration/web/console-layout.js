import {html, useEffect, useRef, useState} from './vendor/preact-htm.module.js';
import {Icon} from './console-icons.js';
import {PAGES, SEARCH, routeInfo} from './console-routes.js';

const GROUPS = [
  ['日常使用', ['overview','remote','vision','speech']],
  ['设备配置', ['gamepad','models','hardware']],
  ['系统维护', ['health','settings']],
];
const num = (value, suffix='', digits=null) => Number.isFinite(value) ? `${digits===null?value:value.toFixed(digits)}${suffix}` : '—';

function Search({close}) {
  const [query,setQuery] = useState('');
  const [index,setIndex] = useState(0);
  const ref = useRef(null);
  const clean = text => text.toLowerCase().replace(/[-\s]/g, '');
  const terms = query.trim().split(/\s+/).map(clean);
  const results = SEARCH.filter(({title,label,keywords}) =>
    terms.every(term => clean(title + label + keywords).includes(term)));
  useEffect(() => {
    const dialog = ref.current;
    const trigger = document.querySelector('.console-search-trigger');
    dialog.show();
    dialog.querySelector('input').focus();
    return () => {
      dialog.close();
      if (document.activeElement === document.body) trigger?.focus({preventScroll:true});
    };
  }, []);
  useEffect(() => {
    ref.current.querySelector('[aria-selected=true]')?.scrollIntoView({block:'nearest'});
  }, [index,query]);
  const keys = event => {
    if (event.isComposing || !results.length) return;
    if (event.key === 'Enter') {
      event.preventDefault();
      location.hash = '#' + results[index].path;
      close();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      setIndex((index + (event.key === 'ArrowDown' ? 1 : -1) + results.length) % results.length);
    }
  };
  return html`<div class="studio-search-layer">
    <button class="studio-dismiss" aria-label="收起功能搜索" onClick=${close}/>
    <dialog ref=${ref} class="console-search" aria-label="查找功能" onCancel=${close}>
    <div class="console-search-head"><h2>查找功能</h2>
      <button class="console-icon-button" aria-label="关闭搜索" onClick=${close}>×</button></div>
    <input type="text" role="combobox" aria-autocomplete="list" aria-expanded="true" aria-controls="feature-results"
      aria-activedescendant=${results.length ? 'feature-'+index : undefined}
      value=${query} placeholder="搜索摇杆、降噪、舵机…" aria-label="搜索页面与功能"
      onKeyDown=${keys} onInput=${e=>{setQuery(e.target.value);setIndex(0);}} />
    <div id="feature-results" role="listbox" class="console-search-results">
      ${results.map(({path,label,title,icon},i)=>html`<a key=${path} id=${'feature-'+i} role="option"
        aria-selected=${i===index ? 'true':'false'} href=${'#'+path} onClick=${close}>
        <${Icon} name=${icon} size=${17}/>${label}<small>${title}</small></a>`)}
    </div>
    ${results.length ? null : html`<p role="status">没有匹配项，试试设备名或动作名称。</p>`}
  </dialog></div>`;
}

function Navigation({disabled, area, close, device, open, live}) {
  return html`<aside inert=${disabled} id="studio-menu" class="console-sidebar" onClick=${e=>{if(e.target.closest('a')) close();}}>
    <a href="#/overview" class="console-brand" aria-label="Microduck Studio 首页">
      <svg viewBox="0 0 42 42" aria-hidden="true">
        <rect width="42" height="42" rx="13" fill="#99ebd1"/>
        <path d="M6 21c6 3 10 1 12-1a8 8 0 1 1 12 1c3 4 2 12-10 12C11 33 7 28 6 21" fill="#123c3d"/>
        <path d="M31 15l6 3-6 2Z" fill="#d17a15"/><circle cx="26" cy="14" r="1.65" fill="white"/>
      </svg><span><b>Microduck</b><small>STUDIO</small></span>
    </a>
    <div class="console-device"><i class=${open&&live?'online':''}/>
      <div><strong>${device || '智能鸭'}</strong><small>${!open?'等待连接':live?'设备在线':'等待有效回读'}</small></div></div>
    <nav aria-label="主导航">${GROUPS.map(([name,ids])=>html`<div class="console-nav-group" key=${name}>
      <p>${name}</p>${ids.map(id=>html`<a key=${id} href=${'#'+PAGES[id].items[0][0]}
        aria-current=${id===area?'page':undefined}><${Icon} name=${PAGES[id].icon} size=${18}/>${PAGES[id].title}</a>`)}
    </div>`)}</nav>
  </aside>`;
}

function MobileNav({disabled, area, menu, toggle}) {
  return html`<nav inert=${disabled} class="console-mobile-nav" aria-label="手机常用导航">
    ${Object.entries(PAGES).filter(([,p])=>p.mobile).map(([id,p])=>html`<a key=${id}
      href=${'#'+p.items[0][0]} aria-current=${area===id?'page':undefined}>
      <${Icon} name=${p.icon} size=${20}/>${p.mobile}</a>`)}
    <button aria-controls="studio-menu" aria-expanded=${menu} class=${!PAGES[area].mobile?'selected':''}
      onClick=${toggle}><${Icon} name="menu" size=${20}/>更多</button>
  </nav>`;
}

export function ConsoleLayout({route, duck, st, live, open, emergency, children}) {
  const info = routeInfo(route), [menu,setMenu] = useState(false), [search,setSearch] = useState(false);
  const tabs = PAGES[info.area].items;
  const toggle = () => {setSearch(false);setMenu(v=>!v);};
  useEffect(()=>{setMenu(false);setSearch(false);},[route]);
  useEffect(()=>{
    const key = e=>{
      if ((e.metaKey||e.ctrlKey) && e.key.toLowerCase()==='k' && !e.repeat) {
        e.preventDefault();
        if (document.querySelector('dialog[open]:not(.console-search)')) return;
        setMenu(false);
        setSearch(v=>!v);
      }
      if (e.key==='Escape') { setMenu(false); setSearch(false); }
    };
    window.addEventListener('keydown',key);
    return ()=>window.removeEventListener('keydown',key);
  },[]);
  const mode = st?.servo_session ? '设备维护' : !live ? '等待读回' :
    ({motion:'运动模式',commissioning:'标定模式',read_only:'只读模式'}[st?.mode] || '等待读回');
  return html`<div class=${'console-frame'+(menu?' console-menu-open':'')} data-area=${info.area}>
    ${menu ? html`<button class="console-scrim" aria-label="收起菜单" onClick=${toggle} />` : null}
    <${Navigation} disabled=${search} area=${info.area} close=${()=>setMenu(false)} device=${duck?.label} open=${open} live=${live}/>
    <div class="console-workspace">
      <header class="console-toolbar">
        <div class="console-breadcrumb">
          <button class="console-icon-button" aria-label="展开或收起菜单" aria-expanded=${menu}
            aria-controls="studio-menu" onClick=${toggle}><${Icon} name="menu" size=${19}/></button>
          <h1>${info.title}</h1>
        </div>
        <div class="console-tools">
          <button class="console-search-trigger" aria-label="打开功能搜索" onClick=${()=>{setMenu(false);setSearch(v=>!v);}}>
            <${Icon} name="search" size=${16}/><span>查找功能</span><kbd>${/Mac|iPhone|iPad/.test(globalThis.navigator?.platform)?'⌘':'Ctrl'} K</kbd>
          </button>${emergency}
        </div>
      </header>
      <main inert=${search} class=${'console-main'+(info.route==='/sensing/camera'?' console-camera-main':'')}>
        ${tabs.length>1 ? html`<nav class="studio-tabs" aria-label=${info.title+'分类'}>
          ${tabs.map(([path,label,icon])=>html`<a key=${path} href=${'#'+path} aria-current=${path===info.route?'page':undefined}>
            <${Icon} name=${icon} size=${16}/>${label}</a>`)}
        </nav>` : null}
        ${children}
      </main>
    </div>
    <${MobileNav} disabled=${search} area=${info.area} menu=${menu} toggle=${toggle}/>
    <footer class="console-statusbar" aria-label="设备状态">
      <span><${Icon} name="power" size=${12}/>动力 <b>${!open||!live?'未知':st?.estop?.state==='confirmed'?'已卸力':live?({holding:'保持',policy:'保持',walking:'保持',homing:'上力中',limp:'已卸力'}[st?.posture]||'待确认'):'未知'}</b></span>
      <span><${Icon} name="device" size=${12}/>舵机 <b>${live?`${st?.servos?.online??'—'}/${st?.servos?.total??'—'}`:'—'}</b></span>
      <span><${Icon} name="imu" size=${12}/>IMU <b>${live?({ok:'正常',unverified:'待验证',frozen:'冻结',missing:'未连接'}[st?.imu?.status]||'—'):'—'}</b></span>
      <span class="console-optional"><${Icon} name="activity" size=${12}/>采集 <b>${live?num(st?.loop?.hz,' Hz',1):'—'}</b></span>
      <span class="console-optional"><${Icon} name="thermometer" size=${12}/>温度 <b>${live?num(st?.cpu?.c,'°C'):'—'}</b></span>
      <a href="#/settings/battery"><${Icon} name="battery" size=${12}/>${live?num(st?.battery?.pct,'%'):'—'}</a>
      <span class="console-status-end">${mode}</span>
    </footer>
    ${search?html`<${Search} close=${()=>setSearch(false)}/>`:null}
  </div>`;
}
