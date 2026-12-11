// 「手柄 → 按键设置」页（web/pad-keys.js）的纯计算：校验和 padd / pad_keys.py 一样、互换、按手柄抓键（含组合）、
// 按键测试的说明、图上的引线文字；R3 留给语音、整理 padd 自带的重复键、选了就换、multi_key。  node --test tests/pad_keys_ui_unit.mjs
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

test('callouts name every key, the locked two, the voice key and the sticks', () => {
  const c = ui.factory(); c.modifiers = ['lb']; c.keys['lb+south'] = 'do:yes'; 
  const out = ui.calloutsOf(c, { handstand: '倒立（新名字）' });
  assert.equal(out.dl.text, '倒立（新名字）');
  assert.match(out.lb.text, /修饰×1/);
  assert.deepEqual(out.r3, { text: '语音（duck-echo）', mark: 'lock' });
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

test('R3 is the voice key: never bindable, shown as locked', () => {
  assert.ok(!ui.BIND_KEYS.includes('r3'));
  assert.deepEqual(ui.BIND_KEYS, ui.KEYS.filter((k) => k !== 'r3'));
  assert.deepEqual(ui.VOICE_KEYS, ['r3']);
  assert.ok(ui.LOCKED.some((l) => l.key === 'r3' && l.does.includes('语音')));
  const c = ui.factory(); c.keys.r3 = 'do:hop_stable'; delete c.keys.l3;
  assert.throws(() => ui.validate(c), /语音键/);
  const m = ui.factory(); m.modifiers = ['lb']; m.keys['lb+r3'] = 'do:yes';
  assert.throws(() => ui.validate(m), /语音键/);
  assert.throws(() => ui.validate(c, {}, true), /语音键/);                  // multi_key 不放宽这一条
});

test('normalize: an old 动作-page binding plus the factory D-pad left / L3 no longer blocks saving', () => {
  // padd 还没有设置文件时（legacy）：旧「动作」页把 RB 绑成跳跃、A 绑成倒立，出厂又在 L3 / 十字左放了同样两个
  const legacy = ui.factory();
  Object.assign(legacy.keys, { rb: 'do:hop_stable', south: 'do:handstand' });
  assert.throws(() => ui.validate(legacy), /两个键/);
  const { cfg, notes } = ui.normalize(legacy, {});
  assert.equal(ui.validate(cfg), cfg);
  assert.equal(cfg.keys.rb, 'do:hop_stable'); assert.equal(cfg.keys.l3, undefined);        // 留主人自己放的（不在出厂位置的）
  assert.equal(cfg.keys.south, 'do:handstand'); assert.equal(cfg.keys.dl, undefined);
  assert.deepEqual(notes, ['「倒立」原来在 A 和 十字左 上，留下 A，十字左 改成不用', '「跳跃」原来在 RB 和 L3 上，留下 RB，L3 改成不用']);
  const both = ui.factory(); both.keys.dr = 'do:handstand'; delete both.keys.dl; both.keys.du = 'do:handstand';  // 都不在出厂位置：留键表靠前的
  assert.equal(ui.normalize(both).cfg.keys.du, 'do:handstand'); assert.equal(ui.normalize(both).cfg.keys.dr, undefined);
  const r3 = ui.factory(); r3.keys.r3 = 'do:roulade'; delete r3.keys.west;
  assert.deepEqual(ui.normalize(r3).notes, ['R3 原来是「前滚翻」，改成不用（R3 是语音键）']);
  assert.equal(ui.normalize(r3).cfg.keys.r3, undefined);
  assert.deepEqual(ui.normalize(ui.factory()).notes, []);                 // 出厂的不用整理
  assert.deepEqual(legacy.keys.l3, 'do:hop_stable');                       // 不改传进来的那份
});

test('replaceKey: picking a key just replaces (old function → 不用, the function leaves its old key), with a one-line note', () => {
  const c = ui.factory();
  const a = ui.replaceKey(c, 'toggle:laser_track', 'l3', {});
  assert.equal(a.cfg.keys.l3, 'toggle:laser_track');
  assert.ok(!Object.values(a.cfg.keys).includes('do:hop_stable'));
  assert.equal(a.text, 'L3 原来是「跳跃」，已换成「追激光」');
  const b = ui.replaceKey(a.cfg, 'toggle:laser_track', 'dl', {});
  assert.equal(b.cfg.keys.dl, 'toggle:laser_track'); assert.equal(b.cfg.keys.l3, undefined);
  assert.equal(b.text, '十字左 原来是「倒立」，已换成「追激光」；L3 改成不用');
  const r = ui.replaceKey(c, 'do:roulade', 'south', {});
  assert.deepEqual([r.cfg.keys.south, r.cfg.keys.west], ['do:roulade', undefined]);
  assert.equal(r.text, 'A 原来是「捡东西」，已换成「前滚翻」；X 改成不用');
  assert.equal(ui.validate(r.cfg), r.cfg);
  const off = ui.replaceKey(c, 'do:roulade', null, {});
  assert.equal(off.cfg.keys.west, undefined);
  assert.equal(off.text, '「前滚翻」改成不用（X 空出来了）');
  assert.equal(ui.replaceKey(c, 'toggle:follow', 'lb+south', {}).text, '「跟随」→ LB + A');      // 空着的键：直接放
});

test('multiKey (padd lists multi_key): one function on several keys is allowed, only R3 is still tidied away', () => {
  const legacy = ui.factory();
  Object.assign(legacy.keys, { rb: 'do:hop_stable', south: 'do:handstand', r3: 'do:roulade' }); delete legacy.keys.west;
  assert.throws(() => ui.validate(legacy), /两个键/);
  assert.throws(() => ui.validate(legacy, {}, true), /语音键/);
  const { cfg, notes } = ui.normalize(legacy, {}, true);
  assert.equal(cfg.keys.rb, 'do:hop_stable'); assert.equal(cfg.keys.l3, 'do:hop_stable');      // 两个键都留着
  assert.equal(cfg.keys.south, 'do:handstand'); assert.equal(cfg.keys.dl, 'do:handstand');
  assert.equal(cfg.keys.r3, undefined);                                    // R3 照样是语音键
  assert.deepEqual(notes, ['R3 原来是「前滚翻」，改成不用（R3 是语音键）']);
  assert.equal(ui.validate(cfg, {}, true), cfg);
  assert.throws(() => ui.validate(cfg), /两个键/);                          // control.68：照旧拦
  const combo = clone(cfg); combo.modifiers = ['lb']; combo.keys['lb+south'] = 'sys:slow';
  assert.throws(() => ui.validate(combo, {}, true), /组合键/);               // 别的规则不变
  assert.deepEqual(ui.normalize(ui.factory(), {}, true).notes, []);
});
