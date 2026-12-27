// 第一次用容易卡住的几处：屏幕上说先点哪个，点了就真管用；手机这边没打开的，说得出是哪一样
import 'dart:async';

import 'package:fanduck/robot/drive.dart' show StickMode;
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/ui/pair.dart';
import 'package:fanduck/ui/widgets.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart' show BleStatus;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/cases_remote.dart' show live;
import 'pages/data.dart';
import 'pages/data_play.dart';
import 'support/ducks.dart' show Duck, World, robotIn;
import 'support/harness.dart';

const id = '98:D6:BB:12:3F:2A';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  for (final head in [false, true]) {
    for (final (pose, want) in [
      ('holding', ['先点「开始走路」，再推摇杆']),
      ('sitting', <String>[]), // 画面上已经写着「坐着呢，先点「站立锁定」」
      ('policy', <String>[]),
    ]) {
      appTest('推摇杆（${head ? '头' : '走路'}）$pose：弹 $want', (t) async {
        final r = await pumpApp(t, userPhone, tweak: (r) {
          live(r);
          full(r);
          r.studio.state!['posture'] = pose;
          if (head) r.stickMode = StickMode.head;
        });
        await settle(t);
        final said = <String>[];
        r.toasts.listen((x) => said.add(x.text));
        final g = await t.startGesture(t.getCenter(find.byType(Joystick).first));
        await g.moveBy(const Offset(0, -60));
        for (var i = 0; i < 20; i++) {
          await t.pump(const Duration(milliseconds: 100));
        }
        expect(said, want);
        await g.up();
        await settle(t);
        await done(t, r);
      });
    }
  }

  appTest('「动作」菜单：说先点哪个，旁边就是那个键；能走了、没登录时不写', (t) async {
    for (final (pose, say, key) in [
      ('sitting', '坐着呢，先站起来', '站立锁定'),
      ('holding', '先点「开始走路」，它才会做动作', '开始走路'),
      ('policy', null, null),
      (null, null, null),
    ]) {
      final r = await pumpApp(t, userPhone, tweak: (r) {
        live(r);
        full(r);
        r.studio.state!['posture'] = pose;
        if (pose == null) {
          r.studio
            ..status = 'login'
            ..state = null;
        }
      });
      await settle(t);
      await tapOn(t, tx('动作 ▾'), waits: 6);
      Finder inMenu(Finder f) => find.descendant(of: find.byType(BottomSheet), matching: f);
      expect(inMenu(tx('深蹲')), findsOneWidget, reason: '$pose');
      for (final x in ['坐着呢，先站起来', '先点「开始走路」，它才会做动作', '站立锁定', '开始走路']) {
        expect(inMenu(tx(x)), x == say || x == key ? findsOneWidget : findsNothing, reason: '$pose：$x');
      }
      await done(t, r);
    }
  });

  test('打开 App 时手机蓝牙没开：记得住原因', () async {
    final d = Duck(id, 'duck-3f2a');
    final r = await robotIn(World()..ducks.add(d), known: [{'id': d.id, 'name': 'duck', 'host': d.host}], current: d.id);
    addTearDown(r.dispose);
    r.bleStatus = BleStatus.poweredOff;
    expect(await r.launch(), 'home');
    expect(r.connectError, describe(QError('ble_off')));
  });

  test('没连上的原因，后来 WiFi 连上了就不要了：以后断了不再写它', () async {
    final d = Duck(id, 'duck-3f2a', ip: '192.168.0.23')
      ..ble = false
      ..wifi = false;
    final r = await robotIn(World()..ducks.add(d), known: [{'id': d.id, 'name': 'duck', 'ip': d.ip, 'ssid': 'Home', 'host': d.host}], current: d.id);
    addTearDown(r.dispose);
    r.connectError = describe(QError('gatt'));
    d.wifi = true;
    r.studio.onChange?.call();
    expect(r.connectError, isNotNull, reason: '还没连上，原因留着');
    unawaited((r.studio..ip = d.ip).open());
    for (var i = 0; i < 100 && !r.studioReady; i++) {
      await Future<void>.delayed(const Duration(milliseconds: 20));
    }
    expect(r.studioReady, true);
    expect(r.connectError, null);
    r.connectError = '别的话'; // 连着的时候新说的（比如加一只时没给蓝牙权限）不去动它
    r.media.onChange?.call();
    expect(r.connectError, '别的话');
  });

  appTest('手机蓝牙没开：遥控页的键是「打开蓝牙」，打开以后变回「再试」；没给权限的给「去设置」', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) {
      offline(r);
      r.connectError = describe(QError('ble_off'));
      r.bleStatus = BleStatus.poweredOff;
    });
    await settle(t);
    expect([tx('打开蓝牙').evaluate().length, tx('再试').evaluate().length], [1, 0]);
    r.bleStatus = BleStatus.ready;
    r.changed();
    await settle(t);
    expect([tx('打开蓝牙').evaluate().length, tx('再试').evaluate().length], [0, 1]);
    r.connectError = describe(QError('permission_forever'));
    r.changed();
    await settle(t);
    expect([tx('去设置').evaluate().length, tx('再试').evaluate().length], [1, 0]);
    await done(t, r);
  });

  appTest('存过的 WiFi 也要再输密码：空着不发，说要输', (t) async {
    final sent = <String>[];
    final r = await pumpApp(t, userPhone, page: () => const PairWifi(), tweak: (r) {
      ble(r);
      r.netStatus = {'state': 'disconnected'};
      r.phoneSsid = null;
      r.onWifiScan = () async => [...manyNets];
      r.onWifiConnect = (s, p) async {
        sent.add('$s/$p');
        return null;
      };
    });
    await tapOn(t, tx('TP-LINK_5G_LivingRoom_Extender01'));
    expect(tx('WiFi 密码（存过的也要再输）'), findsOneWidget);
    await tapOn(t, tx('连接'));
    await settle(t);
    expect(sent, isEmpty);
    expect(tx('要输密码'), findsOneWidget);
    await done(t, r);
  });
}
