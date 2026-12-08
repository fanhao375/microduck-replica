// 「手柄 → 按键设置」页（web/pad-keys.js）的纯计算：校验和 padd / pad_keys.py 一样、互换、按手柄抓键（含组合）、
// 按键测试的说明、图上的引线文字。  node --test tests/pad_keys_ui_unit.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';

const ui = await import(new URL('../web/pad-keys-logic.js', import.meta.url));
const clone = (x) => JSON.parse(JSON.stringify(x));

test('factory settings are today plus handstand and hop, R3 free, and validate', () => {
  const f = ui.factory();
  assert.equal(ui.validate(f), f);
  assert.equal(f.keys.dl, 'do:handstand');
  assert.equal(f.keys.l3, 'do:hop_stable');
  assert.equal(f.keys.r3, undefined);
  assert.deepEqual(Object.keys(f.keys).sort(), ['dd', 'dl', 'dr', 'du', 'east', 'l3', 'lb', 'lt', 'north', 'rb', 'rt', 'south', 'west']);
  assert.equal(f.keys.south, 'do:ground_pick');
  assert.deepEqual(ui.AXES.map((a) => f.sticks[a].use), ['walk_y', 'walk_x', 'walk_yaw', 'none']);
});

test('the same rules as padd: locked keys, duplicates, combos, modifiers, sticks', () => {
  const bad = (mut, re) => { const c = ui.factory(); mut(c); assert.throws(() => ui.validate(c), re); };
  bad((c) => { c.keys.start = 'do:yes'; }, /锁定/);
  bad((c) => { c.modifiers = ['lb']; c.keys['lb+select'] = 'do:yes'; }, /锁定/);
  bad((c) => { c.modifiers = ['select']; }, /锁定/);
  bad((c) => { c.keys.south = 'do:kick_left'; }, /两个键/);
  bad((c) => { c.keys['lb+south'] = 'do:yes'; }, /没有设成修饰键/);
  bad((c) => { c.modifiers = ['rb']; c.keys['rb+south'] = 'sys:slow'; }, /组合键/);
  bad((c) => { c.modifiers = ['lt']; c.keys['lt+south'] = 'do:yes'; }, /修饰键/);
  bad((c) => { c.sticks.ly.use = 'head_pitch'; }, /走路前后/);
  bad((c) => { c.sticks.ry.use = 'walk_x'; }, /两个摇杆轴/);
  bad((c) => { c.sticks.lx.scale = 0; }, /最大速度/);
  bad((c) => { c.sticks.lx.deadzone = 0.7; }, /死区/);
  bad((c) => { c.extra = 1; }, /不认识/);
  const ok = ui.factory(); ok.modifiers = ['lb', 'rb']; ok.keys['lb+rb'] = 'toggle:laser_track'; ok.keys['lb+south'] = 'do:yes';
  ui.validate(ok);
  assert.deepEqual(ui.modifiersInUse(ok), ['lb']);
});

test('assign swaps or clears the function already on that key', () => {
  const f = ui.factory();
  const swapped = ui.assign(f, 'do:roulade', 'south');
  assert.equal(swapped.keys.south, 'do:roulade');
  assert.equal(swapped.keys.west, 'do:ground_pick');
  const cleared = ui.assign(f, 'do:roulade', 'south', false);
  assert.equal(cleared.keys.south, 'do:roulade');
  assert.equal(cleared.keys.west, undefined);
  assert.equal(ui.specOf(cleared, 'do:ground_pick'), null);
  const off = ui.assign(f, 'sys:reboot', null);
  assert.equal(off.keys.dr, undefined);
  const placed = ui.assign(f, 'toggle:follow', 'du', true);           // 跟随原来没键：十字上原来的功能改成不用
  assert.equal(placed.keys.du, 'toggle:follow');
  assert.equal(ui.specOf(placed, 'sys:walk_roller'), null);
  ui.validate(placed);
});

test('capture: a plain key, a combo with a held modifier, a modifier tapped alone', () => {
  const mods = ['lb'];
  const fresh = () => { const st = {}; assert.equal(ui.captureStep(st, new Set(), mods), null); return st; };
  let st = fresh();
  assert.equal(ui.captureStep(st, new Set(['south']), mods)?.spec, 'south');
  st = fresh();
  assert.equal(ui.captureStep(st, new Set(['lb']), mods), null);
  assert.equal(ui.captureStep(st, new Set(['lb', 'south']), mods)?.spec, 'lb+south');
  st = fresh();
  assert.equal(ui.captureStep(st, new Set(['lb']), mods), null);
  assert.equal(ui.captureStep(st, new Set([]), mods)?.spec, 'lb');
  st = {};
  ui.captureStep(st, new Set(), []);
  assert.equal(ui.captureStep(st, new Set(['lb']), [])?.spec, 'lb', 'LB 不是修饰键时按下就定');
  // 点「改」时已经按着的键：先松开再按才算
  st = {};
  assert.equal(ui.captureStep(st, new Set(['south']), mods), null);
  assert.equal(ui.captureStep(st, new Set(['south']), mods), null);
  assert.equal(ui.captureStep(st, new Set(), mods), null);
  assert.equal(ui.captureStep(st, new Set(['south']), mods)?.spec, 'south');
});

test('pressed keys and what the duck would do in the key test', () => {
  const c = ui.factory(); c.modifiers = ['lb']; c.keys['lb+south'] = 'toggle:laser_track';
  const pressed = ui.pressedOf({ buttons: { south: true, lb: true, select: false }, axes: { lt: 0.7, ly: 0.8 } });
  assert.deepEqual([...pressed].sort(), ['lb', 'lt', 'south']);
  const lines = ui.wouldDo(c, pressed, { ly: 0.8 });
  assert.ok(lines.includes('LB + A：追激光'), lines.join('|'));
  assert.ok(lines.some((l) => l.startsWith('LT：张嘴 + 一直')), lines.join('|'));
  assert.ok(lines.some((l) => l.includes('左摇杆 上下') && l.includes('走路前后')), lines.join('|'));
  assert.deepEqual(ui.wouldDo(c, new Set(['lb']), {}), ['LB（修饰键）：再按别的键是组合；直接松开做「踢左脚」']);
  assert.deepEqual(ui.wouldDo(c, new Set(['start']), {}), ['Start：进 / 出模型接管']);
});

test('callouts name every key, the locked two, and the sticks', () => {
  const c = ui.factory(); c.modifiers = ['lb']; c.keys['lb+south'] = 'do:yes'; 
  const out = ui.calloutsOf(c, { handstand: '倒立（新名字）' });
  assert.equal(out.dl.text, '倒立（新名字）');
  assert.match(out.lb.text, /修饰×1/);
  assert.deepEqual(out.r3, { text: '不用', mark: 'off' });
  assert.equal(out.start.mark, 'lock');
  assert.match(out.ls.text, /↕走路前后/);
  const rows = ui.functionRows(c, [{ skill: 'crouch', name: '深蹲' }]);
  assert.ok(rows.some((r) => r.id === 'do:crouch' && r.group === '动作'));
  assert.ok(rows.some((r) => r.id === 'toggle:chorale_accept' && r.group === '开关'));
  assert.ok(rows.some((r) => r.id === 'do:sit_toggle' && r.group === '系统'));
  assert.ok(!rows.some((r) => r.id.includes('start')));
});

test('official emotions have their own group, all 13 even without the actions list', () => {
  assert.deepEqual(Object.keys(ui.EMOTION_CN), ['sad', 'devastated', 'curious', 'mmh', 'yes', 'yes_fast', 'no', 'defiant', 'angry', 'mock',
    'excited', 'impatient', 'laugh']);
  const c = ui.factory(); c.keys.dl = 'do:devastated';
  const rows = ui.functionRows(c, []);
  const em = rows.filter((r) => r.group === '情绪');
  assert.equal(em.length, 13);
  assert.ok(em.every((r) => r.kind === 'press' && r.id.startsWith('do:')));
  assert.equal(em.find((r) => r.id === 'do:yes_fast').label, '爽快答应');
  assert.ok(!rows.some((r) => r.id === 'do:play_dead'));
  assert.ok(rows.some((r) => r.id === 'do:handstand' && r.group === '动作'));
  // 动作页给的名字也认（标了 emotion 的进「情绪」）
  const named = ui.functionRows(c, [{ skill: 'sad', name: '难过', emotion: true }, { skill: 'crouch', name: '深蹲' }]);
  assert.equal(named.find((r) => r.id === 'do:sad').group, '情绪');
  assert.equal(named.find((r) => r.id === 'do:crouch').group, '动作');
  assert.equal(ui.validate(c), c);
  assert.equal(ui.functionLabel('do:devastated'), '委屈');
  assert.deepEqual(ui.calloutsOf(c).dl, { text: '委屈', mark: null });
});
