import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';

import 'harness.dart';

/// 一只托在手里能歪来歪去的假鸭子：一秒报十次重力。时间是它自己的钟，测试不用真等。
class TiltDuck {
  final WidgetTester t;
  final FakeRobot r;
  TiltDuck(this.t, this.r);

  double clock = 100;

  /// 歪 [tilt] 度，往 [dir]（0 前、90 左、180 后、-90 右）
  static List<double> lean(double tilt, double dir) {
    final a = tilt * math.pi / 180, d = dir * math.pi / 180;
    return [math.sin(a) * math.cos(d), math.sin(a) * math.sin(d), -math.cos(a)];
  }

  void _one(double tilt, double dir) {
    clock += 0.1;
    r.studio.push({...?r.studio.state, 't': 'state', 'gravity': lean(tilt, dir), 'joints_age_ms': 12, 'state_t_ns': (clock * 1e9).round()});
  }

  /// 停在那儿 [seconds] 秒
  Future<void> hold(double seconds, {double tilt = 0, double dir = 0}) async {
    for (var i = 0; i < seconds * 10; i++) {
      _one(tilt, dir);
      await t.pump(const Duration(milliseconds: 20));
    }
  }

  /// 从端平歪过去，[seconds] 秒到位
  Future<void> leanTo(double tilt, double dir, {double from = 0, double seconds = 0.5}) async {
    final n = (seconds * 10).round();
    for (var i = 1; i <= n; i++) {
      _one(from + (tilt - from) * i / n, dir);
      await t.pump(const Duration(milliseconds: 20));
    }
  }

  /// 端平一下，歪过去停够，再端平
  Future<void> doStep(double dir, {double tilt = 18, double seconds = 1.4}) async {
    await hold(0.8);
    await leanTo(tilt, dir);
    await hold(seconds, tilt: tilt, dir: dir);
    await leanTo(0, dir, from: tilt);
  }
}

/// 站好了、IMU 也报着的样子。[verified]：安装方向存过
Map<String, dynamic> imuFrame({String mode = 'motion', bool verified = true, Map<String, dynamic>? job, Map<String, dynamic> more = const {}}) => {
  't': 'imu',
  'mode': mode,
  'source': 'bus',
  'mount': {'quat': [1.0, 0.0, 0.0, 0.0], 'verified': verified},
  'reader': {'state': 'streaming', 'errors': 0},
  'redo': {'active': false},
  'coarse_sampling': {'available': true, 'hold_ready': true, 'live_verify': false},
  'job': job,
  ...more,
};
