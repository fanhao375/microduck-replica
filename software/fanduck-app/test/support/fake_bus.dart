// 假的舵机总线：一只鸭子上的 Studio 舵机会话 + 15 颗舵机，接在 harness.dart 的假 Studio 后面。
// 照 microduck-replica 的 studio/app.py、servo.py、servo_ops.py、commit.py 写，拒绝的原话照抄。
// 时间走测试里的假钟：0.1 秒推一次 state 帧、一次 servo 帧；校一颗要 0.1 秒，这段时间它不读舵机。
import 'dart:async';
import 'dart:math';

import 'package:fanduck/robot/calib_zero.dart';
import 'package:fanduck/robot/errors.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'harness.dart';

QError refused(String why) => QError('refused', why);

/// 一圈 4096 步
int steps(num deg) => (deg * 4096 / 360).round();

class FakeServo {
  FakeServo(this.id, this.home, this.sign) : phys = home;
  final int id;

  /// 读数 = 原始 + [sign] × 偏移。HD-1910 是减；后端说手册没写死，加的也要对得上
  final int sign;

  /// 关节正好摆在零位时，编码器的原始读数。零位校得准不准拿它量
  final int home;

  /// 现在的原始读数。松着时跟着手走，撑着时不动
  int phys;

  /// 舵机里存的偏移
  int off = 0;
  int torque = 0;

  /// 正在自己转：从哪到哪（原始读数）、什么时候开始、几秒
  (int, int, double, double)? go;

  /// 卡住了，转不动
  bool stuck = false;

  /// 重力坠着，离目标差几步
  int sag = 0;

  /// 插头松了，不应答
  bool mute = false;

  /// 上不了力 / 写不进零位，值是它说的原因
  String? noTorque, noZero;

  int get pos => (phys + sign * off) % 4096;

  /// 让现在的样子读成 [raw]：0x0B 位置校准
  void zeroAt([int raw = 2048]) => off = sign * (raw - phys);

  /// 存着的零位偏了几度：0 是正好
  double get wrong => ((home + sign * off) % 4096 - 2048) * 360 / 4096;
}

/// 测试在它做到一半时插一脚
typedef Hook = FutureOr<void> Function();

class FakeDuck {
  FakeDuck({this.posture = 'holding', this.old = 5, this.centered = true, int sign = -1}) {
    final rnd = Random(3);
    for (final id in ids) {
      // 舵盘装上去是什么角度没准；以前校过的，现在偏了 [old] 度
      final s = servos[id] = FakeServo(id, centered ? 1500 + rnd.nextInt(1000) : 2048 + steps(rnd.nextInt(41) - 20), sign);
      if (centered) {
        s.zeroAt(2048 - steps(old));
        _records[id] = -100;
      }
      if (posture != 'limp' && posture != 'absent') s.torque = 1;
    }
    _missing = _countMissing();
  }

  static final ids = [...ZeroPart.left.ids, ...ZeroPart.head.ids, ...ZeroPart.right.ids]; // 和 robotd 的 JOINT_NAMES 一个顺序
  final Map<int, FakeServo> servos = {};

  /// 以前的零位偏了几度
  final double old;

  /// 以前一键校过零位没有
  final bool centered;

  // ---------- 手
  /// 松着的关节被摆在离真零位几步的地方
  final Map<int, int> hand = {for (final i in ids) i: 0};

  /// 手抖：读数上下几步
  int shake = 2;

  /// 一卸力就垂下去几步（没人扶着）
  int slump = 0;
  final _rnd = Random(7);

  /// 摆成离零位 [deg] 度
  void pose(Iterable<int> ids, double deg) {
    for (final i in ids) {
      hand[i] = steps(deg);
    }
  }

  // ---------- 会话（servo.py 的 ServoSession）
  /// closed / opening / open
  String session = 'closed';
  bool sim = false, latched = false, closing = false, relaxing = false;
  String port = '/dev/ttyS2';

  /// 它把偏移的方向认反了（probe_offset_sign：校准前动 1 步看读数往哪边走，那会儿松着、手一抖就认反）：
  /// 「补下垂」补反，写进去的歪两倍。这次会话里一直这样，重新开一次才会再认
  bool backward = false;

  /// 正在校准 / 撤销：不读舵机
  bool _calib = false;
  int _busy = 0;
  final Map<int, (int, double)> _seen = {}; // 最近一次读到的读数、什么时候读的
  final Map<int, int?> _torqueSeen = {}, _offSeen = {};
  double _torqueAt = 0;

  /// eeprom-*.json：名字、每颗原来的偏移
  final backups = <(String, Map<int, int>)>[];
  int _serial = 0;

  // ---------- 主程序
  /// 主程序在的时候的姿势（walking / holding / sitting / limp / starting / commissioning / absent …）
  String posture;
  Map<String, dynamic>? hold;
  String? orphan, givebackError;
  double? _handedAt, _conflictAt;
  bool? _softened;

  /// 交还以后主程序起不来
  String? wontStart;

  /// 给它多少电
  num pct = 80;

  /// 主程序不在
  bool get _away => const {'absent', 'unknown'}.contains(posture);

  /// 叫它卸力它不理
  bool deaf = false;

  /// 停主程序不成：小助手给的原因
  String? takeFails;

  // ---------- 写进主程序（commit.py）
  /// 老版本没有「写进主程序」：state 里没有这一块
  bool hasCommit = true;
  final Map<int, double> _records = {}; // servo-centered.json：什么时候校的
  double committedAt = -50;
  List<String> _missing = const [];
  bool _dirty = false;
  List<String> _countMissing() => [for (final i in ids) if (!_records.containsKey(i)) zeroJoints[i]!];

  // ---------- 测试插一脚的地方
  /// 校到这一颗之前
  final Map<int, Hook> beforeZero = {};

  /// 全写完了，正要重新上力
  Hook? beforeHold;

  /// 收到「上力」、还没做
  Hook? beforeTorque;

  /// 校准做完、还没回话
  Hook? afterZero;

  /// 一颗校多久
  Duration each = const Duration(milliseconds: 100);

  /// 下一条 [op] 就这么拒
  final Map<String, String> refuseNext = {};

  /// 舵机里真的写了几次零位：断线以后绝不能多写
  final Map<int, int> writes = {};

  /// 不该发生的事。每条测试收尾都要是空的
  final wrongs = <String>[];

  // ---------- 时间
  double now = 0;
  Timer? _tick;
  BusRobot? _at;

  /// 停推：画面冻住（WiFi 卡了，还没断）
  bool quiet = false;
  double _pushed = 0;

  void start() => _tick ??= Timer.periodic(const Duration(milliseconds: 100), (_) => _step());
  void stop() => _tick?.cancel();

  void _step() {
    now += .1;
    if (session == 'open' && !_calib) _poll();
    if ((now * 10).round() % 10 == 0) {
      // commit.reload 一秒最多看一次文件
      _missing = _countMissing();
      _dirty = _records.values.any((t) => t > committedAt);
    }
    final r = _at;
    if (r == null || !r.studio.ready || r.studio.duck != this) return;
    if (quiet) {
      for (final k in r.studio.lastFrameAt.keys.toList()) {
        r.studio.lastFrameAt[k] = DateTime.now().subtract(Duration(milliseconds: ((now - _pushed) * 1000).round()));
      }
      return;
    }
    _pushed = now;
    r.studio.push(stateFrame());
    r.studio.push(servoFrame());
    r.changed();
  }

  void _poll() {
    for (final s in servos.values) {
      if (s.mute) continue;
      if (s.torque == 0) s.go = null;
      if (s.go case (final a, final b, final t0, final sec) when !s.stuck) s.phys = (a + (b - a) * (sec <= 0 ? 1 : ((now - t0) / sec).clamp(0, 1))).round();
      if (s.torque == 0) s.phys = s.home + hand[s.id]! + (shake == 0 ? 0 : _rnd.nextInt(shake * 2 + 1) - shake);
      _seen[s.id] = (s.pos, now);
    }
    if (now - _torqueAt >= 1) _readTorque();
  }

  void _readTorque() {
    _torqueAt = now;
    for (final s in servos.values) {
      _torqueSeen[s.id] = s.mute ? null : s.torque;
    }
  }

  void _readOff(Iterable<int> ids) {
    for (final i in ids) {
      _offSeen[i] = servos[i]!.mute ? null : servos[i]!.off;
    }
  }

  /// 写完以后重读这几颗（refresh_static）：一颗一颗来，中间推出去的画面只更新了一半
  Future<void> _reread(List<int> ids) async {
    final half = ids.length ~/ 2;
    _readOff(ids.take(half));
    if (half > 0) await _wait(.1);
    _readOff(ids.skip(half));
  }

  Map<String, dynamic> servoFrame() => {
    't': 'servo',
    'state': session,
    'error': null,
    'sim': sim,
    'source': session == 'open' ? 'bus' : 'robotd',
    'port': sim ? '演示（没接舵机）' : port,
    'latched': latched,
    'closing': closing,
    'relaxing': relaxing,
    'holding': _torqueSeen.values.where((t) => t == 1).length,
    'rows': [
      if (session == 'open')
        for (final i in ids)
          {
            'id': i,
            'raw': _seen[i]?.$1,
            'torque': _torqueSeen[i],
            'fresh': _seen[i] != null && now - _seen[i]!.$2 < .5,
            'age_ms': _seen[i] == null ? null : ((now - _seen[i]!.$2) * 1000).round(),
            'offset': _offSeen[i],
            'temp': 38,
            'temp_limit': 70,
          },
    ],
  };

  Map<String, dynamic> stateFrame() {
    final on = session != 'closed';
    final soft = on ? _torqueSeen.values.every((t) => t == 0) : _softened == true || posture == 'limp';
    return {
      't': 'state',
      'robotd_ok': on || !_away,
      'posture': on ? 'servo_session' : posture,
      'battery': {'pct': pct, 'volts': 7.6},
      'hold': hold,
      'estop': !on && orphan != null && _away
          ? {'state': 'unavailable', 'why': '上次 Studio 退出时可能还有舵机保持着：去舵机页接管后才能卸力'}
          : {'state': soft ? 'confirmed' : 'ready', 'why': ''},
      'servo_session': on
          ? {
              'state': session,
              'holding': _torqueSeen.values.where((t) => t == 1).length,
              'latched': latched,
              'unknown': _torqueSeen.values.where((t) => t == null).length,
              'restored': false,
              'closing': closing,
              'port': sim ? '演示（没接舵机）' : port,
            }
          : null,
      'servo_handback_s': !on && _handedAt != null ? (now - _handedAt!).floor() : null,
      'servo_giveback_error': givebackError,
      'servo_orphan': !on && orphan != null ? {'why': orphan} : null,
      'servo_conflict_s': !on && _conflictAt != null ? (now - _conflictAt!).floor() : null,
      if (hasCommit)
        'commit': {
          'dirty': _dirty,
          'dirty_why': [if (_dirty) '舵机零位记录比上次成功写入新'],
          'items': [
            {'key': 'servo', 'ok': _missing.isEmpty, 'missing': _missing},
          ],
        },
    };
  }

  // ---------- 命令
  Future<void> _wait(num seconds) => Future<void>.delayed(Duration(milliseconds: (seconds * 1000).round()));

  /// [phone]：手机发来的。别的页面发的不归 App 管
  Future<dynamic> handle(String name, [Map<String, dynamic> args = const {}, bool phone = false]) async {
    if (phone && args['op'] == 'torque' && args['on'] == 1 && latched) wrongs.add('卸了力，App 又让它上力：$args');
    if (phone && args['op'] == 'calibrate' && _parse(args['ids']).any((i) => servos[i]!.torque != 1)) wrongs.add('软着就写零位：$args');
    switch (name) {
      case 'relax':
        return relax();
      case 'servo.ports':
        return {'ports': <Object>[], 'port': port, 'sim': sim, 'state': session};
      case 'servo.open':
        return _open(args);
      case 'servo.close':
        return _close(args);
      case 'servo.op':
        return _op(args);
    }
    throw refused('这一版还不支持「$name」');
  }

  /// 电脑上的页面做一件事，等它做完
  Future<dynamic> pc(Bench b, String name, [Map<String, dynamic> args = const {}]) => b.wait(handle(name, args));

  /// app.py run_relax → servo.relax_all / robotd.relax
  Future<void> relax() async {
    if (session == 'open') {
      latched = true;
      _drop();
      _readTorque();
      final bad = [for (final s in servos.values) if (s.mute) s.id];
      _at?.studio.push({
        't': 'log',
        'entry': {'cat': '安全', 'level': bad.isEmpty ? 'info' : 'error', 'msg': bad.isEmpty ? '总线卸力：15 颗全部确认（12 ms）' : '总线卸力：${bad.length} 颗没确认'},
      });
      if (bad.isNotEmpty) throw refused('${bad.length} 颗没确认：$bad');
      return;
    }
    if (orphan != null && _away) throw refused('上次 Studio 退出时可能还有舵机保持着：先去舵机页接管总线才能卸力（急的话关电源）');
    if (deaf) return;
    await _wait(.2);
    _drop();
    hold = null;
    _softened = true;
    if (posture != 'commissioning') posture = 'limp';
  }

  void _drop() {
    for (final s in servos.values) {
      if (s.mute) continue;
      if (s.torque == 1 && slump > 0) hand[s.id] = s.phys - s.home + slump;
      s.torque = 0;
    }
  }

  Future<void> _open(Map<String, dynamic> args) async {
    final p = args['port'];
    if (session == 'closed' && const {'walking', 'policy', 'homing'}.contains(posture)) {
      throw refused('鸭子在走或者策略在跑：先停下或坐下，再进舵机页（现在只读）');
    }
    if (p is String) {
      if (session == 'open' && ((p == 'sim') != sim || p != 'sim' && p != port)) throw refused('调舵机中不能换串口：先点「交还主程序」，再换');
      sim = p == 'sim';
      if (!sim) port = p;
    }
    if (session != 'closed') return;
    if (takeFails != null) throw refused(takeFails!);
    session = 'opening';
    await _wait(.6);
    session = 'open';
    latched = backward = false;
    orphan = givebackError = null;
    _handedAt = _conflictAt = null;
    _seen.clear();
    _readTorque();
    _readOff(ids);
  }

  /// 离开时没交还的原因（它回的是 ok，原因写在旁边）
  String? kept;

  Future<void> _close(Map<String, dynamic> args) async {
    if (session != 'open') return;
    if (args['if_idle'] == true) {
      _readTorque();
      final on = _torqueSeen.values.where((t) => t == 1).length;
      kept = _calib ? '正在校准' : on > 0 ? '$on 颗保持着' : null;
      if (kept != null) return;
    }
    closing = true;
    try {
      for (var i = 0; _busy > 0; i++) {
        if (i >= 100) throw refused('还有舵机操作没做完（calibrate），等了 10 秒：没交还。等它做完再点「交还主程序」');
        await _wait(.1);
      }
      latched = true;
      _drop();
      _readTorque();
      await _wait(.2); // 逐颗回读、写回速度，这一会儿画面上是「正在交还」
      if (refuseNext.remove('close') case final String why) throw refused(why);
      session = 'closed';
    } finally {
      closing = false;
    }
    unawaited(boot());
    while (_handedAt != null && givebackError == null) {
      await _wait(.1);
    }
  }

  /// 主程序起回来（照老规矩全卸着）
  Future<void> boot() async {
    _handedAt = now;
    posture = 'absent';
    await _wait(1.5);
    if (wontStart != null) {
      givebackError = wontStart;
      return;
    }
    posture = 'starting';
    await _wait(2);
    posture = 'limp';
    _handedAt = null;
  }

  /// 主程序起得慢：Studio 一连上它就不再数「交还了几秒」，可那句「没起来」是后来才写上的，没人去擦
  void lateUp() => _handedAt = null;

  /// Studio 自己重开了（出错、升级）：舵机该撑着的还撑着，过 [after] 秒才把会话接回来。
  /// [why]：没接上的原因
  Future<void> restart({num after = 3, String? why}) async {
    session = 'closed';
    posture = 'absent';
    await _wait(after);
    if (why != null) {
      orphan = why;
      return;
    }
    session = 'open';
    latched = backward = false;
    _seen.clear();
    _readTorque();
    _readOff(ids);
  }

  /// 主程序被人手动起来了：Studio 关总线，不写舵机；它起来时全松开
  void conflict() {
    session = 'closed';
    latched = false;
    _conflictAt = now;
    _drop();
    posture = 'limp';
  }

  Future<Map<String, dynamic>> _op(Map<String, dynamic> a) async {
    if (closing) throw refused('正在交还主程序：舵机操作不收了');
    if (session != 'open') throw refused('舵机总线还没接管：刷新舵机页重试');
    final op = '${a['op']}';
    if (refuseNext.remove(op) case final String why) throw refused(why);
    _busy++;
    try {
      switch (op) {
        case 'torque':
          final list = [for (final x in a['ids'] as List? ?? const []) x as int];
          if (a['on'] != 1) return torqueOff(list);
          await beforeTorque?.call();
          if (latched && closing) throw refused('正在交还主程序：卸力锁着，不许再上力');
          latched = false; // 人自己点上力就算解除
          return torqueOn(list);
        case 'calib_plan':
          return {
            'name': '官方零位 2048',
            'rows': [
              for (final i in _parse(a['ids'])) {'id': i, 'joint': zeroJoints[i], 'pos': servos[i]!.mute ? null : _now(servos[i]!), 'target': 2048},
            ],
            'big_deg': 30,
            'sim': sim,
          };
        case 'calibrate':
          return await _calibrate(_parse(a['ids']));
        case 'undo':
          return await _undo();
        case 'move':
          _guard();
          (a['goals'] as Map).forEach((k, v) => _send(int.parse('$k'), v as int, (a['seconds'] as num).toDouble()));
          return {'started': (a['goals'] as Map).length};
        case 'goal':
          _guard();
          _send(a['id'] as int, a['pos'] as int, .1);
          return {'id': a['id'], 'pos': a['pos']};
        case 'stop':
          for (final s in servos.values) {
            s.go = null;
          }
          return {};
        case 'unlatch':
          latched = false;
          return {};
      }
    } finally {
      _busy--;
    }
    throw refused('不认识的指令：$op');
  }

  /// 「20,21」「20-24」→ 编号；空的是全部 15 颗
  static List<int> _parse(dynamic v) => [
    for (final p in ('${v ?? ''}'.isEmpty ? '20-24,30-34,10-14' : '$v').split(','))
      if (p.split('-') case [final a, final b]) ...[for (var i = int.parse(a); i <= int.parse(b); i++) i] else int.parse(p),
  ];

  void _send(int i, int pos, double sec) {
    final s = servos[i]!;
    if (s.torque == 1 && !s.mute) s.go = (s.phys, s.phys + pos - s.pos + s.sag, now, sec);
  }

  /// 当场读一次：松着的跟着手走
  int _now(FakeServo s) {
    if (s.torque == 0) s.phys = s.home + hand[s.id]! + (shake == 0 ? 0 : _rnd.nextInt(shake * 2 + 1) - shake);
    return s.pos;
  }

  void _guard() {
    if (latched) throw refused('刚才全部卸了力：先点「全部扭矩开」或某颗的「保持」，再让它动');
  }

  Map<String, dynamic> torqueOn(List<int> list) {
    final on = <int>[], bad = <String, String>{};
    for (final i in list.isEmpty ? ids : list) {
      final s = servos[i]!;
      if (s.mute) {
        bad['$i'] = '读不到位置，没开扭矩（开了可能冲向旧目标）';
      } else if (s.noTorque != null) {
        bad['$i'] = s.noTorque!;
      } else {
        _now(s);
        s.torque = 1;
        on.add(i);
      }
    }
    _readTorque();
    return {'on': on, 'bad': bad, 'differ': <String, String>{}, 'gains': {'kp': 5, 'kd': 0, 'limit': 1000, 'source': '主程序默认'}};
  }

  Map<String, dynamic> torqueOff(List<int> list) {
    final off = list.isEmpty ? ids : list;
    for (final i in off) {
      if (!servos[i]!.mute) servos[i]!.torque = 0;
    }
    _readTorque();
    return {'off': off};
  }

  Future<Map<String, dynamic>> _calibrate(List<int> list) async {
    _guard();
    final ok = <int>[], bad = <String, String>{};
    final file = 'eeprom-20261223-${(now * 10).round().toString().padLeft(6, '0')}${_serial++}.json';
    _calib = true;
    try {
      backups.add((file, {for (final i in list) if (!servos[i]!.mute) i: servos[i]!.off}));
      for (final i in list) {
        await beforeZero[i]?.call();
        await Future<void>.delayed(each);
        final s = servos[i]!;
        if (latched) {
          bad['$i'] = '卸力锁住了，后面的没校';
        } else if (closing) {
          bad['$i'] = '在交还主程序，后面的没校';
        } else if (s.mute) {
          bad['$i'] = '备份时读不到，没动它';
        } else if (s.noZero != null) {
          bad['$i'] = s.noZero!;
        } else {
          s.go = null;
          _now(s);
          final off = s.pos - 2048;
          s.zeroAt();
          if (backward && off.abs() > 1) s.off += s.sign * 2 * off;
          writes[i] = (writes[i] ?? 0) + 1;
          _records[i] = now;
          ok.add(i);
        }
      }
    } finally {
      _calib = false;
    }
    final res = <String, dynamic>{'ok': ok, 'bad': bad, 'backup': file, 'big': <String, num>{}};
    if (ok.isNotEmpty && !latched && !closing) {
      await beforeHold?.call();
      _guard(); // 刚好这时候卸了力：整条都拒，可是零位已经写进去了
      res['hold'] = torqueOn(ok);
    }
    await _reread(list);
    await afterZero?.call();
    return res;
  }

  Future<Map<String, dynamic>> _undo() async {
    _guard();
    if (backups.isEmpty) throw refused('没有可撤销的中位校准');
    final (file, was) = backups.last;
    final ok = <int>[], bad = <String, String>{};
    _calib = true;
    try {
      for (final MapEntry(key: i, value: off) in was.entries) {
        await Future<void>.delayed(each);
        if (servos[i]!.mute) {
          bad['$i'] = '卡在「读当前状态」：BusTimeout';
          continue;
        }
        servos[i]!.off = off;
        _records.remove(i);
        ok.add(i);
      }
    } finally {
      _calib = false;
    }
    backups.removeLast(); // 改名 undone-*
    await _reread(ok);
    return {'ok': ok, 'bad': bad, 'backup': file};
  }
}

// ---------- 手机这头

/// 发出去的一条：发给哪只、什么命令、几秒
class Sent {
  Sent(this.duck, this.name, this.args, this.at, this.limit);
  final FakeDuck? duck;
  final String name;
  final Map<String, dynamic> args;
  final double at;
  final Duration limit;

  /// 「servo.op torque 1 [20, 21]」这样，好比对
  @override
  String toString() => [name, for (final e in args.entries) e.key == 'op' ? e.value : '${e.key}=${e.value is String ? "'${e.value}'" : e.value}'].join(' ');
}

class BusStudio extends FakeStudio {
  late BusRobot r;

  /// 连着哪只
  FakeDuck? duck;

  /// WiFi 通不通：不通时重连不上
  bool reach = true;

  /// 发出去的
  final sent = <Sent>[];
  final _waiting = <Completer<dynamic>>{};
  int _conn = 0;

  /// App 自己重连过几次，都在什么时候
  final dials = <double>[];

  /// 这条发出去以后路上丢了：它没收到
  String? lose;

  /// 这条它做了，回话丢了
  String? muteReply;

  @override
  Future<void> open({bool force = false}) async {
    if (status == 'ready') return;
    final no = ++_conn;
    dials.add(duck!.now);
    await null; // studio_link 在这里先关旧的那条
    _to('connecting');
    await Future<void>.delayed(Duration(milliseconds: reach ? 100 : 1000));
    if (no != _conn) return;
    // 连上时 state 还是断线前那份，等它推新的来
    _to(reach ? 'ready' : 'unreachable');
  }

  void _to(String s) {
    status = s;
    r.changed();
  }

  /// 断了：没等到回话的都算 cut，收到过的帧清掉，状态那份留着（studio_link 就是这样）
  void drop({bool reach = false}) {
    this.reach = reach;
    _conn++;
    _fail('cut');
    lastFrame.clear();
    lastFrameAt.clear();
    _to('off');
  }

  void _fail(String code) {
    final all = _waiting.toList();
    _waiting.clear();
    for (final c in all) {
      c.completeError(QError(code));
    }
  }

  /// 换一只：robot.dart 的 _leaveDuck
  void leaveNow() {
    _conn++;
    _fail('superseded');
    lastFrame.clear();
    lastFrameAt.clear();
    state = null;
    _to('off');
  }

  @override
  Future<dynamic> cmd(String name, [Map<String, dynamic>? args, Duration timeout = const Duration(seconds: 15)]) {
    if (!ready) return Future.error(QError(status == 'login' ? 'login' : 'not_connected'));
    final a = args ?? const <String, dynamic>{}, d = duck!, no = _conn, c = Completer<dynamic>();
    cmds.add('$name $args');
    sent.add(Sent(d, name, a, d.now, timeout));
    _waiting.add(c);
    final key = name == 'servo.op' ? '${a['op']}' : name;
    final lost = lose == key, noReply = muteReply == key;
    if (lost) lose = null;
    if (noReply) muteReply = null;
    void back(void Function() f) {
      if (noReply || no != _conn || !_waiting.remove(c)) return;
      f();
    }

    if (!lost) {
      // 路上 20 毫秒
      Future<dynamic>.delayed(const Duration(milliseconds: 20), () => d.handle(name, a, true)).then((v) => back(() => c.complete(v)), onError: (Object e) => back(() => c.completeError(e)));
    }
    final t = Timer(timeout, () {
      if (_waiting.remove(c)) c.completeError(QError('timeout'));
    });
    return c.future.whenComplete(t.cancel);
  }
}

class BusRobot extends FakeRobot {
  BusRobot() {
    _bus.r = this;
  }
  final _bus = BusStudio();
  @override
  BusStudio get studio => _bus;

  bool _gone = false;
  @override
  void changed() => _gone ? null : super.changed();
  @override
  void dispose() {
    _gone = true;
    super.dispose();
  }
}

/// 一张台子：一台手机、一两只鸭子、一个人的手
class Bench {
  Bench(this.t, this.duck) {
    setDucks(r, 3);
    r.studio.status = 'ready';
    _plug(duck);
    r.studio.state = duck.stateFrame();
    z = ZeroDesk.of(r);
    z.addListener(() {
      final say = z.note;
      if (say != null && (notes.isEmpty || notes.last != say)) notes.add(say);
    });
  }
  final WidgetTester t;
  final BusRobot r = BusRobot();
  FakeDuck duck;
  final ducks = <FakeDuck>{};
  late final ZeroDesk z;

  /// 说过的话
  final notes = <String>[];

  BusStudio get studio => r.studio;

  void _plug(FakeDuck d) {
    ducks.add(d);
    d
      .._at = r
      ..start();
    studio.duck = d;
  }

  /// 走 [seconds] 秒
  Future<void> run(num seconds) async {
    for (var i = 0; i < seconds * 10; i++) {
      await t.pump(const Duration(milliseconds: 100));
    }
  }

  /// 走到 [ok]，走了几秒
  Future<double> until(bool Function() ok, {num max = 30, String? what}) async {
    for (var i = 0; i < max * 10; i++) {
      if (ok()) return i / 10;
      await t.pump(const Duration(milliseconds: 100));
    }
    expect(ok(), isTrue, reason: '等了 $max 秒还没有：${what ?? ''}　现在 ${z.phase} doing=${z.doing} note=${z.note}\n${log.join('\n')}');
    return max.toDouble();
  }

  /// 等这件事做完
  Future<T> wait<T>(Future<T> f, {num max = 100}) async {
    T? v;
    Object? err;
    var end = false;
    unawaited(f.then<void>((x) => v = x, onError: (Object e) => err = e).whenComplete(() => end = true));
    await until(() => end, max: max, what: '这一步没做完');
    if (err != null) throw err!;
    return v as T;
  }

  /// 换一只：先断干净，再连上新的
  Future<void> swap(FakeDuck d, [int no = 1]) async {
    r.duckNo++;
    studio.leaveNow();
    r.currentId = r.known[no].id;
    r.changed();
    _plug(d);
    duck = d;
    await run(.3);
    studio.reach = true;
    studio.status = 'ready';
    r.changed();
    await run(.2);
  }

  /// 发出去的，一条一行
  List<String> get log => [for (final s in studio.sent) '$s'];
  List<String> to(FakeDuck d) => [for (final s in studio.sent) if (s.duck == d) '$s'];
  int sent(String like) => log.where((s) => '$s '.startsWith('$like ')).length;

  /// 开始：软下来、接过来
  Future<void> open() async {
    await run(.3);
    expect(await wait(z.open()), isTrue, reason: z.note);
    await run(.2);
  }

  /// 「摆好了」：做完返回要不要先问一句
  Future<ZeroAsk?> zero(Iterable<int> ids) => wait(z.zero([...ids]));

  Future<void> end() async {
    for (final d in ducks) {
      d.stop();
    }
    r.dispose();
    await t.pump(const Duration(seconds: 120)); // 还没响的定时器都让它响完
  }

  /// 不管哪条测试都要守的：只发这几条命令，ids 写全，写的时候都撑着，卸了力不许 App 自己又上力
  void audit() {
    for (final d in ducks) {
      expect(d.wrongs, isEmpty);
    }
    const ops = {'torque', 'calib_plan', 'calibrate', 'undo', 'unlatch', 'move', 'goal', 'stop'};
    for (final s in studio.sent) {
      final a = s.args;
      switch (s.name) {
        case 'relax' || 'servo.ports':
          expect(a, isEmpty, reason: '$s');
        case 'servo.open':
          expect(a.keys.toSet().difference({'port'}), isEmpty, reason: '$s');
          if (a.containsKey('port')) expect('${a['port']}', startsWith('/dev/'), reason: '$s');
        case 'servo.close':
          expect(a.isEmpty || a.length == 1 && a['if_idle'] == true, isTrue, reason: '$s');
        case 'servo.op':
          expect(ops, contains(a['op']), reason: '$s');
          switch (a['op']) {
            case 'torque':
              expect(a.keys.toSet(), {'op', 'on', 'ids'}, reason: '$s');
              expect(a['on'], anyOf(0, 1), reason: '$s');
              expect(a['ids'], isA<List<int>>(), reason: '$s');
              expect(a['ids'], isNotEmpty, reason: '空的是全部 15 颗：$s');
              expect(zeroJoints.keys.toSet().containsAll(a['ids'] as List<int>), isTrue, reason: '$s');
            case 'move':
              expect(a.keys.toSet(), {'op', 'goals', 'seconds', 'mode', 'acc'}, reason: '$s');
              final g = a['goals'] as Map;
              if (g.length == 1) {
                expect(zeroJoints.keys.map((i) => '$i'), contains(g.keys.single), reason: '$s');
                expect(a['seconds'], greaterThanOrEqualTo(.5), reason: '要慢：$s');
              } else {
                expect(g, {for (final i in zeroJoints.keys) '$i': 2048}, reason: '只许全身回零位：$s');
                expect(a['seconds'], greaterThanOrEqualTo(3), reason: '要慢：$s');
              }
            case 'goal':
              expect(a.keys.toSet(), {'op', 'id', 'pos'}, reason: '$s');
              expect(zeroJoints.keys, contains(a['id']), reason: '$s');
              expect(a['pos'], inInclusiveRange(0, 4095), reason: '$s');
            case 'calib_plan' || 'calibrate':
              expect(a.keys.toSet(), {'op', 'ids'}, reason: '$s');
              expect(a['ids'], isA<String>(), reason: '$s');
              expect(a['ids'], matches(RegExp(r'^\d\d(,\d\d)*$')), reason: '$s');
              expect([for (final x in '${a['ids']}'.split(',')) int.parse(x)].every(zeroJoints.containsKey), isTrue, reason: '$s');
            default:
              expect(a.keys, ['op'], reason: '$s');
          }
        default:
          fail('不该发的命令：$s');
      }
    }
  }
}

/// 一条测试一张台子。[prefs] 是手机里记着的
void busTest(String name, Future<void> Function(Bench b) body, {FakeDuck Function()? duck, Map<String, Object> prefs = const {}, bool check = true}) => testWidgets(name, (t) async {
  SharedPreferences.setMockInitialValues(prefs);
  final b = Bench(t, duck?.call() ?? FakeDuck());
  try {
    await t.pump();
    await body(b);
    if (check) b.audit();
  } finally {
    await b.end();
  }
});
