import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:network_info_plus/network_info_plus.dart';

import 'errors.dart';
import 'robot.dart';
import 'studio_link.dart';

/// 热点配网时 microduck 给的 WiFi 列表。
class HotspotScan {
  final List<WifiNet> nets;

  /// true：开着热点扫不了新的，这是它开热点之前扫到的那份
  final bool cached;

  /// 这份列表是什么时候扫的（microduck 的钟）；它没给就是 null
  final DateTime? scanAt;
  HotspotScan(this.nets, this.cached, this.scanAt);
}

/// 「连过去」以后找新地址的状态。
enum FindState {
  idle,
  finding,

  /// 找到了一只：地址在 foundIp
  found,

  /// 这个网络里有好几只，认不出哪只是刚配的：地址在 foundMany，让用户选
  many,

  /// 热点又回来了 = 没连上，原因在 failText
  failed,

  /// 3 分钟还没找到
  timeout,
}

/// 热点配网：手机连着 microduck 自己发出的热点时，经它的 Studio（net.op）把家里的 WiFi 告诉它，
/// 然后在家里的网络上把它找回来。
///
/// 这里用一条自己的 Studio 连接（不动 Robot 记住的那只和它的地址），找到新地址以后才交给 Robot。
/// App 本来就是经热点连着它的（Robot 的 Studio 连接就在热点上），就直接用那一条。
/// 接口照 microduck-replica studio/app.py run_net_op、studio/net.py；没在真机上跑过。
class HotspotService extends ChangeNotifier {
  final Robot robot;
  HotspotService(this.robot);

  static HotspotService of(Robot r) =>
      r.ext<HotspotService>((r) => HotspotService(r));

  /// microduck 开热点时自己的地址（Studio net.py 的 HOTSPOT_IP）。
  /// 调试时可以用 --dart-define=MICRODUCK_HOTSPOT_IP=… 指到电脑上的开发版 Studio。
  static const hotspotIp = String.fromEnvironment(
    'MICRODUCK_HOTSPOT_IP',
    defaultValue: '10.42.0.1',
  );

  static const _via = 'Studio（热点）';
  static final _ipv4 = RegExp(r'^\d{1,3}(\.\d{1,3}){3}$');

  StudioLink? _own, _link;
  bool _dead = false;

  /// 现在用的那条 Studio 连接；没接上是 null
  StudioLink? get link => _link;

  /// 用的是 Robot 自己那条（App 本来就经热点连着它）
  bool get shared => _link != null && identical(_link, robot.studio);

  /// off / connecting / login / ready / refused / unreachable
  String get status => _link?.status ?? 'off';
  bool get ready => _link?.ready ?? false;
  String? get address => _link?.ip;

  /// Studio state 帧里的 net；没连上或它没给就是 null
  Map<String, dynamic>? get net {
    final l = _link;
    if (l == null || !l.ready) return null;
    final n = l.state?['net'];
    return n is Map ? Map<String, dynamic>.from(n) : null;
  }

  static String? _str(dynamic v) {
    final s = v?.toString().trim() ?? '';
    return s.isEmpty ? null : s;
  }

  /// 它的热点叫什么（它自己说的；读不到是 null）
  String? get hotspotSsid {
    final h = net?['hotspot'];
    return (h is Map ? _str(h['ssid']) : null) ?? _hotspotSsid;
  }

  /// 它在网络上的名字（路由器的设备列表里显示的那个；读不到是 null）
  String? get hostname => _str(net?['hostname']) ?? _hostname;

  /// 正在配的是哪只（duck-98d6）：它自己说的；没登录问不到，就从热点名（Microduck-98d6）里认
  String? get who {
    final h = hostname;
    if (h != null) return h;
    final m = RegExp(r'-([0-9a-fA-F]{4})$').firstMatch(hotspotSsid ?? '');
    return m == null ? null : 'duck-${m.group(1)!.toLowerCase()}';
  }

  /// 遥控页上现在这只，会不会就是正在配的这只：都知道名字、又对不上的就不是
  bool get _sameAsCurrent {
    final a = robot.current?.host, b = who;
    return a == null || b == null || a == b;
  }

  /// 上一次去连 WiFi 的结果（它自己记的）
  Map<String, dynamic>? get lastTry {
    final t = net?['last_try'];
    return t is Map ? Map<String, dynamic>.from(t) : null;
  }

  /// 上一次为什么没连上（last_try），换成一句人话
  static String tryText(Map<String, dynamic> t) => wifiWhy[t['reason']] ?? '没连上，再试一次';

  void _changed() {
    if (!_dead) notifyListeners();
  }

  // ---------------------------------------------------------------- 接上热点上的 Studio

  /// 手机现在连得到 microduck 热点上的 Studio 吗：连得到就接上（它设了管理员密码时停在 'login'）。
  /// 连不到抛 QError('wifi', 给用户看的一句话)。
  Future<void> attach() async {
    final s = robot.studio;
    // App 本来就经热点连着它：直接用 Robot 那条连接
    final viaRobot = s.ip != null &&
        (s.ready || s.status == 'login') &&
        (s.ip == hotspotIp || robot.studioNet?['mode'] == 'hotspot');
    if (_link != null && (shared ? viaRobot : (status == 'ready' || status == 'login'))) return;
    await detach();
    _cookie = null;
    if (viaRobot) {
      _link = s;
      robot.addListener(_changed);
      _changed();
      return;
    }
    final cands = await _hotspotCandidates();
    final hits = await Future.wait(cands.map((ip) => isStudio(ip)));
    final i = hits.indexOf(true);
    if (i < 0) {
      throw QError(
        'wifi',
        '手机还没连上它的热点。连了也不行，就关掉移动数据',
      );
    }
    final own = StudioLink()..ip = cands[i];
    // 之前在这个地址登录过：带上，省得再输一次
    if (s.ip == own.ip) own.cookie = s.cookie;
    own.onChange = _changed;
    _own = own;
    _link = own;
    await own.open(force: true);
    final t0 = DateTime.now();
    while (DateTime.now().difference(t0) < const Duration(seconds: 6) &&
        own.status != 'ready' &&
        own.status != 'login') {
      await Future<void>.delayed(const Duration(milliseconds: 200));
      if (_link != own) return;
    }
    if (own.status != 'ready' && own.status != 'login') {
      await detach();
      throw QError('wifi', '热点刚开，等几秒再点一次');
    }
    _changed();
  }

  /// 热点上它可能在的地址：固定的热点地址，再加手机这个 WiFi 的网关（开热点的就是它自己）
  Future<List<String>> _hotspotCandidates() async {
    final out = <String>[hotspotIp];
    try {
      final gw = await NetworkInfo().getWifiGatewayIP();
      if (gw != null && _ipv4.hasMatch(gw) && gw != '0.0.0.0' && _private(gw) && !out.contains(gw)) {
        out.add(gw);
      }
    } catch (_) {}
    return out;
  }

  /// 放开这条连接（自己开的那条关掉；Robot 的那条不动）
  Future<void> detach() async {
    stopFind();
    final own = _own;
    _own = null;
    if (shared) robot.removeListener(_changed);
    _link = null;
    if (own != null) {
      own.onChange = null;
      await own.close();
    }
    _changed();
  }

  /// 它设了登录密码：登录
  Future<void> login(String password) async {
    final l = _link;
    if (l == null) throw QError('not_connected');
    await l.login(password);
    final t0 = DateTime.now();
    while (DateTime.now().difference(t0) < const Duration(seconds: 6) && !l.ready) {
      await Future<void>.delayed(const Duration(milliseconds: 200));
    }
    _changed();
  }

  // ---------------------------------------------------------------- net.op

  Future<dynamic> _netOp(Map<String, dynamic> args, Duration timeout, String Function(dynamic r) shown) async {
    final l = _link;
    if (l == null) throw QError('not_connected');
    final t0 = DateTime.now();
    int ms() => DateTime.now().difference(t0).inMilliseconds;
    try {
      final r = await l.cmd('net.op', args, timeout);
      robot.logCmd('net.op', args, _via, shown(r), ms());
      return r;
    } catch (e) {
      robot.logCmd('net.op', args, _via, '失败：${e is QError ? '${e.code} ${e.detail ?? ''}' : e}', ms());
      rethrow;
    }
  }

  /// 让 microduck 扫一遍 WiFi。开着热点时它多半扫不了，给的是开热点之前存的那份（cached）。
  /// 被拒抛 QError('refused', 它的原话)。
  Future<HotspotScan> scan() async {
    final r = await _netOp(
      {'op': 'scan'},
      const Duration(seconds: 25),
      (r) => r is Map && r['networks'] is List
          ? '${(r['networks'] as List).length} 个 WiFi${r['cached'] == true ? '（之前扫的）' : ''}'
          : 'ok',
    );
    final seen = <String>{};
    final nets = <WifiNet>[];
    for (final n in (r is Map ? (r['networks'] as List? ?? const []) : const [])) {
      if (n is! Map) continue;
      final ssid = n['ssid']?.toString() ?? '';
      if (ssid.isEmpty || !seen.add(ssid)) continue;
      nets.add(
        WifiNet(
          ssid,
          (n['signal'] as num?)?.toInt() ?? 0,
          n['security']?.toString() ?? '',
          n['saved'] == true,
        ),
      );
    }
    nets.sort((a, b) => b.signal.compareTo(a.signal));
    final at = r is Map ? r['scan_at'] : null;
    return HotspotScan(
      nets,
      r is Map && r['cached'] == true,
      at is num && at > 0 ? DateTime.fromMillisecondsSinceEpoch((at * 1000).round()) : null,
    );
  }

  // 「连过去」那一刻记下来的，找新地址时用（那时候热点已经关了，问不到了）
  String? targetSsid;
  String? _hostname, _hotspotSsid, _cookie;

  /// 发「连过去」时热点那头的地址。找新地址时要排除它；不能用连接现在的地址，
  /// 用的是 Robot 自己那条连接时，蓝牙一报新地址它就跟过去了。
  String? _hotspotAt;
  dynamic _prevTryAt;
  DateTime? _sentAt;

  /// 让 microduck 关掉热点去连这个 WiFi。只在用户点了「连过去」并确认以后调。
  /// 返回 true：它回了「开始切换」；false：发出去了但没等到回话（热点已经关了，多半也开始了）。
  /// 它不接（比如「正在连，等一下」、名字或密码不合规）抛 QError('refused', 它的原话)。
  Future<bool> connect(String ssid, String psk) async {
    final l = _link;
    if (l == null || !l.ready) {
      throw QError(l?.status == 'login' ? 'login' : 'not_connected');
    }
    targetSsid = ssid;
    _hostname = hostname;
    _hotspotSsid = hotspotSsid;
    _cookie = l.cookie;
    _hotspotAt = l.ip;
    _prevTryAt = lastTry?['at'];
    _sentAt = DateTime.now();
    try {
      await _netOp(
        {'op': 'connect', 'ssid': ssid, 'psk': psk},
        const Duration(seconds: 20),
        (_) => 'ok（开始切换）',
      );
      return true;
    } on QError catch (e) {
      if (e.code == 'timeout' || e.code == 'cut') return false;
      rethrow;
    }
  }

  /// 卸力。用 Robot 那条连接时照常走 Robot；自己这条连接时发 Studio 的 relax。
  Future<void> relax() async {
    final l = _link;
    if (l == null || shared) {
      await robot.relax();
      return;
    }
    final t0 = DateTime.now();
    int ms() => DateTime.now().difference(t0).inMilliseconds;
    try {
      await l.cmd('relax');
      robot.logCmd('relax', null, _via, 'ok', ms());
      robot.toast('已经叫它卸力，看它软了再松手');
    } catch (e) {
      robot.logCmd('relax', null, _via, '失败：${e is QError ? '${e.code} ${e.detail ?? ''}' : e}', ms());
      robot.toast('没卸力：${describe(QError('hold'))}', bad: true);
    }
  }

  // ---------------------------------------------------------------- 找新地址

  FindState find = FindState.idle;
  String? foundIp;
  List<String> foundMany = const [];
  String? failText;

  /// 开始找的时间（界面算还剩多久）
  DateTime? findStart;

  static const findEvery = Duration(seconds: 2);
  static const findGiveUp = Duration(minutes: 3);

  Timer? _findTimer;
  bool _findBusy = false;
  int _findRun = 0;
  DateTime? _lastSweep, _lastBle;

  /// 开始找：每 2 秒看一遍，最多 3 分钟。只读，不给 microduck 发任何指令（蓝牙连着时会读一下它的网络状态）。
  void startFind() {
    _findTimer?.cancel();
    _findRun++;
    find = FindState.finding;
    foundIp = null;
    foundMany = const [];
    failText = null;
    findStart = DateTime.now();
    _lastSweep = null;
    _lastBle = null;
    _findTimer = Timer.periodic(findEvery, (_) => _findTick());
    _changed();
    _findTick();
  }

  void stopFind() {
    _findTimer?.cancel();
    _findTimer = null;
    _findRun++;
    if (find == FindState.finding) find = FindState.idle;
  }

  void _findEnd(FindState s) {
    _findTimer?.cancel();
    _findTimer = null;
    find = s;
    _changed();
  }

  Future<void> _findTick() async {
    if (_findBusy || find != FindState.finding) return;
    _findBusy = true;
    final run = _findRun;
    bool stale() => _dead || run != _findRun || find != FindState.finding;
    try {
      await robot.readPhoneNet();
      if (stale()) return;
      final cands = <String>{};
      final ssid = targetSsid;

      // 1) 热点又回来了？那就是没连上，看它自己记的原因
      final l = _link;
      final sent = _sentAt;
      final since = sent == null ? const Duration(days: 1) : DateTime.now().difference(sent);
      if (l != null && l.ready) {
        final lt = lastTry;
        if (lt != null && lt['at'] != _prevTryAt && lt['ssid'] == ssid && net?['busy'] == null) {
          if (lt['ok'] == false) {
            failText = tryText(lt);
            _findEnd(FindState.failed);
            return;
          }
          // 它说连上了、手机还问得到它：地址它自己给了
          final ip4 = _str(lt['ip4'])?.split('/').first;
          if (ip4 != null && _ipv4.hasMatch(ip4)) cands.add(ip4);
        }
      } else if (l != null && l.ip != null && _hotspotAt != null && l.ip != _hotspotAt) {
        // 用的是 Robot 那条连接，它已经跟着蓝牙报的新地址走了（还没登录所以不 ready）：
        // 不是热点回来了，这个地址就是候选
        cands.add(l.ip!);
      } else if (l != null && l.ip != null && since > const Duration(seconds: 8)) {
        if (l.status == 'login') {
          failText = '没连上「${ssid ?? '这个 WiFi'}」。登录后能看到原因';
          _findEnd(FindState.failed);
          return;
        }
        // 热点地址又通了：不等它 10 秒一次的重连，马上接回去看原因
        if (l.status != 'connecting' && await _open8000(l.ip!, const Duration(milliseconds: 1200))) {
          if (stale()) return;
          unawaited(l.open(force: true));
        }
      }
      if (stale()) return;

      // 2) 按名字找（.local），再试记住的地址；蓝牙连着的话直接问它
      final host = _hostname;
      if (host != null) {
        for (final ips in await Future.wait([_lookup('$host.local'), _lookup(host)])) {
          cands.addAll(ips);
        }
      }
      // 记住的地址不一定还是它（家里可能有别的 microduck 占了这个地址）：通了也只让用户点着确认
      final maybe = <String>{};
      final known = _sameAsCurrent ? robot.current?.ip : null;
      if (robot.bleConnected &&
          _sameAsCurrent &&
          (_lastBle == null || DateTime.now().difference(_lastBle!) > const Duration(seconds: 10))) {
        _lastBle = DateTime.now();
        await robot.refreshNet();
        final v = _str(robot.netStatus?['ip4'])?.split('/').first;
        if (robot.robotOnWifi && v != null && _ipv4.hasMatch(v)) cands.add(v);
      }
      if (stale()) return;
      cands.remove('0.0.0.0');
      // 手机已经回到别的网络时，热点那个地址不算（留在热点上时它还是热点）
      final at = _hotspotAt ?? l?.ip;
      if (at != null) cands.remove(at);
      if (known != null && known != at && !cands.contains(known)) {
        if (await isStudio(known, t: const Duration(seconds: 2))) maybe.add(known);
        if (stale()) return;
      }
      for (final c in cands) {
        if (await isStudio(c, t: const Duration(seconds: 2))) {
          if (stale()) return;
          foundIp = c;
          _findEnd(FindState.found);
          return;
        }
        if (stale()) return;
      }

      // 3) 名字找不到（安卓上常见）：把手机所在的网段扫一遍，看谁开着 Studio
      if (_lastSweep == null || DateTime.now().difference(_lastSweep!) > const Duration(seconds: 10)) {
        String? me;
        try {
          me = await NetworkInfo().getWifiIP();
        } catch (_) {}
        if (stale()) return;
        if (me != null && _ipv4.hasMatch(me) && _private(me) && (at == null || _net24(me) != _net24(at))) {
          final hits = await _sweep(me, stale);
          if (stale()) return;
          _lastSweep = DateTime.now();
          maybe.addAll(hits);
        }
      }
      // 扫出来的、记住的地址：认不出是不是刚配的那只（不登录问不到名字），列出来让用户点着确认。
      // 但接着找：刚配的那只可能还在连 WiFi，它自己报的地址（热点 last_try / 名字 / 蓝牙）一出现就直接接上。
      if (maybe.isNotEmpty) foundMany = {...foundMany, ...maybe}.toList();

      final t0 = findStart;
      if (t0 != null && DateTime.now().difference(t0) > findGiveUp) {
        _findEnd(foundMany.isEmpty ? FindState.timeout : FindState.many);
        return;
      }
      _changed();
    } catch (_) {
      // 这一轮没看成，下一轮再看
    } finally {
      _findBusy = false;
    }
  }

  static String _net24(String ip) => ip.substring(0, ip.lastIndexOf('.'));

  /// 只在家用的内网地址上找（别去扫公网）
  static bool _private(String ip) {
    final p = ip.split('.').map(int.tryParse).toList();
    if (p.length != 4 || p.any((e) => e == null || e < 0 || e > 255)) return false;
    return p[0] == 10 || (p[0] == 172 && p[1]! >= 16 && p[1]! <= 31) || (p[0] == 192 && p[1] == 168);
  }

  static Future<List<String>> _lookup(String host) async {
    try {
      final r = await InternetAddress.lookup(host, type: InternetAddressType.IPv4)
          .timeout(const Duration(seconds: 3));
      return r.map((a) => a.address).toList();
    } catch (_) {
      return const [];
    }
  }

  static Future<bool> _open8000(String ip, Duration t) async {
    try {
      final s = await Socket.connect(ip, 8000, timeout: t);
      s.destroy();
      return true;
    } catch (_) {
      return false;
    }
  }

  /// 把 me 所在的 /24 扫一遍：谁的 8000 端口开着、而且回话像 Studio。
  static Future<List<String>> _sweep(String me, bool Function() stale) async {
    final base = _net24(me);
    final open = <String>[];
    final hosts = [
      for (var i = 1; i < 255; i++)
        if ('$base.$i' != me) '$base.$i',
    ];
    for (var i = 0; i < hosts.length; i += 32) {
      if (stale()) return const [];
      final batch = hosts.sublist(i, i + 32 > hosts.length ? hosts.length : i + 32);
      final ok = await Future.wait(batch.map((h) => _open8000(h, const Duration(milliseconds: 400))));
      for (var k = 0; k < batch.length; k++) {
        if (ok[k]) open.add(batch[k]);
      }
    }
    final out = <String>[];
    for (final h in open) {
      if (stale()) return const [];
      if (await isStudio(h, t: const Duration(seconds: 2))) out.add(h);
    }
    return out;
  }

  /// 这个地址上是 microduck 的 Studio 吗：GET /healthz 回 {ok:true, version…}，或者 /api/session 回它那种 JSON。
  /// 不带登录、只读。
  static Future<bool> isStudio(String ip, {Duration t = const Duration(seconds: 3)}) async {
    final client = HttpClient()..connectionTimeout = t;
    try {
      for (final path in const ['/healthz', '/api/session']) {
        try {
          final req = await client.getUrl(Uri.parse('http://$ip:8000$path')).timeout(t);
          req.followRedirects = false;
          req.headers.set('Origin', 'http://$ip:8000');
          req.headers.set('Accept', 'application/json');
          final res = await req.close().timeout(t);
          final text = await res.transform(utf8.decoder).join().timeout(t);
          final b = jsonDecode(text);
          if (b is Map) {
            if (path == '/healthz' && b['ok'] == true && b.containsKey('version')) return true;
            if (path == '/api/session' && (b.containsKey('csrf') || b.containsKey('has_password'))) return true;
          }
        } on SocketException {
          return false; // 连都连不上，不用再试第二个
        } on TimeoutException {
          return false;
        } catch (_) {}
      }
      return false;
    } finally {
      client.close(force: true);
    }
  }

  /// 找到新地址了（或者用户选了「先用热点」）：让整个 App 改用这个地址连它。
  /// 在热点上登录过的话把登录带过去；带不过去就照常显示「要登录」。连不上抛 QError('wifi')。
  Future<void> adopt(String ip) async {
    final cookie = _cookie ?? _link?.cookie;
    stopFind();
    await robot.connectWifi(ip, host: who);
    await detach();
    final s = robot.studio;
    if (cookie == null) return;
    // connectWifi 可能是画面通道先通了就回来的：等 Studio 那边有个结果
    final w0 = DateTime.now();
    while (DateTime.now().difference(w0) < const Duration(seconds: 3) && s.ip == ip && !s.ready && s.status != 'login') {
      await Future<void>.delayed(const Duration(milliseconds: 200));
    }
    if (s.ip == ip && s.status == 'login') {
      s.cookie = cookie;
      await s.open(force: true);
      final t0 = DateTime.now();
      while (DateTime.now().difference(t0) < const Duration(seconds: 4) && s.status == 'connecting') {
        await Future<void>.delayed(const Duration(milliseconds: 200));
      }
      if (s.ip != ip) return;
      if (s.ready) {
        s.onCookie?.call(cookie); // 这个登录在新地址上也认：记住
      } else if (s.cookie == cookie) {
        s.cookie = null;
      }
    }
  }

  @override
  void dispose() {
    _dead = true;
    _findTimer?.cancel();
    if (shared) robot.removeListener(_changed);
    final own = _own;
    _own = null;
    _link = null;
    if (own != null) {
      own.onChange = null;
      own.close();
    }
    super.dispose();
  }
}
