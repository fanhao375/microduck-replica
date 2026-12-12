import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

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
