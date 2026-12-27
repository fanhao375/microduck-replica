// 启动、加一只、连 WiFi、它的热点
import 'dart:async';

import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/hotspot.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/ui/net_warn.dart';
import 'package:fanduck/ui/pair.dart';
import 'package:fanduck/ui/pair_hotspot.dart';
import 'package:fanduck/ui/pair_ways.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'case.dart';
import 'data.dart';

const _home = 'TP-LINK_5G_LivingRoom_Extender01';
const _noNet = {'state': 'disconnected'};

List<Case> pairCases() => [
  Case('启动-找上次那只', page: () => const LaunchPage(), tweak: offline),
  Case('启动-只记着IP', page: () => const LaunchPage(), tweak: (r) {
    offline(r);
    r.currentId = knownThree[1].id;
  }),
  // ---------------- 第一次用
  _first('第一次-正在找', (r) {}),
  _first('第一次-找到一只', (r) => r.found = [foundMany[1]]),
  _first('第一次-找到几只', (r) => r.found = [...foundMany]),
  _first('第一次-正在连', (r) {
    r.found = [...foundMany];
    _connecting(r, '读地址');
  }, act: (t, r) => tapOn(t, tx('连接'), last: false)),
  _first('第一次-没连上', (r) {
    r.found = [foundMany[1]];
    r.onConnect = (id, name) async => throw QError('gatt');
  }, act: (t, r) => tapOn(t, tx('连接'))),
  Case('第一次-连上了', page: () => const PairBle(), tweak: (r) {
    ble(r);
    r.netStatus = _noNet;
  }),
  Case('第一次-换一只', page: () => const PairBle(), tweak: (r) {
    ble(r);
    r.netStatus = _noNet;
    r.found = [...foundMany];
  }, act: (t, r) => tapOn(t, has('换一只'))),
  _first('第一次-没找到', (r) {}, act: (t, r) => t.pump(const Duration(seconds: 16))),
  _first('第一次-蓝牙没开', (r) => r.bleStatus = BleStatus.poweredOff),
  _first('第一次-位置信息没开', (r) => r.bleStatus = BleStatus.locationServicesDisabled),
  _first('第一次-没给权限', (r) => r.connectError = describe(QError('permission'))),
  _first('第一次-权限永久拒绝', (r) => r.permForever = true),
  // ---------------- 平时加一只
  _add('加一只-没连着,有记着的', (r) => r.found = [...foundMany]),
  _add('加一只-正连着一只', (r) => r.found = [...foundMany], from: ble),
  _add('加一只-只有连着的那只', (r) => r.found = [foundMany[0]], from: ble),
  _add('加一只-没找到别的', (r) => r.found = [foundMany[0]], from: ble, act: (t, r) => t.pump(const Duration(seconds: 16))),
  _add('加一只-要配对', (r) {
    r.found = [foundMany[3]];
    _connecting(r, '配对');
  }, act: (t, r) => tapOn(t, tx('连接'))),
  Case('换个办法', page: () => const PairWaysPage(), tweak: offline),
  Case('换个办法-IP正在连', page: () => const PairWaysPage(), tweak: (r) {
    offline(r);
    r.onConnectWifi = (v) => Completer<void>().future;
  }, act: (t, r) async {
    await tapOn(t, tx('输入 IP 连接'));
    await tapOn(t, tx('连接'));
  }),
  Case('IP框', page: () => const PairWaysPage(), tweak: ble, modal: 'dialog', act: (t, r) => tapOn(t, tx('输入 IP 连接'))),
  _pin('PIN框', [2]),
  _pin('PIN框-输错了', [2, 1]),
  // ---------------- 连 WiFi
  Case('WiFi-没连上', page: () => const PairWifi(onboarding: false), tweak: offline),
  Case('WiFi-找着', page: () => const PairWifi(), tweak: (r) {
    ble(r);
    r.netStatus = _noNet;
    r.onWifiScan = () => Completer<List<WifiNet>>().future;
  }),
  Case('WiFi-已经连着', page: () => const PairWifi(), tweak: (r) {
    ble(r);
    r.onWifiScan = () async => [...manyNets];
  }),
  Case('WiFi-换一个', page: () => const PairWifi(onboarding: false), tweak: (r) {
    ble(r);
    r.onWifiScan = () async => [...manyNets];
  }),
  Case('WiFi-空的', page: () => const PairWifi(onboarding: false), tweak: (r) {
    ble(r);
    r.onWifiScan = () async => [];
  }),
  Case('WiFi-没找成', page: () => const PairWifi(onboarding: false), tweak: (r) {
    ble(r);
    r.onWifiScan = () async => throw QError('timeout');
  }),
  _wifi('WiFi-点开', (r) {}, go: false),
  _wifi('WiFi-密码太短', (r) {}, pw: '123'),
  _wifi('WiFi-正在连', (r) => r.onWifiConnect = (s, p) => Completer<String?>().future),
  _wifi('WiFi-密码不对', (r) => r.onWifiConnect = (s, p) async => throw QError('wifi', '密码不对，注意大小写，再输一次')),
  _wifi('WiFi-找不到', (r) => r.onWifiConnect = (s, p) async =>
      throw QError('wifi', '它找不到这个 WiFi。拿近路由器再试，或者换 2.4G 的；隐藏的 WiFi 连不了')),
  _wifi('WiFi-连上了,手机连不到它', (r) => _joined(r, _home), pumps: 100),
  _wifi('WiFi-连上了,名字一样', (r) => _joined(r, 'CMCC-AbCd'), pumps: 100),
  Case('WiFi-手动输名字', page: () => const PairWifi(), tweak: (r) {
    ble(r);
    r.onWifiScan = () async => [...manyNets];
  }, modal: 'dialog', act: (t, r) => tapOn(t, has('手动输入'))),
  Case('WiFi-手动输好了', page: () => const PairWifi(onboarding: false), tweak: (r) {
    ble(r);
    r.onWifiScan = () async => [...manyNets];
  }, act: (t, r) async {
    await tapOn(t, has('手动输入'));
    await t.enterText(find.byType(TextField).last, '李四家');
    await tapOn(t, tx('好'));
  }),
  // ---------------- 它的热点
  Case('热点-三步', page: () => const PairHotspot(), tweak: (r) {
    fresh(r);
    hot(r);
  }),
  Case('热点-没连到', page: () => const PairHotspot(onboarding: false), tweak: (r) {
    offline(r);
    r.phoneOnWifi = true;
    r.phoneSsid = _home;
    hot(r).attachError = '手机还没连上它的热点。连了也不行，就关掉移动数据';
  }, act: (t, r) => tapOn(t, tx('我连上了'))),
  _hs('热点选WiFi-一列', (h) {}),
  _hs('热点选WiFi-上次那个没有了', (h) => h.last = {'ok': false, 'ssid': '李四家', 'reason': 'timeout', 'reason_text': '连上了但拿不到地址，可以再试一次'}),
  _hs('热点选WiFi-上次没连上', (h) => h.last = {'ok': false, 'ssid': '张三家的路由器_2.4G（别蹭）', 'reason': 'not_found', 'reason_text': '鸭子找不到这个 WiFi（名字对吗？离路由器近一点；隐藏的 WiFi 现在不支持）'}),
  _hs('热点选WiFi-点开', (h) {}, act: (t, r) => tapOn(t, tx('张三家的路由器_2.4G（别蹭）'))),
  _hs('热点选WiFi-要账号', (h) {}, act: (t, r) => tapOn(t, tx('Corp-Secure'))),
  _hs('热点选WiFi-要登录', (h) => h.st = 'login', act: (t, r) => tapOn(t, tx('登录'))),
  _hs('热点选WiFi-断了', (h) => h.st = 'off'),
  _hs('热点选WiFi-没回话', (h) {
    h.st = 'off';
    h.attachError = '热点刚开，等几秒再点一次';
  }),
  _hs('热点选WiFi-被拒', (h) => h.scanError = QError('refused', '不知道鸭子的配网状态：WiFi 功能现在用不了')),
  _hs('热点选WiFi-空', (h) => h.scanResult = HotspotScan([], true, null)),
  _hs('热点-连以前问一句', (h) {}, modal: 'sheet', act: _goConfirm),
  _hs('热点-找着', (h) {}, act: (t, r) => _finding(t, r, FindState.finding, [])),
  _hs('热点-找着,手机连回去了', (h) => h.robot.phoneSsid = _home, act: (t, r) => _finding(t, r, FindState.finding, [])),
  _hs('热点-找到一只', (h) {}, act: (t, r) => _finding(t, r, FindState.many, ['192.168.100.123'])),
  _hs('热点-找到几只,还在找', (h) {}, act: (t, r) => _finding(t, r, FindState.finding, ['192.168.100.123', '192.168.100.145'])),
  _hs('热点-找到几只', (h) {}, act: (t, r) => _finding(t, r, FindState.many, ['192.168.100.123', '192.168.100.145', '192.168.100.201'])),
  _hs('热点-没找到', (h) => h.robot.phoneSsid = 'CMCC-AbCd', act: (t, r) => _finding(t, r, FindState.timeout, [])),
  _hs('热点-没找到,手机连回去了', (h) => h.robot.phoneSsid = _home, act: (t, r) async {
    await _finding(t, r, FindState.timeout, []);
    await tapOn(t, tx('详细信息'));
  }),
];

/// 第一次用：什么都没记住
Case _first(String name, void Function(FakeRobot r) more, {Act? act}) => Case(name, page: () => const PairBle(), tweak: (r) {
  fresh(r);
  more(r);
}, act: act);

/// 平时来加一只
Case _add(String name, void Function(FakeRobot r) more, {void Function(FakeRobot r) from = offline, Act? act}) =>
    Case(name, page: () => const PairBle(onboarding: false), tweak: (r) {
      from(r);
      more(r);
    }, act: act);

/// 点了「连接」以后停在这一步
void _connecting(FakeRobot r, String step) => r.onConnect = (id, name) {
  r.bleState = 'connecting';
  r.connectStep = step;
  r.changed();
  return Completer<void>().future;
};

/// [lefts] 一次次来问时还能试几次
Case _pin(String name, List<int> lefts) =>
    Case(name, page: () => const PairBle(onboarding: false), tweak: offline, modal: 'dialog', act: (t, r) async {
      for (final n in lefts) {
        unawaited(askPinDialog(t.element(find.byType(PairBle)), n));
        await settle(t);
        if (n != lefts.last) await tapOn(t, tx('取消'));
      }
    });

/// 它连上了，手机连着 [phone]、连不到它
void _joined(FakeRobot r, String phone) {
  r.phoneSsid = phone;
  r.onWifiConnect = (s, p) async {
    r.netStatus = {'state': 'connected', 'ssid': s, 'ip4': '192.168.100.123/24', 'signal': 72};
    r.studio.status = 'off';
    r.media.state = 'lost';
    r.reachable = false;
    r.changed();
    return '192.168.100.123';
  };
}

Case _wifi(String name, void Function(FakeRobot r) more, {int pumps = 5, bool go = true, String pw = '12345678'}) =>
    Case(name, page: () => const PairWifi(), tweak: (r) {
      ble(r);
      r.netStatus = _noNet;
      r.onWifiScan = () async => [...manyNets];
      more(r);
    }, act: (t, r) async {
      // 手机正连着它的话，那一行一进来就开着
      if (r.phoneSsid != 'CMCC-AbCd') await tapOn(t, tx('CMCC-AbCd'));
      if (!go) return;
      await t.enterText(find.byType(TextField).last, pw);
      await tapOn(t, tx('连接'));
      for (var i = 0; i < pumps; i++) {
        await t.pump(const Duration(milliseconds: 100));
      }
      // 密码框上拖光标的小把手不是这一页的键
      FocusManager.instance.primaryFocus?.unfocus();
    });

Case _hs(String name, void Function(FakeHotspot h) more, {Act? act, String? modal}) =>
    Case(name, page: () => const PairHotspotWifi(fromPair: true, onboarding: true), tweak: (r) {
      offline(r);
      r.phoneOnWifi = true;
      r.phoneSsid = 'Microduck-98d6';
      more(hot(r)..hname = 'duck-98d6');
    }, act: act, modal: modal);

Future<void> _goConfirm(WidgetTester t, FakeRobot r) async {
  await tapOn(t, tx(_home));
  await t.enterText(find.byType(TextField).last, '12345678');
  await t.pump();
  await tapOn(t, tx('连接'));
}

Future<void> _finding(WidgetTester t, FakeRobot r, FindState f, List<String> many) async {
  await _goConfirm(t, r);
  await tapOn(t, tx('连接'));
  await settle(t);
  hot(r).put(f, many: many);
  await settle(t);
}
