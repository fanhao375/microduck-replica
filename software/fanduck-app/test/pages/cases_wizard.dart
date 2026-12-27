// 标定页点进去的三件事：调零位、校准 IMU、保存
import 'package:fanduck/robot/calib_save.dart';
import 'package:fanduck/robot/calib_zero.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/fake_imu.dart';
import '../support/harness.dart';
import 'case.dart';
import 'data.dart';

// ---------------------------------------------------------------- 调零位
/// 舵机接过来了。[done]：调好了哪几处；[stiff]：哪几颗硬着
ZeroDesk zeroDesk(FakeRobot r, {Set<ZeroPart> done = const {}, bool mine = true, bool latched = false, Set<int> stiff = const {}, void Function(List<Map> rows)? rows}) {
  fullRobot(r);
  final ok = {for (final p in done) ...p.ids};
  final f = servoFrameData(source: 'bus');
  for (final (i, x) in (f['rows'] as List).indexed) {
    final id = x['id'] as int;
    x
      ..['raw'] = ok.contains(id) ? 2050 : 2048 + (i.isEven ? 37 : -122)
      ..['torque'] = ok.contains(id) || stiff.contains(id) ? 1 : 0;
  }
  rows?.call((f['rows'] as List).cast<Map>());
  r.studio.state!
    ..['posture'] = 'servo_session'
    ..['servo_session'] = {'state': 'open', 'holding': ok.length + stiff.length, 'latched': latched};
  putFrame(r, 'servo', f);
  return ZeroDesk.of(r)
    ..mine = mine
    ..done.addAll(ok)
    ..touched.addAll(ok);
}

/// 列表：全撑着，两颗转过
ZeroDesk _board(FakeRobot r) => zeroDesk(r, stiff: zeroJoints.keys.toSet(), rows: (rows) {
  for (final x in rows) {
    x['raw'] = 2051;
  }
});

Case _list(String name, void Function(FakeRobot r) tweak, {Act? act, String? modal}) => Case(name, page: () => const CalibZeroPage(), tweak: tweak, act: act, modal: modal);

Case _zero(String name, void Function(FakeRobot r) tweak, {Act? act, String? modal}) => Case(name, page: () => const CalibZeroPage(guided: true), tweak: tweak, act: act, modal: modal);

// ---------------------------------------------------------------- 保存
Case _save(String name, void Function(FakeRobot r) tweak, {Act? act}) => Case(name, page: () => const CalibSavePage(), tweak: tweak, act: act);

/// 打开以后才摆成这样：一打开会把上次的结果清掉
Act _at(SaveStep step, {String? say, SaveNeed? need}) => (t, r) async {
  final s = CalibSaver.of(r)
    ..step = step
    ..say = say
    ..need = need;
  s.tell();
  await t.pump();
};

// ---------------------------------------------------------------- 校准 IMU
void _imu(FakeRobot r, {Map<String, dynamic>? frame, Map<String, dynamic> state = const {}}) {
  fullRobot(r);
  r.studio.state!.addAll({
    'posture': 'holding',
    'imu': {'status': 'ok', 'source': 'bus'},
    'guard': {'max_joint_error_deg': 1.2},
    ...state,
  });
  putFrame(r, 'imu', frame ?? imuFrame());
}

Case _run(String name, {void Function(FakeRobot r)? tweak, Act? act, String? modal}) => Case(name, page: () => const ImuRunPage(), tweak: tweak ?? _imu, act: act, modal: modal);

/// 点了开始，做完前 [steps] 步，再接着 [then]
Act _after(int steps, [Future<void> Function(TiltDuck d)? then]) => (t, r) async {
  await tapOn(t, tx('开始'));
  final d = TiltDuck(t, r);
  if (steps > 0) await d.hold(3.4);
  for (final dir in [0.0, 90.0, 180.0, -90.0].take(steps < 1 ? 0 : steps - 1)) {
    await d.doStep(dir);
  }
  await then?.call(d);
  await t.pump();
};

Map<String, dynamic> _solved({double yaw = 1, double total = 2, double stand = 1.2, List<String> confirm = const [], bool same = false}) => {
  'ok': true,
  'mode': 'full',
  'mount': [0.7071067, -0.0123456, 0.7070001, 0.0098765],
  'parts': {'pitch_deg': 1.4, 'roll_deg': -0.6, 'yaw_deg': yaw, 'total_deg': total, 'stand_tilt_deg': stand},
  'confirm': confirm,
  'check': {'recorded': true, 'ok': same},
};

void Function(FakeRobot r) _reply(Map<String, dynamic> solved) => (r) {
  _imu(r);
  r.studio.onCmd = (name, a) async => name == 'imu.op' && a?['op'] == 'solve' ? solved : <String, dynamic>{};
};

List<Case> wizardCases() => [
  _zero('调零位-开始前', fullRobot),
  _zero('调零位-先扶住确认', fullRobot, act: (t, r) => tapOn(t, tx('开始')), modal: 'sheet'),
  _zero('调零位-接过来', (r) {
    fullRobot(r);
    r.studio.state!
      ..['posture'] = 'servo_session'
      ..['servo_session'] = {'state': 'opening'};
    ZeroDesk.of(r).mine = true;
  }),
  _zero('调零位-左腿', zeroDesk),
  _zero('调零位-正在记', (r) {
    zeroDesk(r)
      ..doing = 'zero';
  }),
  _zero('调零位-右腿+只调一颗', (r) => zeroDesk(r, done: {ZeroPart.left}, stiff: {12}), act: (t, r) => tapOn(t, tx('只调一颗'))),
  _zero('调零位-有毛病', (r) {
    zeroDesk(
      r,
      done: {ZeroPart.left, ZeroPart.right},
      rows: (rows) {
        rows[5]
          ..['fresh'] = false
          ..['age_ms'] = 9000;
        rows[1]['temp'] = 66;
      },
    ).note = '右膝、右踝没调上。扶住它，重摆一次';
  }),
  _zero('调零位-卸过力', (r) => zeroDesk(r, done: {ZeroPart.left}, latched: true)),
  _zero('调零位-都好了', (r) => zeroDesk(r, done: ZeroPart.values.toSet())),
  _zero('调零位-都好了又软了', (r) => zeroDesk(r, done: ZeroPart.values.toSet(), rows: (rows) {
    for (final x in rows) {
      x['torque'] = 0;
    }
  })),
  _zero('调零位-想重调一处', (r) => zeroDesk(r, done: ZeroPart.values.toSet()), act: (t, r) => tapOn(t, has('右腿'))),
  _zero('调零位-没保存就走', (r) => zeroDesk(r, done: {ZeroPart.left}), act: (t, r) => tapOn(t, tx('返回')), modal: 'sheet'),
  _list('零位列表-刚打开', zeroDesk),
  _list('零位列表-都保持+点开一颗', _board, act: (t, r) => tapOn(t, tx('左髋转向'))),
  _list('零位列表-转过两颗', (r) => _board(r).nudged.addAll({22, 23}), act: (t, r) => tapOn(t, tx('左髋转向'))),
  _list('零位列表-记好了一颗', (r) => _board(r)
    ..done.add(20)
    ..touched.add(20)),
  _list('零位列表-正在回零位', (r) => _board(r)
    ..doing = 'look'),
  _list('零位列表-有毛病', (r) => zeroDesk(r, stiff: {20, 21}, rows: (rows) {
    rows[3]
      ..['fresh'] = false
      ..['age_ms'] = 4000;
    rows[5]['temp'] = 78;
  }).note = '左膝没到位，看看有没有卡住'),
  _list('零位列表-卸过力', (r) => zeroDesk(r, latched: true)),
  _zero('调零位-别处在调', (r) => zeroDesk(r, mine: false)),
  _zero('调零位-没启动起来', (r) {
    fullRobot(r);
    r.studio.state!
      ..['servo_giveback_error'] = 'robotd 没起来'
      ..['servo_handback_s'] = 32
      ..['posture'] = 'absent';
  }),
  _zero('调零位-断了', (r) {
    zeroDesk(r, done: {ZeroPart.left});
    r.studio.status = 'unreachable';
  }),
  _zero('调零位-离线', offline),
  _save('保存-之前', (r) {
    fullRobot(r);
    r.studio.state!['commit'] = {'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新']};
  }),
  _save('保存-没有要存的', (r) {
    fullRobot(r);
    r.studio.state!
      ..['mode'] = 'motion'
      ..['commit'] = {'dirty': false, 'dirty_why': <String>[]};
  }),
  _save('保存-正在存', fullRobot, act: _at(SaveStep.writing)),
  _save('保存-好了', fullRobot, act: _at(SaveStep.done)),
  _save('保存-差零位', fullRobot, act: _at(SaveStep.failed, say: '左膝、右踝的零位没记上，要重新调', need: SaveNeed.servo)),
  _save('保存-没恢复好', fullRobot, act: _at(SaveStep.failed, say: '没存上，也没恢复好。先别让它站，去电脑版看看', need: SaveNeed.desktop)),
  _run('校准-开始前'),
  _run('校准-先托稳', tweak: (r) => _imu(r, state: {'posture': 'limp', 'tilt_deg': 84.0}), act: (t, r) => tapOn(t, tx('开始')), modal: 'sheet'),
  _run('校准-零位没存', tweak: (r) => _imu(r, state: {'commit': {'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新']}})),
  _run('校准-关节差得多', tweak: (r) => _imu(r, state: {'guard': {'max_joint_error_deg': 9.4}})),
  _run('校准-站好', act: _after(0, (d) => d.hold(1.6))),
  _run('校准-往前', act: _after(1, (d) async {
    await d.hold(0.8);
    await d.leanTo(17, 4);
    await d.hold(0.7, tilt: 17, dir: 4);
  })),
  _run('校准-做了一半', act: _after(3, (d) async {
    await d.hold(0.8);
    await d.leanTo(9, -60);
    await d.hold(1, tilt: 9, dir: -60);
  })),
  _run('校准-歪多了', act: _after(2, (d) async {
    await d.hold(0.8);
    await d.leanTo(36, 180);
    await d.hold(1, tilt: 36, dir: 180);
  })),
  _run('校准-头一下做反', act: _after(1, (d) async {
    await d.hold(0.8);
    await d.leanTo(17, 180);
    await d.hold(0.9, tilt: 17, dir: 180);
  })),
  _run('校准-两次都反', act: _after(1, (d) async {
    await d.doStep(90);
    await d.doStep(90);
  })),
  _run('校准-装翻了', act: _after(0, (d) => d.hold(6, tilt: 180))),
  _run('校准-读不到了', act: _after(2, (d) async {
    await d.hold(0.8);
    await d.leanTo(17, 90);
    d.r.studio.state!['imu'] = {'status': 'frozen', 'source': 'bus'};
    await d.hold(2, tilt: 17, dir: 90);
  })),
  _run('校准-重新认方向', act: (t, r) async {
    await tapOn(t, tx('IMU 重新装过'));
    final d = TiltDuck(t, r);
    await d.hold(4.2);
    await d.leanTo(17, 130);
    await d.hold(0.7, tilt: 17, dir: 130);
    await t.pump();
  }),
  _run('校准-算好了', tweak: _reply(_solved()), act: _after(5)),
  _run('校准-方向是准的', tweak: _reply(_solved(total: 0.8, same: true)), act: _after(5)),
  _run('校准-差得多要问', tweak: _reply(_solved(yaw: 28, total: 31, stand: 6.4, confirm: ['a', 'b'])), act: _after(5)),
  _run('校准-只问一句', tweak: (r) {
    _reply(_solved())(r);
    putFrame(r, 'imu', imuFrame(mode: 'commissioning', verified: false));
    r.studio.state!.addAll({'mode': 'commissioning', 'posture': 'commissioning', 'hold': {'stage': 'holding', 'imu_calibration_ready': true}});
  }, act: _after(5)),
  _run('校准-头一下歪斜', tweak: (r) {
    _reply({
      ..._solved(),
      'mount': [0.683012702, -0.183012702, 0.683012702, 0.183012702],
      'standard': {'text': '芯片 x 朝下', 'off_deg': 30.0, 'quat': [0.707106781, 0.0, 0.707106781, 0.0]},
    })(r);
    putFrame(r, 'imu', {...imuFrame(mode: 'commissioning', verified: false), 'source': 'lsm6dsv16x'});
    r.studio.state!.addAll({'mode': 'commissioning', 'posture': 'commissioning', 'hold': {'stage': 'holding', 'imu_calibration_ready': true}});
  }, act: _after(5)),
  _run('校准-半路要走', act: (t, r) async {
    await _after(1)(t, r);
    await tapOn(t, tx('返回'));
  }, modal: 'sheet'),
  _run('校准-离线', tweak: offline),
];
