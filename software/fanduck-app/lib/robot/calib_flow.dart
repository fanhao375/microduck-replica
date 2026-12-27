import 'package:flutter/foundation.dart';

import 'errors.dart';
import 'robot.dart';

/// 标定时一步一步来的那几件事（保存、校准 IMU）共用的：等它变成什么样、断线前留下的状态不算数、换了鸭子就停。
abstract class CalibFlow extends ChangeNotifier {
  final Robot r;
  int _duck;
  bool _wasReady, _dead = false;
  Map<String, dynamic>? _old;

  CalibFlow(this.r) : _duck = r.duckNo, _wasReady = r.studioReady {
    r.addListener(_sync);
  }

  @override
  void dispose() {
    _dead = true;
    r.removeListener(_sync);
    super.dispose();
  }

  bool get dead => _dead;

  void tell() {
    if (!_dead) notifyListeners();
  }

  /// 它报的状态；没连上、刚连回来还没报新的，是 null
  Map<String, dynamic>? get state {
    final st = r.studioState;
    return identical(st, _old) ? null : st;
  }

  void _sync() {
    if (r.duckNo != _duck) {
      _duck = r.duckNo;
      _old = null;
      _wasReady = r.studioReady;
      switched();
    } else {
      final ready = r.studioReady;
      if (_wasReady && !ready) _old = r.studio.state;
      _wasReady = ready;
      changed();
    }
    tell();
  }

  /// 换了一只：前一只的事都不算了
  void switched();

  /// 它报了新的，或者连上、断开了
  void changed() {}

  /// 等到 [ok]，每 0.1 秒看一次；等满 [seconds] 还没有是 false。页面关了、换了鸭子就不等了（抛 superseded）。
  /// App 切到后台时它只发心跳、不报状态：这段不算时间，回来也不认走之前留下的那份
  Future<bool> until(bool Function() ok, num seconds) async {
    final duck = _duck;
    for (var i = 0; i < seconds * 10;) {
      if (r.studio.visible) {
        if (ok()) return true;
        // 它自己 10 秒才再连一次，做到一半等不了那么久
        if (i % 20 == 19 && const {'off', 'unreachable'}.contains(r.studio.status)) r.studio.open();
        i++;
      } else {
        _old = r.studio.state;
      }
      await Future<void>.delayed(const Duration(milliseconds: 100));
      if (_dead || duck != r.duckNo) throw QError('superseded');
    }
    return ok();
  }
}

/// 做不下去了：告诉人为什么
class CalibStop implements Exception {
  final String say;
  const CalibStop(this.say);
}

Map<String, dynamic>? asMap(dynamic v) => v is Map ? Map<String, dynamic>.from(v) : null;
