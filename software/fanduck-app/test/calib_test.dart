import 'dart:async';

import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/calib_zero.dart';
import 'package:fanduck/ui/home_states.dart' show okToStand;
import 'package:fanduck/ui/me_hw_pad.dart' show PadEstopPage;
import 'package:fanduck/ui/me_pages.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/data.dart';
import 'pages/runner.dart';
import 'support/harness.dart';

Case c(CalibTab tab, [void Function(FakeRobot r)? tweak, String scene = 'standing']) =>
    Case('t', tab: HomeTab.calib, calib: tab, scene: scene, tweak: tweak ?? fullRobot);

String toast(WidgetTester t) => find.descendant(of: find.byType(SnackBar), matching: find.byType(Text)).evaluate().map((e) => (e.widget as Text).data).join('|');

void main() {
  appTest('总览每一行去哪', (t) async {
    final r = await openCase(t, c(CalibTab.overview), userPhone, 1);
    final nav = NavState.of(r);
    await tapOn(t, tx('舵机零位'));
    expect(nav.calib, CalibTab.servo);
    expect(tx('回零位'), findsOneWidget, reason: '点进来就是列表');
    expect(tx('左髋转向'), findsOneWidget);
    nav.go(HomeTab.calib, calib: CalibTab.overview);
    await settle(t);
    // 做好的去看看好不好；还没做的，点一下直接去做
    for (final (name, page) in [('IMU 方向', ImuRunPage), ('保存', CalibSavePage), ('手柄', PadPage), ('急停', PadEstopPage)]) {
      await tapOn(t, tx(name));
      await settle(t);
      expect(find.byType(page), findsOneWidget, reason: name);
      Navigator.of(t.element(find.byType(page))).pop();
      await settle(t);
      await t.pump(const Duration(milliseconds: 500));
      expect(find.byType(page), findsNothing, reason: name);
    }
    await tapOn(t, tx('走几步试试'));
    expect(nav.tab, HomeTab.remote);
    await done(t, r);
  });

  appTest('叫它站起来：没存好的不让，没保存的先问', (t) async {
    final r = await openCase(t, c(CalibTab.overview), userPhone, 1);
    final commit = r.studio.state!['commit'] = <String, dynamic>{
      'dirty': true,
      'dirty_why': ['舵机零位记录比上次成功写入新'],
      'job': {
        'phase': 'failed',
        'detail': {'files_restored': false},
      },
    };
    final at = t.element(find.byType(Scaffold).first);
    bool? ok;
    Future<void> ask() async {
      ok = null;
      unawaited(okToStand(at).then((x) => ok = x));
      await settle(t);
    }

    await ask();
    expect(tx('标定没存好，先别让它站'), findsOneWidget);
    await tapOn(t, tx('知道了'));
    await settle(t);
    expect(ok, false);
    commit.remove('job');
    await ask();
    expect(tx('调好的零位还没保存'), findsOneWidget);
    await tapOn(t, tx('照样站'));
    await settle(t);
    expect(ok, true);
    await ask();
    await tapOn(t, tx('去保存'));
    await settle(t);
    expect(ok, false);
    expect(find.byType(CalibSavePage), findsOneWidget);
    Navigator.of(t.element(find.byType(CalibSavePage))).pop();
    await settle(t);
    commit['dirty'] = false;
    commit['dirty_why'] = <String>[];
    await ask();
    expect(ok, true);
    await done(t, r);
  });

  appTest('测距开关', (t) async {
    final sent = <Object?>[];
    var power = 'on';
    var wait = Completer<void>();
    dynamic answer;
    final r = await openCase(t, c(CalibTab.tof, (r) {
      fullRobot(r);
      r.studio.replies['/api/tof'] = (_) => tof(power: power);
      r.studio.replies['POST /api/sensors/power'] = (j) async {
        sent.add(j);
        await wait.future;
        return answer ?? {'ok': true, 'power': {'tof': power}};
      };
    }), userPhone, 1);
    Switch sw() => t.widget<Switch>(find.byType(Switch));
    expect(sw().value, true);
    await tapOn(t, find.byType(Switch));
    expect(find.byType(BottomSheet), findsNothing);
    expect(find.byType(Switch), findsNothing);
    power = 'off';
    wait.complete();
    await settle(t);
    print('关了以后：${sent.last} ${sw().value} ${find.byType(SnackBar).evaluate().length} 条提示');
    expect(sw().value, false);
    expect(tx('开机也不会自己打开'), findsOneWidget);
    // 再打开：找的时候转圈，中途不跳回去
    wait = Completer();
    await tapOn(t, find.byType(Switch));
    expect(tx('正在找，要等一会儿'), findsOneWidget);
    power = 'on';
    wait.complete();
    await t.pump();
    expect(sw().value, true);
    for (var i = 0; i < 12; i++) {
      await t.pump(const Duration(milliseconds: 100));
      expect(sw().value, true, reason: '第 $i 下');
    }
    expect(has('有东西'), findsOneWidget);
    // 没找到
    wait = Completer()..complete();
    power = 'off';
    await tapOn(t, find.byType(Switch));
    await settle(t);
    answer = StudioResponse(200, {'ok': false, 'error': '没扫到距离传感器（I2C 0x29 没有回应），服务没有打开'});
    await tapOn(t, find.byType(Switch));
    await settle(t);
    print('没找到：${toast(t)} ${sw().value}');
    expect(sw().value, false);
    await done(t, r);
  });

  appTest('摄像头开关', (t) async {
    final sent = <Object?>[];
    var power = 'on';
    dynamic answer;
    final r = await openCase(t, c(CalibTab.camera, (r) {
      fullRobot(r);
      r.studio.replies['/api/camera'] = (_) => camera(power: power);
      r.studio.replies['POST /api/sensors/power'] = (j) {
        sent.add(j);
        return answer ?? {'ok': true, 'power': {'camera': power}};
      };
    }), userPhone, 1);
    Switch sw() => t.widget<Switch>(find.byType(Switch));
    await tapOn(t, find.byType(Switch));
    await settle(t);
    await tapOn(t, tx('取消'));
    await t.pump(const Duration(milliseconds: 500));
    expect(sent, isEmpty);
    expect(sw().value, true);
    await tapOn(t, find.byType(Switch));
    await settle(t);
    power = 'off';
    await tapOn(t, tx('关掉'));
    await settle(t);
    print('关摄像头：$sent ${sw().value} ${find.byType(SnackBar).evaluate().length} 条提示');
    expect(tx('摄像头关着'), findsOneWidget);
    for (final e in ['没扫到摄像头，视频服务没有打开', '正在更新软件，稍后再开关', 'systemctl enable microduck-media 失败', '']) {
      answer = StudioResponse(200, {'ok': false, 'error': e});
      await tapOn(t, find.byType(Switch));
      await settle(t);
      print('「$e」 ⇒ ${toast(t)}');
      await clearBars(t);
    }
    // 画面关着：点「开画面」
    await done(t, r);
  });

  appTest('麦克风自己读', (t) async {
    var n = 0;
    var bad = false;
    final r = await openCase(t, c(CalibTab.mic, (r) {
      fullRobot(r);
      r.studio.replies['/api/microphone'] = (_) {
        n++;
        return bad ? StudioResponse(503, {'ok': false, 'error': '连不上语音服务'}) : mic();
      };
    }), userPhone, 1);
    final n0 = n;
    await t.pump(const Duration(seconds: 2));
    await t.pump(const Duration(seconds: 2));
    print('4 秒读了 ${n - n0} 次');
    await tapOn(t, tx('详细信息'));
    expect(tx('复读自测'), findsOneWidget);
    bad = true;
    await t.pump(const Duration(seconds: 2));
    await t.pump();
    expect(tx('在听'), findsOneWidget, reason: '一次没读到');
    await t.pump(const Duration(seconds: 2));
    await t.pump();
    expect(tx('没反应'), findsOneWidget, reason: '两次没读到');
    expect(tx('没读到的原因'), findsOneWidget, reason: '展开着的还展开');
    bad = false;
    await t.pump(const Duration(seconds: 2));
    await t.pump();
    expect(tx('在听'), findsOneWidget);
    // 去别的页就不读了
    NavState.of(r).go(HomeTab.mine);
    await settle(t);
    final n1 = n;
    await t.pump(const Duration(seconds: 6));
    expect(n, n1);
    await done(t, r);
  });

  appTest('测距偶尔一次没读到', (t) async {
    var bad = false;
    final r = await openCase(t, c(CalibTab.tof, (r) {
      fullRobot(r);
      r.studio.replies['/api/tof'] = (_) => bad ? StudioResponse(503, {'ok': false, 'error': 'x'}) : tof();
    }), userPhone, 1);
    await tapOn(t, tx('384'));
    expect(has('第 8 行第 7 列'), findsOneWidget);
    bad = true;
    await t.pump(const Duration(milliseconds: 600));
    await t.pump();
    expect(has('有东西'), findsOneWidget);
    await done(t, r);
  });

  appTest('舵机重启', (t) async {
    final r = await openCase(t, c(CalibTab.servo), userPhone, 1);
    final ops = <Object?>[];
    r.studio.onCmd = (name, args) async {
      ops.add('$name $args');
      return <String, dynamic>{'ok': true};
    };
    r.studio.replies['/api/pad'] = (j) {
      ops.add(j);
      return {'ok': true};
    };
    await tapOn(t, tx('重启舵机'));
    await settle(t);
    await tapOn(t, tx('重启'));
    await settle(t);
    print('重启：$ops ${toast(t)}');
    await done(t, r);
  });

  for (final (key, sheet, go) in [('回零位', '双手托住', '托好了，开始'), ('一键校准', '先扶住', '扶好了，开始'), ('中位', '先扶住', '扶好了，开始')]) {
    appTest('舵机列表点「$key」：先叫人扶住，不确认什么都不发，确认了才接手', (t) async {
      final r = await openCase(t, c(CalibTab.servo, null, 'limp'), userPhone, 1);
      final ops = <String>[];
      r.studio.onCmd = (name, args) async {
        ops.add(name);
        return <String, dynamic>{'ok': true, 'data': <String, dynamic>{}};
      };
      if (key == '回零位') {
        await tapOn(t, tx(key));
        await settle(t);
        expect(toast(t), contains('还没调过零位'), reason: '不知道零位在哪，不许自己动');
        expect(has(sheet), findsNothing);
        await t.pump(const Duration(seconds: 6));
        await settle(t);
      }
      r.studio.state!['commit'] = {'dirty': false, 'items': [{'key': 'servo', 'ok': true, 'missing': <String>[]}]};
      Iterable<String> touched() => ops.where((x) => x.startsWith('servo.'));
      await tapOn(t, tx(key).first);
      await settle(t);
      expect(has(sheet), findsOneWidget, reason: toast(t));
      await tapOn(t, tx('取消'));
      await settle(t);
      expect(touched(), isEmpty);
      expect(find.byType(CalibZeroPage), findsNothing);
      await tapOn(t, tx(key).first);
      await settle(t);
      if (has(sheet).evaluate().isNotEmpty) await tapOn(t, tx(go));
      await settle(t);
      expect(find.byType(CalibZeroPage), findsOneWidget);
      await t.pump(const Duration(seconds: 1));
      expect(ops, contains('servo.open'));
      expect(ops.where((x) => x == 'servo.op'), isEmpty, reason: '还没读到舵机，不许动它');
      await t.pump(const Duration(seconds: 12));
      await done(t, r);
    });
  }

  appTest('舵机列表：零位没保存才有「保存」，点了去保存那页，不会直接动它', (t) async {
    final r = await openCase(t, c(CalibTab.servo), userPhone, 1);
    expect(tx('保存'), findsNothing);
    final ops = <String>[];
    r.studio.onCmd = (name, args) async {
      ops.add(name);
      return <String, dynamic>{'ok': true};
    };
    r.studio.state!
      ..['mode'] = 'motion'
      ..['commit'] = {'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新'], 'items': <dynamic>[]};
    r.changed();
    await settle(t);
    expect(tx('零位还没保存'), findsOneWidget);
    await tapOn(t, tx('保存'));
    await settle(t);
    expect(find.byType(CalibSavePage), findsOneWidget);
    expect(has('先扶住'), findsOneWidget);
    expect(ops.where((x) => x.startsWith('servo.') || x.startsWith('calib.') || x == 'relax'), isEmpty);
    Navigator.of(t.element(find.byType(CalibSavePage))).pop();
    await settle(t);
    r.studio.state!['commit'] = {'dirty': false, 'dirty_why': <String>[], 'items': <dynamic>[]};
    r.changed();
    await settle(t);
    expect(tx('零位还没保存'), findsNothing, reason: '存好了就不显示');
    await done(t, r);
  });

  appTest('出厂状态、IMU 没校准：先带去校准 IMU', (t) async {
    final r = await openCase(t, c(CalibTab.servo, (r) {
      fullRobot(r);
      final st = r.studio.state!;
      st
        ..['mode'] = 'commissioning'
        ..['commit'] = {'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新'], 'items': <dynamic>[]};
      for (final x in (st['onboarding'] as Map)['rows'] as List) {
        if ((x as Map)['key'] == 'imu') x['state'] = 'todo';
      }
    }), userPhone, 1);
    expect(tx('零位还没保存'), findsOneWidget);
    expect(tx('保存'), findsNothing);
    await tapOn(t, tx('去校准 IMU'));
    await settle(t);
    expect(find.byType(ImuRunPage), findsOneWidget);
    await done(t, r);
  });

  appTest('点一颗舵机：展开、收起', (t) async {
    final r = await openCase(t, c(CalibTab.servo), userPhone, 1);
    await tapOn(t, tx('左膝'));
    await settle(t);
    expect(find.byType(Slider), findsOneWidget);
    await tapOn(t, tx('左膝'));
    await settle(t);
    expect(find.byType(Slider), findsNothing);
    print('在看哪一页：${r.studio.route}');
    NavState.of(r).go(HomeTab.calib, calib: CalibTab.imu);
    await settle(t);
    print('换到 IMU：${r.studio.route}');
    await done(t, r);
  });

  appTest('更新完软件回来', (t) async {
    final r = await openCase(t, c(CalibTab.tof, (r) {
      fullRobot(r);
      r.studio.knowns['/api/tof'] = false;
      r.studio.knowns['/api/camera'] = false;
      r.studio.knowns['/api/sensors/power'] = false;
    }), userPhone, 1);
    expect(tx('去更新'), findsOneWidget);
    r.studio.knowns['/api/tof'] = true;
    r.studio.knowns['/api/sensors/power'] = true;
    r.changed();
    await settle(t);
    expect(tx('去更新'), findsNothing);
    expect(has('有东西'), findsOneWidget);
    expect(find.byType(Switch), findsOneWidget);
    NavState.of(r).go(HomeTab.calib, calib: CalibTab.camera);
    await settle(t);
    expect(find.byType(Switch), findsNothing);
    r.studio.knowns['/api/camera'] = true;
    r.changed();
    await settle(t);
    expect(find.byType(Switch), findsOneWidget);
    // 断开再连上：上次读的不算
    r.studio.replies['/api/camera'] = camera(power: 'off');
    r.studio.status = 'off';
    r.changed();
    await settle(t);
    expect(find.byType(Switch), findsNothing);
    r.studio.status = 'ready';
    r.changed();
    await settle(t);
    expect(t.widget<Switch>(find.byType(Switch)).value, false);
    await done(t, r);
  });

  appTest('清单还没到', (t) async {
    final r = await openCase(t, c(CalibTab.overview, (r) {
      fullRobot(r);
      r.studio.state!['onboarding'] = null;
    }), userPhone, 1);
    expect(tx('去更新'), findsNothing);
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    final old = r.studio.state!;
    r.studio.state = null;
    r.changed();
    await settle(t);
    expect(tx('去更新'), findsNothing);
    r.studio.state = old..remove('onboarding');
    r.changed();
    await settle(t);
    expect(tx('去更新'), findsOneWidget);
    for (final (kind, text) in [
      ('starting', '等待 IMU 数据（来源：bus）'),
      ('starting', '等待总线设备响应'),
      ('starting', '主程序还在启动'),
      ('connecting', '正在连主程序…'),
      ('stuck_calib', '主程序不让上力：标定或 IMU 方向没过'),
      ('commissioning', '标定模式：主程序起来了，但读舵机出错（看舵机电源和线）'),
      ('error', '清单判的时候出错（看日志里「系统」那几行）'),
      ('other', '主程序在 ? 模式、? 阶段'),
      ('ok', '连上了'),
    ]) {
      final o = r.studio.state!['onboarding'] = onboarding(false);
      o['header'] = {'ok': kind == 'ok', 'kind': kind, 'text': text};
      r.changed();
      await settle(t);
      final said = find.byType(Text).evaluate().map((e) => (e.widget as Text).data ?? '').toList();
      print('$text ⇒ ${said.skip(said.indexWhere((s) => s.startsWith('还差')) + 1).first}');
    }
    await done(t, r);
  });

  appTest('读到一半换了一只', (t) async {
    for (final (tab, path, good, wrong) in [
      (CalibTab.camera, '/api/camera', camera(), '没读到摄像头开没开'),
      (CalibTab.tof, '/api/tof', tof(), '没反应'),
      (CalibTab.mic, '/api/microphone', mic(), '没反应'),
    ]) {
      final old = Completer<StudioResponse>();
      var asked = 0;
      final r = await openCase(t, c(tab, (r) {
        fullRobot(r);
        r.studio.replies[path] = (_) => ++asked == 1 ? old.future : Future.value(StudioResponse(200, good));
      }), userPhone, 1);
      expect(asked, 1, reason: path);
      r.duckNo++;
      r.studio.status = 'off';
      r.changed();
      await settle(t);
      r.studio.status = 'ready';
      r.changed();
      await settle(t);
      old.complete(StudioResponse(503, {'ok': false, 'error': '它没回应，等几秒再试'}));
      await t.pump();
      await t.pump();
      expect(tx(wrong), findsNothing, reason: path);
      for (var i = 0; i < 5; i++) {
        await t.pump(const Duration(milliseconds: 500));
        expect(tx(wrong), findsNothing, reason: path);
      }
      expect(asked, greaterThan(1), reason: path);
      expect(tab == CalibTab.mic ? tx('在听') : find.byType(Switch), findsOneWidget, reason: path);
      print('$path 读了 $asked 次');
      await done(t, r);
    }
  });

  appTest('开关还没回话就换了一只', (t) async {
    final old = Completer<StudioResponse>();
    final r = await openCase(t, c(CalibTab.tof), userPhone, 1);
    r.studio.replies['POST /api/sensors/power'] = (_) => old.future;
    await tapOn(t, find.byType(Switch));
    await settle(t);
    r.duckNo++;
    r.studio.status = 'off';
    r.changed();
    await settle(t);
    r.studio.status = 'ready';
    r.changed();
    await settle(t);
    await t.pump(const Duration(milliseconds: 600));
    await settle(t);
    expect(t.widget<Switch>(find.byType(Switch)).value, true); // 新的这只没人动过
    old.complete(StudioResponse(503, {'ok': false, 'error': '没扫到 ToF'}));
    await settle(t);
    expect(find.byType(SnackBar), findsNothing);
    expect(t.widget<Switch>(find.byType(Switch)).value, true);
    await done(t, r);
  });

  appTest('只连着蓝牙、没登录：照样能重启舵机，不列读不到的', (t) async {
    for (final (name, tweak, scene) in <(String, void Function(FakeRobot), String)>[
      ('只连着蓝牙', mismatch, 'standing'),
      ('没登录、画面通着', login, 'video'),
    ]) {
      final r = await openCase(t, c(CalibTab.servo, tweak, scene), userPhone, 1);
      expect(tx('重启舵机'), findsOneWidget, reason: name);
      expect(tx('调零位'), findsNothing, reason: name); // 要走 WiFi、登录了才调得了
      await tapOn(t, tx('重启舵机'));
      await settle(t);
      expect(tx('重启 ${r.duckName} 的舵机？'), findsOneWidget, reason: name);
      await tapOn(t, tx('取消'));
      await done(t, r);
    }
    final r = await openCase(t, c(CalibTab.servo, offline), userPhone, 1);
    expect(tx('重启舵机'), findsNothing);
    await done(t, r);
  });

  appTest('没登录：画面照样在，能转正；开关要登录才有', (t) async {
    final r = await openCase(t, c(CalibTab.camera, login, 'video'), userPhone, 1);
    expect(tx('去登录'), findsOneWidget);
    expect(find.byType(Switch), findsNothing);
    await tapOn(t, tx('转正画面'));
    await settle(t);
    expect(r.camRotate, 90);
    await done(t, r);
  });

  // 主程序停着，角度是调之前最后一次读到的，怎么转它都不变
  appTest('正在调舵机：不把旧角度当现在的', (t) async {
    final r = await openCase(t, c(CalibTab.servo, (r) {
      fullRobot(r);
      r.studio.state!
        ..['posture'] = 'servo_session'
        ..['joints'] = [for (var i = 0; i < 15; i++) 0.1 * i]
        ..['joints_age_ms'] = 60000
        ..remove('servos');
      r.studio.lastFrame.remove('servo');
      r.studio.lastFrameAt.remove('servo');
    }), userPhone, 1);
    expect(has('正在调舵机'), findsOneWidget);
    expect(has('°'), findsNothing);
    await done(t, r);
  });
}
