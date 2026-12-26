import 'package:fanduck/robot/calib_zero.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:flutter_test/flutter_test.dart';

import 'pages/case.dart';
import 'pages/cases_wizard.dart';
import 'pages/data.dart';
import 'support/fake_imu.dart';
import 'support/harness.dart';

// 调零位、校准 IMU 两页上的键：什么时候点了马上动，什么时候先问。怎么调在 calib_zero_test、imu_run_test。

bool relaxed(FakeRobot r) => r.studio.cmds.any((c) => c.startsWith('relax'));
Finder get ask => has('卸力？');

void main() {
  appTest('倒数、写零位的时候点「卸力」：马上软，不先问（问的工夫它就上劲了）', (t) async {
    late ZeroDesk d;
    final r = await pumpApp(t, userPhone, page: () => const CalibZeroPage(guided: true), tweak: (r) => d = zeroDesk(r));
    await settle(t);
    await tapOn(t, tx('卸力'));
    await settle(t);
    expect((ask.evaluate().length, relaxed(r)), (1, false), reason: '没在倒数：照旧先问一句');
    await tapOn(t, tx('取消'));
    await settle(t);
    d
      ..doing = 'zero';
    r.changed();
    await t.pump(const Duration(milliseconds: 100));
    await tapOn(t, tx('卸力'));
    expect(ask, findsNothing);
    expect(relaxed(r), true);
    d.doing = null;
    await done(t, r);
  });

  appTest('三处都调好了才卸力的：不用先解开，直接能去保存；想重调哪处再解开', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const CalibZeroPage(guided: true), tweak: (r) {
      zeroDesk(r, done: ZeroPart.values.toSet(), latched: true, rows: (rows) {
        for (final x in rows) {
          x['torque'] = 0;
        }
      });
      r.studio.state!['servo_session']['holding'] = 0;
    });
    await settle(t);
    expect(tx('三处都调好了'), findsOneWidget);
    expect(has('有的地方是软的'), findsOneWidget);
    await tapOn(t, has('右腿'));
    await settle(t);
    expect(tx('接着摆'), findsOneWidget);
    await done(t, r);
  });

  appTest('卸力了、可还有舵机硬着：先说这个，不说调好了', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const CalibZeroPage(guided: true), tweak: (r) => zeroDesk(r, done: ZeroPart.values.toSet(), latched: true));
    await settle(t);
    expect(has('还有舵机硬着'), findsOneWidget);
    expect(tx('三处都调好了'), findsNothing);
    await done(t, r);
  });

  appTest('电脑版开着演示时点「接着调」：说清要先去那边交还，不能像键坏了', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const CalibZeroPage(guided: true), tweak: (r) {
      zeroDesk(r, mine: false);
      r.studio.state!['servo_session']['port'] = '演示（没接舵机）';
    });
    await settle(t);
    await tapOn(t, tx('接着调'));
    await settle(t);
    expect(has('电脑版正开着演示'), findsOneWidget);
    await done(t, r);
  });

  appTest('调到一半登录失效：给「去登录」，不一直说正在连', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const CalibZeroPage(guided: true), tweak: (r) => zeroDesk(r, done: {ZeroPart.left}));
    r.studio.status = 'unreachable';
    r.changed();
    await settle(t);
    expect(has('正在连'), findsOneWidget);
    r.studio.status = 'login';
    r.changed();
    await settle(t);
    expect(has('正在连'), findsNothing);
    expect(has('登录'), findsWidgets);
    await done(t, r);
  });

  for (final (name, posture) in [('抱着它做到一半', null), ('它在手里自己走起来了', 'policy')]) {
    appTest('校准 IMU，$name：点「卸力」马上软', (t) async {
      final r = await pumpApp(t, userPhone, page: () => const ImuRunPage(), tweak: (r) {
        fullRobot(r);
        r.studio.state!.addAll({'posture': 'holding', 'imu': {'status': 'ok', 'source': 'bus'}, 'guard': {'max_joint_error_deg': 1.2}});
        putFrame(r, 'imu', imuFrame());
      });
      await settle(t);
      await tapOn(t, tx('卸力'));
      await settle(t);
      expect(ask, findsOneWidget, reason: '还没开始，它站在桌上：先问');
      await tapOn(t, tx('取消'));
      await settle(t);
      await tapOn(t, tx('开始'));
      final d = TiltDuck(t, r);
      await d.hold(3.4);
      if (posture != null) {
        r.studio.push({...r.studio.state!, 't': 'state', 'posture': posture});
        r.changed();
        await t.pump(const Duration(milliseconds: 100));
        expect(has('放回桌上扶住'), findsOneWidget);
      }
      expect(relaxed(r), false);
      await tapOn(t, tx('卸力'));
      expect(ask, findsNothing);
      expect(relaxed(r), true);
      await done(t, r);
    });
  }
}
