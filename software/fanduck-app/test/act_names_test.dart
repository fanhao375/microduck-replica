import 'package:fanduck/robot/act_names.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('认得的代号换成中文，写法不同也认得', () {
    expect(actTitle('roulade', 'roulade'), '前滚翻');
    expect(actTitle('hop_stable', null), '跳跃');
    expect(actTitle('curious', 'curious'), '好奇');
    expect(actTitle('Shuffle Dance v2', null), '拖步舞');
    expect(actTitle('MyWaveHello', null), '挥手打招呼');
    expect(actTitle('wave-policy.onnx', null), '挥手');
    expect(actTitle('xyz', 'my_bow_3'), '鞠躬');
  });
  test('自己有中文名的不动', () => expect(actTitle('扭屁股', 'twist'), '扭屁股'));
  test('不认得的不猜', () {
    expect(actTitle('my_custom_action_from_ssh_config', 'my_custom_action_from_ssh_config'), isNull);
    expect(actTitle('stop_dance_now', null), isNull);
    expect(actTitle('my_action_v2', null), isNull);
    expect(actTitle(null, null), isNull);
  });
}
