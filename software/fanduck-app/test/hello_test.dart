// 开场打招呼、滑两次才退出
import 'package:fanduck/ui/hello.dart';
import 'package:fanduck/ui/home_shell.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/harness.dart';

void main() {
  /// 手机的返回手势；回来的是「App 退出了没有」
  Future<bool> back(WidgetTester t) async {
    var out = false;
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (c) async {
      if (c.method == 'SystemNavigator.pop') out = true;
      return null;
    });
    await t.binding.handlePopRoute();
    for (var i = 0; i < 4; i++) {
      await t.pump(const Duration(milliseconds: 50));
    }
    return out;
  }

  appTest('首页：滑一次只提示，两秒内再滑才退出', (t) async {
    final r = await pumpApp(t, userPhone);
    expect(await back(t), false);
    expect(find.text('再滑一次退出'), findsOneWidget);
    expect(await back(t), true);
    await done(t, r);
  });

  appTest('隔久了再滑，重新算', (t) async {
    final r = await pumpApp(t, userPhone);
    expect(await back(t), false);
    await t.pump(const Duration(milliseconds: 2500));
    expect(await back(t), false);
    await done(t, r);
  });

  appTest('在里面的页面：滑一次回上一页，不提示退出', (t) async {
    final r = await pumpApp(t, userPhone, page: () => const Scaffold(body: Text('里面的页')));
    expect(await back(t), false);
    await settle(t);
    expect(find.text('里面的页'), findsNothing);
    expect(find.byType(HomeShell), findsOneWidget);
    expect(find.text('再滑一次退出'), findsNothing);
    await done(t, r);
  });

  Future<List<int>> cover(WidgetTester t, {bool still = false}) async {
    final done = <int>[];
    await t.runAsync(HelloCover.warm);
    await t.pumpWidget(
      MediaQuery(
        data: MediaQueryData(size: const Size(411, 900), disableAnimations: still),
        child: Directionality(
          textDirection: TextDirection.ltr,
          child: HelloCover(onDone: () => done.add(1), child: const Text('首页')),
        ),
      ),
    );
    return done;
  }

  testWidgets('打招呼：放完自己收，下面的页面一直在；只收一次', (t) async {
    final done = await cover(t);
    var said = false;
    for (var i = 0; i < 900 && done.isEmpty; i++) {
      await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 4))); // 真的在解图
      await t.pump(const Duration(milliseconds: 20));
      said |= find.text('你好呀！').evaluate().isNotEmpty;
      expect(find.text('首页'), findsOneWidget);
    }
    expect([done, said], [[1], true]);
    await t.pump();
    expect(find.byType(CustomPaint), findsNothing);
    expect(t.takeException(), null);
  });

  testWidgets('点一下跳过；关了动画的手机不放', (t) async {
    final done = await cover(t);
    await t.pump(const Duration(milliseconds: 50));
    expect(done, isEmpty);
    await t.tapAt(const Offset(200, 300));
    await t.pump();
    expect(done, [1]);
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));

    await t.pumpWidget(const SizedBox());
    final off = await cover(t, still: true);
    await t.pump();
    expect(off, [1]);
    expect(find.byType(CustomPaint), findsNothing);
  });

  testWidgets('图坏了、解不出来：直接进首页，不卡住', (t) async {
    final done = <int>[];
    await t.pumpWidget(
      MediaQuery(
        data: const MediaQueryData(size: Size(411, 900)),
        child: Directionality(
          textDirection: TextDirection.ltr,
          child: HelloCover(onDone: () => done.add(1), child: const Text('首页')),
        ),
      ),
    );
    await t.pump();
    expect(done, [1]);
  });
}
