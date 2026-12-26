// 会摔、会夹手的那几样：没真软下来不说「已卸力」；叫它停就真的停；它会自己走时说一声
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/ui/duck_page.dart';
import 'package:fanduck/ui/ducks.dart';
import 'package:fanduck/ui/home_states.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/data_play.dart';
import 'support/ducks.dart';
import 'support/harness.dart';

const id = '98:D6:BB:12:3F:2A';
const holdIt = '没卸力：先扶住它，再点一次。还不行就关电源';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  Future<void> ms(int n) => Future<void>.delayed(Duration(milliseconds: n));
  Future<void> until(bool Function() ok, {int max = 5000}) async {
    for (var t = 0; !ok(); t += 20) {
      if (t > max) fail('等了 $max 毫秒也没等到');
      await ms(20);
    }
  }

  group('卸力', () {
    late WorldRobot r;
    late Duck d;
    setUp(() async {
      d = Duck(id, 'duck-3f2a', ip: '192.168.0.23')..limps = false;
      final w = World()..ducks.add(d);
      r = await robotIn(w, known: [{'id': d.id, 'name': 'duck', 'ip': d.ip, 'ssid': 'Home', 'host': d.host}], current: d.id);
      await until(() => r.studioReady && r.controlOpen);
      r.said.clear();
      Robot.limpWait = const Duration(seconds: 3);
    });
    tearDown(() {
      Robot.limpWait = const Duration(seconds: 9);
      r.dispose();
    });
    void says(String? estop, [String posture = 'walking']) =>
        r.studio.state = {...?r.studio.state, 'posture': posture, if (estop != null) 'estop': {'state': estop}};

    test('它收到了、还没软：不说「已卸力」；真软了才说', () async {
      final go = r.relax();
      await ms(300);
      says('pending');
      await ms(900);
      expect(r.said, ['正在卸力，先扶住它']);
      expect(await r.relax(), false, reason: '等着的时候再点');
      expect([r.said.length, d.got.where((e) => e == 'Studio relax').length], [2, 1], reason: '再点也有话说，但不重发');
      says('confirmed', 'limp');
      expect(await go, true);
      await ms(1);
      expect(r.said.last, '已卸力');
    });

    test('卸不下来：叫人扶住、关电源，不叫人等', () async {
      final go = r.relax();
      await ms(1700);
      says('unavailable');
      expect(await go, false);
      await ms(1);
      expect(r.said.last, holdIt);
    });

    test('上一次没卸成的还挂着，这一次卸成了：照实说卸成了', () async {
      says('unavailable');
      final go = r.relax();
      await ms(200);
      says('unavailable');
      await ms(200);
      says('confirmed', 'limp');
      expect(await go, true);
      await ms(1);
      expect(r.said.last, '已卸力');
    });

    test('一直没报软了：也叫人扶住', () async {
      expect(await r.relax(), false);
      await ms(1);
      expect(r.said.last, holdIt);
    });

    test('老软件不报 estop：看姿势', () async {
      final go = r.relax();
      await ms(200);
      says(null, 'limp');
      expect(await go, true);
      await ms(1);
      expect(r.said.last, '已卸力');
    });

    test('等的时候换了一只：不说话', () async {
      final go = r.relax();
      await ms(200);
      await r.forget(d.id);
      expect(await go, false);
      await ms(1);
      expect(r.said.where((e) => e.contains('卸力：') || e == '已卸力'), isEmpty);
    });
  });

  test('只连着蓝牙：「站立锁定」马上让它停，不等 WiFi', () async {
    final d = Duck(id, 'duck-3f2a')..bleTakesToo = {'robot.enable'};
    final r = await robotIn(World()..ducks.add(d), known: [{'id': d.id, 'name': 'duck', 'host': d.host}], current: d.id);
    addTearDown(r.dispose);
    await r.launch();
    await until(() => r.bleConnected);
    d.got.clear();
    final t0 = DateTime.now();
    expect(await r.still(), true);
    expect(d.got, ['蓝牙 robot.enable']);
    expect(DateTime.now().difference(t0).inMilliseconds, lessThan(2500));
  });

  test('追激光没关掉：不接着开自由活动，说出来', () async {
    final d = Duck(id, 'duck-3f2a')..bleTakesToo = {'robot.autonomous'}; // 追激光那条它不收
    final r = await robotIn(World()..ducks.add(d), known: [{'id': d.id, 'name': 'duck', 'host': d.host}], current: d.id);
    addTearDown(r.dispose);
    await r.launch();
    await until(() => r.bleConnected);
    r.gameOn = {'laser': true, 'soccer': false, 'autonomous': false};
    d.got.clear();
    r.said.clear();
    expect(await r.setGame('autonomous', true), false);
    await ms(1);
    expect(d.got, isEmpty);
    expect([r.said.last, r.gameOn!['laser']], ['「追激光」没关掉，再试一次', true]);
  }, timeout: const Timeout(Duration(seconds: 40)));

  appTest('在电脑、手柄上打开的自由活动：开关跟着变，遥控页提一句，换一只时会问', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) {
      full(r);
      r.studio.state!['posture'] = 'holding';
      r.gameOn = {'laser': false, 'soccer': false, 'autonomous': false};
      setPad(r, pad(m: motion(), ms: studioMotion()));
    });
    await settle(t);
    expect(has('它会自己走'), findsNothing);
    setPad(r, pad(m: motion()..['mode_states'] = {'autonomous': true}, ms: studioMotion()));
    r.changed();
    await settle(t);
    expect(modeOn(r, 'autonomous'), true);
    expect(tx('开着「自由活动」，它会自己走'), findsOneWidget);
    bool? leave;
    mayLeaveDuck(t.element(find.byType(HomeAlert))).then((v) => leave = v);
    await t.pump(const Duration(seconds: 2));
    await settle(t);
    expect(has('还会自己走'), findsWidgets);
    await tapOn(t, tx('取消'));
    expect(leave, false);
    await done(t, r);
  });

  appTest('断开连接：点了先问一句再断，写已断开；开着自由活动时先问', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const DuckPage(), tweak: (r) {
      full(r);
      r.studio.state!['posture'] = 'holding';
      setPad(r, pad(m: motion()..['mode_states'] = {'autonomous': true}, ms: studioMotion()));
    });
    await settle(t);
    final name = r.duckName, n = r.known.length;
    await tapOn(t, tx('断开连接'));
    await t.pump(const Duration(seconds: 2));
    await settle(t);
    expect(has('断开以后没人看着它'), findsWidgets);
    await tapOn(t, tx('取消'));
    expect(r.anyLink, true);
    setPad(r, pad(m: motion(), ms: studioMotion()));
    r.gameOn = {'laser': false, 'soccer': false, 'autonomous': false};
    r.changed();
    await settle(t);
    await tapOn(t, tx('断开连接'));
    await settle(t);
    expect(has('点「连接」就能连回来'), findsWidgets);
    await tapOn(t, tx('取消'));
    expect([r.anyLink, r.hungUp], [true, false]);
    await tapOn(t, tx('断开连接'));
    await settle(t);
    await tapOn(t, tx('断开'));
    await t.pump(const Duration(seconds: 2));
    await settle(t);
    expect([r.anyLink, r.hungUp, r.link, r.duckName, r.known.length], [false, true, DuckLink.off, name, n]);
    expect(tx('断开连接'), findsNothing);
    expect(tx('没连上'), findsOneWidget);
    expect(tx('连接'), findsOneWidget);
    expect(has('灯在不在闪'), findsNothing);
    t.state<NavigatorState>(find.byType(Navigator).first).pushReplacement(MaterialPageRoute<void>(builder: (_) => const Scaffold(body: HomeAlert())));
    await settle(t);
    expect(tx('已断开连接'), findsOneWidget);
    await done(t, r);
  });

  appTest('WiFi 断了、蓝牙还在，它又开着会自己走的：说怎么让它停', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) {
      full(r);
      r.gameOn = {'laser': false, 'soccer': false, 'autonomous': true};
    });
    await settle(t);
    mismatch(r);
    r.gameOn = {'laser': false, 'soccer': false, 'autonomous': true};
    r.changed();
    await settle(t);
    expect(r.link, DuckLink.bleOnly);
    expect(tx('它会自己走，看好它'), findsOneWidget);
    expect(tx('要它停，点「站立锁定」'), findsOneWidget);
    await done(t, r);
  });

  appTest('它的主程序停了：叫人扶住、关电源；App 关不了它，也不叫人去点关机', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) {
      full(r);
      r.studio.state!['posture'] = 'absent';
    });
    await settle(t);
    expect(has('先扶住它。一直这样就关电源再开'), findsWidgets);
    expect([r.shutdownRoute, r.shutdownBlockedWhy], [null, '它没反应，App 关不了它']);
    await done(t, r);
  });
}
