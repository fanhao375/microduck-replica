import 'package:flutter_test/flutter_test.dart';
import 'package:fanduck/robot/pad_keys.dart';

Map<String, dynamic> stick(String use) => {'use': use, 'invert': false, 'scale': 1.0, 'deadzone': 0.1};
PadKeysConfig factory({List<String> mods = const []}) => PadKeysConfig.parse({
  'schema': padKeysSchema,
  'modifiers': mods,
  'keys': {
    'south': 'do:ground_pick', 'west': 'do:roulade', 'lb': 'do:kick_left', 'rb': 'do:kick_right', 'dd': 'do:sit_toggle', //
    'rt': 'sys:mouth_chirp', 'dl': 'do:handstand', 'l3': 'do:hop_stable',
  },
  'sticks': {'lx': stick('walk_y'), 'ly': stick('walk_x'), 'rx': stick('walk_yaw'), 'ry': stick('none')},
})!;

void main() {
  void bad(PadKeysConfig c, String part, {bool multi = true}) => expect(
    () => c.validate(const {}, multiKey: multi),
    throwsA(isA<PadKeysError>().having((e) => e.message, 'message', contains(part))),
  );

  test('换键：那个键原来的功能不用了，这个功能原来的键空出来，原来那份不动', () {
    final a = factory();
    final b = a.assign('do:roulade', 'south');
    expect(b.keys['south'], 'do:roulade');
    expect(b.keys.containsKey('west'), false);
    expect(a.keys['south'], 'do:ground_pick');
    expect(a.assign('do:roulade', null).specsOf('do:roulade'), isEmpty);
    b.validate(const {}, multiKey: false);
  });
  test('改摇杆也不动原来那份', () {
    final a = factory();
    final b = a.setStick('ly', 'invert', true);
    expect(b.sticks['ly']!['invert'], true);
    expect(a.sticks['ly']!['invert'], false);
  });
  test('存不了的都拦住', () {
    bad(factory().assign('do:yes', 'r3'), '不能设置');
    bad(factory().assign('do:yes', 'lb+south'), '先在「组合键」里选中 LB');
    bad(factory(mods: ['lb']).assign('sys:slow', 'lb+south'), '一直按住');
    bad(factory(mods: ['rt']).assign('do:yes', 'rt+south'), '一直按住');
    bad(factory().setStick('ly', 'use', 'none'), '走路前后');
    bad(factory().setStick('lx', 'use', 'walk_yaw'), '选了两次');
    final twice = factory().copy()..keys['du'] = 'do:roulade';
    bad(twice, '放了两个键', multi: false);
    twice.validate(const {}, multiKey: true);
    factory(mods: ['lb']).assign('toggle:follow', 'lb+south').validate(const {}, multiKey: false);
  });
  test('整理：拿掉 R3；重复的留主人自己放的', () {
    final c = factory().copy()
      ..keys['r3'] = 'do:yes'
      ..keys['du'] = 'do:hop_stable';
    final (n, notes) = c.normalize(factory(), false, const {});
    expect(n.keys.containsKey('r3'), false);
    expect(n.specsOf('do:hop_stable'), ['du']);
    expect(notes.length, 2);
    expect(c.normalize(factory(), true, const {}).$1.specsOf('do:hop_stable').length, 2);
  });
  test('按手柄定键', () {
    final c = PadCapture();
    expect(c.feed({'south'}, const []), null, reason: '开始时按着的不算');
    expect(c.feed({}, const []), null);
    expect(c.feed({'south'}, const []), 'south');
    final m = PadCapture();
    m.feed({}, const ['lb']);
    expect(m.feed({'lb'}, const ['lb']), null);
    expect(m.feed({'lb', 'south'}, const ['lb']), 'lb+south');
    expect(m.feed({}, const ['lb']), null);
    expect(m.feed({'lb'}, const ['lb']), null);
    expect(m.feed({}, const ['lb']), 'lb');
  });
  test('按键测试说的和设置一样', () {
    final c = factory(mods: ['lb']).assign('do:yes', 'lb+south');
    expect(padWouldDo(c, {'lb', 'south'}, const {'yes': '点头'}), ['LB + A：点头']);
    expect(padWouldDo(c, {'lb'}, const {}).single, contains('松开时做「左脚踢」'));
    expect(padWouldDo(c, {'du'}, const {}), ['十字上：不用']);
  });
  test('实时按键：扳机过半算按下', () {
    expect(padPressed({'buttons': {'south': true, 'east': false}, 'axes': {'lt': 0.6, 'rt': 0.2}}), {'south', 'lt'});
    expect(padPressed(null), isEmpty);
  });
  test('功能表：不重复，苏醒不列', () {
    final ids = padFunctions(factory(), const {'crouch': '深蹲'}, {'yes'}).map((f) => f.id).toList();
    expect(ids.toSet().length, ids.length);
    expect(ids, containsAll(['do:yes', 'toggle:follow', 'do:handstand', 'sys:slow']));
    expect(ids.contains('do:stand_test'), false);
    expect(padFunctions(factory(), const {'stand_test': '苏醒'}, {}).any((f) => f.id == 'do:stand_test'), false);
  });
}
