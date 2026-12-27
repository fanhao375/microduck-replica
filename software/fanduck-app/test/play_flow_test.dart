// 功能页和它里面几页的点按：会自己走的、会摔的先问；要先卸力的先卸力；缺东西的带去哪里；问了又取消的什么都不发
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/ui/func_play.dart';
import 'package:fanduck/ui/func_record.dart';
import 'package:fanduck/ui/func_stunts.dart';
import 'package:fanduck/ui/me_update.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/data_play.dart';
import 'support/harness.dart';

void main() {
  /// 发给它的指令，动作心跳不算
  List<String> cmds(FakeRobot r) => [
    for (final c in r.studio.cmds)
      if (!c.contains('action_hold')) c,
  ];
  void walking(FakeRobot r) => r.studio.state!['posture'] = 'policy';
  final modes = find.descendant(of: find.byType(PlayModeRow), matching: find.byType(Switch));
  Future<FakeRobot> tab(WidgetTester t, void Function(FakeRobot r) tweak) async {
    final r = await pumpApp(t, userPhone, tweak: tweak);
    NavState.of(r).go(HomeTab.play);
    await settle(t);
    r.studio.cmds.clear();
    return r;
  }

  Finder inSheet(String s) => find.descendant(of: find.byType(BottomSheet), matching: tx(s));

  appTest('跟随：打开先问，取消不发；关上不用问', (t) async {
    final r = await tab(t, (r) {
      full(r);
      setPad(r, pad(m: motion(), ms: studioMotion()));
    });
    await tapOn(t, modes, last: false);
    expect(tx('让 ${r.duckName} 跟着走？'), findsOneWidget);
    expect(has('不玩了记得关'), findsOneWidget);
    await tapOn(t, tx('取消'));
    expect(cmds(r), isEmpty);
    await tapOn(t, modes, last: false);
    await tapOn(t, inSheet('打开'), waits: 8);
    expect(cmds(r).single, allOf(contains('op: follow'), contains('on: true')));
    r.studio.cmds.clear();
    setPad(r, pad(m: motion(follow: true), ms: studioMotion()));
    r.changed();
    await t.pump(const Duration(seconds: 5));
    await settle(t);
    await tapOn(t, modes, last: false);
    expect(find.byType(BottomSheet), findsNothing);
    expect(cmds(r).single, allOf(contains('op: follow'), contains('on: false')));
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('合唱：还没允许时先问，打开了「允许合唱」才开始唱；要关机再开的不硬唱', (t) async {
    for (final live in [true, false]) {
      final r = await tab(t, (r) {
        full(r);
        setPad(r, pad(m: motion()..['control_features'] = {'follow': true, 'chorale': true, 'live_play': live}, ms: studioMotion()));
      });
      await tapOn(t, modes);
      expect(tx('让 ${r.duckName} 一起唱？'), findsOneWidget);
      expect(has('关机再开以后才能一起唱'), live ? findsNothing : findsOneWidget);
      await tapOn(t, tx('取消'));
      expect(cmds(r), isEmpty);
      await tapOn(t, modes);
      await tapOn(t, inSheet('打开'), waits: 10);
      expect(cmds(r).first, contains('op: chorale_accept'));
      expect(cmds(r).length, live ? 2 : 1, reason: '${cmds(r)}');
      await done(t, r);
    }
  });

  appTest('做不了动作时：最上面一条说怎么办，点了真的去做', (t) async {
    for (final (posture, say, key, op) in [
      ('holding', '先点「开始走路」，它才会做动作', '开始走路', 'op: walk'),
      ('sitting', '坐着呢，先站起来', '站立锁定', 'op: stand'),
    ]) {
      final r = await tab(t, (r) {
        full(r);
        r.studio.state!['posture'] = posture;
        setPad(r, pad(m: motion(), ms: studioMotion()));
      });
      expect(tx(say), findsOneWidget);
      await tapOn(t, tx(key), waits: 8);
      expect(cmds(r).join('|'), contains(op), reason: posture);
      await done(t, r);
    }
  });

  appTest('没装玩法组件：开关是灰的，点「去装」直接打开更新页里装它的那一段', (t) async {
    final r = await tab(t, (r) {
      r.apiVersion = 43;
      r.laserSupported = false;
      r.robotEmotions = [];
      walking(r);
      setPad(r, pad(m: motion(features: false), ms: studioMotion()));
    });
    expect(tx('灰色的要先装「玩法组件」'), findsOneWidget);
    await tapOn(t, tx('去装'), waits: 8);
    expect(t.widget<UpdatePage>(find.byType(UpdatePage)).more, isTrue);
    await done(t, r);
  });

  // ---------- 倒立和跳跃
  final sent = <Map>[];
  void stunt(FakeRobot r, {String hand = 'loaded'}) {
    sent.clear();
    r.studio.replies['/api/more-motions'] = {
      'ok': true,
      'data': {'available': true, 'reason': null, 'running': null},
    };
    r.studio.replies['/api/models'] = {'ok': true, 'data': models(handstand: hand)};
    r.studio.replies['/api/models/op'] = (dynamic j) {
      sent.add(j as Map);
      return {'ok': true, 'data': <String, dynamic>{}};
    };
  }

  appTest('装倒立：没卸力时先问，点「卸力」只卸力不装；已经卸力的直接装', (t) async {
    var r = await pumpApp(t, userPhone, page: () => const StuntsPage(), tweak: (r) => stunt(r, hand: 'none'));
    r.studio.cmds.clear();
    await tapOn(t, tx('装上'));
    expect(tx('给 ${r.duckName} 装「倒立」？'), findsOneWidget);
    expect(has('站着会直接倒'), findsOneWidget);
    await tapOn(t, inSheet('卸力'), waits: 8);
    expect(cmds(r).join('|'), contains('relax'));
    expect(sent, isEmpty);
    await done(t, r);

    r = await pumpApp(t, userPhone, page: () => const StuntsPage(), tweak: (r) {
      stunt(r, hand: 'none');
      r.studio.state!['posture'] = 'limp';
    });
    await tapOn(t, tx('装上'), waits: 8);
    expect(find.byType(BottomSheet), findsNothing);
    expect(sent.single['op'], 'action_install');
    await done(t, r);
  });

  appTest('倒立、跳：点了先问，取消不做', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const StuntsPage(), tweak: (r) {
      stunt(r);
      walking(r);
      setPad(r, pad(m: motion()));
    });
    r.studio.cmds.clear();
    for (final (key, ask, ok) in [('开始倒立', '倒立', '拿稳了，开始'), ('跳一下', '跳一下', '准备好了，跳')]) {
      await tapOn(t, tx(key));
      expect(tx('让 ${r.duckName} $ask？'), findsOneWidget);
      await tapOn(t, tx('取消'));
      expect(cmds(r), isEmpty, reason: key);
      await tapOn(t, tx(key));
      await tapOn(t, tx(ok), waits: 8);
      expect(cmds(r).join('|'), contains('op: skill'), reason: key);
      r.studio.cmds.clear();
    }
    await done(t, r);
  });

  // ---------- 录一段动作
  appTest('录好的不要了、删掉存好的：都先问，取消就还在', (t) async {
    var r = await pumpApp(t, userPhone, page: () => const FuncRecordPage(), tweak: (r) {
      setPad(r, pad(m: motion(), ms: studioMotion(state: 'draft', mine: true, draft: {'duration_s': 12.4, 'events': 90, 'reason': '录制结束，尚未保存'})));
    });
    r.studio.cmds.clear();
    await tapOn(t, tx('不要了'));
    expect(has('扔掉就找不回来'), findsOneWidget);
    await tapOn(t, tx('取消'));
    expect(cmds(r), isEmpty);
    await tapOn(t, tx('不要了'));
    await tapOn(t, tx('扔掉'), waits: 8);
    expect(cmds(r).join('|'), contains('discard'));
    await done(t, r);

    r = await pumpApp(t, userPhone, page: () => const FuncRecordPage(), tweak: (r) {
      walking(r);
      setPad(r, pad(m: motion(), ms: studioMotion(clips: 4)));
    });
    r.studio.cmds.clear();
    await tapOn(t, find.byTooltip('改名、删除').at(1));
    await tapOn(t, tx('删除'));
    expect(has('删了找不回来'), findsOneWidget);
    await tapOn(t, tx('取消'));
    expect(cmds(r), isEmpty);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('正在录时点录不进去的动作：说的是「录不进去」，不教人去点「站立锁定」（一点录制就停了）', (t) async {
    final said = <String>[];
    final r = await pumpApp(t, userPhone, scene: 'video', tweak: (r) {
      full(r);
      walking(r);
      setPad(r, pad(m: motion(), ms: studioMotion(state: 'recording', mine: true, elapsed: 5)));
      r.toasts.listen((x) => said.add(x.text));
      r.studio.onCmd = (name, a) async {
        if (a?['op'] == 'skill') throw QError('refused', '模型技能还没有可验证的完成状态：首版录制不支持技能、连滚或含技能的组合动作');
        return <String, dynamic>{};
      };
    });
    await tapOn(t, tx('动作 ▾'));
    said.clear();
    await tapOn(t, find.widgetWithText(ActionChip, '深蹲'), waits: 8);
    expect(said, ['正在录，这个动作录不进去']);
    await done(t, r);
  });

  appTest('录制自己停了：录到了的去保存，一下都没录到的说没录到', (t) async {
    for (final empty in [true, false]) {
      final said = <String>[];
      final r = await pumpApp(t, userPhone, scene: 'video', tweak: (r) {
        full(r);
        setPad(r, pad(m: motion(), ms: studioMotion(state: 'recording', mine: true, elapsed: 58)));
        r.toasts.listen((x) => said.add(x.text));
      });
      r.changed();
      await settle(t);
      said.clear();
      setPad(
        r,
        pad(
          m: motion(),
          ms: empty
              ? (studioMotion()..['last_result'] = '没有有效动作，没有生成草稿')
              : studioMotion(state: 'draft', mine: true, draft: {'duration_s': 60.0, 'events': 20, 'reason': '已达到 60 秒上限，尚未保存'}),
        ),
      );
      r.changed();
      await settle(t);
      expect(said, [empty ? '录制停了，没录到动作' : '录制停了，去「录一段动作」保存']);
      await done(t, r);
    }
  });

  appTest('存了 20 段，点最下面那段：那一行自己变成停止键，点它就停', (t) async {
    final r = await pumpApp(t, const Phone('360×640', 1080, 1920, 3, bottom: 48), page: () => const FuncRecordPage(), tweak: (r) {
      full(r);
      walking(r);
      setPad(r, pad(m: motion(), ms: studioMotion(clips: 20)));
      r.studio.onCmd = (name, a) async {
        if (a?['action'] != 'play') return <String, dynamic>{};
        setPad(r, pad(m: motion(), ms: studioMotion(state: 'playing', mine: true, elapsed: 1, clips: 20)));
        return {'state': 'playing', 'session_id': 'a' * 32};
      };
    });
    final rows = find.byIcon(Icons.play_circle_fill_rounded);
    await t.ensureVisible(rows.last);
    await t.pump();
    r.studio.cmds.clear();
    await t.tap(rows.last);
    await settle(t);
    r.changed();
    await settle(t);
    expect(cmds(r).join('|'), contains('action: play'));
    expect(tx('正在播放，点这里停').hitTestable(), findsOneWidget);
    r.studio.cmds.clear();
    await t.tap(tx('正在播放，点这里停'));
    await settle(t);
    expect(cmds(r).join('|'), contains('action: stop'));
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('玩法设置改了没保存就返回：先问；接着改的还在，不改了的才走', (t) async {
    void ready(FakeRobot r) {
      full(r);
      r.studio.replies['/api/play'] = {'ok': true, 'data': play()};
      setPad(r, pad(m: motion(), ms: studioMotion()));
    }

    final r = await pumpApp(t, userPhone, page: () => const PlayPage(), tweak: ready);
    await settle(t);
    // 没改过：直接走，不问
    await t.binding.handlePopRoute();
    await settle(t);
    expect([find.byType(PlayPage).evaluate().length, find.byType(BottomSheet).evaluate().length], [0, 0]);
    await done(t, r);

    final q = await pumpApp(t, userPhone, page: () => const PlayPage(), tweak: ready);
    await settle(t);
    final off = find.byWidgetPredicate((w) => w is PickChip && !w.on);
    await t.ensureVisible(off.first);
    await t.tap(off.first);
    await settle(t);
    expect(tx('保存'), findsOneWidget);
    await t.binding.handlePopRoute();
    await settle(t);
    expect(tx('改的还没保存'), findsOneWidget);
    await tapOn(t, tx('接着改'));
    expect([find.byType(PlayPage).evaluate().length, tx('保存').evaluate().length], [1, 1]);
    await t.binding.handlePopRoute();
    await settle(t);
    await tapOn(t, tx('不改了，返回'));
    await settle(t);
    expect(find.byType(PlayPage), findsNothing);
    expect(errors, isEmpty);
    await done(t, q);
  });

  test('点「开始走路」没成：说的是真原因', () {
    expect(refusalText('已经「准备好走」了：推摇杆就走'), '已经能走了，推摇杆就走');
    expect(refusalText('主程序没把走路策略开起来（可能还在回中或者没扶正）'), '没走起来。把它扶正、站稳，再点一次');
    expect(refusalText('正在搜索 / 配对手柄（会占蓝牙）：等它做完再开始走'), '正在找手柄，等它找完再试');
  });
}
