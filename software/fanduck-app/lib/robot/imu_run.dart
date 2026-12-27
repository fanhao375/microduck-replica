import 'dart:async';

import 'calib_flow.dart';
import 'calib_save.dart';
import 'calib_text.dart';
import 'calib_zero.dart';
import 'errors.dart';
import 'imu_wizard.dart';

/// 在手机上校准 IMU，和 Studio 网页「站着校准」同一套：站好，圆盘上前后左右各歪一次 → 它算出安装方向
/// （四元数 w x y z）→ 人看过 → 去「保存」写进去。怎么数在 imu_wizard.dart，算和存都在它那边（imu.op solve、calib.op commit）。
/// 照 microduck-replica studio/imu.py、web/imu.js 写的，真机上还没试过。
///
/// 几条不能破的：
/// - 它一开始走路、一软下来，马上停，叫人放下或扶住：人正抱着它。
/// - 方向做反了也能算出「很好」，走起来就往反方向冲。所以头一下一定是「前」，读到的不是就不收；差得多一定问过人。
/// - 人没点头的不能留在它那边：以后只存零位也会一起写进去。所以先带着 basis_mount_wxyz 算，它只算不记；
///   人看过、点了「保存」，再叫它算一遍，这回才记下来（[keep]），而且只许存这一份（CalibSaver.imuGood）。
enum ImuStage {
  /// 还没开始：看它现在能不能校
  look,
  standing,

  /// 圆盘：人照着做动作
  moving,
  solving,

  /// 算好了：四元数，和原来差多少
  result,
}

/// 现在校不了，先要去做什么
enum ImuBlock {
  /// 正在调舵机
  servo,

  /// 舵机零位还没调
  zero,

  /// 零位调了没保存
  unsaved,

  /// 正在保存，它马上要重启
  saving,

  /// 电脑版上做到一半，或者要在电脑版选型号
  desktop,

  /// 在电脑版上校过了，只差卸力让它重启
  finish,
  sensor,
  booting,

  /// 别处正在校
  busy,
}

class ImuRun extends CalibFlow {
  ImuRun(super.r) {
    _sub = r.frames.listen(_frame);
  }
  late final StreamSubscription<Map<String, dynamic>> _sub;

  @override
  void dispose() {
    _sub.cancel();
    super.dispose();
  }

  ImuStage stage = ImuStage.look;

  /// 没做成、要重做时的一句
  String? note;

  /// 人说 IMU 重新装过、或者上次校反了：存着的方向不算，从头认哪边是前
  bool remounted = false;

  /// 校到一半它自己走起来了：人正抱着，点「卸力」要马上软
  bool wild = false;

  /// 叫它低头，连着两次读到的都是这一边（站着却一直读到躺着的，是 [ImuStep.still]）：人没做反的话，就是存着的方向不对
  ImuStep? turned;

  /// 差得多，要人看过才存
  List<String> doubts = const [];

  /// 圆盘上走到哪了
  DialRun? dial;
  List<dynamic>? _mount;
  Map<String, dynamic>? _result;
  int _tries = 0;

  /// 出厂时和平常的装法比，差多少；平时是 null，看它算的 parts
  Apart? _off;

  /// 状态照来，IMU 的读数却没有，连着几份了
  int _blank = 0;

  /// 人点了「保存」，正叫它记下来
  bool keeping = false;

  /// 每做好一步、做错一次、全算好（可以放下了）：页面响一声、震一下
  void Function(ImuEvent e)? onEvent;

  bool get running => const {ImuStage.standing, ImuStage.moving, ImuStage.solving}.contains(stage);

  // ---------- 它现在怎样
  Map<String, dynamic>? get imu {
    final f = r.frame('imu'), at = r.lastFrameAt['imu'];
    return f == null || at == null || DateTime.now().difference(at) > const Duration(seconds: 3) ? null : f;
  }

  Map<String, dynamic>? get _hold => asMap(state?['hold']);
  bool get factory => (imu?['mode'] ?? state?['mode']) == 'commissioning';
  bool get _verified => asMap(imu?['mount'])?['verified'] == true;

  /// 它的状态、IMU 的都到了
  bool get known => state != null && imu != null;

  ImuBlock? get block {
    final f = imu, st = state, save = CalibSaver.of(r);
    if (save.running) return ImuBlock.saving; // 这时叫它站起来，一重启就塌了
    if (f == null || st == null) return null;
    switch (r.posture) {
      case 'servo_session':
        return ImuBlock.servo;
      case 'absent' || 'starting':
        return ImuBlock.booting;
    }
    final redo = asMap(f['redo']);
    if (redo?['finish_pending'] == true) return ImuBlock.finish;
    if (save.broken || redo?['active'] == true || f['profile_error'] != null || f['metadata_error'] != null || f['mount_protocol_mismatch'] == true) return ImuBlock.desktop;
    // 出厂状态下它也可能说没就绪，读数其实在：看有没有重力
    final dead = r.imuStatus == 'frozen' || r.imuStatus == 'missing' && gravityOf(st) == null;
    if (dead || asMap(f['mount'])?['quat'] is! List) return ImuBlock.sensor;
    final job = asMap(f['job']);
    if (job != null && job['done'] != true && job['failed'] != true) return ImuBlock.busy;
    if (factory) return _servoReady ? null : ImuBlock.zero;
    if (ZeroDesk.of(r).unsaved) return ImuBlock.unsaved;
    return _verified ? null : ImuBlock.desktop;
  }

  bool get _servoReady {
    final items = asMap(state?['commit'])?['items'];
    return items is! List || !items.any((x) => x is Map && x['key'] == 'servo' && x['ok'] == false);
  }

  /// 站好了、停稳了
  bool get standing {
    if (factory) {
      final h = _hold, err = h?['max_error_deg'];
      return h?['stage'] == 'holding' && (h?['imu_calibration_ready'] is bool ? h!['imu_calibration_ready'] == true : err is num && err <= 5);
    }
    return r.posture == 'holding' || r.posture == 'homing' && asMap(imu?['coarse_sampling'])?['hold_ready'] == true;
  }

  /// 关节离站好差得多：校出来也不准，先调零位
  double? get jointsOff {
    final e = asMap(state?['guard'])?['max_joint_error_deg'];
    return !factory && standing && e is num && e > 5 ? e.toDouble() : null;
  }

  // ---------- 算出来的
  /// 新的安装方向，四元数 w x y z
  List<double>? get quat => _quat(_result?['mount']);
  static List<double>? _quat(dynamic q) => q is List && q.length == 4 && q.every((x) => x is num) ? [for (final x in q) (x as num).toDouble()] : null;

  /// 和原来（出厂时：和平常的装法）差几度：pitch 前后（+ 往前）、roll 左右（+ 往左）、yaw 朝向（+ 往左）、total 一共
  double? part(String name) {
    final o = _off;
    if (o != null) {
      return switch (name) {
        'pitch' => o.pitch,
        'roll' => o.roll,
        'yaw' => o.yaw,
        'stand_tilt' => o.stand,
        _ => o.total,
      };
    }
    final v = asMap(_result?['parts'])?['${name}_deg'];
    return v is num && v.isFinite ? v.toDouble() : null;
  }

  /// 和存着的一样（差不到 2°）：不用存
  bool get same => asMap(_result?['check'])?['ok'] == true;

  /// 平常的装法（四元数），照 studio/commit.py 的 DEFAULT_MOUNTS。
  /// 出厂时存着的不能拿来比：LSM6DSV16X 存的是芯片自己的轴，站着就差 90°，做对了也像做反了
  static const usual = <String, List<double>>{'bus': [_h, 0, _h, 0], 'lsm6dsv16x': [_h, 0, _h, 0], 'bno08x': [.5, .5, .5, .5]};
  static const _h = 0.7071067811865476;

  /// 换了一面装：和原来的比不出朝向
  bool get odd => (part('stand_tilt')?.abs() ?? 0) > ImuRules.standMax;

  /// 朝向离最近的一种正着装法（芯片的边和身体的边对齐）斜了几度
  double get skew {
    final q = quat, s = _quat(asMap(_result?['standard'])?['quat']);
    return q == null || s == null ? 0 : apart(q, s).yaw.abs();
  }

  /// 后面三边是照头一下认的，头一下歪斜了会一起歪斜，它们自己看不出来：斜得比这多就叫人重做
  static const skewMax = 8.0;

  /// 从头认的方向，算出来和平常差不多：只剩一句「头一下没做反吧」要问
  bool get onlyAsk => dial?.trust == false && skew <= skewMax && (odd || (part('yaw')?.abs() ?? 180) <= 45 && (part('stand_tilt')?.abs() ?? 0) <= 5);

  // ---------- 一步一步
  @override
  void switched() {
    remounted = false;
    turned = null;
    wild = false;
    note = null;
    _drop();
  }

  /// 圆盘做到一半断了：它自己 10 秒才再连一次，人托着等不了那么久
  @override
  void changed() {
    if (stage != ImuStage.moving || r.studioReady || _dialing) return;
    _dialing = true;
    unawaited(until(() => r.studioReady || stage != ImuStage.moving, 600).then((_) {}, onError: (_) {}).whenComplete(() => _dialing = false));
  }

  bool _dialing = false;

  void _drop() {
    stage = ImuStage.look;
    dial = null;
    _result = null;
    _off = null;
    _tries = 0;
    _blank = 0;
    doubts = const [];
    keeping = false;
  }

  void _halt(String why) {
    _drop();
    note = why;
    onEvent?.call(ImuEvent.wrong);
    tell();
  }

  /// 不做了
  void stop() {
    _drop();
    note = null;
    turned = null;
    tell();
  }

  /// 点了「开始」。要它站起来的，页面已经叫人托稳
  Future<void> start() async {
    if (running) return;
    note = null;
    turned = null;
    wild = false;
    _drop();
    stage = ImuStage.standing;
    tell();
    try {
      if (!standing) await _stand();
      if (stage != ImuStage.standing) return; // 点了不做了
      _mount = asMap(imu?['mount'])?['quat'] as List<dynamic>?;
      if (_mount == null) throw const CalibStop('没读到 IMU，等几秒再点「开始」');
      dial = DialRun(trust: _verified && !remounted);
      stage = ImuStage.moving;
      tell();
    } on CalibStop catch (e) {
      if (stage == ImuStage.standing) _halt(e.say);
    } catch (e) {
      if (!dead && stage == ImuStage.standing) isMoot(e) ? stop() : _halt(calibWhy(e));
    }
  }

  Future<void> _stand() async {
    if (factory) {
      try {
        await r.studioCmd('imu.op', {'op': 'hold'}, const Duration(seconds: 25));
      } on QError catch (e) {
        final raw = e.detail ?? '';
        if (raw.contains('太旧')) throw const CalibStop('它的软件太旧，更新后才能校准');
        if (raw.contains('转不到站姿')) throw const CalibStop('有关节转不到位，它已经软下来了。先去调舵机零位');
        rethrow;
      }
    } else {
      final down = r.isDown;
      if (!await (down ? r.standUp() : r.poseKey())) throw const CalibStop('它没站起来，再点一次「开始」');
      // 坐着的是用模型站起来的，站好了模型还开着：叫它停下站住
      if (down && await until(() => standing || r.driving == true || stage != ImuStage.standing, 15) && stage == ImuStage.standing && r.driving == true) {
        await until(() => stage != ImuStage.standing, 3); // 起身要两秒，让它先站完。页面关了、换了一只，这里就停
        if (stage != ImuStage.standing) return;
        if (!await r.poseKey()) throw const CalibStop('它没停下来，再点一次「开始」');
      }
    }
    if (!await until(() => standing || stage != ImuStage.standing, 15)) throw const CalibStop('它没站稳。扶好，再点一次「开始」');
  }

  /// 每来一份状态（一秒十次）
  void _frame(Map<String, dynamic> m) {
    final d = dial;
    if (m['t'] != 'state' || stage != ImuStage.moving || d == null) return;
    final why = _fell(m);
    if (why != null) {
      _halt(why);
      wild = const {'walking', 'policy'}.contains(m['posture']);
      return tell();
    }
    final now = asMap(imu?['mount'])?['quat'];
    if (now is List && !_sameQuat(now, _mount)) return _halt('IMU 刚在别处改过，再点一次「开始」');
    final x = gravityOf(m);
    if (x == null) {
      // 线松了、冻住了。人还托着它干等：1.5 秒没有就说，读到了接着做，做好的几边都留着
      if (++_blank != 15) return;
      d.restartStep();
      note = '读不到 IMU 了。先放回桌上，看看它的线松没松';
      onEvent?.call(ImuEvent.wrong);
      return tell();
    }
    if (_blank >= 15) note = null;
    _blank = 0;
    final e = d.feed(x.t, x.g);
    if (e != null) {
      note = null;
      // 四边都做完只算又好了一步：算出来才响「全好了」，听到就可以放下
      onEvent?.call(e == ImuEvent.all ? ImuEvent.step : e);
      if (e == ImuEvent.all) {
        _solve();
        return;
      }
      if (d.wrongs >= 2) {
        final seen = d.seen;
        _drop();
        turned = seen;
      }
    }
    tell();
  }

  /// 它自己动了、软了、停了：人正抱着它，马上说
  String? _fell(Map<String, dynamic> st) => switch (st['posture']) {
    'walking' || 'policy' => '它自己动起来了。放回桌上扶住，点「卸力」，再来校准',
    'servo_session' => '有人在调舵机，先停了',
    'absent' || 'starting' => '它重启了。等它好了，再点「开始」',
    'limp' || 'sitting' => '它软下来了。扶好，再点「开始」',
    'commissioning' when st['hold'] == null => '它软下来了。扶好，再点「开始」',
    _ => null,
  };

  static bool _sameQuat(List<dynamic> a, List<dynamic>? b) =>
      b != null && a.length == b.length && [for (var i = 0; i < a.length; i++) (a[i] as num) - (b[i] as num)].every((d) => d.abs() < 1e-8);

  Map<String, dynamic> get _full => {'op': 'solve', 'mode': 'full', 'frame': 'body', 'samples': dial!.payload()};

  Future<void> _solve() async {
    stage = ImuStage.solving;
    note = null;
    tell();
    try {
      final d = await _ask({..._full, 'basis_mount_wxyz': _mount}, () => stage == ImuStage.solving);
      if (stage != ImuStage.solving) return;
      if (d == null || d['ok'] != true) return _again(d);
      _result = d;
      final q = quat, want = factory ? usual['${imu?['source']}'] : null;
      if (q == null) throw const CalibStop('没算出来，再来一遍');
      _off = want == null ? null : apart(q, want);
      doubts = _doubts(d);
      stage = ImuStage.result;
      onEvent?.call(doubts.isEmpty || onlyAsk ? ImuEvent.all : ImuEvent.wrong);
      tell();
    } catch (e) {
      if (dead || stage != ImuStage.solving) return;
      isMoot(e) ? stop() : _halt(e is CalibStop ? e.say : _imuWhy(e));
    }
  }

  /// 叫它算。只是算，再发一遍也不要紧：断了就等连回来接着发，不用人重做一遍。[on] 变成不是了就算了
  Future<Map<String, dynamic>?> _ask(Map<String, dynamic> a, bool Function() on) async {
    for (var n = 1; ; n++) {
      try {
        return asMap(await r.studioCmd('imu.op', a, const Duration(seconds: 20)));
      } catch (e) {
        if (!isUnsure(e) || n == 3) rethrow;
      }
      if (!await until(() => r.studioReady || !on(), 30)) throw QError('cut');
      if (!on()) return null;
    }
  }

  /// 有几步它没认：只重做那几步
  void _again(Map<String, dynamic>? d) {
    final redo = [
      for (final s in ImuStep.values)
        if ((d?['redo'] as List?)?.contains(s.key) ?? false) s,
    ];
    final again = redo.isEmpty ? ImuStep.values : redo;
    if (++_tries > 3) return _halt('还是没算出来。放在平桌上，慢一点再来一遍');
    dial!.redo(again);
    note = again.length == ImuStep.values.length ? '没做准，从头再来一遍' : '「${again.map((s) => s.name).join('、')}」没做准，再做一次';
    stage = ImuStage.moving;
    onEvent?.call(ImuEvent.wrong);
    tell();
  }

  /// 差得多的几种，换成人话。后端说的（confirm）一条都不能漏：它认为要人看过才能存
  List<String> _doubts(Map<String, dynamic> d) {
    final all = part('total')?.abs() ?? 0, yaw = part('yaw')?.abs() ?? 180, stand = part('stand_tilt')?.abs() ?? 0;
    final lean = [if (stand > 5) '站着时它歪了 ${stand.round()}°。桌子要平，舵机零位要先调好。'];
    // 哪边是前是照头一下认的，往前倾和往后仰它分不出来：每次都要问
    if (!dial!.trust) {
      final turned = !odd && yaw > 45, slant = skew > skewMax;
      return [
        if (turned)
          '朝向和${factory ? '平常的装法' : '原来'}差 ${yaw.round()}°。没转过 IMU 的话，是头一下做反了，重做一遍。'
        else ...[
          if (odd || !slant) '头一下是整只往前倾、头往下，对吗？',
          if (slant) '头一下像是歪斜了 ${skew.round()}°，对正了重做一遍。',
        ],
        if (!odd) ...lean,
      ];
    }
    final said = d['confirm'] is List && (d['confirm'] as List).isNotEmpty;
    return [
      if (all > 8) '和原来差得多。IMU 没重新装过的话，多半是没做准，重做一遍。',
      ...lean,
      if (said && all <= 8 && stand <= 5) '和原来差得有点多。没重新装过 IMU 的话，重做一遍更稳妥。',
    ];
  }

  /// 人看过、说没问题：叫它再算一遍记下来，这一份就可以存了
  Future<bool> keep() async {
    final want = quat, now = asMap(imu?['mount'])?['quat'];
    if (keeping || want == null) return false;
    // 看结果的工夫别处改过方向：再算一遍就不是人看过的那份了
    if (now is List && !_sameQuat(now, _mount)) {
      _halt('IMU 刚在别处改过，再点一次「开始」');
      return false;
    }
    keeping = true;
    note = null;
    tell();
    try {
      final d = await _ask(_full, () => keeping);
      if (!keeping) return false;
      final got = d?['mount'];
      if (d?['ok'] != true || !CalibSaver.sameWay(got, want)) throw const CalibStop('没记上，再点一次');
      remounted = false;
      CalibSaver.of(r)
        ..imuChecked = true
        ..imuGood = got as List<dynamic>;
      return true;
    } catch (e) {
      if (dead || !keeping) return false;
      if (isMoot(e)) {
        stop();
      } else {
        note = e is CalibStop ? e.say : _imuWhy(e);
      }
      return false;
    } finally {
      keeping = false;
      if (!dead) tell();
    }
  }

  static String _imuWhy(Object e) {
    final raw = e is QError ? e.detail ?? '' : '';
    for (final (re, say) in _whys) {
      if (raw.contains(re)) return say;
    }
    return calibWhy(e);
  }

  /// 从上往下找，先对上的算数。原话见 studio/imu.py
  static final _whys = <(RegExp, String)>[
    (RegExp('重新采|重新算|重新标定|已改变|不一致'), '它的状态变了，再点一次「开始」'),
  ];
}
