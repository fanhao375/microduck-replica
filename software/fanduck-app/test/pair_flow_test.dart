// 加一只、连 WiFi、它的热点：点下去真的到了该去的地方，连的真的是点的那一只，没成时说原因
import 'dart:async';

import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/hotspot.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/ui/home.dart';
import 'package:fanduck/ui/net_warn.dart';
import 'package:fanduck/ui/pair.dart';
import 'package:fanduck/ui/pair_hotspot.dart';
import 'package:fanduck/ui/pair_ways.dart';
import 'package:flutter/services.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/data.dart';
import 'support/harness.dart';

/// 后 4 位是 [tail] 的那一行的「连接」
Finder connectOf(String tail) => find.descendant(
  of: find.ancestor(of: find.textContaining(tail, findRichText: true), matching: find.byType(Row)).first,
  matching: tx('连接'),
);

/// 照真的 Robot：连上了才换成那只、才记住
Future<void> join(FakeRobot r, String id, String name) async {
  if (!r.known.any((k) => k.id == id)) r.known.insert(0, KnownRobot(id, name, null));
  r.currentId = id;
  r.ble.on = true;
  r.bleState = 'connected';
  r.changed();
}

List<String> tailsOf(WidgetTester t) => [
  for (final f in ['98D6', '3F2A', '1122', '3344'])
    if (find.textContaining(f, findRichText: true).evaluate().isNotEmpty) f,
]..sort((a, b) => t.getTopLeft(find.textContaining(a, findRichText: true)).dy.compareTo(t.getTopLeft(find.textContaining(b, findRichText: true)).dy));

void main() {
  appTest('第一次用：找到、连上、连 WiFi、进首页', (t) async {
    final ids = <String>[], sent = <String>[];
    final r = await pumpApp(t, userPhone, page: () => const PairBle(), tweak: (r) {
      fresh(r);
      r.setupDone = false;
      r.phoneOnWifi = true;
      r.phoneSsid = 'CMCC-AbCd';
      r.found = [...foundMany];
      r.onConnect = (id, name) {
        ids.add(id);
        return join(r, id, name);
      };
      r.onWifiScan = () async => [...manyNets];
      r.onWifiConnect = (s, p) async {
        sent.add('$s $p');
        r.netStatus = {'state': 'connected', 'ssid': s, 'ip4': '192.168.100.123/24', 'signal': 72};
        r.reachable = true;
        return '192.168.100.123';
      };
    });
    expect(tx('找到 4 只'), findsOneWidget);
    expect(connectOf('1122'), findsNothing, reason: '连着别的手机的不给键');
    await tapOn(t, connectOf('3F2A'));
    await settle(t);
    expect(ids, ['A8:42:E3:4D:3F:2A'], reason: '点哪一行就连哪一只');
    expect(tx('连上了'), findsOneWidget);
    await tapOn(t, tx('下一步：连 WiFi'));
    await settle(t);
    // 手机正连着的那个已经点开了
    await t.enterText(find.byType(TextField), '1234567');
    await tapOn(t, tx('连接'));
    expect(tx('密码至少 8 位'), findsOneWidget);
    expect(sent, isEmpty);
    await t.enterText(find.byType(TextField), '12345678');
    await tapOn(t, tx('连接'));
    await settle(t);
    expect(sent, ['CMCC-AbCd 12345678']);
    expect(find.byType(PairWifi), findsNothing);
    expect(find.byType(HomeShell), findsOneWidget);
    expect(r.setupDone, true);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('加一只：附近找到的是记着的那只，走「换一只」；新的才重新配对', (t) async {
    final fresh = <String>[], used = <String>[];
    void both(FakeRobot r) {
      offline(r);
      r.found = [...foundMany];
      r.onUse = (k) async {
        used.add(k.id);
        return true;
      };
      r.onConnect = (id, name) {
        fresh.add(id);
        return join(r, id, name);
      };
    }

    var r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: both);
    await tapOn(t, connectOf('3F2A'));
    await settle(t);
    expect([used, fresh], [['A8:42:E3:4D:3F:2A'], <String>[]]);
    expect(find.byType(PairBle), findsNothing);
    expect(NavState.of(r).tab, HomeTab.remote);
    await done(t, r);

    used.clear();
    r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: (r) {
      both(r);
      r.netStatus = {'state': 'disconnected'};
    });
    NavState.of(r).go(HomeTab.mine);
    await settle(t);
    await tapOn(t, connectOf('3344'));
    await settle(t);
    expect([used, fresh], [<String>[], ['A8:42:E3:4D:33:44']]);
    expect(tx('连上了 microduck-3344'), findsOneWidget);
    expect(NavState.of(r).tab, HomeTab.remote);
    expect(find.byType(PairWifi), findsOneWidget, reason: '它还没连 WiFi，接着连');
    await tapOn(t, tx('返回'));
    await settle(t);
    expect(find.byType(PairWifi), findsNothing);
    expect(find.textContaining('3344', findRichText: true), findsWidgets, reason: '遥控页左上角是新名字');
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('现在这只还会自己走：加新的、输 IP 以前都先问', (t) async {
    final went = <String>[];
    void roaming(FakeRobot r) {
      ble(r);
      r.gameOn = {'autonomous': true};
      r.found = [...foundMany];
      r.onConnect = (id, name) async => went.add(id);
      r.onConnectWifi = (ip) async => went.add(ip);
    }

    var r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: roaming);
    await tapOn(t, connectOf('3344'));
    expect(tx('microduck-98D6 还会自己走'), findsOneWidget);
    t.state<NavigatorState>(find.byType(Navigator).first).pop(); // 点旁边、按返回：不换了
    await settle(t);
    expect(went, isEmpty);
    expect(find.byType(PairBle), findsOneWidget);
    expect(connectOf('3344'), findsOneWidget, reason: '不想换了：键又能点');
    await tapOn(t, connectOf('3344'));
    await tapOn(t, tx('直接换'));
    await settle(t);
    expect(went, ['A8:42:E3:4D:33:44']);
    await done(t, r);

    went.clear();
    r = await pumpApp(t, userPhone, page: () => const PairWaysPage(), tweak: roaming);
    await tapOn(t, tx('输入 IP 连接'));
    await t.enterText(find.byType(TextField), '192.168.100.77');
    await tapOn(t, tx('连接'));
    expect(tx('microduck-98D6 还会自己走'), findsOneWidget);
    t.state<NavigatorState>(find.byType(Navigator).first).pop();
    await settle(t);
    expect(went, isEmpty);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('没连上：说原因、能再点；自己取消的不说；离开这一页就收掉', (t) async {
    Object? err = QError('gatt');
    final r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: (r) {
      offline(r);
      r.found = [foundMany[3]];
      r.onConnect = (id, name) async {
        // 照真的 Robot：自己取消的不写原因
        if (!isMoot(err)) r.connectError = describe(err);
        r.changed();
        throw err!;
      };
    });
    await tapOn(t, connectOf('3344'));
    await settle(t);
    expect(has('没连上'), findsOneWidget);
    err = QError('cancel');
    r.connectError = null; // 真的 connect 一开始就清掉
    await tapOn(t, connectOf('3344'));
    await settle(t);
    expect(has('没连上'), findsNothing);
    expect(has('取消'), findsNothing);
    expect(tx('找到它了'), findsOneWidget);
    r.connectError = '没连上';
    await tapOn(t, tx('返回'));
    await settle(t);
    expect(r.connectError, null);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('几只：手机贴着哪只，哪只排最上面；信号随便跳一下不换位', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: (r) {
      offline(r);
      r.found = [...foundMany];
    });
    expect(tailsOf(t), ['98D6', '3F2A', '1122', '3344']);
    Future<void> hear(Map<String, int> now) async {
      r.found = [for (final f in foundMany) FoundRobot(f.id, f.name, now[f.tail] ?? f.rssi, busy: f.busy)];
      r.changed();
      await t.pump(const Duration(milliseconds: 100));
    }

    await hear({'3F2A': -44});
    expect(tailsOf(t).first, '98D6', reason: '只跳了一下');
    for (var i = 0; i < 12; i++) {
      await hear({'3F2A': -40, '98D6': -70});
    }
    expect(tailsOf(t).first, '3F2A');
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('附近找得到几只、就是没有自己那只：找满一轮就给「换个办法」', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairBle(), tweak: (r) {
      fresh(r);
      r.found = [...foundMany];
    });
    await settle(t);
    expect(tx('连不上？换个办法 ›'), findsNothing, reason: '刚开始找，先不摆出来');
    await t.pump(const Duration(seconds: 16));
    await settle(t);
    expect(tx('找到 4 只'), findsOneWidget);
    await tapOn(t, tx('连不上？换个办法 ›'));
    await settle(t);
    expect(find.byType(PairWaysPage), findsOneWidget);
    await done(t, r);
  });

  appTest('只有 WiFi 连着：换 WiFi 先叫人把蓝牙连上，WiFi 不断；连上了自己开始找', (t) async {
    final ids = <String>[];
    final r = await pumpApp(t, userPhone, page: () => const PairWifi(onboarding: false), tweak: (r) {
      fullRobot(r);
      r.media
        ..state = 'live'
        ..control = true;
      r.ble.on = false;
      r.bleState = 'idle';
      r.onConnect = (id, name) {
        ids.add(id);
        return join(r, id, name);
      };
      r.onWifiScan = () async => [...manyNets];
    });
    await settle(t);
    expect(r.linked, true, reason: '画面那条路通着');
    expect(tx('换 WiFi 要用蓝牙，手机拿到它旁边'), findsOneWidget);
    expect(find.byType(TextField), findsNothing);
    final now = r.currentId;
    await tapOn(t, tx('连接'));
    await settle(t);
    expect(ids, [now], reason: '连的还是现在这只');
    expect([r.media.state, r.studioReady], ['live', true]);
    expect(tx('换 WiFi 要用蓝牙，手机拿到它旁边'), findsNothing);
    expect(tx('TP-LINK_5G_LivingRoom_Extender01'), findsWidgets);
    await done(t, r);
  });

  appTest('手机蓝牙没开：说一句、给键；打开了自己接着找', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairBle(), tweak: (r) {
      fresh(r);
      r.bleStatus = BleStatus.poweredOff;
      r.found = [foundMany[1]];
    });
    expect(tx('手机蓝牙没开'), findsOneWidget);
    expect(tx('打开蓝牙'), findsOneWidget);
    expect(tx('连接'), findsNothing);
    r.bleStatus = BleStatus.ready;
    r.changed();
    await settle(t);
    expect(tx('找到它了'), findsOneWidget);
    expect(connectOf('3F2A'), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('找到一半蓝牙用不了：马上说；原来那只没连上的话不算这一页的', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: (r) {
      offline(r);
      r.found = [foundMany[3]];
    });
    r.connectError = '没连上，靠近点再试';
    r.changed();
    await settle(t);
    expect(tx('找到它了'), findsOneWidget);
    r.connectError = describe(QError('no_ble'));
    r.changed();
    await settle(t);
    expect(has('打开手机蓝牙'), findsOneWidget);
    expect(tx('再找一次'), findsOneWidget);
    expect(connectOf('3344'), findsOneWidget, reason: '找到过的还能点');
    r.connectError = null; // 真的 startScan 一开始就清掉
    await tapOn(t, tx('再找一次'));
    await settle(t);
    expect(tx('找到它了'), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('PIN：没输满 6 位点不动；输错再问时说「不对」', (t) async {
    final got = <String?>[];
    final r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: offline);
    void ask(int left) => unawaited(askPinDialog(t.element(find.byType(PairBle)), left).then(got.add));
    ask(2);
    await settle(t);
    expect(tx('输入 microduck-98D6 的 PIN'), findsOneWidget);
    expect(has('还能试 2 次'), findsOneWidget);
    await t.enterText(find.byType(TextField), '12a34');
    await tapOn(t, tx('确定'));
    expect(got, isEmpty);
    await t.enterText(find.byType(TextField), '123456');
    await tapOn(t, tx('确定'));
    await settle(t);
    expect(got, ['123456']);
    ask(1);
    await settle(t);
    expect(has('不对，再试一次\n还能试 1 次'), findsOneWidget);
    await tapOn(t, tx('取消'));
    await settle(t);
    expect(got, ['123456', null]);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('连 WiFi 没连上：原因写在那一行，密码还在；中途走开的弹一下', (t) async {
    final wait = Completer<void>();
    var first = true;
    final r = await pumpApp(t, userPhone, page: () => const PairWifi(onboarding: false), tweak: (r) {
      ble(r);
      r.onWifiScan = () async => [...manyNets];
      r.onWifiConnect = (s, p) async {
        if (!first) await wait.future;
        first = false;
        throw QError('wifi', '密码不对，注意大小写，再输一次');
      };
    });
    await tapOn(t, tx('CMCC-AbCd'));
    await t.enterText(find.byType(TextField), 'abcdefgh');
    await tapOn(t, tx('连接'));
    await settle(t);
    expect(tx('密码不对，注意大小写，再输一次'), findsOneWidget);
    expect(t.widget<TextField>(find.byType(TextField)).controller!.text, 'abcdefgh');
    await tapOn(t, tx('连接'));
    await settle(t);
    expect(tx('手机别走远，最多等 1 分钟'), findsOneWidget);
    await tapOn(t, tx('返回'));
    await settle(t);
    expect(find.byType(PairWifi), findsNothing);
    wait.complete();
    await settle(t);
    expect(find.descendant(of: find.byType(SnackBar), matching: has('密码不对')), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('它连上了、手机连不到它：说怎么办；手机也连过去以后自己接着走', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairWifi(), tweak: (r) {
      ble(r);
      r.setupDone = false;
      r.netStatus = {'state': 'disconnected'};
      r.onWifiScan = () async => [...manyNets];
      r.onWifiConnect = (s, p) async {
        r.netStatus = {'state': 'connected', 'ssid': s, 'ip4': '192.168.100.123/24', 'signal': 72};
        r.studio.status = 'off';
        r.media.state = 'lost';
        r.reachable = false;
        return '192.168.100.123';
      };
    });
    await tapOn(t, tx('CMCC-AbCd'));
    await t.enterText(find.byType(TextField), 'abcdefgh');
    await tapOn(t, tx('连接'));
    for (var i = 0; i < 90; i++) {
      await t.pump(const Duration(milliseconds: 100));
    }
    expect(find.byType(NetWarnCard), findsOneWidget);
    expect(tx('知道了，下一步'), findsOneWidget);
    expect(tx('先不管'), findsNothing);
    r.reachable = true;
    r.changed();
    await settle(t);
    await settle(t);
    expect(find.byType(PairWifi), findsNothing);
    expect(r.setupDone, true);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('它的热点：选 WiFi、先问一句、把它找回来、进首页', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairWaysPage(onboarding: true), tweak: (r) {
      fresh(r);
      r.setupDone = false;
      r.phoneOnWifi = true;
      r.phoneSsid = 'Microduck-98d6';
      hot(r);
    });
    await tapOn(t, tx('先连它的热点'));
    await settle(t);
    await tapOn(t, tx('我连上了'));
    await settle(t);
    expect(find.byType(PairHotspotWifi), findsOneWidget);
    await tapOn(t, tx('CMCC-AbCd'));
    await t.enterText(find.byType(TextField), 'abcdefgh');
    await tapOn(t, tx('连接'));
    expect(has('手机会断开'), findsOneWidget);
    await tapOn(t, tx('取消'));
    await settle(t);
    expect(hot(r).find, FindState.idle, reason: '取消了就什么都没发生');
    await tapOn(t, tx('连接'));
    await tapOn(t, tx('连接'));
    await settle(t);
    expect(tx('正在找它…'), findsOneWidget);
    expect(has('手机连回「'), findsOneWidget);
    // 没连成、热点又回来了：回到选 WiFi，原因写在那一行
    hot(r)
      ..failText = '密码不对'
      ..put(FindState.failed);
    await settle(t);
    expect(tx('让它连上家里的 WiFi'), findsOneWidget);
    expect(tx('密码不对'), findsOneWidget);
    await tapOn(t, tx('连接'));
    await tapOn(t, tx('连接'));
    await settle(t);
    hot(r).put(FindState.many, many: ['192.168.100.123']);
    await settle(t);
    expect(tx('找到 1 只'), findsOneWidget);
    await tapOn(t, tx('连接'));
    await settle(t);
    expect(find.byType(PairHotspotWifi), findsNothing);
    expect(find.byType(HomeShell), findsOneWidget);
    expect(r.setupDone, true);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('打开 App：找到上次那只去首页，它没连 WiFi 就接着连，一只都没有就去找', (t) async {
    for (final (where, page) in [('home', HomeShell), ('wifi', PairWifi), ('pair', PairBle)]) {
      final r = await pumpApp(t, userPhone, page: () => const LaunchPage(), tweak: (r) {
        offline(r);
        r.onLaunch = () async => where;
      });
      expect(tx('正在找 microduck-98D6…'), findsOneWidget);
      await t.pump(const Duration(seconds: 1));
      await settle(t);
      expect(find.byType(LaunchPage), findsNothing, reason: where);
      expect(find.byType(page), findsOneWidget, reason: where);
      expect(errors, isEmpty, reason: where);
      await done(t, r);
    }
  });

  appTest('详细信息：复制它在电脑上的地址', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairHotspotWifi(fromPair: true, onboarding: true), tweak: (r) {
      offline(r);
      hot(r).hname = 'duck-98d6';
    });
    String? copied;
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (c) async {
      if (c.method == 'Clipboard.setData') copied = (c.arguments as Map)['text'] as String;
      return null;
    });
    await tapOn(t, tx('CMCC-AbCd'));
    await t.enterText(find.byType(TextField), 'abcdefgh');
    await tapOn(t, tx('连接'));
    await tapOn(t, tx('连接'));
    await settle(t);
    await tapOn(t, tx('详细信息'));
    await tapOn(t, tx('复制'));
    expect(copied, 'duck-98d6.local:8000');
    expect(errors, isEmpty);
    await done(t, r);
  });

  // 没连过 WiFi 的新鸭子一开机就开着自己的热点，蓝牙上也报「连着」
  const own = {'state': 'connected', 'ssid': 'Microduck-3f2a', 'signal': 0, 'ip4': '10.42.0.1/24', 'iface': 'wlan0'};

  appTest('新鸭子开着自己的热点：不说「已经连着」，还是让它连家里的 WiFi', (t) async {
    for (final first in [true, false]) {
      final r = await pumpApp(t, userPhone, page: () => PairBle(onboarding: first), tweak: (r) {
        fresh(r);
        r
          ..setupDone = !first
          ..phoneOnWifi = true
          ..phoneSsid = 'CMCC-AbCd'
          ..found = [...foundMany]
          ..onConnect = (id, name) async {
            r.netStatus = Map<String, dynamic>.from(own);
            await join(r, id, name);
          }
          ..onWifiScan = () async => [...manyNets];
      });
      await tapOn(t, connectOf('3F2A'));
      await settle(t);
      if (first) {
        await tapOn(t, tx('下一步：连 WiFi'));
        await settle(t);
      }
      expect(find.byType(PairWifi), findsOneWidget, reason: '第一次用=$first');
      expect(tx('就用这个'), findsNothing, reason: '第一次用=$first');
      expect(has('Microduck-3f2a'), findsNothing, reason: '第一次用=$first');
      expect(errors, isEmpty);
      await done(t, r);
    }
  });
}
