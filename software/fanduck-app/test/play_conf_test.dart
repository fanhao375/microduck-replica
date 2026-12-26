import 'package:flutter_test/flutter_test.dart';
import 'package:fanduck/robot/play_conf.dart';

PlayView view({Map<String, dynamic> features = const {}, Map<String, dynamic> written = const {}, bool enabled = false}) => PlayView({
  'features': features,
  'switches': {'follow': enabled, 'chorale': null},
  'sections': {
    'follow': {
      'values': {'enabled': enabled, 'target': 'any', 'walk': true, 'duck_stop_m': 0.2, 'person_stop_m': 0.3, 'vx_max': 0.2, ...written},
      'defaults': {'enabled': false, 'target': 'any'},
      'written': {if (enabled) 'enabled': true, ...written},
      'ranges': {'vx_max': [0.05, 0.3], 'person_stop_m': [0.2, 1.0]},
      'live': true,
    },
    'laser': {'values': {'color': 'red', 'walk': true, 'stop_m': 0.12, 'vx_max': 0.25}, 'written': <String, dynamic>{}},
    'idle': {'values': {'enabled': false, 'after_s': 4.0}, 'defaults': {'enabled': false}, 'written': {'after_s': 4.0}},
    'audio': {'values': {'greet': true}},
  },
});

void main() {
  test('存设置时开关照现在的，不会把跟随关掉', () {
    final v = view(enabled: true);
    final sent = v.saveValues('follow', {...v.form('follow'), 'target': 'person'});
    expect(sent['enabled'], true);
    expect(sent['target'], 'person');
    expect(v.resetValues('follow'), {'enabled': true});
    expect(view().resetValues('follow'), <String, dynamic>{});
  });
  test('激光颜色：主程序没报这项能力就不显示、不发', () {
    expect(view().form('laser').containsKey('color'), false);
    expect(view().saveValues('laser', {'color': 'green', 'walk': true}).containsKey('color'), false);
    expect(view(features: {'laser_color': true}).form('laser')['color'], 'red');
  });
  test('加减一步不超范围、没有小数误差', () {
    final v = view();
    final f = playFields['follow']!.last;
    expect(v.bump('follow', f, 0.29, 1), 0.3);
    expect(v.bump('follow', f, 0.3, 1), 0.3);
    expect(v.bump('follow', f, 0.05, -1), 0.05);
    expect(v.bump('follow', f, 0.1, 1), 0.11);
  });
  test('读不到的开关是 null，不说成关；只开了开关不算改过设置', () {
    expect(view().sw('chorale'), null);
    expect(view().sw('follow'), false);
    expect(view().sw('greet'), true);
    expect(view(enabled: true).differs('follow'), false);
    expect(view(written: {'target': 'duck'}).differs('follow'), true);
  });
  test('开东张西望时带上写过的设置', () => expect(view().idleSwitch(true), {'after_s': 4.0, 'enabled': true}));
}
