// 页面目录里共用的东西：一页的一种样子怎么写、怎么点、几种连接状态
import 'dart:async';

import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/hotspot.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/nav.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'audit.dart';
import 'data.dart';

export 'package:fanduck/ui/nav.dart' show HomeTab, CalibTab, NavState;

typedef Act = Future<void> Function(WidgetTester t, FakeRobot r);

/// 一页的一种样子。[tab] 是底栏的页（标定页再加 [calib]），[page] 是盖在首页上面的页
class Case {
  final String name;
  final Widget Function()? page;
  final HomeTab? tab;
  final CalibTab? calib;
  final String scene;
  final void Function(FakeRobot r)? tweak;

  /// 打开以后再点几下
  final Act? act;

  /// [act] 打开了弹窗，只看弹窗：'sheet' 从底部出来的、'dialog' 中间的
  final String? modal;

  /// 存在手机里的设置（比如收藏的动作）
  final Map<String, Object> prefs;
  const Case(
    this.name, {
    this.page,
    this.tab,
    this.calib,
    this.scene = 'standing',
    this.tweak,
    this.act,
    this.modal,
    this.prefs = const {},
  });
}

/// 滚着找，找到就点
Future<void> tapOn(WidgetTester t, Finder f, {bool last = true, int waits = 4}) async {
  Finder one() => last ? f.last : f.first;
  final s = f.evaluate().isEmpty ? mainScroll(t) : null;
  if (s != null) {
    s.position.jumpTo(0);
    await t.pump();
    while (f.evaluate().isEmpty && s.position.pixels < s.position.maxScrollExtent) {
      s.position.jumpTo((s.position.pixels + 200).clamp(0, s.position.maxScrollExtent));
      await t.pump();
    }
  }
  if (f.evaluate().isEmpty) throw StateError('找不到要点的：$f');
  await t.ensureVisible(one());
  await t.pump();
  await t.tap(one(), warnIfMissed: false);
  for (var i = 0; i < waits; i++) {
    await t.pump(const Duration(milliseconds: 120));
  }
}

Finder tx(String s) => find.text(s);
Finder has(String s) => find.textContaining(s);

/// 假的热点服务：不碰网络
class FakeHotspot extends HotspotService {
  FakeHotspot(super.robot);
  String st = 'ready';
  String? attachError;
  HotspotScan? scanResult;
  Object? scanError;
  Map<String, dynamic>? last;
  String? hname = 'duck-98d6', hs = 'Microduck-98d6';
  @override
  StudioLink? get link => null;
  @override
  String get status => st;
  @override
  bool get ready => st == 'ready';
  @override
  String? get address => st == 'off' ? null : '10.42.0.1';
  @override
  Map<String, dynamic>? get net => null;
  @override
  String? get hotspotSsid => hs;
  @override
  String? get hostname => hname;
  @override
  Map<String, dynamic>? get lastTry => last;
  @override
  Future<void> attach() async {
    if (attachError != null) throw QError('wifi', attachError);
  }

  @override
  Future<void> detach() async {}
  @override
  Future<HotspotScan> scan() async {
    if (scanError != null) throw scanError!;
    return scanResult ?? HotspotScan(manyNets, true, DateTime.now().subtract(const Duration(minutes: 12)));
  }

  @override
  Future<bool> connect(String ssid, String psk) async {
    targetSsid = ssid;
    return true;
  }

  @override
  Future<void> login(String password) async => throw QError('studio', '密码不对，再试一次（还能试 3 次，之后要等 60 秒）');
  @override
  void startFind() {
    this.find = FindState.finding;
    notifyListeners();
  }

  @override
  void stopFind() {}
  @override
  Future<void> adopt(String ip) async {}
  void put(FindState f, {List<String> many = const []}) {
    this.find = f;
    this.foundMany = many;
    notifyListeners();
  }
}

FakeHotspot hot(FakeRobot r) => r.ext<HotspotService>((x) => FakeHotspot(x)) as FakeHotspot;

/// 蓝牙连着
void ble(FakeRobot r) {
  fullRobot(r);
  r.ble.on = true;
  r.bleState = 'connected';
  r.netStatus = {'state': 'connected', 'ssid': 'TP-LINK_5G_LivingRoom_Extender01', 'ip4': '192.168.100.123/24', 'signal': 72};
  r.phoneOnWifi = true;
  r.phoneSsid = '张三家的路由器_2.4G（别蹭）';
}

/// 只连着蓝牙：手机和它不在同一个 WiFi
void mismatch(FakeRobot r) {
  ble(r);
  r.studio.status = 'off';
  r.studio.state = null;
  r.media.state = 'lost';
  r.reachable = false;
}

/// 只连着蓝牙：它还没连过 WiFi
void noWifi(FakeRobot r) {
  mismatch(r);
  r.ip = null;
  r.current?.ip = null;
  r.netStatus = {'state': 'disconnected'};
}

void offline(FakeRobot r) {
  fullRobot(r);
  r.studio.status = 'off';
  r.studio.state = null;
  r.media.state = 'lost';
}

void login(FakeRobot r) {
  fullRobot(r);
  r.studio.status = 'login';
  r.studio.hasPassword = true;
  r.studio.state = null;
}

/// 第一次用：什么都没记住
void fresh(FakeRobot r) {
  r.studio.status = 'off';
  r.studio.state = null;
  r.media.state = 'off';
  r.media.want = false;
  r.known = [];
  r.currentId = null;
  r.ip = null;
}
