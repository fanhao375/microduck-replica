// 记着好几只时，点进哪一层都看得出现在是哪一只：子页面最上面、配 WiFi、输 PIN、指令记录、反馈问题
import 'dart:async';

import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/ui/duck_page.dart';
import 'package:fanduck/ui/ducks.dart';
import 'package:fanduck/ui/feedback.dart';
import 'package:fanduck/ui/func_record.dart';
import 'package:fanduck/ui/home_states.dart';
import 'package:fanduck/ui/me_about.dart';
import 'package:fanduck/ui/me_login.dart';
import 'package:fanduck/ui/me_page.dart';
import 'package:fanduck/ui/me_update.dart';
import 'package:fanduck/ui/pair.dart';
import 'package:fanduck/ui/pair_hotspot.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/data.dart';
import 'support/harness.dart';

const idA = '98:D6:BB:12:3F:2A', idB = '98:D6:BB:77:98:D6';

/// 记着 3F2A 和 98D6，现在是 3F2A
void two(FakeRobot r) {
  r.known = [
    KnownRobot(idA, 'duck', '192.168.100.123', 'Home', 'duck-aaaa'),
    KnownRobot(idB, 'duck', '192.168.100.145', 'Home', 'duck-bbbb'),
  ];
  r.currentId = idA;
}

void main() {
  final pages = <String, Widget Function()>{
    '录一段动作': () => const FuncRecordPage(),
    '软件更新': () => const UpdatePage(),
    '登录密码': () => const LoginPage(),
  };
  for (final e in pages.entries) {
    appTest('${e.key}：记着两只就写着是哪只，点它不会走；只有一只不写', (t) async {
      var r = await pumpApp(t, userPhone, page: e.value, tweak: two);
      await settle(t);
      expect(find.descendant(of: find.byType(DuckTag), matching: tx('3F2A')), findsOneWidget);
      await t.tap(find.byType(DuckTag), warnIfMissed: false);
      await settle(t);
      expect(find.byType(DuckPage), findsNothing);
      await done(t, r);
      r = await pumpApp(t, userPhone, page: e.value, tweak: (r) => setDucks(r, 1));
      await settle(t);
      expect(find.byType(DuckTag), findsNothing);
      await done(t, r);
    });
  }

  appTest('说的不是现在这只的几页不挂牌子', (t) async {
    for (final p in <Widget Function()>[() => const AboutPage(), () => const PairBle(onboarding: false), () => const PairHotspot(onboarding: false)]) {
      final r = await pumpApp(t, userPhone, page: p, tweak: two);
      await settle(t);
      expect(find.byType(DuckTag), findsNothing, reason: '${p()}');
      await done(t, r);
    }
  });

  appTest('手机连的是 98D6 的热点：配 WiFi 时写的是 98D6，不是现在这只', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairHotspotWifi(fromPair: true, onboarding: false), tweak: (r) {
      offline(r);
      two(r);
      r.phoneOnWifi = true;
      r.phoneSsid = 'Microduck-bbbb';
      hot(r)
        ..hname = 'duck-bbbb'
        ..hs = 'Microduck-bbbb';
    });
    await settle(t);
    expect(tx('让 microduck-98D6 连上家里的 WiFi'), findsOneWidget);
    expect(find.textContaining('3F2A'), findsNothing);
    await tapOn(t, find.textContaining('TP-LINK_5G').first);
    await t.enterText(find.byType(TextField).last, '12345678');
    await t.pump();
    await tapOn(t, tx('连接'));
    await settle(t);
    expect(find.descendant(of: find.byType(BottomSheet), matching: find.textContaining('让 microduck-98D6 去连「')), findsOneWidget);
    await done(t, r);
  });

  appTest('横着拿手机输 PIN，标题收起来了也看得到是哪只、去哪看', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: (r) {
      offline(r);
      two(r);
    });
    unawaited(askPinDialog(t.element(find.byType(PairBle)), 3));
    await settle(t);
    expect(tx('输入 microduck-3F2A 的 PIN'), findsOneWidget);
    expect(tx('6 位数字'), findsOneWidget);
    setPhone(t, userPhone.landscape);
    t.view.viewInsets = FakeViewPadding(bottom: 210 * userPhone.dpr);
    await settle(t);
    expect(tx('输入 microduck-3F2A 的 PIN'), findsNothing);
    expect(tx('microduck-3F2A 的 6 位 PIN'), findsOneWidget);
    expect(tx('贴纸上序列号的后 6 位，还能试 3 次，都错会锁住'), findsOneWidget);
    await done(t, r);
  });

  appTest('指令记录分得清发给谁；反馈问题写着打包的是哪只', (t) async {
    String? copied;
    var r = await pumpApp(t, userPhone, page: () => const CmdLogPage(), tweak: (r) {
      two(r);
      r.logCmd('robot.do', {'skill': 'roulade'}, 'WiFi', 'ok', 12);
      r.currentId = idB;
      r.logCmd('robot.do', {'skill': 'crouch'}, 'WiFi', 'ok', 12);
    });
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (c) async {
      if (c.method == 'Clipboard.setData') copied = (c.arguments as Map)['text'] as String?;
      return null;
    });
    await settle(t);
    await tapOn(t, tx('复制全部'));
    expect(copied, contains(RegExp(r'98D6  robot\.do.*crouch')));
    expect(copied, contains(RegExp(r'3F2A  robot\.do.*roulade')));
    await done(t, r);
    r = await pumpApp(t, userPhone, page: () => const FeedbackPage(), tweak: two);
    await settle(t);
    expect(tx('打包 microduck-3F2A 的运行记录，找人帮你看'), findsOneWidget);
    await done(t, r);
  });

  appTest('躺着时要站起来、忘记后要取消配对：卡上写着是哪只', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) {
      fullRobot(r);
      two(r);
      r.studio.state!['tilt_deg'] = 80.0;
    });
    await settle(t);
    final c = t.element(find.byType(Scaffold).first);
    unawaited(okToStand(c));
    await settle(t);
    expect(tx('microduck-3F2A 现在是躺着的'), findsOneWidget);
    await tapOn(t, tx('取消'));
    await settle(t);
    unawaited(bondLeft(c, r.known.last));
    await settle(t);
    expect(tx('还差一步：取消 microduck-98D6 的配对'), findsOneWidget);
    expect(find.textContaining('地址是 $idB 的才是它'), findsOneWidget);
    await tapOn(t, tx('知道了'));
    await done(t, r);
  });
}
