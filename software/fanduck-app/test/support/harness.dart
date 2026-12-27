// 测试台：用假鸭子状态，把真的页面按任意屏幕尺寸排出来，量位置、抓溢出、出图。
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:fanduck/main.dart';
import 'package:fanduck/robot/ble_link.dart';
import 'package:fanduck/robot/media_link.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/home.dart';
import 'package:flutter/rendering.dart' show OffsetLayer;
import 'package:flutter/services.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _NoBle implements FlutterReactiveBle {
  @override
  Stream<BleStatus> get statusStream => const Stream.empty();
  @override
  dynamic noSuchMethod(Invocation i) => throw UnsupportedError('测试里没有蓝牙：${i.memberName}');
}

class FakeBle extends BleLink {
  @override
  FlutterReactiveBle get ble => _NoBle();
  @override
  Future<void> disconnect() async {}

  /// 假装蓝牙连着
  bool on = false;
  @override
  bool get connected => on;
  @override
  Stream<DiscoveredDevice> scan({bool requireLocation = false}) => const Stream.empty();

  /// 蓝牙指令回什么
  Future<dynamic> Function(String method, Map<String, dynamic>? params)? onCall;
  @override
  Future<dynamic> call(String method, [Map<String, dynamic>? params, Duration timeout = const Duration(seconds: 8)]) =>
      onCall == null ? Future.value(null) : onCall!(method, params);
}

class FakeStudio extends StudioLink {
  @override
  bool get ready => status == 'ready';
  @override
  Future<void> open({bool force = false}) async {
    opens++;
  }

  /// 叫它重连了几次
  int opens = 0;
  @override
  Future<void> wake() async {}
  @override
  Future<bool> session() async => status == 'ready';
  @override
  Future<bool> has(String path, {bool refresh = false}) async => knowns[path] ?? true;

  /// 探过的接口：没写的是「还不知道」
  final Map<String, bool> knowns = {};
  @override
  bool? known(String path) => knowns[path];
  @override
  bool? get hasAsr => knowns['/api/asr'];
  @override
  bool? get hasMaintenance => knowns['/api/maintenance'];
  @override
  bool? get hasMicrophone => knowns['/api/microphone'];
  @override
  bool? get hasCameraMount => knowns['/api/camera/mount'];

  final _push = StreamController<Map<String, dynamic>>.broadcast();
  @override
  Stream<Map<String, dynamic>> get frames => _push.stream;

  /// 它推来的一帧，和真的一样：状态记成现在的状态，别的每种记最新一条
  void push(Map<String, dynamic> m) {
    if (m['t'] == 'state') {
      state = m;
    } else {
      lastFrame['${m['t']}'] = m;
      lastFrameAt['${m['t']}'] = DateTime.now();
    }
    _push.add(m);
  }

  /// 发过的指令，和指令回什么
  final cmds = <String>[];
  Future<dynamic> Function(String name, Map<String, dynamic>? args)? onCmd;
  @override
  Future<dynamic> cmd(String name, [Map<String, dynamic>? args, Duration timeout = const Duration(seconds: 15)]) {
    cmds.add('$name $args');
    // 真的鸭子收到卸力以后，下一次报的状态里就软了
    if (name == 'relax') state = {...?state, 'posture': 'limp', 'estop': const {'state': 'confirmed', 'why': '15 颗都已卸力'}};
    return onCmd == null ? Future.value(<String, dynamic>{}) : onCmd!(name, args);
  }

  @override
  Future<StudioFile> downloadFile(String path, {Duration timeout = const Duration(seconds: 60)}) async =>
      StudioFile(Uint8List.fromList([0x50, 0x4B, 3, 4, ...List.filled(700000, 1)]), 'duck-diag-20261221-140312.zip', 'application/zip');
  @override
  Future<void> probeFeatures() async {}
  @override
  Future<StudioResponse> fetch(
    String path, {
    String method = 'GET',
    Object? json,
    Uint8List? bytes,
    String? contentType,
    Duration timeout = const Duration(seconds: 15),
  }) async {
    dynamic v = replies['$method $path'] ?? replies[path];
    if (v is Function) v = await v(json);
    if (v is StudioResponse) return v;
    return StudioResponse(200, v ?? {'ok': true, 'data': <String, dynamic>{}});
  }

  /// 某个接口回什么：整个 body、一个 [StudioResponse]，或者拿到请求再决定的函数。键是路径，或者 'POST /api/ai'
  final Map<String, dynamic> replies = {};
}

class FakeMedia extends MediaLink {
  bool control = false;
  @override
  bool get controlOpen => control;
  @override
  Future<void> open(String? addr) async {}
  @override
  void wake() {}
  @override
  bool notify(String method, [Map<String, dynamic>? params]) => control;
}

class FakeRobot extends Robot {
  final FakeBle _ble = FakeBle();
  @override
  FakeBle get ble => _ble;
  final FakeStudio _studio = FakeStudio();
  final FakeMedia _media = FakeMedia();
  @override
  FakeStudio get studio => _studio;
  @override
  FakeMedia get media => _media;

  /// 认不认得准是哪一只另有测试（which_duck_test），这里都当认准了
  @override
  bool get sureItsIt => true;

  /// 改完状态叫页面重画
  void changed() => notifyListeners();

  /// 直接说它连得怎么样（正在连…、断开了、关机了这几种，真的要等或者要先连过才有）
  DuckLink? linkIs;
  @override
  DuckLink get link => linkIs ?? super.link;

  // 连接的几步：不碰蓝牙、不碰网络，照 on… 里写的回
  bool scanFake = false;
  @override
  bool get scanning => scanFake;
  @override
  Future<void> startScan() async {}
  @override
  Future<void> stopScan() async {}
  Future<void> Function(String id, String name)? onConnect;
  @override
  Future<void> connect(String id, String name, {bool silent = false}) =>
      onConnect == null ? Completer<void>().future : onConnect!(id, name);
  Future<void> Function(String raw)? onConnectWifi;
  @override
  Future<void> connectWifi(String raw, {String? host}) => onConnectWifi == null ? Future.value() : onConnectWifi!(raw);
  Future<bool> Function(KnownRobot k)? onUse;
  @override
  Future<bool> use(KnownRobot k) => onUse == null ? Completer<bool>().future : onUse!(k);
  Future<String> Function()? onLaunch;
  @override
  Future<String> launch() => onLaunch == null ? Completer<String>().future : onLaunch!();
  @override
  Future<void> readPhoneNet() async {}
  @override
  Future<void> checkReach() async => notifyListeners();
  @override
  Future<void> refreshNet() async => notifyListeners();
  Future<List<WifiNet>> Function()? onWifiScan;
  @override
  Future<List<WifiNet>> wifiScan() => onWifiScan == null ? Future.value(const []) : onWifiScan!();
  Future<String?> Function(String ssid, String psk)? onWifiConnect;
  @override
  Future<String?> wifiConnect(String ssid, String psk) => onWifiConnect == null ? Future.value(null) : onWifiConnect!(ssid, psk);

  /// 摇杆推出来的值（按顺序记着）
  final sticks = <String>[];
  @override
  void setSticks({double? lx, double? ly, double? rx, double? ry}) {
    sticks.add('${lx?.toStringAsFixed(2)},${ly?.toStringAsFixed(2)},${rx?.toStringAsFixed(2)},${ry?.toStringAsFixed(2)}');
    super.setSticks(lx: lx, ly: ly, rx: rx, ry: ry);
  }
}

/// 几种常见状态。名字给测试和截图用。
const scenes = ['offline', 'standing', 'sitting', 'login', 'video', 'camoff', 'warns', 'wifi', 'record'];

/// 记着的几只：第一只是现在这只。名字后面那 4 位从蓝牙地址来
final _known = [
  KnownRobot('A8:42:E3:4D:3F:2A', 'duck 192.168.0.23', '192.168.0.23', 'Home', 'duck-3f2a'),
  KnownRobot('A8:42:E3:4D:98:D6', 'duck 192.168.0.31', '192.168.0.31', 'TP-LINK_5G_LivingRoom_Extender01', 'duck-98d6'),
  KnownRobot('A8:42:E3:4D:C4:1B', 'microduck', null),
  KnownRobot('ip:192.168.0.45', 'microduck', '192.168.0.45'),
  KnownRobot('A8:42:E3:4D:0B:77', 'microduck', '10.0.0.8', '工作室'),
];
void setDucks(FakeRobot r, int n) {
  r.known = [for (final k in _known.take(n)) KnownRobot.fromJson(k.toJson())];
  r.currentId = n == 0 ? null : r.known.first.id;
}

void setScene(FakeRobot r, String scene) {
  setDucks(r, 1);
  r.ip = '192.168.0.23';
  r.studio.status = 'ready';
  r.media
    ..want = true
    ..hasVideo = false
    ..control = false
    ..state = 'noservice';
  r.studio.state = {
    't': 'state',
    'auth': {'has_password': true},
    'posture': 'holding',
    'battery': {'pct': 86, 'volts': 7.9},
    'cpu': {'c': 58, 'hot': false},
    'servos': {'online': 15, 'total': 15, 'stale': <String>[]},
    'tilt_deg': 1.2,
    'build': '2026.12.20',
  };
  switch (scene) {
    case 'offline':
      r.studio.status = 'off';
      r.studio.state = null;
      r.media.state = 'lost';
    case 'sitting':
      r.studio.state!['posture'] = 'sitting';
    case 'login':
      // 视频通道通了，Studio 要登录：登录卡片出现
      r.studio.status = 'login';
      r.studio.state = null;
      r.media.control = true;
    case 'video':
      r.media
        ..hasVideo = true
        ..state = 'live'
        ..control = true;
    case 'camoff':
      r.media
        ..want = false
        ..state = 'off';
    case 'warns':
      // 能同时出现的提醒条都出现：连着热点、舵机掉线、标定没做完
      r.studio.state!
        ..['posture'] = 'commissioning'
        ..['mode'] = 'commissioning'
        ..['servos'] = {'online': 13, 'total': 15, 'stale': ['右膝', '左踝']}
        ..['net'] = {'mode': 'hotspot', 'hotspot': {'ssid': 'microduck-3f2a'}};
    case 'wifi':
      // 蓝牙连着，手机和 microduck 不在同一个 WiFi：最高的那张提醒卡片
      r.ble.on = true;
      r
        ..bleState = 'connected'
        ..netStatus = {'state': 'connected', 'ssid': 'HUAWEI-Home-5G'}
        ..reachable = false
        ..phoneOnWifi = true;
      r.studio
        ..status = 'unreachable'
        ..state = null;
      r.media.state = 'lost';
    case 'record':
      // 正在用这台手机录动作：录制条，再加一条舵机掉线
      r.studio.state!['servos'] = {'online': 13, 'total': 15, 'stale': ['右膝', '左踝']};
      r.studio.padSnapshot = {
        't': 'pad',
        'motion_studio': {
          'state': 'recording',
          'owner': {'mine': true, 'by': '手机'},
          'elapsed_s': 12.4,
        },
      };
  }
}

const _codec = StandardMethodCodec();

/// 插件都没有真的：方法通道一律回 null，pigeon 通道回「成功、没有值」
Future<ByteData?> _anyPlugin(String channel, MessageHandler? handler, ByteData? message) async {
  if (handler != null) return handler(message);
  if (channel.startsWith('dev.flutter.pigeon')) return const StandardMessageCodec().encodeMessage(<Object?>[null]);
  if (channel.startsWith('flutter/')) return null;
  return _codec.encodeSuccessEnvelope(null);
}

bool _fonts = false;
Future<void> loadFonts() async {
  if (_fonts) return;
  _fonts = true;
  final list = jsonDecode(await rootBundle.loadString('FontManifest.json')) as List;
  for (final f in list) {
    final l = FontLoader((f as Map)['family'] as String);
    for (final a in f['fonts'] as List) {
      l.addFont(rootBundle.load((a as Map)['asset'] as String));
    }
    await l.load();
  }
  // 中文：真机用系统字体。这台电脑上有就借来，量宽和出图都更准；没有也能测（缺字按一字宽的方块算）
  for (final p in ['/System/Library/Fonts/Supplemental/Arial Unicode.ttf', '/Library/Fonts/Arial Unicode.ttf']) {
    final f = File(p);
    if (!f.existsSync()) continue;
    final bytes = f.readAsBytesSync();
    for (final family in ['Noto Sans SC', 'PingFang SC', 'HarmonyOS Sans SC']) {
      await (FontLoader(family)..addFont(Future.value(ByteData.sublistView(bytes)))).load();
    }
    break;
  }
}

/// 手机屏幕：物理像素 + 像素比 + 系统栏占的像素（和 adb shell wm size / wm density 报的一致）
class Phone {
  final String name;
  final double w, h, dpr, top, bottom, left, right;
  const Phone(this.name, this.w, this.h, this.dpr, {this.top = 24, this.bottom = 24, this.left = 0, this.right = 0});
  Size get logical => Size(w / dpr, h / dpr);

  /// 横过来：状态栏收起（遥控页是沉浸模式），挖孔在左边
  Phone get landscape => Phone('$name-land', h, w, dpr, top: 0, bottom: 0, left: top);
  Phone at(double w, double h) => Phone('$name-${w.round()}x${h.round()}', w * dpr, h * dpr, dpr, top: top, bottom: bottom);
}

const emulatorPhone = Phone('emu411', 1080, 2400, 2.625);
const userPhone = Phone('pz261a', 1200, 2670, 3.25);

/// 页面排版时报的错（溢出等）。每次 [pumpApp] 清空
final errors = <String>[];
void Function(FlutterErrorDetails)? _oldOnError;

/// [pumpApp] 把排版报的错接到了 [errors]。flutter_test 靠原来的那个报告失败，测试一结束就要还回去，
/// 不然测试失败时报不出来，会一直卡着。不能等到 tearDown：它在那之前就检查
void _giveBack() {
  if (_oldOnError != null) FlutterError.onError = _oldOnError;
  _oldOnError = null;
}

/// 用 [pumpApp] 的测试都写在这里面，别直接用 testWidgets：半路失败时也会 [_giveBack]
void appTest(String name, Future<void> Function(WidgetTester t) body) => testWidgets(name, (t) async {
  try {
    await body(t);
  } finally {
    _giveBack();
  }
});

/// 打开 App。[page] 不写就是首页（四个 tab）；写了就在首页上面再打开那一页。
Future<FakeRobot> pumpApp(
  WidgetTester t,
  Phone p, {
  String scene = 'standing',
  double textScale = 1,
  Widget Function()? page,
  Map<String, Object> prefs = const {},
  void Function(FakeRobot r)? tweak,
}) async {
  errors.clear();
  final b = TestWidgetsFlutterBinding.ensureInitialized();
  b.defaultBinaryMessenger.allMessagesHandler = _anyPlugin;
  await t.runAsync(loadFonts);
  setPhone(t, p);
  t.platformDispatcher.textScaleFactorTestValue = textScale;
  SharedPreferences.setMockInitialValues({'setupDone': true, ...prefs});
  _oldOnError ??= FlutterError.onError;
  FlutterError.onError = (d) {
    errors.add(d.exceptionAsString().split('\n').first);
  };
  final r = FakeRobot();
  await t.runAsync(() => r.init('测试版'));
  setScene(r, scene);
  tweak?.call(r);
  await t.pumpWidget(MicroduckApp(robot: r));
  final nav = t.state<NavigatorState>(find.byType(Navigator).first);
  nav.pushAndRemoveUntil(PageRouteBuilder(pageBuilder: (_, _, _) => const HomeShell()), (_) => false);
  await settle(t);
  if (page != null) {
    nav.push(PageRouteBuilder(pageBuilder: (_, _, _) => page()));
    await settle(t);
  }
  addTearDown(() async {
    t.view.reset();
    t.platformDispatcher.clearAllTestValues();
  });
  return r;
}

void setPhone(WidgetTester t, Phone p) {
  t.view.physicalSize = Size(p.w, p.h);
  t.view.devicePixelRatio = p.dpr;
  final pad = FakeViewPadding(top: p.top * p.dpr, bottom: p.bottom * p.dpr, left: p.left * p.dpr, right: p.right * p.dpr);
  t.view.padding = pad;
  t.view.viewPadding = pad;
  t.view.viewInsets = FakeViewPadding.zero; // 键盘收着
}

/// 页面里有一直转的动画、定时器，不能用 pumpAndSettle
Future<void> settle(WidgetTester t) async {
  for (var i = 0; i < 8; i++) {
    await t.pump(const Duration(milliseconds: 100));
  }
}

/// 收尾：把页面拆掉、把机器人的定时器停掉
Future<void> done(WidgetTester t, FakeRobot r) async {
  await t.pumpWidget(const SizedBox());
  r.dispose();
  await t.pump(const Duration(seconds: 30)); // 页面走了以后还会响一次的定时器（最长 20 多秒）也让它响完
  _giveBack();
}

/// 出一张图（真实像素的一半，够看清）
Future<void> shot(WidgetTester t, String path) async {
  final view = t.binding.renderViews.first;
  final layer = view.debugLayer! as OffsetLayer;
  final dpr = t.view.devicePixelRatio;
  await t.runAsync(() async {
    final img = await layer.toImage(Offset.zero & (view.size * dpr), pixelRatio: 0.5);
    final png = await img.toByteData(format: ui.ImageByteFormat.png);
    File(path)
      ..parent.createSync(recursive: true)
      ..writeAsBytesSync(png!.buffer.asUint8List());
    img.dispose();
  });
}
