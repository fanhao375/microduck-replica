import test from 'node:test';
import assert from 'node:assert/strict';
import { setLocale, loadCatalog } from '../web/i18n/core.js';
import { calloutsOf, factory } from '../web/pad-keys-logic.js';
import { wiiVersion, WiiLegend, wiiStageHint } from '../web/wii.js';

const legacy = { device: { name: 'Microduck Wii Remote' } };
const current = { device: { name: 'Microduck Wii Remote v2' }, axes: { ly: -.1 } };
const text = v => Array.isArray(v) ? v.map(text).join(' ') : v?.props ? text(v.props.children) : String(v ?? '');

test('only recognized, unmodified Wii adapters get physical button instructions', () => {
  assert.equal(wiiVersion(legacy), 1);
  assert.equal(wiiVersion(current), 2);
  for (const live of [null, { device: { name: 'Xbox' } }, { ...current, mapping_custom: true },
    { ...current, mapping_unknown: true }, { ...current, state: 'waiting' }]) {
    assert.equal(wiiVersion(live), 0);
    assert.equal(wiiStageHint(live, 'holding'), '');
  }
  assert.match(wiiStageHint(legacy, 'limp'), /B.*＋/);
  assert.match(wiiStageHint(current, 'sitting'), /站起来/);
  assert.doesNotMatch(wiiStageHint(current, 'sitting'), /−/);
});

test('Wii v2 mirrors initial travel and uses live bindings instead of old roller defaults', () => {
  const cfg = factory();
  const view = () => text(WiiLegend({ live: current, callouts: calloutsOf(cfg) }));
  assert.match(view(), /倒立/);
  assert.match(view(), /跳跃/);
  cfg.keys.dl = 'do:crouch';
  assert.doesNotMatch(view(), /倒立/);
  assert.match(view(), /深蹲/);
  const mirror = text(WiiLegend({ live: current }));
  assert.match(mirror, /10%/);
  assert.match(mirror, /LT/);
  assert.doesNotMatch(mirror, /− \/ Home/);
  const old = text(WiiLegend({ live: legacy }));
  assert.match(old, /− \/ Home/);
  assert.doesNotMatch(old, /LT|10%|B \+ −/);
});

test('the mirror keeps the emergency button and localizes guidance for both adapters', async () => {
  let fired = 0;
  const stop = { onPointerDown: () => fired++ };
  function findButton(v) {
    if (Array.isArray(v)) return v.map(findButton).find(Boolean);
    if (v?.type === 'button') return v;
    if (v?.props) return findButton(v.props.children);
  }
  for (const locale of ['en', 'ru']) {
    await loadCatalog(locale);
    setLocale(locale);
    for (const live of [legacy, current]) {
      const legend = WiiLegend({ live, stop });
      const button = findButton(legend);
      assert.match(text(button), /Home/);
      button.props.onPointerDown();
      assert.doesNotMatch(text(legend), /[\u3400-\u9fff]/u);
      const settings = text(WiiLegend({ live, callouts: calloutsOf(factory(), {}, { compact: false }) }));
      assert.doesNotMatch(settings, /[\u3400-\u9fff]/u);
      if (live === current) assert.match(settings, /3/);
      for (const posture of ['limp','holding','policy','walking','sitting']) {
        assert.doesNotMatch(wiiStageHint(live, posture), /[\u3400-\u9fff]/u);
      }
    }
  }
  assert.equal(fired, 4);
});
