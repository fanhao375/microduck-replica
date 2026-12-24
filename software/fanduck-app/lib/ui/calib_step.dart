import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'theme.dart';
import 'widgets.dart';

// 调零位、校准 IMU、保存这三页共用的样子。

/// 内容自己滑，要点的键和红色「卸力」一直在原地（竖屏最下面，横屏右边）：两只手扶着它的时候，不用再去找
class StepPage extends StatelessWidget {
  final String title;
  final List<Widget> children;

  /// 主键。[onTap] 是 null 就点不动；[button] 是 null 就没有
  final String? button;
  final VoidCallback? onTap;
  final bool busy;

  /// 主键左边再放一个
  final String? other;
  final VoidCallback? onOther;

  /// 它硬着、会动的时候要有「卸力」
  final bool relax;

  /// 人正双手扶着：点「卸力」不再先问，马上软
  final bool relaxNow;
  const StepPage({
    super.key,
    required this.title,
    required this.children,
    this.button,
    this.onTap,
    this.busy = false,
    this.other,
    this.onOther,
    this.relax = true,
    this.relaxNow = false,
  });

  @override
  Widget build(BuildContext context) {
    final main = button == null ? null : QButton(button!, busy: busy, shrink: true, onTap: settled(context, onTap));
    final second = other == null ? null : QButton.soft(other!, height: 54, expand: false, onTap: settled(context, onOther));
    // 横屏矮：几个键竖着排在右边，图才放得下
    if (MediaQuery.orientationOf(context) == Orientation.landscape) {
      return DecoratedBox(
        decoration: const BoxDecoration(gradient: Q.pageGradient),
        child: Row(
          children: [
            Expanded(
              child: MediaQuery.removePadding(
                context: context,
                removeRight: true,
                child: SubPage(title: title, children: children),
              ),
            ),
            SafeArea(
              left: false,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(0, 8, 16, 12),
                child: SizedBox(
                  width: 136,
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.end,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (second != null) ...[second, const SizedBox(height: 10)],
                      ?main,
                      if (relax) ...[const SizedBox(height: 10), RelaxButton(height: 54, now: relaxNow)],
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      );
    }
    return Column(
      children: [
        Expanded(
          child: MediaQuery.removePadding(
            context: context,
            removeBottom: true,
            child: SubPage(title: title, children: children),
          ),
        ),
        Material(
          color: Q.bg,
          child: SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
              child: Row(
                children: [
                  if (second != null) ...[second, const SizedBox(width: 10)],
                  Expanded(child: main ?? const SizedBox(height: 54)),
                  if (relax) ...[const SizedBox(width: 10), RelaxButton(height: 54, now: relaxNow)],
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }
}

/// 图和字：竖屏图在上，横屏图在左
class PicAndText extends StatelessWidget {
  final Widget pic;
  final List<Widget> text;
  const PicAndText({super.key, required this.pic, required this.text});
  @override
  Widget build(BuildContext context) {
    final words = Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: text);
    if (MediaQuery.orientationOf(context) == Orientation.landscape) {
      return QCard(
        child: Row(
          children: [
            Expanded(flex: 4, child: Center(child: pic)),
            const SizedBox(width: 16),
            Expanded(flex: 5, child: words),
          ],
        ),
      );
    }
    return QCard(
      child: Column(children: [pic, const SizedBox(height: 14), words]),
    );
  }
}

/// 图片最高多高：矮的屏幕上让出地方给字和键
double picHeight(BuildContext context) {
  final s = MediaQuery.sizeOf(context);
  return (s.width > s.height ? s.height * 0.44 : s.height * 0.3).clamp(120.0, 260.0);
}

/// 一排小格，做好的打勾，正在做的深色
class StepDots extends StatelessWidget {
  final List<String> names;
  final bool Function(int i) ok;
  final int? now;
  final ValueChanged<int>? onPick;

  /// 能点的要 44 高；暂时点不动时也别变矮
  final double height;
  const StepDots({super.key, required this.names, required this.ok, this.now, this.onPick, this.height = 34});
  @override
  Widget build(BuildContext context) => Row(
    children: [
      for (var i = 0; i < names.length; i++) ...[
        if (i > 0) const SizedBox(width: 6),
        Expanded(
          child: Semantics(
            selected: i == now,
            label: '${names[i]}${ok(i) ? '，做好了' : ''}',
            button: onPick != null,
            excludeSemantics: true,
            child: Material(
              color: i == now ? Q.solid : (ok(i) ? Q.okSoft : Q.field),
              borderRadius: BorderRadius.circular(14),
              child: InkWell(
                borderRadius: BorderRadius.circular(14),
                onTap: onPick == null ? null : () => onPick!(i),
                child: Container(
                  constraints: BoxConstraints(minHeight: height),
                  alignment: Alignment.center,
                  padding: const EdgeInsets.symmetric(horizontal: 4),
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      ok(i) ? '${names[i]} ✓' : names[i],
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w600,
                        color: i == now ? Colors.white : (ok(i) ? Q.okInk : Q.inkm),
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ],
    ],
  );
}

/// 等着：一句话加转圈
Widget waitCard(String text) => QCard(
  child: Row(
    children: [
      const SizedBox.square(dimension: 26, child: CircularProgressIndicator(strokeWidth: 3, color: Q.accent)),
      const SizedBox(width: 14),
      Expanded(child: Text(text, style: tItem.copyWith(height: 1.4))),
    ],
  ),
);

/// 做好了：绿勾加一句
class DoneCard extends StatelessWidget {
  final String text;
  final String? more;
  const DoneCard(this.text, {super.key, this.more});
  @override
  Widget build(BuildContext context) => QCard(
    child: Column(
      children: [
        const SizedBox(height: 8),
        const Icon(Icons.check_circle, color: Q.ok, size: 64),
        const SizedBox(height: 10),
        Text(text, style: tH2, textAlign: TextAlign.center),
        if (more != null)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(more!, style: tBody, textAlign: TextAlign.center),
          ),
        const SizedBox(height: 8),
      ],
    ),
  );
}

/// 调舵机、校准 IMU 时断开了：它可能还硬着，手机这时卸不了力
Widget? cutCard(Robot r) => r.studioReady ? null : noteCard('断开了，正在连。先扶住它，急的话关电源。', warn: true, top: 0);
