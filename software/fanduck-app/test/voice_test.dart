import 'dart:async';

import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/robot.dart' show KnownRobot;
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/me_ai.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:fanduck/ui/voice_brain.dart';
import 'package:fanduck/ui/voice_page.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/harness.dart';
import 'pages/case.dart';
import 'pages/data.dart' hide aiView;
import 'pages/data_play.dart' hide play, models;
import 'pages/runner.dart';

final ops = <String>[];

void setup(FakeRobot r, {List<Map<String, dynamic>> conns = const [], String? current, bool? tools = false}) {
  fullRobot(r);
  ops.clear();
  r.studio.knowns['/api/asr'] = true;
  setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
  var list = conns;
  var cur = current;
  var tl = tools;
  Map<String, dynamic> view() => {'ok': true, ...aiView(current: cur, conns: list, tools: tl)};
  r.studio.replies['/api/ai'] = (dynamic j) {
    if (j is! Map) return view();
    ops.add('${j['op']}:${j['id'] ?? j['enabled'] ?? (j['connection'] as Map?)?['name']}');
    switch (j['op']) {
      case 'save':
        final c = j['connection'] as Map;
        final id = c['id'] ?? 'n${list.length + 1}';
        list = [
          for (final x in list) if (x['id'] != id) x,
          {...c.cast<String, dynamic>()..remove('api_key'), 'id': id, 'revision': 1, 'key_configured': true, 'missing': [], 'ready': true},
        ];
        return {...view(), 'saved_id': id};
      case 'select':
        cur = j['id'] as String?;
      case 'delete':
        list = [for (final x in list) if (x['id'] != j['id']) x];
        if (cur == j['id']) cur = null;
      case 'tools_save':
        tl = j['enabled'] as bool;
        return {'ok': true, 'tools': {'enabled': tl}};
      case 'chat':
        return {'ok': true, 'text': 'AI说的'};
    }
    return view();
  };
}

Future<void> send(WidgetTester t, String s) async {
  await t.enterText(find.byType(TextField).last, s);
  await t.pump();
  await tapOn(t, tx('发送'), waits: 10);
  await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
  await settle(t);
}

Future<void> openVoice(WidgetTester t, FakeRobot r, {bool chat = false}) async {
  NavState.of(r).go(HomeTab.voice);
  await settle(t);
  if (chat) {
    await t.tap(tx('文字对话'));
    await settle(t);
  }
}

/// 叫它做一个口令，等到有结果（里面要等真的异步，直接 await 会卡住）
Future<CmdOutcome?> command(WidgetTester t, FakeRobot r, String s) async {
  CmdOutcome? got;
  unawaited(brainOf(r).runCommand(t.element(find.byType(VoicePage)), parseCommand(s)!).then((v) => got = v));
  for (var i = 0; i < 5 && got == null; i++) {
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await settle(t);
  }
  return got;
}

void main() {
  // 原话照 duck-echo 的 voice_commands.py 抄的
  test('它自己听到、没做成的原因：每一条都说得出下一步，没有英文', () {
    const down = 'robot must be upright and homed with torque confirmed', sitting = 'robot is sitting; stand up first';
    expect(robotCmdWhy('nod', down), '它还没站好。托稳它，再说「站起来」。');
    expect(robotCmdWhy('stand', down), '没站起来。去「遥控」页点「站立锁定」。');
    expect(robotCmdWhy('stop', down), '它没在走');
    expect(robotCmdWhy('roulade', sitting), '它坐着，先说「站起来」');
    expect(robotCmdWhy('stop', sitting), '它没在走');
    expect(robotCmdWhy('walk', '板载语音不能控制步进，请用手机麦克风或手柄。'), '走路要去「遥控」页推摇杆');
    expect(robotCmdWhy('nod', '不能进入保持：正在确认实际 HOME 和直立姿态（连续 3 帧）；请回 HOME、扶正后重新按键'), '它没站稳。扶正它，再说一次。');
    expect(robotCmdWhy('nod', '不能进入保持：舵机反馈不完整或不新鲜'), '有舵机没反应，去「标定」页看看');
    for (final raw in [
      'sitting with policy off; use the existing recovery procedure',
      'walking policy is not running; stand up and start it first',
      'walking policy was not started',
      'sit/stand policy is not installed',
      'software update in progress',
      'software / native update in progress',
      'controller mapping in progress',
      'robot is not in motion control mode',
      'posture request accepted but target state not confirmed',
      'cannot read current sitting state',
      'robotd refused robot.do: x',
      'cancelled',
      'not driving',
      null,
    ]) {
      final s = robotCmdWhy('sit', raw);
      expect(s, isNotEmpty);
      expect(RegExp('[A-Za-z]').hasMatch(s), isFalse, reason: '$raw => $s');
    }
  });

  appTest('第一个 AI 存好就用；第二个存好不抢，点「改用它」才换；删除先问', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const MeAiPage(), tweak: (r) => setup(r));
    await t.enterText(find.byType(TextField).first, 'sk-1');
    await t.pump();
    await tapOn(t, tx('保存'), waits: 10);
    expect(ops, ['save:DeepSeek', 'select:n1']);
    expect(tx('好了，聊天就用它'), findsOneWidget);
    expect(tx('去聊两句'), findsOneWidget);

    ops.clear();
    await tapOn(t, tx('用哪个 AI'), waits: 8);
    await tapOn(t, tx('＋ 加一个'), waits: 8);
    expect(tx('加一个 AI'), findsOneWidget);
    await t.enterText(find.byType(TextField).first, 'sk-2');
    await t.pump();
    await tapOn(t, tx('保存'), waits: 10);
    expect(ops, ['save:DeepSeek 2']);
    expect(tx('编辑「DeepSeek 2」'), findsOneWidget);
    await tapOn(t, tx('改用它'), waits: 10);
    expect(ops, ['save:DeepSeek 2', 'select:n2']);
    expect(tx('改 Key、测试、删除'), findsOneWidget);

    ops.clear();
    await tapOn(t, tx('改 Key、测试、删除'));
    await tapOn(t, tx('删除'), waits: 8);
    expect(has('只会简单聊几句'), findsOneWidget);
    await tapOn(t, tx('取消'), waits: 8);
    expect(ops, isEmpty);
    await tapOn(t, tx('删除'), waits: 8);
    await tapOn(t, tx('删除'), waits: 10);
    expect(ops, ['delete:n2']);
    expect(tx('还没选'), findsOneWidget);
    expect(errors, isEmpty);

    // 点一个就用它
    ops.clear();
    await tapOn(t, tx('用哪个 AI'), waits: 8);
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('DeepSeek')), waits: 10);
    expect(ops, ['select:n1']);
    await done(t, r);
  });

  appTest('AI 自己决定动作：打开先问，关掉不问', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const MeAiPage(), tweak: (r) => setup(r, conns: [conn('c1', '豆包')], current: 'c1'));
    Finder sw() => find.descendant(of: find.ancestor(of: tx('AI 自己决定动作'), matching: find.byType(InkWell)), matching: find.byType(Switch));
    await tapOn(t, sw(), waits: 8);
    expect(has('不会再问你'), findsOneWidget);
    await tapOn(t, tx('取消'), waits: 8);
    expect(ops, isEmpty);
    await tapOn(t, sw(), waits: 8);
    await tapOn(t, tx('打开'), waits: 10);
    expect(ops, ['tools_save:true']);
    expect(has('AI 自己决定的不会问'), findsOneWidget);
    await tapOn(t, sw(), waits: 10);
    expect(ops, ['tools_save:true', 'tools_save:false']);
    await done(t, r);
  });

  appTest('文字对话：AI 会自己动、又关了「用说的控制它」：不发，点「去关」进 AI 设置', (t) async {
    final r = await pumpApp(t, userPhone, prefs: const {'ai.ctrl': false}, tweak: (r) => setup(r, conns: [conn('c1', '豆包')], current: 'c1', tools: true));
    await openVoice(t, r, chat: true);
    expect(has('AI 会自己让它动'), findsOneWidget);
    await send(t, '你是谁');
    expect(ops, isEmpty);
    expect(has('这句没发'), findsOneWidget);
    await tapOn(t, tx('去关'), waits: 8);
    expect(find.byType(MeAiPage), findsOneWidget);
    await done(t, r);
  });

  appTest('文字对话：AI 会自己动：翻滚、卸力先问，取消就不发', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r, conns: [conn('c1', '豆包')], current: 'c1', tools: true));
    await openVoice(t, r, chat: true);
    await t.enterText(find.byType(TextField).last, '前滚翻');
    await t.pump();
    await tapOn(t, tx('发送'), waits: 10);
    expect(tx('让 ${r.duckName} 前滚翻？'), findsOneWidget);
    await tapOn(t, tx('取消'), waits: 10);
    expect(ops, isEmpty);
    expect(tx('好，不做了'), findsOneWidget);
    await t.enterText(find.byType(TextField).last, '前滚翻');
    await t.pump();
    await tapOn(t, tx('发送'), waits: 10);
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('前滚翻')), waits: 10);
    expect(ops, ['chat:c1']);
    expect(tx('AI说的'), findsOneWidget);
    // 卸力：关了「危险动作先问一句」也问
    await brainOf(r).setPref('ai.ask', false);
    ops.clear();
    await t.enterText(find.byType(TextField).last, '卸力');
    await t.pump();
    await tapOn(t, tx('发送'), waits: 10);
    expect(tx('让 ${r.duckName} 卸力？'), findsOneWidget);
    await tapOn(t, tx('取消'), waits: 10);
    expect(ops, isEmpty);
    // 翻滚不问了
    await t.enterText(find.byType(TextField).last, '前滚翻');
    await t.pump();
    await tapOn(t, tx('发送'), waits: 10);
    expect(has(' 前滚翻？'), findsNothing);
    expect(ops, ['chat:c1']);
    await done(t, r);
  });

  appTest('文字对话：零位没保存、它软着，AI 会自己动：不发，免得它自己站起来', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r, conns: [conn('c1', '豆包')], current: 'c1', tools: true));
    r.studio.state = {...r.studio.state!, 'posture': 'limp', 'commit': {'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新']}};
    r.changed();
    await openVoice(t, r, chat: true);
    await send(t, '点点头');
    expect(has('零位还没保存'), findsOneWidget);
    expect(ops, isEmpty);
    r.studio.state = {...r.studio.state!, 'posture': 'holding'};
    r.changed();
    await send(t, '点点头');
    expect(ops, ['chat:c1'], reason: '已经站着了就不拦');
    await done(t, r);
  });

  // 「停」「卸力」等不得 AI 想，也不能被「零位还没保存」挡住
  for (final (name, posture, dirty) in [('站着', 'policy', false), ('坐着、零位没保存', 'sitting', true)]) {
    appTest('文字对话：AI 会自己动，它$name：说「卸力」，点了头 App 自己马上卸', (t) async {
      final r = await pumpApp(t, userPhone, tweak: (r) => setup(r, conns: [conn('c1', '豆包')], current: 'c1', tools: true));
      r.studio.state = {...r.studio.state!, 'posture': posture, if (dirty) 'commit': {'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新']}};
      r.changed();
      await openVoice(t, r, chat: true);
      r.studio.cmds.clear();
      await send(t, '卸力');
      expect(tx('让 ${r.duckName} 卸力？'), findsOneWidget);
      await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('卸力')), waits: 10);
      await settle(t);
      expect(r.studio.cmds.where((c) => c.startsWith('relax')), hasLength(1));
      expect(ops, isEmpty);
      await done(t, r);
    });
  }

  appTest('文字对话：AI 会自己动，它在走：说「停」，App 自己马上停，连 AI 的设置都不等', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r, conns: [conn('c1', '豆包')], current: 'c1', tools: true));
    r.studio.state = {...r.studio.state!, 'posture': 'walking'};
    r.changed();
    await openVoice(t, r, chat: true);
    r.studio.cmds.clear();
    r.studio.replies['/api/ai'] = (dynamic _) => Completer<dynamic>().future; // 它那边卡住了
    await send(t, '停');
    expect(r.studio.cmds.where((c) => c.contains('walk_stop')), hasLength(1));
    expect(ops, isEmpty);
    await done(t, r);
  });

  appTest('只连着蓝牙：说「停」，发之前一问其实是软的：不能变成让它站起来', (t) async {
    final sent = <String>[];
    final r = await pumpApp(t, userPhone, tweak: (r) {
      mismatch(r);
      r.seated = false;
      r.homed = true;
      r.ble.onCall = (m, p) async {
        if (m == 'robot.policies') return {'sitting': false, 'homed': false};
        sent.add(m);
        return {'accepted': true};
      };
    });
    await openVoice(t, r);
    sent.clear();
    expect((await command(t, r, '停'))?.text, '它没在走');
    expect(sent.where((m) => m != 'robot.health'), isEmpty);
    await done(t, r);
  });

  appTest('站起来以后说「坐下」：不能还说「它已卸力」', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r));
    r
      ..seated = false
      ..homed = false; // 站起来之前读的
    r.studio.state = {...r.studio.state!, 'posture': 'policy'};
    r.changed();
    await openVoice(t, r);
    final o = await command(t, r, '坐下');
    expect((o?.ok, o?.text), (true, ''));
    await done(t, r);
  });

  appTest('文字对话：AI 只聊天时口令由 App 做，别的话给 AI；关了「对话和聊天」不发给 AI', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r, conns: [conn('c1', '豆包')], current: 'c1'));
    await openVoice(t, r, chat: true);
    r.studio.cmds.clear();
    await send(t, '叫一声');
    expect(ops, isEmpty);
    expect(r.studio.cmds, isNotEmpty);
    expect(tx('好，叫一声'), findsOneWidget);
    await send(t, '你是谁');
    expect(ops, ['chat:c1']);
    await brainOf(r).setPref('ai.chat', false);
    await settle(t);
    ops.clear();
    await send(t, '你是谁');
    expect(ops, isEmpty);
    expect(has('我叫 '), findsOneWidget);
    // 清空
    await tapOn(t, tx('清空聊天'));
    expect(brainOf(r).chat, isEmpty);
    expect(tx('清空聊天'), findsNothing);
    await done(t, r);
  });

  appTest('对它说：开麦克风、口令、卸力、几个设置都真的发出去', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r));
    await openVoice(t, r);
    r.studio.cmds.clear();
    await t.tap(find.bySemanticsLabel('它的麦克风'));
    await settle(t);
    expect(r.studio.cmds.join('|'), contains('listening: true'));
    r.studio.cmds.clear();
    await tapOn(t, tx('前滚翻'), waits: 8);
    expect(r.studio.cmds, isEmpty);
    await tapOn(t, tx('取消'), waits: 8);
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await settle(t);
    expect(r.studio.cmds, isEmpty);
    expect(has('刚刚听到：前滚翻'), findsOneWidget);
    await t.enterText(find.byType(TextField), '卸力');
    await t.pump();
    await tapOn(t, tx('发送'), waits: 8);
    expect(tx('让 ${r.duckName} 卸力？'), findsOneWidget);
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('卸力')), waits: 8);
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await settle(t);
    expect(r.studio.cmds, ['relax null']);
    r.studio.cmds.clear();
    await tapOn(t, tx('语音设置'), waits: 6);
    await tapOn(t, find.byType(Switch).first, waits: 8);
    expect(r.studio.cmds.join('|'), contains('music: true'));
    await tapOn(t, tx('中'), waits: 8);
    expect(r.studio.cmds.join('|'), contains('denoise: moderate'));
    await tapOn(t, tx('麦克风'), waits: 8);
    expect(NavState.of(r).calib, CalibTab.mic);
    expect(NavState.of(r).tab, HomeTab.calib);
    expect(errors, isEmpty);
    await done(t, r);
  });

  // ---------- 换一只
  /// 换到另一只：和 Robot 里一样，先加一，再换名字
  Future<void> switchTo(WidgetTester t, FakeRobot r, String id) async {
    if (!r.known.any((k) => k.id == id)) r.known.add(KnownRobot(id, 'microduck', null));
    r.duckNo++;
    r.currentId = id;
    r.changed();
    await settle(t);
  }

  appTest('文字对话：等 AI 设置回话的时候换了一只，动作不会发给新的这只', (t) async {
    final wait = Completer<void>();
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r, conns: [conn('c1', '豆包')], current: 'c1'));
    await openVoice(t, r, chat: true);
    final answer = r.studio.replies['/api/ai'] as Function;
    r.studio.replies['/api/ai'] = (dynamic j) async {
      if (j is! Map) await wait.future;
      return answer(j);
    };
    final a = r.current!.id;
    r.studio.cmds.clear();
    await t.enterText(find.byType(TextField).last, '叫一声');
    await t.pump();
    await t.tap(tx('发送'));
    await t.pump();
    await switchTo(t, r, '98:D6:BB:00:00:0B');
    wait.complete();
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await settle(t);
    expect(r.studio.cmds.where((c) => c.contains('chirp')), isEmpty, reason: '这句是说给原来那只的');
    expect(tx('叫一声'), findsOneWidget, reason: '只剩快捷短句里的那个');
    // 换回来，那句还在，也说了怎么回事
    await switchTo(t, r, a);
    expect(has('刚才换了一只'), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('换了一只：刚刚听到的、没改成的、聊天都不带过去，聊天换回来还在', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r));
    await openVoice(t, r);
    final a = r.current!.id;
    await t.enterText(find.byType(TextField), '走两步');
    await t.pump();
    await tapOn(t, tx('发送'), waits: 8);
    expect(has('刚刚听到：走两步'), findsOneWidget);
    r.studio.onCmd = (n, args) async => throw QError('refused', '正在更新');
    await t.tap(find.bySemanticsLabel('它的麦克风'));
    await settle(t);
    expect(brainOf(r).audioErr, isNotNull);
    r.studio.onCmd = null;
    await t.tap(tx('文字对话'));
    await settle(t);
    await send(t, '你是谁');
    expect(has('我叫 '), findsOneWidget);

    await switchTo(t, r, '98:D6:BB:00:00:0B');
    expect(has('我叫 '), findsNothing);
    expect(tx('清空聊天'), findsNothing);
    await t.tap(tx('对它说'));
    await settle(t);
    expect(has('刚刚听到'), findsNothing);
    expect(brainOf(r).audioErr, isNull);

    await switchTo(t, r, a);
    await t.tap(tx('文字对话'));
    await settle(t);
    expect(has('我叫 '), findsOneWidget);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('口令还没回话就换了一只：新的这只不写「没做成」，也不灰着', (t) async {
    final wait = Completer<void>();
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r));
    await openVoice(t, r);
    r.studio.onCmd = (n, args) async {
      await wait.future;
      throw QError('superseded');
    };
    await t.tap(tx('叫一声'));
    await t.pump();
    expect(brainOf(r).cmdBusy, isTrue);
    await switchTo(t, r, '98:D6:BB:00:00:0B');
    expect(brainOf(r).cmdBusy, isFalse);
    wait.complete();
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await settle(t);
    expect(has('没做成'), findsNothing);
    expect(has('刚刚听到'), findsNothing);
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('再进这一页：半分钟以前听到的不算「刚刚」', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r));
    await openVoice(t, r);
    await t.enterText(find.byType(TextField), '走两步');
    await t.pump();
    await tapOn(t, tx('发送'), waits: 8);
    NavState.of(r).go(HomeTab.play);
    await settle(t);
    NavState.of(r).go(HomeTab.voice);
    await settle(t);
    expect(has('刚刚听到：走两步'), findsOneWidget);
    brainOf(r).heardAt = DateTime.now().subtract(const Duration(seconds: 31));
    NavState.of(r).go(HomeTab.play);
    await settle(t);
    NavState.of(r).go(HomeTab.voice);
    await settle(t);
    expect(has('刚刚听到'), findsNothing);
    await done(t, r);
  });

  // 出厂就没设登录密码，它不让用 AI
  appTest('没设登录密码：语音页、AI 设置页都能直接去设', (t) async {
    void noPw(FakeRobot r) {
      setup(r);
      r.studio.state!['auth'] = {'has_password': false};
      r.studio.replies['/api/ai'] = (dynamic j) =>
          StudioResponse(403, {'ok': false, 'code': 'password_required', 'error': '请先在设置中配置网页密码，再使用 AI 连接'});
    }

    var r = await pumpApp(t, userPhone, page: () => const MeAiPage(), tweak: noPw);
    expect(tx('再读一次'), findsNothing);
    await tapOn(t, tx('去设'), waits: 8);
    expect(find.byType(PasswordPage), findsOneWidget);
    await done(t, r);
    r = await pumpApp(t, userPhone, tweak: noPw);
    await openVoice(t, r, chat: true);
    expect(tx('要先设登录密码，才能用 AI'), findsOneWidget);
    await tapOn(t, tx('去设'), waits: 8);
    expect(find.byType(PasswordPage), findsOneWidget);
    await done(t, r);
  });

  appTest('文字对话：键盘出来、手机横过来，最后一句都看得见', (t) async {
    final r = await pumpApp(t, userPhone, tweak: (r) => setup(r));
    await openVoice(t, r, chat: true);
    for (final s in ['叫一声', '你是谁', '叫一声', '你是谁']) {
      await send(t, s);
    }
    final last = tx(brainOf(r).chat.last.text).last;
    expect(last.hitTestable(), findsOneWidget);
    t.view.viewInsets = FakeViewPadding(bottom: 300 * t.view.devicePixelRatio);
    await settle(t);
    await settle(t);
    expect(last.hitTestable(), findsOneWidget, reason: '键盘出来了');
    t.view.resetViewInsets();
    await done(t, r);
  });

  appTest('横屏「对它说」：听到了什么，不用往下滑就看得见', (t) async {
    final r = await pumpApp(t, userLand, tweak: (r) => setup(r));
    await openVoice(t, r);
    unawaited(brainOf(r).hear(t.element(find.byType(VoicePage)), '叫一声'));
    await settle(t);
    await settle(t);
    expect(has('刚刚听到：叫一声').hitTestable(), findsOneWidget);
    await done(t, r);
  });
}
