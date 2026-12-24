import 'dart:async';

import 'package:fanduck/robot/calib_save.dart';
import 'package:fanduck/robot/calib_zero.dart';
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/imu_run.dart';
import 'package:fanduck/robot/robot.dart' show KnownRobot;
import 'package:fanduck/ui/ducks.dart' show mayLeaveDuck;
import 'package:fanduck/ui/home_power.dart' show askSheet3;
import 'package:fanduck/ui/home_states.dart' show mayRise;
import 'package:fanduck/ui/me_pages.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart' show MaterialPageRoute, Navigator;
import 'package:shared_preferences/shared_preferences.dart';

import 'pages/case.dart';
import 'pages/data.dart';
import 'support/fake_imu.dart';
import 'support/harness.dart';

// 保存标定：它要软着才肯存，存的时候重启一次。发出去就停不了，所以绝不重发，存没存上只看它自己报的。

List<Map<String, dynamic>> _items({bool robotd = true, bool servo = true, bool imu = true}) => [
  for (final (k, ok) in [('robotd', robotd), ('mode', robotd), ('safety', robotd), ('servo', servo), ('directions', true), ('imu', imu), ('bus', robotd)])
    {'key': k, 'ok': ok},
];

/// 会按步骤变样子的假鸭子：[commit] 发出去以后 [life] 说接下来报什么
class _Duck {
  final FakeRobot r;
  Map<String, dynamic> commit = {'ready': true, 'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新'], 'items': _items(), 'job': null};
  Map<String, dynamic> preview = {
    'imu': <String, dynamic>{'default': null},
    'joints': [for (final i in zeroJoints.keys) {'id': i, 'zero_raw': 2048}],
  };
  Object? commitError;
  void Function()? onCommit;
  _Duck(this.r) {
    fullRobot(r);
    r.studio.state!
      ..['mode'] = 'motion'
      ..['posture'] = 'limp';
    r.studio.onCmd = (name, a) async {
      if (name != 'calib.op') return <String, dynamic>{};
      if (a!['op'] == 'preview') return preview;
      onCommit?.call();
      if (commitError != null) throw commitError!;
      return {'started': true};
    };
    say();
  }

  /// 报一份新的状态
  void say([Map<String, dynamic> more = const {}]) {
    r.studio.state = {...r.studio.state!, 'commit': commit, ...more};
    r.changed();
  }

  void job(Map<String, dynamic> j, {bool dirty = true}) {
    commit = {...commit, 'dirty': dirty, 'dirty_why': dirty ? commit['dirty_why'] : <String>[], 'job': j};
    say();
  }

  int count(String op) => r.studio.cmds.where((c) => c.startsWith('calib.op') && c.contains('op: $op')).length;
}

/// 让时间走 [s] 秒，等着的那些 0.1 秒一看的都会走到
Future<void> _go(WidgetTester t, num s) async {
  for (var i = 0; i < s * 10; i++) {
    await t.pump(const Duration(milliseconds: 100));
  }
}

void _case(String name, Future<void> Function(WidgetTester t, _Duck d, CalibSaver s) body) => appTest(name, (t) async {
  final r = await pumpApp(t, userPhone);
  final d = _Duck(r), s = CalibSaver.of(r);
  await _go(t, 0.2);
  await body(t, d, s);
  await done(t, r);
});

void main() {
  _case('平平常常存好：先看一遍再存，存一次', (t, d, s) async {
    d.onCommit = () => d.job({'phase': 'running', 'started': 11.0});
    unawaited(s.start());
    await _go(t, 1);
    expect(s.step, SaveStep.writing);
    expect(d.count('preview'), 1);
    expect(d.count('commit'), 1);
    d.job({'phase': 'done', 'ok': true, 'started': 11.0}, dirty: false);
    await _go(t, 0.5);
    expect(s.step, SaveStep.done);
    expect(d.count('commit'), 1);
    expect(ZeroDesk.of(d.r).unsaved, false);
  });

  _case('站着：先卸力才存；没软下来就不存', (t, d, s) async {
    d.say({'posture': 'holding'});
    d.onCommit = () => d.job({'phase': 'done', 'ok': true, 'started': 1.0}, dirty: false);
    unawaited(s.start());
    await _go(t, 2);
    expect(d.r.studio.cmds.any((c) => c.startsWith('relax')), true);
    expect(s.step, SaveStep.done);
  });

  _case('存到一半手机断了：不重发，连回来看它自己报的', (t, d, s) async {
    d.onCommit = () => d.job({'phase': 'running', 'started': 5.0});
    unawaited(s.start());
    await _go(t, 1);
    expect(s.step, SaveStep.writing);
    d.r.studio.status = 'unreachable';
    d.r.changed();
    await _go(t, 20);
    expect(s.step, SaveStep.writing, reason: '断着的时候别乱说');
    d.r.studio.status = 'ready';
    d.r.changed();
    await _go(t, 1);
    expect(s.step, SaveStep.writing, reason: '断线前留下的那份不算');
    d.job({'phase': 'done', 'ok': true, 'started': 5.0}, dirty: false);
    await _go(t, 0.5);
    expect(s.step, SaveStep.done);
    expect(d.count('commit'), 1);
  });

  _case('存的时候切到后台：那段不算时间，回来只认新报的', (t, d, s) async {
    d.onCommit = () => d.job({'phase': 'running', 'started': 5.0});
    unawaited(s.start());
    await _go(t, 1);
    d.r.studio.visible = false;
    await _go(t, 90);
    expect(s.step, SaveStep.writing);
    d.r.studio.visible = true;
    d.commit = {...d.commit, 'dirty': false, 'dirty_why': <String>[], 'job': {'phase': 'done', 'ok': true, 'started': 5.0}};
    await _go(t, 0.3);
    expect(s.step, SaveStep.writing, reason: '走之前留下的那份不算');
    d.say();
    await _go(t, 0.5);
    expect(s.step, SaveStep.done);
  });

  _case('回来晚了，它已经把结果收起来了：没有新改的、能走，就是存上了', (t, d, s) async {
    d.commitError = QError('cut');
    unawaited(s.start());
    await _go(t, 1);
    d.r.studio.status = 'unreachable';
    d.r.changed();
    await _go(t, 5);
    d.commit = {...d.commit, 'dirty': false, 'dirty_why': <String>[], 'job': null};
    d.r.studio.status = 'ready';
    d.say();
    await _go(t, 17);
    expect(s.step, SaveStep.done);
    expect(d.count('commit'), 1);
  });

  _case('发出去就断了、它没在存：照实说没存上，不自己重发', (t, d, s) async {
    d.commitError = QError('cut');
    unawaited(s.start());
    await _go(t, 18);
    expect(s.step, SaveStep.failed);
    expect(s.say, contains('没存上'));
    expect(d.count('commit'), 1);
  });

  _case('这次调过的没记成新零位：不存，去重新调', (t, d, s) async {
    ZeroDesk.of(d.r).touched.addAll([20, 23]);
    (d.preview['joints'] as List).firstWhere((x) => x['id'] == 23)['zero_raw'] = 1987;
    unawaited(s.start());
    await _go(t, 1);
    expect(s.step, SaveStep.failed);
    expect(s.need, SaveNeed.servo);
    expect(s.say, contains('左膝'));
    expect(d.count('commit'), 0);
  });

  // IMU 没过，叫人去哪校：手机上那页不让校的（零位没存、方向从没确认过），就直接说去电脑版，不来回推
  for (final (name, mode, zero, checked, need) in [
    ('出厂状态', 'commissioning', true, false, SaveNeed.imu),
    ('能走的模式、零位没存', 'motion', true, true, SaveNeed.desktop),
    ('能走的模式、方向从没确认过', 'motion', false, false, SaveNeed.desktop),
    ('能走的模式、只差重新校一次', 'motion', false, true, SaveNeed.imu),
  ]) {
    for (final late in [false, true]) {
      _case('$name，${late ? '要存的 IMU 方向是猜的' : '它说 IMU 没校准'}：不存，去${need == SaveNeed.imu ? '校准' : '电脑版'}', (t, d, s) async {
        putFrame(d.r, 'imu', imuFrame(mode: mode, verified: checked));
        if (late) {
          (d.preview['imu'] as Map)['default'] = '按默认装法';
        } else {
          d.commit = {...d.commit, 'ready': false, 'items': _items(imu: false)};
        }
        if (!zero) d.commit = {...d.commit, 'dirty_why': ['IMU 方向有新校准还没写']};
        d.say({'mode': mode, if (mode == 'commissioning') 'posture': 'commissioning'});
        unawaited(s.start());
        await _go(t, 3);
        expect((s.step, s.need), (SaveStep.failed, need));
        expect(s.say!.contains('电脑版'), need == SaveNeed.desktop);
        expect(d.count('commit'), 0);
        // 照它说的去：IMU 那页不能又叫人回来保存
        if (need == SaveNeed.imu) expect(ImuRun(d.r).block, isNot(ImuBlock.unsaved));
      });
    }
  }

  for (final (name, good, ok) in [('没做完的', null, false), ('刚做好、点过头的', [-0.999, -0.01, -0.02, 0.0], true), ('是另一份', [0.7, 0.7, 0.0, 0.0], false)]) {
    _case('它记着一份 IMU 草稿，$name：${ok ? '一起存' : '不存，重新校准'}', (t, d, s) async {
      const n = 0.99925; // 归一化以后差一点点，算同一份
      (d.preview['imu'] as Map)['quat'] = [0.999 / n, 0.01 / n, 0.02 / n, 0.0];
      d.commit['pending'] = true;
      s.imuGood = good;
      d.onCommit = () => d.job({'phase': 'done', 'ok': true, 'started': 1.0}, dirty: false);
      d.say();
      unawaited(s.start());
      await _go(t, 1);
      expect(s.step, ok ? SaveStep.done : SaveStep.failed);
      if (!ok) expect(s.need, SaveNeed.desktop, reason: '零位还没存，不能叫它站起来校准：叫人去校准 IMU 就来回推了');
      expect(d.count('commit'), ok ? 1 : 0);
    });
  }

  _case('刚点过头的 IMU 结果它没留下（存储满了）：不能照旧存、还说存好了', (t, d, s) async {
    (d.preview['imu'] as Map)['quat'] = [0.7, 0.7, 0.0, 0.0];
    s.imuGood = [0.999, 0.01, 0.02, 0.0];
    d.commit['dirty_why'] = ['IMU 方向有新校准还没写'];
    putFrame(d.r, 'imu', imuFrame());
    d.say();
    unawaited(s.start());
    await _go(t, 1);
    expect((s.step, s.need, d.count('commit')), (SaveStep.failed, SaveNeed.imu, 0));
    expect(s.say, contains('没记上'));
  });

  _case('没人确认过的 IMU 草稿：和现在用着的差几度就一起存；差得多、零位没动过的去重新校准', (t, d, s) async {
    putFrame(d.r, 'imu', imuFrame()); // 现在用着的是 [0.99, 0.01, 0.02, 0]
    d.commit['pending'] = true;
    d.onCommit = () => d.job({'phase': 'done', 'ok': true, 'started': 1.0}, dirty: false);
    (d.preview['imu'] as Map)['quat'] = [0.99, 0.01, 0.02, 0.4];
    d.commit['dirty_why'] = ['IMU 方向有新校准还没写'];
    d.say();
    unawaited(s.start());
    await _go(t, 1);
    expect((s.step, s.need), (SaveStep.failed, SaveNeed.imu));
    (d.preview['imu'] as Map)['quat'] = [0.99, 0.01, 0.02, 0.06];
    unawaited(s.start());
    await _go(t, 1);
    expect(s.step, SaveStep.done);
  });

  _case('只差几颗没调过：说出是哪几颗', (t, d, s) async {
    d.commit = {...d.commit, 'ready': false, 'items': [for (final x in _items(servo: false)) x['key'] == 'servo' ? {...x, 'missing': ['left_knee', 'left_ankle']} : x]};
    d.say();
    unawaited(s.start());
    await _go(t, 3);
    expect(s.need, SaveNeed.servo);
    expect(s.say, contains('左膝、左踝'));
  });

  _case('说左膝没调过：回到调零位那页，左腿不能还算调好了，不然又叫人来保存', (t, d, s) async {
    final desk = ZeroDesk.of(d.r)..done.addAll(zeroJoints.keys);
    d.commit = {...d.commit, 'ready': false, 'items': [for (final x in _items(servo: false)) x['key'] == 'servo' ? {...x, 'missing': ['left_knee']} : x]};
    d.say();
    unawaited(s.start());
    await _go(t, 3);
    expect((s.need, desk.partDone(ZeroPart.left), desk.partDone(ZeroPart.right)), (SaveNeed.servo, false, true));
  });

  _case('上次说过「没起来」、后来自己好了：照常存', (t, d, s) async {
    d.onCommit = () => d.job({'phase': 'done', 'ok': true, 'started': 1.0}, dirty: false);
    d.commit['ready'] = false;
    d.say({'servo_giveback_error': '主程序起不来'});
    unawaited(s.start());
    await _go(t, 1);
    expect(s.step, SaveStep.waiting);
    d.commit['ready'] = true;
    d.say();
    await _go(t, 1);
    expect(s.step, SaveStep.done);
  });

  _case('说存好了，状态晚几秒才跟上：等一等，不乱报没存上', (t, d, s) async {
    d.onCommit = () => d.job({'phase': 'done', 'ok': true, 'started': 1.0});
    unawaited(s.start());
    await _go(t, 3);
    expect(s.step, SaveStep.writing);
    d.job({'phase': 'done', 'ok': true, 'started': 1.0}, dirty: false);
    await _go(t, 0.5);
    expect(s.step, SaveStep.done);
  });

  _case('存完它说还有没存的：叫人再存一次', (t, d, s) async {
    d.onCommit = () => d.job({'phase': 'done', 'ok': true, 'started': 1.0});
    unawaited(s.start());
    await _go(t, 8);
    expect(s.step, SaveStep.failed);
    expect(s.say, contains('还有没存上的'));
  });

  _case('电脑上改过舵机方向：手机上看不了，不存', (t, d, s) async {
    d.commit['dirty_why'] = ['舵机页设的方向还没写进主程序：左膝'];
    d.say();
    unawaited(s.start());
    await _go(t, 1);
    expect(s.need, SaveNeed.desktop);
    expect(d.count('commit'), 0);
  });

  _case('还在启动就等着；起来了零位还差着才说差零位', (t, d, s) async {
    d.commit = {...d.commit, 'ready': false, 'items': _items(robotd: false, servo: false, imu: false)};
    d.say();
    unawaited(s.start());
    await _go(t, 10);
    expect(s.step, SaveStep.waiting);
    d.commit = {...d.commit, 'items': _items(servo: false)};
    d.say();
    await _go(t, 1);
    expect(s.step, SaveStep.waiting, reason: '刚起来，读数还没齐');
    await _go(t, 2);
    expect(s.step, SaveStep.failed);
    expect(s.need, SaveNeed.servo);
  });

  for (final (name, detail, broken, words, zero) in <(String, Map<String, dynamic>, bool, String, String?)>[
    ('换回原来的了', {'rolled_back': true, 'files_restored': true, 'mode_restored': true, 'robotd_up_after_rollback': true}, false, '还是原来的', '先别让它站'),
    ('文件没换回去', {'rolled_back': true, 'files_restored': false, 'mode_restored': true, 'robotd_up_after_rollback': true}, true, '先别让它站', null),
    ('还停在能走的模式', {'files_restored': true, 'mode_restored': false, 'robotd_up_after_rollback': false}, true, '先别让它站', null),
    ('换回去了，没起来', {'files_restored': true, 'mode_restored': true, 'robotd_up_after_rollback': false}, false, '关机再开', null),
    ('还没动手就停了', {}, false, '什么都没改', '先别让它站'),
  ]) {
    // 舵机里的零位是「摆好了」那一下就写进去的，没存成也换不回来
    for (final moved in [false, true]) {
      _case('没存成：$name，${moved ? '零位调过' : '只有 IMU'}', (t, d, s) async {
        if (!moved) d.commit['dirty_why'] = ['IMU 方向有新校准还没写'];
        d.say();
        d.onCommit = () => d.job({'phase': 'failed', 'started': 3.0, 'reason': '已经换回旧的', 'detail': detail});
        unawaited(s.start());
        await _go(t, 1);
        expect(s.step, SaveStep.failed);
        expect(s.broken, broken);
        expect(s.say, contains(moved ? zero ?? words : words));
      });
    }
  }

  _case('换了鸭子：前一只的不管了', (t, d, s) async {
    d.onCommit = () => d.job({'phase': 'running', 'started': 5.0});
    unawaited(s.start());
    await _go(t, 1);
    d.r
      ..currentId = d.r.known.last.id
      ..duckNo += 1
      ..changed();
    await _go(t, 1);
    expect(s.step, SaveStep.idle);
    expect(s.running, false);
  });

  _case('刚校准过 IMU 的：存好以后替人把清单上那一行勾掉', (t, d, s) async {
    d.say({'onboarding': onboarding(false)}); // IMU 那一行还是「没做」
    s.imuChecked = true;
    d.onCommit = () => d.job({'phase': 'done', 'ok': true, 'started': 1.0}, dirty: false);
    unawaited(s.start());
    await _go(t, 1);
    expect(s.step, SaveStep.done);
    expect(d.r.studio.cmds.where((c) => c.startsWith('onboard.op')), hasLength(1));
  });

  _case('方向还没验过的，绝不替人勾', (t, d, s) async {
    d.commit = {...d.commit, 'dirty': false, 'items': _items(imu: false)};
    d.say({'onboarding': onboarding(false)});
    s.tickImu();
    await _go(t, 0.2);
    expect(d.r.studio.cmds.where((c) => c.startsWith('onboard.op')), isEmpty);
  });

  // ---- 没存成，再点一次
  for (final (name, state, asks) in <(String, Map<String, dynamic>, bool)>[
    ('它又站起来了', {'posture': 'holding'}, true),
    ('还没退出调舵机、都硬着', {'posture': 'servo_session', 'servo_session': {'state': 'open', 'holding': 15, 'latched': false}}, true),
    ('它软着', {'posture': 'limp'}, false),
  ]) {
    appTest('没存成，$name：点「再保存一次」${asks ? '先叫人扶住，不能一点就倒' : '直接存'}', (t) async {
      late _Duck d;
      final r = await pumpApp(t, userPhone, page: () => const CalibSavePage(), tweak: (r) => d = _Duck(r));
      await settle(t);
      final s = CalibSaver.of(r)
        ..step = SaveStep.failed
        ..say = '没存上';
      d.say(state);
      s.tell();
      await settle(t);
      r.studio.cmds.clear();
      bool sent() => r.studio.cmds.any((c) => c.startsWith('relax') || c.startsWith('servo.close') || c.startsWith('calib.op'));
      await tapOn(t, tx('再保存一次'));
      await settle(t);
      expect((has('先扶住').evaluate().isNotEmpty, sent()), (asks, !asks));
      if (asks) {
        await tapOn(t, tx('扶好了，保存'));
        await settle(t);
        expect(sent(), true);
      }
      await _go(t, 1);
      await done(t, r);
    });
  }

  // ---- 没保存先别站、正在保存不能站、不能换鸭子
  appTest('调过零位没保存：点「站立锁定」先问；去保存就去保存那一页', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => _Duck(r));
    await tapOn(t, tx('站立锁定'));
    await settle(t);
    expect(tx('调好的零位还没保存'), findsOneWidget);
    expect(r.studio.cmds.where((c) => c.contains('stand') || c.contains('enable')), isEmpty);
    await tapOn(t, tx('去保存'));
    await settle(t);
    expect(find.byType(CalibSavePage), findsOneWidget);
    await done(t, r);
  });

  for (final posture in ['walking', 'policy']) {
    appTest('零位没保存、它正在走（$posture）：点「站立锁定」马上停，什么都不问', (t) async {
      final r = await pumpApp(t, userPhone, tweak: (r) => _Duck(r)
        ..r.homed = false // 站起来之前读的，旧了
        ..say({'posture': posture}));
      await tapOn(t, tx('站立锁定'));
      await settle(t);
      expect(tx('调好的零位还没保存'), findsNothing);
      expect(r.studio.cmds.where((c) => c.contains('walk_stop')), hasLength(1));
      await done(t, r);
    });
  }

  // 没登录 Studio、只连着蓝牙：不知道它在不在走，只有上次问来的坐没坐、回没回零位
  for (final (name, was, now, asks, stops) in [
    ('上次说站着，现在也站着：马上停，不问', (false, true), (false, true), false, true),
    ('上次说站着，其实已经软了：先问，不能直接站起来', (false, true), (false, false), true, false),
    ('没问到过：当成要站起来，先问', (null, null), (null, null), true, false),
    ('软着：先问', (false, false), (false, false), true, false),
  ]) {
    appTest('零位没保存、只连着蓝牙，$name', (t) async {
      final sent = <String>[];
      final r = await pumpApp(t, userPhone, prefs: {'zero_unsaved': [knownThree.first.id]}, tweak: (r) {
        mismatch(r);
        r.seated = was.$1;
        r.homed = was.$2;
        r.ble.onCall = (m, p) async {
          if (m == 'robot.policies') return {'sitting': now.$1, 'homed': now.$2};
          if (m != 'robot.health') sent.add(m);
          return {'accepted': true};
        };
      });
      ZeroDesk.of(r);
      await settle(t);
      expect(ZeroDesk.of(r).unsaved, true);
      sent.clear();
      await tapOn(t, tx('站立锁定'));
      await settle(t);
      expect(tx('调好的零位还没保存').evaluate().isNotEmpty, asks);
      expect(sent.contains('robot.enable'), stops);
      expect(sent, isNot(contains('robot.init')));
      if (asks) {
        await tapOn(t, tx('照样站'));
        await settle(t);
        expect(tx('调好的零位还没保存'), findsNothing, reason: '只问一遍');
        if (now.$2 == false) expect(sent, contains('robot.init'));
      }
      await done(t, r);
    });
  }

  appTest('按地址加的那只调过零位没保存，后来认出就是蓝牙那只：记录跟过去，点站起来还是先问', (t) async {
    const old = 'ip:192.168.0.23';
    final r = await pumpApp(t, userPhone, prefs: {'zero_unsaved': [old]}, tweak: (r) {
      mismatch(r);
      r.known.insert(0, KnownRobot(old, 'duck', '192.168.0.23'));
      r.currentId = old;
    });
    ZeroDesk.of(r);
    await settle(t);
    expect(ZeroDesk.of(r).unsaved, true);
    final same = r.known.last;
    r.sameAs(same);
    await settle(t);
    expect((r.currentId, ZeroDesk.of(r).unsaved, mayRise(r)), (same.id, true, true));
    expect((await SharedPreferences.getInstance()).getStringList('zero_unsaved'), [same.id]);
    await done(t, r);
  });

  appTest('正在站起来时又点「站立锁定」：说等它站稳，不说「没停下来」', (t) async {
    final said = <String>[];
    final r = await pumpApp(t, userPhone, tweak: (r) {
      fullRobot(r);
      r.studio.state!['posture'] = 'homing';
      r.homed = false;
      // 照 pad_drive.py：正在站起来时没有「停下」这个键，「站起来」是灰的
      r.studio.onCmd = (name, a) async => switch (a?['op']) {
        'walk_stop' => throw QError('refused', '现在在站起来，没在走'),
        'stand' => throw QError('refused', '还在站起来，站稳了再点'),
        _ => <String, dynamic>{},
      };
    });
    r.toasts.listen((e) => said.add(e.text));
    await tapOn(t, tx('站立锁定'));
    await settle(t);
    expect(said.last, contains('等它站稳'));
    await done(t, r);
  });

  test('站起来以后，「坐下」不能还照站起来之前读的，发成站起来', () async {
    final r = FakeRobot()..homed = false;
    final sent = <String>[];
    r.studio
      ..status = 'ready'
      ..state = {'posture': 'policy'}
      ..onCmd = (name, a) async {
        sent.add('$name ${a?['op'] ?? a?['method'] ?? a}');
        return <String, dynamic>{};
      };
    await r.sit();
    expect(sent.where((e) => e.contains('init')), isEmpty, reason: '$sent');
    r.dispose();
  });

  appTest('确认的卡片刚跳出来那一下点的不算：多半是冲着原来在那儿的键去的', (t) async {
    final r = await pumpApp(t, userPhone, tweak: fullRobot);
    final ctx = t.element(tx('站立锁定'));
    for (final ms in [40, 200, 300, 400, 600]) {
      for (final (key, back) in [('存', true), ('就这样', false), ('取消', null)]) {
        Object? got = '没回';
        unawaited(askSheet3(ctx, title: '和原来差得多', lines: const [], ok: '存', no: '就这样').then((v) => got = v));
        await t.pump();
        for (var i = 0; i < ms; i += 20) {
          await t.pump(const Duration(milliseconds: 20));
        }
        await t.tap(tx(key), warnIfMissed: false);
        await settle(t);
        if (ms < 450) {
          expect((got, tx('和原来差得多').evaluate().length), ('没回', 1), reason: '$ms 毫秒点「$key」');
          await t.tap(tx(key));
          await settle(t);
        }
        expect(got, back, reason: '看清了再点「$key」');
      }
    }
    await done(t, r);
  });

  test('它报了姿势就只看姿势：上次读的「没回零位」会旧', () {
    final r = FakeRobot()..homed = false;
    r.studio.status = 'ready';
    for (final (p, down) in [('holding', false), ('homing', false), ('policy', false), ('walking', false), ('limp', true), ('sitting', true), ('commissioning', true)]) {
      r.studio.state = {'posture': p};
      expect(r.isDown, down, reason: p);
    }
    r.dispose();
  });

  appTest('连点两下：第二下落在刚出来的卡片、刚换来的页面上，都不算', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => _Duck(r));
    await tapOn(t, tx('站立锁定'));
    await settle(t);
    final go = t.getCenter(tx('去保存'));
    await tapOn(t, tx('取消'));
    await settle(t);
    await t.tap(tx('站立锁定'));
    for (var i = 0; i < 6; i++) {
      await t.pump(const Duration(milliseconds: 20));
    }
    await t.tapAt(go);
    await settle(t);
    expect(tx('调好的零位还没保存'), findsOneWidget, reason: '卡片还在往上滑，点了不算');
    await t.tap(tx('去保存'));
    await settle(t);
    final save = t.getCenter(tx('保存').last);
    await tapOn(t, tx('返回'));
    await settle(t);
    await tapOn(t, tx('站立锁定'));
    await settle(t);
    await t.tap(tx('去保存'));
    for (var i = 0; i < 12 && tx('保存').evaluate().isEmpty; i++) {
      await t.pump(const Duration(milliseconds: 20));
    }
    r.studio.cmds.clear();
    await t.tapAt(save);
    await settle(t);
    expect(r.studio.cmds.where((c) => c.startsWith('relax') || c.startsWith('calib.op')), isEmpty, reason: '还没看见「先扶住它」');
    expect(CalibSaver.of(r).step, SaveStep.idle);
    await done(t, r);
  });

  appTest('还没开始存就断了：不说它会自己存完；断着的时候可以换另一只', (t) async {
    late _Duck d;
    final r = await pumpApp(t, userPhone, tweak: (r) => d = _Duck(r));
    d.commit = {...d.commit, 'ready': false, 'items': _items(robotd: false)};
    d.say();
    final ctx = t.element(tx('站立锁定'));
    unawaited(Navigator.of(ctx).push(MaterialPageRoute<void>(builder: (_) => const CalibSavePage())));
    await settle(t);
    await tapOn(t, tx('保存').last);
    await _go(t, 1);
    expect(CalibSaver.of(r).step, SaveStep.waiting);
    expect(await mayLeaveDuck(ctx), false);
    r.studio.status = 'unreachable';
    r.changed();
    await _go(t, 0.5);
    expect(has('还没开始存'), findsOneWidget);
    expect(has('自己存完'), findsNothing);
    expect(await mayLeaveDuck(ctx), true);
    await done(t, r);
  });

  appTest('正在保存：不让站，也不让换鸭子', (t) async {
    late _Duck d;
    final r = await pumpApp(t, userPhone, tweak: (r) => d = _Duck(r));
    d.onCommit = () => d.job({'phase': 'running', 'started': 5.0});
    final s = CalibSaver.of(r);
    unawaited(s.start());
    await _go(t, 1);
    expect(s.step, SaveStep.writing);
    final sent = r.studio.cmds.length;
    await tapOn(t, tx('站立锁定'));
    await settle(t);
    expect(has('正在保存'), findsWidgets);
    expect(r.studio.cmds.length, sent);
    d.job({'phase': 'done', 'ok': true, 'started': 5.0}, dirty: false);
    await _go(t, 1);
    await done(t, r);
  });
}
