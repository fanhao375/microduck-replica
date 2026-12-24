import 'dart:async';

import 'package:fanduck/robot/calib_save.dart';
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/imu_run.dart';
import 'package:fanduck/robot/imu_wizard.dart';
import 'package:fanduck/ui/calib_dial.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:flutter_test/flutter_test.dart';

import 'pages/case.dart';
import 'pages/data.dart';
import 'support/fake_imu.dart';
import 'support/harness.dart';

// 在手机上校准 IMU，和电脑版「站着校准」一样的圆盘。人正抱着它，方向做反了走起来就往反方向冲：
// 头一下一定是「前」，读到的不是就不收；差得多一定问；没点头的那份绝不能跟着存。

const _mount = [0.999, 0.01, 0.02, 0.0];

class _Duck {
  final FakeRobot r;
  final WidgetTester t;
  late final TiltDuck d = TiltDuck(t, r);
  late final ImuRun run = ImuRun(r)..onEvent = events.add;
  final events = <ImuEvent>[];
  final sent = <Map<String, dynamic>>[];

  /// 收到 imu.op 怎么回，键是 op
  final reply = <String, FutureOr<dynamic> Function(Map<String, dynamic> a)>{};

  /// 收到站起来、停下（pad.op）时它变成什么样
  void Function(String op)? pad;
  _Duck(this.t, this.r, {Map<String, dynamic>? frame, Map<String, dynamic> state = const {}}) {
    fullRobot(r);
    r.studio.state!.addAll({
      'mode': 'motion',
      'posture': 'holding',
      'imu': {'status': 'ok', 'source': 'bus'},
      'guard': {'max_joint_error_deg': 1.2},
      'commit': {'dirty': false, 'dirty_why': <String>[], 'items': [{'key': 'servo', 'ok': true}, {'key': 'imu', 'ok': true}]},
      'gravity': const [0.0, 0.0, -1.0],
      'joints_age_ms': 10,
      'state_t_ns': 1,
      ...state,
    });
    putFrame(r, 'imu', frame ?? imuFrame());
    r.studio.onCmd = (name, a) async {
      if (name == 'pad.op') pad?.call('${a!['op']}');
      if (name != 'imu.op') return <String, dynamic>{};
      sent.add(a!);
      return await reply[a['op']]?.call(a) ?? <String, dynamic>{};
    };
    reply['solve'] = (_) => solved();
  }

  static Map<String, dynamic> solved({double yaw = 1, double total = 2, double stand = 1, List<String> confirm = const [], bool same = false}) => {
    'ok': true,
    'mode': 'full',
    'mount': _mount,
    'parts': {'pitch_deg': 1.4, 'roll_deg': -0.5, 'yaw_deg': yaw, 'total_deg': total, 'stand_tilt_deg': stand},
    'confirm': confirm,
    'check': {'ok': same},
  };

  int count(String op) => sent.where((a) => a['op'] == op).length;

  /// 站好 3 秒，四边各歪一次：先前，剩下的随便。[turn]：IMU 装转了几度，读数里的方向跟着偏
  Future<void> five({List<double> dirs = const [0, -90, 180, 90], double turn = 0}) async {
    await d.hold(3.4);
    for (final dir in dirs) {
      await d.doStep(dir + turn);
    }
    await t.pump();
  }

  ImuStep? get next => run.dial?.next;
  CalibSaver get saver => CalibSaver.of(r);

  void state(Map<String, dynamic> m) {
    r.studio.push({...r.studio.state!, 't': 'state', ...m});
    r.changed();
  }
}

Future<void> _go(WidgetTester t, num s) async {
  for (var i = 0; i < s * 10; i++) {
    await t.pump(const Duration(milliseconds: 100));
  }
}

void _case(String name, Future<void> Function(WidgetTester t, _Duck d) body, {Map<String, dynamic>? frame, Map<String, dynamic> state = const {}}) => appTest(name, (t) async {
  final r = await pumpApp(t, userPhone);
  final d = _Duck(t, r, frame: frame, state: state);
  d.run.toString();
  r.changed();
  await t.pump();
  await body(t, d);
  d.run.dispose();
  await done(t, r);
});

void main() {
  _case('平时的校准：点一下，圆盘走满，算出四元数，等着去保存', (t, d) async {
    final run = d.run;
    unawaited(run.start());
    await t.pump();
    expect(run.stage, ImuStage.moving);
    expect(d.next, ImuStep.still);
    await d.five();
    expect(d.count('solve'), 1);
    final a = d.sent.single;
    expect([a['mode'], a['frame'], a['basis_mount_wxyz']], ['full', 'body', d.r.frame('imu')!['mount']['quat']], reason: '带着它就只算不记');
    expect({for (final x in a['samples'] as List) (x as Map)['step']}, {'still', 'fwd', 'back', 'left', 'right'});
    expect(d.events, [for (var i = 0; i < 5; i++) ImuEvent.step, ImuEvent.all], reason: '做好一边响一声，算好了才响「全好了」');
    expect(run.stage, ImuStage.result);
    expect(run.quat, _mount);
    expect([run.part('pitch'), run.part('roll'), run.part('total')], [1.4, -0.5, 2.0]);
    expect(run.doubts, isEmpty);
    expect(d.saver.imuGood, null);
    expect(await run.keep(), true);
    expect(d.sent.last.containsKey('basis_mount_wxyz'), false, reason: '人点了「保存」，这回才叫它记下来');
    expect(d.sent.last['samples'], a['samples']);
    expect((d.saver.imuChecked, d.saver.imuGood), (true, _mount));
  });

  _case('差得多：没人点头，它那边什么都不留；说「重做」就从头来', (t, d) async {
    d.reply['solve'] = (_) => _Duck.solved(yaw: 30, total: 31, confirm: ['a']);
    unawaited(d.run.start());
    await t.pump();
    await d.five();
    expect(d.run.stage, ImuStage.result);
    expect(d.run.doubts.join(), contains('和原来差得多'));
    expect(d.events.last, ImuEvent.wrong);
    d.run.stop();
    unawaited(d.run.start());
    await t.pump();
    expect(d.run.stage, ImuStage.moving);
    expect((d.next, d.run.quat), (ImuStep.still, null));
    await d.five();
    expect(d.sent.every((a) => a.containsKey('basis_mount_wxyz')), true);
    expect(d.saver.imuGood, null);
    expect(await d.run.keep(), true);
    expect(d.saver.imuGood, _mount);
  });

  _case('叫它记下来的时候断了：连回来接着记；它记的不是人看过的那份就不算', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.five();
    var n = 0;
    d.reply['solve'] = (_) => n++ == 0 ? throw QError('cut') : _Duck.solved();
    bool? kept;
    unawaited(d.run.keep().then((v) => kept = v));
    await _go(t, 1);
    expect((kept, n, d.run.keeping), (true, 2, false));
    d.saver.imuGood = null;
    d.reply['solve'] = (_) => {..._Duck.solved(), 'mount': [0.7, 0.7, 0.0, 0.0]};
    expect(await d.run.keep(), false);
    expect((d.run.stage, d.run.note != null, d.saver.imuGood), (ImuStage.result, true, null));
  });

  _case('歪到一半断了：两秒连一次，连上接着做，做好的不用重来', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(3.4);
    await d.d.doStep(0);
    final n = d.r.studio.opens;
    d.r.studio.status = 'unreachable';
    d.r.changed();
    await _go(t, 5);
    expect(d.r.studio.opens - n, inInclusiveRange(2, 3));
    d.r.studio.status = 'ready';
    d.r.changed();
    d.d.clock += 5;
    await _go(t, 1);
    expect((d.run.stage, d.run.dial!.done.length), (ImuStage.moving, 2));
    for (final dir in [90.0, 180.0, -90.0]) {
      await d.d.doStep(dir);
    }
    await t.pump();
    expect(d.run.stage, ImuStage.result);
  });

  _case('坐着开始：用模型站起来的，站好了叫它停下站住，再校', (t, d) async {
    d.pad = (op) => d.state({'posture': op == 'stand' ? 'policy' : 'holding'});
    unawaited(d.run.start());
    await _go(t, 4);
    expect(d.r.studio.cmds.where((c) => c.contains('op: stand') || c.contains('op: walk_stop')), hasLength(2));
    expect(d.run.stage, ImuStage.moving);
  }, state: {'posture': 'sitting'});

  for (final (name, solved, words) in [
    ('站着时歪了', _Duck.solved(stand: 6.4, confirm: ['a']), '歪了 6°'),
    ('它说要确认、又对不上哪一种', _Duck.solved(confirm: ['别的什么原因']), '差得有点多'),
  ]) {
    _case('$name：也要问，不能漏', (t, d) async {
      d.reply['solve'] = (_) => solved;
      unawaited(d.run.start());
      await t.pump();
      await d.five();
      expect(d.run.stage, ImuStage.result);
      expect(d.run.doubts.single, contains(words));
      expect(d.saver.imuGood, null);
    });
  }

  _case('有两边没做准：只重做那两边', (t, d) async {
    var n = 0;
    d.reply['solve'] = (_) => n++ == 0 ? {'ok': false, 'reason': '左倾和右倾的方向对不上', 'redo': ['left', 'right']} : _Duck.solved();
    unawaited(d.run.start());
    await t.pump();
    await d.five();
    expect(d.run.stage, ImuStage.moving);
    expect(d.run.dial!.done, {ImuStep.still, ImuStep.fwd, ImuStep.back});
    expect(d.run.note, contains('左、右'));
    await d.d.doStep(-90);
    expect(d.run.note, null, reason: '接着做了，那句就收掉');
    await d.d.doStep(90);
    await t.pump();
    expect(d.count('solve'), 2);
    expect(d.run.stage, ImuStage.result);
  });

  _case('一直没做准：四次以后停下，不没完没了', (t, d) async {
    d.reply['solve'] = (_) => {'ok': false, 'reason': 'x', 'redo': ['left']};
    unawaited(d.run.start());
    await t.pump();
    await d.five();
    for (var i = 0; i < 3; i++) {
      await d.d.doStep(90);
      await t.pump();
    }
    expect(d.count('solve'), 4);
    expect(d.run.stage, ImuStage.look);
    expect(d.run.note, contains('还是没算出来'));
  });

  _case('算的时候断了：连回来接着算，不用人重做一遍', (t, d) async {
    var n = 0;
    d.reply['solve'] = (_) => n++ == 0 ? throw QError('cut') : _Duck.solved();
    unawaited(d.run.start());
    await t.pump();
    await d.five();
    await _go(t, 1);
    expect(d.count('solve'), 2);
    expect(d.sent.first['samples'], d.sent.last['samples']);
    expect(d.run.stage, ImuStage.result);
  });

  for (final (posture, words) in [('walking', '放回桌上扶住'), ('policy', '放回桌上扶住'), ('limp', '软下来'), ('sitting', '软下来'), ('absent', '重启'), ('servo_session', '调舵机')]) {
    _case('做到一半它变成 $posture：马上停、告诉人', (t, d) async {
      unawaited(d.run.start());
      await t.pump();
      await d.d.hold(3.4);
      expect(d.next, ImuStep.fwd);
      d.state({'posture': posture});
      await t.pump();
      expect(d.run.stage, ImuStage.look);
      expect(d.run.note, contains(words));
      expect(d.events.last, ImuEvent.wrong);
    });
  }

  _case('歪着的时候它报 homing：正常，接着做', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(3.4);
    d.state({'posture': 'homing'});
    await d.d.doStep(0);
    expect(d.run.dial!.done, {ImuStep.still, ImuStep.fwd});
  });

  _case('读数断了几秒：不把断开前后的接在一起数', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(2);
    d.d.clock += 5;
    await d.d.hold(2);
    expect(d.next, ImuStep.still, reason: '前后各 2 秒，不能算站好了 3 秒');
    await d.d.hold(1.4);
    expect(d.next, ImuStep.fwd);
  });

  _case('半路别处改了方向：采的不算了', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(3.4);
    putFrame(d.r, 'imu', {...imuFrame(), 'mount': {'quat': [0.7, 0.7, 0.0, 0.0], 'verified': true}});
    await d.d.hold(0.3);
    expect(d.run.stage, ImuStage.look);
    expect(d.run.note, contains('别处'));
  });

  // ---- IMU 装转了、出厂状态
  _case('IMU 装转了 90°：叫它低头，两次都读到往左，停下问，绝不算', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(3.4);
    await d.d.doStep(90);
    expect(d.run.stage, ImuStage.moving);
    expect(d.run.dial!.done, {ImuStep.still}, reason: '不能把它当成往左收下');
    await d.d.doStep(90);
    expect((d.run.stage, d.run.turned, d.count('solve')), (ImuStage.look, ImuStep.left, 0));
  });

  _case('IMU 装翻了：它站着，读到的一直是倒着的，过几秒停下问，不让人干等', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(4, tilt: 180);
    expect((d.run.stage, d.run.dial!.cue), (ImuStage.moving, ImuCue.level));
    await d.d.hold(2, tilt: 180);
    expect((d.run.stage, d.run.turned, d.events.last), (ImuStage.look, ImuStep.still, ImuEvent.wrong));
  });

  _case('托着的时候 IMU 的线松了：一会儿没有读数就说，不让人干等；读到了接着做，做好的不用重来', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(3.4);
    await d.d.doStep(0);
    await d.d.leanTo(18, 90);
    await d.d.hold(0.5, tilt: 18, dir: 90);
    d.r.studio.state!['imu'] = {'status': 'frozen', 'source': 'bus'};
    await d.d.hold(1, tilt: 18, dir: 90);
    expect(d.run.note, null, reason: '闪一下不说');
    await d.d.hold(10, tilt: 18, dir: 90);
    expect((d.run.stage, d.run.dial!.holding, d.events.last), (ImuStage.moving, null, ImuEvent.wrong));
    expect(d.run.note, contains('读不到 IMU'));
    expect(d.events.where((e) => e == ImuEvent.wrong), hasLength(1), reason: '只响一声');
    d.r.studio.state!['imu'] = {'status': 'ok', 'source': 'bus'};
    await d.d.hold(0.3);
    expect((d.run.note, d.run.dial!.done.length), (null, 2));
    await d.d.doStep(90);
    expect(d.run.dial!.done.length, 3);
  });

  _case('头一下就歪着倾，后面跟着一起歪：算出来斜了 20°，叫人重做，不能只问「对吗」', (t, d) async {
    d.reply['solve'] = (_) => {
      ..._Duck.solved(yaw: 20, total: 20, stand: 1),
      'mount': const [0.984807753, 0.0, 0.0, 0.173648178], // 绕竖直转了 20°
      'standard': {'text': '芯片 x 朝前', 'off_deg': 20.0, 'quat': const [1.0, 0.0, 0.0, 0.0]},
    };
    d.run.remounted = true;
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(3.4);
    for (final dir in [20.0, 110.0, 200.0, -70.0]) {
      await d.d.doStep(dir);
    }
    await t.pump();
    expect(d.run.stage, ImuStage.result);
    expect(d.run.onlyAsk, false);
    expect(d.run.doubts.single, contains('歪斜了 20°'));
    expect(d.events.last, ImuEvent.wrong);
  });

  _case('重新认方向：头一下往哪边低哪边就是前，后面照它认；算完一定问做反没有', (t, d) async {
    d.reply['solve'] = (_) => _Duck.solved(yaw: 90, total: 90, stand: 2, confirm: ['a']);
    d.run.remounted = true;
    unawaited(d.run.start());
    await t.pump();
    await d.d.hold(4.2);
    await d.d.leanTo(18, 90);
    expect(d.run.dial!.dir, null, reason: '还不知道哪边是前');
    await d.d.hold(1.4, tilt: 18, dir: 90);
    await d.d.leanTo(0, 90, from: 18);
    expect(d.run.dial!.done, {ImuStep.still, ImuStep.fwd});
    await d.d.doStep(180);
    expect(d.run.dial!.done.last, ImuStep.left, reason: '真的往左，读数里是往后');
    await d.d.doStep(-90);
    await d.d.doStep(0);
    await t.pump();
    expect(d.run.stage, ImuStage.result);
    expect(d.run.onlyAsk, false);
    expect(d.run.doubts.single, contains('朝向和原来差 90°'));
    expect(d.saver.imuGood, null);
    expect(await d.run.keep(), true);
    expect((d.saver.imuGood, d.run.remounted), (_mount, false));
  });

  _case('出厂状态：先叫它站起来，再走圆盘；头一下定前后', (t, d) async {
    d.reply['hold'] = (_) {
      d.state({'hold': {'stage': 'holding', 'imu_calibration_ready': true}});
      return {'ok': true};
    };
    unawaited(d.run.start());
    await _go(t, 1);
    expect(d.count('hold'), 1);
    expect(d.run.stage, ImuStage.moving);
    expect(d.run.dial!.trust, false);
    await d.five(turn: 180);
    expect(d.run.stage, ImuStage.result);
    expect(d.run.onlyAsk, true);
    expect(d.run.doubts.single, contains('往前倾'));
    expect(d.events.last, ImuEvent.all, reason: '做对了，别响出错声');
  }, frame: imuFrame(mode: 'commissioning', verified: false), state: {'posture': 'commissioning', 'mode': 'commissioning'});

  // LSM6DSV16X 出厂存的是芯片自己的轴，站着读数就差 90°：它算的 parts 全是大数，得和平常的装法比
  const h = 0.7071067811865476;
  for (final (name, mount, ask, words) in [
    ('都做对了', const [h, 0.0005, h, -0.0006], true, '往前倾、头往下，对吗'),
    ('头一下做反了', const [0.0, -h, 0.0, h], false, '差 180°'),
    ('头一下歪斜了 30°', const [0.683012702, -0.183012702, 0.683012702, 0.183012702], false, '歪斜了 30°'),
  ]) {
    _case('出厂、装的是 LSM6DSV16X，$name：${ask ? '只问一句，不说做反了' : '说得出来，叫人重做'}', (t, d) async {
      d.reply['solve'] = (_) => {..._Duck.solved(yaw: 113, total: 90, stand: 90), 'mount': mount, 'standard': {'text': 'x', 'off_deg': 0.1, 'quat': const [h, 0.0, h, 0.0]}};
      unawaited(d.run.start());
      await t.pump();
      await d.five();
      expect(d.run.stage, ImuStage.result);
      expect((d.run.onlyAsk, d.run.doubts.single.contains(words)), (ask, true), reason: d.run.doubts.join());
      expect(d.run.part('stand_tilt'), lessThan(1));
      if (ask) expect(d.run.part('total'), lessThan(1));
    }, frame: {...imuFrame(mode: 'commissioning', verified: false), 'source': 'lsm6dsv16x'}, state: {
      'posture': 'commissioning',
      'mode': 'commissioning',
      'hold': {'stage': 'holding', 'imu_calibration_ready': true},
    });
  }

  _case('IMU 翻了面重新装的，都做对了：不说站歪了、不说做反了，只问一句', (t, d) async {
    d.reply['solve'] = (_) => _Duck.solved(yaw: 113, total: 179, stand: 178, confirm: ['a', 'b']);
    d.run.remounted = true;
    unawaited(d.run.start());
    await t.pump();
    await d.five();
    expect((d.run.odd, d.run.onlyAsk, d.run.doubts.length), (true, true, 1));
    expect(d.run.doubts.single, contains('对吗'));
  });

  _case('看结果的工夫别处改过方向：不记，叫人重来', (t, d) async {
    unawaited(d.run.start());
    await t.pump();
    await d.five();
    putFrame(d.r, 'imu', {...imuFrame(), 'mount': {'quat': [0.7, 0.7, 0.0, 0.0], 'verified': true}});
    final n = d.sent.length;
    expect(await d.run.keep(), false);
    expect((d.sent.length, d.run.stage, d.saver.imuGood), (n, ImuStage.look, null));
    expect(d.run.note, contains('别处'));
  });

  for (final (raw, words) in [('主程序版本太旧，标定模式还不会站：要更新主程序', '太旧'), ('有关节转不到站姿（still 0.31 from home）：多半是方向反了或者被卡住，已经卸力。去舵机页核对方向', '调舵机零位')]) {
    _case('出厂状态站不起来：$words', (t, d) async {
      d.reply['hold'] = (_) => throw QError('refused', raw);
      unawaited(d.run.start());
      await _go(t, 1);
      expect(d.run.stage, ImuStage.look);
      expect(d.run.note, contains(words));
    }, frame: imuFrame(mode: 'commissioning', verified: false), state: {'posture': 'commissioning', 'mode': 'commissioning'});
  }

  _case('出厂状态、零位还没调：先去调零位', (t, d) async {
    expect(d.run.block, ImuBlock.zero);
  }, frame: imuFrame(mode: 'commissioning', verified: false), state: {
    'posture': 'commissioning',
    'mode': 'commissioning',
    'commit': {'dirty': true, 'dirty_why': <String>[], 'items': [{'key': 'servo', 'ok': false}, {'key': 'imu', 'ok': false}]},
  });

  // ---- 开始之前就拦住
  for (final (name, frame, state, block) in <(String, Map<String, dynamic>, Map<String, dynamic>, ImuBlock)>[
    ('零位没保存', imuFrame(), {'commit': {'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新'], 'items': <dynamic>[]}}, ImuBlock.unsaved),
    ('正在调舵机', imuFrame(), {'posture': 'servo_session'}, ImuBlock.servo),
    ('方向从没确认过', imuFrame(verified: false), {}, ImuBlock.desktop),
    ('电脑版做到一半', imuFrame(more: {'redo': {'active': true}}), {}, ImuBlock.desktop),
    ('只差卸力', imuFrame(more: {'redo': {'active': true, 'finish_pending': true}}), {}, ImuBlock.finish),
    ('型号没选对', imuFrame(more: {'profile_error': 'x'}), {}, ImuBlock.desktop),
    ('没读到', imuFrame(), {'imu': {'status': 'missing'}}, ImuBlock.sensor),
    ('别处在校', imuFrame(job: {'kind': 'verify', 'title': 'x'}), {}, ImuBlock.busy),
  ]) {
    _case('开始之前：$name', (t, d) async => expect(d.run.block, block), frame: frame, state: state);
  }

  // ---- 页面
  appTest('躺着时点「开始」：先叫人托稳，不点「托稳了」就不发', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const ImuRunPage(), tweak: (r) => _Duck(t, r, state: {'posture': 'limp', 'tilt_deg': 85.0}));
    final sent = r.studio.cmds.length;
    await tapOn(t, tx('开始'));
    await settle(t);
    expect(has('先托稳'), findsOneWidget);
    await tapOn(t, tx('取消'));
    await settle(t);
    expect(r.studio.cmds.length, sent);
    await done(t, r);
  });

  appTest('做到一半点返回：先问，说「不校了」才走，走了就不再听读数', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const ImuRunPage(), tweak: (r) => _Duck(t, r));
    await tapOn(t, tx('开始'));
    await TiltDuck(t, r).hold(1);
    await tapOn(t, tx('返回'));
    await settle(t);
    expect(tx('还没校准完'), findsOneWidget);
    await tapOn(t, tx('不校了'));
    await settle(t);
    await _go(t, 0.6);
    expect(find.byType(ImuRunPage), findsNothing);
    await done(t, r);
  });

  appTest('头一下不画往哪边（IMU 装转了的话，人会照着点拨，错的就当成准的了），后面几边画', (t) async {
    late _Duck d;
    final r = await pumpApp(t, userPhone, page: () => const ImuRunPage(), tweak: (r) => d = _Duck(t, r));
    ImuDial dial() => t.widget<ImuDial>(find.byType(ImuDial));
    await tapOn(t, tx('开始'));
    await d.d.hold(3.4);
    await d.d.hold(0.8);
    await d.d.leanTo(10, 90);
    await d.d.hold(0.5, tilt: 10, dir: 90);
    expect((dial().dir, dial().tilt! > 9), (null, true));
    await d.d.leanTo(0, 90, from: 10);
    await d.d.doStep(0);
    await d.d.leanTo(10, 90);
    expect(dial().dir, closeTo(90, 1));
    await done(t, r);
  });

  appTest('圆盘那一页：点该点的，角度、四元数都看得到，点「保存」去保存', (t) async {
    late _Duck d;
    final r = await pumpApp(t, userPhone, page: () => const ImuRunPage(), tweak: (r) => d = _Duck(t, r));
    await tapOn(t, tx('开始'));
    expect(find.byType(ImuDial), findsOneWidget);
    expect(tx('放在桌上，手离开'), findsOneWidget);
    await d.d.hold(3.4);
    expect(tx('整只往前倾'), findsOneWidget);
    await d.d.hold(0.8);
    await d.d.leanTo(18, 0);
    await d.d.hold(0.6, tilt: 18);
    expect(tx('18.0°'), findsOneWidget);
    expect(tx('停住，别动'), findsOneWidget);
    await d.d.hold(0.8, tilt: 18);
    await d.d.leanTo(0, 0, from: 18);
    await d.d.hold(0.8);
    await d.d.leanTo(18, 90);
    await d.d.hold(0.6, tilt: 18, dir: 90);
    expect(tx('往它的左边歪'), findsOneWidget, reason: '说的是人正在做的这边，不是排在下一个的');
    await d.d.hold(0.8, tilt: 18, dir: 90);
    await d.d.leanTo(0, 90, from: 18);
    await d.d.doStep(180);
    await d.d.doStep(-90);
    await settle(t);
    for (final v in ['0.9990', '0.0100', '0.0200', '0.0000', '四元数', '和原来差 2.0°', '前后 +1.4°', '左右 −0.5°']) {
      expect(tx(v), findsOneWidget, reason: v);
    }
    // 还没保存就想走：先问
    await tapOn(t, tx('返回'));
    await settle(t);
    expect(tx('不保存，它还用原来的方向。'), findsOneWidget);
    await tapOn(t, tx('去保存'));
    await settle(t);
    expect(find.byType(CalibSavePage), findsOneWidget);
    expect(d.saver.imuGood, _mount, reason: '打开保存页不能把点过头的忘了');
    await done(t, r);
  });
}
