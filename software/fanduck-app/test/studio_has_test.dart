import 'package:flutter_test/flutter_test.dart';
import 'package:fanduck/robot/studio_link.dart';

void main() {
  test('第一次问「有没有这个接口」也会有回音', () async {
    final s = StudioLink();
    expect(await s.has('/api/play').timeout(const Duration(seconds: 8)), isFalse);
    expect(await s.has('/api/play').timeout(const Duration(seconds: 8)), isFalse);
  });
}
