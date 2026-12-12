import { t as tr } from './i18n/core.js';
import {html,useState} from './i18n/ui.js';
export function ShutdownButton({api,onNotice,compact=false}){
 const [busy,setBusy]=useState(false),[scheduled,setScheduled]=useState(false),[message,setMessage]=useState('');
 const shutdown=async()=>{
  if(busy||scheduled||!confirm(tr('确定安全关机？请先放稳或扶住鸭子，关机会卸力。收到确认后等待至少20秒再断电。')))return;
  setBusy(true);setMessage('');
  try{const r=await api('/api/maintenance',{op:'shutdown',confirmed:true},50000);if(!r.ok)throw Error(r.error||tr('关机未确认'));setScheduled(true);const text=tr('关机已安排，请等待至少20秒、确认设备停止运行后再断电。');setMessage(text);onNotice?.(text);}
  catch(e){const text=e instanceof TypeError||e.name==='AbortError'?tr('连接中断，未收到关机回执。请查看主板运行状态，确认系统已停止后再断电。'):e.message||tr('关机未确认，请检查连接');setMessage(text);onNotice?.(text,true);}
  finally{setBusy(false);}
 };
 return html`<span style="display:inline-flex;flex-shrink:0"><button type="button" class="shutdown-button" style="flex-shrink:0;white-space:nowrap;border:1px solid #b8bec8;border-radius:10px;padding:8px 10px;font:inherit;font-size:13px;line-height:20px;background:#f5f6f8;color:#283241;cursor:pointer" disabled=${busy||scheduled} onClick=${shutdown} aria-label="安全关机：卸力并关闭鸭子">${busy?tr('关机中…'):scheduled?tr('已安排关机'):compact?tr('关机'):tr('安全关机')}</button>${message&&!onNotice?html`<span role="status" style="position:fixed;left:16px;right:16px;bottom:20px;z-index:9999;margin:auto;max-width:520px;padding:12px;border-radius:12px;background:#252a32;color:white;white-space:normal">${tr(message)}</span>`:null}</span>`;
}
