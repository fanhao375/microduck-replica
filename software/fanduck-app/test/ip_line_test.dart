// 名字下面那一行是它的 IP：现在的、上次的、热点的、还没连 WiFi 的
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/ui/duck_page.dart';
import 'package:fanduck/ui/ducks.dart';
import 'package:fanduck/ui/nav.dart';
import 'package:fanduck/ui/pair.dart';
import 'package:fanduck/ui/pair_hotspot.dart';
import 'package:flutter/services.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/data.dart';
import 'support/ducks.dart' show Duck, World, robotIn;
import 'support/harness.dart';

const idA = 'A8:42:E3:4D:E9:B9', idB = 'A8:42:E3:4D:98:D6', idC = 'A8:42:E3:4D:3F:2A';

void two(FakeRobot r) {
  r.known = [KnownRobot(idA, 'microduck', '192.168.9.23', 'HOME-5G'), KnownRobot(idB, 'microduck', '192.168.9.31', 'HOME-5G')];
  r.currentId = idA;
  r.ip = r.studio.ip = '192.168.9.23';
}

Finder ipUnder(String line) => find.descendant(of: find.byType(DuckIp), matching: tx(line));

/// 从上到下每一行：名字后 4 位、IP
List<(String?, String?)> rows(WidgetTester t) {
  final n = t.widgetList<DuckName>(find.byType(DuckName)).toList(), ip = t.widgetList<DuckIp>(find.byType(DuckIp)).toList();
  expect(n.length, ip.length);
  return [for (var i = 0; i < n.length; i++) (n[i].tail, ip[i].line)];
}

/// 附近有这几只：名字、广播里的厂商数据
class _ScanBle extends FakeBle {
  _ScanBle(this.seen);
  final List<(String, List<int>)> seen;
  @override
  Stream<DiscoveredDevice> scan({bool requireLocation = false}) => Stream.fromIterable([
    for (final (i, (name, data)) in seen.indexed)
      DiscoveredDevice(id: '$i', name: name, serviceData: const {}, manufacturerData: Uint8List.fromList(data), rssi: -40 - i, serviceUuids: const []),
  ]);
}

/// 真的 startScan（FakeRobot 的是空的）
class _ScanRobot extends Robot {
  _ScanRobot(this._ble);
  final _ScanBle _ble;
  @override
  _ScanBle get ble => _ble;
}

/// 安卓 14、权限都给了
Future<ByteData?> _android14(String channel, MessageHandler? handler, ByteData? message) async {
  if (handler != null) return handler(message);
  if (channel.startsWith('flutter/')) return null;
  if (channel.startsWith('dev.flutter.pigeon')) return const StandardMessageCodec().encodeMessage(<Object?>[null]);
  const c = StandardMethodCodec();
  final m = c.decodeMethodCall(message);
  return c.encodeSuccessEnvelope(switch (m.method) {
    'requestPermissions' => {for (final p in m.arguments as List) p: 1},
    'getDeviceInfo' => {
      for (final k in ['board', 'bootloader', 'brand', 'device', 'display', 'fingerprint', 'hardware', 'host', 'id', 'manufacturer', 'model', 'product', 'tags', 'type']) k: '',
      for (final k in ['time', 'freeDiskSize', 'totalDiskSize', 'physicalRamSize', 'availableRamSize']) k: 0,
      'isPhysicalDevice': true,
      'isLowRamDevice': false,
      'version': {'sdkInt': 34, 'previewSdkInt': 0, 'codename': '', 'incremental': '', 'release': '14'},
    },
    _ => null,
  });
}

void main() {
  test('附近找到的：广播里说了什么就写什么，没说就不写', () {
    String? l({String? ip, bool noWifi = false}) => FoundRobot(idA, 'microduck', -50, advIp: ip, noWifi: noWifi).ipLine;
    expect(l(ip: '192.168.9.23'), '192.168.9.23');
    expect(l(ip: '10.42.0.1'), '10.42.0.1 · 它的热点');
    expect(l(noWifi: true), '还没连 WiFi');
    expect(l(), isNull);
    expect(FoundRobot.ipIn('duck 192.168.9.23'), '192.168.9.23');
    expect(FoundRobot.ipIn('microduck-e9b9'), isNull);
    expect(FoundRobot.ipIn('v1.2.3.4.5'), isNull);
  });

  test('扫描时有的广播只收到半截：名字和 IP 不会一闪一闪；它换了地址、断了 WiFi 就跟着变', () {
    DiscoveredDevice d(String name, List<int> data) =>
        DiscoveredDevice(id: idA, name: name, serviceData: const {}, manufacturerData: Uint8List.fromList(data), rssi: -50, serviceUuids: const []);
    var f = FoundRobot.heard(d('microduck-c51b', [0xFF, 0xFF, 192, 168, 9, 23]), null);
    expect((f.name, f.ipLine), ('microduck-c51b', '192.168.9.23'));
    f = FoundRobot.heard(d('', []), f);
    expect((f.name, f.ipLine), ('microduck-c51b', '192.168.9.23'));
    f = FoundRobot.heard(d('', [0xFF, 0xFF, 192, 168, 9, 24]), f);
    expect(f.ipLine, '192.168.9.24');
    f = FoundRobot.heard(d('', [0xFF, 0xFF, 0, 0, 0, 0]), f);
    expect(f.ipLine, '还没连 WiFi');
    f = FoundRobot.heard(d('', []), f);
    expect(f.ipLine, '还没连 WiFi');
    f = FoundRobot.heard(d('', [0xFF, 0xFF, 10, 42, 0, 1]), f);
    expect(f.ipLine, '10.42.0.1 · 它的热点');
    expect(FoundRobot.heard(d('', []), null).ipLine, isNull);
  });

  test('真的扫一遍：广播认得出就照广播，认不出的看名字里有没有 IP', () async {
    TestWidgetsFlutterBinding.ensureInitialized().defaultBinaryMessenger.allMessagesHandler = _android14;
    final r = _ScanRobot(_ScanBle([
      ('microduck', [0xFF, 0xFF, 192, 168, 9, 23]),
      ('microduck', [0xFF, 0xFF, 10, 42, 0, 1]),
      ('microduck', [0xFF, 0xFF, 0, 0, 0, 0]),
      ('duck 192.168.9.31', [0xFF, 0xFF, 192, 168, 9, 32]),
      ('duck 192.168.9.31', []),
      ('microduck', []),
    ]));
    await r.startScan();
    await Future<void>.delayed(Duration.zero);
    expect([for (final f in r.found) f.ipLine], ['192.168.9.23', '10.42.0.1 · 它的热点', '还没连 WiFi', '192.168.9.32', '192.168.9.31', null]);
    // 过 15 秒重新找一轮，头一个广播只有半截：沿用上一轮的
    r.ble.seen
      ..clear()
      ..add(('', []));
    await r.startScan();
    await Future<void>.delayed(Duration.zero);
    expect([for (final f in r.found) (f.name, f.ipLine)], [('microduck', '192.168.9.23')]);
    r.dispose();
  });

  appTest('现在这只：连着写现在的，断了写上次的；它开着热点、没连 WiFi 都直说；别的几只只写上次的', (t) async {
    final r = await pumpApp(t, userPhone, scene: 'video', tweak: (r) {
      fullRobot(r);
      two(r);
    });
    final a = r.known.first, b = r.known.last;
    expect((r.ipLine(a), r.ipLine(b)), ('192.168.9.23', '上次 192.168.9.31'));
    r.ip = '10.42.0.1';
    expect(r.ipLine(a), '10.42.0.1 · 它的热点', reason: '手机连着它的热点');
    offline(r);
    r.media.control = false;
    two(r);
    r.netStatus = null;
    expect((r.ipLine(r.known.first), r.ipLine(b)), ('上次 192.168.9.23', '上次 192.168.9.31'));
    r.studio.status = 'login';
    expect(r.ipLine(r.known.first), '192.168.9.23', reason: '只差登录，地址是现在的');
    r.studio.status = 'off';
    // 只连着蓝牙
    r.ble.on = true;
    r.bleState = 'connected';
    r.netStatus = {'state': 'connected', 'ssid': 'Microduck-e9b9', 'ip4': '10.42.0.1/24'};
    expect(r.ipLine(r.known.first), '10.42.0.1 · 它的热点');
    r.netStatus = {'state': 'connected', 'ssid': 'HOME-5G', 'ip4': '192.168.9.77/24'};
    expect(r.ipLine(r.known.first), '192.168.9.77', reason: '它自己说的，不是上次的');
    r.netStatus = {'state': 'connecting'};
    expect(r.ipLine(r.known.first), '上次 192.168.9.23');
    r.netStatus = {'state': 'disconnected'};
    expect(r.ipLine(r.known.first), '还没连 WiFi');
    expect(r.ipLine(KnownRobot('x', 'microduck', '10.42.0.1')), isNull, reason: '热点的地址哪只都一样，不当上次的');
    expect(r.ipLine(KnownRobot('x', 'microduck', null)), isNull);
    expect(r.ipLine(KnownRobot('ip:192.168.9.45', 'microduck', null)), '上次 192.168.9.45');
    expect(r.ipLine(KnownRobot('ip:10.42.0.1', 'microduck', '10.42.0.1')), '上次 10.42.0.1', reason: '不写就只剩一个 microduck');
    await done(t, r);
  });

  test('只连着蓝牙：写它自己报的；它的 WiFi 掉了就不再写那个地址', () async {
    final d = Duck(idA, 'duck-e9b9', ip: '192.168.9.23', wifi: false);
    final r = await robotIn(World()..ducks.add(d), known: [
      {'id': idA, 'name': 'microduck', 'ip': '192.168.9.8'},
      {'id': idB, 'name': 'microduck', 'ip': '192.168.9.31'},
    ], current: idA);
    await r.connect(idA, 'microduck');
    expect((r.controlOpen || r.studioReady, r.ipLine(r.current!)), (false, '192.168.9.23'));
    d.ip = null;
    await r.refreshNet();
    expect(r.ipLine(r.current!), '还没连 WiFi');
    r.dispose();
  });

  test('蓝牙连着时它开着热点，后来连上了家里的 WiFi：写新地址，不留着热点的', () async {
    final d = Duck(idA, 'duck-e9b9', ip: '10.42.0.1', wifi: false);
    final r = await robotIn(World()..ducks.add(d), known: [
      {'id': idA, 'name': 'microduck', 'ip': null, 'host': 'duck-e9b9'},
    ], current: idA);
    await r.connect(idA, 'microduck');
    expect(r.ipLine(r.current!), '10.42.0.1 · 它的热点');
    d
      ..ip = '192.168.9.23'
      ..wifi = true;
    r.ble.on = null; // 走远了
    r.ble.onGone!();
    await r.connectWifi('192.168.9.23', host: 'duck-e9b9');
    expect(r.ipLine(r.current!), '192.168.9.23');
    r.dispose();
  });

  appTest('遥控页、设备页、我的、加一只：IP 都紧跟在名字下面，每只写自己的', (t) async {
    var r = await pumpApp(t, userPhone, scene: 'video', tweak: (r) {
      fullRobot(r);
      two(r);
      r.known.add(KnownRobot(idC, 'microduck', null, 'HOME-5G'));
    });
    void under(int i) {
      final n = t.getRect(find.byType(DuckName).at(i)), ip = t.getRect(find.byType(DuckIp).at(i));
      expect(ip.top - n.bottom, inInclusiveRange(-3, 6), reason: '第 $i 个');
    }

    final h = t.ensureSemantics();
    await settle(t);
    expect(find.bySemanticsLabel(RegExp('^microduck-E9B9，192.168.9.23，')), findsOneWidget);
    h.dispose();
    expect(rows(t), [('E9B9', '192.168.9.23')]);
    under(0);
    NavState.of(r).go(HomeTab.mine);
    await settle(t);
    expect(rows(t), [('E9B9', '192.168.9.23'), ('98D6', '上次 192.168.9.31'), ('3F2A', null)]);
    // 没有 IP 那一行的，「上次」写在 WiFi 前面
    expect([for (final x in t.widgetList<Text>(has('在「'))) x.data], ['在「HOME-\u200b5G」', '上次在「HOME-\u200b5G」']);
    under(0);
    under(1);
    await done(t, r);
    for (final p in [userPhone, const Phone('320x568', 640, 1136, 2)]) {
      r = await pumpApp(t, p, scene: 'video', page: () => const DuckPage(), tweak: (r) {
        fullRobot(r);
        two(r);
      });
      expect(rows(t), [('E9B9', '192.168.9.23')], reason: p.name);
      under(0);
      await done(t, r);
    }
    r = await pumpApp(t, userPhone, page: () => const PairBle(onboarding: false), tweak: (r) {
      offline(r);
      two(r);
      r.ip = r.studio.ip = null;
      r.found = [
        FoundRobot(idA, 'microduck', -48, advIp: '192.168.9.24'),
        FoundRobot(idB, 'microduck', -66),
        FoundRobot(idC, 'microduck', -71, noWifi: true),
        FoundRobot('A8:42:E3:4D:11:22', 'microduck', -80),
      ];
    });
    await settle(t);
    expect(rows(t), [
      ('E9B9', '192.168.9.24'), // 广播里的比记着的新
      ('98D6', '上次 192.168.9.31'), // 广播里没说，写记着的
      ('3F2A', '还没连 WiFi'),
      ('1122', null),
    ]);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('横屏画面上的牌子只写名字', (t) async {
    final r = await pumpApp(t, userPhone.landscape, scene: 'video', tweak: (r) {
      fullRobot(r);
      two(r);
    });
    expect(find.byType(DuckName), findsOneWidget);
    expect(find.byType(DuckIp), findsNothing);
    expect(find.textContaining('192.168.'), findsNothing);
    await done(t, r);
  });

  appTest('第一次用，连上了那一步：名字下面也有', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const PairBle(), tweak: (r) {
      offline(r);
      two(r);
      r.ble.on = true;
      r
        ..ip = null
        ..bleState = 'connected'
        ..netStatus = {'state': 'disconnected'};
    });
    await settle(t);
    expect(tx('连上了'), findsOneWidget);
    expect(rows(t), [('E9B9', '还没连 WiFi')]);
    await done(t, r);
  });

  appTest('手机连着它的热点：热点名下面写它的 IP；连着别的 WiFi 不写', (t) async {
    for (final (ssid, n) in [('Microduck-e9b9', 1), ('HOME-5G', 0)]) {
      final r = await pumpApp(t, userPhone, page: () => const PairHotspot(onboarding: false), tweak: (r) {
        offline(r);
        r
          ..phoneOnWifi = true
          ..phoneSsid = ssid;
      });
      await settle(t);
      expect(find.textContaining('IP 10.42.0.1'), findsNWidgets(n), reason: ssid);
      await done(t, r);
    }
  });
}
