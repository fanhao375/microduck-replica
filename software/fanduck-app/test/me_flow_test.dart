// 设备页、我的鸭子、WiFi、登录、要处理的事：点下去真的到了该去的地方，红点该亮时亮，全忘了不崩
import 'package:fanduck/ui/duck_page.dart';
import 'package:fanduck/ui/duck_settings.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:fanduck/ui/me_sys_logs.dart';
import 'package:fanduck/ui/me_update.dart';
import 'package:fanduck/ui/pair.dart';
import 'package:fanduck/ui/pair_hotspot.dart';
import 'package:fanduck/ui/pair_ways.dart';
import 'package:fanduck/ui/todo.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/cases_pad.dart';
import 'pages/data.dart';
import 'pages/runner.dart';
import 'support/harness.dart';

NavigatorState nav(WidgetTester t) => t.state<NavigatorState>(find.byType(Navigator).first);
Map<String, dynamic> todo(String k, [String level = 'warn', String msg = '电量约 24%']) => {'key': k, 'level': level, 'msg': msg};

void main() {
  appTest('红点：没看过才亮，打开设备页就灭，出新的再亮，好了又坏的再亮', (t) async {
    final r = await pumpApp(t, userPhone);
    final seen = TodoSeen.of(r);
    expect(seen.fresh(r), false);
    r.studio.state!['todo'] = [todo('battery')];
    expect(seen.fresh(r), true);
    nav(t).push(MaterialPageRoute<void>(builder: (_) => const DuckPage()));
    await settle(t);
    expect(seen.fresh(r), false);
    r.studio.state!['todo'] = [todo('battery'), todo('loop')];
    r.changed();
    await settle(t);
    expect(find.text('还有 1 件'), findsOneWidget);
    expect(seen.fresh(r), false, reason: '正开着这一页，看见了');
    nav(t).pop();
    await settle(t);
    expect(seen.fresh(r), false);
    r.studio.state!['todo'] = [todo('battery'), todo('loop'), todo('starting', 'info', '还在启动')];
    expect(seen.fresh(r), false, reason: '等一会儿就好的不亮');
    r.studio.state!['todo'] = [todo('battery'), todo('loop'), todo('cpu', 'warn', '主板偏热')];
    expect(seen.fresh(r), true);
    r.studio.state!['todo'] = [];
    expect(seen.fresh(r), false);
    r.studio.state!['todo'] = [todo('battery')];
    expect(seen.fresh(r), true);
    await done(t, r);
  });

  appTest('忘记：别的、连着的、全部；全忘了回首页', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setDucks(r, 5));
    NavState.of(r).go(HomeTab.mine);
    await settle(t);
    await tapOn(t, tx('编辑'));
    await tapOn(t, tx('忘记').at(1));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('取消')));
    expect(r.known.length, 5);
    await tapOn(t, tx('忘记').at(1));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('忘记')));
    await settle(t);
    expect(r.known.map((k) => k.tail), ['3F2A', 'C41B', null, '0B77']);
    expect(tx('完成'), findsOneWidget, reason: '还在编辑');
    await tapOn(t, tx('忘记').at(0));
    expect(has('它在走就先让它停下'), findsOneWidget);
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('忘记')));
    await settle(t);
    expect(r.current?.tail, 'C41B');
    await tapOn(t, tx('全部忘记'));
    expect(has('忘记全部 3 只'), findsOneWidget);
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('全部忘记')));
    await settle(t);
    await settle(t);
    expect(r.known, isEmpty);
    expect(errors, isEmpty);
    NavState.of(r).go(HomeTab.mine);
    await settle(t);
    expect(tx('还没有鸭子'), findsWidgets);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('只剩一只时忘记它：也回首页', (t) async {
    final r = await pumpApp(t, userPhone, scene: 'offline');
    NavState.of(r).go(HomeTab.mine);
    await settle(t);
    await tapOn(t, tx('编辑'));
    expect(tx('全部忘记'), findsNothing);
    await tapOn(t, tx('忘记'));
    expect(has('先让它停下'), findsNothing);
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('忘记')));
    await settle(t);
    await settle(t);
    expect(r.known, isEmpty);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('停在设备页时全被忘记，不崩；转屏也不崩', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const DuckPage(), tweak: (r) => setDucks(r, 5));
    for (final p in [userPhone.landscape, userPhone]) {
      setPhone(t, p);
      await settle(t);
    }
    expect(errors, isEmpty);
    await r.forgetAll();
    await settle(t);
    expect(tx('还没有鸭子'), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('设备页：换一只、全部、叫一声、各行去哪', (t) async {
    final used = <String?>[];
    var posted = false;
    final r = await pumpApp(t, userPhone, tweak: (r) {
      setDucks(r, 5);
      r.studio.knowns['/api/updates'] = true;
      r.studio.replies['/api/updates'] = updates('offer');
      r.studio.replies['POST /api/updates'] = (_) {
        posted = true;
        return {'ok': true};
      };
      r.onUse = (k) async {
        used.add(k.tail);
        return true;
      };
    });
    final nv = NavState.of(r);
    Future<void> open() async {
      nv.go(HomeTab.play);
      nav(t).push(MaterialPageRoute<void>(builder: (_) => const DuckPage()));
      await settle(t);
    }

    await open();
    expect(tx('有新版'), findsOneWidget);
    await tapOn(t, tx('全部 ›'));
    await settle(t);
    expect(nv.tab, HomeTab.mine);
    expect(find.byType(DuckPage), findsNothing);
    await open();
    await tapOn(t, tx('98D6'));
    await settle(t);
    await settle(t);
    expect(used, ['98D6']);
    expect(nv.tab, HomeTab.remote);
    expect(posted, false, reason: '只读，不叫它查、不下载');
    for (final (row, page) in const [('电池', BatteryPage), ('WiFi', NetPage), ('手柄', PadPage), ('软件更新', UpdatePage), ('设置', DuckSettingsPage)]) {
      await open();
      await tapOn(t, tx(row));
      await settle(t);
      expect(find.byType(page), findsOneWidget, reason: row);
      nav(t).popUntil((x) => x.isFirst);
      await settle(t);
    }
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('叫一声走蓝牙；不收的就变灰', (t) async {
    final calls = <String>[];
    final r = await pumpApp(t, userPhone, page: () => const DuckPage(), tweak: (r) {
      mismatch(r);
      r.ble.onCall = (m, p) async {
        calls.add('$m $p');
        return null;
      };
    });
    calls.clear();
    await tapOn(t, tx('叫一声'));
    await settle(t);
    expect(calls.where((c) => c.startsWith('robot.sound')), ['robot.sound {tag: chirp}']);
    r.bleRefused.add('robot.sound');
    r.changed();
    await settle(t);
    calls.clear();
    await tapOn(t, tx('叫一声'));
    await settle(t);
    expect(calls.where((c) => c.startsWith('robot.sound')), isEmpty);
    await done(t, r);
  });

  appTest('没登录时点模型：先登录，登好直接进那一页', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const DuckSettingsPage(), tweak: login);
    r.studio.replies['/api/login'] = (_) {
      r.studio.status = 'ready';
      r.studio.state = rich();
      return {'ok': true};
    };
    await tapOn(t, tx('走路和站立模型'));
    await settle(t);
    expect(find.byType(LoginPage), findsOneWidget);
    await t.enterText(find.byType(TextField), 'abcdef');
    await tapOn(t, find.widgetWithText(InkWell, '登录'));
    await settle(t);
    await settle(t);
    expect(find.byType(LoginPage), findsNothing);
    expect(find.byType(ModelsPage), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  // 手柄直接连它，手机没登录、没连上也在用：按键和「按住 Select 2 秒会关机」一直看得到
  appTest('没登录、没连上也能看手柄每个键做什么', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const DuckPage(), tweak: login);
    await tapOn(t, tx('手柄'));
    await settle(t);
    expect(find.byType(PadPage), findsOneWidget);
    expect(tx('按住 Select 2 秒会关机'), findsOneWidget);
    expect(tx('去登录'), findsOneWidget);
    await tapOn(t, tx('返回'));
    await settle(t);
    offline(r);
    r.changed();
    await settle(t);
    await tapOn(t, tx('手柄每个键做什么 ›'));
    await settle(t);
    expect(find.byType(PadKeyTablePage), findsOneWidget);
    expect(has('短按卸力'), findsOneWidget);
    expect(tx('重启舵机'), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('WiFi 页的几个键', (t) async {
    for (final (tweak, key, page) in <(void Function(FakeRobot), String, Type)>[
      (ble, '让它换 WiFi', PairWifi),
      (mismatch, '让它换 WiFi', PairWifi),
      (noWifi, '连 WiFi', PairWifi),
      (noWifi, '连不上？换个办法 ›', PairWaysPage),
    ]) {
      final r = await pumpApp(t, userPhone, page: () => const NetPage(), tweak: tweak);
      await tapOn(t, tx(key));
      await settle(t);
      expect(find.byType(page), findsOneWidget, reason: key);
      expect(errors, isEmpty, reason: key);
      await done(t, r);
    }
    // 都好好的时候不提「连不上」
    final ok = await pumpApp(t, userPhone, page: () => const NetPage(), tweak: ble);
    expect(tx('连不上？换个办法 ›'), findsNothing);
    await done(t, ok);
    final r = await pumpApp(t, userPhone, page: () => const NetPage(), tweak: (r) {
      fullRobot(r);
      r.studio.state!['net'] = netHotspot();
    });
    await tapOn(t, tx('连家里的 WiFi'));
    await settle(t);
    expect(find.byType(PairHotspotWifi), findsOneWidget);
    await done(t, r);
  });

  appTest('要处理的事：每件去的地方', (t) async {
    for (final (k, level, msg, page, calib) in <(String, String, String, Type?, CalibTab?)>[
      ('battery', 'error', '电量约 11%', BatteryPage, null),
      ('walk_unloaded', 'error', '走路模型没加载', ModelsPage, null),
      ('disk_full', 'warn', '存储快满了：只剩 120 MB', MeSysLogsPage, null),
      ('imu_frozen', 'error', '卡住了', null, CalibTab.imu),
      ('servo_stale', 'error', '舵机', null, CalibTab.servo),
    ]) {
      for (final from in [() => const DuckPage(), () => const TodoPage()]) {
        final r = await pumpApp(t, userPhone, page: from, tweak: (r) => r.studio.state!['todo'] = [todo(k, level, msg)]);
        final first = todosOf(r).single;
        await tapOn(t, find.byType(TodoPage).evaluate().isEmpty ? tx(first.text) : tx('去看'));
        await settle(t);
        if (page != null) expect(find.byType(page), findsOneWidget, reason: k);
        if (calib != null) expect((NavState.of(r).tab, NavState.of(r).calib), (HomeTab.calib, calib), reason: k);
        expect(errors, isEmpty, reason: k);
        await done(t, r);
      }
    }
  });

  appTest('登录密码：设好就回去；退出登录以后设备页写要登录', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const DuckSettingsPage(), tweak: fullRobot);
    await tapOn(t, tx('登录密码'));
    await settle(t);
    await t.enterText(find.byType(TextField).at(0), 'abcdef');
    await t.enterText(find.byType(TextField).at(1), 'abcdeg');
    await tapOn(t, tx('改密码'));
    expect(tx('两次输入不一样'), findsOneWidget);
    await t.enterText(find.byType(TextField).at(1), 'abcdef');
    await tapOn(t, tx('改密码'));
    await settle(t);
    expect(find.byType(PasswordPage), findsNothing);
    expect(tx('密码改好了'), findsOneWidget);
    await clear(t);
    await tapOn(t, tx('登录密码'));
    await settle(t);
    await tapOn(t, tx('退出登录'));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('退出登录')));
    await settle(t);
    expect(r.studio.status, 'login');
    expect(tx('要先登录'), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('点别的那只，问「还会自己走」时转了屏：再点「直接换」照样换；连点两下只问一次', (t) async {
    for (final turn in [false, true]) {
      final used = <String?>[];
      final r = await pumpApp(t, userPhone, scene: 'video', page: () => const DuckPage(), tweak: (r) {
        setDucks(r, 2);
        r.gameOn = {'laser': true};
        r.onUse = (k) async {
          used.add(k.tail);
          return true;
        };
      });
      final p = t.getCenter(tx('98D6').first);
      await t.tapAt(p);
      await t.tapAt(p);
      await settle(t);
      expect(tx('直接换'), findsOneWidget);
      if (turn) {
        setPhone(t, userPhone.landscape);
        await settle(t);
      }
      await t.tap(tx('直接换'));
      await settle(t);
      await settle(t);
      expect(used, ['98D6'], reason: '转屏=$turn');
      expect(errors, isEmpty);
      await done(t, r);
    }
  });

  appTest('它开着自己的热点：设备页和 WiFi 页都不说它连着 WiFi', (t) async {
    for (final page in <Widget Function()>[() => const DuckPage(), () => const NetPage()]) {
      final r = await pumpApp(t, userPhone, page: page, tweak: (r) {
        offline(r);
        r.ble.on = true;
        r
          ..bleState = 'connected'
          ..phoneOnWifi = true
          ..phoneSsid = 'Home'
          ..netStatus = {'state': 'connected', 'ssid': 'Microduck-98d6', 'signal': 0, 'ip4': '10.42.0.1/24'};
      });
      expect(has('Microduck-98d6'), findsNothing);
      expect(has('没连'), findsWidgets);
      await done(t, r);
    }
  });

  appTest('我的鸭子：点别的那只的连接，回遥控页去连它', (t) async {
    String? used;
    final r = await pumpApp(t, userPhone, tweak: (r) {
      setDucks(r, 3);
      r.onUse = (k) async {
        used = k.tail;
        return true;
      };
    });
    NavState.of(r).go(HomeTab.mine);
    await settle(t);
    await tapOn(t, tx('连接').first, last: false);
    await settle(t);
    await settle(t);
    expect(used, '98D6');
    expect(NavState.of(r).tab, HomeTab.remote);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('横屏改摇杆：保存、取消一打开就在屏幕里，点了才发', (t) async {
    final r = await openCase(t, padCases().firstWhere((c) => c.name == '改按键-我的'), userLand, 1);
    await tapOn(t, tx('左摇杆 上下'));
    await settle(t);
    final h = t.view.physicalSize.height / t.view.devicePixelRatio;
    for (final k in ['取消', '保存']) {
      expect(tx(k).hitTestable(), findsOneWidget, reason: k);
      expect(t.getRect(tx(k)).bottom, lessThan(h), reason: k);
    }
    expect(errors, isEmpty);
    await done(t, r);
  });
}

Future<void> clear(WidgetTester t) async {
  t.state<ScaffoldMessengerState>(find.byType(ScaffoldMessenger).first).clearSnackBars();
  await settle(t);
}
