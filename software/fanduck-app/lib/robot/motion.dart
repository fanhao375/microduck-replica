// 负责的任务：act1（录一段动作、一键重放、灵动）。界面在 lib/ui/func_record.dart。
import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/widgets.dart';

import 'errors.dart';
import 'robot.dart';

/// 会话开着的几种状态（Studio motion_studio.state）
const _liveStates = {'recording', 'record_paused', 'playing', 'play_paused', 'idle_motion'};

/// 0:12.4 这种写法（照 Studio 网页的 motionTime：分:秒.十分之一秒）
String motionTime(num? seconds) {
  final v = seconds == null || !seconds.isFinite ? 0 : seconds;
  final ticks = math.max(0, (v * 10).round());
  return '${ticks ~/ 600}:${((ticks % 600) / 10).toStringAsFixed(1).padLeft(4, '0')}';
}

/// 存在 microduck 上的一段动作
class MotionClip {
  final String id, name;
  final double seconds;
  const MotionClip(this.id, this.name, this.seconds);
}

/// 录完还没保存的那一段
class MotionDraft {
  final double? seconds;

  /// Studio 说的结束原因（原话），比如「已达到 60 秒上限，尚未保存」
  final String? reason;
  const MotionDraft(this.seconds, this.reason);
}

/// 界面上哪几处算「还在遥控、功能两页」：遥控页上的录制条、功能页上的灵动开关、录一段动作页
enum MotionSpot { remote, actions, page }

enum _Kind {
  rec('录制', 'recording'),
  play('播放', 'playing'),
  idle('灵动', 'idle_motion');

  final String label, state;
  const _Kind(this.label, this.state);
}

/// 「开始录制」之后要回遥控页：底栏那一层（HomeShell）听这个，收到就切到「遥控」。
class TabJump extends ChangeNotifier {
  void go() => notifyListeners();
}

/// robot.dart 选路时用：录制 / 回放 / 灵动的会话开着时，遥控要走 Studio 的 pad.op——
/// 只有经过 Studio 的指令才录得进去，回放、灵动时推摇杆也要经过它才会让出来。
bool motionWantsStudio(Robot r) => MotionService.peek(r)?.sessionLive ?? false;

/// 录一段动作 / 一键重放 / 灵动。全是 Studio 网页手柄里的「动作录制与回放」：
/// pad.op {op:'motion', action:…}（照 microduck-replica software/studio/studio/motion_studio.py、web/motion-studio.js）。
/// 状态看 pad 帧里的 motion_studio（这台的 Studio 没有这一项 = 没有这个功能）。
/// 会话开着时要每 100 毫秒发一次心跳，Studio 超过 0.5 秒没收到就把会话停掉。
/// 这里只在用户点了按钮时才发开始 / 播放 / 保存 / 改名 / 删除；自己会发的只有心跳、
/// 「这个连接在手柄区」（drive open，不拿方向盘、不动）和离开页面时的停止。真机上没有试过。
class MotionService extends ChangeNotifier with WidgetsBindingObserver {
  final Robot robot;
  static final _made = Expando<MotionService>();

  static MotionService of(Robot r) => r.ext<MotionService>((r) => MotionService(r));

  /// 已经建过就给，没建过不建（robot.dart 每次发摇杆都会问）
  static MotionService? peek(Robot r) => _made[r];

  MotionService(this.robot) {
    _made[robot] = this;
    robot.addListener(_sync);
    WidgetsBinding.instance.addObserver(this);
  }

  final goRemote = TabJump();

  // ---------- 会话和心跳
  String? _token; // 正在发心跳的会话
  _Kind _kind = _Kind.rec;
  Timer? _hb, _lostTimer, _leaveTimer;
  int _gen = 0, _hbOut = 0;
  DateTime _hbSent = DateTime.fromMillisecondsSinceEpoch(0);
  DateTime? _lostAt; // 心跳说会话没了，在等下一帧快照说原因
  bool _expectStop = false; // 用户自己点的停止：不用再提示
  final _blocked = <String>{}; // 已经放掉的会话，快照里再出现也不接回来
  double? _playSeconds;

  /// 刚发完开始 / 停止，快照（平时 1 秒一帧）还没跟上时，界面先按回执里的状态画
  String? _hintState;
  bool? _livelyHint;
  DateTime _hintAt = DateTime.fromMillisecondsSinceEpoch(0);

  /// 正在发的操作（按钮转圈、别的按钮先不让点）
  String? pending;

  /// 有会话开着（录制 / 回放 / 灵动），手机在给它发心跳
  bool get sessionLive => _token != null && _lostAt == null;

  // ---------- 快照
  Map<String, dynamic>? _snapKey, _snapVal;

  /// pad 帧里的 motion_studio；Studio 没连上、还没收到、这台没有，都是 null
  Map<String, dynamic>? get snap {
    final pad = robot.padSnapshot;
    if (!identical(pad, _snapKey)) {
      _snapKey = pad;
      final m = pad?['motion_studio'];
      _snapVal = m is Map ? Map<String, dynamic>.from(m) : null;
    }
    return _snapVal;
  }

  DateTime? get _padAt => robot.studio.ready ? robot.lastFrameAt['pad'] : null;

  bool get _hinted {
    if (_hintState == null) return false;
    final at = _padAt;
    return at == null || !at.isAfter(_hintAt.add(const Duration(milliseconds: 250)));
  }

  void _hint(String? state) {
    _hintState = state;
    _hintAt = DateTime.now();
  }

  static double? _d(dynamic v) => v is num && v.isFinite ? v.toDouble() : null;
  static double _since(DateTime t) => DateTime.now().difference(t).inMilliseconds / 1000;

  String get _snapState => snap?['state']?.toString() ?? 'idle';
  bool get _snapMine {
    final o = snap?['owner'];
    return o is Map && o['mine'] == true;
  }

  String? get _snapSession {
    final id = snap?['session_id'];
    return _snapMine && _liveStates.contains(_snapState) && id is String ? id : null;
  }

  /// idle / recording / record_paused / draft / playing / play_paused / idle_motion
  String get state => _hinted ? _hintState! : _snapState;

  bool get running => _liveStates.contains(state);
  bool get recording => state == 'recording' || state == 'record_paused';
  bool get playing => state == 'playing' || state == 'play_paused';

  /// 这次会话 / 草稿是这台手机这条连接的
  bool get mine => _hinted || sessionLive || _snapMine;

  /// 别的页面（电脑上的 Studio 网页、另一台手机）占着动作功能
  bool get other {
    if (_hinted || sessionLive) return false;
    final o = snap?['owner'];
    return o is Map && o['mine'] != true;
  }

  /// 占着的那一方（Studio 给的称呼，比如「电脑 192.168.1.5」）
  String get otherBy {
    final o = snap?['owner'];
    final by = o is Map ? o['by']?.toString() : null;
    return by == null || by.isEmpty ? '另一台设备' : by;
  }

  /// 已经过了多少秒：快照里的数，加上这一帧到现在的时间（平时 1 秒才来一帧）
  double get elapsed {
    final s = state;
    if (s != _snapState) return _liveStates.contains(s) ? math.min(60, _since(_hintAt)) : 0;
    var e = _d(snap?['elapsed_s']) ?? 0;
    final at = _padAt;
    if (at != null && (s == 'recording' || s == 'playing')) e += math.min(1.5, math.max(0, _since(at)));
    if (s == 'recording') return math.min(60, e);
    final total = duration;
    return s == 'playing' && total != null ? math.min(total, e) : e;
  }

  /// 正在回放的那一段有多长；不知道是 null
  double? get duration {
    if (state != _snapState) return _playSeconds;
    final v = _d(snap?['duration_s']);
    return v != null && v > 0 ? v : _playSeconds;
  }

  int? get loop => snap?['loop'] is int && state == _snapState ? snap!['loop'] as int : null;
  int? get loops => snap?['loops'] is int && state == _snapState ? snap!['loops'] as int : null;

  /// 存好的动作；功能用不了时是空的（界面看 [unavailableWhy] 再决定写什么）
  List<MotionClip> get clips {
    final rows = snap?['recordings'];
    if (rows is! List) return const [];
    return [
      for (final x in rows)
        if (x is Map && x['id'] is String)
          MotionClip(x['id'] as String, x['name']?.toString() ?? '', _d(x['duration_s']) ?? 0),
    ];
  }

  MotionDraft? get draft {
    final d = snap?['draft'];
    if (d is! Map) return null;
    final why = d['reason']?.toString();
    return MotionDraft(_d(d['duration_s']), why == null || why.isEmpty ? null : why);
  }

  String? _text(String key) {
    final v = snap?[key]?.toString();
    return v == null || v.isEmpty ? null : v;
  }

  /// Studio 说的原话
  String? get lastResult => _text('last_result');
  String? get serverError => _text('error');
  String? get libraryWarning => _text('library_warning');
  String? get postureLabel {
    final p = snap?['posture_step'];
    final v = p is Map ? p['label']?.toString() : null;
    return v == null || v.isEmpty ? null : v;
  }

  bool get idleRunning => state == 'idle_motion' || (state == _snapState && snap?['idle_running'] == true);
  String? get idleKind {
    if (state != _snapState) return _kind == _Kind.idle ? 'lively' : null;
    final k = snap?['idle_kind'];
    return k?.toString();
  }

  /// 灵动开着（头和嘴的小动作；随乐律动不算）
  bool get livelyOn => _hinted && _livelyHint != null ? _livelyHint! : idleRunning && (idleKind ?? 'lively') == 'lively';

  /// 整个功能现在用不了的原因（一句话）；能用是 null
  String? get unavailableWhy {
    final st = robot.studio;
    if (st.status == 'login') return '要先登录';
    if (!st.ready) return '手机和它要连同一个 WiFi';
    if (robot.padSnapshot == null) return '稍等…';
    if (snap == null) return '更新软件后才有';
    return null;
  }

  String? _blockedBy(String key, String fallback) {
    final u = unavailableWhy;
    if (u != null) return u;
    if (other) return '$otherBy正在用，等它停下';
    final a = snap?[key];
    if (a is! Map || a['ok'] == true) return null;
    final why = a['why']?.toString();
    return why == null || why.isEmpty ? fallback : refusalText(why);
  }

  /// 「开始录制」现在点不了的原因；能点是 null
  String? get recordBlocked => _blockedBy('record_available', '现在还不能录');

  /// 灵动现在开不了的原因；能开是 null
  String? get livelyBlocked => _blockedBy('idle_available', '现在开不了');

  // ---------- 这个连接「在手柄区」
  // Studio 的新连接默认不在手柄区，录制 / 回放 / 灵动一律回「页面不在手柄控制区」。
  // drive {open:true} 只解开这一条，不拿方向盘、不发任何动作（pad_drive.py _drive）；不带 seq，不和 robot.dart 的序号打架。
  String? _openConn, _openTried;
  Future<void>? _opening;

  Future<void> _open() {
    final c = robot.studio.connId;
    if (c != null && _openConn == c) return Future.value();
    return _opening ??= robot
        .studioPad({'op': 'drive', 'open': true}, log: true)
        .then((_) {
          _openConn = c;
        })
        .whenComplete(() => _opening = null);
  }

  /// 页面打开时先说一声「在手柄区」，这样快照里「能不能录」的原因才是真的。
  /// 每条连接试一次；没成功的话隔 5 秒以后下一次有机会（换页、来新的状态帧）再试，不然「开始录制」「灵动」一直点不了。
  DateTime _openFailAt = DateTime.fromMillisecondsSinceEpoch(0);
  void _openQuiet() {
    final c = robot.studio.connId;
    if (!robot.studio.ready || c == null || c == _openTried) return;
    if (DateTime.now().difference(_openFailAt).inSeconds < 5) return;
    _openTried = c;
    _open().catchError((Object _) {
      if (_openTried == c) _openTried = null;
      _openFailAt = DateTime.now();
    });
  }

  // ---------- 还在不在遥控、功能两页
  final Map<MotionSpot, int> _spots = {};
  bool _remoteSeen = false, _actionsSeen = false;
  int get _here => _spots.values.fold(0, (a, b) => a + b);

  /// 页面 / 小部件 initState 里调（build 期间，不能在这里通知重画）
  void enter(MotionSpot s) {
    _spots[s] = (_spots[s] ?? 0) + 1;
    if (s == MotionSpot.remote) _remoteSeen = true;
    if (s == MotionSpot.actions) _actionsSeen = true;
    _leaveTimer?.cancel();
    _leaveTimer = null;
    _openQuiet();
  }

  /// dispose 里调
  void leave(MotionSpot s) {
    final n = (_spots[s] ?? 0) - 1;
    if (n > 0) {
      _spots[s] = n;
    } else {
      _spots.remove(s);
    }
    _checkLeft();
  }

  /// 「离开遥控、功能两页就停」。换页、横竖屏切换时旧的先走新的后到，所以等 0.4 秒再看。
  /// 遥控页的录制条、功能页的灵动开关都出现过才算数（哪一个没放上页面，就分不清用户在哪一页，那就不靠这个停）
  void _checkLeft() {
    if (_here > 0 || _token == null || !(_remoteSeen && _actionsSeen)) return;
    _leaveTimer ??= Timer(const Duration(milliseconds: 400), () {
      _leaveTimer = null;
      if (_here == 0 && _token != null) _halt();
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden ||
        state == AppLifecycleState.detached) {
      _halt();
    }
  }

  /// 用户离开了：马上不发心跳，再明说一次停（发不出去也没关系，0.5 秒没有心跳 Studio 自己会停）
  Future<void> _halt() async {
    final t = _token;
    if (t == null) return;
    final kind = _kind;
    _drop();
    notifyListeners();
    var tail = '';
    try {
      final r = await robot.studioPad(
        {'op': 'motion', 'action': 'stop', 'session_id': t},
        timeout: const Duration(seconds: 3),
        log: true,
      );
      if (r is Map && r['state'] is String) _hint(r['state'] as String);
      if (kind == _Kind.rec && r is Map && r['state'] is String) tail = r['state'] == 'draft' ? '，去「录一段动作」保存' : '，没录到动作';
    } catch (_) {}
    robot.toast('${kind.label}停了$tail', bad: true);
    notifyListeners();
  }

  int? _duck;
  void _adopt(String sid, _Kind kind) {
    if (sid == _token) return;
    _hb?.cancel();
    _lostTimer?.cancel();
    _lostAt = null;
    final old = _token;
    if (old != null) _block(old);
    _token = sid;
    _duck = robot.duckNo;
    _kind = kind;
    _gen++;
    _hbOut = 0;
    _expectStop = false;
    _hb = Timer.periodic(const Duration(milliseconds: 100), (_) => _beat());
    _beat();
    _checkLeft();
  }

  void _block(String sid) {
    _blocked.add(sid);
    if (_blocked.length > 32) _blocked.remove(_blocked.first);
  }

  /// 放掉会话：不再发心跳
  void _drop() {
    _hb?.cancel();
    _hb = null;
    _lostTimer?.cancel();
    _lostTimer = null;
    _lostAt = null;
    final old = _token;
    if (old != null) _block(old);
    _token = null;
    _gen++;
    _hbOut = 0;
    _expectStop = false;
  }

  void _beat() {
    final t = _token;
    if (t == null) return;
    if (!robot.studio.ready) {
      _sync();
      return;
    }
    notifyListeners(); // 计时每 0.1 秒走一格
    final now = DateTime.now();
    // 上一个还没回：先等；等了 0.25 秒还没回就再发一个（网页版是一直等，手机 WiFi 抖一下就会超过 0.5 秒）
    if (_hbOut > 0 && (_hbOut >= 3 || now.difference(_hbSent).inMilliseconds < 250)) return;
    _hbOut++;
    _hbSent = now;
    final gen = _gen;
    robot.studio
        .cmd('pad.op', {'op': 'motion', 'action': 'heartbeat', 'session_id': t}, const Duration(milliseconds: 800))
        .then(
          (r) {
            if (gen != _gen) return;
            _hbOut--;
            if (r is Map && r['dropped'] != null) _lost(refusalText(r['dropped'].toString()), false);
          },
          onError: (Object e) {
            if (gen != _gen) return;
            _hbOut--;
            _lost('网卡了一下', true);
          },
        );
  }

  /// 心跳没续上：会话已经没了（放完了、到 60 秒、被接管、网络卡了）。
  /// 原因以下一帧快照里 Studio 的话为准，1.5 秒等不到就用心跳回来的这句。
  void _lost(String why, bool tellStop) {
    final t = _token;
    if (t == null || _lostAt != null) return;
    if (_expectStop) {
      _drop();
      notifyListeners();
      return;
    }
    _hb?.cancel();
    _hb = null;
    _lostAt = DateTime.now();
    if (tellStop && robot.studio.ready) {
      // 没收到回话不等于它没收到：明说一次停，免得它还在自己动
      robot
          .studioPad({'op': 'motion', 'action': 'stop', 'session_id': t}, timeout: const Duration(seconds: 3), log: true)
          .catchError((Object _) => null);
    }
    _lostTimer = Timer(const Duration(milliseconds: 1500), () {
      if (_token != t) return;
      final kind = _kind;
      _drop();
      robot.toast('$why，${kind.label}停了', bad: true);
      notifyListeners();
    });
    notifyListeners();
  }

  /// 快照说会话已经没了
  void _gone(Map<String, dynamic> m) {
    final kind = _kind, expected = _expectStop;
    _drop();
    if (expected) return;
    final last = m['last_result']?.toString();
    if (kind == _Kind.rec && m['state'] == 'draft') {
      robot.toast('录制停了，去「录一段动作」保存');
    } else if (kind == _Kind.play && last == '回放完成') {
      robot.toast('放完了');
    } else {
      robot.toast(kind == _Kind.rec ? '录制停了，没录到动作' : '${kind.label}停了', bad: true);
    }
  }

  /// Robot 每次通知（帧来了、连接变了）都过一遍
  void _sync() {
    if (!robot.studio.ready) {
      _hintState = null;
      if (_token != null) {
        final kind = _kind;
        _drop();
        if (_duck == robot.duckNo && !robot.poweringOff) robot.toast('WiFi 断了，${kind.label}停了', bad: true);
      }
      notifyListeners();
      return;
    }
    if (_here > 0) _openQuiet();
    if (!_hinted) {
      _hintState = null;
      _livelyHint = null;
      final m = snap;
      if (m != null) {
        final sid = _snapSession;
        if (sid != null) {
          final kind = switch (_snapState) {
            'playing' || 'play_paused' => _Kind.play,
            'idle_motion' => _Kind.idle,
            _ => _Kind.rec,
          };
          if (sid == _token) {
            _kind = kind;
          } else if (_token == null && !_blocked.contains(sid) && _here > 0) {
            _adopt(sid, kind);
          }
        } else if (_token != null) {
          final at = _padAt, lost = _lostAt;
          if (lost == null || (at != null && at.isAfter(lost))) _gone(m);
        }
      }
    }
    notifyListeners();
  }

  // ---------- 用户点的操作
  Future<({bool ok, dynamic data})> _cmd(
    String label,
    String action, {
    Map<String, dynamic>? extra,
    _Kind? starts,
    bool ends = false,
  }) async {
    if (pending != null && action != 'stop') return (ok: false, data: null);
    pending = action;
    notifyListeners();
    dynamic data;
    final ok = await robot.run(label, () async {
      final st = robot.studio;
      if (!st.ready) {
        throw st.status == 'login'
            ? QError('login')
            : QError('no_wifi_link');
      }
      await _open();
      final sid = _token ?? _snapSession;
      if (ends) _expectStop = true;
      try {
        data = await robot.studioPad(
          {'op': 'motion', 'action': action, 'session_id': ?sid, ...?extra},
          timeout: const Duration(seconds: 8),
          log: true,
        );
      } catch (_) {
        if (ends) _expectStop = false;
        rethrow;
      }
      final d = data;
      if (starts != null && d is Map && d['session_id'] is String) {
        _adopt(d['session_id'] as String, starts);
        _hint(_kind.state);
      }
      if (ends) {
        _drop();
        _hint(d is Map && d['state'] is String ? d['state'] as String : 'idle');
      }
      return null;
    });
    if (pending == action) pending = null;
    notifyListeners();
    return (ok: ok, data: data);
  }

  /// 开始录。成功后界面回遥控页去操作
  Future<bool> startRecording() async => (await _cmd('开始录制', 'record_start', starts: _Kind.rec)).ok;

  /// 结束录制。返回结束后的状态：'draft' = 录到了、等起名保存；'idle' = 没录到东西；null = 没停成
  Future<String?> finishRecording() async {
    final r = await _cmd('停止录制', 'record_finish', ends: true);
    if (!r.ok) return null;
    final d = r.data;
    final st = d is Map ? d['state']?.toString() : null;
    if (st != 'draft') robot.toast('没录到动作，再录一次', bad: true);
    return st ?? 'idle';
  }

  /// 把草稿存到 microduck 上（它那边写一个小文件）
  Future<bool> saveDraft(String name) async {
    final n = name.trim();
    final r = await _cmd('保存动作', 'save', extra: {'name': n});
    if (r.ok) {
      _hint('idle');
      robot.toast('存好了');
    }
    return r.ok;
  }

  Future<bool> discardDraft() async {
    final r = await _cmd('放弃这段', 'discard');
    if (r.ok) _hint('idle');
    return r.ok;
  }

  /// 正在播放的是哪一段（这台手机点的才知道）：那一行画成「停止」
  String? playId;

  /// 回放一段，次数只能是 1、3、5（Studio 定的）
  Future<bool> play(MotionClip clip, int loops) async {
    playId = clip.id;
    final before = _playSeconds;
    _playSeconds = clip.seconds;
    final r = await _cmd('播放「${clip.name}」', 'play', extra: {'id': clip.id, 'loops': loops}, starts: _Kind.play);
    if (!r.ok) _playSeconds = before;
    return r.ok;
  }

  /// 停止当前动作（录制、回放、灵动都停；正在录的会变成草稿）
  Future<bool> stop() async {
    final r = await _cmd('停止当前动作', 'stop', ends: true);
    return r.ok;
  }

  Future<bool> rename(MotionClip clip, String name) async {
    final n = name.trim();
    final r = await _cmd('改名', 'rename', extra: {'id': clip.id, 'name': n});
    
    return r.ok;
  }

  /// 从 microduck 上删掉一段（删了找不回来，界面先问过才调）
  Future<bool> remove(MotionClip clip) async {
    final r = await _cmd('删除「${clip.name}」', 'delete', extra: {'id': clip.id});
    if (r.ok) robot.toast('删掉了');
    return r.ok;
  }

  /// 灵动开 / 关。随乐律动正开着（也是这条连接开的）时先把它关掉：两个只能开一个
  Future<bool> setLively(bool on) async {
    if (!on) {
      final r = await _cmd('灵动', 'idle_stop', ends: !recording);
      if (r.ok) _livelyNow(false);
      return r.ok;
    }
    final music = idleRunning && idleKind == 'music' && mine;
    if (music) {
      final off = await _cmd('灵动', 'idle_stop', ends: !recording);
      if (!off.ok) return false;
    }
    final r = await _cmd('灵动', 'idle_start', extra: {'kind': 'lively'}, starts: _Kind.idle);
    if (r.ok) {
      _livelyNow(true);
      if (music) robot.toast('灵动和随乐律动只能开一个');
    }
    return r.ok;
  }

  /// 开关先按刚才的回执显示，等下一帧快照
  void _livelyNow(bool on) {
    if (!_hinted) _hint(state);
    _livelyHint = on;
    notifyListeners();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    robot.removeListener(_sync);
    _hb?.cancel();
    _lostTimer?.cancel();
    _leaveTimer?.cancel();
    goRemote.dispose();
    super.dispose();
  }
}
