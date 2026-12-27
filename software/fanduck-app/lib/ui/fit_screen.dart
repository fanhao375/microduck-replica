import 'dart:math' as math;
import 'dart:ui' show DisplayFeature;

import 'package:material_ui/material_ui.dart';

/// 整个界面按屏幕自适应：以宽 411 的手机为准，别的屏幕按短边等比例缩放，各种手机上看起来一样。
/// 横过来短边不变，字和按键不会忽大忽小。
///
/// 只在最外面套这一层，里面的页面、弹窗、键盘让位都按缩放前的尺寸（MediaQuery）排，不用各自算比例。
/// 上下限：太小的屏幕（分屏、小折叠屏外屏）字不再往小缩，页面自己按剩下的宽高排；平板上也不会放得过大。
class FitScreen extends StatelessWidget {
  static const designWidth = 411.0, minScale = 0.85, maxScale = 1.25;

  /// 放大以后长边至少还剩这么多。展开的折叠屏又宽又矮，只看短边会放到最大，字和按键大了，画面和摇杆反而没地方
  static const roomyLength = 820.0;

  final Widget child;
  const FitScreen({super.key, required this.child});

  static double scaleFor(Size screen) => math
      .min(screen.shortestSide / designWidth, math.max(1.0, screen.longestSide / roomyLength))
      .clamp(minScale, maxScale);

  @override
  Widget build(BuildContext context) {
    final mq = MediaQuery.of(context);
    if (mq.size.isEmpty) return child;
    final k = scaleFor(mq.size);
    final size = mq.size / k;
    final corners = mq.displayCornerRadii; // 屏幕圆角：返回手势时页面缩小，四角照它画
    return FittedBox(
      fit: BoxFit.fill,
      child: SizedBox.fromSize(
        size: size,
        child: MediaQuery(
          data: mq.copyWith(
            size: size,
            devicePixelRatio: mq.devicePixelRatio * k,
            padding: mq.padding / k,
            viewPadding: mq.viewPadding / k,
            viewInsets: mq.viewInsets / k,
            systemGestureInsets: mq.systemGestureInsets / k,
            displayFeatures: [
              for (final f in mq.displayFeatures)
                DisplayFeature(
                  bounds: Rect.fromLTRB(f.bounds.left / k, f.bounds.top / k, f.bounds.right / k, f.bounds.bottom / k),
                  type: f.type,
                  state: f.state,
                ),
            ],
          ).applyDisplayCornerRadii(corners == null ? null : corners / k),
          child: child,
        ),
      ),
    );
  }
}
