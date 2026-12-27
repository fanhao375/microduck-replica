import 'dart:async';

import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/ui/voice_brain.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'pages/case.dart';
import 'pages/data.dart' hide aiView;
import 'pages/data_play.dart' hide play, models;
import 'support/harness.dart';

void ready(FakeRobot r) {
  fullRobot(r);
  setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
}

/// 等一个口令做完：里面有 0 秒的定时器（要往前拨时间），也有真的要等的
Future<void> finish(WidgetTester t) async {
  await settle(t);
  await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
  await settle(t);
}

void main() {
  appTest('口令没做成：原因只在页面里写一次，不再弹一条', (t) async {
    final r = await pumpApp(t, userPhone, tweak: ready);
    NavState.of(r).go(HomeTab.voice);
    await settle(t);
    r.studio.onCmd = (n, a) async => throw QError('refused', '正在更新');
    await t.tap(tx('叫一声'));
    await finish(t);
    expect(has('正在更新软件'), findsOneWidget);
    expect(find.byType(SnackBar), findsNothing);
    expect(brainOf(r).heardOk, isFalse);
    await done(t, r);
  });

  appTest('口令还没回话时来的别的提示：照样弹，也不当成这句没做成的原因', (t) async {
    final wait = Completer<void>();
    final r = await pumpApp(t, userPhone, tweak: ready);
    NavState.of(r).go(HomeTab.voice);
    await settle(t);
    r.studio.onCmd = (n, a) async {
      await wait.future;
      throw QError('refused', '正在更新');
    };
    await t.tap(tx('叫一声'));
    await t.pump();
    r.toast('电量只剩 9%，先停下来充电', bad: true);
    await settle(t);
    expect(find.descendant(of: find.byType(SnackBar), matching: has('电量只剩 9%')), findsOneWidget);
    wait.complete();
    await finish(t);
    expect(brainOf(r).did, contains('正在更新软件'));
    expect(find.descendant(of: find.byType(SnackBar), matching: has('正在更新软件')), findsNothing);
    await done(t, r);
  });

  appTest('遥控页点的动作没做成：照样弹', (t) async {
    final r = await pumpApp(t, userPhone, tweak: ready);
    r.studio.onCmd = (n, a) async => throw QError('refused', '正在更新');
    await t.runAsync(() => r.sound('chirp', '叫一声'));
    await settle(t);
    expect(find.descendant(of: find.byType(SnackBar), matching: has('正在更新软件')), findsOneWidget);
    await done(t, r);
  });
}
