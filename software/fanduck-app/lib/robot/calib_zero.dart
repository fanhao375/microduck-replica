import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'calib_text.dart';
import 'errors.dart';
import 'robot.dart';

/// 在手机上调舵机零位。走 Studio 的舵机会话，和电脑版舵机页同一套命令：
///   servo.open（主程序停下，总线交给 Studio）→ servo.op torque / calib_plan / calibrate / undo → servo.close（全身软，主程序起回来）
/// 照 microduck-replica studio/servo.py、servo_ops.py、web/servo.js 写的，真机上还没试过。
///
/// 几条不能破的：
/// - 校准、恢复、交还发出去以后断了线，绝不自己重发：先看读数判断做没做成。姿势可能已经变了，重发会把歪的写成零位。
/// - 没写准也不自己松开：人的手可能已经放了。说一声，由人扶住了再点「松开重摆」。
/// - 松关节用 torque 0，不用「卸力」：卸力以后它锁着，不让校准。
/// - 人按了卸力，就不能再自己叫它上力：它会当成是人要解开锁，软下去的又硬起来，接着就写了。
/// - ids 每次都写全：空着在它那边是「全部 15 颗」。
/// - 它自己动的只有两样：[look] 慢慢回零位、[nudge] 一颗转 1 度。都先让它原地撑住再动，手上随时能停；转不动就停下，不硬顶。
/// - 会话是整只鸭子的，不分谁开的，电脑上随时能动它。所以每一步都看它报的状态，不靠自己记；
///   写零位的时候别的页面动了它，它照样报「都成功」，要拿舵机里存的偏移对一遍账。
/// - 调完没保存，主程序那份还是旧的，站起来可能会歪：[unsaved] 记着，App 重开也在。

/// 一次摆好的一处：哪几颗舵机
enum ZeroPart {
  left('左腿', [20, 21, 22, 23, 24]),
  right('右腿', [10, 11, 12, 13, 14]),
  head('头和嘴', [30, 31, 32, 33, 34]);

  final String name;
  final List<int> ids;
  const ZeroPart(this.name, this.ids);
}

/// 舵机号和它的关节名（robotd 的 JOINT_NAMES）
const zeroJoints = <int, String>{
  20: 'left_hip_yaw',
  21: 'left_hip_roll',
  22: 'left_hip_pitch',
  23: 'left_knee',
  24: 'left_ankle',
  30: 'neck_pitch',
  31: 'head_pitch',
  32: 'head_yaw',
  33: 'head_roll',
  34: 'mouth',
  10: 'right_hip_yaw',
  11: 'right_hip_roll',
  12: 'right_hip_pitch',
  13: 'right_knee',
  14: 'right_ankle',
};

String jointName(int id) => jointCn(zeroJoints[id]) ?? '舵机 $id';

/// 「左膝」「左膝、左踝」；一处五颗都在就说那一处
String jointNames(Iterable<int> ids) {
  final left = ids.toSet();
  final out = <String>[];
  for (final p in ZeroPart.values) {
    if (left.containsAll(p.ids)) {
      out.add(p.name);
      left.removeAll(p.ids);
    }
  }
  return [...out, for (final i in left) jointName(i)].join('、');
}

enum DeskPhase {
  /// 没连上，或者刚连上、还没收到新的状态
  unknown,
  closed,
  opening,
  open,
  closing,

  /// 交还了，它还在启动
  booting,

  /// 没交还好：主程序没起来，或者上次没接上
  stuck,
}

/// 写之前要先问一句的。这时它自己撑着，人可以松手来点
class ZeroAsk {
  /// 和原来的零位差得多的，差几度：摆错了，或者装舵盘时转过
  final Map<int, double> far;

  /// 看着像站着的样子（腿弯着、头低着），不是零位
  final bool stance;

  /// 每颗现在离零位几度：写之前列给人看
  final Map<int, double> diff;
  const ZeroAsk(this.far, this.stance, [this.diff = const {}]);
}

class _Say implements Exception {
  final String text;
  _Say(this.text);
}

/// 发出去的一次校准。写没写上、写得正不正，拿这些对账
class _Try {
  _Try(this.ids, this.plan, this.was, this.before);
  final List<int> ids;

  /// 发之前各颗的读数、舵机里存的偏移；不知道的是 null
  final Map<int, int?> plan, was;

  /// 发之前就动过零位的
  final Set<int> before;

  /// 它回话说写成了的；没等到回话是 null
  List<int>? ok;

  /// 它给这次留的备份。没回话、也看不出写过的是 null
  _Backup? backup;

  /// 连回来以后看过的最后一帧、连着几帧有新读数
  Object? last;
  int calm = 0;
}

/// 每次校准它都留一份备份
class _Backup {
  _Backup(this.file, this.ids);

  /// 断过线、没拿到名字的是 null
  final String? file;
  final List<int> ids;

  /// 写完那会儿 15 颗各存着什么偏移。现在不是这样了，就是别处又调过、撤过
  Map<int, int?> after = const {};
}

class ZeroDesk extends ChangeNotifier {
  static ZeroDesk of(Robot r) => r.ext<ZeroDesk>((r) => ZeroDesk(r));

  final Robot r;
  ZeroDesk(this.r) {
    _duck = r.duckNo;
    _wasReady = r.studioReady;
    r.addListener(_sync);
    _logs = r.frames.listen((m) {
      final e = m['t'] == 'log' ? m['entry'] : null;
      if (e is Map && '${e['msg']}'.startsWith('总线卸力')) _relaxes++;
    });
    r.onSame = (from, to) {
      if (_unsaved.remove(from)) _unsaved.add(to);
      _keep();
    };
    unawaited(_load().then((_) {}, onError: (_) {}));
  }

  /// 一圈 4096 步，零位是 2048
  static const mid = 2048;
  static double degOf(num steps) => steps * 360 / 4096;

  /// 调完差这么多步以内算调准了（约 2°）
  static const near = 23;

  /// 扶着时读数上下这么多步以内算扶稳了（约 1°）
  static const shake = 12;

  /// 写进去的偏移和量到的差这么多步以内算对得上（约 3°）
  static const agree = 34;

  /// 点了「摆好了」到上力，正常 7 秒以内。超过这么久是 App 被切走、冻住过，姿势不知道变没变
  static Duration patience = const Duration(seconds: 12);

  late int _duck;

  /// 这次会话是这台手机开的，或者说了「接着调」
  bool mine = false;

  /// 这次调好的
  final Set<int> done = {};

  /// 算调好的时候各存着什么偏移；后来被别处改了的几颗
  final Map<int, int?> _kept = {};
  final Set<int> _spoiled = {};

  /// 这次动过零位的：保存前要核对存的是新零位
  final Set<int> touched = {};

  /// 调过、还没保存的那几只，记在手机里：没连电脑版那条路的时候，它自己说不出来
  static const _key = 'zero_unsaved';
  final Set<String> _unsaved = {};

  /// 刚动过零位。它那边的记录晚 1 秒才跟上，这 1 秒里不能信它说的「都保存了」
  bool _owed = false;

  /// 这次动手之前是不是就没保存：全恢复了还是原来那样
  bool? _prior;

  /// 它自己说的：零位调过、还没写进主程序。说不出来是 null
  bool? get _dirty {
    final c = state?['commit'], why = c is Map ? c['dirty_why'] : null;
    return why is List ? why.any((x) => '$x'.contains('舵机零位')) : null;
  }

  /// 这只调过零位、还没保存：先别让它站
  bool get unsaved => _owed || (_dirty ?? _unsaved.contains(r.current?.id));

  Future<void> _load() async {
    _unsaved.addAll((await SharedPreferences.getInstance()).getStringList(_key) ?? const []);
    _sync();
  }

  void _remember(bool yes) {
    final id = r.current?.id;
    if (id != null && (yes ? _unsaved.add(id) : _unsaved.remove(id))) _keep();
  }

  void _keep() => unawaited(SharedPreferences.getInstance().then((p) => p.setStringList(_key, _unsaved.toList())).then((_) {}, onError: (_) {}));

  /// 这几颗的零位动过了，或者可能动过
  void _touch(Iterable<int> ids) {
    _prior ??= unsaved;
    touched.addAll(ids);
    _owed = true;
    _remember(true);
  }

  /// 没写上、恢复了以后：一颗都没动着，就和动手之前一样
  void _untouched() {
    if (touched.isNotEmpty) return;
    _owed = false;
    if (_prior != true) _remember(false);
    _prior = null;
  }

  /// 恢复时一份一份倒着来
  final List<_Backup> _backups = [];
  bool get canRestore => _backups.isNotEmpty;

  /// 正在做的一步：open / free / hold / unlatch / zero / look / nudge / turn / undo / close
  String? doing;

  /// 要告诉人的一句（没做成的原因、要扶住）。下一步一开始就清掉
  String? note;

  _Try? _unsure;

  /// 发校准时断了，还不知道写没写上。这时先别调别的
  bool get checking => _unsure != null;

  /// 零位写歪了的几颗。true：还照歪的样子撑着，就这么再写一遍还是歪的，要先松开
  final Map<int, bool> _crooked = {};

  /// 画面里报的偏移是旧的（它写完没有重读），不能拿来对账
  final Set<int> _stale = {};

  Map<String, dynamic>? _old;
  bool _wasReady = false, _dead = false;
  DeskPhase _known = DeskPhase.unknown;
  Timer? _redial;

  @override
  void dispose() {
    _dead = true;
    unawaited(_logs.cancel());
    _redial?.cancel();
    r.removeListener(_sync);
    super.dispose();
  }

  void _tell() {
    if (!_dead) notifyListeners();
  }

  // ---------- 它现在怎样
  /// 断线前留下的那份不算
  Map<String, dynamic>? get state {
    final st = r.studioState;
    return st == null || identical(st, _old) ? null : st;
  }

  Map? get session {
    final s = state?['servo_session'];
    return s is Map ? s : null;
  }

  /// 主程序在跑：没停着，也不是还在启动
  static bool _running(Map st) =>
      st['servo_handback_s'] == null && st['robotd_ok'] != false && !const {'absent', 'starting', 'unknown', 'servo_session', null}.contains(st['posture']);

  DeskPhase get phase {
    final st = state;
    if (st == null) return DeskPhase.unknown;
    final s = session;
    if (s != null) {
      if (s['closing'] == true || doing == 'close') return DeskPhase.closing;
      return s['state'] == 'open' ? DeskPhase.open : DeskPhase.opening;
    }
    if (doing == 'open') return DeskPhase.opening;
    if (doing == 'close') return DeskPhase.closing;
    // 主程序后来自己起来了，那句「没起来」它不一定会擦掉
    if ((st['servo_giveback_error'] != null || st['servo_orphan'] != null) && !_running(st)) return DeskPhase.stuck;
    if (st['servo_handback_s'] != null) return DeskPhase.booting;
    return DeskPhase.closed;
  }

  /// 手机这边正占着舵机：不能换鸭子，遥控也用不了
  bool get live => mine && const {DeskPhase.opening, DeskPhase.open, DeskPhase.closing}.contains(phase);

  /// 卸过力，锁着：要先解开才能接着调
  bool get latched => session?['latched'] == true;

  /// 它卸过几次力、手上这步开始时是几次。画面里只有「锁着没有」，锁又被解开了就看不出刚才有人按过；
  /// 它的日志每次都记
  int _relaxes = 0, _relaxed = 0;
  late final StreamSubscription<Map<String, dynamic>> _logs;

  /// 手上这步不能往下做了：按了卸力，或者会话没了。
  /// 卸力刚点下去、它还没报上来的也算：这时候再叫它上力，它会当成人自己要解开
  bool get _stop => latched || _relaxes != _relaxed || r.busy.contains('卸力') || phase != DeskPhase.open;

  /// 电脑版开着演示：没接舵机，调了也是假的
  bool get _demo => frame?['sim'] == true || '${session?['port']}'.contains('演示');

  /// 从总线上新读到的那一帧（1.5 秒内）
  Map<String, dynamic>? get frame {
    final f = r.frame('servo'), at = r.lastFrameAt['servo'];
    if (f == null || at == null || f['source'] != 'bus' || f['state'] != 'open') return null;
    return DateTime.now().difference(at) > const Duration(milliseconds: 1500) ? null : f;
  }

  Map? row(int id) {
    final rows = frame?['rows'];
    if (rows is! List) return null;
    for (final x in rows) {
      if (x is Map && x['id'] == id) return x;
    }
    return null;
  }

  int? raw(int id) {
    final x = row(id);
    return x != null && x['fresh'] == true && x['raw'] is num ? (x['raw'] as num).round() : null;
  }

  /// 舵机里存的偏移：读数 = 原始 − 偏移
  int? _offset(int id) => switch (row(id)?['offset']) {
    final num n => n.round(),
    _ => null,
  };

  /// 撑着没有；读不到是 null，不能当成松着
  bool? holds(int id) => switch (row(id)?['torque']) {
    1 => true,
    0 => false,
    _ => null,
  };

  int get holding => switch (session?['holding']) {
    final num n => n.round(),
    _ => 0,
  };

  /// 没反应的那几颗。正在写的时候它不读，不算
  List<int> get silent {
    final rows = frame?['rows'];
    if (doing != null || checking || rows is! List) return const [];
    return [
      for (final x in rows)
        if (x is Map && zeroJoints.containsKey(x['id']) && x['fresh'] != true && (x['age_ms'] is! num || (x['age_ms'] as num) > 1500)) x['id'] as int,
    ];
  }

  /// 离它自己的温度上限不到 10 度的
  List<int> get hot {
    final rows = frame?['rows'];
    return [
      if (rows is List)
        for (final x in rows)
          if (x is Map && zeroJoints.containsKey(x['id']) && x['temp'] is num && (x['temp'] as num) >= (x['temp_limit'] is num && (x['temp_limit'] as num) > 0 ? x['temp_limit'] as num : 80) - 10) x['id'] as int,
    ];
  }

  /// 这几颗里有撑着的，或者读不到、不知道的
  bool stiff(Iterable<int> ids) => ids.any((i) => holds(i) != false);

  bool partDone(ZeroPart p) => done.containsAll(p.ids);
  List<int> left(ZeroPart p) => [
    for (final i in p.ids)
      if (!done.contains(i)) i,
  ];
  bool get allDone => ZeroPart.values.every(partDone);

  // ---------- 连着、断了、换了
  void _sync() {
    if (_dead) return;
    if (r.duckNo != _duck) {
      _duck = r.duckNo;
      _reset();
      _tell();
      return;
    }
    final was = _wasReady;
    _wasReady = r.studioReady;
    if (was && !_wasReady) {
      _old = r.studio.state;
      _unsure?.calm = 0;
      if (mine) _dial();
    }
    if (doing == null) _watch();
    _staySoft();
    if (latched || !const {DeskPhase.open, DeskPhase.unknown}.contains(phase)) _lookOver();
    _settle();
    if (doing == null && !checking) _compare();
    final d = _dirty;
    if (d == true || d == false && up) _owed = false;
    if (doing == null && d != null && !_owed) _remember(d);
    _tell();
  }

  /// 卸了力、又有自己硬回来的：替人再卸一次，每 2 秒一次，最多 5 次。
  /// 它写零位时先看锁没锁、再上力，卸力正好落在这中间，那一颗照样会硬，它还说「都卸了」
  int _slipped = 0;
  Object? _seen;
  void _staySoft() {
    final f = frame;
    if (f == null || identical(f, _seen)) return;
    _seen = f;
    final n = f['holding'], on = f['latched'] == true && f['relaxing'] != true && f['closing'] != true && n is num && n > 0;
    _slipped = mine && on && (doing == null || const {'zero', 'look', 'nudge', 'turn'}.contains(doing)) ? _slipped + 1 : 0; // 正要解锁的不插手
    if (_slipped % 20 == 3 && _slipped < 100) unawaited(r.studio.cmd('relax').then((_) {}, onError: (_) {}));
  }

  /// 会话还开着没有
  void _watch() {
    final st = state, p = phase;
    if (st == null) return;
    // 它的 Studio 刚重开时什么都没有，过几秒才接回来，或者说没接上：等它说清楚
    final gone = const {DeskPhase.booting, DeskPhase.stuck}.contains(p) || p == DeskPhase.closed && (_running(st) || st['servo_conflict_s'] != null);
    if (p != DeskPhase.open && !gone) return;
    final was = _known;
    _known = p;
    if (p == DeskPhase.open) {
      if (was == DeskPhase.opening) note = null; // 接的时候断了一下，其实接上了
      if (was == DeskPhase.closing) note = '还没退出来，再点一次';
      return;
    }
    _unsure = null; // 再也看不出写没写上了：照旧算动过
    _backward = false;
    _crooked.updateAll((_, _) => false); // 软了，可是歪的零位还在
    _stale.clear();
    if (!mine) return;
    mine = false;
    _backups.clear();
    if (was == DeskPhase.closing) note = null; // 交还的时候断了一下，其实交还了
    if (was == DeskPhase.open) note = st['servo_orphan'] != null ? '调舵机断了，有的关节可能还硬着。先扶住它，再点一次「开始」' : '调舵机停了，它软下来了，先扶住它';
  }

  /// 调好以后，别处又给它校过、撤过：不能再算调好
  void _compare() {
    final other = [
      for (final i in done)
        if (_differs(i, _kept[i])) i,
    ];
    if (other.isEmpty) return;
    done.removeAll(other);
    _spoiled.addAll(other); // 它一颗一颗报上来的，合在一起说
    if (mine) note = '${jointNames(_spoiled)}的零位在电脑上又改过，重新调一遍';
  }

  /// 现在存的偏移不是 [was] 了。有一边不知道的不算
  bool _differs(int i, int? was) => was != null && (_offset(i) ?? was) != was;

  void _reset() {
    _lookOver();
    mine = false;
    done.clear();
    _kept.clear();
    _spoiled.clear();
    touched.clear();
    _backups.clear();
    doing = null;
    note = null;
    _unsure = null;
    _crooked.clear();
    _stale.clear();
    _owed = false;
    _prior = null;
    _sign = 1;
    _backward = false;
    _asked = const {};
    _old = null;
    _known = DeskPhase.unknown;
    _wasReady = r.studioReady;
    _redial?.cancel();
  }

  /// 调到一半断了：等它自己 10 秒后再连太久，这段时间卸不了力。每 2 秒连一次
  void _dial() {
    _redial?.cancel();
    void go() {
      if (_dead || r.studioReady || !mine) {
        _redial?.cancel();
      } else if (const {'off', 'unreachable'}.contains(r.studio.status)) {
        unawaited(r.studio.open());
      }
    }

    go();
    _redial = Timer.periodic(const Duration(seconds: 2), (_) => go());
  }

  /// 断线前发的那次校准写上没有。它还在写的时候不读舵机，可是读数要过半秒才不算新的：
  /// 连着 1 秒都有新读数，才是写完了
  void _settle() {
    final t = _unsure, f = frame;
    if (t == null || f == null || identical(f, t.last) || doing != null || phase != DeskPhase.open) return;
    t.last = f;
    t.calm = zeroJoints.keys.any((i) => raw(i) != null) ? t.calm + 1 : 0;
    if (t.calm < 10) return;
    _unsure = null;
    // 真动过偏移才有备份。没写上还记一份，恢复时撤掉的就是更早的那次
    if (t.ok == null && t.ids.any((i) => _changed(t, i) == true)) _backups.add(t.backup = _Backup(null, t.ids));
    final bad = _judge(t);
    _untouched();
    note = bad.isEmpty ? null : _failed(bad);
  }

  // ---------- 对账
  /// 偏移变了没有；不知道是 null
  bool? _changed(_Try t, int i) {
    final a = t.was[i], b = _offset(i);
    return a == null || b == null ? null : a != b;
  }

  /// 写完以后，偏移该多出来的就是写之前离零位的那几步（HD-1910 是「读数 = 原始 − 偏移」）。
  /// 手册没写死是减还是加：[_sign] 是 −1 就反过来
  int _sign = 1;

  /// 和该有的差几步；对不了账是 null
  int? _gap(_Try t, int i, int sign) {
    final a = t.was[i], b = _offset(i), p = t.plan[i];
    if (a == null || b == null || p == null) return null;
    final x = (b - a - sign * (p - mid)) % 4096;
    return math.min(x, 4096 - x);
  }

  /// 它把方向认反了，会把零位往反里补，写进去的歪两倍：校准前它动 1 步偏移，看读数往哪边走，那会儿手一抖就认反。
  /// 这次会话里它不会再认，再写只会更歪；退出再进来才重新认
  bool _backward = false;

  /// 写了的每一颗都得是反着对得上的（有一颗不是，就是写的时候被人转过），再看撑着的停在哪：
  /// 比原来歪了一倍，是它认反了（松着的看不出停在哪，也当是）；三颗以上都正好在零位，就是反着的那种舵机
  void _learn(_Try t) {
    bool fits(int i, int sign) => _gap(t, i, sign)! <= agree;
    final wrote = t.ids.where((i) => _gap(t, i, 1) != null && (t.ok?.contains(i) ?? _changed(t, i) == true));
    final back = wrote.where((i) => !fits(i, _sign));
    if (back.isEmpty || !wrote.every((i) => fits(i, -_sign))) return;
    final held = back.where((i) => holds(i) == true);
    if (held.isEmpty || held.any((i) => ((raw(i) ?? 0) - mid - 2 * (t.plan[i]! - mid)).abs() <= near)) {
      _backward = true;
    } else if (back.length >= 3 && back.every(_there)) {
      _sign = -_sign;
    }
  }

  /// 撑着，正好在零位
  bool _there(int i) => holds(i) == true && ((raw(i) ?? 0) - mid).abs() <= near;

  /// 没调上时说的话
  String _failed(List<int> bad) => '${jointNames(bad)}没调上。扶住它，${_backward ? '退出这一页再进来，重新调' : '重摆一次'}';

  /// 这一颗的零位写准了没有
  bool _good(_Try t, int i) {
    final now = raw(i), held = holds(i) == true, gap = _gap(t, i, _sign);
    if (now == null || t.ok?.contains(i) == false) return false;
    // 撑着的还要正好在零位。松着的会垂下去，不看这个
    if (held && (now - mid).abs() > near) return false;
    // 不知道原来的偏移，只能看它是不是撑在零位；原来知道、现在读不出来的不算
    if (gap == null) return held && t.was[i] == null;
    // 没等到回话、偏移也没变：没写上。本来就在零位的写不写都一样
    if (t.ok == null && _changed(t, i) == false && (t.plan[i]! - mid).abs() > 3) return false;
    return gap <= agree;
  }

  /// 写准的算调好。返回没写上的、写歪的
  List<int> _judge(_Try t) {
    _learn(t);
    bool wrote(int i) => t.ok?.contains(i) == true || (_changed(t, i) ?? t.ok == null);
    final bad = t.ids.where((i) => !_good(t, i)).toList(), moved = t.ids.where(wrote).toList();
    done
      ..addAll(t.ids)
      ..removeAll(bad);
    touched.removeAll(t.ids.where((i) => !t.before.contains(i)));
    if (moved.isNotEmpty) _touch(moved);
    for (final i in t.ids) {
      _kept[i] = _offset(i);
      if (!bad.contains(i)) {
        _crooked.remove(i);
      } else if (moved.contains(i)) {
        _crooked[i] = true;
      }
    }
    t.backup?.after = {for (final i in zeroJoints.keys) i: _offset(i)};
    return bad;
  }

  // ---------- 一步一步
  Future<bool> _do(String what, Future<void> Function() f) async {
    if (doing != null) return false;
    final duck = r.duckNo;
    doing = what;
    note = null;
    _relaxed = _relaxes;
    _spoiled.clear();
    _tell();
    String? say;
    try {
      await f();
      return duck == r.duckNo;
    } on _Say catch (e) {
      say = e.text;
      return false;
    } catch (e) {
      if (!isMoot(e)) say = calibWhy(e);
      return false;
    } finally {
      if (duck == r.duckNo) {
        doing = null;
        if (say != null) note = say;
        _sync();
      }
    }
  }

  /// 发一条，等它回。等的时候换了一只：手上这步作废，后面的不能发给新的那只
  Future<Map<String, dynamic>> _cmd(String name, Map<String, dynamic> args, int seconds) async {
    final no = r.duckNo;
    final dynamic d;
    try {
      d = await r.studioCmd(name, args, Duration(seconds: seconds));
    } catch (_) {
      if (no != r.duckNo) throw QError('superseded');
      rethrow;
    }
    if (no != r.duckNo) throw QError('superseded');
    return d is Map ? Map<String, dynamic>.from(d) : <String, dynamic>{};
  }

  Future<Map<String, dynamic>> _op(Map<String, dynamic> args, [int seconds = 15]) => _cmd('servo.op', args, seconds);

  Future<Map<String, dynamic>> _torque(bool on, List<int> ids) async {
    final d = await _op({'op': 'torque', 'on': on ? 1 : 0, 'ids': ids});
    if (!on) {
      _crooked.updateAll((i, v) => v && !ids.contains(i));
      ids.forEach(_goals.remove);
      nudged.removeAll(ids);
    }
    return d;
  }

  /// 让这几颗撑住，返回撑住了的。
  /// 别人按的卸力正好赶在这条前面一点点，它会当成人自己解开了锁：看出来就再卸一次，别按了卸力它又硬起来
  Future<Set<int>> _hold(List<int> ids) async {
    final on = _ids((await _torque(true, ids))['on']).toSet();
    final f = frame; // 上力以后的新画面才算数，手上的可能还是之前的
    await _until(() => frame != null && !identical(frame, f), 2);
    if (_relaxes != _relaxed && phase == DeskPhase.open && frame?['latched'] != true) await _cmd('relax', {}, 15);
    return on;
  }

  /// 等到 [ok]，每 0.1 秒看一次；等满 [seconds] 还没有是 false
  Future<bool> _until(bool Function() ok, num seconds) async {
    final no = r.duckNo;
    for (var i = 0; i < seconds * 10; i++) {
      if (ok()) return true;
      await Future<void>.delayed(const Duration(milliseconds: 100));
      if (_dead || no != r.duckNo) throw QError('superseded');
    }
    return ok();
  }

  static List<int> _ids(dynamic v) => [
    if (v is List)
      for (final x in v)
        if (x is num) x.toInt() else ?int.tryParse('$x'),
  ];

  static Set<int> _keys(dynamic v) => {
    if (v is Map)
      for (final k in v.keys) ?int.tryParse('$k'),
  };

  /// 它现在肯定软着。只看它自己报的姿势：App 记的「站没站起来」会旧
  bool get soft => r.posture == 'limp' || r.posture == 'commissioning' && state?['hold'] == null;

  /// 接过来：先软下来，再停主程序。人已经点过「开始」，知道要扶住
  Future<bool> open() => _do('open', () async {
    if (!r.studioReady) throw QError('not_connected');
    // 刚连回来时那份是断线前的，不能照着它判断
    if (!await _until(() => state != null, 5)) throw QError('timeout');
    if (session != null && _demo) throw _Say('电脑版正开着演示，先在那边点「交还主程序」');
    if (phase == DeskPhase.closing) throw _Say('正在退出调舵机，等几秒再点「开始」');
    // 已经开着（电脑上刚开的）：接着用。再卸一次力，撑着的会掉下来
    if (phase == DeskPhase.open) return _take();
    // homing 不拦：站歪了、放平了、被手扶着，它都一直报这个。反正下面先让它软下来
    if (r.posture == 'walking') throw _Say('它在走。先去「遥控」点「站立锁定」停下，再来调');
    if ((r.batteryPct ?? 100) < 15) throw _Say('电量太低，充一会儿再调');
    // 主程序不在、上次没接上的时候卸不了力，接过来以后再松
    if (!soft && _running(state!) && !await r.relax()) throw _Say('它没软下来，先扶住它，再点一次「开始」');
    final port = await _cmd('servo.ports', {}, 5);
    // 电脑上开过演示，它记着「没接舵机」：把真的口写上
    final sim = port['sim'] == true && port['port'] is String;
    mine = true;
    try {
      await _cmd('servo.open', {if (sim) 'port': port['port']}, 60);
    } on QError catch (e) {
      if (isUnsure(e)) {
        _known = DeskPhase.opening; // 连回来看它接上没有，见 _watch
      } else if (!isMoot(e)) {
        mine = false;
      }
      rethrow;
    }
    await _until(() => frame != null || !r.studioReady, 8);
    if (!r.studioReady) {
      _known = DeskPhase.opening;
      throw QError('cut');
    }
    if (frame == null) throw _Say('读不到舵机，看看插头松没松');
    if (_demo) {
      mine = false;
      await _cmd('servo.close', {}, 90);
      throw _Say('它现在是演示模式，没接上舵机。关机再开试试');
    }
    // 还硬着的松开，好用手摆
    if (holding > 0 || zeroJoints.keys.any((i) => holds(i) == true)) await _torque(false, zeroJoints.keys.toList());
  });

  /// 已经开着（电脑上开的，或者 App 重开过）：接着调。撑着又在零位的算调好了
  void adopt() {
    note = _demo ? '电脑版正开着演示，先在那边点「交还主程序」' : null;
    if (!_demo) _take();
    _tell();
  }

  /// 存的时候说这几颗没记上：不算调好了，回来接着调
  void undone(Iterable<int> ids) {
    done.removeAll(ids);
    _tell();
  }

  void _take() {
    mine = true;
    final never = _neverSet;
    for (final p in ZeroPart.values) {
      if (p.ids.every((i) => _there(i) && !never.contains(i))) {
        done.addAll(p.ids);
        touched.addAll(p.ids);
        for (final i in p.ids) {
          _kept[i] = _offset(i);
        }
      }
    }
  }

  /// 松开这几颗重摆
  Future<bool> free(List<int> ids) => ids.isEmpty
      ? Future.value(false)
      : _do('free', () async {
          if (checking) throw _Say(_wait);
          final d = await _torque(false, ids);
          if (!_ids(d['off']).toSet().containsAll(ids)) throw _Say('没松开，再点一次');
          done.removeAll(ids);
        });

  /// 卸过力以后接着用手摆：只解开锁，不会变硬
  Future<bool> unlatch() => _do('unlatch', () => _op({'op': 'unlatch'}));

  /// 点了「摆好了」：看它没在晃，让它自己撑住，再把现在的样子写成零位。
  /// 要先问一句的（差太多、像站着）先不写，返回问什么；这时它撑着，人说就这样就 [zeroAnyway]，不对就 [free] 重摆
  /// [list]：列表上点的「中位」。马上撑住；写之前总要先列出来给人看，点了确认再 [zeroAnyway]
  Future<ZeroAsk?> zero(List<int> ids, {bool list = false}) async {
    ZeroAsk? ask;
    if (ids.isEmpty || doing != null) return null;
    _list = list;
    await _do('zero', () async {
      if (checking) throw _Say(_wait);
      if (_backward) throw _Say('这次怎么调都会歪。扶住它，退出这一页再进来，重新调');
      _asked = const {};
      final hard = ids.where((i) => _crooked[i] == true && holds(i) != false).toList();
      if (hard.isNotEmpty) throw _Say('${jointNames(hard)}刚才没写准。先扶住它，松开重摆一次');
      if (list) await _unlock();
      final t0 = DateTime.now();
      if (_stop) return _broke(); // 按了卸力、会话没了：页面自己会说
      // 列表上不等它静下来：马上撑住，点确认时再核对动没动过
      final why = list ? null : await _steady(ids);
      if (_stop) return _broke();
      if (why != null) throw _Say(why);
      if (DateTime.now().difference(t0) > patience) throw _Say('刚才停了一下。扶好，再点一次「$_button」');
      // 先撑住再量：软着的时候一颗一颗写，后面几颗手一抖就歪了
      final on = await _hold(ids);
      if (_stop) return _broke();
      if (frame == null) throw _Say('读不到舵机，等几秒再点「$_button」');
      final plan = await _plan(ids);
      if (_stop) return _broke();
      final bad = [
        for (final i in ids)
          if (!on.contains(i) || plan[i] == null) i,
      ];
      if (bad.isNotEmpty) throw _Say('${jointNames(bad)}没反应。看看插头松没松，再扶住它重摆一次');
      final never = {..._neverSet, ..._crooked.keys}; // 上次写歪的，跟它比差多少也不作数
      final far = {
        for (final i in ids)
          if (degOf(plan[i]! - mid).abs() > (never.contains(i) ? 30 : 10)) i: degOf(plan[i]! - mid).abs(),
      };
      final stance = _likeStance(plan);
      if (!list && far.isEmpty && !stance) return _write(ids, plan);
      ask = ZeroAsk(far, stance, {for (final i in ids) i: degOf(plan[i]! - mid)});
      _asked = plan;
    });
    return ask;
  }

  /// 页面上那个键现在叫什么
  String get _button => _list ? '中位' : '摆好了';
  bool _list = false;

  static const _wait = '刚断了一下，正在看写上没有，等几秒再点';

  /// 停在半路，还什么都没写。连着的，页面自己会说是卸了力还是停了；断了一下的，数字悄悄没了像是记好了，要说一句
  void _broke() {
    if (state == null) throw _Say('刚才断了一下，没记上。扶住它，重摆一次');
  }

  Map<int, int?> _asked = const {};

  /// 问过了，就按现在的样子写
  Future<bool> zeroAnyway(List<int> ids) => _do('zero', () async {
    if (checking) throw _Say(_wait);
    final asked = _asked;
    if (ids.isEmpty || ids.any((i) => asked[i] == null)) throw QError('superseded'); // 问的不是它（换了一只）
    if (latched) throw _Say('刚才卸过力。重新摆好，再点「$_button」');
    final f = frame; // 手上的可能还是上力以前的，等一帧新的
    final plan = await _plan(ids);
    if (!await _until(() => _stop || frame != null && !identical(frame, f), 2)) throw _Say('读不到舵机，等几秒再点「$_button」');
    if (_stop) return;
    if (ids.any((i) => holds(i) != true || plan[i] == null || (plan[i]! - asked[i]!).abs() > shake)) {
      throw _Say('它刚才动了一下。扶住它，重摆一次');
    }
    await _write(ids, plan);
  });

  /// 从来没调过零位的：装上去什么样就什么样，差得多也正常
  Set<int> get _neverSet {
    final items = (state?['commit'] is Map) ? (state!['commit'] as Map)['items'] : null;
    for (final x in items is List ? items : const []) {
      if (x is Map && x['key'] == 'servo' && x['missing'] is List) {
        return {
          for (final e in zeroJoints.entries)
            if ((x['missing'] as List).contains(e.value)) e.key,
        };
      }
    }
    return zeroJoints.keys.toSet();
  }

  /// 都停稳：最近 0.8 秒里每颗上下不超过 [shake] 步。等 4 秒还不行就算了，返回为什么
  Future<String?> _steady(List<int> ids) async {
    final seen = <List<int?>>[];
    Object? last;
    Iterable<int?> of(int k) => seen.map((s) => s[k]);
    bool gap(int k) => of(k).contains(null) && of(k).any((x) => x != null);
    bool still(int k) {
      final v = of(k).nonNulls;
      return v.isEmpty || v.reduce(math.max) - v.reduce(math.min) <= shake;
    }

    final ks = [for (var k = 0; k < ids.length; k++) k];
    final ok = await _until(() {
      if (_stop) return true;
      final f = frame;
      if (f == null || identical(f, last)) return false;
      last = f;
      seen.add([for (final i in ids) raw(i)]);
      if (seen.length > 8) seen.removeAt(0);
      // 一直读不到的不在这里卡着，让下一步说是哪一颗
      return seen.length == 8 && ks.every((k) => !gap(k) && still(k));
    }, 4);
    if (ok) return null;
    if (frame == null || seen.length < 8) return '读不到舵机，等几秒再点「$_button」';
    final loose = [for (final k in ks) if (gap(k)) ids[k]];
    return loose.isEmpty ? '还在晃。扶住别动，再点一次「$_button」' : '${jointNames(loose)}时有时无。看看插头松没松，再点一次「$_button」';
  }

  /// 各颗现在的读数；读不到的是 null
  Future<Map<int, int?>> _plan(List<int> ids) async {
    final d = await _op({'op': 'calib_plan', 'ids': ids.join(',')});
    if (d['sim'] == true) throw _Say('它现在是演示模式，没接上舵机。关机再开试试');
    return {
      for (final x in d['rows'] is List ? d['rows'] as List : const [])
        if (x is Map && x['id'] is num) (x['id'] as num).toInt(): x['pos'] is num ? (x['pos'] as num).round() : null,
    };
  }

  /// 官方站姿：髋俯仰和踝各弯 26° 左右，脖子和头各 20° 左右。以前调过零位的，站着时读到的就是这几个数
  static bool _likeStance(Map<int, int?> plan) {
    bool at(int id, double deg) => plan[id] != null && (degOf(plan[id]! - mid).abs() - deg).abs() <= 5;
    return at(22, 26) && at(24, 26) || at(12, 26) && at(14, 26) || at(30, 20) && at(31, 20);
  }

  /// [plan]：刚量到的读数
  Future<void> _write(List<int> ids, Map<int, int?> plan) async {
    // 先记下再发：发出去以后 App 被关掉、换了一只，原来那只都可能写上了
    _prior ??= unsaved;
    _remember(true);
    final t = _Try([...ids], plan, {for (final i in ids) i: _stale.contains(i) ? null : _offset(i)}, {...touched});
    final Map<String, dynamic> d;
    try {
      d = await _op({'op': 'calibrate', 'ids': ids.join(',')}, 60);
    } on QError catch (e) {
      if (isMoot(e)) rethrow;
      if (isUnsure(e)) {
        _touch(ids);
        _unsure = t; // 连回来以后看读数，见 _settle
        return;
      }
      // 写完了、正要上力的时候卸了力：它回「没做」，其实零位已经写进去了，偏移也没重读
      if (RegExp('卸了力|没打开|出错').hasMatch(e.detail ?? '')) {
        _touch(ids);
        _stale.addAll(ids);
      }
      _untouched();
      rethrow;
    }
    t.ids.forEach(_goals.remove); // 写完它撑在现在的位置，原来的目标不算了
    final ok = t.ok = _ids(d['ok']);
    _backups.add(t.backup = _Backup(d['backup'] is String ? d['backup'] as String : null, t.ids));
    _stale.removeAll(ids);
    if (ok.isNotEmpty) _touch(ok);
    final soft = <int>[];
    try {
      // 写成的会自己撑住，没撑住的再叫一次。它一颗都没去撑的，是卸过力或者在交还：不能再叫
      if (d['hold'] is Map) {
        final on = _ids((d['hold'] as Map)['on']);
        soft.addAll(ok.where((i) => !on.contains(i)));
        if (soft.isNotEmpty && !_stop) soft.removeWhere((await _hold(soft)).contains);
      }
      // 它说成了只表示写进去了。再读一遍，等到这以后的画面：写进去的偏移要和刚才量的对得上，
      // 对不上就是写的时候有人动了它。说没成的也看：可能写到一半才出的错
      await _plan(ids);
      final f = frame;
      await _until(() => !identical(frame, f) && ok.every((i) => raw(i) != null), 2);
      if (frame == null || identical(frame, f)) {
        _unsure = t; // 画面卡住了：等看得到再说
        return;
      }
    } on QError catch (e) {
      if (!isUnsure(e)) rethrow;
      _unsure = t;
      return;
    }
    final bad = _judge(t);
    nudged.removeAll(ok.where((i) => !bad.contains(i)));
    _untouched();
    if (bad.isNotEmpty) throw _Say(_failed(bad));
    if (soft.isNotEmpty) throw _Say('${jointNames(soft)}调好了，但没撑住，先扶着');
  }

  /// 这次调的全部退回去
  /// [last]：只撤最近一次
  Future<bool> restore({bool last = false}) => _do('undo', () async {
    if (checking) throw _Say(_wait);
    if (latched) await _op({'op': 'unlatch'});
    while (_backups.isNotEmpty) {
      final b = _backups.last, ids = b.ids, f = frame;
      // 它只撤最近的一份。这以后别处又调过、撤过的话，一撤就撤到别人的。等一帧新的再看
      List<int> other() => [
        for (final i in b.after.keys)
          if (_differs(i, b.after[i])) i,
      ];
      if (!await _until(() => frame != null && !identical(frame, f) && other().isEmpty, 2)) {
        if (frame == null || identical(frame, f)) throw QError('timeout');
        done.removeAll(other());
        _backups.clear();
        throw _Say('电脑上也调过，恢复不了。最好重新调一遍');
      }
      final Map<String, dynamic> d;
      try {
        d = await _op({'op': 'undo'}, 30);
      } on QError catch (e) {
        // 卸了力、在交还：它一颗都没动，备份还在，能再点
        if (isMoot(e) || !isUnsure(e) && !RegExp('没有可撤销|出错').hasMatch(e.detail ?? '')) rethrow;
        _backups.clear();
        done.clear();
        throw _Say(isUnsure(e) ? '刚断了一下，不知道恢复没有。最好重新调一遍' : '没恢复成。最好重新调一遍');
      }
      _backups.removeLast();
      final ok = _ids(d['ok']), bad = _keys(d['bad']);
      // 撤的不是刚才那次：电脑上也动过。断过线的那次没拿到名字，看是不是那几颗
      final ours = b.file == null ? setEquals({...ok, ...bad}, ids.toSet()) : d['backup'] is! String || d['backup'] == b.file;
      if (!ours || bad.isNotEmpty) {
        _backups.clear();
        done.clear();
        throw _Say('没全恢复。最好重新调一遍');
      }
      done.removeAll(ids);
      _stale.removeAll(ids);
      ids.forEach(_crooked.remove);
      ids.forEach(_goals.remove);
      nudged.removeAll(ids);
      touched.removeAll(ids.where((i) => !_backups.any((b) => b.ids.contains(i))));
      if (last) break;
    }
    _untouched();
  });

  // ---------- 回零位看看、一颗一颗微调
  /// 微调过、还没记成零位的
  final Set<int> nudged = {};

  /// 叫它撑在哪：微调从这里接着加。从读数加的话，腿往下坠着几度，点了反而往回走
  final Map<int, int> _goals = {};
  bool _halt = false;

  /// 离零位这么多度以内算走到了：它撑得软，腿自己会坠几度
  static const reach = 5.0;

  /// 差这么多度还没跟上，就是卡住了
  static const jam = 8.0;

  void _lookOver() {
    nudged.clear();
    _goals.clear();
  }

  /// 不是在这里调的零位，人自己说调过：动之前多说一句
  bool get onlySaid => _neverSet.any((i) => !done.contains(i)) && _marked;
  bool get _marked {
    final c = state?['commit'], items = c is Map ? c['items'] : null;
    return items is List && items.any((x) => x is Map && x['key'] == 'servo' && x['ok'] == true);
  }

  /// 现在不能回零位的原因；能就是 null。没调过的不知道零位在哪，一动可能顶坏
  String? get lookBlock {
    final never = [for (final i in zeroJoints.keys) if (_neverSet.contains(i) && !done.contains(i)) i];
    if (never.isNotEmpty && !_marked) return never.length == zeroJoints.length ? '还没调过零位，先调一遍' : '${jointNames(never)}还没调过零位，先调好';
    if (_crooked.isNotEmpty) return '${jointNames(_crooked.keys)}没调准，先重新调';
    return null;
  }

  /// 全身慢慢回到零位，撑着给人看。人要先托住，脚离开桌面
  Future<bool> look() async {
    var there = false;
    final ran = await _do('look', () async {
      const all = zeroJoints;
      if (checking) throw _Say(_wait);
      if (lookBlock case final String why) throw _Say(why);
      _halt = false;
      await _unlock();
      nudged.clear();
      bool off() => _halt || _stop;
      void cut() {
        if (state == null) throw _Say('刚才断了一下。扶住它，再点一次「回零位」');
      }

      if (off()) return cut();
      if (frame == null) throw _Say('读不到舵机，等几秒再点「回零位」');
      final mute = all.keys.where((i) => raw(i) == null);
      if (mute.isNotEmpty) throw _Say('${jointNames(mute)}没反应，看看插头松没松');
      final on = await _hold(all.keys.toList());
      if (off()) return cut();
      final weak = all.keys.where((i) => !on.contains(i));
      if (weak.isNotEmpty) throw _Say('${jointNames(weak)}没撑住，没动它。先扶着，看看插头松没松');
      double gone(int i) => degOf((raw(i) ?? mid) - mid).abs();
      final most = all.keys.map(gone).reduce(math.max);
      if (most > 120) throw _Say('${jointNames(all.keys.where((i) => gone(i) > 120))}离零位太远，没动它。先用手摆');
      final secs = (most / 25).clamp(3.0, 6.0);
      _goals.addAll({for (final i in all.keys) i: mid});
      await _op({
        'op': 'move',
        'goals': {for (final i in all.keys) '$i': mid},
        'seconds': secs,
        'mode': 'profile',
        'acc': 30,
      });
      bool short(int i) => raw(i) == null || gone(i) > reach;
      await _until(() => off() || frame != null && !all.keys.any(short), secs + 2);
      if (off()) return cut();
      if (frame == null) throw _Say('读不到舵机。先扶住它，再点一次「回零位」');
      final late = all.keys.where(short).toList();
      if (late.isEmpty) {
        there = true;
        return;
      }
      _goals.clear();
      await _op({'op': 'stop'}); // 别一直顶着
      throw _Say('${jointNames(late)}没到位，看看有没有卡住');
    });
    return ran && there;
  }

  /// 正在回零位时停在原地，还撑着
  Future<void> halt() async {
    if (doing != 'look' && doing != 'turn' || _halt) return;
    _halt = true;
    _goals.clear();
    try {
      await _op({'op': 'stop'});
    } catch (e) {
      if (!isMoot(e)) note = '没停住，点「卸力」。先扶住它';
      _tell();
    }
  }

  /// 这一颗转 [deg] 度
  Future<bool> nudge(int id, double deg) => _do('nudge', () async {
    if (checking) throw _Say(_wait);
    if (latched) return;
    final now = raw(id);
    if (now == null) throw _Say('读不到${jointName(id)}，等几秒再点');
    if (holds(id) != true) throw _Say('${jointName(id)}松着，先点「保持」');
    final from = _goals[id] ?? now;
    if (degOf(from - now).abs() > jam) {
      _goals[id] = now;
      await _op({'op': 'goal', 'id': id, 'pos': now});
      throw _Say('${jointName(id)}转不动，看看有没有卡住');
    }
    final to = from + (deg * 4096 / 360).round();
    if (to < 0 || to > 4095) throw _Say('${jointName(id)}转到头了，先用手摆');
    await _op({'op': 'goal', 'id': id, 'pos': to});
    _goals[id] = to;
    _crooked.updateAll((i, v) => v && i != id);
    (to - mid).abs() <= 3 ? nudged.remove(id) : nudged.add(id);
  });

  /// 卸过力、锁着的先解开。只在人自己点了「保持」「回零位」时用
  Future<void> _unlock() async {
    if (!latched) return;
    await _op({'op': 'unlatch'});
    if (!await _until(() => !latched, 2)) throw QError('timeout');
  }

  /// 列表上的「保持 / 松」：撑住，或者松开。只管松紧，调好的还算调好
  Future<bool> hold(List<int> ids, bool on) => _do('hold', () async {
    if (checking) throw _Say(_wait);
    if (!on) {
      final off = _ids((await _torque(false, ids))['off']).toSet();
      if (!off.containsAll(ids)) throw _Say('没松开，再点一次');
      return;
    }
    await _unlock();
    final ok = await _hold(ids);
    final bad = ids.where((i) => !ok.contains(i));
    if (bad.isNotEmpty) throw _Say('${jointNames(bad)}没撑住，看看插头松没松');
  });

  /// 拖滑块：松手以后慢慢转过去，一秒最多 45 度
  Future<bool> turn(int id, int pos) => _do('turn', () async {
    if (checking) throw _Say(_wait);
    if (latched) return;
    final now = raw(id), to = pos.clamp(0, 4095);
    if (now == null) throw _Say('读不到${jointName(id)}，等几秒再拖');
    if (holds(id) != true) throw _Say('${jointName(id)}松着，先点「保持」');
    _halt = false;
    final secs = math.max(.5, degOf(to - now).abs() / 45);
    await _op({
      'op': 'move',
      'goals': {'$id': to},
      'seconds': secs,
      'mode': 'profile',
      'acc': 30,
    });
    _goals[id] = to;
    _crooked.updateAll((i, v) => v && i != id);
    (to - mid).abs() <= 3 ? nudged.remove(id) : nudged.add(id);
    bool there() => raw(id) != null && degOf(raw(id)! - to).abs() <= reach;
    await _until(() => _halt || _stop || there(), secs + 1.5);
    if (_halt || _stop || there()) return;
    _goals.remove(id);
    await _op({'op': 'stop'}); // 别一直顶着
    throw _Say('${jointName(id)}没转到，看看有没有卡住');
  });

  /// 交还：它马上全身软下来，再启动好就能遥控。点之前要让人扶住
  Future<bool> close() => _do('close', () async {
    try {
      await _cmd('servo.close', {}, 90);
    } on QError catch (e) {
      final raw = e.detail ?? '';
      if (raw.contains('没写回')) throw _Say('它已经软了，但还没退出来。再点一次');
      if (raw.contains('没做完')) throw _Say('还没弄完，等几秒再点一次');
      if (isUnsure(e)) _known = DeskPhase.closing; // 连回来看它交还没有，见 _watch
      rethrow;
    }
    mine = false;
    _backups.clear();
  });

  /// 走了，没有调任何东西：松着就让它自己启动回来，撑着的不动
  void leaveIdle() {
    if (!mine || doing != null || !r.studioReady) return;
    mine = false;
    unawaited(r.studio.cmd('servo.close', {'if_idle': true}, const Duration(seconds: 90)).then((_) {}, onError: (_) {}));
  }

  /// 主程序起来了：能遥控、能保存
  bool get up {
    final st = state;
    return st != null && phase == DeskPhase.closed && _running(st);
  }

  /// 保存好了：这次调的都算数，不用再记
  void saved() {
    done.clear();
    _kept.clear();
    _crooked.clear();
    touched.clear();
    _backups.clear();
    _owed = false;
    _prior = null;
    _remember(false);
    _tell();
  }
}
