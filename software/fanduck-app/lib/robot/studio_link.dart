import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'errors.dart';

class StudioResponse {
  final int status;
  final dynamic body;
  StudioResponse(this.status, this.body);
  bool get ok => status >= 200 && status < 300;
  String? get error => body is Map ? (body['error'] as String?) : null;
}

/// Studio 上下载下来的一个文件（诊断包、备份等）。
class StudioFile {
  final Uint8List bytes;

  /// 响应头 Content-Disposition 里的文件名；没有就是 null
  final String? filename;
  final String? contentType;
  StudioFile(this.bytes, this.filename, this.contentType);
}

class _View {
  final int id;
  String route;
  bool pad;
  _View(this.id, this.route, this.pad);
}

/// 鸭子上的 Studio（网页中控，8000 端口）。原生 App 自己带 Host / Origin（Studio 只认从自己地址来的请求）。
/// 约定照 microduck-replica software/studio：/api/session 拿 csrf（401 = 要登录），/api/login 登录（cookie），
/// 改动类请求带 X-CSRF；WebSocket /ws 每秒发 hb，Studio 推 state（10 Hz）、result（命令回执），
/// 还有 pad / servo / imu / tune / commit / log 这些帧（推哪些看心跳里的 route、pad_visible）。
class StudioLink {
  String? _ip;
  String? get ip => _ip;

  /// 换了一台（地址变了）：探测结果和收到的帧都作废
  set ip(String? v) {
    if (v == _ip) return;
    _ip = v;
    _has.clear();
    _probing.clear();
    _clearFrames();
  }

  String? cookie;
  String? csrf;
  WebSocket? _ws;
  Timer? _hb, _retry;
  int _seq = 0, _id = 1;
  final Map<String, Completer<dynamic>> _pending = {};

  /// off / connecting / login / ready / refused / unreachable
  String status = 'off';

  /// 这一条 WebSocket 连接的编号（Studio 的网页手柄按连接记方向盘）
  String? connId;
  Map<String, dynamic>? state;
  bool? hasPassword;
  String? version;

  /// 它自己报的名字（duck-98d6，按主板序列号算的，不会变），登录以后才有。
  /// 地址会换主人，这个不会：Robot 靠它认出「这个地址上现在是哪只」。
  String? duckLabel;

  /// 每次连 / 断都加一：换了一只以后，原来那只迟到的回话不能算到新的这只头上
  int _gen = 0;

  void _whois(dynamic duck) {
    final l = duck is Map ? duck['label']?.toString().trim() : null;
    if (l != null && l.isNotEmpty) duckLabel = l;
  }
  DateTime _lastEmit = DateTime.fromMillisecondsSinceEpoch(0);
  Timer? _emitLater;

  // ---------- 心跳里带的「现在在哪一页」
  // Studio 按它决定推哪些帧：route 是网页地址去掉 # 的那一段（'/'、'/pad'、'/servos'、'/imu'、'/settings'），
  // '/servos' 才推 servo 帧，'/'、'/pad'、'/settings' 才推 tune 帧；pad_visible 为真时 pad 帧 10 Hz，否则 1 Hz。
  // route 只影响推送和「有没有人在看舵机页」的计数，不会接管舵机总线。
  String _route = '/';
  bool _padVisible = false;
  final List<_View> _views = [];
  int _viewId = 0;
  void Function()? _sendHb;
  bool _hbQueued = false;

  /// 现在心跳里带的 route / pad_visible
  String get route => _views.isEmpty ? _route : _views.last.route;
  bool get padVisible => _views.isEmpty ? _padVisible : _views.last.pad;

  /// App 在不在前台（Robot 按 App 生命周期设）。切到后台时心跳报 visible:false、route 回 '/'、pad_visible 关，
  /// Studio 就不再按「有人在看舵机 / 手柄」加快推送；回到前台按页面原样恢复。
  bool _visible = true;
  bool get visible => _visible;
  set visible(bool v) {
    if (v == _visible) return;
    _visible = v;
    _hbSoon();
  }

  static String _normRoute(String r) {
    r = r.trim();
    while (r.startsWith('#')) {
      r = r.substring(1);
    }
    if (r.isEmpty) return '/';
    return r.startsWith('/') ? r : '/$r';
  }

  /// 改心跳里的 route（不带 #）。页面 initState 里设，dispose 里设回 '/'。
  void setRoute(String route) {
    final v = _normRoute(route);
    if (_views.isEmpty) {
      _route = v;
    } else {
      _views.last.route = v;
    }
    _hbSoon();
  }

  /// 手柄那一块在不在屏幕上（在：pad 帧 10 Hz）。页面 initState 里设 true，dispose 里设回 false。
  void setPadVisible(bool v) {
    if (_views.isEmpty) {
      _padVisible = v;
    } else {
      _views.last.pad = v;
    }
    _hbSoon();
  }

  /// 页面一层盖一层时用这一对（比 setRoute / setPadVisible 稳）：进页面 enterView，离开 leaveView。
  /// 心跳带的是最上面那一层的；上面的页面关了，自动回到下面那一层的，都关了回到 '/'、false。
  int enterView({String route = '/', bool padVisible = false}) {
    final id = ++_viewId;
    _views.add(_View(id, _normRoute(route), padVisible));
    _hbSoon();
    return id;
  }

  void leaveView(int token) {
    _views.removeWhere((v) => v.id == token);
    _hbSoon();
  }

  /// 页面换了：不等下一秒，马上补一个心跳（同一拍里改几次只发一个）
  void _hbSoon() {
    if (_hbQueued) return;
    _hbQueued = true;
    scheduleMicrotask(() {
      _hbQueued = false;
      _sendHb?.call();
    });
  }

  // ---------- Studio 推过来的帧（state / result 以外的）
  /// 每种帧最新的一条，按 t 取：lastFrame['pad'] / ['servo'] / ['imu'] / ['tune'] / ['commit'] / ['log'] …
  /// 没收到过就没有这个键（这台的 Studio 不推，或者 route 不对）。连接断了清空。
  final Map<String, Map<String, dynamic>> lastFrame = {};
  final Map<String, DateTime> lastFrameAt = {};

  /// pad 帧合并后的整份快照：10 Hz 的 pad 帧会省掉 motion 里的长列表（skills / actions / combos / sounds，
  /// 带 lists_same:true），这里沿用上一份。没收到过 pad 帧是 null。
  Map<String, dynamic>? padSnapshot;

  final _frames = StreamController<Map<String, dynamic>>.broadcast();

  /// 收到的每一条消息（result 除外，state 也在里面），要看进度（commit、log）的页面自己听。
  Stream<Map<String, dynamic>> get frames => _frames.stream;

  void _clearFrames() {
    lastFrame.clear();
    lastFrameAt.clear();
    padSnapshot = null;
    _emitLater?.cancel();
    _emitLater = null;
  }

  void _mergePad(Map<String, dynamic> m) {
    final prev = padSnapshot;
    final next = Map<String, dynamic>.from(m);
    if (prev != null && m['lists_same'] == true) {
      final pm = prev['motion'], nm = next['motion'];
      if (pm is Map && nm is Map) {
        next['motion'] = <String, dynamic>{
          ...Map<String, dynamic>.from(pm),
          ...Map<String, dynamic>.from(nm),
        };
      } else if (pm is Map && nm == null) {
        next['motion'] = pm;
      }
    }
    padSnapshot = next;
  }

  /// 帧来了让界面重画，一秒最多 10 次（最后一帧不会丢：间隔内来的攒到间隔结束再通知一次）
  void _frameChanged() {
    final wait = 100 - DateTime.now().difference(_lastEmit).inMilliseconds;
    if (wait <= 0) {
      _lastEmit = DateTime.now();
      onChange?.call();
    } else {
      _emitLater ??= Timer(Duration(milliseconds: wait), () {
        _emitLater = null;
        _lastEmit = DateTime.now();
        onChange?.call();
      });
    }
  }

  void Function()? onChange;
  void Function(String cookie)? onCookie;

  String get _origin => 'http://$ip:8000';
  bool get ready => _ws != null && status == 'ready';

  void _set(String s) {
    status = s;
    onChange?.call();
  }

  Future<StudioResponse> fetch(
    String path, {
    String method = 'GET',
    Object? json,
    Uint8List? bytes,
    String? contentType,
    Duration timeout = const Duration(seconds: 15),
  }) async {
    final at = ip;
    if (at == null) throw QError('not_connected');
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 5);
    try {
      final req = await client
          .openUrl(method, Uri.parse('$_origin$path'))
          .timeout(timeout);
      req.headers.set('Origin', _origin);
      req.headers.set('Accept', 'application/json');
      if (cookie != null) req.headers.set('Cookie', cookie!);
      if (csrf != null) req.headers.set('X-CSRF', csrf!);
      if (json != null) {
        req.headers.contentType = ContentType.json;
        req.add(utf8.encode(jsonEncode(json)));
      } else if (bytes != null) {
        req.headers.set(
          'Content-Type',
          contentType ?? 'application/octet-stream',
        );
        req.contentLength = bytes.length;
        req.add(bytes);
      }
      final res = await req.close().timeout(timeout);
      // 自己拆 Set-Cookie（不用 res.cookies：遇到不认识的属性会抛错）。记住 30 天的登录就靠它
      for (final raw in res.headers[HttpHeaders.setCookieHeader] ?? const <String>[]) {
        final kv = raw.split(';').first.trim();
        final eq = kv.indexOf('=');
        if (at == ip && eq > 0 && eq < kv.length - 1) {
          cookie = kv;
          onCookie?.call(kv);
        }
      }
      final text = await res.transform(utf8.decoder).join().timeout(timeout);
      dynamic body;
      try {
        body = jsonDecode(text);
      } catch (_) {
        body = text;
      }
      if (at != ip) throw QError('superseded'); // 等回话的时候换了一只
      return StudioResponse(res.statusCode, body);
    } on TimeoutException {
      throw QError('studio', '它没回应，等几秒再试');
    } on SocketException {
      throw QError('studio', '连不上它，看看手机和它是不是同一个 WiFi');
    } on HttpException {
      throw QError('studio', '刚断了一下，再试一次');
    } finally {
      client.close();
    }
  }

  /// 这个地址上是不是主机名叫 [host] 的那只。不用登录：它只认自己的主机名，别的一律回 421。没问到是 null
  Future<bool?> isHost(String host, [String? where]) async {
    final at = where ?? ip;
    if (at == null) return null;
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 3);
    try {
      final req = await client.getUrl(Uri.parse('http://$at:8000/healthz')).timeout(const Duration(seconds: 3));
      req.headers.set('Host', '$host:8000');
      final res = await req.close().timeout(const Duration(seconds: 3));
      return switch (res.statusCode) {
        200 => true,
        421 => false,
        _ => null,
      };
    } catch (_) {
      return null;
    } finally {
      client.close(force: true);
    }
  }

  // ---------- 这台的 Studio 有没有某个接口（版本不确定，运行时探）
  final Map<String, bool> _has = {};
  final Map<String, Future<bool>> _probing = {};

  /// 探过的结果：true 有、false 没有、null 还没探到（没探过，或者当时网络不通）
  bool? known(String path) => _has[path];

  /// 这台的 Studio 有没有这些接口（老版本没有）：null = 还不知道
  bool? get hasAsr => _has['/api/asr'];
  bool? get hasMaintenance => _has['/api/maintenance'];
  bool? get hasMicrophone => _has['/api/microphone'];
  /// 新版 Studio 能改摄像头安装角度（mediad --rotate）：改了以后追激光、认东西和所有手机、网页的画面一起变
  bool? get hasCameraMount => _has['/api/camera/mount'];

  /// 只收 POST 的接口。Studio 最后挂着一个兜底的静态文件目录（Mount "/"），所以：
  /// GET 一个只收 POST 的接口会落到静态目录、回 404，看起来跟「没有」一样；
  /// 这些接口改用不带 cookie / Origin / CSRF 的空 POST 探：有这个接口先查登录、回 401 / 403，什么都不做；
  /// 没有的话静态目录回 405（或 404）。
  static const postOnly = {'/api/ssh', '/api/asr', '/api/sensors/power'};

  /// 这台的 Studio 有没有 path 这个接口。不带登录 cookie 发一次请求、不读正文：接口不存在回 404（只收 POST 的回 405），
  /// 存在回 401 / 403 / 200。不带 cookie 是为了不触发任何事。
  /// 不要拿它探 /api/diag：网页没设密码的 Studio 不查登录，GET 一次就真的打一个诊断包。
  /// 结果按地址记着（换一台清掉，重新连上时在后台重探一遍）；网络不通没探到返回 false 但不记，下次再探。
  Future<bool> has(String path, {bool refresh = false}) {
    final k = _has[path];
    if (k != null && !refresh) return Future.value(k);
    return _probing[path] ??= _probe(path).whenComplete(() {
      // 不能写成 => remove(...)：那会把这个 Future 自己交回去等，永远等不完
      _probing.remove(path);
    });
  }

  Future<bool> _probe(String path) async {
    final at = _ip;
    if (at == null) return false;
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 5);
    try {
      final post = postOnly.contains(path);
      final uri = Uri.parse('http://$at:8000$path');
      final req = await (post ? client.postUrl(uri) : client.getUrl(uri))
          .timeout(const Duration(seconds: 5));
      req.followRedirects = false;
      if (post) {
        // 不带 Origin：有这个接口的话在查登录 / 来源那一步就回掉，不会往下走
        req.contentLength = 0;
      } else {
        req.headers.set('Origin', 'http://$at:8000');
      }
      req.headers.set('Accept', 'application/json');
      final res = await req.close().timeout(const Duration(seconds: 5));
      final ok = res.statusCode != 404 && !(post && res.statusCode == 405);
      if (_ip == at) {
        final changed = _has[path] != ok;
        _has[path] = ok;
        if (changed) onChange?.call();
      }
      return ok;
    } catch (_) {
      return _ip == at ? (_has[path] ?? false) : false;
    } finally {
      client.close(force: true);
    }
  }

  /// 连上时探一遍界面最常用的几个（按住说话、安全关机、麦克风页、摄像头角度）
  Future<void> probeFeatures() async {
    await Future.wait([
      has('/api/asr', refresh: true),
      has('/api/maintenance', refresh: true),
      has('/api/microphone', refresh: true),
      has('/api/camera/mount', refresh: true),
    ]);
    onChange?.call();
  }

  /// 读登录状态。返回 true = 已登录。
  Future<bool> session() async {
    final r = await fetch('/api/session');
    if (r.status == 401) {
      hasPassword = r.body is Map ? r.body['has_password'] as bool? : null;
      _set('login');
      return false;
    }
    if (!r.ok || r.body is! Map) {
      _set('unreachable');
      throw QError('studio', '连不上它，等一会儿再试');
    }
    csrf = r.body['csrf'] as String?;
    version = r.body['version']?.toString();
    _whois(r.body['duck']);
    return true;
  }

  Future<void> login(String password, {bool remember = true}) async {
    final r = await fetch(
      '/api/login',
      method: 'POST',
      json: {'password': password, 'remember': remember},
    );
    if (!r.ok) {
      // 它回的话里多半已经带着「几秒后再试」，没带才补上
      final wait = r.body is Map ? r.body['wait'] : null;
      final why = r.error ?? '密码不对，再试一次';
      throw QError(
        'studio',
        wait is num && wait > 0 && !why.contains('秒') ? '$why（${wait.ceil()} 秒后再试）' : why,
      );
    }
    await session();
    await open(force: true);
  }

  Future<void> logout() async {
    final at = ip;
    try {
      await fetch('/api/logout', method: 'POST', json: {});
    } catch (_) {}
    if (at != ip) return;
    cookie = null;
    csrf = null;
    onCookie?.call('');
    await close();
    _set('login');
  }

  DateTime _lastMsg = DateTime.fromMillisecondsSinceEpoch(0);

  /// App 回到前台：正等着重试的话现在就连。看着还连着的，等 2.5 秒看有没有新消息
  /// （正常每秒好几条）；没有就是在后台时断了、手机没发现，换一条新连接。
  Future<void> wake() async {
    if (ip == null) return;
    final ws = _ws;
    if (ws == null) {
      if (_retry?.isActive != true) return; // 正在连，或者在等登录
      await open();
      return;
    }
    final t0 = DateTime.now();
    await Future<void>.delayed(const Duration(milliseconds: 2500));
    if (!_visible || _lastMsg.isAfter(t0)) return;
    await _replace(ws);
  }

  /// 在前台时这么多秒一个字都没收到，就当断了：鸭子突然断电、WiFi 断开时手机这头不会报错，
  /// 而它平时一秒至少来一条
  static int quietLimit = 6;
  int _quiet = 0;

  /// 对方多半早就不在了：不等它回应关闭，换一条新的
  Future<void> _replace(WebSocket ws) async {
    if (_ws != ws) return;
    _ws = null;
    _cutPending();
    unawaited(ws.close().then((_) {}, onError: (_) {}));
    await open();
  }

  /// 还在等回执的：马上告诉它们断了，不用等到超时
  void _cutPending() {
    for (final w in _pending.values) {
      if (!w.isCompleted) w.completeError(QError('cut'));
    }
    _pending.clear();
    _rawIds.clear();
  }

  Future<void> open({bool force = false}) async {
    if (ip == null) return;
    if (_ws != null && !force) return;
    final gen = ++_gen;
    final old = _ws;
    _ws = null;
    try {
      await old?.close();
    } catch (_) {}
    if (gen != _gen) return;
    _retry?.cancel();
    _clearFrames();
    if (force || status != 'login') _set('connecting'); // 要登录时每 10 秒自己再试一次，字别跟着闪
    WebSocket ws;
    try {
      ws = await WebSocket.connect(
        'ws://$ip:8000/ws',
        headers: {'Origin': _origin, if (cookie != null) 'Cookie': cookie!},
      ).timeout(const Duration(seconds: 6));
    } catch (_) {
      if (gen != _gen) return;
      // WebSocket 被拒时用 HTTP 问一次：401 = 它在、要登录（要登录的状态别被「连不上」盖掉）
      var login = false;
      try {
        login = !(await session());
      } catch (_) {}
      if (gen != _gen) return;
      if (!login) _set('unreachable');
      _retry = Timer(const Duration(seconds: 10), () => open());
      return;
    }
    if (gen != _gen) {
      unawaited(ws.close().then((_) {}, onError: (_) {})); // 等的时候换了一只：这条没人要了
      return;
    }
    _ws = ws;
    connId = '${DateTime.now().microsecondsSinceEpoch}';
    _hb?.cancel();
    // route 照 Studio 网页发的写法：不带 #（Studio 拿它和 '/'、'/pad'、'/servos'、'/imu' 比）
    void hb() {
      if (ws.readyState == WebSocket.open) {
        ws.add(
          jsonEncode({
            't': 'hb',
            'seq': ++_seq,
            'visible': _visible,
            'route': _visible ? route : '/',
            'pad_visible': _visible && padVisible,
          }),
        );
      }
    }

    _sendHb = hb;
    hb();
    _quiet = 0;
    _hb = Timer.periodic(const Duration(seconds: 1), (_) {
      hb();
      if (_ws != ws || !_visible) {
        _quiet = 0;
      } else if (++_quiet > quietLimit) {
        _replace(ws);
      }
    });
    session().catchError((_) => false);
    // 重新连上：常用的三个和之前探过的接口在后台再探一遍（microduck 的软件可能刚升级过，上次也可能没探到）
    probeFeatures();
    for (final p in _has.keys.toList()) {
      has(p, refresh: true);
    }
    ws.listen(
      (data) {
        if (_ws != ws) return;
        _lastMsg = DateTime.now();
        _quiet = 0;
        Map<String, dynamic> m;
        try {
          m = jsonDecode(data as String) as Map<String, dynamic>;
        } catch (_) {
          return;
        }
        final t = m['t'];
        if (t == 'result') {
          final id = m['id']?.toString();
          final w = _pending.remove(id);
          final raw = _rawIds.remove(id);
          if (w != null && !w.isCompleted) {
            if (raw) {
              w.complete(m);
            } else if (m['ok'] == true) {
              w.complete(m['data']);
            } else {
              w.completeError(
                QError('refused', m['reason']?.toString() ?? '没做成'),
              );
            }
          }
          return;
        }
        if (t == 'hello') {
          lastFrame['hello'] = m;
          lastFrameAt['hello'] = DateTime.now();
          _whois(m['duck']);
          _set('ready');
        } else if (t == 'state') {
          // 上手清单没变时 Studio 不每帧带（onboarding_same:true）：沿用上一份
          if (m['onboarding_same'] == true && !m.containsKey('onboarding')) {
            final old = state?['onboarding'];
            if (old != null) m['onboarding'] = old;
          }
          state = m;
          if (status != 'ready') status = 'ready';
          final now = DateTime.now();
          if (now.difference(_lastEmit).inMilliseconds > 900) {
            _lastEmit = now;
            onChange?.call();
          }
        } else if (t is String && t != 'hb') {
          // pad / servo / imu / tune / commit / log，以及以后新加的
          lastFrame[t] = m;
          lastFrameAt[t] = DateTime.now();
          if (t == 'pad') _mergePad(m);
          _frameChanged();
        }
        if (_frames.hasListener) _frames.add(m);
      },
      onDone: () {
        if (_ws != ws) return;
        _ws = null;
        _hb?.cancel();
        _sendHb = null;
        _cutPending();
        _clearFrames();
        final code = ws.closeCode;
        if (code == 4401) {
          _set('login');
          return;
        }
        _set(code == 4403 ? 'refused' : 'off');
        _retry = Timer(const Duration(seconds: 10), () => open());
      },
      onError: (_) {},
    );
  }

  /// 换一只：断开，这一只的登录、版本、有哪些接口全忘掉
  void leave() {
    _gen++;
    _retry?.cancel();
    _hb?.cancel();
    _sendHb = null;
    final ws = _ws;
    _ws = null;
    if (ws != null) unawaited(ws.close().then((_) {}, onError: (_) {}));
    for (final w in _pending.values) {
      if (!w.isCompleted) w.completeError(QError('superseded'));
    }
    _pending.clear();
    _rawIds.clear();
    state = null;
    cookie = null;
    csrf = null;
    hasPassword = null;
    version = null;
    duckLabel = null;
    connId = null;
    ip = null;
    _set('off');
  }

  Future<void> close() async {
    _gen++;
    _retry?.cancel();
    _hb?.cancel();
    _sendHb = null;
    final ws = _ws;
    _ws = null;
    try {
      await ws?.close();
    } catch (_) {}
    state = null;
    _clearFrames();
    if (status != 'login') _set('off');
  }

  final Set<String> _rawIds = {};

  /// 和 cmd 一样发，但把整条回执原样给回来（{t:'result', id, ok, reason, data}），ok:false 也不抛错：
  /// 被拒时还要读 data 的地方用（比如 calib.op 没准备好时 data 里的 readiness）。
  Future<Map<String, dynamic>> cmdRaw(
    String name, [
    Map<String, dynamic>? args,
    Duration timeout = const Duration(seconds: 15),
  ]) async {
    final r = await _send(name, args, timeout, raw: true);
    return Map<String, dynamic>.from(r as Map);
  }

  Future<dynamic> cmd(
    String name, [
    Map<String, dynamic>? args,
    Duration timeout = const Duration(seconds: 15),
  ]) => _send(name, args, timeout);

  Future<dynamic> _send(
    String name,
    Map<String, dynamic>? args,
    Duration timeout, {
    bool raw = false,
  }) {
    if (!ready)
      return Future.error(
        QError(status == 'login' ? 'login' : 'not_connected'),
      );
    final id = 'q${_id++}';
    final c = Completer<dynamic>();
    _pending[id] = c;
    if (raw) _rawIds.add(id);
    _ws!.add(
      jsonEncode({'t': 'cmd', 'id': id, 'name': name, 'args': args ?? {}}),
    );
    return c.future.timeout(
      timeout,
      onTimeout: () {
        _pending.remove(id);
        _rawIds.remove(id);
        throw QError('timeout');
      },
    );
  }

  /// GET/POST 一个要登录的 /api 接口；返回 body，出错抛 QError。
  Future<dynamic> api(
    String path, {
    Object? json,
    String method = 'GET',
    Duration timeout = const Duration(seconds: 20),
  }) async {
    if (csrf == null && cookie != null) {
      final at = ip;
      try {
        await session();
      } catch (_) {}
      if (at != ip) throw QError('superseded');
    }
    final r = await fetch(
      path,
      method: json != null ? 'POST' : method,
      json: json,
      timeout: timeout,
    );
    if (r.status == 401) {
      _set('login');
      throw QError('login');
    }
    if (!r.ok || (r.body is Map && r.body['ok'] == false)) {
      throw QError('studio', r.error ?? '没做成，再试一次');
    }
    return r.body;
  }

  /// 传一个文件给 Studio（POST 原始字节，带 cookie、Origin、X-CSRF，和 api() 发 JSON 时一样）。
  /// pathWithQuery 例：'/api/models/import?filename=a.zip&name=xx'（参数自己用 Uri.encodeQueryComponent 编码）。
  /// 返回 body；401 抛 QError('login')，别的失败抛 QError('studio', Studio 给的原话)。
  Future<dynamic> upload(
    String pathWithQuery,
    Uint8List bytes, {
    String contentType = 'application/octet-stream',
    Duration timeout = const Duration(seconds: 120),
  }) async {
    if (csrf == null && cookie != null) {
      final at = ip;
      try {
        await session();
      } catch (_) {}
      if (at != ip) throw QError('superseded');
    }
    final r = await fetch(
      pathWithQuery,
      method: 'POST',
      bytes: bytes,
      contentType: contentType,
      timeout: timeout,
    );
    if (r.status == 401) {
      _set('login');
      throw QError('login');
    }
    if (!r.ok || (r.body is Map && r.body['ok'] == false)) {
      throw QError('studio', r.error ?? '没做成，再试一次');
    }
    return r.body;
  }

  /// 从 Studio 下载一个文件（GET，带登录 cookie），原始字节。401 抛 QError('login')，别的失败抛 QError('studio', …)。
  Future<Uint8List> download(
    String path, {
    Duration timeout = const Duration(seconds: 60),
  }) async => (await downloadFile(path, timeout: timeout)).bytes;

  /// 同 download，另外带回文件名（Content-Disposition）和类型。
  Future<StudioFile> downloadFile(
    String path, {
    Duration timeout = const Duration(seconds: 60),
  }) async {
    if (ip == null) throw QError('not_connected');
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 5);
    try {
      final req = await client
          .getUrl(Uri.parse('$_origin$path'))
          .timeout(const Duration(seconds: 15));
      req.headers.set('Origin', _origin);
      if (cookie != null) req.headers.set('Cookie', cookie!);
      if (csrf != null) req.headers.set('X-CSRF', csrf!);
      final res = await req.close().timeout(timeout);
      final b = BytesBuilder(copy: false);
      await res.forEach(b.add).timeout(timeout);
      final bytes = b.takeBytes();
      if (res.statusCode == 401) {
        _set('login');
        throw QError('login');
      }
      if (res.statusCode < 200 || res.statusCode >= 300) {
        String? err;
        try {
          final j = jsonDecode(utf8.decode(bytes));
          if (j is Map) err = j['error']?.toString();
        } catch (_) {}
        throw QError(res.statusCode == 404 ? 'missing' : 'studio', err ?? '没做成，再试一次');
      }
      String? name;
      final cd = res.headers.value('content-disposition');
      if (cd != null) {
        final star = RegExp(r"filename\*\s*=\s*[^']*'[^']*'([^;]+)", caseSensitive: false).firstMatch(cd);
        final plain = RegExp(r'filename\s*=\s*"?([^";]+)"?', caseSensitive: false).firstMatch(cd);
        try {
          name = star != null ? Uri.decodeComponent(star.group(1)!.trim()) : plain?.group(1)?.trim();
        } catch (_) {
          name = plain?.group(1)?.trim();
        }
      }
      return StudioFile(bytes, name, res.headers.value('content-type')?.split(';').first.trim());
    } on TimeoutException {
      throw QError('studio', '它没回应，等几秒再试');
    } on SocketException {
      throw QError('studio', '连不上它，看看手机和它是不是同一个 WiFi');
    } on HttpException {
      throw QError('studio', '下载到一半断了，再试一次');
    } finally {
      client.close(force: true);
    }
  }
}
