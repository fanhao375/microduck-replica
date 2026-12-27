import 'dart:math' as math;

import 'calib_flow.dart';
import 'calib_text.dart';
import 'calib_zero.dart';
import 'errors.dart';
import 'robot.dart';

/// 把调好的零位、校准好的 IMU 存进它的主程序（Studio 的 calib.op preview / commit，和电脑版「写进主程序」同一套）。
/// 它要软着才肯存，存的时候重启一次，约 20 秒。发出去就停不了，手机断了它也会存完：
/// 所以绝不重发，存没存上只看它自己报的 state.commit.job。真机上还没试过。
enum SaveStep {
  idle,

  /// 让它软下来：交还舵机，或者卸力
  relaxing,

  /// 等它启动好、各样都读到
  waiting,

  /// 看一遍要存的对不对
  checking,

  /// 正在存，别断电
  writing,
  done,
  failed,
}

/// 没存成，先要去做什么
enum SaveNeed { servo, imu, desktop }

class CalibSaver extends CalibFlow {
  static CalibSaver of(Robot r) => r.ext<CalibSaver>((r) => CalibSaver(r));
  CalibSaver(super.r);

  SaveStep step = SaveStep.idle;

  /// 没存成时：为什么、先去做什么
  String? say;
  SaveNeed? need;

  /// 上次没存成，也没换回原来的：绝不能让它站。看它自己报的，在电脑上存的也算。
  /// 它的原话会说「已经换回」，其实不一定，只信这两样
  bool get broken {
    final j = _job, d = asMap(j?['detail']);
    return j?['phase'] == 'failed' && (d?['files_restored'] == false || d?['mode_restored'] == false);
  }

  /// 这次在手机上校准过 IMU：存好以后把清单上那一行勾掉
  bool imuChecked = false;

  /// 校准完、人也说没问题的那份方向。它一算出来就先记成草稿，做反了、人没点头的也记着，
  /// 下次保存会一起写进去：所以草稿只有和这份一样才存
  List<dynamic>? imuGood;

  bool get running => const {SaveStep.relaxing, SaveStep.waiting, SaveStep.checking, SaveStep.writing}.contains(step);

  @override
  void switched() {
    step = SaveStep.idle;
    say = null;
    need = null;
    imuChecked = false;
    imuGood = null;
  }

  void _to(SaveStep s) {
    step = s;
    tell();
  }

  Map<String, dynamic>? get _commit => asMap(state?['commit']);
  Map<String, dynamic>? get _job => asMap(_commit?['job']);
  bool _ok(String key) {
    final items = _commit?['items'];
    return items is List && items.any((x) => x is Map && x['key'] == key && x['ok'] == true);
  }

  /// 零位还差哪几颗
  List<int> get _missing {
    final items = _commit?['items'];
    final row = items is List ? items.whereType<Map>().where((x) => x['key'] == 'servo').firstOrNull : null, miss = row?['missing'];
    return [
      for (final e in zeroJoints.entries)
        if (miss is List && miss.contains(e.value)) e.key,
    ];
  }

  bool _dirtyFor(String what) {
    final why = _commit?['dirty_why'];
    return why is List && why.any((x) => '$x'.contains(what));
  }

  /// 有没有调好了还没存的
  bool get pending => _commit?['dirty'] == true || ZeroDesk.of(r).unsaved;

  /// 它说都存着了，没有新改的。出厂状态下说的不算：那时还一次都没存过
  bool get saved => _commit?['dirty'] == false && state?['mode'] == 'motion';

  /// 现在肯定软着，点「保存」不会一下软下来：不用先问「扶住了吗」
  bool get soft {
    final desk = ZeroDesk.of(r);
    return desk.session != null ? zeroJoints.keys.every((i) => desk.holds(i) == false) : _soft;
  }

  /// IMU 没过，去哪校。已经在能走的模式、零位又没存（不能叫它站）或者方向从没确认过：IMU 那页不让校，叫人去那边会来回推
  SaveNeed get _imuNeed {
    final checked = asMap(asMap(r.frame('imu'))?['mount'])?['verified'] == true;
    return state?['mode'] == 'motion' && (ZeroDesk.of(r).unsaved || !checked) ? SaveNeed.desktop : SaveNeed.imu;
  }

  CalibStop get _noImu {
    need = _imuNeed;
    return CalibStop(need == SaveNeed.imu ? 'IMU 还没校准' : 'IMU 还没校准，这次要去电脑版上校');
  }

  /// 软着、或者主程序不在：不用先卸力
  bool get _soft {
    final p = r.posture;
    return p == null || const {'limp', 'absent', 'starting', 'unknown'}.contains(p) || p == 'commissioning' && state?['hold'] == null;
  }

  /// 点了「保存」。点之前页面已经叫人扶住它
  Future<void> start() async {
    if (running) return;
    final duck = r.duckNo;
    say = null;
    need = null;
    _to(SaveStep.relaxing);
    try {
      final desk = ZeroDesk.of(r);
      if (desk.session != null) {
        if (!await desk.close()) throw CalibStop(desk.note ?? '没退出来，再点一次「保存」');
      } else if (!_soft && !await r.relax()) {
        throw const CalibStop('它没软下来。先扶住它，再点一次「保存」');
      }
      _to(SaveStep.waiting);
      await _ready();
      _to(SaveStep.checking);
      await _check(desk);
      _to(SaveStep.writing);
      await _write();
      desk.saved();
      if (imuChecked) tickImu();
      imuGood = null;
      _to(SaveStep.done);
    } on CalibStop catch (e) {
      if (duck == r.duckNo) say = e.say;
      if (duck == r.duckNo) _to(SaveStep.failed);
    } catch (e) {
      if (duck != r.duckNo || dead) return;
      if (isMoot(e)) return _to(SaveStep.idle);
      say = calibWhy(e);
      if (e is QError && RegExp('先坐下|再写').hasMatch(e.detail ?? '')) {
        say = '它又站起来了。先扶住它，再点一次「保存」';
      } else if (e is QError && RegExp('重校|重新校准|重新标定|IMU 页').hasMatch(e.detail ?? '')) {
        need = _imuNeed;
        say = need == SaveNeed.imu ? 'IMU 要重新校准一次' : 'IMU 要去电脑版上重新校准一次';
      }
      _to(SaveStep.failed);
    }
  }

  /// 等到它说都齐了。还在启动、读数没齐就等着；零位、IMU 差着的，它起来 2 秒以后还差才算
  Future<void> _ready() async {
    var up = 0, old = 0;
    final ok = await until(() {
      final c = _commit;
      if (c?['ready'] == true) return true;
      // 主程序后来自己起来了，那句「没起来」它不一定会擦掉
      if (state?['servo_giveback_error'] != null && state?['servo_handback_s'] != null) throw const CalibStop('它没启动起来。关机再开，再来保存');
      if (state != null && c == null && ++old > 50) throw const CalibStop('它的软件太旧，更新后才能保存');
      up = _ok('robotd') && _ok('mode') && _ok('safety') && _ok('bus') ? up + 1 : 0;
      if (up < 20) return false;
      if (!_ok('servo')) {
        need = SaveNeed.servo;
        final miss = _missing;
        ZeroDesk.of(r).undone(miss);
        throw CalibStop(miss.isEmpty || miss.length > 5 ? '舵机零位还没全调好' : '${jointNames(miss)}的零位要重新调');
      }
      if (!_ok('imu')) throw _noImu;
      return false;
    }, 90);
    if (!ok) throw const CalibStop('它还没准备好，等一分钟再试');
  }

  /// 它准备存什么：这次调过的必须存成新零位，IMU 不能是猜的
  Future<void> _check(ZeroDesk desk) async {
    if (_dirtyFor('舵机页设的方向')) {
      need = SaveNeed.desktop;
      throw const CalibStop('电脑上改过舵机方向，要去电脑版看过再保存');
    }
    final d = asMap(await r.studioCmd('calib.op', {'op': 'preview'}, const Duration(seconds: 30))) ?? {};
    if (asMap(d['imu'])?['default'] != null || _commit?['imu_default'] != null) throw _noImu;
    // 手机上没点头的不会留在它那边，剩下的是电脑版上校过没存的。和现在用着的差不多就一起存
    final draft = asMap(d['imu'])?['quat'], now = asMap(asMap(r.frame('imu'))?['mount']);
    if (_commit?['pending'] == true && !sameWay(draft, imuGood) && !(now?['verified'] == true && sameWay(draft, now?['quat'], 8))) {
      need = _imuNeed;
      throw CalibStop(need == SaveNeed.imu ? '有一份 IMU 结果没确认过，要重新校准一次' : '电脑版上校过的 IMU 还没存，和现在差得多。先去那边看过再保存');
    }
    // 人刚点过头的那份没留下（它的存储满了之类）：照存的话用的还是原来的方向，却说存好了
    if (imuGood != null && _commit?['pending'] != true && !sameWay(draft, imuGood)) {
      need = _imuNeed;
      throw const CalibStop('IMU 的结果没记上，要重新校准一次');
    }
    final rows = d['joints'];
    final lost = [
      if (rows is List)
        for (final x in rows)
          if (x is Map && desk.touched.contains(x['id']) && x['zero_raw'] != ZeroDesk.mid) x['id'] as int,
    ];
    if (lost.isNotEmpty) {
      need = SaveNeed.servo;
      desk.undone(lost);
      throw CalibStop('${jointNames(lost)}的零位没记上，要重新调');
    }
  }

  /// 两份方向一样（整个取负也是同一个方向）。[deg]：差几度以内都算
  static bool sameWay(dynamic a, dynamic b, [double deg = 0.1]) {
    if (a is! List || b is! List || a.length != 4 || b.length != 4) return false;
    var dot = 0.0, aa = 0.0, bb = 0.0;
    for (var i = 0; i < 4; i++) {
      final x = a[i], y = b[i];
      if (x is! num || y is! num) return false;
      dot += x * y;
      aa += x * x;
      bb += y * y;
    }
    return aa > 0 && bb > 0 && 2 * math.acos(math.min(1, dot.abs() / math.sqrt(aa * bb))) * 180 / math.pi <= deg;
  }

  Future<void> _write() async {
    final was = _job?['started'];
    var sure = true;
    try {
      await r.studioCmd('calib.op', {'op': 'commit'}, const Duration(seconds: 20));
    } on QError catch (e) {
      if (!isUnsure(e)) rethrow;
      sure = false; // 断在这时：它可能已经在存了，连回来看
    }
    var idle = 0;
    final ended = await until(() {
      if (state == null) return false;
      final j = _job;
      if (j != null && j['started'] != was) return j['phase'] == 'done' || j['phase'] == 'failed';
      return ++idle > (sure ? 600 : 150); // 它没说在存：没开始，或者回来晚了、它已经收起来了
    }, 300);
    final j = _job;
    if (ended && j != null && j['started'] != was) return await _judge(j);
    if (ended && saved) return;
    throw CalibStop(ended ? '没存上，再点一次「保存」' : '还不知道存没存上。连上以后再点一次「保存」');
  }

  Future<void> _judge(Map<String, dynamic> j) async {
    if (j['phase'] == 'done') {
      // 它刚重启好，状态要过一会儿才跟上
      if (!await until(() => saved, 6) && state != null) throw const CalibStop('还有没存上的，再点一次「保存」');
      return;
    }
    final d = asMap(j['detail']) ?? {};
    if ('${j['reason']}'.contains('180 秒')) throw const CalibStop('等太久了，不知道存没存上。过一分钟再点一次「保存」');
    if (d['files_restored'] == false || d['mode_restored'] == false) {
      need = SaveNeed.desktop;
      throw const CalibStop('没存上，也没恢复好。先别让它站，去电脑版看看');
    }
    if (d['robotd_up_after_rollback'] == false) throw const CalibStop('没存上，它也没启动起来。关机再开，再来保存');
    // 换回去的只是主程序的文件，舵机里已经是新零位了
    if (ZeroDesk.of(r).unsaved) throw const CalibStop('没存上。舵机里已经是新零位，先别让它站。再点一次「保存」');
    throw CalibStop(j['rolled_back'] == true || d['rolled_back'] == true ? '没存上，用的还是原来的。再点一次「保存」' : '没存上，什么都没改。再点一次「保存」');
  }

  /// 清单上「IMU 方向」那一行：它自己只认「站着校过一遍、和存着的差不多」。刚校准、验过又存好的，替人勾上。
  /// 只在存着的方向已经验过时才勾：没验过就勾，它会照默认的装法存
  void tickImu() {
    final ob = asMap(state?['onboarding']), rows = ob?['rows'];
    final todo = rows is List && rows.any((x) => x is Map && x['key'] == 'imu' && (x['state'] == 'todo' || x['state'] == 'no'));
    imuChecked = false;
    if (!todo || state?['mode'] != 'motion' || !_ok('imu') || _commit?['imu_default'] != null) return;
    r.studio.cmd('onboard.op', {'op': 'done', 'step': 'imu', 'confirmed': true}, const Duration(seconds: 8)).then((_) {}, onError: (_) {});
  }

  /// 看完结果了。人确认过的 IMU 方向留着：从校准那页过来就是要存它
  void clear() {
    if (running) return;
    step = SaveStep.idle;
    say = null;
    need = null;
    tell();
  }
}
