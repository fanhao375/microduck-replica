// 电池、软件更新、反馈问题、日志、远程连接：点一遍，看发出去的指令、复制和打包的内容对不对（用假的鸭子）
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/feedback.dart';
import 'package:fanduck/ui/me_hw_battery.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:fanduck/ui/me_sys_access.dart';
import 'package:fanduck/ui/me_sys_logs.dart';
import 'package:fanduck/ui/me_update.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/data.dart';
import 'support/harness.dart';

Map<String, dynamic> nat(String k, Map<String, dynamic> over) {
  final v = updates(k);
  v['native'] = {...v['native'] as Map, ...over};
  return v;
}

Future<FakeRobot> openUpd(WidgetTester t, Map<String, dynamic> v, List<Object?> sent) =>
    pumpApp(t, userPhone, page: () => const UpdatePage(), tweak: (r) {
      fullRobot(r);
      r.studio.replies['/api/updates'] = (dynamic json) async {
        if (json != null) sent.add(json);
        return v;
      };
    });

void main() {
  appTest('更新：每个键发的指令', (t) async {
    final sent = <Object?>[];
    var r = await openUpd(t, updates('offer'), sent);
    expect(sent, [{'op': 'check_auto'}]);
    sent.clear();
    await tapOn(t, tx('更新'));
    await tapOn(t, tx('取消'));
    expect(sent, isEmpty);
    await tapOn(t, tx('更新'));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('更新')));
    expect(sent.first, {'op': 'online', 'version': '2026.12.20'});
    sent.clear();
    await tapOn(t, tx('检查更新'));
    expect(sent.first, {'op': 'check'});
    await done(t, r);

    sent.clear();
    r = await openUpd(t, updates('failed'), sent);
    sent.clear();
    await tapOn(t, tx('继续恢复'));
    await tapOn(t, tx('已经托稳并卸力，恢复'));
    expect(sent.first, {'op': 'native_recover', 'confirmed': true});
    sent.clear();
    await tapOn(t, tx('重新验证'));
    expect(sent.first, {'op': 'validate'});
    await done(t, r);

    sent.clear();
    r = await openUpd(t, updates('native_new'), sent);
    sent.clear();
    await tapOn(t, tx('更多'));
    await tapOn(t, tx('安装'));
    await tapOn(t, tx('已经托稳并卸力，安装'));
    expect(sent.first, {'op': 'native_install', 'confirmed': true});
    sent.clear();
    await tapOn(t, tx('恢复旧的'));
    await tapOn(t, tx('已经托稳并卸力，恢复'));
    expect(sent.first, {'op': 'native_restore', 'confirmed': true});
    sent.clear();
    // 装着玩法组件时不能退
    await tapOn(t, tx('退回上一版'));
    expect(find.byType(BottomSheet), findsNothing);
    await done(t, r);

    sent.clear();
    r = await openUpd(t, nat('latest', {'restorable': false, 'phase': 'restored', 'current': false}), sent);
    sent.clear();
    await tapOn(t, tx('更多'));
    await tapOn(t, tx('退回上一版'));
    await tapOn(t, tx('退回'));
    expect(sent.first, {'op': 'rollback'});
    await done(t, r);

    sent.clear();
    r = await openUpd(t, updates('offline_offer'), sent);
    expect(sent, isEmpty, reason: '老服务不自动查');
    await tapOn(t, tx('下载 2026.12.20'));
    expect(sent.first, {'op': 'download'});
    sent.clear();
    await tapOn(t, tx('安装 2026.12.18'));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('安装')));
    expect(sent.first, {'op': 'install'});
    await done(t, r);
  });

  appTest('更新：连着奇奇萌软件的鸭子，不去查、没有能点的键', (t) async {
    final sent = <Object?>[];
    final v = updates('offer')
      ..['installed'] = '2026.12.903'
      ..['candidate'] = {'version': '2026.12.905', 'changelog': '奇奇萌版说明'};
    final r = await openUpd(t, v, sent);
    expect(sent, isEmpty);
    expect(has('这只装的是奇奇萌软件'), findsOneWidget);
    expect(has('要更新请用电脑版'), findsOneWidget);
    expect(has('2026.12.903'), findsOneWidget);
    for (final x in ['2026.12.905', '有新版', '奇奇萌版说明', '检查更新', '上次检查', '更多']) {
      expect(has(x), findsNothing, reason: x);
    }
    expect(tx('更新'), findsNothing);
    await done(t, r);
  });

  appTest('更新：点了被拒绝，原因留着；断线再连上，提醒自己没了', (t) async {
    var n = 0;
    final r = await pumpApp(t, userPhone, page: () => const UpdatePage(), tweak: (r) {
      fullRobot(r);
      r.studio.replies['/api/updates'] = (dynamic json) async {
        if (json != null && (json as Map)['op'] == 'online') return StudioResponse(409, {'ok': false, 'code': 'busy', 'error': '已有更新任务，请等待或重新读取状态'});
        n++;
        if (n > 4 && n < 7) throw QError('studio', '断了');
        return updates('offer');
      };
    });
    await tapOn(t, tx('更新'));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('更新')));
    expect(has('已有更新任务'), findsOneWidget);
    var lost = false;
    for (var i = 0; i < 12; i++) {
      await t.pump(const Duration(seconds: 2));
      lost = lost || has('连不上它，正在重试').evaluate().isNotEmpty;
    }
    expect(lost, isTrue);
    expect(has('连不上它，正在重试'), findsNothing);
    expect(has('已有更新任务'), findsOneWidget);
    await done(t, r);
  });

  appTest('反馈：打一次包，接着发、存；重新打包才再打', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const FeedbackPage(), tweak: fullRobot);
    int packs() => r.cmdLog.where((e) => e.method == 'GET /api/diag').length;
    await tapOn(t, tx('存到手机'));
    expect(packs(), 1);
    expect(has('打好的'), findsOneWidget);
    await tapOn(t, tx('存到手机'));
    expect(packs(), 1);
    await tapOn(t, tx('重新打包'));
    expect(packs(), 2);
    // 断开以后，打好的还能发、能存
    r.studio.status = 'off';
    r.studio.state = null;
    r.changed();
    await settle(t);
    expect(tx('重新打包'), findsNothing);
    await tapOn(t, tx('存到手机'));
    expect(packs(), 2);
    await tapOn(t, tx('指令记录'));
    await settle(t);
    expect(tx('复制全部'), findsOneWidget);
    await done(t, r);
  });

  appTest('远程：开关、改密码发的指令', (t) async {
    final sent = <Object?>[];
    var on = true;
    final r = await pumpApp(t, userPhone, page: () => const MeSysAccessPage(), tweak: (r) {
      fullRobot(r);
      r.studio.replies['/api/ssh'] = (dynamic json) async {
        final a = (json as Map)['action'];
        if (a != 'status') sent.add(json);
        if (a == 'on') on = true;
        if (a == 'off') on = false;
        return ssh(on: on);
      };
    });
    expect(tx('改 SSH 密码'), findsOneWidget);
    await tapOn(t, find.byType(Switch));
    await tapOn(t, tx('关掉'));
    expect(sent, [{'action': 'off'}]);
    expect(tx('改 SSH 密码'), findsNothing);
    sent.clear();
    await tapOn(t, find.byType(Switch));
    await settle(t);
    await t.enterText(find.byType(TextField).at(0), 'abcdefgh1');
    await t.enterText(find.byType(TextField).at(1), 'abcdefgh2');
    await tapOn(t, tx('打开'));
    expect(tx('两次输入不一样'), findsOneWidget);
    await t.enterText(find.byType(TextField).at(1), 'abcdefgh1');
    await tapOn(t, tx('打开'));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('打开')));
    await settle(t);
    expect(sent, [{'action': 'on', 'password': 'abcdefgh1', 'confirm': 'abcdefgh1'}]);
    expect(tx('改 SSH 密码'), findsOneWidget);
    expect(r.cmdLog.any((e) => e.params.contains('abcdefgh1')), isFalse, reason: '密码不进指令记录');
    await done(t, r);
  });

  appTest('电池设置：改、存、校准发的指令', (t) async {
    final sent = <Map<String, dynamic>?>[];
    final r = await pumpApp(t, userPhone, page: () => const BatterySettingsPage(), tweak: (r) {
      fullRobot(r);
      final old = r.studio.onCmd!;
      r.studio.onCmd = (name, args) {
        if (name == 'battery.op') sent.add(args);
        return old(name, args);
      };
    });
    expect(sent.first, {'op': 'get'});
    sent.clear();
    await tapOn(t, find.bySemanticsLabel(RegExp('低于多少提醒充电 加')));
    await tapOn(t, tx('保存'));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('保存')));
    expect(sent.first, {'op': 'set', 'values': {'warn_pct': 31}});
    sent.clear();
    // 「存好了」那条浮在底下，等它走了再点
    expect(has('存好了'), findsOneWidget);
    for (var i = 0; i < 40 && has('存好了').evaluate().isNotEmpty; i++) {
      await t.pump(const Duration(milliseconds: 250));
    }
    expect(has('存好了'), findsNothing);
    await tapOn(t, find.bySemanticsLabel(RegExp('量到的电压 加')));
    await tapOn(t, tx('校准'));
    expect(sent.single, {'op': 'calibrate', 'measured_v': 7.92});
    expect(tx('把 microduck-98D6 的电压修正 +0.42\u00a0V？'), findsOneWidget);
    sent.clear();
    // 取消就不存
    await tapOn(t, tx('取消'));
    expect(sent, isEmpty);
    await tapOn(t, tx('校准'));
    sent.clear();
    await tapOn(t, tx('修正'));
    expect(sent.first, {'op': 'set', 'values': {'cal_offset_v': 0.42}});
    for (var i = 0; i < 40 && has('存好了').evaluate().isNotEmpty; i++) {
      await t.pump(const Duration(milliseconds: 250));
    }
    // 恢复默认只填表，点了保存才发
    sent.clear();
    await tapOn(t, tx('恢复默认'));
    expect(sent, isEmpty);
    await done(t, r);
  });

  appTest('日志：分类、复制、刷新；关于、指令记录复制全', (t) async {
    final copied = <String>[];
    var reads = 0;
    var r = await pumpApp(t, userPhone, page: () => const MeSysLogsPage(), tweak: (r) {
      fullRobot(r);
      r.studio.replies['/api/logs?limit=500'] = (dynamic _) async {
        reads++;
        return {'ok': true, 'items': logItems(10)};
      };
    });
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (c) async {
      if (c.method == 'Clipboard.setData') copied.add((c.arguments as Map)['text'] as String);
      return null;
    });
    final before = reads;
    await tapOn(t, tx('舵机'));
    expect(tx('1 条'), findsOneWidget);
    await tapOn(t, tx('复制'));
    expect(copied.single, contains('筛选：舵机 · 1 条'));
    expect(copied.single, contains('多半是线松了或者没电'));
    await tapOn(t, tx('刷新'));
    expect(reads, before + 1);
    await done(t, r);

    copied.clear();
    r = await pumpApp(t, userPhone, page: () => const CmdLogPage(), tweak: (r) {
      ble(r);
      r
        ..apiVersion = 55
        ..apiFrom = 'gatt'
        ..daemonVersion = '1.2.3';
      r.bleRefused.add('robot.move');
      r.logCmd('robot.move', {'vx': 0.1}, 'WiFi', 'ok', 3);
    });
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (c) async {
      if (c.method == 'Clipboard.setData') copied.add((c.arguments as Map)['text'] as String);
      return null;
    });
    await tapOn(t, tx('复制全部'));
    for (final s in ['App ', '固件接口 55(特征)', '蓝牙程序 1.2.3', '蓝牙连着', 'WiFi 通道', 'Studio ', 'IP ', '蓝牙不收：robot.move', '{"vx":0.1}']) {
      expect(copied.single, contains(s));
    }
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null);
    await done(t, r);
  });

  appTest('玩法组件：没收尾时怎么说、键能不能点、弄完了看得到', (t) async {
    var v = nat('latest', {'active': true, 'submitting': true, 'phase': 'prepared', 'current': false, 'restorable': false});
    final sent = <Object?>[];
    final r = await pumpApp(t, userPhone, page: () => const UpdatePage(), tweak: (r) {
      fullRobot(r);
      r.studio.replies['/api/updates'] = (dynamic json) async {
        if (json != null) sent.add(json);
        return v;
      };
    });
    Future<void> go(Map<String, dynamic> n) async {
      v = nat('latest', {'current': false, 'restorable': false, 'active': false, 'submitting': false, ...n});
      await t.pump(const Duration(seconds: 2));
      await settle(t);
    }

    // 正在弄：不管记录写到哪一步，都不叫人去点「继续恢复」
    for (final p in ['prepared', 'guarding', 'replacing', 'verifying', 'completed']) {
      await go({'active': true, 'submitting': true, 'phase': p});
      expect(tx('正在安装，托稳它，别断电'), findsOneWidget, reason: p);
      expect(has('继续恢复'), findsNothing, reason: p);
    }
    for (final p in ['restoring', 'recovery_required', 'recovering', 'old_restored', 'restored']) {
      await go({'active': true, 'submitting': true, 'phase': p});
      expect(tx('正在恢复，托稳它，别断电'), findsOneWidget, reason: p);
      expect(has('继续恢复'), findsNothing, reason: p);
    }
    // 看不出还在不在弄：两种都说得通，键点得了
    for (final (p, say) in [('replacing', '还没安装完'), ('verifying', '还没安装完'), ('completed', '还没安装完'), ('restoring', '还没恢复完'), ('restored', '还没恢复完')]) {
      await go({'active': true, 'phase': p});
      expect(tx('$say，托稳它，别断电'), findsOneWidget, reason: p);
      expect(tx('等一会儿。一直这样，就点「继续恢复」。'), findsOneWidget, reason: p);
      expect(find.byType(LinearProgressIndicator), findsNothing, reason: p);
      expect(tx('继续恢复'), findsOneWidget, reason: p);
    }
    // 明确停了
    await go({'active': true, 'phase': 'recovery_required', 'reason': '安装到一半断电了：备份还在'});
    expect(has('卸力后点「继续恢复」'), findsOneWidget);
    expect(tx('安装到一半断电了'), findsOneWidget);
    expect(has('等一会儿'), findsNothing);
    sent.clear();
    await tapOn(t, tx('继续恢复'));
    await tapOn(t, tx('已经托稳并卸力，恢复'));
    expect(sent.first, {'op': 'native_recover', 'confirmed': true});
    // 它的服务这会儿用不了：键还在，点不了
    await go({'active': true, 'phase': 'recovery_required', 'service_available': false});
    expect(tx('继续恢复'), findsOneWidget);
    sent.clear();
    await tapOn(t, tx('继续恢复'));
    expect(find.byType(BottomSheet), findsNothing);
    // 弄完：最上面那张没了，「更多」自己展开，看得到结果
    expect(tx('玩法组件').evaluate().length, 1);
    await go({'phase': 'restored'});
    expect(has('继续恢复'), findsNothing);
    expect(tx('已经恢复成旧的'), findsOneWidget);
    await go({'phase': 'completed', 'current': true});
    expect(tx('装好了'), findsOneWidget);
    await done(t, r);
  });
}
