// 认不认得出是哪只：地址换了主人、两只都开着自己的热点（地址都是 10.42.0.1）、连到一半换一只……
// 屏幕上写着谁，动作就只能到谁那里；认不出来就不发。
import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/home_states.dart';
import 'package:fanduck/ui/me_hw2_net.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/ducks.dart';

const idA = '98:D6:BB:12:3F:2A', idB = '98:D6:BB:77:98:D6';
const hotspot = '10.42.0.1';
Map<String, dynamic> saved(Duck d, {String? ip, bool host = true}) => {'id': d.id, 'name': 'duck', 'ip': ip ?? d.ip, 'ssid': 'Home', if (host) 'host': d.host};
Future<void> ms(int n) => Future<void>.delayed(Duration(milliseconds: n));
Future<void> until(bool Function() ok, {int max = 6000}) async {
  for (var t = 0; !ok(); t += 20) {
    if (t > max) fail('等了 $max 毫秒也没等到');
    await ms(20);
  }
}

/// 真的让它动的指令（读状态的不算）
Iterable<String> moves(Duck d) => d.got.where((g) => !g.startsWith('PIN') && !RegExp('robot.(health|policies|skills|mode)').hasMatch(g));

class _Socket implements Socket {
  @override
  void destroy() {}
  @override
  dynamic noSuchMethod(Invocation i) => null;
}

/// 「从手机连不连得到」都回连得到（写了 [up] 就照它的），不碰真网络
Future<void> net(Future<void> Function() body, {int takes = 60, bool Function(String host)? up}) => IOOverrides.runZoned(
  body,
  socketConnect: (host, port, {sourceAddress, int sourcePort = 0, Duration? timeout}) async {
    await ms(takes);
    if (up != null && !up('$host')) throw const SocketException('连不到');
    return _Socket();
  },
);

/// 蓝牙上某一条指令想怎么回就怎么回
class HookBle extends WorldBle {
  HookBle(super.w);
  Future<dynamic> Function(String method)? hook;
  @override
  Future<dynamic> call(String method, [Map<String, dynamic>? params, Duration timeout = const Duration(seconds: 8)]) async =>
      await hook?.call(method) ?? await super.call(method, params, timeout);
}

class HookRobot extends WorldRobot {
  HookRobot(World w) : _b = HookBle(w), super(w);
  final HookBle _b;
  @override
  HookBle get ble => _b;
}

/// 请求卡住不回的 Studio
class SlowStudio extends StudioLink {
  final sent = <String>[];
  final gates = <Completer<void>>[];
  @override
  Future<StudioResponse> fetch(String path, {String method = 'GET', Object? json, Uint8List? bytes, String? contentType, Duration timeout = const Duration(seconds: 15)}) async {
    final at = ip;
    sent.add('$method $at$path');
    final g = Completer<void>();
    gates.add(g);
    await g.future;
    if (at != ip) throw QError('superseded');
    return StudioResponse(200, {'ok': true, 'csrf': 'c'});
  }

  @override
  Future<void> open({bool force = false}) async {}
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late World w;
  late Duck a, b;
  setUp(() {
    Robot.wifiPatience = const Duration(seconds: 2);
    w = World();
    a = Duck(idA, 'duck-3f2a', ip: '192.168.0.23');
    b = Duck(idB, 'duck-98d6', ip: '192.168.0.31');
    w.ducks.addAll([a, b]);
  });
  Future<WorldRobot> robot(List<Map<String, dynamic>> known, {String current = idA}) async {
    final r = await robotIn(w, known: known, current: current);
    addTearDown(r.dispose);
    return r;
  }

  Future<HookRobot> hooked(List<Map<String, dynamic>> known) async {
    (await robotIn(World(), known: known, current: idA)).dispose(); // 先把手机上存的东西备好
    final r = HookRobot(w);
    addTearDown(() => expect(r.wrongIp, isEmpty));
    r.toasts.listen((t) => r.said.add(t.text));
    addTearDown(r.dispose);
    await r.init('测试版');
    return r;
  }

  /// 屏幕上写着甲的时候做一个动作、推一下摇杆：[who] 一个都不能收到
  Future<void> nothingReaches(WorldRobot r, Duck who) async {
    who.got.clear();
    await r.skill('roulade');
    r.setSticks(ly: 1);
    await ms(300);
    r.setSticks(ly: 0);
    await ms(150);
    expect(moves(who), isEmpty, reason: '屏幕上写的是 ${r.duckName}');
  }

  test('甲记着的地址上现在是乙，乙要登录：不写着甲去指挥乙', () => net(() async {
    a
      ..ble = false
      ..ip = null;
    b
      ..ip = '192.168.0.23'
      ..login = false;
    final r = await robot([saved(a, ip: '192.168.0.23'), saved(b, ip: '192.168.0.31')]);
    await r.launch();
    await ms(1000);
    expect(r.duckName, 'microduck-3F2A');
    await nothingReaches(r, b);
  }));

  test('两只都从自己的热点连过，手机现在连着乙的热点：不写着甲去指挥乙', () => net(() async {
    a
      ..ble = false
      ..ip = null;
    b
      ..ip = hotspot
      ..login = false;
    final r = await robot([saved(a, ip: hotspot), saved(b, ip: hotspot)]);
    await r.launch();
    await ms(1000);
    expect(r.duckName, 'microduck-3F2A');
    await nothingReaches(r, b);
  }));

  for (final login in [true, false]) {
    test('手机连着甲的热点，换到也开着热点的乙（甲${login ? '不用登录' : '要登录'}）：动作不会到甲那里', () => net(() async {
      a
        ..ip = hotspot
        ..login = login;
      b
        ..ip = hotspot
        ..wifi = false; // 手机没连它的热点；蓝牙连得上，它自己报的地址也是这个
      final r = await robot([saved(a), saved(b, ip: '192.168.0.31')]);
      await ms(1000);
      await r.use(r.known.last);
      await ms(1000);
      expect(r.duckName, 'microduck-98D6');
      await nothingReaches(r, a);
    }));
  }

  test('手机连着甲的热点，加一只新的乙：动作不会到甲那里，还要给乙连 WiFi', () => net(() async {
    a.ip = hotspot;
    b
      ..ip = hotspot
      ..wifi = false;
    final r = await robot([saved(a)]);
    await ms(1000);
    await r.connect(idB, 'microduck');
    await ms(1000);
    expect(r.duckName, 'microduck-98D6');
    expect(r.robotOnWifi, false, reason: '它自己的热点不算连着 WiFi');
    await nothingReaches(r, a);
  }));

  test('从乙的热点加它：不会记到甲头上', () => net(() async {
    a
      ..ble = false
      ..ip = null;
    b.ip = hotspot;
    final r = await robot([saved(a, ip: hotspot, host: false)]);
    await r.connectWifi(hotspot, host: 'duck-98d6');
    await ms(400);
    expect(r.known.firstWhere((k) => k.id == idA).host, isNot('duck-98d6'));
    expect(r.duckName, isNot('microduck-3F2A'));
  }));

  test('只有一只、身上没有 Studio，手机连着它的热点：照样能遥控', () => net(() async {
    a
      ..ip = hotspot
      ..studio = false
      ..login = false;
    final r = await robot([saved(a)]);
    await r.launch();
    await ms(1200);
    expect(r.connText, '已连上');
    expect(await r.skill('roulade'), true);
    expect(moves(a), isNotEmpty);
  }));

  test('手机连着它的热点正玩着，有一次问它没回话：不断开', () => net(() async {
    a.ip = hotspot;
    final r = await robot([saved(a), saved(b)]);
    await r.launch();
    await ms(1000);
    expect([r.connText, r.viaHotspot], ['已连上', true]);
    a.deaf = 9;
    await r.refreshNet();
    await ms(500);
    expect([r.connText, r.ip], ['已连上', hotspot]);
  }));

  test('只按地址加过的一只，它的地址现在是乙的：不换成乙、也不删掉它，说要重新加', () => net(() async {
    b.ip = '192.168.0.50';
    final r = await robot([saved(a), saved(b, ip: '192.168.0.31'), {'id': 'ip:192.168.0.50', 'name': 'microduck', 'ip': '192.168.0.50', 'host': 'duck-cccc'}]);
    await ms(600);
    expect(await r.use(r.known.last), false);
    await ms(300);
    expect(r.known.length, 3);
    expect([r.current?.id, r.connectError], ['ip:192.168.0.50', '这个地址现在是另一只的，要重新加一次']);
    await nothingReaches(r, b);
  }));

  test('只按地址加过的一只，它的地址现在归了乙：连上乙，那一行还在，它的画面方向也不会给了乙', () => net(() async {
    b.ip = '192.168.0.50';
    const c = 'ip:192.168.0.50';
    final r = await robot([saved(a), saved(b, ip: '192.168.0.31'), {'id': c, 'name': 'microduck', 'ip': '192.168.0.50', 'host': 'duck-cccc'}]);
    await ms(300);
    expect(await r.use(r.known[1]), true);
    await until(() => r.studioReady);
    await ms(300);
    expect([for (final k in r.known) k.id], [a.id, b.id, c]);
    expect(r.known[1].ip, '192.168.0.50');
  }));

  test('两条路都通、还没报名字的那一会儿：推摇杆、做动作都不发', () => net(() async {
    a
      ..ble = false
      ..ip = '192.168.0.99';
    b
      ..ip = '192.168.0.23'
      ..studio = false; // 画面先通了，网页服务一直没起来：认不出是谁
    final r = await robot([saved(a, ip: '192.168.0.23'), saved(b, ip: '192.168.0.31')]);
    await r.launch();
    await ms(900);
    expect([r.duckName, r.media.controlOpen, r.controlOpen], ['microduck-3F2A', true, false]);
    await nothingReaches(r, b);
  }));

  test('只有一只：没有 Studio 也照样能用，不用认', () => net(() async {
    a
      ..ble = false
      ..studio = false;
    final r = await robot([saved(a)]);
    await r.launch();
    await ms(600);
    expect(r.connText, '已连上');
    expect(await r.skill('roulade'), true);
  }));

  test('从 1.0.33 升上来（还没记过名字）、有两只：蓝牙连上就认准了，记下名字', () => net(() async {
    final r = await robot([saved(a, host: false), saved(b, host: false)]);
    await r.launch();
    await ms(900);
    expect([r.connText, r.known.first.host], ['已连上', 'duck-3f2a']);
    a.got.clear();
    expect(await r.skill('roulade'), true);
    expect(moves(a), isNotEmpty);
  }));

  test('两只都没有 Studio、都记着热点地址，手机连着的是甲的热点：换到乙，动作不会到甲那里', () => net(() async {
    for (final d in [a, b]) {
      d
        ..ip = hotspot
        ..studio = false
        ..login = false;
    }
    b.wifi = false;
    final r = await robot([saved(a), saved(b)]);
    await ms(900);
    await r.use(r.known.last);
    await ms(1200);
    expect(r.duckName, 'microduck-98D6');
    await nothingReaches(r, a);
  }));

  test('记着的地址上现在是一只没加过的鸭子（要登录）：不写着甲去指挥它', () => net(() async {
    a
      ..ble = false
      ..ip = null;
    final c = Duck('CC:CC', 'duck-cccc', ip: '192.168.0.23')..login = false;
    w.ducks.add(c);
    final r = await robot([saved(a, ip: '192.168.0.23')]);
    await r.launch();
    await ms(1000);
    expect(r.duckName, 'microduck-3F2A');
    expect(r.connectError, '它的地址变了，靠近它再试一次');
    await nothingReaches(r, c);
  }));

  test('自己输的地址上是一只没加过的鸭子（要登录）：名字不写成以前记在这个地址上的那只', () => net(() async {
    a
      ..ble = false
      ..ip = null;
    final c = Duck('CC:CC', 'duck-cccc', ip: '192.168.0.23')..login = false;
    w.ducks.add(c);
    final r = await robot([saved(a, ip: '192.168.0.23'), saved(b)], current: idB);
    await ms(600);
    await r.connectWifi('192.168.0.23');
    await ms(1000);
    expect(r.duckName, isNot(contains('3F2A')));
    expect(r.known.length, 3);
    c.got.clear();
    await r.skill('roulade');
    expect(moves(c), isNotEmpty, reason: '用户就是要连这个地址');
  }));

  test('记着的地址上是乙（要登录），头几次问它都没回话：再问就认出来，不写着甲去指挥乙', () => net(() async {
    a
      ..ble = false
      ..ip = null;
    b
      ..ip = '192.168.0.23'
      ..login = false
      ..deaf = 2;
    final r = await robot([saved(a, ip: '192.168.0.23'), saved(b, ip: '192.168.0.31')]);
    await r.launch();
    await ms(2200);
    expect(r.duckName, 'microduck-3F2A');
    await nothingReaches(r, b);
  }));

  test('先从热点加过它（只有地址），后来又用蓝牙加：只记一条', () => net(() async {
    a
      ..ip = hotspot
      ..wifi = false; // 手机这时在家里的 WiFi 上
    final r = await robot([{'id': 'ip:$hotspot', 'name': '', 'ip': hotspot, 'host': a.host}], current: 'ip:$hotspot');
    await ms(300);
    await r.connect(idA, 'microduck');
    await ms(500);
    expect([for (final k in r.known) k.id], [idA]);
    a
      ..ip = '192.168.0.23'
      ..wifi = true;
    await r.refreshNet();
    await ms(900);
    expect([for (final k in r.known) k.id], [idA]);
    expect([r.known.single.host, r.connText], ['duck-3f2a', '已连上']);
  }));

  test('给甲连 WiFi 时蓝牙断了，等着重连的 3 秒里换到乙：不会又跳回甲', () => net(() async {
    a.wifi = false;
    final r = await hooked([saved(a), saved(b)]);
    await r.connect(idA, 'x');
    r.ble.hook = (m) async {
      if (m != 'net.connect') return null;
      await ms(50);
      r.ble.on = null;
      r.bleState = 'lost';
      throw QError('not_connected');
    };
    final job = r.wifiConnect('Home', 'pw123456').then<Object?>((v) => v, onError: (Object e) => e);
    await ms(300);
    unawaited(r.use(r.known.last));
    await until(() => r.link == DuckLink.on);
    await ms(3400);
    expect(r.duckName, 'microduck-98D6');
    expect(await job, isA<QError>().having((e) => e.code, 'code', 'superseded'));
  }));

  test('甲开着追激光，换到没开机的乙：不再写「它还在自己走」', () async {
    final r = await robot([saved(a), saved(b)]);
    await until(() => r.link == DuckLink.on);
    final roam = RoamWatch.of(r);
    r.gameOn = {'laser': true};
    r.studio
      ..padSnapshot = {'t': 'pad', 'motion': {'mode_states': {'laser_track': true}}}
      ..lastFrameAt['pad'] = DateTime.now();
    r.notifyListeners();
    expect(roam.on, true);
    b
      ..ble = false
      ..wifi = false;
    await r.use(r.known.last);
    expect(roam.on, false);
  });

  test('WiFi 通着，蓝牙没连上：不留下「没连上」那句，以后断了也不拿它当原因', () => net(() async {
    a
      ..ble = false
      ..bleTakes = const Duration(milliseconds: 400);
    final r = await robot([saved(a)]);
    await r.launch();
    await ms(900);
    expect(r.link, DuckLink.on);
    expect(r.connectError, null);
  }));

  for (final ble in [true, false]) {
    test('它从自己的热点换到家里的 WiFi，${ble ? '蓝牙还没再问过它' : '蓝牙已经断了'}：写的是家里的 IP', () => net(() async {
      a
        ..ip = hotspot
        ..wifi = false;
      final r = await robot([saved(a, ip: '192.168.0.23')]);
      await r.connect(idA, 'x');
      await ms(300);
      expect(r.ipLine(r.current!), '10.42.0.1 · 它的热点');
      if (!ble) {
        r.ble.on = null;
        r.ble.onGone!();
        await ms(100);
      }
      a
        ..ip = '192.168.0.23'
        ..wifi = true;
      r.media.wake();
      r.studio.wake();
      await ms(500);
      expect((r.link, r.ipLine(r.current!)), (DuckLink.on, '192.168.0.23'));
      expect(netBrief(r)?.text, isNot('没连上'));
    }, up: (host) => w.byIp(host) != null));
  }

  test('它掉了 WiFi，只剩蓝牙：写「还没连 WiFi」，不留着旧地址', () => net(() async {
    final r = await robot([saved(a)]);
    await r.connect(idA, 'x');
    await until(() => r.link == DuckLink.on);
    a
      ..ip = null
      ..wifi = false;
    await r.refreshNet();
    // 手机这头过一会儿才发现 WiFi 那两条路断了
    r.media
      ..on = null
      ..state = 'lost'
      ..onChange!();
    r.studio
      ..on = null
      ..status = 'unreachable'
      ..onChange!();
    await ms(100);
    expect((r.link, r.ipLine(r.current!)), (DuckLink.bleOnly, '还没连 WiFi'));
  }));

  test('第一次按 IP 连，还没连上：写正在连的地址，不写「上次」', () => net(() async {
    a.wifi = b.wifi = false;
    final r = await robot([saved(a)]);
    unawaited(r.connectWifi('192.168.0.88').then((_) {}, onError: (Object _) {}));
    await ms(200);
    expect((r.duckName, r.ipLine(r.current!)), ('microduck', '192.168.0.88'));
    expect(r.ipLine(r.known.first), '上次 192.168.0.23');
  }));

  test('打开 App 时记着的地址已经是另一只的：不会卡死', () => net(() async {
    a
      ..ble = false
      ..ip = null;
    b.ip = '192.168.0.23';
    final r = await robot([saved(a, ip: '192.168.0.23')]);
    expect(await r.launch(), isNotEmpty);
  }, takes: 120));

  test('打开 App：WiFi 已经通了，不会因为蓝牙还没读完它的网络就去问 WiFi', () => net(() async {
    a.wifiTakes = const Duration(milliseconds: 300);
    final r = await hooked([saved(a)]);
    r.ble.hook = (m) async {
      if (m == 'net.status') await ms(1500);
      return null;
    };
    expect(await r.launch(), 'home');
  }, takes: 300));

  test('扫 WiFi：不列它自己的热点', () async {
    a.wifi = false;
    final r = await hooked([saved(a)]);
    r.ble.hook = (m) async => m == 'net.scan'
        ? {'networks': [
            {'ssid': 'Microduck-3f2a', 'signal': 95, 'security': 'wpa_psk', 'saved': true},
            {'ssid': 'Home', 'signal': 82, 'security': 'wpa_psk', 'saved': false},
          ]}
        : null;
    await r.connect(idA, 'x');
    expect([for (final n in await r.wifiScan()) n.ssid], ['Home']);
  });

  group('发给甲的请求还没回就换到乙', () {
    SlowStudio onA() => SlowStudio()
      ..ip = '192.168.0.23'
      ..cookie = 'a=1';
    void toB(SlowStudio s) {
      s.leave();
      s
        ..ip = '192.168.0.31'
        ..cookie = 'b=1'
        ..csrf = 'b'
        ..status = 'ready';
    }

    test('退出登录：不会把乙的登录也清掉', () async {
      final s = onA();
      final job = s.logout();
      await ms(10);
      toB(s);
      s.gates.first.complete();
      await job;
      expect([s.cookie, s.status], ['b=1', 'ready']);
    });

    test('改设置：不会发到乙那里', () async {
      final s = onA();
      final job = s.api('/api/password', json: {'action': 'set'}).then<Object?>((v) => v, onError: (Object e) => e);
      await ms(10);
      toB(s);
      s.gates.first.complete();
      await ms(10);
      for (final g in s.gates) {
        if (!g.isCompleted) g.complete();
      }
      await job;
      expect(s.sent.where((x) => x.contains('192.168.0.31')), isEmpty);
    });
  });
}
