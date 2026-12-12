import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../web/pad.js',import.meta.url),'utf8');
const hook=source.slice(source.indexOf('function useVpad('),source.indexOf('// 按住才做的按钮'));
function mount() {
 const effects=[], cleanups=[], calls=[], events=new Map(), subs=new Set(), listeners=new Set();
 const activity={active:true,subscribe(fn){subs.add(fn);return()=>subs.delete(fn);}};
 const link={cmd:async(t,a)=>{calls.push(a);return {ok:true};},whenOpen:async()=>{},on(fn){listeners.add(fn);return()=>listeners.delete(fn);}};
 const window={addEventListener:(n,f)=>events.set(n,f),removeEventListener:n=>events.delete(n)};
 const document={visibilityState:'visible',addEventListener:(n,f)=>events.set(n,f),removeEventListener:n=>events.delete(n)};
 const make=new Function('useState','useRef','useEffect','window','document','performance',`
 const ZERO={lx:0,ly:0,rx:0,ry:0}, DZ=.1, SEND_MS=100, MODE_HB_MS=1000, MODE_GRACE_MS=800, KEY_STALE_MS=1000;
 let seq=0; const nextSeq=()=>++seq; const isTouch=()=>false; const scrolledRecently=()=>false;
 ${hook}; return useVpad;`);
 const vp=make(v=>[typeof v==='function'?v():v,()=>{}],v=>({current:v}),f=>effects.push(f),window,document,performance)({pad:{motion:{},virtual:{}},st:{},link,activity});
 for(const f of effects){const c=f();if(c)cleanups.push(c);}
 const e={button:0,pointerId:1,clientX:0,clientY:0,preventDefault(){},currentTarget:{setPointerCapture(){}}};
 return {vp,calls,activity,events,listeners,press(){vp.stickDown('l',e,40);vp.stickMove('l',{...e,clientY:-30});},release(){vp.stickUp('l',e);},leave(){activity.active=false;for(const f of subs)f({active:false,changed:true},'leave');},dispose(){for(const c of cleanups.reverse())c();}};
}
for(const ending of ['release','leave','blur','disconnect','stop','dispose']) test(`camera pad stops on ${ending}`,async()=>{
 const x=mount();await Promise.resolve();x.press();assert.equal(x.calls.at(-1).op,'sticks');
 if(ending==='blur')x.events.get('blur')();else if(ending==='disconnect')for(const f of x.listeners)f({t:'_status',status:'closed'});else if(ending==='stop')x.vp.stop();else x[ending]();
 const stop=x.calls.findLast(c=>c.op==='stop');assert.ok(stop);assert.ok(stop.seq>x.calls.find(c=>c.op==='sticks').seq);
 const count=x.calls.filter(c=>c.op==='sticks').length;await new Promise(r=>setTimeout(r,125));assert.equal(x.calls.filter(c=>c.op==='sticks').length,count);
 if(ending!=='dispose')x.dispose();
});
test('inactive camera cannot start a gesture',()=>{const x=mount();x.leave();x.press();assert.equal(x.calls.some(c=>c.op==='sticks'),false);x.dispose();});
