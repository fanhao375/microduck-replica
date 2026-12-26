import 'package:flutter/services.dart';

/// 做好一步响一声、震一下：两只手都抱着它的时候看不了屏幕。
abstract final class Beep {
  static const _ch = MethodChannel('fanduck/beep');
  static void _play(String what) => _ch.invokeMethod<void>(what).then((_) {}, onError: (_) {});

  /// 这一步好了，接着下一步
  static void step() {
    HapticFeedback.mediumImpact();
    _play('step');
  }

  /// 全好了
  static void done() {
    HapticFeedback.heavyImpact();
    _play('done');
  }

  /// 做反了、没做成
  static void wrong() {
    HapticFeedback.vibrate();
    _play('wrong');
  }
}
