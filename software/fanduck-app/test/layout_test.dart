// 遥控页在各种屏幕上都要站得住：两个摇杆不挨着、够大、不出屏，哪儿都不溢出。
// 真机上出过一次两个摇杆贴在一起（宽 369 的手机），模拟器（宽 411）上看不出来。
import 'package:fanduck/ui/fit_screen.dart';
import 'package:fanduck/ui/home.dart';
import 'package:fanduck/ui/home_power.dart';
import 'package:fanduck/ui/pair.dart';
import 'package:fanduck/ui/widgets.dart';
import 'package:flutter/rendering.dart' show RenderParagraph;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/harness.dart';

const small = Phone('360x640 三键导航', 1080, 1920, 3, bottom: 48);
const fold = Phone('折叠屏内屏', 1768, 2208, 2.625);
const phones = [
  Phone('320x568', 640, 1136, 2),
  small,
  Phone('360x800', 1080, 2400, 3),
  userPhone,
  Phone('真机，显示大小调大', 1200, 2670, 3.75),
  Phone('393x852', 1179, 2556, 3),
  emulatorPhone,
  Phone('430x932', 1290, 2796, 3),
  Phone('折叠屏外屏', 904, 2316, 2.625),
  fold,
  Phone('平板', 1600, 2560, 2),
];

/// 手机和它不在同一个 WiFi 时，卡片上的三个键
const _netKeys = ['去手机 WiFi 设置', '让它换 WiFi', '先不管'];

/// 提示条那块底色的位置
Rect toastRect(WidgetTester t) =>
    t.getRect(find.descendant(of: find.byType(SnackBar), matching: find.byType(Material)).first);

void main() {
  test('缩放多少：手机看短边，横竖一样；又宽又矮的折叠屏不放到最大', () {
    expect(FitScreen.scaleFor(userPhone.logical), closeTo(0.898, 0.001));
    expect(FitScreen.scaleFor(userPhone.landscape.logical), closeTo(0.898, 0.001));
    expect(FitScreen.scaleFor(const Size(320, 568)), 0.85);
    expect(FitScreen.scaleFor(fold.logical), closeTo(1.026, 0.001));
    expect(FitScreen.scaleFor(const Size(800, 1280)), 1.25);
  });

  for (final land in [false, true]) {
    appTest('遥控页${land ? '横屏' : '竖屏'}：各种屏幕、状态、字号', (t) async {
      for (final phone in phones) {
        final p = land ? phone.landscape : phone;
        final k = FitScreen.scaleFor(p.logical);
        for (final (scene, size) in [for (final s in scenes) (s, 1.0), ('warns', 1.3), ('login', 1.3)]) {
          final r = await pumpApp(t, p, scene: scene, textScale: size);
          final where = '${p.name} $scene 字号$size';
          expect(errors, isEmpty, reason: where);
          // 手机连不到它时摇杆推了也没用，矮屏上让给提醒卡片：可以小，可以不画。别的时候一定要有
          final useless = scene == 'wifi';
          if (useless && find.byType(Joystick).evaluate().isEmpty) {
            await done(t, r);
            continue;
          }
          final a = t.getRect(find.byType(Joystick).at(0)), b = t.getRect(find.byType(Joystick).at(1));
          expect(b.left - a.right, greaterThan(35.9 * k), reason: '$where：摇杆挨得太近');
          // 手机上至少占四分之一屏宽；大屏上至少 120（提醒条冒出来的时候）
          if (!useless) {
            expect(a.width, greaterThan((p.logical.shortestSide / 4).clamp(0, 120)), reason: '$where：摇杆太小');
          }
          final screen = Offset.zero & p.logical;
          expect(screen.expandToInclude(a).expandToInclude(b), screen, reason: '$where：摇杆出屏');
          // 手机竖屏：不管摇杆多大都贴着两边，提醒条一出来也不往中间挤
          if (!land && p.logical.width < 500) {
            expect([a.left / k, (p.logical.width - b.right) / k], everyElement(closeTo(16, 0.5)), reason: where);
          }
          await done(t, r);
        }
      }
    });
  }

  appTest('真机和模拟器看起来一样：摇杆占屏幕宽的比例相同', (t) async {
    final share = <double>[];
    for (final p in [emulatorPhone, userPhone]) {
      final r = await pumpApp(t, p);
      share.add(t.getRect(find.byType(Joystick).first).width / p.logical.width);
      await done(t, r);
    }
    expect(share[1], closeTo(share[0], 0.01));
  });

  appTest('缩放以后手指按哪儿还是哪儿：摇杆推到头是 1，最右边的「我的」点得到', (t) async {
    final r = await pumpApp(t, userPhone);
    final stick = t.getRect(find.byType(Joystick).first);
    final g = await t.startGesture(stick.topCenter + Offset(0, stick.width / 2)); // 圆心：整列下面还有一行字
    await g.moveBy(Offset(stick.width, 0));
    await t.pump();
    expect(r.sticks.last.split(',').first, '1.00');
    await g.up();
    await t.pump();
    expect(r.sticks.last, startsWith('0.00,0.00'));
    await t.tapAt(Offset(userPhone.logical.width - 30, userPhone.logical.height - 24 - 10 - 28));
    await settle(t);
    expect(find.byType(PortraitRemote), findsNothing);
    await done(t, r);
  });

  appTest('推着摇杆时冒出提醒条、摇杆变小：手指没动，发出去的就不变', (t) async {
    final r = await pumpApp(t, const Phone('360x600 三键导航', 1080, 1800, 3, bottom: 48), scene: 'video');
    final before = t.getRect(find.byType(Joystick).first);
    final g = await t.startGesture(before.topCenter + Offset(0, before.width / 2));
    for (final dy in [-20.0, -5.0]) {
      await g.moveBy(Offset(0, dy));
      await t.pump();
    }
    final sent = r.sticks.last;
    expect(sent, startsWith('0.00,-0.'));
    r.studio.state!['servos'] = {'online': 13, 'total': 15, 'stale': ['右膝', '左踝']};
    r.changed();
    await settle(t);
    expect(t.getRect(find.byType(Joystick).first).width, lessThan(before.width - 10)); // 真的变小了，这条才测得到东西
    await g.moveBy(const Offset(0, -0.01));
    await t.pump();
    expect(r.sticks.last, sent);
    await g.up();
    await t.pump();
    expect(r.sticks.last, startsWith('0.00,0.00'));
    await done(t, r);
  });

  appTest('弹出提示条时，摇杆照样推得动', (t) async {
    for (final p in [userPhone, small, userPhone.landscape]) {
      final r = await pumpApp(t, p, scene: 'video');
      r.toast('舵机没都连上：左膝。关机断电，检查这几个舵机的线和插头，再开机试一次', bad: true); // 两行，最高的那种
      await settle(t);
      expect(find.byType(SnackBar), findsOneWidget);
      for (final i in [0, 1]) {
        final box = t.getRect(find.byType(Joystick).at(i));
        r.sticks.clear();
        final g = await t.startGesture(box.topCenter + Offset(0, box.width * 0.7)); // 按在中间那个圆钮的最下面
        await g.moveBy(Offset(box.width, box.width * -0.2)); // 推到最右边
        await t.pump();
        expect(r.sticks, isNotEmpty, reason: '${p.name} 第 $i 个摇杆被提示条盖住了');
        expect(r.sticks.last.split(',')[i * 2], '1.00', reason: '${p.name} 第 $i 个摇杆');
        await g.up();
        await t.pump();
      }
      await done(t, r);
    }
  });

  appTest('在别的页面弹的提示、马上回到遥控页：也不盖住摇杆的圆钮', (t) async {
    final r = await pumpApp(t, userPhone, scene: 'video', page: () => const Scaffold());
    r.toast('登录好了');
    t.state<NavigatorState>(find.byType(Navigator).first).pop();
    await settle(t);
    final stick = t.getRect(find.byType(Joystick).first);
    expect(toastRect(t).top, greaterThan(stick.top + stick.width * 0.71));
    await done(t, r);
  });

  appTest('提示条还在的时候回到遥控页：挪开，不盖住圆钮，字还在', (t) async {
    for (final p in [userPhone, userPhone.landscape]) {
      final r = await pumpApp(t, p, scene: 'video', page: () => const Scaffold());
      r.toast('没存上，再试一次', bad: true);
      await settle(t);
      t.state<NavigatorState>(find.byType(Navigator).first).pop();
      await settle(t);
      final stick = t.getRect(find.byType(Joystick).first);
      final knob = Rect.fromCircle(center: stick.topCenter + Offset(0, stick.width / 2), radius: stick.width * 0.21);
      expect(find.text('没存上，再试一次'), findsOneWidget);
      expect(toastRect(t).overlaps(knob), false, reason: p.name);
      await done(t, r);
    }
  });

  appTest('竖屏弹的提示，还没消失就转成横屏：不压住「站立锁定」', (t) async {
    final r = await pumpApp(t, userPhone, scene: 'video');
    r.toast('没发出去，再试一次', bad: true);
    await settle(t);
    setPhone(t, userPhone.landscape);
    await settle(t);
    expect(find.text('站立锁定').hitTestable(), findsOneWidget);
    await done(t, r);
  });

  appTest('连着弹好几条提示：只留最后一条，不排队', (t) async {
    final r = await pumpApp(t, userPhone, scene: 'video');
    for (var i = 1; i <= 5; i++) {
      r.toast('第 $i 条');
      await t.pump(const Duration(milliseconds: 150));
    }
    await settle(t);
    expect(find.text('第 5 条'), findsOneWidget);
    for (var i = 0; i < 25; i++) {
      await t.pump(const Duration(milliseconds: 100));
    }
    expect(find.byType(SnackBar), findsNothing);
    await done(t, r);
  });

  appTest('横屏弹的提示，还没消失就转成竖屏：照样看得见', (t) async {
    final r = await pumpApp(t, userPhone.landscape, scene: 'video');
    r.toast('没发出去，再试一次', bad: true);
    await settle(t);
    setPhone(t, userPhone);
    await settle(t);
    expect(toastRect(t).width, greaterThan(200));
    expect(errors, isEmpty);
    await done(t, r);
  });

  appTest('横屏、手机连不到它：弹出的提示不压住卡片上的键，也不压住走蓝牙的几个键', (t) async {
    for (final p in [userPhone.landscape, emulatorPhone.landscape]) {
      final r = await pumpApp(t, p, scene: 'wifi');
      r.toast('手机和它要连同一个 WiFi，才能推摇杆', bad: true);
      await settle(t);
      expect(find.byType(SnackBar), findsOneWidget);
      for (final key in [..._netKeys, '动作 ▾', '站立锁定', '开始走路']) {
        expect(find.text(key).hitTestable(), findsOneWidget, reason: '${p.name} $key');
      }
      await done(t, r);
    }
  });

  for (final p in [userPhone.landscape, small.landscape]) {
    appTest('横屏、大字号、手机连不到它：摇杆下面的字还在屏幕里 ${p.name}', (t) async {
      final r = await pumpApp(t, p, scene: 'wifi', textScale: 1.3);
      expect(errors, isEmpty);
      for (final s in ['走', '转身']) {
        expect(t.getRect(find.text(s)).bottom, lessThanOrEqualTo(p.logical.height));
      }
      await done(t, r);
    });
  }

  appTest('左右分屏很窄：电源键没被挤出屏幕', (t) async {
    const p = Phone('左右分屏', 1300, 1170, 3.25, top: 0, bottom: 0);
    final r = await pumpApp(t, p, scene: 'video');
    expect(errors, isEmpty);
    expect(t.getRect(find.byType(PowerButton)).right, lessThanOrEqualTo(p.logical.width));
    await done(t, r);
  });

  appTest('折叠屏横着用：顶栏那句提示不截断', (t) async {
    final r = await pumpApp(t, fold.landscape, scene: 'video', tweak: (r) => r.studio.state!['posture'] = 'limp');
    final hint = find.text('已卸力，点「站立锁定」站起来');
    expect(t.renderObject<RenderParagraph>(find.descendant(of: hint, matching: find.byType(RichText))).didExceedMaxLines, false);
    await done(t, r);
  });

  appTest('侧边菜单开着转成竖屏，再横过来时是收着的', (t) async {
    final r = await pumpApp(t, userPhone.landscape);
    await t.tap(find.byTooltip('其他页面'));
    await settle(t);
    expect(find.byType(NavigationRail), findsOneWidget);
    setPhone(t, userPhone);
    await settle(t);
    setPhone(t, userPhone.landscape);
    await settle(t);
    expect(find.byType(NavigationRail), findsNothing);
    await done(t, r);
  });

  appTest('手机连不到它时，提醒卡片上的三个键不用滑就点得到', (t) async {
    for (final (p, size) in [(userPhone, 1.0), (userPhone, 1.3), (emulatorPhone, 1.3), (userPhone.landscape, 1.0)]) {
      final r = await pumpApp(t, p, scene: 'wifi', textScale: size);
      for (final key in _netKeys) {
        expect(find.text(key).hitTestable(), findsOneWidget, reason: '${p.name} 字号$size：$key');
      }
      await done(t, r);
    }
  });

  appTest('打字打到一半转屏：还在这一页，字还在', (t) async {
    final r = await pumpApp(t, userPhone);
    await t.tap(find.text('语音'));
    await settle(t);
    await t.tap(find.text('文字对话'));
    await settle(t);
    await t.enterText(find.byType(TextField), '今天天气怎么样');
    setPhone(t, userPhone.landscape);
    await settle(t);
    expect(find.text('今天天气怎么样'), findsOneWidget);
    await done(t, r);
  });

  appTest('横屏屏幕矮：确认卡片的「取消」点得到，打字时输入框不被键盘挡住', (t) async {
    final p = userPhone.landscape;
    final r = await pumpApp(t, p, textScale: 1.3);
    bool? answer;
    confirmSheet(
      t.element(find.byType(HomeShell)),
      title: '开始倒立？',
      body: '先把它放在软的地方，周围空出一米。倒立时腿会突然用力，手离远一点；它要是歪了，马上点「停」。',
      ok: '拿稳了，开始',
    ).then((v) => answer = v);
    await settle(t);
    expect(errors, isEmpty);
    await t.ensureVisible(find.text('取消'));
    await t.pump();
    await t.tap(find.text('取消'));
    await settle(t);
    expect(answer, false);

    await t.tap(find.byTooltip('其他页面'));
    await settle(t);
    await t.tap(find.text('语音'));
    await settle(t);
    await t.tap(find.text('文字对话'));
    await settle(t);
    const keyboard = 200.0;
    t.view.viewInsets = FakeViewPadding(bottom: keyboard * p.dpr);
    await settle(t);
    expect(t.getRect(find.byType(TextField)).bottom, lessThan(p.logical.height - keyboard));
    await done(t, r);
  });

  appTest('横屏弹框里打字：键盘出来以后输入框整个看得到，焦点还在', (t) async {
    final p = userPhone.landscape;
    const keyboard = 200.0;
    for (final open in <void Function(BuildContext)>[(c) => askPinDialog(c, 3), askIpAndConnect]) {
      final r = await pumpApp(t, p);
      open(t.element(find.byType(HomeShell)));
      await settle(t);
      await t.tap(find.byType(TextField));
      await t.pump();
      for (var h = 0.0; h <= keyboard; h += 20) {
        t.view.viewInsets = FakeViewPadding(bottom: h * p.dpr); // 键盘是慢慢升上来的
        await t.pump(const Duration(milliseconds: 16));
      }
      await settle(t);
      final field = t.getRect(find.byType(TextField));
      expect(field.top, greaterThan(0));
      expect(field.bottom, lessThan(t.getRect(find.byType(FilledButton)).top + 1)); // 没滑到按钮后面去
      expect(t.getRect(find.byType(FilledButton)).bottom, lessThan(p.logical.height - keyboard));
      expect(t.state<EditableTextState>(find.byType(EditableText)).widget.focusNode.hasFocus, true);
      expect(t.testTextInput.hasAnyClients, true); // 键盘还连着，没有自己缩回去
      await done(t, r);
    }
  });
}
