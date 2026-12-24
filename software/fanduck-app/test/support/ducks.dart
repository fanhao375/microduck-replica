// 几只假鸭子：各有各的蓝牙地址、IP、名字、PIN，各自记着收到过什么指令。
// 用来验「换一只」：名字写着谁，指令就只能到谁那里。
import 'dart:async';
import 'dart:convert';

import 'package:fanduck/robot/ble_link.dart';
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/media_link.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:flutter/services.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

class Duck {
  Duck(this.id, this.host, {this.ip, this.pin = '000000', this.ble = true, this.wifi = true, this.login = true, this.video = true, this.studio = true});
  final String id; // 蓝牙地址
  final String host; // duck-98d6
  String? ip;
  String pin;
  bool ble, wifi; // 蓝牙、WiFi 连不连得上
  bool login; // 手机上登录过（Studio 直接就绪）；false = 要登录
  bool video; // 画面通道开不开得了
  bool studio; // 它身上有没有 Studio
  Duration bleTakes = const Duration(milliseconds: 40);
  Duration wifiTakes = const Duration(milliseconds: 40);

  bool limps = true; // 收到卸力以后真的软下来
  Set<String> bleTakesToo = {}; // 蓝牙也收的几样 robot.*（平时一律不收）
  int deaf = 0; // 问它「你是哪只」时，头几次没回话（忙、WiFi 抖、刚开机）

  /// 收到的指令，按顺序：'蓝牙 robot.do'、'WiFi robot.move'、'Studio pad.op'…
  final got = <String>[];
}

class World {
  final ducks = <Duck>[];
  Duck? byId(String? id) => ducks.where((d) => d.id == id).firstOrNull;
  Duck? byIp(String? ip) => ip == null ? null : ducks.where((d) => d.ip == ip && d.wifi).firstOrNull;
}

class _NoBle implements FlutterReactiveBle {
  @override
  Stream<BleStatus> get statusStream => const Stream.empty();
  @override
  dynamic noSuchMethod(Invocation i) => throw UnsupportedError('测试里没有蓝牙：${i.memberName}');
}

class WorldBle extends BleLink {
  WorldBle(this.w);
  final World w;
  Duck? on;
  int gen = 0;
  @override
  FlutterReactiveBle get ble => _NoBle();
  @override
  bool get connected => on != null;
  @override
  Future<void> disconnect() async {
    gen++;
    on = null;
  }

  @override
  Future<void> connect(String id, {void Function(String step)? step}) async {
    on = null;
    final g = ++gen;
    step?.call('连蓝牙');
    final d = w.byId(id);
    await Future<void>.delayed(d?.bleTakes ?? const Duration(milliseconds: 40));
    if (g != gen) throw QError('superseded');
    if (d == null || !d.ble) throw QError('gatt', '没有回音');
    on = d;
  }

  @override
  Future<dynamic> call(String method, [Map<String, dynamic>? params, Duration timeout = const Duration(seconds: 8)]) async {
    final d = on;
    if (d == null) throw QError('not_connected');
    await Future<void>.delayed(const Duration(milliseconds: 5));
    switch (method) {
      case 'hello':
        return {'api_version': 60};
      case 'system.authenticate':
        d.got.add('PIN ${params?['pin']}');
        if (params?['pin'] != d.pin) throw QError('refused', 'wrong pin');
        return {'authenticated': true};
      case 'net.status':
        if (d.ip == '10.42.0.1') return {'state': 'connected', 'ssid': 'Microduck-${d.host.substring(5)}', 'ip4': '10.42.0.1/24'};
        return d.ip == null ? {'state': 'disconnected'} : {'state': 'connected', 'ssid': 'Home', 'ip4': '${d.ip}/24'};
    }
    if (method.startsWith('robot.') && !d.bleTakesToo.contains(method)) throw QError('refused', '$method is not available over Bluetooth');
    d.got.add('蓝牙 $method');
    return null;
  }
}

class WorldMedia extends MediaLink {
  WorldMedia(this.w);
  final World w;
  int gen = 0;
  Duck? on;
  @override
  bool get controlOpen => on != null;
  void _say(String s) {
    state = s;
    onChange?.call();
  }

  @override
  Future<void> open(String? addr) async {
    want = true;
    if (addr != null && addr != ip) {
      on = null;
      ip = addr;
    }
    final g = ++gen;
    // 和真的一样：先准备画面，过一小会儿才变成 connecting
    await Future<void>.delayed(Duration.zero);
    if (g != gen) return;
    _say('connecting');
    final d = w.byIp(ip);
    await Future<void>.delayed(d?.wifiTakes ?? const Duration(milliseconds: 40));
    if (g != gen) return;
    if (d == null || !d.video) return _say(d == null ? 'lost' : 'noservice');
    on = d;
    _say('live');
  }

  @override
  void wake() {
    if (want && on == null) open(null);
  }

  /// 用户点「关画面」：地址还记着
  @override
  Future<void> close({bool keepWant = false}) async {
    gen++;
    on = null;
    if (!keepWant) want = false;
    _say(keepWant ? 'connecting' : 'off');
  }

  @override
  void leave() {
    gen++;
    on = null;
    want = false;
    ip = null;
    rotate = 0;
    _say('off');
  }

  @override
  bool notify(String method, Map<String, dynamic> params) {
    final d = on;
    if (d == null) return false;
    final v = params['vx'];
    d.got.add('WiFi $method${v is num && v != 0 ? ' 走' : ''}');
    return true;
  }

  @override
  Future<dynamic> request(String method, [Map<String, dynamic>? params, Duration timeout = const Duration(seconds: 8)]) async {
    final d = on;
    if (d == null) throw QError('not_connected');
    d.got.add('WiFi $method');
    await Future<void>.delayed(const Duration(milliseconds: 5));
    return {'accepted': true};
  }
}

class WorldStudio extends StudioLink {
  WorldStudio(this.w);
  final World w;
  int gen = 0;
  Duck? on;
  @override
  bool get ready => status == 'ready';
  void _say(String s) {
    status = s;
    onChange?.call();
  }

  @override
  Future<void> open({bool force = false}) async {
    final g = ++gen;
    _say('connecting');
    final d = w.byIp(ip);
    await Future<void>.delayed(d?.wifiTakes ?? const Duration(milliseconds: 40));
    if (g != gen) return;
    if (d == null || !d.studio) return _say('unreachable');
    if (!d.login) return _say('login');
    on = d;
    duckLabel = d.host;
    state = {'posture': 'holding', 'battery': {'pct': 80}};
    _say('ready');
  }

  @override
  Future<bool> session() async {
    final d = w.byIp(ip);
    if (d == null || !d.studio) throw QError('studio', '连不上');
    return d.login;
  }

  @override
  Future<void> wake() async {
    if (!ready && status != 'connecting' && ip != null) await open();
  }

  @override
  void leave() {
    gen++;
    on = null;
    super.leave();
  }

  @override
  Future<bool?> isHost(String host, [String? where]) async {
    final d = w.byIp(where ?? ip);
    await Future<void>.delayed(const Duration(milliseconds: 20));
    if (d == null || !d.studio) return null; // 身上没有 Studio、还没起来：问不到
    if (d.deaf > 0) {
      d.deaf--;
      return null;
    }
    return d.host == host;
  }

  @override
  Future<bool> has(String path, {bool refresh = false}) async => false;
  @override
  Future<void> probeFeatures() async {}
  @override
  Future<dynamic> cmd(String name, [Map<String, dynamic>? args, Duration timeout = const Duration(seconds: 15)]) async {
    final d = on;
    if (d == null) throw QError(status == 'login' ? 'login' : 'not_connected');
    d.got.add('Studio $name ${args?['op'] ?? ''}'.trim());
    await Future<void>.delayed(const Duration(milliseconds: 5));
    if (on != d) throw QError('superseded');
    if (name == 'relax' && d.limps) state = {...?state, 'posture': 'limp', 'estop': const {'state': 'confirmed'}};
    return <String, dynamic>{};
  }

  @override
  Future<StudioResponse> fetch(String path, {String method = 'GET', Object? json, Uint8List? bytes, String? contentType, Duration timeout = const Duration(seconds: 15)}) async =>
      StudioResponse(200, {'ok': true});
}

class WorldRobot extends Robot {
  WorldRobot(World w) : _ble = WorldBle(w), _media = WorldMedia(w), _studio = WorldStudio(w), super();
  final WorldBle _ble;
  final WorldMedia _media;
  final WorldStudio _studio;
  @override
  WorldBle get ble => _ble;
  @override
  WorldMedia get media => _media;
  @override
  WorldStudio get studio => _studio;
  @override
  Future<bool> ensureBlePermission() async => true;
  @override
  Future<void> readPhoneNet() async {}

  /// 弹过的提示，按顺序
  final said = <String>[];

  /// 名字下面写成「现在的 IP」（不带「上次」）时，那个地址上不能是别的鸭子。每次重画都对一遍，错了记在这里，测试结束时查。
  /// 只记着一只的不查：那时不用认（[sureItsIt]），头一下先当成它，问清楚不是就断开
  final wrongIp = <String>{};
  @override
  void notifyListeners() {
    final k = known.length > 1 ? current : null, line = k == null ? null : ipLine(k);
    final addr = RegExp(r'^[\d.]+').stringMatch(line ?? ''), there = _ble.w.byIp(addr);
    // 只按 IP 记的、还不知道是哪只：名字没写后 4 位，那个地址上是谁就是谁
    // 蓝牙连着它、它自己报的就是这个：几只都开着热点时地址一样，写的没错
    final own = _ble.on != null && _ble.on!.id == k?.id && _ble.on!.ip == addr;
    if (there != null && !own && !(k!.ipOnly && k.host == null) && there.id != k.id && there.host != k.host) wrongIp.add('写着 ${k.label}，下面的 $line 上却是 ${there.host}');
    super.notifyListeners();
  }

  @override
  void dispose() {
    media
      ..onChange = null
      ..gen = -1;
    studio
      ..onChange = null
      ..gen = -1;
    ble.gen = -1;
    super.dispose();
  }
}

/// 插件（录音、权限、手机信息…）测试里都没有真的：一律回「成功、没有值」
Future<ByteData?> _anyPlugin(String channel, MessageHandler? handler, ByteData? message) async {
  if (handler != null) return handler(message);
  if (channel.startsWith('dev.flutter.pigeon')) return const StandardMessageCodec().encodeMessage(<Object?>[null]);
  if (channel.startsWith('flutter/')) return null;
  return const StandardMethodCodec().encodeSuccessEnvelope(null);
}

/// 开一个 App 的数据层；[known] 是手机里已经记着的几只（存成什么样就写什么样）
Future<WorldRobot> robotIn(World w, {List<Map<String, dynamic>> known = const [], String? current, Map<String, Object> prefs = const {}}) async {
  TestWidgetsFlutterBinding.ensureInitialized().defaultBinaryMessenger.allMessagesHandler = _anyPlugin;
  SharedPreferences.setMockInitialValues({
    if (known.isNotEmpty) 'known': jsonEncode(known),
    'current': ?current,
    ...prefs,
  });
  final r = WorldRobot(w);
  addTearDown(() => expect(r.wrongIp, isEmpty));
  r.toasts.listen((t) => r.said.add(t.text));
  await r.init('测试版');
  return r;
}
