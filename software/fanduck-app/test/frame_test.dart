// 外框和遥控页的几条硬规矩：底栏五页的先后、标定页左边一列换右边、动作都收在「动作」里、切换档只有两个。
import 'package:fanduck/robot/drive.dart';
import 'package:fanduck/ui/calib_page.dart';
import 'package:fanduck/ui/duck_page.dart';
import 'package:fanduck/ui/home.dart';
import 'package:fanduck/ui/home_power.dart';
import 'package:fanduck/ui/nav.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/harness.dart';

/// 以前摆在遥控页上的那几个，连「星标」也开着
const _starred = {
  'pins2': ['crouch', 'idle_chest', 'roulade', 'chirp'],
};
const _moves = ['深蹲', '抖一抖', '前滚翻', '叫一声'];

void main() {
  for (final p in [userPhone, userPhone.landscape]) {
    appTest('动作都收在「动作」里，遥控页上不再摆着 ${p.name}', (t) async {
      final r = await pumpApp(t, p, scene: 'video', prefs: _starred);
      for (final m in _moves) {
        expect(find.text(m), findsNothing, reason: m);
      }
      await t.tap(find.textContaining('动作'));
      await settle(t);
      for (final m in _moves) {
        await t.ensureVisible(find.text(m));
        expect(find.text(m), findsOneWidget, reason: m);
      }
      expect(errors, isEmpty);
      await done(t, r);
    });

    appTest('切换档只有走路和头 ${p.name}', (t) async {
      final r = await pumpApp(t, p, scene: 'video');
      expect(find.text('走路').hitTestable(), findsOneWidget);
      expect(find.text('头').hitTestable(), findsOneWidget);
      expect(find.textContaining('身体'), findsNothing);
      expect(r.stickMode, StickMode.walk);
      await t.tap(find.text('头'));
      await settle(t);
      expect(r.stickMode, StickMode.head);
      await t.tap(find.text('走路'));
      await settle(t);
      expect(r.stickMode, StickMode.walk);
      await done(t, r);
    });
  }

  for (final p in [userPhone, userPhone.landscape]) {
    appTest('正在调舵机、程序没动静：姿态键、动作、切换档、摇杆都变淡点不动，电源键照样能点 ${p.name}', (t) async {
      for (final posture in ['servo_session', 'absent']) {
        final r = await pumpApp(t, p, scene: 'video', tweak: (r) => (r.studio.state ??= {})['posture'] = posture);
        for (final k in ['站立锁定', '开始走路', '动作 ▾', '头']) {
          expect(find.text(k), findsOneWidget, reason: '$posture $k');
          expect(find.text(k).hitTestable(), findsNothing, reason: '$posture $k');
        }
        expect(find.byType(PowerButton).hitTestable(), findsOneWidget, reason: posture);
        await done(t, r);
      }
      // 平时都点得到
      final r = await pumpApp(t, p, scene: 'video');
      expect(find.text('动作 ▾').hitTestable(), findsOneWidget);
      await done(t, r);
    });
  }

  appTest('底栏五页：遥控 标定 语音 功能 我的', (t) async {
    final r = await pumpApp(t, userPhone);
    final x = [for (final n in ['遥控', '标定', '语音', '功能', '我的']) t.getCenter(find.text(n).last).dx];
    expect(x, [...x]..sort());
    expect(HomeTab.values.map((e) => e.label), ['遥控', '标定', '语音', '功能', '我的']);
    await done(t, r);
  });

  for (final p in [userPhone, userPhone.landscape]) {
    appTest('标定页：左边一列点哪样，右边就换成哪样；离开再回来还停在那 ${p.name}', (t) async {
      final r = await pumpApp(t, p);
      NavState.of(r).go(HomeTab.calib);
      await settle(t);
      final seen = <String>{};
      double? left;
      for (final c in CalibTab.values) {
        final key = find.descendant(of: find.byType(CalibPage), matching: find.text(c.label)).first;
        await t.ensureVisible(key);
        left ??= t.getCenter(key).dx;
        expect(t.getCenter(key).dx, closeTo(left, 1), reason: '${c.label} 不在左边那一列');
        await t.tap(key);
        await settle(t);
        expect(NavState.of(r).calib, c);
        // 右边真的换了：看得见的字和前面几样都不一样
        final words = [
          for (final e in find.descendant(of: find.byType(CalibPage), matching: find.byType(Text)).evaluate())
            if (t.getTopLeft(find.byWidget(e.widget)).dx > left + 40) (e.widget as Text).data ?? '',
        ].join('|');
        expect(seen.add(words), true, reason: '${c.label} 右边没换');
      }
      expect(errors, isEmpty);
      NavState.of(r).go(HomeTab.voice);
      await settle(t);
      NavState.of(r).go(HomeTab.calib);
      await settle(t);
      expect(NavState.of(r).calib, CalibTab.values.last);
      await done(t, r);
    });

    appTest('点头像、点名字都进这一只的设备页 ${p.name}', (t) async {
      for (final tapName in [false, true]) {
        final r = await pumpApp(t, p, scene: 'video');
        final name = find.textContaining('3F2A').first;
        await t.tapAt(tapName ? t.getCenter(name) : t.getRect(name).centerLeft - const Offset(26, 0));
        await settle(t);
        expect(find.byType(DuckPage), findsOneWidget, reason: tapName ? '点名字' : '点头像');
        await done(t, r);
      }
    });
  }

  appTest('没加过鸭子：点头像直接去加一只，不进空的设备页', (t) async {
    final r = await pumpApp(t, userPhone, scene: 'offline', tweak: (r) => setDucks(r, 0));
    openDuck(t.element(find.byType(HomeShell)));
    await settle(t);
    expect(find.byType(DuckPage), findsNothing);
    await done(t, r);
  });
}
