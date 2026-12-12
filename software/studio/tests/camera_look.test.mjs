import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../web/pad.js',import.meta.url),'utf8');
const hook=source.slice(source.indexOf('function useVpad('),source.indexOf('// 按住才做的按钮'));
function mount(send) {
 const effects=[], cleanups=[], calls=[], events=new Map(), subs=new Set(), listeners=new Set();
 const activity={active:true,subscribe(fn){subs.add(fn);return()=>subs.delete(fn);}};
 const link={cmd:async(t,a)=>{calls.push(a);return send ? send(a) : {ok:true};},whenOpen:async()=>{},on(fn){listeners.add(fn);return()=>listeners.delete(fn);}};
 const window={addEventListener:(n,f)=>events.set(n,f),removeEventListener:n=>events.delete(n)};
 const document={visibilityState:'visible',addEventListener:(n,f)=>events.set(n,f),removeEventListener:n=>events.delete(n)};
 const make=new Function('useState','useRef','useEffect','window','document','performance',`
 const MODE_CN={drive:'drive',head:'head'}; const ZERO={lx:0,ly:0,rx:0,ry:0}, DZ=.1, SEND_MS=100, MODE_HB_MS=1000, MODE_GRACE_MS=800, KEY_STALE_MS=1000;
 let seq=0; const nextSeq=()=>++seq; const isTouch=()=>false; const scrolledRecently=()=>false;
 ${source.slice(source.indexOf('export function cameraLookAxes'),source.indexOf('export function CameraControls')).replace('export ', '')}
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

test('tap sends bounded head intent, never a walking intent',async()=>{
 const x=mount(); await x.vp.lookAt(1,-1);
 const f=x.calls.findLast(c=>c.op==='sticks'); assert.equal(f.mode,'head');
 assert.ok(f.lx>0 && f.lx<=.24);assert.ok(f.ly<0 && f.ly>=-.16);assert.equal(f.rx,0);assert.equal(f.ry,0);
 x.vp.stop();const n=x.calls.length;await new Promise(r=>setTimeout(r,125));assert.equal(x.calls.length,n);x.dispose();
});
test('leaving while mode acknowledgement is pending cannot turn head',async()=>{
 let reply;const x=mount(a=>a.op==='mode'&&a.mode==='head'?new Promise(r=>reply=r):Promise.resolve({ok:true}));
 const request=x.vp.lookAt(1,0);await Promise.resolve();x.leave();reply({ok:true});await request;
 assert.equal(x.calls.some(c=>c.op==='sticks'),false);x.dispose();
});
test('rejected head mode never sends head frames',async()=>{
 const x=mount(a=>Promise.resolve(a.op==='mode'&&a.mode==='head'?{ok:false,reason:'blocked'}:{ok:true}));
 await x.vp.lookAt(1,0);assert.equal(x.calls.some(c=>c.op==='sticks'),false);x.dispose();
});
test('center tap clears held head pose',async()=>{
 const x=mount();await x.vp.lookAt(-1,0);await x.vp.lookAt(0,0);
 assert.equal(x.calls.at(-1).mode,'drive');x.dispose();
});
test('screen taps use displayed coordinates and ignore scroll, cancel and paused video',()=>{
 const ui=readFileSync(new URL('../web/sensors.js',import.meta.url),'utf8');
 const fn=ui.slice(ui.indexOf('function CameraScreen('),ui.indexOf('export function InlineCamera'));
 const events=[];let refs=0;
 const render=new Function('useRef','useState','useEffect','html','window','CustomEvent','CAMERA_STATES',`${fn};return CameraScreen;`)(
 v=>({current:++refs===2?{getBoundingClientRect:()=>({left:100,top:50,width:300,height:400})}:v}),v=>[v,()=>{}],()=>{},(strings,...values)=>({strings,values}),
 {dispatchEvent:e=>events.push(e)},function(type,init){this.type=type;this.detail=init.detail;},{});
 const view=render({connection:{state:'playing',metadata:{rotate:90}},video:{},look:true});
 const [down,cancel,up]=view.values.filter(v=>typeof v==='function');
 const e={pointerId:1,button:0,clientX:370,clientY:90,isPrimary:true};
 down(e);up(e);assert.deepEqual(events[0].detail,{x:.8,y:-.8});
 down(e);up({...e,clientX:300});assert.equal(events.length,1);
 down(e);cancel();up(e);assert.equal(events.length,1);
 refs=0;const stopped=render({connection:{state:'stopped'},video:{},look:true});
 const callbacks=stopped.values.filter(v=>typeof v==='function');callbacks[0](e);callbacks[2](e);assert.equal(events.length,1);
});
