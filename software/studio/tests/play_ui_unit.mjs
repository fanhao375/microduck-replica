// 「玩法」页的纯计算：表单 ↔ 要发给 /api/play 的这一段设置。  node --test tests/play_ui_unit.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';

const ui = await import(new URL('../web/play.js', import.meta.url));
const actions = await import(new URL('../web/actions.js', import.meta.url));

const follow = {
  values: { enabled: true, target: 'any', walk: true, duck_stop_m: 0.2, person_stop_m: 0.3, vx_max: 0.2 },
  written: { enabled: true },
  defaults: { enabled: false, target: 'any', walk: true, duck_stop_m: 0.2, person_stop_m: 0.3, vx_max: 0.2 },
  ranges: { target: ['any', 'duck', 'person'], duck_stop_m: [0.15, 0.6], person_stop_m: [0.2, 1.0], vx_max: [0.05, 0.3] },
};

test('a section form round-trips and keeps the switch it does not show', () => {
  const form = ui.playForm('follow', follow);
  assert.equal(form.person_stop_m, '0.3');
  const sent = ui.playValues('follow', { ...form, target: 'person', person_stop_m: '0.5' }, follow);
  assert.deepEqual(sent, { ok: true, values: { target: 'person', walk: true, person_stop_m: 0.5, duck_stop_m: 0.2, vx_max: 0.2, enabled: true } });
});

test('out-of-range and empty numbers are refused with the field named', () => {
  const form = ui.playForm('follow', follow);
  for (const bad of ['', '2', 'abc', '0.1']) {
    const r = ui.playValues('follow', { ...form, person_stop_m: bad }, follow);
    assert.equal(r.ok, false, bad);
    assert.match(r.reason, /离人保持多远/);
  }
});

test('restore-default keeps a switch that is on and otherwise sends nothing', () => {
  assert.deepEqual(ui.resetValues('follow', follow), { enabled: true });
  assert.deepEqual(ui.resetValues('follow', { ...follow, values: { ...follow.values, enabled: false } }), {});
  assert.deepEqual(ui.resetValues('laser', { values: { walk: false }, defaults: { walk: true } }), {});
  assert.equal(ui.differsFromDefault('follow', follow), false, 'only the switch is written');
  assert.equal(ui.differsFromDefault('follow', { ...follow, written: { enabled: true, target: 'duck' } }), true);
});

test('every editable field is a real key with a range from the backend', () => {
  const keys = { laser: ['color', 'walk', 'stop_m', 'vx_max'], follow: ['target', 'walk', 'person_stop_m', 'duck_stop_m', 'vx_max'],
    autonomous: ['pad_idle_s'], idle: ['after_s'], camera_ae: ['max_exposure_lines', 'max_digital_gain'] };
  for (const [section, fields] of Object.entries(ui.FIELDS)) {
    assert.deepEqual(fields.map((f) => f.k).sort(), keys[section].sort(), section);
  }
});

test('the handstand KP field: blank or the walk P means "same as walking", otherwise 1-32', () => {
  const kp = { walk_p: 5, min: 1, max: 32 };
  assert.deepEqual(actions.kpForm(kp, ''), { ok: true, p: null });
  assert.deepEqual(actions.kpForm(kp, '5'), { ok: true, p: null });
  assert.deepEqual(actions.kpForm(kp, '16'), { ok: true, p: 16 });
  for (const bad of ['0', '33', '1.5', 'x']) assert.equal(actions.kpForm(kp, bad).ok, false, bad);
});

// ---- 激光颜色 / 摄像头曝光上限 ----
const laser = {
  values: { color: 'red', walk: true, stop_m: 0.12, vx_max: 0.25 }, written: {},
  defaults: { color: 'red', walk: true, stop_m: 0.12, vx_max: 0.25 },
  ranges: { color: ['red', 'green', 'any'], stop_m: [0.1, 0.6], vx_max: [0.05, 0.3] },
};

test('the laser colour is offered and sent only where the driver reports laser_color', () => {
  assert.deepEqual(ui.fieldsOf('laser', {}).map((f) => f.k), ['walk', 'stop_m', 'vx_max']);
  assert.deepEqual(ui.fieldsOf('laser', { laser_color: true }).map((f) => f.k), ['color', 'walk', 'stop_m', 'vx_max']);
  const old = ui.playValues('laser', ui.playForm('laser', laser, {}), laser, {});
  assert.equal('color' in old.values, false, 'an older driver is never sent a colour');
  const form = { ...ui.playForm('laser', laser, { laser_color: true }), color: 'green' };
  assert.equal(ui.playValues('laser', form, laser, { laser_color: true }).values.color, 'green');
});

test('a switch shows what robotd said, the pending target while in flight, and the pad snapshot only as a fallback', () => {
  const view = { switches: { laser_track: true, autonomous: null } };
  assert.equal(ui.switchOn('laser_track', view, { laser_track: false }, {}), true, 'robotd wins over a stale snapshot');
  assert.equal(ui.switchOn('autonomous', view, { autonomous: true }, {}), true, 'unknown → the snapshot');
  assert.equal(ui.switchOn('laser_track', view, {}, { laser_track: false }), false, 'in flight → the target');
  assert.equal(ui.switchOn('follow', null, {}, {}), false);
});

test('camera shutter lines must be whole lines in range', () => {
  const ae = { values: { max_exposure_lines: 1700, max_digital_gain: 16 }, written: {},
    defaults: { max_exposure_lines: 1700, max_digital_gain: 16 }, ranges: { max_exposure_lines: [600, 1760], max_digital_gain: [1, 64] } };
  const form = ui.playForm('camera_ae', ae, { camera_ae: true });
  assert.deepEqual(ui.playValues('camera_ae', { ...form, max_exposure_lines: '1760' }, ae, {}).values,
    { max_exposure_lines: 1760, max_digital_gain: 16 });
  for (const bad of ['1700.5', '2000', '500']) assert.equal(ui.playValues('camera_ae', { ...form, max_exposure_lines: bad }, ae, {}).ok, false, bad);
});
