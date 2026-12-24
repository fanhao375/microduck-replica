import 'package:flutter_test/flutter_test.dart';
import 'package:fanduck/robot/media_link.dart';

void main() {
  test('安装角度和用户自己转的加在一起', () {
    expect(MediaLink.turnsOf(0, 0), 0);
    expect(MediaLink.turnsOf(0, 90), 1);
    expect(MediaLink.turnsOf(270, 0), 3);
    expect(MediaLink.turnsOf(270, 90), 0);
    expect(MediaLink.turnsOf(180, 270), 1);
    expect(MediaLink.turnsOf(-90, 0), 3);
  });
}
