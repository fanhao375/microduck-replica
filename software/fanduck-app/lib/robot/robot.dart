import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:device_info_plus/device_info_plus.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart' show MethodChannel;
import 'package:flutter/widgets.dart' show AppLifecycleListener, AppLifecycleState;
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';
import 'package:network_info_plus/network_info_plus.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:record/record.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'ble_link.dart';
import 'drive.dart';
import 'errors.dart';
import 'media_link.dart';
import 'motion.dart';
import 'studio_link.dart';

/// 记住的一只 microduck。每只都叫 microduck，靠后面 4 位分清：蓝牙地址的后 4 位，每只固定不变。
class KnownRobot {
  final String id; // 蓝牙地址；只按 IP 连过的是「ip:192.168.1.23」
  String name; // 蓝牙广播里的名字，只给排查用；界面上写 [label]
  String? ip;
  String? ssid; // 它上次连的 WiFi
  /// 它的 Studio 自己报的名字（duck-98d6）。IP 会换主人，这个不会：靠它认出「这个地址上是不是它」
  String? host;
  String? pin; // 这一只的 PIN
  KnownRobot(this.id, this.name, this.ip, [this.ssid, this.host, this.pin]);

  bool get ipOnly => id.startsWith('ip:');

  /// 它上次的地址。只按 IP 连过的，没记住就从编号里取
  String? get addr => ip ?? (ipOnly ? id.substring(3).split('#').first : null);

  /// 名字后面那 4 位：98:D6:BB:12:3F:2A → 3F2A。只按 IP 连过的不知道，是 null
  static String? tailOf(String id) {
    if (id.startsWith('ip:')) return null;
    final s = id.replaceAll(RegExp('[^0-9A-Za-z]'), '').toUpperCase();
    return s.length < 4 ? null : s.substring(s.length - 4);
  }

  String? get tail => tailOf(id);

  /// 给人看的名字：microduck-3F2A
  String get label => tail == null ? 'microduck' : 'microduck-$tail';

  Map<String, dynamic> toJson() => {
    'id': id,
    'name': name,
    'ip': ip,
    'ssid': ssid,
    if (host != null) 'host': host,
    if (pin != null) 'pin': pin,
  };
  static KnownRobot fromJson(Map<String, dynamic> j) => KnownRobot(
    j['id'] as String,
    (j['name'] as String?) ?? 'microduck',
    j['ip'] as String?,
    j['ssid'] as String?,
    j['host'] as String?,
    j['pin'] as String?,
  );
}

/// 现在这只连得怎么样（界面上只写这几种说法）
enum DuckLink {
  none, // 还没加过
  off, // 没连上
  connecting, // 正在连…（只在真的在连的那几秒，后台自己重试不算）
  lost, // 断开了
  bleOnly, // 只连了蓝牙
  login, // 要登录
  on, // 已连上
  poweringOff, // 正在关机…
  poweredOff, // 关机了
}

class FoundRobot {
  final String id, name;
  final int rssi;

  /// 正连着别的手机（新驱动会改发「不能连」的广播），这时连不上，等那边断开
  final bool busy;

  /// 广播里带的 IP；还没连 WiFi、或者没说，是 null
  final String? advIp;

  /// 广播里说了它还没连 WiFi
  final bool noWifi;
  FoundRobot(this.id, this.name, this.rssi, {this.busy = false, this.advIp, this.noWifi = false});

  /// 听到一次广播。有时只收到半截（没带名字，或者没带 IP），就沿用上一次听到的 [old]，免得名字和 IP 一闪一闪
  factory FoundRobot.heard(DiscoveredDevice d, FoundRobot? old) {
    final name = d.name.isNotEmpty ? d.name : old?.name ?? 'microduck';
    final adv = BleAdvert.parse(d.manufacturerData);
    return FoundRobot(
      d.id,
      name,
      d.rssi,
      busy: adv?.busy ?? false,
      advIp: adv == null ? ipIn(name) ?? old?.advIp : adv.ip,
      noWifi: adv == null ? old?.noWifi ?? false : adv.ip == null,
    );
  }

  /// 名字下面那一行，和 [Robot.ipLine] 一样的说法。广播里没说就是 null
  String? get ipLine => advIp == Robot.hotspotIp ? Robot._hotspotLine : advIp ?? (noWifi ? Robot._noWifiLine : null);

  /// 有的鸭子把 IP 写在蓝牙名里（duck 192.168.1.23）
  static String? ipIn(String name) => RegExp(r'(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])').stringMatch(name);

  /// 名字后面那 4 位，和 [KnownRobot.tail] 一样算
  String? get tail => KnownRobot.tailOf(id);
  String get label => tail == null ? 'microduck' : 'microduck-$tail';
}

class WifiNet {
  final String ssid, security;
  final int signal;
  final bool saved;
  WifiNet(this.ssid, this.signal, this.security, this.saved);
  bool get open => security == 'open';
}

class CmdLog {
  final DateTime t;
  final String method, params, via, result;
  final int ms;

  /// 发给哪一只的：后 4 位，不知道的写地址
  final String who;
  CmdLog(this.t, this.who, this.method, this.params, this.via, this.result, this.ms);
  String get line =>
      '${t.toIso8601String().substring(11, 19)}  $who  $method $params  [$via]  ${ms}ms  → $result';
}

/// 一条提示：text 给人看，bad = 出错 / 警告。
class Toast {
  final String text;
  final bool bad;

  /// 提示上带的按钮：'net' 怎么连、'login' 去登录、'connect' 去连接
  final String? action;

  /// 发口令的那一页自己会写原因（语音页、文字对话）：不弹出来
  final bool quiet;
  Toast(this.text, {this.bad = false, this.action, this.quiet = false});
}

/// 13 个情绪动作（官方 robotd/emotions，API 49 起），DuckBuddy emotion.rs。
const emotions = <(String, String)>[
  ('yes', '同意'),
  ('no', '拒绝'),
  ('excited', '兴奋'),
  ('laugh', '大笑'),
  ('curious', '好奇'),
  ('mmh', '嗯…'),
  ('sad', '难过'),
  ('angry', '生气'),
  ('impatient', '不耐烦'),
  ('defiant', '不服'),
  ('mock', '做鬼脸'),
  ('devastated', '崩溃'),
  ('yes_fast', '连连点头'),
];

const skillNames = <String, String>{
  'sit_toggle': '坐下 / 站起',
  'kick_left': '左脚踢',
  'kick_right': '右脚踢',
  'roulade': '前滚翻',
  'ground_pick': '低头捡东西',
  'crouch': '深蹲',
  'idle_chest': '抖一抖',
};

/// 倒立、跳跃：只能从 Studio 做。「站正了才能跳、倒过来了才能倒立」的检查在 Studio 里，
/// 直接发 robot.do 会绕过它
const stuntSkills = {'handstand': '倒立', 'hop_stable': '跳跃'};

/// 这个 App 去掉的动作：苏醒（stand_test）。机器人装了也不列、不发
const removedSkills = {'stand_test'};

/// 没连上 WiFi 的原因（机器人给的代号）→ 给人看的一句。蓝牙和热点两条路都用它
const wifiWhy = {
  'bad_key': '密码不对，注意大小写，再输一次',
  'not_found': '它找不到这个 WiFi。拿近路由器再试，或者换 2.4G 的；隐藏的 WiFi 连不了',
  'timeout': '连到一半没成。再试一次，不行就重启路由器',
  'unsupported': '它连不了这个 WiFi。有密码的要填密码；要账号登录的，换家里的 WiFi 或手机热点',
};

/// 整个 App 的数据层：蓝牙、视频通道、Studio 三条路，和界面要的所有状态。
class Robot extends ChangeNotifier {
  final ble = BleLink();
  final media = MediaLink();
  final studio = StudioLink();
  late SharedPreferences _prefs;

  // ---------- 记住的东西
  List<KnownRobot> known = [];
  String? currentId;

  /// 正在第一次连的那只：连成了才进 [known]，连不成就当没发生过
  KnownRobot? _new;

  /// 换一只就加一。等回话的时候换了一只的，靠它知道「这个结果不是现在这只的」，
  /// 各功能按只记的东西（电量提醒、画面提示…）也靠它清零
  int duckNo = 0;
  bool setupDone = false;
  String appVersion = '';

  /// 现在这只；一只都没有是 null
  KnownRobot? get current {
    final n = _new;
    if (n != null && n.id == currentId) return n;
    for (final k in known) {
      if (k.id == currentId) return k;
    }
    return known.isNotEmpty ? known.first : null;
  }

  /// 现在这只的名字：microduck-3F2A。句子里说到它就写「它」，不用名字
  String get duckName => current?.label ?? 'microduck';

  /// 记着的其他几只
  List<KnownRobot> get others {
    final c = current;
    return [
      for (final k in known)
        if (k.id != c?.id) k,
    ];
  }

  // ---------- 连接状态
  /// idle / scanning / connecting / connected / lost
  String bleState = 'idle';
  String connectStep = '';
  String? connectError;
  int? apiVersion;
  String? ip;

  /// 蓝牙上问到的地址：它自己说的，一定是现在这只的
  String? _bleIp;
  List<FoundRobot> found = [];
  StreamSubscription<DiscoveredDevice>? _scanSub;
  Timer? _scanStop;

  // ---------- 状态数据（拿不到就是 null，界面显示「—」）
  Map<String, dynamic>? health;
  DateTime? healthAt;
  Map<String, dynamic>? robotState; // robot.state（10 Hz，视频通道）
  Map<String, dynamic>? netStatus;
  String? games; // robot.mode 里正在玩的
  /// 玩法开没开（robot.mode 读到的）：null = 这次连接还没读到，界面不能当成「关」
  Map<String, bool>? gameOn;
  /// 主程序自己报的「有没有追激光」（robot.mode 里的 laser_supported）：null = 没报过。
  /// 98d6 这类定制主程序接口版本是 43，但有 robot.laserTrack，只能靠这个认出来。
  bool? laserSupported;
  int _linkEpoch = 0; // 连接换了 / 断了加一：之前发出去的 robot.mode 回来了也不算数
  bool _gamesReading = false;
  int _gamesTriedEpoch = -1;

  final _toasts = StreamController<Toast>.broadcast();
  Stream<Toast> get toasts => _toasts.stream;
  /// 在 `runZoned(…, zoneValues: {#quiet: true})` 里做的事，没做成的原因只给等着它的那一页，不弹出来。
  /// 别处同时来的提示（没卸力、电量低）照样弹
  void toast(String t, {bool bad = false, String? action}) =>
      _toasts.add(Toast(t, bad: bad, action: action, quiet: bad && Zone.current[#quiet] == true));

  /// PIN 被拒时，界面弹框问用户；返回 null = 取消。
  Future<String?> Function(int triesLeft)? askPin;

  Timer? _poll, _drive, _stateTick, _netTick;
  AppLifecycleListener? _life;
  int _netTicks = 0;
  bool _polling = false, _stateDirty = false;

  Robot() {
    ble.onGone = () {
      bleState = 'lost';
      _dropLinkState();
      notifyListeners();
    };
    media.onChange = () {
      _keepSure();
      _dropLinkState();
      notifyListeners();
    };
    media.onSubscribed = (r) {
      // 情绪名：有 emotions 就看它；官方 robotd 也会把情绪名并在 skills 清单里
      final names = <String>{};
      for (final k in ['emotions', 'skills']) {
        final l = r[k];
        if (l is! List) continue;
        for (final x in l) {
          final n = (x is Map ? x['name'] : x)?.toString();
          if (n != null && (k == 'emotions' || _isEmotion(n))) names.add(n);
        }
      }
      if (r['emotions'] is List || r['skills'] is List) {
        robotEmotions = names.toList();
        notifyListeners();
      }
      if (robotSkills == null) _loadSkills();
    };
    media.onRobotState = (s) {
      robotState = s;
      _stateDirty = true;
    };
    studio.onChange = () {
      _keepSure();
      _checkWho();
      _askWho();
      notifyListeners();
    };
    studio.onCookie = (c) => _prefs.setString('studio.cookie.${studio.ip}', c);
    // 界面上只给一句中文，英文原文记进指令记录（同一条连着出现只记一次：界面重画也会调 describe）
    onRawError = (raw) {
      if (raw == _lastRawError) return;
      _lastRawError = raw;
      logCmd('出错原文', null, '', raw.length > 300 ? '${raw.substring(0, 300)}…' : raw, 0);
    };
  }
  String? _lastRawError;

  Future<void> init(String version) async {
    appVersion = version;
    _prefs = await SharedPreferences.getInstance();
    try {
      final raw = _prefs.getString('known');
      if (raw != null)
        known = (jsonDecode(raw) as List)
            .map(
              (e) => KnownRobot.fromJson(Map<String, dynamic>.from(e as Map)),
            )
            .toList();
    } catch (_) {}
    currentId = _prefs.getString('current');
    _prefs.remove('owner'); // 1.0.29 以前存过的主人名字，不再用
    _prefs.remove('botName'); // 1.0.9 存过的本地昵称，不再用
    setupDone = _prefs.getBool('setupDone') ?? false;
    final k = current;
    // 1.0.33 以前全部鸭子共用一个 PIN（最后连成的那只的）：归到现在这只
    final oldPin = _prefs.getString('pin');
    if (oldPin != null) {
      if (k != null) {
        k.pin ??= oldPin;
        _saveKnown();
      }
      _prefs.remove('pin');
    }
    if (k?.ip != null) _setIp(k!.ip!, save: false);
    // App 切到后台：Studio 心跳报不可见（停舵机页 / 手柄页的加速推送和 pad 续租），回到前台恢复
    _life = AppLifecycleListener(
      onStateChange: (s) {
        if (s == AppLifecycleState.resumed) {
          studio.visible = true;
          if (_away) unawaited(_wake());
          _away = false;
        } else if (s == AppLifecycleState.hidden ||
            s == AppLifecycleState.paused ||
            s == AppLifecycleState.detached) {
          studio.visible = false;
          // hidden、paused 会先后来，只在刚离开时记
          if (!_away) _bleBefore = bleConnected;
          _away = true;
        }
      },
    );
    _poll = Timer.periodic(const Duration(seconds: 5), (_) => _pollHealth());
    _netTick = Timer.periodic(netEvery, (_) => _netCheck());
    ble.ble.statusStream.listen((s) {
      bleStatus = s;
      notifyListeners();
    }, onError: (_) {});
    _stateTick = Timer.periodic(const Duration(milliseconds: 500), (_) {
      if (_stateDirty) {
        _stateDirty = false;
        notifyListeners();
      }
    });
    notifyListeners();
  }

  bool _away = false, _bleBefore = false;

  /// 从后台回来：三条路马上各试一次，不等 10 秒一次的检查。
  /// 蓝牙只在离开前连着、现在断了时才重连，不弹提示。
  Future<void> _wake() async {
    if (ip != null && !anyLink) _tryFor();
    media.wake();
    unawaited(studio.wake());
    final k = current;
    if (_bleBefore && k != null && !k.ipOnly && (bleState == 'lost' || bleState == 'idle')) {
      unawaited(connect(k.id, k.name, silent: true).catchError((_) {}));
    }
    if (ip != null) await checkReach();
  }

  // ----------------------------------------------------------------------
  // 画面方向：每台摄像头装的角度可能不一样。
  // 新版 Studio 有 /api/camera/mount：改的是 microduck 自己的摄像头安装角度（mediad --rotate），
  // 它把这个角度告诉所有看画面的手机和网页，也用它把追激光、认球、认 microduck 的画面摆正。
  // 老版 Studio 没有这个接口，或者没登录：只能转这台手机上的显示和拍的照片，按 microduck 分别记。
  String get _camRotateKey => 'camRotate.${current?.id ?? ''}';

  /// 用户在摄像头页把画面顺时针转了多少度：0 / 90 / 180 / 270
  int get camRotate => _prefs.getInt(_camRotateKey) ?? 0;

  /// 画面（遥控页、横屏、摄像头页）和照片都按这个转
  int get videoTurns => MediaLink.turnsOf(media.rotate, camRotate);

  /// 正在把角度写到 microduck 上（视频服务要重启几秒）
  bool camMountBusy = false;

  /// 这台能不能把角度写到 microduck 上：true 能，false 只能转手机上的，null 还不知道（没登录 / 还没探）
  bool? get camMountOnRobot => studio.ready ? studio.hasCameraMount : (studio.hasCameraMount == false ? false : null);

  /// 顺时针转 90°。能写到 microduck 上就写（把手机上以前自己转的也并进去、清零），返回给用户看的一句话；
  /// 写不了就只转手机上的显示。写失败抛 QError，角度不变。
  Future<String> rotateCamera() async {
    if (camMountBusy) return '上一次还没转完，等一下';
    if (studio.ready && await studio.has('/api/camera/mount')) {
      camMountBusy = true;
      notifyListeners();
      try {
        final now = await studioApi('/api/camera/mount', log: true);
        final cur = now is Map && now['degrees'] is num ? (now['degrees'] as num).toInt() : media.rotate;
        final target = (cur + camRotate + 90) % 360;
        final r = await studioApi(
          '/api/camera/mount',
          json: {'degrees': target},
          timeout: const Duration(seconds: 75),
          log: true,
        );
        final got = r is Map && r['degrees'] is num ? (r['degrees'] as num).toInt() : target;
        await _prefs.remove(_camRotateKey);
        media.rotate = got; // 视频服务重启后会再报一次，先按写进去的显示
        return '转好了，画面过几秒回来';
      } finally {
        camMountBusy = false;
        notifyListeners();
      }
    }
    final v = (camRotate + 90) % 360;
    final saved = _prefs.setInt(_camRotateKey, v);
    notifyListeners();
    await saved;
    return '转好了（只改了这台手机上的画面）';
  }

  void _saveKnown() => _prefs.setString(
    'known',
    jsonEncode(known.map((e) => e.toJson()).toList()),
  );

  Future<void> markSetupDone() async {
    setupDone = true;
    await _prefs.setBool('setupDone', true);
    notifyListeners();
  }

  // ======================================================================
  // 连接状态（给界面用）
  bool get bleConnected => bleState == 'connected' && ble.connected;
  bool get controlOpen => media.controlOpen && sureItsIt;

  /// 认准了是它的那个地址：蓝牙上它自己说的，或者地址上那只报的名字对得上
  String? _sureIp;
  bool _wifiUp = false;

  /// 现在这个地址上真的是它吗。记着好几只时，认准了才发指令（屏幕上写着谁，动作就只能到谁那里）。
  /// 只有这一只的、只按地址连过又不知道叫什么的，不用认
  bool get sureItsIt {
    final k = current, v = ip;
    if (k == null || v == null || known.every((e) => e.id == k.id)) return true;
    return _sureIp == v || (_bleIp == v && v != hotspotIp) || (k.ipOnly && k.host == null);
  }

  /// WiFi 那两条路都断过，这个地址就可能归了另一只：重新认
  void _keepSure() {
    final up = media.controlOpen || studio.ready || studio.status == 'login';
    if (_wifiUp && !up) {
      _sureIp = _asked = studio.duckLabel = null;
      if (!bleConnected || _bleIp == hotspotIp) _bleIp = null;
    }
    _wifiUp = up;
  }
  bool get studioReady => studio.ready;

  /// 能发指令了吗（蓝牙、视频通道、Studio 有一条就行）
  bool get linked => bleConnected || controlOpen;
  bool get anyLink => linked || studioReady;

  /// 自己关了画面，又没有 Studio 那条路：摇杆、卸力都跟着断了，开了画面就接得回来
  bool get needsPicture => !media.want && ip != null && !studioReady && (linked || studio.status == 'login');

  /// 换了地址、从后台回来以后的头几秒算「正在连…」；过了还没连上就照实写「没连上」，
  /// 后台自己的重试（5 秒、10 秒一次）不再让字跳来跳去
  Timer? _tryEnd;
  void _tryFor([Duration d = const Duration(seconds: 8)]) {
    _tryEnd?.cancel();
    _tryEnd = Timer(d, () {
      _tryEnd = null;
      notifyListeners();
    });
  }

  /// 用户点了连接、还没出结果：等于 [_connectNo] 才算（又点了别的，前一次就不算了）
  int? _usingNo;

  /// 连上过、现在断了（没连上过的写「没连上」，不写「断开了」）
  bool _wasOn = false;
  bool _wifiOn = false; // 上一次通知时 WiFi 通着没有

  @override
  void notifyListeners() {
    final on = controlOpen || studioReady;
    if (on && !_wifiOn) connectError = null; // 刚连上：以前没连上的原因不要了，不然以后断了还写着它
    _wifiOn = on;
    if (linked || studioReady) {
      _wasOn = true;
      poweredOff = hungUp = false;
    }
    super.notifyListeners();
  }

  DuckLink get link {
    if (poweringOff) return DuckLink.poweringOff;
    if (controlOpen || studioReady) return DuckLink.on;
    if (studio.status == 'login') return DuckLink.login;
    final trying =
        _usingNo == _connectNo ||
        (_tryEnd != null && ip != null && (media.state == 'connecting' || studio.status == 'connecting'));
    if (bleConnected) return trying ? DuckLink.connecting : DuckLink.bleOnly;
    if (bleState == 'connecting' || trying) return DuckLink.connecting;
    if (poweredOff) return DuckLink.poweredOff;
    if (current == null) return DuckLink.none;
    return _wasOn ? DuckLink.lost : DuckLink.off;
  }

  /// 它现在连得怎么样，全 App 只用这几个说法
  String get connText => switch (link) {
    DuckLink.none => '还没加过',
    DuckLink.off => '没连上',
    DuckLink.connecting => '正在连…',
    DuckLink.lost => '断开了',
    DuckLink.bleOnly => '只连了蓝牙',
    DuckLink.login => '要登录',
    DuckLink.on => '已连上',
    DuckLink.poweringOff => '正在关机…',
    DuckLink.poweredOff => '关机了',
  };

  static const _hotspotLine = '$hotspotIp · 它的热点', _noWifiLine = '还没连 WiFi';

  /// 名字下面那一行：它现在的 IP。没连着的写上次的（可能变了）；它没连 WiFi 就直说；都不知道是 null
  String? ipLine(KnownRobot k) {
    // 热点的地址哪只都一样，不当上次的；只按 IP 连过的没有别的可认，照写。第一次连、还没连上的不写「上次」
    final a = k.addr, last = a == null || (a == hotspotIp && !k.ipOnly) ? null : (identical(k, _new) ? a : '上次 $a');
    if (k.id != current?.id) return last;
    // WiFi 通着，而且认准了这个地址上的是它
    final v = ip;
    if (v != null && sureItsIt && (controlOpen || studioReady || studio.status == 'login')) return v == hotspotIp ? _hotspotLine : v;
    if (!bleConnected) return last;
    // 只连着蓝牙：听它自己说的
    if (_onOwnHotspot) return _hotspotLine;
    if (netStatus?['state'] == 'disconnected') return _noWifiLine;
    final own = '${netStatus?['ip4'] ?? ''}'.split('/').first;
    return own.isEmpty || own == '0.0.0.0' ? last : own;
  }

  /// 停在「配对」这一步：手机这时会弹系统的配对框，要用户点
  bool get pairing => bleState == 'connecting' && connectStep == '配对';

  // ---------- 各功能自己的服务挂在这里（不用改这个文件）
  final Map<Type, Object> _ext = {};

  /// 取（第一次时建）这只 Robot 上的一个功能服务，按类型一份：
  /// `final rec = robot.ext<RecordService>((r) => RecordService(r));`
  /// 服务是 ChangeNotifier 的，Robot 销毁时一起 dispose。
  T ext<T extends Object>(T Function(Robot r) create) =>
      (_ext[T] ??= create(this)) as T;

  // ---------- 数字（拿不到就 null）
  Map<String, dynamic>? get _st => studio.ready ? studio.state : null;

  /// Studio 的 state 帧原样（10 Hz 更新，界面约每秒重画一次）；Studio 没连上是 null
  Map<String, dynamic>? get studioState => _st;

  /// Studio 推的其它帧，每种最新的一条：lastFrame['servo'] / ['imu'] / ['tune'] / ['commit'] / ['log'] / ['pad'] …
  /// 没有这个键 = 没收到过（这台的 Studio 不推，或者心跳的 route 不对）
  Map<String, Map<String, dynamic>> get lastFrame => studio.lastFrame;
  Map<String, DateTime> get lastFrameAt => studio.lastFrameAt;

  /// 某一种帧最新的一条；Studio 没连上或没收到过是 null
  Map<String, dynamic>? frame(String t) => studio.ready ? studio.lastFrame[t] : null;

  /// 手柄整份快照（pad 帧合并过省掉的长列表）；没收到过是 null。只有 5 个字段的摘要见 [pad]
  Map<String, dynamic>? get padSnapshot => studio.ready ? studio.padSnapshot : null;

  /// Studio 推来的每一条消息（result 除外），看进度的页面自己听
  Stream<Map<String, dynamic>> get frames => studio.frames;

  double? get batteryPct {
    final b = _st?['battery'];
    if (b is Map && b['pct'] is num) return (b['pct'] as num).toDouble();
    final h = health?['battery'];
    if (h is Map && h['percent'] is num)
      return (h['percent'] as num).toDouble();
    return null;
  }

  double? get batteryVolts {
    final b = _st?['battery'];
    if (b is Map && b['volts'] is num) return (b['volts'] as num).toDouble();
    final h = health?['battery'];
    if (h is Map && h['volts'] is num) return (h['volts'] as num).toDouble();
    return null;
  }

  double? get boardTemp {
    final c = _st?['cpu'];
    if (c is Map && c['c'] is num) return (c['c'] as num).toDouble();
    if (health?['cpu_temp_c'] is num)
      return (health!['cpu_temp_c'] as num).toDouble();
    return null;
  }

  double? get motorMaxTemp {
    final m = health?['motors'];
    if (m is Map && m['max_c'] is num) return (m['max_c'] as num).toDouble();
    final s = _st?['servos'];
    if (s is Map && s['hottest'] is Map && (s['hottest'] as Map)['c'] is num)
      return ((s['hottest'] as Map)['c'] as num).toDouble();
    return null;
  }

  /// 最热的那颗舵机的中文名；认不出的名字不显示（不把 right_knee 这种英文给人看）
  String? get motorHottest {
    final s = _st?['servos'];
    if (s is Map && s['hottest'] is Map)
      return jointCn((s['hottest'] as Map)['name']);
    final m = health?['motors'];
    if (m is Map) return jointCn(m['hottest']);
    return null;
  }

  (int, int)? get servos {
    final s = _st?['servos'];
    if (s is Map && s['online'] is num && s['total'] is num)
      return ((s['online'] as num).toInt(), (s['total'] as num).toInt());
    return null;
  }

  List<String> get staleServos {
    final s = _st?['servos'];
    if (s is Map && s['stale'] is List)
      return [for (final e in s['stale'] as List) jointCn(e) ?? e.toString()];
    return const [];
  }

  double? get tiltDeg =>
      _st?['tilt_deg'] is num ? (_st!['tilt_deg'] as num).toDouble() : null;

  /// Studio 的姿势：walking / policy / holding / homing / sitting / limp / starting / commissioning / absent / unknown
  String? get posture => _st?['posture'] as String?;

  String? get postureText {
    switch (posture) {
      case 'walking':
        return '正在走';
      case 'policy':
        return '能走了';
      case 'holding':
        return '站着';
      case 'homing':
        return '正在站好';
      case 'sitting':
        return '坐着';
      case 'limp':
        return '已卸力';
      case 'starting':
        return '还在启动';
      case 'commissioning':
        return '标定没做完';
      case 'absent':
        return '动不了';
    }
    return null;
  }

  List<Map<String, dynamic>> get todo {
    final t = _st?['todo'];
    if (t is List)
      return t
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();
    return const [];
  }

  String? get imuStatus =>
      (_st?['imu'] is Map) ? (_st!['imu'] as Map)['status']?.toString() : null;
  Map<String, dynamic>? get studioNet =>
      _st?['net'] is Map ? Map<String, dynamic>.from(_st!['net'] as Map) : null;
  Map<String, dynamic>? get pad =>
      _st?['pad'] is Map ? Map<String, dynamic>.from(_st!['pad'] as Map) : null;
  String? get softwareBuild => _st?['build']?.toString() ?? studio.version;

  /// 关节角（弧度，15 个，Studio 顺序）
  List<double>? get joints {
    final j = _st?['joints'] ?? robotState?['joints'];
    if (j is List && j.isNotEmpty) {
      return j
          .map(
            (e) => e is num
                ? e.toDouble()
                : (e is Map && e['pos'] is num
                      ? (e['pos'] as num).toDouble()
                      : double.nan),
          )
          .toList();
    }
    return null;
  }

  // ======================================================================
  // 找鸭子、连蓝牙
  int? _sdk;
  bool permForever = false;
  BleStatus bleStatus = BleStatus.unknown;

  Future<bool> ensureBlePermission() async {
    _sdk ??= (await DeviceInfoPlugin().androidInfo).version.sdkInt;
    permIsLocation = _sdk! < 31;
    permForever = false;
    if (_sdk! >= 31) {
      // Android 12 以上：只要「附近的设备」，不要定位
      final res = await [
        Permission.bluetoothScan,
        Permission.bluetoothConnect,
      ].request();
      permForever = res.values.any((s) => s.isPermanentlyDenied);
      return res.values.every((s) => s.isGranted);
    }
    // 旧系统扫描蓝牙要定位权限
    final st = await Permission.locationWhenInUse.request();
    permForever = st.isPermanentlyDenied;
    return st.isGranted;
  }

  Future<void> startScan() async {
    if (!await ensureBlePermission()) {
      connectError = describe(
        QError(permForever ? 'permission_forever' : 'permission'),
      );
      notifyListeners();
      return;
    }
    if (bleStatus == BleStatus.poweredOff) {
      connectError = describe(QError('ble_off'));
      notifyListeners();
      return;
    }
    if (bleStatus == BleStatus.locationServicesDisabled) {
      connectError = describe(QError('location_off'));
      notifyListeners();
      return;
    }
    await stopScan();
    final before = found; // 每 15 秒重新找一轮：头一个广播只有半截时，沿用上一轮听到的
    found = [];
    connectError = null;
    bleState = bleConnected ? bleState : 'scanning';
    notifyListeners();
    _scanSub = ble
        .scan(requireLocation: _sdk! < 31)
        .listen(
          (d) {
            final i = found.indexWhere((x) => x.id == d.id);
            final f = FoundRobot.heard(d, i < 0 ? before.where((x) => x.id == d.id).firstOrNull : found[i]);
            if (i >= 0) {
              found[i] = f;
            } else {
              found.add(f);
            }
            found.sort((a, b) => b.rssi.compareTo(a.rssi));
            notifyListeners();
          },
          onError: (Object e) {
            connectError = e.toString().contains('ermission')
                ? describe(QError('permission'))
                : describe(QError('no_ble'));
            if (bleState == 'scanning') bleState = 'idle';
            notifyListeners();
          },
        );
    _scanStop = Timer(const Duration(seconds: 15), () {
      if (found.isEmpty) connectError = describe(QError('not_found'));
      stopScan();
      notifyListeners();
    });
  }

  Future<void> stopScan() async {
    _scanStop?.cancel();
    await _scanSub?.cancel();
    _scanSub = null;
    if (bleState == 'scanning') {
      bleState = 'idle';
      notifyListeners();
    }
  }

  bool get scanning => _scanSub != null;

  void _step(String s) {
    connectStep = s;
    notifyListeners();
  }

  // ---------- 换一只
  /// 每次开始连（不管走蓝牙还是 WiFi）加一：后面点的把前面还没连完的顶掉
  int _connectNo = 0;

  /// 离开现在这只：先让它停下，再把三条连接和它报过的东西全清掉。
  /// 全部当场做完，不等网络：等的那一会儿里点的动作，会发给刚离开的那只。
  void _leaveDuck() {
    duckNo++;
    // 手还推着摇杆就换了：让它停下、头回正
    if (_moving) media.notify('robot.move', {'vx': 0.0, 'vy': 0.0, 'vyaw': 0.0});
    if (_headOn) media.notify('robot.head', {'neck_pitch': 0.0, 'head_pitch': 0.0, 'head_yaw': 0.0, 'head_roll': 0.0});
    if (!_padStopped && studio.ready) {
      studioPad({'op': 'stop', 'seq': ++_padSeq}).catchError((Object _) => null);
    }
    lx = ly = rx = ry = 0;
    _drive?.cancel();
    _drive = null;
    _moving = _headOn = false;
    _padOpen = _padLease = _padModeBlocked = _warned = false;
    _padStopped = true;
    _padMode = null;
    _padConn = null;
    stickMode = StickMode.walk;
    readA = readB = '';

    _resetRobotState();
    studio.leave();
    media.leave();
    unawaited(ble.disconnect().catchError((_) {}));
    bleState = 'idle';
    connectStep = '';
    connectError = null;
    _tryEnd?.cancel();
    _tryEnd = null;
    _wasOn = poweredOff = hungUp = false;
    ip = _bleIp = _typedIp = _sureIp = null;
    _wifiUp = false;
    reachable = null;
    mismatchDismissed = false;

    _offWatch?.cancel();
    _offWatch = null;
    poweringOff = false;
    netStatus = health = robotState = aiView = null;
    healthAt = null;
    seated = homed = null;
    apiVersion = null;
    apiFrom = daemonVersion = revision = helloError = null;
    bleRefused.clear();
    busy.clear();
  }

  /// 从现在起「现在这只」就是 [k]：名字马上换过来，原来那只断干净。连没连上是后面的事。
  void _become(KnownRobot k) {
    poweredOff = hungUp = false;
    connectError = null;
    if (current?.id != k.id) {
      _backOn = linked || studioReady;
      _leaveDuck();
      _new = known.any((e) => e.id == k.id) ? null : k;
    }
    currentId = k.id;
    if (_new == null) _prefs.setString('current', k.id);
    notifyListeners();
  }

  /// 离开连接页时把上面那句没连上的原因收掉：那可能说的是另一只
  void clearError() {
    if (connectError == null) return;
    connectError = null;
    notifyListeners();
  }

  /// 连成了：第一次连的这时才记住
  void _keep() {
    final n = _new;
    if (n != null) known.insert(0, n);
    _new = null;
    final k = current;
    if (k == null) return;
    currentId = k.id;
    _prefs.setString('current', k.id);
    _saveKnown();
  }

  /// 第一次连的那只没连成：不留下，名字回到原来那只（写「没连上」，不偷偷去连）
  void _dropNew() {
    if (_new == null) return;
    final why = connectError;
    _leaveDuck();
    _new = null;
    currentId = _prefs.getString('current');
    connectError = why;
    _wasOn = _backOn; // 原来那只是因为去连别的才断的：写「断开了」，不叫人去开电源
  }
  bool _backOn = false; // 去连新的之前，原来那只连着没有

  /// 按 IP 连着的这只，就是记着的 [k]：并成一只，连接不断。
  void sameAs(KnownRobot k) {
    final me = current;
    if (me == null || !me.ipOnly || me.id == k.id) return;
    k.ip = ip ?? me.ip;
    k.ssid = me.ssid ?? k.ssid;
    k.host = me.host ?? k.host;
    _moveKept(me.id, k.id);
    known.remove(me);
    if (!known.contains(k)) known.insert(0, k);
    _new = null;
    currentId = k.id;
    _prefs.setString('current', k.id);
    _saveKnown();
    notifyListeners();
  }

  /// 两条记录并成一只了：别处按 id 记着的也跟过去（零位没保存）
  void Function(String from, String to)? onSame;

  void _moveKept(String from, String to) {
    onSame?.call(from, to);
    final v = _prefs.getInt('camRotate.$from');
    if (v == null) return;
    if (_prefs.getInt('camRotate.$to') == null) _prefs.setInt('camRotate.$to', v);
    _prefs.remove('camRotate.$from');
  }

  /// Studio 报了自己是谁：和名字对不对得上。
  /// 对不上 = 这个地址现在是另一只的（路由器给它们换了地址），不能屏幕上写着甲、动作发给乙。
  void _checkWho() {
    final h = studio.duckLabel, k = current, v = ip;
    if (h == null || k == null || v == null || studio.ip != v) return;
    if (k.host == h) {
      _sureIp = v;
      return;
    }
    final others = known.where((e) => e.id != k.id);
    final other = others.where((e) => e.host == h).firstOrNull;
    // 还不知道它叫什么：别的几只都有名字、都不是，那就是它
    final must = k.host == null && (k.ipOnly || others.every((e) => e.host != null || e.ipOnly));
    if (_bleIp == v || (other == null && must)) {
      _named(k, h);
      _sureIp = v;
      return;
    }
    if (k.ipOnly && k.host == null && other != null) {
      // 按 IP 连的这个地址上，是早就记着的那只
      k.host = h;
      sameAs(other);
      return;
    }
    _notHere(k, v, (other ?? _ipDuck(v))..host = h);
  }

  /// [k] 的主机名是 [h]。以前只按地址连过它、单独记了一条的，并到它身上；别的鸭子记着同一个名字，那是记错了
  void _named(KnownRobot k, String h) {
    k.host = h;
    for (final o in [...known]) {
      if (o.id == k.id || o.host != h) continue;
      if (o.ipOnly) {
        _moveKept(o.id, k.id);
        known.remove(o);
      } else {
        o.host = null;
      }
    }
    _saveKnown();
  }

  /// 记着的是 [k]，地址 [v] 上却是另一只 [other]：断开，不能写着甲的名字去指挥乙
  void _notHere(KnownRobot k, String v, KnownRobot other) {
    final sure = k.host != null; // 没记过它叫什么的，只是分不清，地址先留着
    if (k.ip == v && !k.ipOnly && (sure || known.contains(other))) k.ip = null;
    if (_typedIp == v) {
      // 用户就是要连这个地址：名字跟着换成地址上的那只
      _become(other);
      _setIp(v);
      _keep();
      return;
    }
    if (known.contains(other)) other.ip = v;
    _saveKnown();
    media.leave();
    studio.leave();
    ip = null;
    reachable = null;
    _resetRobotState();
    connectError = bleConnected
        ? null
        : k.ipOnly
        ? '这个地址现在是另一只的，要重新加一次'
        : sure
        ? '它的地址变了，靠近它再试一次'
        : '分不清是不是它，靠近它再试一次';
  }

  /// 它要登录，就不会报名字：拿记着的主机名一个个问（对得上回 200，对不上回 421，不用登录）
  String? _asked;
  Future<void> _askWho() async {
    final at = ip, no = duckNo, k = current;
    if (k == null || at == null || studio.status != 'login' || studio.ip != at || studio.duckLabel != null || _bleIp == at) return;
    if (_asked == '$no $at') return;
    _asked = '$no $at';
    for (final h in [k.host, for (final e in known) if (e.id != k.id) e.host].nonNulls.toList()) {
      bool? yes;
      for (var i = 0; yes == null && i < 3; i++) {
        if (i > 0) await Future<void>.delayed(const Duration(milliseconds: 400));
        yes = await studio.isHost(h, at);
        if (no != duckNo || ip != at) return;
      }
      if (yes == null) {
        _asked = null; // 一直没回话：下次再问，不能当成「不是它」
        return;
      }
      if (!yes) continue;
      studio.duckLabel = h; // 认出来了：和登录以后它自己报名字走一样的路
      _checkWho();
      notifyListeners();
      return;
    }
    if (k.host == null) {
      // 没记过它叫什么：别的几只都问过、都不是，那就是它；还有没名字的就分不清，等登录
      if (known.every((e) => e.id == k.id || e.host != null || e.ipOnly)) _sureIp = at;
      notifyListeners();
      return;
    }
    _notHere(k, at, _ipDuck(at)); // 哪只都不是：没加过的鸭子占了这个地址
    notifyListeners();
  }

  /// 它开着自己的热点。每只的热点都是同一个地址，手机连着的可能是另一只的热点：先问是不是它，是才连
  int? _askingHotspot;
  Future<void> _askHotspot() async {
    final no = duckNo, k = current, h = k?.host;
    if (k == null || h == null || _askingHotspot == no) return;
    _askingHotspot = no;
    var it = await studio.isHost(h, hotspotIp);
    if (it == null) {
      // 没问到：它身上没有 Studio，或者就这一下没回话。手机连着谁的热点看得到就按那个；
      // 看不到时，确认过是它的不动，没确认过的只有一只才连（有好几只就分不清）
      await readPhoneNet();
      final wifi = phoneSsid?.toLowerCase();
      if (wifi != null) {
        it = wifi == '${netStatus?['ssid']}'.toLowerCase();
      } else if (_bleIp != hotspotIp) {
        it = known.every((e) => e.id == k.id) && await probe(hotspotIp);
      }
    }
    if (_askingHotspot == no) _askingHotspot = null;
    if (no != duckNo || !_onOwnHotspot) return;
    if (it == true) {
      _ownIp(hotspotIp);
    } else if (it == false && ip == hotspotIp) {
      media.leave();
      studio.leave();
      ip = null;
      reachable = null;
    }
    notifyListeners();
  }

  /// 只知道地址的一只新鸭子。同一个地址以前记过别的（比如热点地址，每只都一样）就换个编号
  KnownRobot _ipDuck(String v) {
    var id = 'ip:$v';
    for (var i = 2; known.any((e) => e.id == id); i++) {
      id = 'ip:$v#$i';
    }
    return KnownRobot(id, 'microduck', v);
  }

  /// 用户自己输的（或者热点那边找到的）地址
  String? _typedIp;

  /// 连一只 microduck：蓝牙 → 配对读 → hello（可选）→ PIN → 读地址；然后自动连画面和 Studio。
  /// 新驱动（control.62 的 btd）把 hello 转给 updaterd，复刻版卡上没有它，hello 会被回
  /// 「Updater is not answering」。PIN 认证和配网都不需要 hello，所以 hello 不通就跳过。
  /// 中途又去连别的（或者又点了一次）抛 QError('superseded')，不用提示。
  Future<void> connect(String id, String name, {bool silent = false}) => _connect(id, name, ++_connectNo, silent);

  Future<void> _connect(String id, String name, int no, bool silent) async {
    void alive() {
      if (no != _connectNo) throw QError('superseded');
    }

    await stopScan();
    if (!await ensureBlePermission())
      throw QError(permForever ? 'permission_forever' : 'permission');
    if (bleStatus == BleStatus.poweredOff) throw QError('ble_off');
    alive();
    _become(known.where((e) => e.id == id).firstOrNull ?? KnownRobot(id, name, null));
    bleState = 'connecting';
    // 新的一次连接：玩法开没开要重新读
    gameOn = null;
    _linkEpoch++;
    notifyListeners();
    try {
      await ble.connect(
        id,
        step: (v) {
          if (no == _connectNo) _step(v);
        },
      );
      alive();
      _step('打招呼');
      dynamic hello;
      helloError = null;
      try {
        hello = await _hello();
      } on QError catch (e) {
        alive();
        // 蓝牙本身断了、或要用设置码（安全模式）：没法往下走
        if (e.code == 'gatt' ||
            e.code == 'not_connected' ||
            e.code == 'bond' ||
            e.code == 'secure') {
          rethrow;
        }
        hello = null;
        helloError = e.detail ?? e.code;
      }
      alive();
      final helloApi = hello is Map && hello['api_version'] is num
          ? (hello['api_version'] as num).toInt()
          : null;
      apiVersion = helloApi ?? ble.gattApi;
      apiFrom = helloApi != null
          ? 'hello'
          : (ble.gattApi != null ? 'gatt' : null);
      daemonVersion = hello is Map ? hello['daemon_version']?.toString() : null;
      revision = hello is Map ? hello['revision']?.toString() : null;
      bleRefused.clear();
      _step('认证');
      final pin = await _authenticate(alive, silent);
      alive();
      bleState = 'connected';
      _keep();
      if (pin != null) current?.pin = pin;
      _saveKnown();
      // 认证、标成已连上以后再问它有哪些动作：新驱动认证前什么都不收（needs authentication first），
      // 标成已连上之前发的话也不会走蓝牙
      _loadSkills();
      _step('读地址');
      await refreshNet();
      alive();
      connectStep = '';
      notifyListeners();
      _pollHealth();
    } catch (e) {
      // 又去连别的了：蓝牙现在归那一次管，这里什么都别动
      if (no != _connectNo) throw QError('superseded');
      await ble.disconnect();
      if (no != _connectNo) throw QError('superseded');
      bleState = 'idle';
      connectStep = '';
      connectError = isMoot(e) || controlOpen || studioReady || studio.status == 'login' ? null : describe(e);
      _dropNew();
      notifyListeners();
      rethrow;
    }
  }

  /// hello：照 DuckBuddy 只发 api_version（不带 client，老 btd 不认识多余字段）。
  /// 它说版本不对时，按它要的版本再发一次；别的错误（比如新驱动的「Updater is not
  /// answering」）直接抛出，由 connect 跳过 hello。
  /// 一直没回话（超时）是官方安全模式的样子：明文 JSON 它不回，要用设置码，这一版不支持。
  Future<dynamic> _hello() async {
    var v = 31;
    for (var i = 0; i < 2; i++) {
      try {
        return await _bleCall('hello', {
          'api_version': v,
        }, const Duration(seconds: 6));
      } on QError catch (e) {
        if (e.code == 'timeout') throw QError('secure');
        final want = expectedApiVersion(e);
        if (want != null && want != v) {
          v = want;
          continue;
        }
        rethrow;
      }
    }
    throw QError('old');
  }

  /// 先试记着的这只的 PIN，再试出厂的 000000，都不对才问用户。返回对的那个
  Future<String?> _authenticate(void Function() alive, bool silent) async {
    final mine = current?.pin;
    final tries = <String>[?mine, if (mine != '000000') '000000'];
    for (var n = 0; n < 3; n++) {
      var p = tries.isNotEmpty ? tries.removeAt(0) : null;
      if (p == null) {
        if (silent) throw QError('pin');
        p = await askPin?.call(3 - n);
        alive();
        if (p == null) throw QError('cancel');
        if (!RegExp(r'^\d{6}$').hasMatch(p)) throw QError('pin');
      }
      try {
        final r = await _bleCall('system.authenticate', {'pin': p});
        alive();
        if (r is Map && r['authenticated'] == false) continue;
        return p;
      } on QError catch (e) {
        alive();
        if (e.code == 'timeout' || e.code == 'not_connected') rethrow;
        // 它那边核对不了 PIN（configd 没回话）：不是 PIN 错，别再试、也别说成「被锁住」
        final d = e.detail ?? '';
        if (d.contains('not answering') || d.contains('cannot check the PIN')) rethrow;
      }
    }
    throw QError('pin_locked');
  }

  /// 重新连现在这只（遥控页的「重新连接」）。一只都没有就返回 false，让界面去加一只。
  Future<bool> reconnect() async {
    final k = current;
    if (k == null) return false;
    await use(k);
    return true;
  }

  /// 连记着的一只（换一只、重新连接都走这里）：蓝牙和 WiFi 一起试，先通的先用，另一条在后面接着连。
  /// 没连上时原因写在 [connectError]（遥控页的黑条会显示），这里不再弹。
  Future<bool> use(KnownRobot k) async {
    final change = current?.id != k.id;
    QError? noBle; // 手机这边蓝牙用不了
    if (!k.ipOnly) {
      if (!await ensureBlePermission()) {
        noBle = QError(permForever ? 'permission_forever' : 'permission');
      } else if (bleStatus == BleStatus.poweredOff) {
        noBle = QError('ble_off');
      }
    }
    final at = k.addr;
    if (noBle != null && at == null) {
      // 两条路都没有：原来那只先别断
      if (change) {
        toast(describe(noBle), bad: true);
      } else {
        connectError = describe(noBle);
        notifyListeners();
      }
      return false;
    }
    final no = ++_connectNo;
    _usingNo = no;
    _become(k);
    QError? why = noBle;
    final ways = <Future<bool>>[
      if (!k.ipOnly && noBle == null)
        _connect(k.id, k.name, no, false).then((_) => true).catchError((Object e) {
          why = e is QError ? e : QError('gatt');
          return false;
        }),
      if (at != null) _viaIp(at, no),
    ];
    final first = Completer<bool>();
    var left = ways.length;
    for (final w in ways) {
      unawaited(
        w.then((ok) {
          left--;
          if (!first.isCompleted && (ok || left == 0)) first.complete(ok);
        }),
      );
    }
    final ok = await first.future;
    if (no != _connectNo) return false; // 又去连别的了
    _usingNo = null;
    connectError = ok || isMoot(why) ? null : connectError ?? describe(why ?? QError('wifi'));
    notifyListeners();
    if (ok && change) toast('连上了 ${current?.label ?? k.label}');
    return ok;
  }

  /// 按 IP 连，等多久没回话就算没连上（测试里改短）
  /// 多久看一次网络（测试里改短）
  static Duration netEvery = const Duration(seconds: 10);
  static Duration wifiPatience = const Duration(seconds: 15);

  /// 按记着的地址开画面和 Studio，等到有一个回话（最多 [wifiPatience]）
  Future<bool> _viaIp(String v, int no) async {
    if (ip == v && media.ip == v) {
      // 本来就在后台隔几秒试一次：现在马上再试
      _tryFor();
      if (!media.want && !studio.ready && studio.status != 'login') {
        unawaited(media.open(v)); // 自己关了画面、又没有别的路：不开画面就连不回来
      } else {
        media.wake();
      }
      unawaited(studio.wake());
    }
    _setIp(v, save: false);
    final t0 = DateTime.now();
    var n = 0;
    while (no == _connectNo && ip == v && DateTime.now().difference(t0) < wifiPatience) {
      if (controlOpen || studio.status == 'ready' || studio.status == 'login') {
        reachable = true;
        return true;
      }
      // Studio 的 /api/session 回话了（200 或 401 都算它在）
      if (n++ % 5 == 2) {
        try {
          await studio.session();
          if (no != _connectNo || ip != v) return false;
          reachable = true;
          return true;
        } catch (_) {}
      }
      await Future<void>.delayed(const Duration(milliseconds: 300));
    }
    return false;
  }

  /// 用户自己点了「断开连接」：界面不叫人去开电源。再连上、换一只就清掉
  bool hungUp = false;

  /// 断开现在这只：先让它停下，三条路都断。还记着它，后台不会自己连回去，点「连接」才连
  void hangUp() {
    _connectNo++;
    _usingNo = null;
    if (_new != null) _keep(); // 第一次连、刚连上就断开的，也记住
    _leaveDuck();
    hungUp = true;
    notifyListeners();
  }

  /// 读鸭子的网络状态和 IP（蓝牙 net.status）。
  Future<void> refreshNet() async {
    final no = duckNo;
    try {
      final r = await _bleCall('net.status', {});
      if (no != duckNo) return;
      if (r is Map) {
        netStatus = Map<String, dynamic>.from(r);
        final k = current;
        if (k != null && robotOnWifi && r['ssid'] != null) {
          k.ssid = r['ssid'].toString();
          _saveKnown();
        }
        final v = r['ip4']?.toString();
        if (_onOwnHotspot) {
          // 热点名和主机名后 4 位一样（Microduck-98d6 = duck-98d6）
          final t = RegExp(r'-([0-9a-fA-F]{4})$').firstMatch('${r['ssid']}')?.group(1);
          if (k != null && t != null) _named(k, 'duck-${t.toLowerCase()}');
          unawaited(_askHotspot()); // 手机不在它的热点上时要等几秒，不拖住别的
        } else if (v != null && v.isNotEmpty && v != '0.0.0.0') {
          _ownIp(v.split('/').first);
        } else if (r['state'] == 'disconnected' && k != null && ip != null && _sureIp != ip) {
          // 它没连 WiFi，这个地址上的就不是它
          k.ip = _bleIp = _typedIp = null;
          media.leave();
          studio.leave();
          ip = null;
          reachable = null;
          _saveKnown();
        }
      }
    } catch (_) {}
    if (no == duckNo) notifyListeners();
  }

  /// 它自己在蓝牙上说的地址，一定是它的：别的鸭子记着同一个的，那是以前的，清掉；
  /// 以前只按 IP 连过它、单独记了一条的，并到这一只上。
  void _ownIp(String v) {
    _bleIp = _sureIp = v;
    final k = current;
    if (k != null) {
      for (final o in [...known]) {
        if (o.id == k.id || o.ip != v) continue;
        if (!o.ipOnly) {
          o.ip = null;
        } else if (o.host == null || k.host == null || o.host == k.host) {
          _moveKept(o.id, k.id);
          known.remove(o);
        } // 两边叫什么都知道、又不一样：不是同一只，那一行留着
      }
    }
    _setIp(v);
    _checkWho();
  }

  /// [show]：头几秒界面写「正在连…」；后台自己重试的不写
  void _setIp(String v, {bool save = true, bool show = true}) {
    final k = current;
    if (save && k != null && k.ip != v) {
      k.ip = v;
      _saveKnown();
    }
    if (v == ip && media.ip == v) return;
    if (v != ip) {
      // 换了地址：画面通道重连后会重新报情绪；玩法开关重新读
      robotEmotions = null;
      gameOn = null;
      laserSupported = null;
      _linkEpoch++;
      reachable = null;
    }
    ip = v;
    if (show) _tryFor();
    studio.leave();
    studio.ip = v;
    studio.cookie = _prefs.getString('studio.cookie.$v');
    if (studio.cookie == '') studio.cookie = null;
    // WebSocket 连不上时再用 HTTP 问一次：401 = 它在、要登录
    studio.open(force: true).then((_) {
      if (ip != v) return;
      if (studio.status != 'ready') studio.session().catchError((_) => false);
      studio.probeFeatures();
    });
    media.open(v);
    notifyListeners();
  }

  /// 不用蓝牙，直接按 IP 连（画面通道 + Studio）。连上了才记住；没连上抛 QError('wifi')。
  /// 这个地址是哪一只：[host]（duck-98d6）认得出就是它；不然看谁记着这个地址；都不是就当新的一只，
  /// 等它的 Studio 报了名字再对一遍（[_checkWho]）。
  Future<void> connectWifi(String raw, {String? host}) async {
    final v = raw
        .trim()
        .replaceFirst(RegExp(r'^https?://'), '')
        .replaceFirst(RegExp(r'[:/].*$'), '');
    if (!RegExp(r'^\d{1,3}(\.\d{1,3}){3}$').hasMatch(v))
      throw QError('wifi', 'IP 要像 192.168.1.23 这样');
    final no = ++_connectNo;
    _usingNo = no;
    await stopScan();
    if (no != _connectNo) throw QError('superseded');
    final now = current;
    final k =
        known.where((e) => host != null && e.host == host).firstOrNull ??
        (now?.ip == v && (host == null || (v != hotspotIp && now?.host == null)) ? now : null) ??
        known.where((e) => e.ip == v && (host == null || (v != hotspotIp && e.host == null))).firstOrNull ??
        (_ipDuck(v)..host = host);
    final was = k.ip;
    _become(k);
    _typedIp = v;
    if (bleState == 'connecting') {
      // 正在用蓝牙连它：被这一次顶掉了，收干净
      unawaited(ble.disconnect().catchError((_) {}));
      bleState = 'idle';
      connectStep = '';
    }
    final ok = await _viaIp(v, no);
    if (no != _connectNo) throw QError('superseded');
    _usingNo = null;
    if (ok) {
      current?.ip = v;
      _keep();
      notifyListeners();
      return;
    }
    // 没连上：别一直试一个不对的地址；记着的那只回到它原来的地址，后台接着试
    media.leave();
    studio.leave();
    ip = null;
    _typedIp = null;
    if (_new != null) {
      _dropNew();
    } else if (was != null) {
      _setIp(was, save: false, show: false);
    }
    notifyListeners();
    throw QError('wifi');
  }

  // ======================================================================
  // 手机的网络、从手机能不能连到 microduck
  bool? phoneOnWifi;
  bool phoneOnMobile = false;
  String? phoneSsid;
  bool? reachable; // null = 还没测
  bool mismatchDismissed = false;
  void dismissMismatch() {
    mismatchDismissed = true;
    notifyListeners();
  }

  /// 它自己开热点时的地址
  static const hotspotIp = '10.42.0.1';

  /// 它开着自己的热点：蓝牙上也报「连着」，名字是 Microduck-xxxx、地址是 10.42.0.1
  bool get _onOwnHotspot => '${netStatus?['ip4']}'.split('/').first == hotspotIp;
  bool get robotOnWifi => netStatus?['state'] == 'connected' && !_onOwnHotspot;

  /// 手机正连着它自己的热点
  bool get viaHotspot => _onOwnHotspot && ip == hotspotIp && (controlOpen || studioReady || studio.status == 'login');
  String? get robotSsid => (netStatus?['ssid'] ?? current?.ssid)?.toString();

  /// 蓝牙连着、它连着 WiFi，但手机连不到它（不在同一个网络 / 路由器隔离设备 / 手机在用流量）
  bool get netMismatch =>
      bleConnected &&
      robotOnWifi &&
      ip != null &&
      reachable == false &&
      !media.controlOpen &&
      !studio.ready &&
      studio.status != 'login';

  Future<void> readPhoneNet() async {
    try {
      final c = await Connectivity().checkConnectivity();
      phoneOnWifi = c.contains(ConnectivityResult.wifi);
      phoneOnMobile = c.contains(ConnectivityResult.mobile);
    } catch (_) {}
    phoneSsid = null;
    if (phoneOnWifi == true) {
      try {
        if (await Permission.locationWhenInUse.isGranted) {
          var n = await NetworkInfo().getWifiName();
          n = n?.replaceAll('"', '');
          if (n != null && n.isNotEmpty && n != '<unknown ssid>') phoneSsid = n;
        }
      } catch (_) {}
    }
  }

  /// 让界面显示手机连的 WiFi 名（安卓要定位权限才给）
  Future<void> askPhoneSsid() async {
    final st = await Permission.locationWhenInUse.request();
    await readPhoneNet();
    if (phoneOnWifi == true && phoneSsid == null) {
      toast(st.isGranted ? '打开手机的「位置信息」，才看得到 WiFi 名' : '去手机设置里允许 fanduck 用「位置信息」', bad: true);
    }
    notifyListeners();
  }

  /// 从手机能连到这个地址吗（Studio 8000 或画面 8443 有一个通就算）
  static Future<bool> probe(
    String addr, {
    Duration t = const Duration(seconds: 2),
  }) async {
    for (final port in [8000, 8443]) {
      try {
        final s = await Socket.connect(addr, port, timeout: t);
        s.destroy();
        return true;
      } catch (_) {}
    }
    return false;
  }

  Future<void> checkReach() async {
    final a = ip;
    if (a == null) {
      reachable = null;
    } else if (media.controlOpen || studio.ready || studio.status == 'login') {
      reachable = true;
    } else {
      final ok = await probe(a);
      if (a != ip) return; // 测的时候换了一只
      reachable = ok;
    }
    await readPhoneNet();
    notifyListeners();
  }

  /// 每 10 秒：连不上时再测一次；每 30 秒用蓝牙刷新它的网络（路由器给它换了 IP 也能跟上）
  Future<void> _netCheck() async {
    _netTicks++;
    unawaited(_askWho()); // 上次没问到的，再问一次
    if (media.controlOpen && !sureItsIt && !bleConnected && connectError == null) {
      connectError = '分不清是不是它，靠近它再试一次';
      notifyListeners();
    }
    if (bleConnected && _netTicks % 3 == 0) await refreshNet();
    if (ip != null && !media.controlOpen && !studio.ready) await checkReach();
    // 追激光、踢球这些也可能在手柄、电脑上开关：跟着它走
    if (linked && gameOn != null && busy.isEmpty) unawaited(readGames());
  }

  /// 打开 App 时（最多 6 秒）决定去哪：home / wifi（去配网）/ pair（从没连过，去蓝牙连接）
  Future<String> launch() async {
    final k = current;
    await readPhoneNet();
    if (k == null) return 'pair';
    var bleOk = false, wifiOk = false;
    Object? why;
    final at = k.ip;
    final jobs = <Future<void>>[
      if (!k.ipOnly)
        connect(
          k.id,
          k.name,
          silent: true,
        ).then((_) => bleOk = true).catchError((Object e) {
          why = e;
          return bleOk = false;
        }),
      if (at != null)
        probe(at, t: const Duration(seconds: 3)).then((v) {
          if (current?.id != k.id || k.ip != at) return;
          wifiOk = v;
          if (v) {
            reachable = true;
            _setIp(at, save: false);
          }
        }),
    ];
    final all = Future.wait(jobs);
    final t0 = DateTime.now();
    // 有一条路通了就进去：WiFi 通了，蓝牙在后台接着连，不用干等
    while (DateTime.now().difference(t0).inMilliseconds < 6000) {
      if (wifiOk || studio.ready) break;
      if (bleOk && (netStatus != null)) break;
      if (await Future.any([
        all.then((_) => true),
        Future<bool>.delayed(const Duration(milliseconds: 250), () => false),
      ]))
        break;
    }
    if (bleOk || bleConnected) {
      if (netStatus == null) return 'home'; // 还没问到它的网络：先进去，别叫人去配 WiFi
      if (!robotOnWifi && !wifiOk && !studio.ready) return 'wifi';
      if (ip != null && reachable != true)
        reachable = await probe(ip!, t: const Duration(seconds: 2));
      return 'home'; // 不同网络时首页上有提醒卡片
    }
    // 蓝牙在后台接着连。都没找到也进首页：上面写着没连上，有「连接」按钮。
    // 蓝牙没开、没给权限是还没开始连就退出来的，原因在这里记
    if (!wifiOk && !anyLink && why != null && !isMoot(why)) connectError ??= describe(why);
    return 'home';
  }

  bool get bleConnecting => bleState == 'connecting';

  // ======================================================================
  // 发指令：robot.* 先走 WiFi 视频的 control 通道，没开时才走蓝牙；system.* / net.* 先走蓝牙。
  // 蓝牙说「xxx is not available over Bluetooth」（老固件很多 robot.* 不放行）时记下来，
  // 这次连接里再点就直接走 WiFi 或直接提示，不再试蓝牙。
  final Set<String> bleRefused = {};
  String? daemonVersion, revision;

  /// 接口版本是从哪读到的：'hello'（hello 回复）、'gatt'（连接时读到的特征字节）、null
  String? apiFrom;

  /// hello 没回时它说了什么（只在「关于」里给排查用）
  String? helloError;

  static bool _bleNotAvailable(Object e) =>
      e is QError &&
      e.code == 'refused' &&
      (e.detail ?? '').toLowerCase().contains('not available');

  // ---------- 指令记录：最近 50 条
  final List<CmdLog> cmdLog = [];
  String _via = '';
  String lastVia = '';

  static const _secretKeys = {'psk', 'pin', 'password', 'api_key', 'confirm', 'old_password', 'new_password', 'secret', 'token'};

  /// 密码这类不进记录（嵌在里面一层的也遮住，比如 AI 连接里的 api_key）
  static dynamic _mask(dynamic v) {
    if (v is Map) {
      return {
        for (final e in v.entries)
          e.key.toString(): _secretKeys.contains(e.key) && (e.value is String || e.value is num) ? '***' : _mask(e.value),
      };
    }
    if (v is List) return v.map(_mask).toList();
    return v;
  }

  void logCmd(String method, Map<String, dynamic>? params, String via, String result, int ms) {
    final p = Map<String, dynamic>.from(_mask(params ?? const <String, dynamic>{}) as Map);
    var txt = '';
    if (p.isNotEmpty) {
      try {
        txt = jsonEncode(p);
      } catch (_) {
        txt = p.toString();
      }
      if (txt.length > 300) txt = '${txt.substring(0, 300)}…';
    }
    cmdLog.insert(0, CmdLog(DateTime.now(), current?.tail ?? current?.addr ?? ip ?? '—', method, txt, via, result, ms));
    if (cmdLog.length > 50) cmdLog.removeLast();
  }

  static String _short(dynamic r) {
    String txt;
    try {
      txt = r == null ? 'ok' : jsonEncode(r);
    } catch (_) {
      txt = r.toString();
    }
    return txt.length > 160 ? '${txt.substring(0, 160)}…' : txt;
  }

  static String _fail(Object e) => '失败：${e is QError ? '${e.code} ${e.detail ?? ''}' : e}';

  Future<dynamic> _bleCall(String method, [Map<String, dynamic>? params, Duration timeout = const Duration(seconds: 8)]) async {
    final t0 = DateTime.now();
    try {
      final r = await ble.call(method, params, timeout);
      var txt = r == null ? 'ok' : jsonEncode(r);
      if (txt.length > 160) txt = '${txt.substring(0, 160)}…';
      logCmd(method, params, '蓝牙', txt, DateTime.now().difference(t0).inMilliseconds);
      return r;
    } catch (e) {
      logCmd(method, params, '蓝牙', '失败：${e is QError ? '${e.code} ${e.detail ?? ''}' : e}', DateTime.now().difference(t0).inMilliseconds);
      rethrow;
    }
  }

  /// [say]：要等 WiFi 时说一声「正在连它，稍等…」。用户点的才说，后台自己读的（电量、玩法）不说。
  /// [wait]：WiFi 控制通道还没开时最多等多久。
  Future<dynamic> request(
    String method, [
    Map<String, dynamic>? params,
    Duration timeout = const Duration(seconds: 8),
    bool say = true,
    Duration wait = const Duration(seconds: 8),
  ]) async {
    final t0 = DateTime.now();
    _via = '';
    try {
      final r = await _route(method, params, timeout, say, wait);
      var txt = r == null ? 'ok' : jsonEncode(r);
      if (txt.length > 160) txt = '${txt.substring(0, 160)}…';
      logCmd(method, params, _via, txt, DateTime.now().difference(t0).inMilliseconds);
      lastVia = _via;
      return r;
    } catch (e) {
      logCmd(method, params, _via.isEmpty ? '—' : _via, '失败：${e is QError ? '${e.code} ${e.detail ?? ''}' : e}', DateTime.now().difference(t0).inMilliseconds);
      rethrow;
    }
  }

  Future<dynamic> _route(
    String method,
    Map<String, dynamic>? params,
    Duration timeout,
    bool say,
    Duration wait,
  ) async {
    final no = duckNo;
    final robotSide =
        method.startsWith('robot.') || method.startsWith('media.');
    // 姿势类（回 HOME、上力、停下、坐下 / 站起）：登录了 Studio 就交给它的网页手柄，
    // 它会看姿势选 robot.init / sit_toggle 并回读确认（真机排查二：这台 robotd 要先 init 才能 enable）
    if (robotSide && studio.ready && _isPosture(method, params)) {
      final pad = _padFor(method, params);
      if (pad != null) {
        _via = 'Studio';
        return studioPad(pad);
      }
    }
    // 录制 / 回放 / 灵动的会话开着时，能走 Studio 的指令都走 Studio：
    // 只有经过 pad.op 的指令才录得进去，手动指令也要经过它才能把回放 / 灵动接过去（lib/robot/motion.dart）
    final viaMotion = studio.ready &&
        motionWantsStudio(this) &&
        _padFor(method, params) != null &&
        (method != 'robot.sound' || _padHasSound(params?['tag']));
    if (robotSide && controlOpen && !viaMotion) {
      _via = 'WiFi';
      return media.request(method, params, timeout);
    }
    // 第二条路：Studio 的网页手柄（pad.op）。这台没有视频通道时，动作都靠它
    final pad = robotSide ? _padFor(method, params) : null;
    if (pad != null) {
      if (studio.ready) {
        _via = 'Studio';
        return studioPad(pad);
      }
      // 要登录才能用 Studio；蓝牙不收的就直接请用户登录
      if (studio.status == 'login' && (!bleConnected || bleRefused.contains(method))) {
        _via = 'Studio（没登录）';
        throw QError('login');
      }
    }
    if (!robotSide && bleConnected) {
      _via = '蓝牙';
      return ble.call(method, params, timeout);
    }
    if (!robotSide && controlOpen) {
      _via = 'WiFi';
      return media.request(method, params, timeout);
    }
    if (bleConnected) {
      if (!bleRefused.contains(method)) {
        try {
          _via = '蓝牙';
          return await ble.call(method, params, timeout);
        } catch (e) {
          if (no != duckNo) throw QError('superseded');
          if (!_bleNotAvailable(e)) rethrow;
          bleRefused.add(method);
          _via = '蓝牙（不收）';
        }
      }
      // 蓝牙不收：WiFi 通道正在连（刚配好网、刚读到 IP）就等它最多 8 秒
      if (await _waitControl(no, say, wait)) {
        _via = '$_via → WiFi';
        return media.request(method, params, timeout);
      }
      throw _noWay('wifi_only', method);
    }
    if (robotSide && ip != null) {
      if (await _waitControl(no, say, wait)) {
        _via = 'WiFi';
        return media.request(method, params, timeout);
      }
      _via = 'WiFi（没通）';
      throw _noWay('no_wifi_link', method);
    }
    throw QError('not_connected');
  }

  /// 发不出去的原因：手机连得到它、只是画面没出来时，别说成「不在同一个 WiFi」
  QError _noWay(String code, String method) {
    if (studio.status == 'login') return QError('login');
    if (media.state == 'noservice') return QError('no_camera', method);
    if (studio.ready) return QError('no_picture', method);
    return QError(code, method);
  }

  // ---------- Studio 网页手柄（pad.op）：照机器人上 Studio 2026.11.4 的 pad.py / pad_drive.py
  int _padSeq = 0;
  bool _padOpen = false, _padLease = false;
  String? _padConn; // 哪一条 Studio 连接上开过 drive（连接换了要重开）

  /// robot.* 指令换成 Studio pad.op；没有对应的返回 null
  Map<String, dynamic>? _padFor(String method, Map<String, dynamic>? p) {
    switch (method) {
      case 'robot.do':
        final skill = p?['skill']?.toString();
        if (skill == 'sit_toggle') return {'op': isDown ? 'stand' : 'sit'};
        return {'op': 'skill', 'name': skill};
      case 'robot.sound':
        // Studio 网页手柄只认它列出来的几种叫声（比如没有「呜哇」wheee），别的会被它用英文拒掉：
        // 这些不走 Studio，改走视频通道或蓝牙（新驱动的蓝牙收叫声），都不通时提示要等 WiFi 通道
        return _padHasSound(p?['tag']) ? {'op': 'sound', 'tag': p?['tag']} : null;
      case 'robot.enable':
        return p?['on'] == false ? {'op': 'walk_stop'} : {'op': 'walk'};
      case 'robot.init':
        return {'op': 'stand'};
      case 'robot.stop':
        return {'op': 'walk_stop'};
    }
    return null;
  }

  /// 摇杆走 Studio：没有视频控制通道时；或者这台手机开着录制 / 回放 / 灵动的会话时（摇杆要经过 Studio 才录得进去）
  bool get padRoute => studio.ready && (!controlOpen || motionWantsStudio(this));

  /// 姿势类按钮登录了 Studio 就走 Studio（不管视频通道通没通）
  bool get posePad => studio.ready;

  static bool _isPosture(String method, Map<String, dynamic>? p) =>
      method == 'robot.init' || method == 'robot.enable' || method == 'robot.stop' ||
      (method == 'robot.do' && p?['skill'] == 'sit_toggle');

  /// Studio 网页手柄的一条 pad.op。回执里带 dropped（没做，附原因）时抛 QError('refused', 原因)。
  /// log:true 时记进指令记录（一秒发很多次的摇杆、心跳不要记）。
  Future<dynamic> studioPad(Map<String, dynamic> args, {Duration timeout = const Duration(seconds: 15), bool log = false}) async {
    // App 在后台时不续手柄页的 watch（页面的定时器还在跑，回到前台自动接着续）
    if (args['op'] == 'watch' && !studio.visible) return null;
    if (!log) {
      final r = await studio.cmd('pad.op', args, timeout);
      if (r is Map && r['dropped'] != null) throw QError('refused', r['dropped'].toString());
      return r;
    }
    final t0 = DateTime.now();
    final shown = Map<String, dynamic>.from(args)..remove('op')..remove('seq');
    final name = 'pad.op ${args['op']}';
    try {
      final r = await studio.cmd('pad.op', args, timeout);
      if (r is Map && r['dropped'] != null) throw QError('refused', r['dropped'].toString());
      logCmd(name, shown, 'Studio', _short(r), DateTime.now().difference(t0).inMilliseconds);
      lastVia = 'Studio';
      return r;
    } catch (e) {
      logCmd(name, shown, 'Studio', _fail(e), DateTime.now().difference(t0).inMilliseconds);
      rethrow;
    }
  }

  /// Studio /ws 的一条命令（servo.op、imu.op、calib.op、onboard.op、battery.op、net.op、tune.op …），
  /// 记进指令记录。成功返回 data；被拒抛 QError('refused', Studio 的原话)。
  Future<dynamic> studioCmd(String name, [Map<String, dynamic>? args, Duration timeout = const Duration(seconds: 15)]) async {
    final t0 = DateTime.now();
    try {
      final r = await studio.cmd(name, args, timeout);
      logCmd(name, args, 'Studio', _short(r), DateTime.now().difference(t0).inMilliseconds);
      lastVia = 'Studio';
      return r;
    } catch (e) {
      logCmd(name, args, 'Studio', _fail(e), DateTime.now().difference(t0).inMilliseconds);
      rethrow;
    }
  }

  Future<void> _padDriveOn() async {
    if (studio.connId != _padConn) {
      _padOpen = false;
      _padLease = false;
      _padMode = null;
      _padConn = studio.connId;
    }
    if (!_padOpen) {
      await studioPad({'op': 'drive', 'open': true, 'seq': ++_padSeq});
      _padOpen = true;
    }
    if (!_padLease) {
      await studioPad({'op': 'drive', 'on': true, 'seq': ++_padSeq});
      _padLease = true;
      logCmd('pad.op drive', {'on': true}, 'Studio', 'ok（拿到方向盘）', 0);
    }
  }

  /// [no]：点的时候是哪只（[duckNo]）。等的工夫里换了一只就不发了：那个动作是给原来那只的
  Future<bool> _waitControl(int no, bool say, Duration max) async {
    if (no != duckNo) throw QError('superseded');
    if (controlOpen) return true;
    if (ip == null || max == Duration.zero) return false;
    // 自己关了画面：这条路跟着一起关了，先接回来。刚开的那一下状态还是 off，不能当成「没开」
    final shut = !media.want;
    if (shut) unawaited(media.open(ip));
    // 视频服务没开（多半没有摄像头）：等也等不来
    if (!shut && const {'off', 'noip', 'noservice'}.contains(media.state)) return false;
    if (say) toast('正在连它，稍等…');
    final t0 = DateTime.now();
    while (no == duckNo && DateTime.now().difference(t0) < max && !controlOpen) {
      await Future<void>.delayed(const Duration(milliseconds: 250));
      if (const {'noip', 'noservice'}.contains(media.state)) break;
    }
    if (no != duckNo) throw QError('superseded');
    return controlOpen;
  }

  // ---------- 这台鸭子有哪些技能 / 情绪（运行时问它，不靠猜）
  Set<String>? robotSkills; // robot.skills + built_in；null = 还不知道
  List<String>? robotEmotions; // robot.subscribe 回复里的；null = 还不知道

  Future<void> _loadSkills() async {
    final no = duckNo;
    try {
      final r = await request('robot.skills', {}, const Duration(seconds: 5), false);
      if (no != duckNo) return;
      if (r is Map) {
        final s = <String>{};
        for (final x in (r['skills'] as List? ?? [])) {
          if (x is Map && x['name'] != null) s.add(x['name'].toString());
          if (x is String) s.add(x);
        }
        for (final x in (r['built_in'] as List? ?? [])) {
          s.add(x.toString());
        }
        if (s.isNotEmpty) {
          robotSkills = s;
          notifyListeners();
        }
      }
    } catch (_) {}
  }

  static bool _isEmotion(String n) => emotions.any((e) => e.$1 == n);

  /// 情绪动作有没有：看 microduck 自己报的（robot.subscribe 的 emotions，或 skills 清单里的情绪名），不按接口版本猜。
  /// true 有、false 它报了但没有、null 还没报（没连上，或还没连上 WiFi 画面）
  bool? get emotionsKnown {
    if (robotEmotions?.isNotEmpty == true) return true;
    if (robotSkills?.any(_isEmotion) == true) return true;
    if (robotEmotions != null) return false;
    return null;
  }

  bool get emotionsSupported => emotionsKnown == true;

  /// 玩法（激光 52、踢球 58、自由活动 60）；接口版本不知道时照样显示
  bool gameSupported(String g) => apiVersion == null || apiVersion! >= ({'laser': 52, 'soccer': 58, 'autonomous': 60}[g] ?? 0);

  /// 这个技能 / 情绪这台鸭子有没有：true 有，false 没有，null 不知道（照样能点）
  bool? hasSkill(String name) {
    if (_isEmotion(name)) {
      if (robotEmotions != null) return robotEmotions!.contains(name);
      if (robotSkills?.contains(name) == true) return true;
      if (apiVersion != null && apiVersion! >= 49) return true;
      return null;
    }
    if (robotSkills == null) return null;
    return robotSkills!.contains(name);
  }

  Future<void> _pollHealth() async {
    if (_polling || !linked) return;
    _polling = true;
    final no = duckNo;
    try {
      if (!studioReady) await readPolicies();
      final h = await request('robot.health', {}, const Duration(seconds: 4), false);
      if (h is Map && no == duckNo) {
        health = Map<String, dynamic>.from(h);
        healthAt = DateTime.now();
        notifyListeners();
      }
    } catch (_) {
    } finally {
      _polling = false;
    }
  }

  /// 做一件事。做成了不出声（鸭子自己动给人看），看不出来的才写 [done]；没做成只说原因，
  /// [no] 写在原因前面（「没卸力：…」）。
  Future<bool> run(
    String label,
    Future<dynamic> Function() f, {
    String? done,
    String? no,
  }) async {
    if (const {DuckLink.none, DuckLink.off, DuckLink.lost, DuckLink.poweredOff}.contains(link)) {
      toast('${no == null ? '' : '$no：'}${describe(QError('not_connected'))}', bad: true, action: 'connect');
      return false;
    }
    if (busy.contains(label)) return false;
    final duck = duckNo;
    busy.add(label);
    notifyListeners();
    void fail(String why, [String? action]) => toast('${no == null ? '' : '$no：'}$why', bad: true, action: action);
    try {
      final r = await f();
      if (duck != duckNo) return false; // 等的时候换了一只
      if (r is String && r.startsWith('提示：')) {
        toast(r.substring(3));
        return true;
      }
      if (r is Map && r['accepted'] == false) {
        fail(describe(QError('refused', r['reason']?.toString())));
        return false;
      }
      if (done != null) toast(done);
      return true;
    } catch (e) {
      if (duck != duckNo || isMoot(e)) return false;
      final code = e is QError ? e.code : '';
      // 固件接口版本只记进指令记录（排查用），不放进给人看的提示
      if (e is QError && code == 'refused' && apiVersion != null) {
        logCmd(label, {'api_version': apiVersion}, lastVia, '没做：${e.detail ?? ''}', 0);
      }
      fail(describe(e), switch (code) {
        'login' || 'login_hold' => 'login',
        'wifi_only' || 'no_wifi_link' || 'no_wifi_link_hold' => 'net',
        'not_connected' => 'connect',
        _ => null,
      });
      return false;
    } finally {
      if (duck == duckNo) {
        busy.remove(label);
        notifyListeners();
      }
    }
  }

  /// 正在发的动作（按钮变灰）
  final Set<String> busy = {};

  // ---------- 动作
  /// 卸力。要快：蓝牙不收、WiFi 又没通时不等那 8 秒，马上说，好让人先扶住它。
  /// 自己关了画面的，发卸力的那条路跟着一起关了：先说「扶住」，再等几秒把它接回来
  Future<bool> relax() async {
    const doing = '正在卸力，先扶住它';
    if (busy.contains('卸力')) {
      toast(doing);
      return false;
    }
    final shut = !studioReady && needsPicture;
    // 一下子没好：说一声，别让人以为没点上
    final slow = shut ? null : Timer(const Duration(seconds: 1), () => busy.contains('卸力') ? toast(doing) : null);
    try {
      return await run('卸力', () async {
        try {
          if (!studioReady) {
            if (shut) toast('先扶住它，正在连…');
            final r = await request('robot.relax', {}, const Duration(seconds: 8), false, shut ? const Duration(seconds: 6) : Duration.zero);
            if (r is Map && r['accepted'] == false) throw QError('hold');
            return '提示：已经叫它卸力，看它软了再松手'; // 没登录 Studio：它软没软，这边读不到
          }
          final before = studio.state;
          await _studioRelax();
          await _untilLimp(before);
          return '提示：已卸力';
        } on QError catch (e) {
          if (isMoot(e)) rethrow;
          throw switch (e.code) {
            'login' => QError('login_hold'),
            'wifi_only' || 'no_wifi_link' => QError('no_wifi_link_hold'),
            'not_connected' => e,
            _ => QError('hold'),
          };
        } catch (_) {
          throw QError('hold');
        }
      }, no: '没卸力');
    } finally {
      slow?.cancel();
    }
  }

  Future<void> _studioRelax() async {
    final t0 = DateTime.now();
    int ms() => DateTime.now().difference(t0).inMilliseconds;
    lastVia = 'Studio';
    try {
      await studio.cmd('relax');
      logCmd('relax', null, 'Studio', 'ok', ms());
    } catch (e) {
      logCmd('relax', null, 'Studio', '失败：$e', ms());
      rethrow;
    }
  }

  /// 卸力发出去以后，等多久还没软就算没卸成（Studio 自己是 8 秒；测试里改短）
  static Duration limpWait = const Duration(seconds: 9);

  /// 它回一声只是收到了，舵机还没松：等它每秒报的那份里写着真卸了，人才能松手。[before]：点之前的那份，不算
  Future<void> _untilLimp(Map<String, dynamic>? before) async {
    final no = duckNo, t0 = DateTime.now();
    while (true) {
      if (no != duckNo) throw QError('superseded');
      final past = DateTime.now().difference(t0), st = studioState;
      if (st != null && !identical(st, before)) {
        final e = st['estop'], state = e is Map ? e['state'] : null;
        if (state == 'confirmed' || (state == null && st['posture'] == 'limp')) return;
        // 头一秒多里看到的「不行」，可能还是上一次的
        if (state == 'unavailable' && past > const Duration(milliseconds: 1500)) throw QError('hold');
      }
      if (past >= limpWait) throw QError('hold');
      await Future<void>.delayed(const Duration(milliseconds: 100));
    }
  }
  Future<bool> skill(String name, [String? label]) {
    if (removedSkills.contains(name)) return Future.value(false);
    if (stuntSkills.containsKey(name)) {
      return run(label ?? stuntSkills[name]!, () {
        if (!studioReady) throw QError(studio.status == 'login' ? 'login' : 'no_wifi_link');
        return studioPad({'op': 'skill', 'name': name}, log: true);
      });
    }
    if (hasSkill(name) == false) {
      final what = label ?? skillNames[name] ?? name;
      // 这两个随软件带：更新以后要卸力停一会儿，它才自己装上
      toast(const {'crouch', 'idle_chest'}.contains(name) ? '「$what」还没装上。软件更新到最新，再扶住它卸力，等 1 分钟' : '它还没有「$what」，更新软件试试', bad: true);
      return Future.value(false);
    }
    return run(
      label ?? skillNames[name] ?? name,
      () => request('robot.do', {'skill': name}),
    );
  }

  Future<bool> sound(String tag, String label) =>
      run(label, () => request('robot.sound', {'tag': tag}));

  Future<bool> sit() => run('坐下 / 站起', () async {
    // homed 是上次问来的：Studio 说它站着，就不看这个
    if (posture == 'limp' || posture == null && homed == false) return request('robot.init', {}, const Duration(seconds: 15));
    return request('robot.do', {'skill': 'sit_toggle'});
  });

  /// 站起来：坐着用 sit_toggle，没在驱动时 robot.enable on（照 DuckBuddy posture_call）
  // ---------- 姿势（照 DuckBuddy posture_call + 启动键）
  bool? seated, homed; // robot.policies 的 sitting / homed；null = 不知道

  Future<void> readPolicies() async {
    if (!controlOpen && (!bleConnected || bleRefused.contains('robot.policies'))) return;
    final no = duckNo;
    try {
      final p = await request('robot.policies', {}, const Duration(seconds: 4), false, Duration.zero);
      if (p is Map && no == duckNo) {
        if (p['sitting'] is bool) seated = p['sitting'] as bool;
        if (p['homed'] is bool) homed = p['homed'] as bool;
        final sk = p['skills'];
        if (sk is List && sk.isNotEmpty) {
          robotSkills = {
            ...?robotSkills,
            for (final x in sk) x is Map ? x['name'].toString() : x.toString(),
            'sit_toggle',
          };
        }
        notifyListeners();
      }
    } catch (_) {}
  }

  /// 主程序在驱动吗（模型接管 / 走路）。Studio 的姿势最准；没有就 null
  bool? get driving {
    switch (posture) {
      case 'policy':
      case 'walking':
        return true;
      case 'holding':
      case 'homing':
      case 'limp':
      case 'sitting':
        return false;
    }
    return null;
  }

  /// 趴着 / 坐着 / 卸了力：首页那个键显示「站起来」。Studio 报了姿势就只看它：
  /// seated、homed 是上次问来的，连着 Studio 时不再问，它站起来以后还写着没回零位
  bool get isDown => switch (posture) {
    'limp' || 'sitting' => true,
    'holding' || 'homing' || 'policy' || 'walking' => false,
    _ => seated == true || homed == false,
  };

  /// 首页「站姿 / 站起来」键，按当前状态发（DuckBuddy posture_call + 启动键）：
  /// - 卸了力 / 没回零位（刚开机、休息后）：robot.enable {on:true}，回零位再站起
  /// - 坐着：主程序在驱动 → robot.do sit_toggle；没驱动 → robot.enable {on:true}
  /// - 在走 / 模型接管：robot.stop，停下站好
  /// - 已经站好：不发
  ///
  /// [ask]：以为它站着、发之前一问其实是软的，要变成叫它站起来了，先问人。回 false 就不发
  Future<bool> poseKey({Future<bool> Function()? ask}) async {
    final no = duckNo;
    await readPolicies();
    if (no != duckNo) return false;
    if (isDown && ask != null && (!await ask() || no != duckNo)) return false;
    // 正在站起来：它两样都不收，按「站起来」说（「等它站稳再试」），不说「没停下来」
    final down = isDown || posture == 'homing';
    return run(down ? '站起来' : '站立锁定', () async {
      if (posePad) {
        // Studio 自己按姿势选：软着 robot.init、坐着 sit_toggle；停下 = robot.stop + 回站姿
        _via = 'Studio';
        lastVia = 'Studio';
        final r = await studioPad({'op': down ? 'stand' : 'walk_stop'});
        logCmd('pad.op ${down ? 'stand' : 'walk_stop'}', null, 'Studio', jsonEncode(r), 0);
        return r;
      }
      // 没登录 Studio：照 Studio pad_drive 的规则自己发
      if (down) return _standUpCall();
      if (driving == false && posture == 'holding') return null;
      // 停下站好：robot.stop，再回站姿 enable {on:false, toggle:false}。蓝牙不收 stop，但收 enable：
      // 只连着蓝牙时别等 WiFi，马上发 enable，它才停得下来
      try {
        await request('robot.stop', {}, const Duration(seconds: 3), true, bleConnected ? Duration.zero : const Duration(seconds: 8));
      } on QError catch (e) {
        if (isMoot(e) || (e.code != 'refused' && !bleConnected)) rethrow;
      }
      return request('robot.enable', {'on': false, 'toggle': false});
    }, no: down ? '没站起来' : '没停下来');
  }

  Future<bool> standUp() async {
    final no = duckNo;
    await readPolicies();
    if (no != duckNo) return false;
    return run('站起来', () async {
      if (posePad) {
        lastVia = 'Studio';
        final r = await studioPad({'op': 'stand'});
        logCmd('pad.op stand', null, 'Studio', jsonEncode(r), 0);
        return r;
      }
      return _standUpCall();
    });
  }

  /// 站起来（没 Studio 时，照 Studio pad_drive：软着 robot.init；坐着 sit_toggle）。
  /// 这台复刻版 robotd 不会在 enable 时自己回 HOME，所以没回 HOME 一定先 init。
  Future<dynamic> _standUpCall() {
    final sit = posture == 'sitting' || seated == true;
    if (sit && homed != false && posture != 'limp') return request('robot.do', {'skill': 'sit_toggle'});
    return request('robot.init', {}, const Duration(seconds: 15));
  }

  Future<bool> policyOn() => run('开始走路', () => request('robot.enable', {'on': true, 'toggle': false}));
  Future<bool> still({Future<bool> Function()? ask}) => poseKey(ask: ask);

  /// 重启舵机：Studio 在就走网页手柄的 reboot（它会记一次卸力），不然直接发（v43 要带 ids，空 = 全部）
  Future<bool> rebootMotors() => run('重启舵机', () async {
    if (studio.ready) {
      lastVia = 'Studio';
      final r = await studioPad({'op': 'reboot'}, timeout: const Duration(seconds: 20));
      logCmd('pad.op reboot', null, 'Studio', jsonEncode(r), 0);
      return r;
    }
    return request('robot.rebootMotors', {'ids': <int>[]}, const Duration(seconds: 15));
  }, done: '舵机在重启，扶住它。等几秒，再点「站立锁定」站起来', no: '没重启');

  // ---------- 关机
  // 两条路（都查过源码，都没在真机上发过）：
  // ① Studio POST /api/maintenance {op:'shutdown', confirmed:true}：它先停、卸力、等扭矩确认关掉，再关系统。
  //    老版本 Studio 没有这个接口，连上时探（studio.hasMaintenance）。
  // ② 主程序的 robot.shutdown（接口 v43 就有）：能坐就先坐下，不能坐就断扭矩，然后关系统。
  //    只有视频的 control 通道放行（mediad route.rs），蓝牙明确不收（btd route.rs），所以不走通用的 request()。
  /// 正在关机（已经发出去、被接受了，在等它断开）。界面这时把遥控的控件变灰。
  bool poweringOff = false;
  Timer? _offWatch;

  /// 现在关机会走哪条路：'studio' / 'control'；null = 现在关不了（原因见 [shutdownBlockedWhy]）
  /// 网页登录密码设了没有：true / false / null（读不到）。没设密码时 /api/maintenance 仍然要登录 cookie，
  /// App 拿不到（没有密码可登录），所以这时不走 Studio 关机。
  bool? get _webPw {
    final a = studioState?['auth'];
    if (a is Map && a['has_password'] is bool) return a['has_password'] as bool;
    if (studio.status == 'login') return studio.hasPassword;
    return null;
  }

  String? get shutdownRoute {
    if (posture == 'absent') return null; // 关机也要它的主程序来做
    if (studio.ready && studio.hasMaintenance == true && _webPw == true) return 'studio';
    if (controlOpen) return 'control';
    return null;
  }

  /// 现在关不了的原因（一句话，给变灰的「关机」用）；能关时是 null
  String? get shutdownBlockedWhy {
    if (shutdownRoute != null) return null;
    if (!anyLink && studio.status != 'login') return '还没连上它';
    if (posture == 'absent') return '它没反应，App 关不了它';
    if (needsPicture) return '开了画面才能关机';
    if (studio.status == 'login') return '要先登录';
    if (!studio.ready) return '手机和它要连同一个 WiFi，才能关机';
    if (studio.hasMaintenance == null) return '稍等…';
    if (studio.hasMaintenance == true && _webPw != true) return '有画面时才能关；没有画面，先设一个登录密码';
    return '有画面时才能关；没有画面，先更新它的软件';
  }

  /// 关机。机器人会先坐下或卸力再断电，所以只能在用户点了确认卡片以后调，别的地方都不许调。
  /// 成功（已安排关机）返回 true，[poweringOff] 变 true（界面写「正在关机…」），等到它断开再说「关机了」。
  Future<bool> shutdown() => run('关机', () async {
    final no = duckNo;
    final t0 = DateTime.now();
    int ms() => DateTime.now().difference(t0).inMilliseconds;
    dynamic r;
    if (studio.ready &&
        _webPw == true &&
        (studio.hasMaintenance ?? await studio.has('/api/maintenance'))) {
      const body = {'op': 'shutdown', 'confirmed': true};
      try {
        r = await studio.api('/api/maintenance', json: body, timeout: const Duration(seconds: 30));
        logCmd('POST /api/maintenance', body, 'Studio', _short(r), ms());
        lastVia = 'Studio';
      } catch (e) {
        logCmd('POST /api/maintenance', body, 'Studio', _fail(e), ms());
        rethrow;
      }
    } else if (controlOpen) {
      try {
        r = await media.request('robot.shutdown', {}, const Duration(seconds: 10));
        logCmd('robot.shutdown', null, 'WiFi', _short(r), ms());
        lastVia = 'WiFi';
      } catch (e) {
        logCmd('robot.shutdown', null, 'WiFi', _fail(e), ms());
        rethrow;
      }
      if (r is Map && r['accepted'] == false) return r; // run() 会把它给的原因原样提示出来
    } else {
      logCmd('关机', null, '—', '没发：${shutdownBlockedWhy ?? '没有能关机的通道'}', 0);
      throw studio.status == 'login' ? QError('login') : QError('studio', shutdownBlockedWhy ?? '现在关不了');
    }
    if (no != duckNo) return r; // 等回话的时候换了一只：「正在关机」不能算到新的这只头上
    poweringOff = true;
    notifyListeners();
    _watchPowerOff();
    return r;
  }, no: '没关机');

  /// 它自己关机了（断开以后写「关机了」，不写「断开了」）；再连上就清掉
  bool poweredOff = false;

  /// 等它真的断开（Studio、视频通道、蓝牙都没了）再说「关机了」；30 秒还连着就照实说
  void _watchPowerOff() {
    final t0 = DateTime.now();
    _offWatch?.cancel();
    _offWatch = Timer.periodic(const Duration(milliseconds: 500), (t) {
      final gone = !studio.ready && !controlOpen && !bleConnected;
      final late = DateTime.now().difference(t0).inSeconds >= 30;
      if (!gone && !late) return;
      t.cancel();
      _offWatch = null;
      poweringOff = false;
      poweredOff = gone;
      notifyListeners();
      if (gone) {
        toast('关机了，等 20 秒、灯灭了再断电');
      } else {
        toast('没关成，再关一次；先别断电', bad: true);
      }
    });
  }

  /// Studio 内置的组合动作（2026.11.4 pad_combo.py BUILTIN_COMBOS）：hello 打招呼、happy 开心、ask 疑问、no 不要、kicks 左右各踢一脚
  static const studioCombos = <(String, String)>[
    ('hello', '打招呼'), ('happy', '开心'), ('ask', '疑问'), ('no', '不要'), ('kicks', '左右各踢一脚'),
  ];

  Future<bool> studioCombo(String id, String label) => run(label, () async {
    if (!studio.ready) throw QError(studio.status == 'login' ? 'login' : 'no_wifi_link');
    lastVia = 'Studio';
    return _studioAction(id);
  });

  /// 头和嘴的小动作：点头 nod、摇头 shake、歪头 tilt、张嘴 mouth、回正 center。
  /// 视频控制通道开着：直接发 robot.head / robot.mouth 通知；没开：走 Studio 网页手柄的「动作」
  /// （pad.op action_start + 每 0.15 秒 action_hold，照机器人上 Studio 2026.11.4 pad_combo.py）。
  /// 头的动作要「策略在跑」（先点模型接管）；嘴只要站好了就能动。
  Future<bool> headGesture(String what) {
    const names = {'nod': '点头', 'shake': '摇头', 'tilt': '歪头', 'mouth': '张嘴', 'center': '回正'};
    final label = names[what] ?? what;
    return run(label, () async {
      if (controlOpen && !(studio.ready && motionWantsStudio(this))) {
        lastVia = 'WiFi';
        _via = 'WiFi';
        await _headDirect(what);
        logCmd('头/嘴 $what', null, 'WiFi', 'ok（通知，不回话）', 0);
        return null;
      }
      if (studio.ready) {
        lastVia = 'Studio';
        if (what == 'center') {
          await _padDriveOn();
          final r = await studioPad({'op': 'mode', 'mode': 'drive', 'seq': ++_padSeq});
          _padMode = null;
          logCmd('pad.op mode drive（回正）', null, 'Studio', jsonEncode(r), 0);
          return r;
        }
        return _studioAction(what);
      }
      if (studio.status == 'login') throw QError('login');
      throw QError('no_wifi_link');
    });
  }

  Future<void> _headDirect(String what) async {
    final no = duckNo;
    void head(double pitch, double yaw, double roll) =>
        media.notify('robot.head', {'neck_pitch': 0.0, 'head_pitch': pitch, 'head_yaw': yaw, 'head_roll': roll});
    Future<void> wait(int ms) async {
      await Future<void>.delayed(Duration(milliseconds: ms));
      if (no != duckNo) throw QError('superseded'); // 点到一半换了一只：剩下的不能发给新的
    }

    switch (what) {
      case 'mouth':
        media.notify('robot.mouth', {'open': 0.9});
        await wait(900);
        media.notify('robot.mouth', {'open': 0.0});
      case 'tilt':
        head(0, 0, 0.4);
        await wait(1200);
        head(0, 0, 0);
      case 'nod':
        for (var k = 0; k < 2; k++) {
          head(0.5, 0, 0);
          await wait(350);
          head(-0.2, 0, 0);
          await wait(350);
        }
        head(0, 0, 0);
      case 'shake':
        for (var k = 0; k < 2; k++) {
          head(0, 0.6, 0);
          await wait(350);
          head(0, -0.6, 0);
          await wait(350);
        }
        head(0, 0, 0);
      default:
        head(0, 0, 0);
    }
  }

  /// Studio 的「动作」：按住才做，松开就停。所以开始以后每 0.15 秒说一次「还按着」，直到做完
  Future<dynamic> _studioAction(String id) async {
    final no = duckNo;
    await _padDriveOn();
    final press = ++_padSeq;
    final t0 = DateTime.now();
    final r = await studioPad({'op': 'action_start', 'id': id, 'press': press});
    logCmd('pad.op action_start', {'id': id}, 'Studio', jsonEncode(r), DateTime.now().difference(t0).inMilliseconds);
    final secs = r is Map && r['seconds'] is num ? (r['seconds'] as num).toDouble() : 1.5;
    final end = DateTime.now().add(Duration(milliseconds: (secs * 1000).round() + 300));
    while (DateTime.now().isBefore(end)) {
      await Future<void>.delayed(const Duration(milliseconds: 150));
      if (no != duckNo) break;
      try {
        final h = await studioPad({'op': 'action_hold', 'press': press}, timeout: const Duration(seconds: 3));
        if (h is Map && h.containsKey('running') && h['running'] == null) break; // 做完了 / 被叫停了
      } catch (_) {
        break;
      }
    }
    return r;
  }

  /// 玩法：laser / soccer / autonomous，一次一个（DuckBuddy games.rs）
  static const gameNames = {'laser': '追激光', 'soccer': '踢球', 'autonomous': '自由活动'};

  /// 刚在 App 里开关过的玩法：它每秒报的那份晚一两秒才跟上，这几秒先信自己记的
  final Map<String, DateTime> _gameAt = {};
  bool gameJustSet(String game) =>
      _gameAt[game] != null && DateTime.now().difference(_gameAt[game]!) < const Duration(seconds: 4);

  Future<bool> setGame(String game, bool on) => run(
    gameNames[game]! + (on ? ' 打开' : ' 关上'),
    () async {
      final no = duckNo;
      Future<dynamic> sw(String g, bool a) {
        if (no != duckNo) throw QError('superseded');
        switch (g) {
          case 'laser':
            return request('robot.laserTrack', {'active': a});
          case 'soccer':
            return request('robot.soccer', {'active': a, 'autonomous': a});
          default:
            if (studioReady && !controlOpen && !bleConnected)
              return studio.cmd('autonomous', {'on': a});
            return request('robot.autonomous', {'active': a});
        }
      }

      if (on) {
        for (final g in ['laser', 'soccer', 'autonomous']) {
          if (g == game || gameOn?[g] != true) continue;
          try {
            await sw(g, false);
          } catch (e) {
            if (isMoot(e)) rethrow;
            throw QError('studio', '「${gameNames[g]}」没关掉，再试一次'); // 它可能还在自己走，不能当成关了
          }
          gameOn?[g] = false;
          _gameAt[g] = DateTime.now();
        }
      }
      final epoch = _linkEpoch;
      await sw(game, on);
      // 别的玩法开没开还不知道时只记这一个；连接中途换了就不记
      if (epoch == _linkEpoch) (gameOn ??= {})[game] = on;
      _gameAt[game] = DateTime.now();
      notifyListeners();
    },
  );

  Future<void> readGames() async {
    if (_gamesReading) return;
    _gamesReading = true;
    final epoch = _linkEpoch;
    if (linked) _gamesTriedEpoch = epoch;
    try {
      final r = await request('robot.mode', {}, const Duration(seconds: 4), false);
      if (r is Map && epoch == _linkEpoch) {
        if (r['laser_supported'] is bool) laserSupported = r['laser_supported'] as bool;
        gameOn = {
          'laser': r['laser'] == true,
          'soccer': r['soccer'] is Map
              ? (r['soccer'] as Map)['active'] == true
              : r['soccer'] == true,
          'autonomous': r['autonomous'] == true,
        };
        notifyListeners();
      }
    } catch (_) {
    } finally {
      _gamesReading = false;
    }
  }

  /// 这次连接还没读到玩法开没开：连着就去读（每次连接只自动读一次，不连着不读）
  void readGamesIfUnknown() {
    if (gameOn != null || !linked || _gamesReading) return;
    if (_gamesTriedEpoch == _linkEpoch) return;
    readGames();
  }

  /// 连接断了（蓝牙、WiFi 画面通道都不通）：玩法开没开作废，重新连上再读
  void _dropLinkState() {
    if (linked || (gameOn == null && _gamesTriedEpoch != _linkEpoch)) return;
    gameOn = null;
    _linkEpoch++;
  }

  /// 换了一台 / 忘掉：这台报的东西（玩法开关、技能、情绪）都作废
  void _resetRobotState() {
    gameOn = null;
    laserSupported = null;
    _linkEpoch++;
    robotSkills = null;
    robotEmotions = null;
  }

  // ======================================================================
  // 摇杆：10 Hz 发 robot.move / robot.head，松手发一次 0
  // 两种模式：走路；头（左 = 转头 / 抬低头，右 = 歪头 / 脖子俯仰）。身体模式 1.0.34 起去掉了
  double lx = 0, ly = 0, rx = 0, ry = 0;
  StickMode stickMode = StickMode.walk;
  bool _moving = false, _headOn = false, _warned = false;
  String readA = '', readB = '';

  void setSticks({double? lx, double? ly, double? rx, double? ry}) {
    if (lx != null) this.lx = lx;
    if (ly != null) this.ly = ly;
    if (rx != null) this.rx = rx;
    if (ry != null) this.ry = ry;
    _drive ??= Timer.periodic(
      const Duration(milliseconds: 100),
      (_) => _driveTick(),
    );
  }

  /// 切摇杆模式（用户点了「走路 / 头」）。切走时头回正；走 Studio 的那条路回到走路时发 pad.op mode drive。
  void setStickMode(StickMode m) {
    final from = stickMode;
    if (_moving)
      media.notify('robot.move', {'vx': 0.0, 'vy': 0.0, 'vyaw': 0.0});
    if (from != m) {
      if (from == StickMode.head && _headOn) {
        // 手还推着摇杆就切走了：头回正（松手那一帧不会再发了）
        media.notify('robot.head', {'neck_pitch': 0.0, 'head_pitch': 0.0, 'head_yaw': 0.0, 'head_roll': 0.0});
      }
      _headOn = false;
    }
    if (studio.ready && m == StickMode.walk && _padMode != null) {
      // 回到走路：后端清掉头的锁存
      _padMode = null;
      studioPad({'op': 'mode', 'mode': 'drive', 'seq': ++_padSeq}).then((r) {
        logCmd('pad.op mode', {'mode': 'drive'}, 'Studio', 'ok（退出头模式）', 0);
        return r;
      }).catchError((Object e) {
        logCmd('pad.op mode', {'mode': 'drive'}, 'Studio', _fail(e), 0);
        if (!isMoot(e)) toast('没切回走路，等几秒再推摇杆', bad: true);
        return null;
      });
    }
    // 进头模式放在第一次推摇杆时（要先在 Studio 拿到手柄区）
    _moving = false;
    _padModeBlocked = false;
    if (from != m) readA = readB = '';
    stickMode = m;
    notifyListeners();
  }

  bool _padSending = false, _padStopped = true;

  /// 这条 Studio 连接上进过的模式（'head'）；null = 走路
  String? _padMode;

  /// 头模式里被 Studio 拒了一次：这一次推杆不再重试，松手后再推才重新进
  bool _padModeBlocked = false;
  DateTime _padModeHb = DateTime.fromMillisecondsSinceEpoch(0);

  /// 上一次让 Studio 知道「还在这个模式」的时间（进模式、心跳、摇杆帧都算）
  DateTime _padModeSeen = DateTime.fromMillisecondsSinceEpoch(0);

  /// 推了摇杆但发不出去：为什么、按钮去哪
  (String, String?) get _stickBlocked {
    if (const {DuckLink.none, DuckLink.off, DuckLink.lost, DuckLink.poweredOff}.contains(link)) {
      return (describe(QError('not_connected')), 'connect');
    }
    if (studio.status == 'login') return ('要先登录才能推摇杆', 'login');
    if (!media.want && ip != null) return ('先开画面，才能推摇杆', null);
    if (media.state == 'connecting') return ('画面出来以后才能推摇杆', null);
    return ('手机和它要连同一个 WiFi，才能推摇杆', 'net');
  }

  void _driveTick() {
    final any = dz(lx) != 0 || dz(ly) != 0 || dz(rx) != 0 || dz(ry) != 0;
    if (padRoute) {
      _padTick(any);
      return;
    }
    if (any && !controlOpen) {
      if (!_warned) {
        _warned = true;
        final (why, action) = _stickBlocked;
        toast(why, bad: true, action: action);
      }
      return;
    }
    if (!any) _warned = false;
    // 站着没开始走时，它收到摇杆也不动（主程序不理），推一次说一次。坐着、卸了力时画面上已经写着先点哪个
    if (any && !_warned && posture == 'holding') {
      _warned = true;
      toast('先点「开始走路」，再推摇杆', bad: true);
    }
    if (!any && !_padStopped) {
      // 刚才摇杆走的是 Studio（录制 / 回放 / 灵动时），中途换回了视频通道：松手时也告诉 Studio 一声，
      // 不然它一直以为摇杆还推着，「开始录制」「灵动」一直点不了。这时没有会话在跑，stop 只会发一次 robot.move 0。
      // Studio 这时没连着也要把标记清掉：连接断了它自己会把摇杆当松开，不清的话下次会话一开始就被这条 stop 打断。
      _padStopped = true;
      if (studio.ready) {
        studioPad({'op': 'stop', 'seq': ++_padSeq}).catchError((Object _) => null);
      }
    }
    final out = mapSticks(stickMode, lx, ly, rx, ry, _moving);
    if (stickMode == StickMode.walk) {
      if (out.moving || _moving)
        media.notify(out.calls.first.method, out.calls.first.params);
      _moving = out.moving;
    } else {
      if (any || _headOn) {
        for (final c in out.calls) {
          media.notify(c.method, c.params);
        }
      }
      _headOn = any;
    }
    if (out.readA != readA || out.readB != readB) {
      readA = any ? out.readA : '';
      readB = any ? out.readB : '';
      notifyListeners();
    }
    if (!any && !_moving && !_headOn) {
      _drive?.cancel();
      _drive = null;
    }
  }

  /// 摇杆走 Studio：拿方向盘 → 10 Hz sticks → 松手 stop（Studio 按 padd 的公式换算、限速、夹范围）
  Future<void> _padTick(bool any) async {
    if (_padSending) return;
    _padSending = true;
    final no = duckNo;
    final mode = switch (stickMode) {
      StickMode.head => 'head',
      StickMode.walk => 'drive',
    };
    try {
      if (!any) {
        _padModeBlocked = false;
        _warned = false;
      }
      if (any && mode != 'drive' && _padModeBlocked) {
        // 这次推杆已经被拒过：等松手
      } else if (any) {
        await _padDriveOn();
        final now = DateTime.now();
        if (mode == 'drive' && _padMode != null) {
          // 切回走路时那一条没发成（当时正好在进模式）：这里补上
          _padMode = null;
          await studioPad({'op': 'mode', 'mode': 'drive', 'seq': ++_padSeq});
        }
        if (mode != 'drive') {
          // Studio 那边 3 秒没收到「还在」就自己退出头模式（头回正），
          // 之后心跳要不回来，得先回一次「走路」再重新进。所以停了一会儿再推，就照「走路 → 进模式」重来一遍。
          final stale = now.difference(_padModeSeen).inMilliseconds > 2500;
          if (_padMode != mode || stale) {
            if (_padMode != null) {
              try {
                await studioPad({'op': 'mode', 'mode': 'drive', 'seq': ++_padSeq});
              } on QError catch (e) {
                if (e.code != 'refused') rethrow;
              }
            }
            // 进模式（不能只发心跳：Studio 的心跳只续「还在」，不进模式）
            final m = await studioPad({'op': 'mode', 'mode': mode, 'seq': ++_padSeq});
            logCmd('pad.op mode', {'mode': mode}, 'Studio', _short(m), DateTime.now().difference(now).inMilliseconds);
            _padMode = mode;
            _padModeHb = now;
            _padModeSeen = DateTime.now();
            final note = m is Map ? m['note'] : null;
            if (note != null) toast(refusalText(note.toString()), bad: true);
          } else if (now.difference(_padModeHb).inMilliseconds > 900) {
            _padModeHb = now;
            await studioPad({'op': 'mode', 'mode': mode, 'hb': true, 'seq': ++_padSeq});
            _padModeSeen = DateTime.now();
          }
        }
        if (no != duckNo) return;
        // 前面等租约 / 模式的时候可能已经松手、路线也换回了视频通道（那边处理了松手）：不再发
        if (!padRoute || (lx == 0 && ly == 0 && rx == 0 && ry == 0)) return;
        // 先标「推着」再发：这条请求还在路上时松手、走视频通道那边处理了松手，回来后不能再把标记改回去
        _padStopped = false;
        final r = await studioPad({'op': 'sticks', 'mode': mode, 'lx': lx, 'ly': ly, 'rx': rx, 'ry': ry, 'seq': ++_padSeq});
        if (no != duckNo) return;
        if (mode != 'drive') _padModeSeen = DateTime.now();
        final sent = r is Map ? r['sent'] : null;
        final read = _padRead(sent);
        if (read != null && (read.$1 != readA || read.$2 != readB)) {
          readA = read.$1;
          readB = read.$2;
          notifyListeners();
        }
        _warned = false;
      } else if (!_padStopped) {
        await studioPad({'op': 'stop', 'seq': ++_padSeq});
        if (no != duckNo) return;
        _padStopped = true;
        readA = readB = '';
        notifyListeners();
      }
    } catch (e) {
      if (no != duckNo) return; // 换了一只：这几个标记已经是新的那只的了
      _padLease = false;
      if (mode != 'drive') {
        // 被拒（策略没在跑、被接管、实体手柄连上、Studio 已经替我们退出…）：原话提示一次，松手后再推才重来
        _padModeBlocked = true;
        _padModeSeen = DateTime.fromMillisecondsSinceEpoch(0);
      }
      if (!_warned) {
        _warned = true;
        if (!isMoot(e)) {
          toast('摇杆没反应：${describe(e)}', bad: true, action: e is QError && e.code == 'login' ? 'login' : null);
        }
      }
    } finally {
      _padSending = false;
      if (!any && _padStopped) {
        _drive?.cancel();
        _drive = null;
      }
    }
  }

  /// Studio 网页手柄认的叫声（pad.op sound 只收它列出来的这几个，别的直接拒）。
  /// 优先读它自己给的列表；读不到时用 Studio 2026.11.4 的那几个。
  bool _padHasSound(dynamic tag) {
    final m = padSnapshot?['motion'];
    final list = m is Map ? m['sounds'] : null;
    if (list is List && list.isNotEmpty) {
      return list.any((e) => e is Map && e['tag'] == tag);
    }
    return const {'chirp', 'greet', 'inquire', 'coo', 'alarm', 'peck'}.contains(tag);
  }

  /// Studio 回执里的 sent（它实际发给主程序的那一帧）→ 界面上的两个读数；认不出来返回 null
  static (String, String)? _padRead(dynamic sent) {
    double? n(dynamic v) => v is num ? v.toDouble() : null;
    if (sent is List && sent.length == 3 && sent.every((v) => v is num)) {
      return ('${(sent[0] as num).toStringAsFixed(2)} m/s', '${(sent[2] as num).toStringAsFixed(2)} rad/s');
    }
    if (sent is! Map) return null;
    final z = n(sent['z']), roll = n(sent['roll']), pitch = n(sent['pitch']);
    if (z != null && roll != null && pitch != null) {
      final tilt = (math.sqrt(roll * roll + pitch * pitch) / d2r).round();
      return ('高度 ${(z * 1000).round()} mm', '倾 $tilt°');
    }
    // head_yaw / head_pitch 是 Studio 给策略的输入（弧度，最大 2.5），不是头真的转到的角度，所以头模式不显示读数
    final vx = n(sent['vx']), vy = n(sent['vy']), vyaw = n(sent['vyaw']);
    if (vx != null && vyaw != null) {
      return ('${math.sqrt(vx * vx + (vy ?? 0) * (vy ?? 0)).toStringAsFixed(2)} m/s', '${vyaw.toStringAsFixed(2)} rad/s');
    }
    return null;
  }

  // ======================================================================
  // 配网（蓝牙 net.scan / net.connect）
  Future<List<WifiNet>> wifiScan() async {
    final r = await (bleConnected
        ? _bleCall('net.scan', {}, const Duration(seconds: 30))
        : request('net.scan', {}, const Duration(seconds: 30)));
    final seen = <String>{};
    final out = <WifiNet>[];
    for (final n in (r is Map ? (r['networks'] as List? ?? []) : [])) {
      if (n is! Map) continue;
      final ssid = n['ssid']?.toString() ?? '';
      if (ssid.isEmpty || !seen.add(ssid)) continue;
      if (n['saved'] == true && ssid.startsWith('Microduck-')) continue;
      out.add(
        WifiNet(
          ssid,
          (n['signal'] as num?)?.toInt() ?? 0,
          n['security']?.toString() ?? '',
          n['saved'] == true,
        ),
      );
    }
    out.sort((a, b) => b.signal.compareTo(a.signal));
    return out;
  }

  Future<String?> wifiConnect(String ssid, String psk) async {
    final no = duckNo;
    final params = <String, dynamic>{
      'ssid': ssid,
      if (psk.isNotEmpty) 'psk': psk,
    };
    dynamic r;
    try {
      r = await (bleConnected
          ? _bleCall('net.connect', params, const Duration(seconds: 70))
          : request('net.connect', params, const Duration(seconds: 70)));
    } on QError catch (e) {
      // 发出去以后蓝牙断了 / 没回话：它可能已经连上了。重连蓝牙读一下 net.status，接着结果走
      if (e.code != 'not_connected' && e.code != 'timeout' && e.code != 'gatt')
        rethrow;
      final k = current;
      if (no != duckNo || k == null || k.ipOnly) rethrow;
      toast('蓝牙断了一下，正在重连…');
      try {
        if (!bleConnected) {
          // 新驱动在上一个连接释放前（约 2–3 秒）只发「不能连」的广播：先等一下，连不上再等一次
          await Future<void>.delayed(const Duration(seconds: 3));
          if (no != duckNo) throw QError('superseded');
          try {
            await connect(k.id, k.name);
          } on QError catch (e3) {
            if (e3.code != 'gatt') rethrow;
            await Future<void>.delayed(const Duration(seconds: 3));
            if (no != duckNo) throw QError('superseded');
            await connect(k.id, k.name);
          }
        }
        final st = await _bleCall('net.status', {}, const Duration(seconds: 8));
        if (st is Map && st['state'] == 'connected' && st['ssid'] == ssid) {
          r = {'outcome': 'connected', 'ssid': ssid, 'ip4': st['ip4']};
        } else {
          throw QError('wifi', '没连上「$ssid」。手机靠近它，再试一次');
        }
      } on QError catch (e2) {
        if (e2.code == 'wifi' || isMoot(e2)) rethrow;
        throw QError('wifi', '中途断了，不知道连上没有。靠近它再试一次');
      }
    }
    if (no != duckNo) throw QError('superseded');
    if (r is Map && r['outcome'] == 'connected') {
      final v = r['ip4']?.toString();
      final k = current;
      if (k != null) {
        k.ssid = ssid;
        _saveKnown();
      }
      if (v != null && v.isNotEmpty) bleConnected ? _ownIp(v.split('/').first) : _setIp(v.split('/').first);
      await refreshNet();
      return v;
    }
    final why = r is Map ? r['reason']?.toString() : null;
    final detail = r is Map ? r['detail']?.toString() : null;
    if (wifiWhy[why] == null && detail != null) onRawError?.call(detail);
    throw QError('wifi', wifiWhy[why] ?? '没连上 WiFi，再试一次');
  }

  // ======================================================================
  // 语音：录 16 kHz 单声道 16 位 PCM → Studio /api/asr；AI：/api/ai
  final AudioRecorder _rec = AudioRecorder();
  StreamSubscription<Uint8List>? _recSub;
  BytesBuilder? _pcm;
  bool recording = false;

  /// 还按着「按住说话」吗：开麦克风要等一会儿（第一次还要问权限），这期间松手就不该再开着
  bool _wantRec = false;

  Future<void> startRecording() async {
    if (recording) return;
    _wantRec = true;
    if (!await Permission.microphone.request().isGranted) {
      toast('去手机设置里允许 fanduck 用麦克风', bad: true);
      return;
    }
    if (!_wantRec) return;
    _pcm = BytesBuilder();
    final s = await _rec.startStream(
      const RecordConfig(
        encoder: AudioEncoder.pcm16bits,
        sampleRate: 16000,
        numChannels: 1,
      ),
    );
    _recSub = s.listen((d) => _pcm?.add(d));
    if (!_wantRec) {
      // 麦克风还没开好就松手了：马上关掉，不留一个没人按着的录音
      await _rec.stop();
      await _recSub?.cancel();
      _recSub = null;
      _pcm = null;
      return;
    }
    recording = true;
    notifyListeners();
  }

  Future<Uint8List?> stopRecording() async {
    _wantRec = false;
    if (!recording) return null;
    await _rec.stop();
    await _recSub?.cancel();
    recording = false;
    notifyListeners();
    final b = _pcm?.takeBytes();
    _pcm = null;
    return b;
  }

  Future<void> cancelRecording() async {
    await stopRecording();
  }

  /// 识别一段录音。返回认出的文字（可能是空的 = 没听清）。
  Future<String> asr(Uint8List pcm) async {
    if (pcm.length < 3200) throw QError('studio', '太短了，按住多说一会儿');
    final r = await studio.fetch(
      '/api/asr',
      method: 'POST',
      bytes: pcm,
      contentType: 'application/octet-stream',
      timeout: const Duration(seconds: 30),
    );
    if (r.status == 401) throw QError('login');
    if (!r.ok) throw QError('studio', r.error ?? '没听清，再说一次');
    final data = r.body is Map ? r.body['data'] : null;
    final text = data is Map ? (data['text']?.toString() ?? '') : '';
    return text.replaceAll('[unk]', '').trim();
  }

  Map<String, dynamic>? aiView;

  Future<Map<String, dynamic>> aiLoad() async {
    final r = await studio.api('/api/ai');
    aiView = Map<String, dynamic>.from(r as Map);
    notifyListeners();
    return aiView!;
  }

  Map<String, dynamic>? get aiCurrent {
    final v = aiView;
    if (v == null) return null;
    final id = v['current_id'];
    for (final c in (v['connections'] as List? ?? [])) {
      if (c is Map && c['id'] == id) return Map<String, dynamic>.from(c);
    }
    return null;
  }

  static const _bondChannel = MethodChannel('microduck/ble');

  /// 忘记一只：它的登录、PIN、画面方向一起忘掉；它是现在这只的话先断开（名字回到列表里第一只，没连上的样子）。
  /// 安卓上再把手机系统里和它的蓝牙配对删掉（留着旧配对，连接会卡在「配对」）。
  /// 返回系统配对删没删成（本来就没有也算成）；iOS、只按 IP 连的没有这一步，返回 null。
  Future<bool?> forget(String id) async {
    final k = known.where((e) => e.id == id).firstOrNull;
    if (current?.id == id) {
      _connectNo++;
      _leaveDuck();
      _new = null;
      currentId = null;
      await _prefs.remove('current');
    }
    known.removeWhere((e) => e.id == id);
    _saveKnown();
    if (k?.ip != null) await _prefs.remove('studio.cookie.${k!.ip}');
    await _prefs.remove('camRotate.$id');
    notifyListeners();
    if (!Platform.isAndroid || !RegExp(r'^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$').hasMatch(id)) return null;
    try {
      return await _bondChannel.invokeMethod<bool>('removeBond', {'mac': id.toUpperCase()}) ?? false;
    } catch (_) {
      return false;
    }
  }

  Future<void> forgetAll() async {
    final macs = [for (final k in known) if (!k.ipOnly) k.id.toUpperCase()];
    _connectNo++;
    _leaveDuck();
    known = [];
    _new = null;
    currentId = null;
    setupDone = false;
    // 记住的 PIN（在 known 里）和登录也一起忘掉：下次连要重新输
    for (final k in _prefs.getKeys().where((k) => k.startsWith('studio.cookie.') || k.startsWith('camRotate.')).toList()) {
      await _prefs.remove(k);
    }
    await _prefs.remove('known');
    await _prefs.remove('current');
    await _prefs.setBool('setupDone', false);
    notifyListeners();
    // 手机系统里的蓝牙配对也删掉（和忘记一只一样）：留着旧配对，以后再加它会卡在「配对」
    if (!Platform.isAndroid) return;
    for (final m in macs) {
      try {
        await _bondChannel.invokeMethod<bool>('removeBond', {'mac': m});
      } catch (_) {}
    }
  }

  // ======================================================================
  /// Studio 的一个要登录的 /api 接口（json 不为空就是 POST）。log:true 时记进指令记录：
  /// 会改东西的（POST）都应该记；只是读的不用。
  Future<dynamic> studioApi(
    String path, {
    Object? json,
    String method = 'GET',
    Duration timeout = const Duration(seconds: 20),
    bool log = false,
  }) async {
    if (!log) return studio.api(path, json: json, method: method, timeout: timeout);
    final t0 = DateTime.now();
    final name = '${json != null ? 'POST' : method} $path';
    final shown = json is Map ? Map<String, dynamic>.from(json) : null;
    try {
      final r = await studio.api(path, json: json, method: method, timeout: timeout);
      logCmd(name, shown, 'Studio', _short(r), DateTime.now().difference(t0).inMilliseconds);
      lastVia = 'Studio';
      return r;
    } catch (e) {
      logCmd(name, shown, 'Studio', _fail(e), DateTime.now().difference(t0).inMilliseconds);
      rethrow;
    }
  }

  @override
  void dispose() {
    _life?.dispose();
    _poll?.cancel();
    _drive?.cancel();
    _stateTick?.cancel();
    _netTick?.cancel();
    _offWatch?.cancel();
    _tryEnd?.cancel();
    for (final e in _ext.values) {
      if (e is ChangeNotifier) e.dispose();
    }
    _ext.clear();
    super.dispose();
  }
}

/// 舵机的英文名 → 中文（和「标定 › 舵机」用同一套叫法）。robotd 报 right_knee，Studio 报 Right Knee，都认；认不出返回 null。
String? jointCn(Object? raw) {
  if (raw == null) return null;
  final k = raw.toString().trim().toLowerCase().replaceAll('_', ' ');
  return const {
    'left hip yaw': '左髋转向',
    'left hip roll': '左髋横滚',
    'left hip pitch': '左髋俯仰',
    'left knee': '左膝',
    'left ankle': '左踝',
    'neck pitch': '脖子',
    'head pitch': '头俯仰',
    'head yaw': '头转向',
    'head roll': '头横滚',
    'mouth': '嘴',
    'right hip yaw': '右髋转向',
    'right hip roll': '右髋横滚',
    'right hip pitch': '右髋俯仰',
    'right knee': '右膝',
    'right ankle': '右踝',
  }[k];
}
