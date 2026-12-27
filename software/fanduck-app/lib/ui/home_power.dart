import 'dart:async';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'q_icons.dart';
import 'theme.dart';
import 'widgets.dart';

// 遥控页右上角的电源键，竖屏横屏一样（原型 LayoutHome / WarmLandscape 12-11 版）：
// 点一下展开「卸力 / 关机」，两项都先弹确认卡片，点了卡片上的按钮才发。

/// 电源图标（原型 header 里的那个）
const _svgPower =
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.5v8"/><path d="M6.6 6.8a7.5 7.5 0 1 0 10.8 0"/></svg>';

/// 卸力图标（两道波浪）
const _svgRelax =
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9c2.7-2.2 5.3-2.2 8 0s5.3 2.2 8 0"/><path d="M4 15.5c2.7-2.2 5.3-2.2 8 0s5.3 2.2 8 0"/></svg>';

Widget _relaxBadge(double size) => Container(
  width: size,
  height: size,
  decoration: const BoxDecoration(color: Q.danger, shape: BoxShape.circle),
  alignment: Alignment.center,
  child: QIcon(_svgRelax, color: Colors.white, width: size * 0.5, height: size * 0.5),
);

Widget _powerBadge(double size) => Container(
  width: size,
  height: size,
  decoration: const BoxDecoration(color: Q.field, shape: BoxShape.circle),
  alignment: Alignment.center,
  child: QIcon(_svgPower, color: Q.dangerInk, width: size * 0.5, height: size * 0.5),
);

bool _isLandscape(BuildContext c) {
  final s = MediaQuery.sizeOf(c);
  return s.width > s.height;
}

/// 点了先问一次的卡片，照原型：竖屏从底部出来，横屏在正中（宽 400）。
/// 左边是要做的事（[ok]），右边「取消」；点卡片外面也是取消。点了 [ok] 返回 true。
Future<bool> askSheet(
  BuildContext context, {
  Widget? icon,
  required String title,
  required List<String> lines,
  required String ok,
  Color okColor = Q.danger,
  String cancel = '取消',
}) async =>
    await askSheet3(context, icon: icon, title: title, lines: lines, ok: ok, okColor: okColor, no: cancel, cancel: false) ?? false;

/// 同一张卡片，两个键各是一种做法：左边返回 true，右边返回 false，点卡片外面是都不做（null）。
/// 刚跳出来的 [hold] 里点的不算：多半是冲着原来在那儿的键去的（比如零位页的「卸力」）
Future<bool?> askSheet3(
  BuildContext context, {
  Widget? icon,
  required String title,
  required List<String> lines,
  required String ok,
  Color okColor = Q.danger,
  required String no,
  bool cancel = true,
  Duration hold = const Duration(milliseconds: 450),
}) async {
  var ready = false;
  final wait = Timer(hold, () => ready = true);
  VoidCallback pick(BuildContext c, bool? v) => () {
    if (ready) Navigator.pop(c, v);
  };
  Widget body(BuildContext c) => Column(
    mainAxisSize: MainAxisSize.min,
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Row(
        children: [
          if (icon != null) ...[icon, const SizedBox(width: 12)],
          Expanded(
            child: Text(
              title,
              style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: Q.ink, height: 1.3),
            ),
          ),
        ],
      ),
      const SizedBox(height: 10),
      for (final l in lines)
        Text(l, style: const TextStyle(fontSize: 14, color: Q.inkm, height: 1.6)),
      const SizedBox(height: 16),
      Row(
        children: [
          Expanded(
            child: QButton(ok, bg: okColor, height: 52, onTap: pick(c, true)),
          ),
          const SizedBox(width: 8),
          QButton.soft(no, height: 52, expand: false, onTap: pick(c, false)),
        ],
      ),
      if (cancel) ...[const SizedBox(height: 8), QButton.soft('取消', height: 52, onTap: pick(c, null))],
    ],
  );
  final barrier = Q.ink.withValues(alpha: 0.45);
  bool? r;
  if (_isLandscape(context)) {
    r = await showDialog<bool>(
      context: context,
      barrierColor: barrier,
      builder: (c) => Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(12),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 400),
            child: Material(
              color: Q.card,
              borderRadius: BorderRadius.circular(24),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 18),
                child: body(c),
              ),
            ),
          ),
        ),
      ),
    );
  } else {
    r = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      barrierColor: barrier,
      builder: (c) => Container(
        width: double.infinity,
        padding: const EdgeInsets.fromLTRB(20, 10, 20, 28),
        decoration: const BoxDecoration(
          color: Q.card,
          borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        ),
        child: SafeArea(
          top: false,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 40,
                height: 5,
                margin: const EdgeInsets.only(bottom: 14),
                decoration: BoxDecoration(color: Q.field2, borderRadius: BorderRadius.circular(3)),
              ),
              body(c),
            ],
          ),
        ),
      ),
    );
  }
  wait.cancel();
  return r;
}

/// 「让 microduck-3F2A 卸力？」可以卸力返回 true。没连着就不用问：relax() 照实说「还没连上它」。
/// 语音页、文字对话里说「卸力」也是问这一张
Future<bool> okToRelax(BuildContext context) async {
  final r = RobotScope.read(context);
  if (!r.anyLink) return true;
  return askSheet(
    context,
    icon: _relaxBadge(48),
    title: '让 ${r.duckName} 卸力？',
    lines: ['先扶住它，或者放平在桌上。站着卸力会直接倒下。'],
    ok: '卸力',
  );
}

/// 确认后才发卸力。
Future<void> askRelax(BuildContext context) async {
  final r = RobotScope.read(context);
  if (await okToRelax(context)) await r.relax(); // 「已卸力」和没卸成的原因都由它提示
}

/// 卸力现在发不出去的原因（蓝牙不收卸力，要走 WiFi）；能发是 null
String? _relaxBlocked(Robot r) {
  // 自己关了画面：relax() 会先把画面接回来再发
  if (r.controlOpen || r.studioReady || r.needsPicture) return null;
  return switch (r.link) {
    DuckLink.bleOnly => '手机和它连同一个 WiFi 才行',
    DuckLink.login => '要先登录',
    _ => '还没连上它',
  };
}

/// 「关掉 microduck-3F2A？」确认后才发关机。现在关不了时不弹卡片，直接说原因。
Future<void> askShutdown(BuildContext context) async {
  final r = RobotScope.read(context);
  if (r.poweringOff) return;
  if (r.shutdownRoute == null) {
    r.toast(r.shutdownBlockedWhy ?? '现在关不了', bad: true);
    return;
  }
  final ok = await askSheet(
    context,
    icon: _powerBadge(48),
    title: '关掉 ${r.duckName}？',
    lines: ['先扶住它，或者放平在桌上，关机时它会软下来。', '等 20 秒、灯灭了再断电。'],
    ok: '关机',
  );
  if (!ok) return;
  await r.shutdown(); // 「关机了，等 20 秒…」和没关成的原因都由它提示
}

/// 右上角的电源键：44 的红色圆键，点一下在下面展开「卸力 / 关机」。
class PowerButton extends StatefulWidget {
  const PowerButton({super.key});
  @override
  State<PowerButton> createState() => _PowerButtonState();
}

class _PowerButtonState extends State<PowerButton> {
  bool _open = false;

  Future<void> _toggle() async {
    if (_open) return;
    final nav = Navigator.of(context, rootNavigator: true);
    final box = context.findRenderObject() as RenderBox?;
    final over = nav.overlay?.context.findRenderObject() as RenderBox?;
    if (box == null || over == null || !box.hasSize) return;
    final anchor = box.localToGlobal(Offset.zero, ancestor: over) & box.size;
    setState(() => _open = true);
    final pick = await nav.push<String>(_PowerMenuRoute(anchor));
    if (!mounted) return; // 菜单开着时转了屏：这个键已经换成另一页的了，菜单也自己收了
    setState(() => _open = false);
    if (pick == 'relax') await askRelax(context);
    if (pick == 'off' && mounted) await askShutdown(context);
  }

  @override
  Widget build(BuildContext context) => Semantics(
    button: true,
    label: '电源：卸力或关机',
    child: GestureDetector(
      onTap: _toggle,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 150),
        width: 44,
        height: 44,
        decoration: BoxDecoration(
          color: Q.danger,
          shape: BoxShape.circle,
          boxShadow: [
            BoxShadow(
              color: Q.ink.withValues(alpha: _open ? 0.14 : 0),
              spreadRadius: _open ? 4 : 0,
            ),
          ],
        ),
        alignment: Alignment.center,
        child: const ExcludeSemantics(
          child: QIcon(_svgPower, color: Colors.white, width: 21, height: 21),
        ),
      ),
    ),
  );
}

/// 电源菜单：透明的一层盖住整页（点外面收起），菜单贴在电源键下面、右边对齐。
class _PowerMenuRoute extends PopupRoute<String> {
  final Rect anchor;
  _PowerMenuRoute(this.anchor);

  @override
  Color? get barrierColor => null;
  @override
  bool get barrierDismissible => true;
  @override
  String? get barrierLabel => '收起电源菜单';
  @override
  Duration get transitionDuration => const Duration(milliseconds: 120);

  @override
  Widget buildPage(BuildContext context, Animation<double> a, Animation<double> b) =>
      FadeTransition(
        opacity: a,
        child: CustomSingleChildLayout(
          delegate: _MenuPlace(anchor),
          child: const _PowerMenu(),
        ),
      );
}

class _MenuPlace extends SingleChildLayoutDelegate {
  final Rect anchor;
  _MenuPlace(this.anchor);

  @override
  BoxConstraints getConstraintsForChild(BoxConstraints c) =>
      BoxConstraints(maxWidth: c.maxWidth - 16, maxHeight: c.maxHeight - 16);

  @override
  Offset getPositionForChild(Size size, Size child) {
    // 原型：right:0、top:54（键高 44 + 10）
    final x = (anchor.right - child.width).clamp(8.0, math.max(8.0, size.width - child.width - 8));
    final y = (anchor.top + 54).clamp(8.0, math.max(8.0, size.height - child.height - 8));
    return Offset(x.toDouble(), y.toDouble());
  }

  @override
  bool shouldRelayout(_MenuPlace old) => old.anchor != anchor;
}

class _PowerMenu extends StatefulWidget {
  const _PowerMenu();
  @override
  State<_PowerMenu> createState() => _PowerMenuState();
}

class _PowerMenuState extends State<_PowerMenu> {
  Size? _screen;

  @override
  void initState() {
    super.initState();
    // 它的 Studio 有没有关机接口还没探到：现在探一次（只读，不登录的 GET），探完重画
    final r = RobotScope.read(context);
    if (r.studioReady && r.studio.hasMaintenance == null) {
      r.studio.has('/api/maintenance').then((_) {
        if (mounted) setState(() {});
      });
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // 菜单开着时转屏：位置不对了，先收起
    final s = MediaQuery.sizeOf(context);
    final route = ModalRoute.of(context);
    if (_screen != null && _screen != s) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && route != null && route.isCurrent) Navigator.of(context).pop();
      });
    }
    _screen = s;
  }

  Widget _row({
    required Widget badge,
    required String title,
    required String? sub,
    required VoidCallback? onTap,
  }) => Semantics(
    button: true,
    enabled: onTap != null,
    child: InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.all(10),
        child: Row(
          children: [
            Opacity(opacity: onTap == null ? 0.45 : 1, child: badge),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w600,
                      color: onTap == null ? Q.ink3 : Q.ink,
                    ),
                  ),
                  // 不能点的时候这一行写原因，不变淡，要看得清
                  if (sub != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 2),
                      child: Text(sub, style: const TextStyle(fontSize: 12, color: Q.ink2, height: 1.35)),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final canOff = r.shutdownRoute != null && !r.poweringOff;
    final noRelax = _relaxBlocked(r);
    // 卸力也发不出去时，原因是同一个，上面已经写了
    final offSub = r.poweringOff
        ? '正在关机…'
        : noRelax != null
        ? null
        : (r.shutdownBlockedWhy ?? '先扶住它');
    return SizedBox(
      width: 248,
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          Container(
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(20),
              boxShadow: [
                BoxShadow(
                  color: Q.ink.withValues(alpha: 0.24),
                  blurRadius: 36,
                  offset: const Offset(0, 14),
                ),
              ],
            ),
            child: Material(
              color: Q.card,
              borderRadius: BorderRadius.circular(20),
              clipBehavior: Clip.antiAlias,
              child: Padding(
                padding: const EdgeInsets.all(6),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    _row(
                      badge: _relaxBadge(38),
                      title: '卸力',
                      sub: r.busy.contains('卸力') ? '正在卸力，先扶住它' : noRelax ?? '会软下来，先扶住它',
                      onTap: noRelax == null && !r.busy.contains('卸力') ? () => Navigator.of(context).pop('relax') : null,
                    ),
                    Container(
                      height: 1,
                      margin: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
                      color: Q.line,
                    ),
                    _row(
                      badge: _powerBadge(38),
                      title: '关机',
                      sub: offSub,
                      onTap: canOff ? () => Navigator.of(context).pop('off') : null,
                    ),
                  ],
                ),
              ),
            ),
          ),
          // 小尖角，对着电源键正中（键宽 44：右 15 + 半个 14 = 22）
          Positioned(
            right: 15,
            top: -6,
            child: Transform.rotate(
              angle: math.pi / 4,
              child: Container(
                width: 14,
                height: 14,
                decoration: BoxDecoration(color: Q.card, borderRadius: BorderRadius.circular(3)),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
