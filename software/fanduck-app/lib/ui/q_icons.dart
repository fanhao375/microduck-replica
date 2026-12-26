import 'package:flutter_svg/flutter_svg.dart';
import 'package:material_ui/material_ui.dart';

/// 原型（ui-preview/qiqimeng手机版UI原型-可点-换肤版.html）里的图标，SVG 原样照抄，颜色用 {c} 代入。
class QSvg {
  /// 首页顶栏：电池（LayoutHome header）
  static const battery =
      '<svg width="20" height="11" viewBox="0 0 22 12" xmlns="http://www.w3.org/2000/svg"><rect x="0.5" y="0.5" width="18" height="11" rx="3" fill="none" stroke="{c}"/><rect x="2" y="2" width="{w}" height="8" rx="1.5" fill="{c}"/><rect x="19.5" y="4" width="2" height="4" rx="1" fill="{c}"/></svg>';

  /// 画面框右上：关掉画面
  static const camOff =
      '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3l18 18M10.6 6H15l2 2h2a2 2 0 0 1 2 2v7M17 19H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2"/></svg>';

  /// 打开画面（横屏页「画面」键的相机）
  static const camera =
      '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8a2 2 0 0 1 2-2h2l2-2h6l2 2h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><circle cx="12" cy="12.5" r="3.5"/></svg>';

  /// 画面框右上：横屏全屏
  static const fullscreen =
      '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2.2" stroke-linecap="round"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>';

  /// 横屏页：其他页面（App 自己加的，原型没有；画法照上面几个的线宽）
  static const menu =
      '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2.2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h16"/></svg>';

  /// 横屏页左上：回到竖屏（收起）
  static const exitFull =
      '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2.2" stroke-linecap="round"><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/></svg>';
}

String _hex(Color c) => '#${(c.toARGB32() & 0xFFFFFF).toRadixString(16).padLeft(6, '0')}';

/// 画一个原型图标。battery 时 fill 是电量 0..1（原型画满是 13 宽）
class QIcon extends StatelessWidget {
  final String svg;
  final Color color;
  final double? width, height;
  final double? fill;
  const QIcon(this.svg, {super.key, required this.color, this.width, this.height, this.fill});

  @override
  Widget build(BuildContext context) {
    var s = svg.replaceAll('{c}', _hex(color));
    if (s.contains('{w}')) s = s.replaceAll('{w}', ((fill ?? 1).clamp(0.0, 1.0) * 13).toStringAsFixed(1));
    return SvgPicture.string(s, width: width, height: height);
  }
}
