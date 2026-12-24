import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'ducks.dart';
import 'home_power.dart';
import 'theme.dart';

/// 全局的 Robot：任何页面 `robotOf(context)` 拿到，状态变了自动重画。
class RobotScope extends InheritedNotifier<Robot> {
  const RobotScope({super.key, required Robot robot, required super.child})
    : super(notifier: robot);
  static Robot of(BuildContext c) =>
      c.dependOnInheritedWidgetOfExactType<RobotScope>()!.notifier!;
  static Robot read(BuildContext c) =>
      c.getInheritedWidgetOfExactType<RobotScope>()!.notifier!;
}

Robot robotOf(BuildContext c) => RobotScope.of(c);

/// WiFi 名写在界面上：长的在 - 和 _ 后面换行，不从半个词中间断开
String wifiName(String ssid) => ssid.replaceAllMapped(RegExp('[-_]'), (m) => '${m[0]}\u200b');

class QCard extends StatelessWidget {
  final Widget child;
  final EdgeInsets padding;
  final Color? color;
  final VoidCallback? onTap;
  const QCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.color,
    this.onTap,
  });
  @override
  Widget build(BuildContext context) {
    final box = Container(
      padding: padding,
      decoration: BoxDecoration(
        color: color ?? Q.card,
        borderRadius: BorderRadius.circular(20),
        border: color == null ? Border.all(color: Q.line) : null,
      ),
      child: child,
    );
    if (onTap == null) return box;
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: onTap,
      child: box,
    );
  }
}

/// 整页的路由进出（弹出的卡片、对话框不算）。main.dart 把它挂在 MaterialApp 上；
/// 首页用它知道「有一整页盖在遥控页上了」（lib/ui/home.dart）。
final routeObserver = RouteObserver<PageRoute<dynamic>>();

/// 页面、卡片还在往里滑的时候点的不算：上一页的键连点两下，第二下会落在刚出来的键上，
/// 「先扶住它」还没看见就软下来了
VoidCallback? settled(BuildContext c, VoidCallback? f) => f == null
    ? null
    : () {
        if (ModalRoute.of(c)?.animation?.isCompleted ?? true) f();
      };

class QButton extends StatelessWidget {
  final String text;
  final VoidCallback? onTap;
  final bool busy;
  final Color bg, fg;
  final double height;
  final IconData? icon;
  final bool expand;

  /// 放不下时字整体缩小（不截成「模型…」），两边留白也小一点。首页那排姿态键用
  final bool shrink;

  /// 圆角和字号：不写就是胶囊形（高度的一半）、16 号字。横屏遥控的姿态键用 16 / 18（原型）
  final double? radius, fontSize;
  const QButton(
    this.text, {
    super.key,
    this.onTap,
    this.busy = false,
    this.bg = Q.accent,
    this.fg = Colors.white,
    this.height = 54,
    this.icon,
    this.expand = true,
    this.radius,
    this.fontSize,
    this.shrink = false,
  });
  const QButton.dark(
    this.text, {
    super.key,
    this.onTap,
    this.busy = false,
    this.height = 48,
    this.icon,
    this.expand = true,
  }) : bg = Q.solid,
       fg = Colors.white,
       radius = null,
       fontSize = null,
       shrink = false;
  const QButton.soft(
    this.text, {
    super.key,
    this.onTap,
    this.busy = false,
    this.height = 48,
    this.icon,
    this.expand = true,
    this.shrink = false,
  }) : bg = Q.field,
       fg = Q.ink,
       radius = null,
       fontSize = null;
  const QButton.light(
    this.text, {
    super.key,
    this.onTap,
    this.busy = false,
    this.height = 48,
    this.icon,
    this.expand = true,
    this.shrink = false,
  }) : bg = Q.card,
       fg = Q.ink,
       radius = null,
       fontSize = null;
  const QButton.danger(
    this.text, {
    super.key,
    this.onTap,
    this.busy = false,
    this.height = 48,
    this.icon,
    this.expand = true,
  }) : bg = Q.danger,
       fg = Colors.white,
       radius = null,
       fontSize = null,
       shrink = false;

  @override
  Widget build(BuildContext context) {
    final disabled = onTap == null || busy;
    final corner = BorderRadius.circular(radius ?? height / 2);
    final child = busy
        ? SizedBox(
            width: 22,
            height: 22,
            child: CircularProgressIndicator(strokeWidth: 2.4, color: fg),
          )
        : Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (icon != null) ...[
                Icon(icon, size: 19, color: fg),
                const SizedBox(width: 6),
              ],
              Flexible(
                child: shrink
                    ? FittedBox(
                        fit: BoxFit.scaleDown,
                        child: Text(
                          text,
                          maxLines: 1,
                          style: TextStyle(
                            color: fg,
                            fontSize: fontSize ?? 16,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      )
                    : Text(
                        text,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          color: fg,
                          fontSize: fontSize ?? 16,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
              ),
            ],
          );
    return Opacity(
      opacity: disabled && !busy ? 0.45 : 1,
      child: Material(
        color: bg,
        borderRadius: corner,
        child: InkWell(
          borderRadius: corner,
          onTap: disabled ? null : onTap,
          child: Container(
            height: height,
            width: expand ? double.infinity : null,
            padding: EdgeInsets.symmetric(horizontal: shrink ? 8 : 18),
            alignment: Alignment.center,
            decoration: bg == Q.card
                ? BoxDecoration(
                    borderRadius: corner,
                    border: Border.all(color: Q.line),
                  )
                : null,
            child: child,
          ),
        ),
      ),
    );
  }
}

/// 一段说明（白底）或提醒（黄底）。[top]：离上面多远，页面里第一样时用 0
Widget noteCard(String t, {bool warn = false, double top = 10}) => Padding(
  padding: EdgeInsets.only(top: top),
  child: QCard(
    color: warn ? Q.warnSoft : null,
    child: Text(t, style: TextStyle(color: warn ? Q.warnInk : Q.ink, height: 1.5)),
  ),
);

/// 卡片下面的一行灰色小字。
Widget footNote(String t, {Color? color}) => Padding(
  padding: const EdgeInsets.fromLTRB(4, 8, 4, 0),
  child: Text(t, style: tSmall.copyWith(height: 1.5, color: color ?? Q.ink2)),
);

/// 能点的小字，全 App 一个样子
const tLink = TextStyle(color: Q.accentInk, fontWeight: FontWeight.w700, fontSize: 14);

class LinkText extends StatelessWidget {
  final String text;
  final VoidCallback onTap;
  const LinkText(this.text, {super.key, required this.onTap});
  @override
  Widget build(BuildContext context) => GestureDetector(
    onTap: onTap,
    child: Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      // 两个字的也够宽，好点
      child: ConstrainedBox(constraints: const BoxConstraints(minWidth: 44), child: Text(text, style: tLink)),
    ),
  );
}

/// 红色「卸力」。只放在会让它动的页面上；点了先问一句，站着的时候会直接倒。
class RelaxButton extends StatelessWidget {
  final double height;

  /// 不问，点了马上软：人正双手扶着它，等不了那一问（调零位正在写，抱着它校准 IMU）
  final bool now;
  const RelaxButton({super.key, this.height = 44, this.now = false});
  @override
  Widget build(BuildContext context) {
    final doing = robotOf(context).busy.contains('卸力'); // 真软下来要一两秒：转着圈，不用再点
    return Semantics(
      button: true,
      label: doing ? '正在卸力' : '卸力',
      child: Material(
        color: Q.danger,
        borderRadius: BorderRadius.circular(height / 2),
        child: InkWell(
          borderRadius: BorderRadius.circular(height / 2),
          onTap: doing ? null : () => now ? RobotScope.read(context).relax() : askRelax(context),
          child: Container(
            height: height,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            alignment: Alignment.center,
            child: Stack(
              alignment: Alignment.center,
              children: [
                // 照原型：15px、600。转圈时字还占着位置，键不会忽大忽小
                Visibility(
                  visible: !doing,
                  maintainSize: true,
                  maintainAnimation: true,
                  maintainState: true,
                  child: const Text('卸力', style: TextStyle(color: Colors.white, fontSize: 15, fontWeight: FontWeight.w600)),
                ),
                if (doing) const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2.4, color: Colors.white)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class Pill extends StatelessWidget {
  final IconData? icon;
  final String text;
  final Color? fg, bg;
  const Pill(this.text, {super.key, this.icon, this.fg, this.bg});
  @override
  Widget build(BuildContext context) => Container(
    height: 34,
    padding: const EdgeInsets.symmetric(horizontal: 10),
    decoration: BoxDecoration(
      color: bg ?? Q.card,
      borderRadius: BorderRadius.circular(17),
      border: Border.all(color: Q.line),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (icon != null) ...[
          Icon(icon, size: 16, color: fg ?? Q.ink),
          const SizedBox(width: 4),
        ],
        Text(
          text,
          style: TextStyle(
            fontSize: 13.5,
            fontWeight: FontWeight.w700,
            color: fg ?? Q.ink,
          ),
        ),
      ],
    ),
  );
}

class SectionTitle extends StatelessWidget {
  final String text;
  final Widget? trailing;
  const SectionTitle(this.text, {super.key, this.trailing});
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(4, 18, 4, 8),
    child: Row(
      children: [
        Expanded(child: Text(text, style: tSection)),
        if (trailing != null) trailing!,
      ],
    ),
  );
}

/// 列表行：图标 + 标题 + 小字 + ›
class QRow extends StatelessWidget {
  final IconData? icon;
  final String title;
  final String? sub;
  final Widget? trailing;
  final VoidCallback? onTap;
  final Color? subColor;
  const QRow({
    super.key,
    this.icon,
    required this.title,
    this.sub,
    this.trailing,
    this.onTap,
    this.subColor,
  });
  @override
  Widget build(BuildContext context) => InkWell(
    onTap: onTap,
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
      child: Row(
        children: [
          if (icon != null) ...[
            Icon(icon, color: Q.accent, size: 22),
            const SizedBox(width: 14),
          ],
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: tItem),
                if (sub != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(
                      sub!,
                      style: tSmall.copyWith(color: subColor ?? Q.ink2),
                    ),
                  ),
              ],
            ),
          ),
          if (trailing != null) trailing!,
          if (onTap != null && trailing == null)
            const Icon(Icons.chevron_right, color: Q.ink3),
        ],
      ),
    ),
  );
}

/// 一组行装在一张卡片里，中间有分隔线。
class QGroup extends StatelessWidget {
  final List<Widget> children;
  const QGroup(this.children, {super.key});
  @override
  Widget build(BuildContext context) {
    final items = <Widget>[];
    for (var i = 0; i < children.length; i++) {
      if (i > 0)
        items.add(
          const Divider(
            height: 1,
            thickness: 1,
            color: Q.line,
            indent: 16,
            endIndent: 16,
          ),
        );
      items.add(children[i]);
    }
    return Container(
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: Q.card,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: Q.line),
      ),
      child: Material(
        color: Colors.transparent,
        child: Column(children: items),
      ),
    );
  }
}

/// 「标定」页右边那一块。子页面放在里面时只画内容：返回键、标题、底色都由标定页管
class PaneScope extends InheritedWidget {
  const PaneScope({super.key, required super.child});
  static bool of(BuildContext c) => c.getInheritedWidgetOfExactType<PaneScope>() != null;
  @override
  bool updateShouldNotify(PaneScope old) => false;
}

/// 子页面的外框：返回、标题，会让它动的页面再加红色「卸力」。
class SubPage extends StatelessWidget {
  final String title;
  final String? lead;
  final List<Widget> children;

  /// 这一页会让它动：右上角放「卸力」
  final bool relax;

  /// 这一页说的是现在这只：记着两只以上时，最上面那一行写着是哪一只
  final bool who;
  const SubPage({
    super.key,
    required this.title,
    this.lead,
    required this.children,
    this.relax = false,
    this.who = true,
  });
  @override
  Widget build(BuildContext context) {
    if (PaneScope.of(context)) {
      return ListView(
        // 底栏浮在内容上面，它的高度在 bottom padding 里
        padding: EdgeInsets.only(bottom: MediaQuery.paddingOf(context).bottom + 20),
        children: [
          if (lead != null) Padding(padding: const EdgeInsets.fromLTRB(4, 2, 4, 10), child: Text(lead!, style: tBody)),
          ...children,
        ],
      );
    }
    // 横屏矮：标题和「返回」写在一行，最该点的键才在第一屏
    final land = MediaQuery.orientationOf(context) == Orientation.landscape;
    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(gradient: Q.pageGradient),
        child: SafeArea(
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
            children: [
              Row(
                children: [
                  const BackPill(),
                  const SizedBox(width: 14),
                  Expanded(
                    child: land ? Text(title, style: tTitle) : const SizedBox.shrink(),
                  ),
                  // 只写着，不能点：录到一半、更新到一半，点走了就乱了
                  if (who && title.isNotEmpty && robotOf(context).known.length > 1)
                    Padding(
                      padding: EdgeInsets.only(right: relax ? 8 : 0),
                      child: const IgnorePointer(child: DuckTag()),
                    ),
                  if (relax) const RelaxButton(),
                ],
              ),
              if (!land) ...[
                const SizedBox(height: 18),
                if (title.isNotEmpty) Text(title, style: tTitle),
              ],
              if (lead != null)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(lead!, style: tBody),
                ),
              const SizedBox(height: 10),
              ...children,
            ],
          ),
        ),
      ),
    );
  }
}

/// 左上角的返回键
class BackPill extends StatelessWidget {
  const BackPill({super.key});
  @override
  Widget build(BuildContext context) => GestureDetector(
    onTap: () => Navigator.of(context).maybePop(),
    child: Container(
      height: 40,
      padding: const EdgeInsets.only(left: 8, right: 14),
      decoration: BoxDecoration(
        color: Q.card,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: Q.line),
      ),
      child: const Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.chevron_left, size: 22),
          Text('返回', style: TextStyle(fontWeight: FontWeight.w600)),
        ],
      ),
    ),
  );
}

class RobotPic extends StatelessWidget {
  final double size;
  final String img;
  const RobotPic({super.key, this.size = 150, this.img = 'walk'});
  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: const BoxDecoration(
      shape: BoxShape.circle,
      color: Q.accentSoft,
    ),
    padding: EdgeInsets.all(size * 0.08),
    child: Image.asset('assets/img/$img.webp', fit: BoxFit.contain),
  );
}

/// 摇杆：x 向右、y 向下，-1..1。
class Joystick extends StatefulWidget {
  /// 现在画着几个摇杆（遥控页开着时是 2）。弹提示条时要躲开它们：lib/main.dart
  static int shown = 0;

  final double size;
  final Color knob;
  final String? label;
  final void Function(double x, double y) onChanged;
  final bool vertical, horizontal;
  const Joystick({
    super.key,
    this.size = 150,
    this.knob = Q.stickLeft,
    this.label,
    required this.onChanged,
    this.vertical = true,
    this.horizontal = true,
  });
  @override
  State<Joystick> createState() => _JoystickState();
}

class _JoystickState extends State<Joystick> {
  Offset _p = Offset.zero;

  /// 按下那一刻摇杆多大。推着的时候冒出提醒条，摇杆会变小；手指没动，发出去的就不能变，不然它会突然拐弯
  double? _held;
  void _move(Offset local) {
    final size = _held ??= widget.size;
    var d = local - Offset(size / 2, size / 2);
    final max = size / 2 - size * 0.2;
    if (!widget.horizontal) d = Offset(0, d.dy);
    if (!widget.vertical) d = Offset(d.dx, 0);
    if (d.distance > max) d = d / d.distance * max;
    setState(() => _p = d * (widget.size / size)); // 圆点按现在的大小画
    widget.onChanged(d.dx / max, d.dy / max);
  }

  void _end() {
    _held = null;
    setState(() => _p = Offset.zero);
    widget.onChanged(0, 0);
  }

  @override
  void initState() {
    super.initState();
    Joystick.shown++;
  }

  /// 按着摇杆时页面被换掉（比如转了屏）：手势不会再报松手，这里自己归零，不然 microduck 会一直走
  @override
  void dispose() {
    Joystick.shown--;
    if (_p != Offset.zero) widget.onChanged(0, 0);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.size;
    final k = s * 0.42;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        GestureDetector(
          onPanStart: (d) => _move(d.localPosition),
          onPanUpdate: (d) => _move(d.localPosition),
          onPanEnd: (_) => _end(),
          onPanCancel: _end,
          child: Container(
            width: s,
            height: s,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: Q.stickPad,
            ),
            child: Stack(
              alignment: Alignment.center,
              children: [
                // 原型摇杆上的十字线
                Container(width: s * 0.76, height: 1, color: Q.stickCross.withValues(alpha: 0.65)),
                Container(width: 1, height: s * 0.76, color: Q.stickCross.withValues(alpha: 0.65)),
                if (widget.vertical)
                  const Positioned(
                    top: 8,
                    child: Icon(Icons.arrow_drop_up, color: Q.ink3),
                  ),
                if (widget.vertical)
                  const Positioned(
                    bottom: 8,
                    child: Icon(Icons.arrow_drop_down, color: Q.ink3),
                  ),
                if (widget.horizontal)
                  const Positioned(
                    left: 8,
                    child: Icon(Icons.arrow_left, color: Q.ink3),
                  ),
                if (widget.horizontal)
                  const Positioned(
                    right: 8,
                    child: Icon(Icons.arrow_right, color: Q.ink3),
                  ),
                Transform.translate(
                  offset: _p,
                  child: Container(
                    width: k,
                    height: k,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: widget.knob,
                      boxShadow: [
                        BoxShadow(
                          color: widget.knob.withValues(alpha: 0.3),
                          blurRadius: 12,
                          offset: const Offset(0, 4),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
        if (widget.label != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(
              widget.label!,
              style: const TextStyle(
                fontSize: 13,
                color: Q.ink2,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
      ],
    );
  }
}

/// 要打字的弹框。键盘出来后剩的高不够（横屏、很矮的手机）：标题和说明先收起来，只留输入框和按钮，不然看不到自己打的字
class TypeDialog extends StatefulWidget {
  final String title;

  /// 输入框上面的说明（可以没有）
  final List<Widget> lead;
  final Widget field;

  /// 标题收起来时用的输入框：标题里要紧的话写进它的提示里
  final Widget? fieldTight;
  final List<Widget> actions;
  const TypeDialog({
    super.key,
    required this.title,
    this.lead = const [],
    required this.field,
    this.fieldTight,
    required this.actions,
  });
  @override
  State<TypeDialog> createState() => _TypeDialogState();
}

class _TypeDialogState extends State<TypeDialog> {
  /// 标题收起来时输入框在弹框里换了位置：靠它保住焦点，不然键盘刚出来就又缩回去
  final _field = GlobalKey();

  @override
  Widget build(BuildContext context) {
    final mq = MediaQuery.of(context);
    final tight = mq.size.height - mq.viewInsets.bottom < 380 * mq.textScaler.scale(1);
    return AlertDialog(
      scrollable: true,
      insetPadding: EdgeInsets.symmetric(horizontal: 40, vertical: tight ? 8 : 24),
      title: tight ? null : Text(widget.title),
      contentPadding: tight ? const EdgeInsets.fromLTRB(24, 16, 24, 8) : null,
      actionsPadding: tight ? const EdgeInsets.fromLTRB(24, 0, 24, 8) : null,
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [if (!tight) ...widget.lead, KeyedSubtree(key: _field, child: tight ? widget.fieldTight ?? widget.field : widget.field)],
      ),
      actions: widget.actions.reversed.toList(), // 和别的卡片一样：做的在左，取消在右
    );
  }
}

/// 点了先问一次。和 [askSheet] 是同一张卡，[body] 里一行一句
Future<bool> confirmSheet(
  BuildContext context, {
  required String title,
  required String body,
  required String ok,
  bool danger = false,
  String cancel = '取消',
}) => askSheet(
  context,
  title: title,
  lines: body.split('\n'),
  ok: ok,
  okColor: danger ? Q.danger : Q.solid,
  cancel: cancel,
);

/// 电量图标
IconData batteryIcon(double? pct) {
  if (pct == null) return Icons.battery_unknown_outlined;
  if (pct > 85) return Icons.battery_full;
  if (pct > 60) return Icons.battery_5_bar;
  if (pct > 40) return Icons.battery_4_bar;
  if (pct > 20) return Icons.battery_2_bar;
  return Icons.battery_alert;
}

double clamp01(double v) => math.max(0, math.min(1, v));

/// 有改了还没保存的（[dirty]）就要返回：先问一句，不改了就 [drop] 掉再走
class UnsavedGuard extends StatelessWidget {
  final bool dirty;
  final VoidCallback drop;
  final Widget child;
  const UnsavedGuard({super.key, required this.dirty, required this.drop, required this.child});
  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !dirty,
    onPopInvokedWithResult: (gone, _) async {
      if (gone) return;
      final nav = Navigator.of(context);
      final leave = await confirmSheet(context, title: '改的还没保存', body: '现在返回，就按原来的来', ok: '不改了，返回', cancel: '接着改');
      if (!leave || !context.mounted) return;
      drop();
      WidgetsBinding.instance.addPostFrameCallback((_) => nav.maybePop());
    },
    child: child,
  );
}
