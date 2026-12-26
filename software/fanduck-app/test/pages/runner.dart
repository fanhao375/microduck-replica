// ignore_for_file: avoid_print
// 打开一页的一种样子：出图、量版面、找漏改的旧说法
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'audit.dart';
import 'case.dart';

/// 用户手机横过来，状态栏和手势条都在（遥控以外的页不是沉浸模式）
const userLand = Phone('pz261a-横', 2670, 1200, 3.25, top: 24, bottom: 24, left: 24);

/// 平时量这几种；[full] 再加别的屏幕
List<(Phone, double)> screens({bool full = false}) => [
  (userPhone, 1.0),
  (userPhone, 1.3),
  (const Phone('320x568', 640, 1136, 2), 1.0),
  (const Phone('360x640', 1080, 1920, 3, bottom: 48), 1.3),
  (const Phone('800x1280', 1600, 2560, 2), 1.0),
  (userLand, 1.0),
  (userPhone.landscape, 1.0),
  if (full) ...[
    (emulatorPhone, 1.0),
    (emulatorPhone, 1.3),
    (const Phone('360x640', 1080, 1920, 3, bottom: 48), 1.0),
    (const Phone('320x568', 640, 1136, 2), 1.3),
    (const Phone('430x932', 1290, 2796, 3), 1.0),
    (const Phone('673x841', 1768, 2208, 2.625), 1.0),
    (const Phone('800x1280', 1600, 2560, 2), 1.3),
    (const Phone('pz261a大显示', 1200, 2670, 3.75), 1.0),
    (userLand, 1.3),
    (const Phone('1280x800', 2560, 1600, 2), 1.0),
    (const Phone('360x640', 1080, 1920, 3).landscape, 1.0),
  ],
];

/// 这几种说法不该再出现在界面上（机器人自己说的原话除外，出现了要看一眼是不是）
final banned = RegExp(
  r'Studio|控制通道|视频通道|主程序|配套驱动|上力|松力|在线|未连接|连接中|配网|算了|安全关机|回放|自主|首页|拔电|红线|提醒线|离线小脑|ToF|快捷栏|API Key|密钥|修饰键|管理员密码|上手清单|策略|padd|duck-echo|robotd|configd|我的 ›|我的›|尾号|备选|发送中|已发给|走路模式|头模式|身体模式|这一版还没做|心情|忘掉|没设主人|奇奇萌|重放|标定模式|重启它|microduck 说|提示：|duck 1|松掉|站姿|扶稳|放稳',
);

/// 打开这一页时点不下去了（测试写错，或者真的点不到）
String? actError;

Future<FakeRobot> openCase(WidgetTester t, Case c, Phone p, double ts) async {
  final r = await pumpApp(t, p, scene: c.scene, textScale: ts, page: c.page, tweak: c.tweak, prefs: c.prefs);
  actError = null;
  try {
    if (c.tab != null) {
      NavState.of(r).go(c.tab!, calib: c.calib);
      await settle(t);
    }
    if (r.studio.padSnapshot != null && r.studio.lastFrameAt['pad'] == null) {
      r.studio.lastFrame['pad'] = r.studio.padSnapshot!;
      r.studio.lastFrameAt['pad'] = DateTime.now().add(const Duration(hours: 1));
      r.changed();
      await settle(t);
    }
    if (c.act != null) await c.act!(t, r);
    await clearBars(t);
  } catch (e) {
    actError = e.toString().split('\n').first;
  }
  return r;
}

/// 自己弹的提示不算页面内容
Future<void> clearBars(WidgetTester t) async {
  final m = find.byType(ScaffoldMessenger);
  if (m.evaluate().isEmpty) return;
  t.state<ScaffoldMessengerState>(m.first).clearSnackBars();
  await t.pump(const Duration(milliseconds: 50));
  await t.pump(const Duration(milliseconds: 400));
}

Finder? modalOf(Case c) => switch (c.modal) {
  'sheet' => find.byType(BottomSheet),
  'dialog' => find.byType(Dialog),
  'menu' => find.byWidgetPredicate((w) => w.runtimeType.toString() == '_PowerMenu'),
  _ => null,
};

/// 浮着的底栏的上沿；没有底栏是 null
double? navTop(WidgetTester t, Case c) {
  if (c.page != null || c.modal != null) return null;
  final bar = find.descendant(
    of: find.byWidgetPredicate((w) => w is Scaffold && w.bottomNavigationBar != null),
    matching: find.text(HomeTab.mine.label),
  );
  if (bar.evaluate().isEmpty) return null;
  for (final e in find.ancestor(of: bar.last, matching: find.byType(Container)).evaluate()) {
    final d = (e.widget as Container).decoration;
    if (d is BoxDecoration && d.boxShadow != null) return globalRect(e.renderObject! as RenderBox).top;
  }
  return null;
}

/// 从头滚到尾，每一屏都看：[each] 收到这一屏能看见的字
Future<List<String>> sweep(WidgetTester t, Case c, {void Function(Para p)? each}) async {
  final out = <String>[];
  final within = modalOf(c);
  if (within != null && within.evaluate().isEmpty) return ['弹窗没打开'];
  final screen = t.view.physicalSize / t.view.devicePixelRatio;
  final nav = navTop(t, c);
  final root = within == null ? t.binding.renderViews.first : within.evaluate().last.renderObject!;
  void look() {
    for (final x in audit(t, within: within, navTop: nav)) {
      if (!out.contains(x)) out.add(x);
    }
    if (each != null) paragraphs(root, screen).where((p) => p.vis != Rect.zero).forEach(each);
  }

  final s = mainScroll(t, within: within);
  if (s == null) {
    look();
    return out;
  }
  s.position.jumpTo(0);
  await t.pump();
  for (var n = 0; n < 60; n++) {
    look();
    final pos = s.position;
    if (pos.pixels >= pos.maxScrollExtent - 0.5) break;
    pos.jumpTo((pos.pixels + pos.viewportDimension * 0.7).clamp(0, pos.maxScrollExtent));
    await t.pump();
  }
  // 到底了：最后一样东西要在底栏、手势条上面看得全
  final limit = nav ?? screen.height;
  var low = 0.0;
  var what = '';
  for (final x in paragraphs(within == null ? s.context.findRenderObject()! : root, screen)) {
    if (x.full.bottom > low) {
      low = x.full.bottom;
      what = x.text;
    }
  }
  if (low > limit + 0.5) out.add('滚到底还盖着「$what」底 ${low.toStringAsFixed(0)} 界 ${limit.toStringAsFixed(0)}');
  return out;
}

String _file(String s) => s.replaceAll(RegExp(r'[\\/:*?"<>| ]'), '_');

/// 出图：用户的手机，竖着；一页太长就把屏幕拉长，一张看完整页。[land] 时再出一张横的。
/// 同时把看得见的字写进 [texts]，旧说法打印出来
Future<void> pictures(WidgetTester t, Case c, String dir, StringBuffer texts, {bool land = false}) async {
  final r = await openCase(t, c, userPhone, 1);
  if (actError == null && modalOf(c)?.evaluate().isEmpty == true) actError = '弹窗没打开';
  if (actError != null) {
    print('打不开 ${c.name}：$actError');
    return done(t, r);
  }
  final s = mainScroll(t, within: modalOf(c));
  final extra = s?.position.maxScrollExtent ?? 0;
  if (extra > 0 && c.modal == null) {
    final l = userPhone.logical;
    // 页面按短边缩放过，滚动的长度也要按同样的比例换回屏幕上的长度
    setPhone(t, userPhone.at(l.width, l.height + (extra * 1.02).clamp(0, 3600)));
    await settle(t);
  }
  await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 60)));
  await t.pump();
  await shot(t, '$dir/${_file(c.name)}.png');
  final seen = <String>{};
  if (extra > 0) setPhone(t, userPhone);
  await settle(t);
  final was = mainScroll(t, within: modalOf(c))?.position.pixels ?? 0;
  await sweep(t, c, each: (p) => seen.add(p.text.replaceAll('\n', '⏎')));
  // 看完滚回原来的地方，横屏那张才是一打开的样子
  if (mainScroll(t, within: modalOf(c))?.position case final pos?) pos.jumpTo(was.clamp(0, pos.maxScrollExtent));
  texts.writeln('## ${c.name}（${seen.join().length} 字）');
  for (final x in seen) {
    texts.writeln('  $x');
    for (final m in banned.allMatches(x)) {
      print('旧说法「${m.group(0)}」 ${c.name}：$x');
    }
  }
  for (final e in errors.toSet()) {
    print('报错 ${c.name}：$e');
  }
  errors.clear();
  if (land) {
    setPhone(t, c.tab == null && c.page == null ? userPhone.landscape : userLand);
    await settle(t);
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 60)));
    await t.pump();
    await shot(t, '$dir/${_file(c.name)}-横.png');
    for (final e in errors.toSet()) {
      print('报错 ${c.name}（横）：$e');
    }
    errors.clear();
  }
  await done(t, r);
}

/// 量版面：一次打开里换各种屏幕、字号。返回毛病（同一个毛病归到一起，后面写在哪几种屏幕上）
Future<Map<String, List<String>>> measure(WidgetTester t, Case c, {bool full = false}) async {
  final found = <String, List<String>>{};
  void note(String what, String cfg) => (found[what] ??= []).add(cfg);
  final r = await openCase(t, c, userPhone, 1);
  if (actError == null && modalOf(c)?.evaluate().isEmpty == true) actError = '弹窗没打开';
  if (actError != null) note('打不开：$actError', '');
  for (final (p, ts) in actError != null ? const <(Phone, double)>[] : screens(full: full)) {
    final cfg = '${p.name}${ts == 1 ? '' : '·字$ts'}';
    setPhone(t, p);
    t.platformDispatcher.textScaleFactorTestValue = ts;
    for (var i = 0; i < 3; i++) {
      await t.pump(const Duration(milliseconds: 250));
    }
    List<String> seen;
    try {
      // 电源菜单转屏会自己收起来：换一种屏幕就再点开
      if (c.modal == 'menu' && modalOf(c)!.evaluate().isEmpty) {
        await c.act!(t, r);
        await clearBars(t);
      }
      seen = await sweep(t, c);
    } catch (e) {
      seen = ['量不了 ${e.toString().split('\n').first}'];
    }
    for (final x in seen) {
      note(x.replaceAll(_nums, '#'), '$cfg ${_nums.allMatches(x).map((m) => m.group(0)).join(' ')}');
    }
    for (final e in errors.toSet()) {
      note('报错 ${e.replaceAll(RegExp(r'[\d.]+ pixels'), 'N pixels')}', cfg);
    }
    errors.clear();
  }
  await done(t, r);
  return found;
}

final _nums = RegExp(
  r'-?\d+(\.\d+)?x\d+(\.\d+)?|-?\d+\.\.-?\d+/\d+|宽 \d+|要高 \d+ 只有 \d+|底 \d+ 界 \d+|@-?\d+,-?\d+|约 \d+/',
);
