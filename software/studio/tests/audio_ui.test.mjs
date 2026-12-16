import test from 'node:test';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import { audioLabel, rhythmLabel } from '../web/audio-ui-state.js';
import * as audioUI from '../web/audio-ui-state.js';

test('listening state is explicit so R3 clicks are observable', () => {
  assert.equal(audioLabel({available:true,listening:false}), '监听已关闭');
  assert.equal(audioLabel({available:true,listening:true}), '正在听你说话');
  assert.equal(audioLabel({available:true,listening:true,music:true}), '正在听音乐和提问');
  assert.equal(audioLabel({available:false}), '语音服务未连接');
});
test('uncertain or stale music does not display an invented beat or genre', () => {
  assert.equal(rhythmLabel({confidence:0,bpm:120,feel:'lively',age:0}), '等待清晰节拍');
  assert.equal(rhythmLabel({confidence:.9,bpm:120,feel:'lively',age:.8}), '等待清晰节拍');
  assert.equal(rhythmLabel({confidence:.9,bpm:120,feel:'lively',age:.02}), '轻快 · 120 BPM');
  assert.equal(rhythmLabel({confidence:.9,bpm:100,feel:'sway',age:.02}), '摇摆 · 100 BPM');
});
test('standalone music distinguishes waiting for stable beats from actual motion', () => {
  const motion = {state:'idle_motion', idle_kind:'music', idle_phase:'waiting'};
  assert.equal(audioUI.musicMotionLabel?.(motion), '等待稳定节拍');
  assert.equal(audioUI.musicMotionLabel?.({...motion, idle_phase:'moving'}), '随乐律动中');
  assert.equal(audioUI.musicMotionLabel?.({...motion, idle_phase:'waiting'}), '等待稳定节拍');
  assert.equal(audioUI.musicMotionLabel?.({...motion, idle_phase:null}), '等待稳定节拍');
});
test('music phase labels leave ordinary recording and lively status labels alone', () => {
  assert.equal(audioUI.musicMotionLabel?.({state:'recording', idle_kind:'music', idle_phase:'moving'}), null);
  assert.equal(audioUI.musicMotionLabel?.({state:'idle_motion', idle_kind:'lively'}), null);
  assert.equal(audioUI.musicMotionLabel?.({state:'idle'}), null);
});

let sequence = 0;
async function mount(status) {
  const nodes = [], calls = [], effects = [], cleanups = [];
  const activity = {active:true, subscribe:() => () => {}};
  const link = {status:'open', cmd:async (_, args) => {calls.push(args); return {ok:true};}};
  globalThis.__audioHarness = {
    html:(strings, ...values) => {const node = {strings, values}; nodes.push(node); return node;},
    useEffect:fn => effects.push(fn), useRef:value => ({current:value}),
    useState:value => [value, () => {}],
  };
  let source = await readFile(new URL('../web/audio-interaction.js', import.meta.url), 'utf8');
  source = source.replace(/import \{ html, useEffect, useRef, useState \} from [^;]+;/,
    'const {html, useEffect, useRef, useState} = globalThis.__audioHarness;');
  source = source.replace("'./audio-ui-state.js'", JSON.stringify(new URL('../web/audio-ui-state.js', import.meta.url).href));
  const {AudioInteraction} = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}#${sequence++}`);
  AudioInteraction({pad:{audio:status}, link, activity});
  for (const effect of effects) {const cleanup = effect(); if (cleanup) cleanups.push(cleanup);}
  return {calls, activity, link,
    text:nodes.map(n => n.strings.join('')).join('\n'),
    control:name => nodes.find(n => n.strings.join('').includes(`data-audio="${name}"`))?.values.find(v => typeof v === 'function'),
    dispose:() => cleanups.forEach(fn => fn()),
  };
}

test('echo and denoise remain interactive while music owns capture switches', async () => {
  const x = await mount({available:true, echo:false, denoise:'high'});
  try {
    assert.doesNotMatch(x.text, /data-audio="(?:music|listening)"/);
    await x.control('echo')();
    await x.control('denoise')({target:{value:'moderate'}});
    assert.deepEqual(x.calls, [{op:'audio',echo:true},{op:'audio',denoise:'moderate'}]);
  } finally {x.dispose();}
});

test('older audio service hides unsupported echo and denoise controls', async () => {
  const x = await mount({available:true, listening:false, music:false});
  try {assert.equal(x.control('echo'),undefined); assert.equal(x.control('denoise'),undefined);}
  finally {x.dispose();}
});

test('inactive or disconnected page sends no audio configuration', async () => {
  const x = await mount({available:true, echo:false, denoise:'high'});
  try {
    x.activity.active=false; await x.control('echo')();
    x.activity.active=true; x.link.status='closed';
    await x.control('denoise')({target:{value:'off'}});
    assert.deepEqual(x.calls,[]);
  } finally {x.dispose();}
});
