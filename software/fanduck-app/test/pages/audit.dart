// 自动量版面：截断、压扁、出屏、叠字、点不到、被切掉
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

Rect globalRect(RenderBox b) => MatrixUtils.transformRect(b.getTransformTo(null), Offset.zero & b.size);

/// 真的画得出来的那一块（一层层祖先的裁剪都算上）
Rect visibleRect(RenderBox b, Size screen) {
  var r = globalRect(b);
  RenderObject child = b;
  RenderObject? p = b.parent;
  while (p != null) {
    final c = p.describeApproximatePaintClip(child);
    if (c != null) {
      r = r.intersect(MatrixUtils.transformRect(p.getTransformTo(null), c));
      if (r.width <= 0 || r.height <= 0) return Rect.zero;
    }
    child = p;
    p = p.parent;
  }
  r = r.intersect(Offset.zero & screen);
  return r.width <= 0 || r.height <= 0 ? Rect.zero : r;
}

/// 外面有没有能滚的（返回方向）
Set<Axis> scrollAxes(RenderObject o) {
  final out = <Axis>{};
  RenderObject? p = o.parent;
  while (p != null) {
    if (p is RenderAbstractViewport) out.add((p as dynamic).axis as Axis);
    p = p.parent;
  }
  return out;
}

double scaleOf(RenderBox b) {
  final m = b.getTransformTo(null);
  return MatrixUtils.transformRect(m, const Rect.fromLTWH(0, 0, 100, 100)).width / 100;
}

bool _isIcon(String s) => s.runes.length == 1 && (s.runes.first >= 0xE000 && s.runes.first <= 0xF8FF || s.runes.first >= 0xF0000);

String _short(String s) {
  s = s.replaceAll('\n', '⏎');
  return s.length > 34 ? '${s.substring(0, 34)}…' : s;
}

class Para {
  final RenderParagraph p;
  final String text;
  final Rect full, vis;
  Para(this.p, this.text, this.full, this.vis);
}

List<Para> paragraphs(RenderObject root, Size screen) {
  final out = <Para>[];
  void visit(RenderObject o) {
    if (o is RenderParagraph && o.hasSize) {
      final s = o.text.toPlainText(includeSemanticsLabels: false);
      if (s.trim().isNotEmpty && !_isIcon(s)) {
        out.add(Para(o, s, globalRect(o), visibleRect(o, screen)));
      }
    }
    o.visitChildrenForSemantics(visit);
  }

  visit(root);
  return out;
}

/// 现在屏幕上能看到的毛病。[root]：只看这一块（弹窗）
List<String> audit(WidgetTester t, {Finder? within, double? navTop}) {
  final out = <String>{};
  final screen = t.view.physicalSize / t.view.devicePixelRatio;
  final RenderObject root = within == null ? t.binding.renderViews.first : within.evaluate().last.renderObject!;
  final ps = paragraphs(root, screen);
  for (final x in ps) {
    if (x.vis == Rect.zero) continue;
    if (navTop != null && x.vis.bottom > navTop) continue; // 从浮着的底栏下面滚过去的
    final p = x.p, name = _short(x.text);
    final axes = scrollAxes(p);
    final fs = (p.text.style?.fontSize ?? 14);
    final scale = scaleOf(p);
    final real = p.textScaler.scale(fs) * scale;
    if (p.didExceedMaxLines) {
      final n = p.getPositionForOffset(Offset(p.size.width - 1, p.size.height - 1)).offset;
      out.add('截断「$name」只剩约 $n/${x.text.length} 字');
    }
    final need = p.getMaxIntrinsicHeight(p.size.width);
    if (!p.didExceedMaxLines && need > p.size.height + 1.5) {
      out.add('压矮「$name」要高 ${need.toStringAsFixed(0)} 只有 ${p.size.height.toStringAsFixed(0)}');
    }
    final em = p.textScaler.scale(fs);
    final lines = (need / (em * 1.2)).floor();
    if (p.size.width < em * 3.3 && lines >= 3 && x.text.length >= 5) {
      out.add('挤成一条「$name」宽 ${(p.size.width * scale).toStringAsFixed(0)}');
    }
    if (real < 8.4) out.add('字太小「$name」${real.toStringAsFixed(1)}');
    if (!axes.contains(Axis.horizontal) && (x.full.left < -0.5 || x.full.right > screen.width + 0.5)) {
      out.add('左右出屏「$name」${x.full.left.toStringAsFixed(0)}..${x.full.right.toStringAsFixed(0)}/${screen.width.toStringAsFixed(0)}');
    }
    // 不在滚动区里、却没画全
    if (axes.isEmpty && (x.vis.height < x.full.height - 2 || x.vis.width < x.full.width - 2)) {
      out.add('切掉「$name」看到 ${x.vis.width.toStringAsFixed(0)}x${x.vis.height.toStringAsFixed(0)} 全 ${x.full.width.toStringAsFixed(0)}x${x.full.height.toStringAsFixed(0)}');
    }
  }
  for (var i = 0; i < ps.length; i++) {
    final a = ps[i];
    if (a.vis == Rect.zero || navTop != null && a.vis.bottom > navTop) continue;
    for (var j = i + 1; j < ps.length; j++) {
      final b = ps[j];
      if (b.vis == Rect.zero || navTop != null && b.vis.bottom > navTop) continue;
      final o = a.vis.intersect(b.vis);
      if (o.width <= 1.5 || o.height <= 1.5) continue;
      final small = [a.vis.width * a.vis.height, b.vis.width * b.vis.height].reduce((x, y) => x < y ? x : y);
      if (o.width * o.height > small * 0.12) out.add('叠字「${_short(a.text)}」×「${_short(b.text)}」');
    }
  }
  // 点得到吗
  final base = find.byWidgetPredicate(
    (w) =>
        w is InkResponse && w.onTap != null ||
        w is GestureDetector && w.onTap != null ||
        w is TextField && (w.enabled ?? true),
  );
  final f = within == null ? base : find.descendant(of: within.last, matching: base);
  for (final e in f.evaluate()) {
    final rb = e.renderObject;
    if (rb is! RenderBox || !rb.hasSize) continue;
    if (e.widget is GestureDetector && e.findAncestorWidgetOfExactType<InkWell>() != null) continue;
    // 没连上时整块变淡、本来就不让点的
    if (find.ancestor(of: find.byElementPredicate((x) => x == e), matching: find.byWidgetPredicate((w) => w is IgnorePointer && w.ignoring)).evaluate().isNotEmpty) continue;
    final full = globalRect(rb), vis = visibleRect(rb, screen);
    if (vis == Rect.zero) {
      if (scrollAxes(rb).isEmpty) out.add('看不到的按钮 ${_label(e)} $full');
      continue;
    }
    final axes = scrollAxes(rb);
    if (axes.isEmpty && (vis.height < full.height - 2 || vis.width < full.width - 2)) {
      out.add('按钮被切 ${_label(e)} 看到 ${vis.width.toStringAsFixed(0)}x${vis.height.toStringAsFixed(0)} 全 ${full.width.toStringAsFixed(0)}x${full.height.toStringAsFixed(0)}');
    }
    if (vis.height < full.height * 0.5 || vis.width < full.width * 0.5) continue;
    if (navTop != null && vis.bottom > navTop && scrollAxes(rb).isNotEmpty) continue;
    if (full.shortestSide < 26) out.add('按钮小 ${_label(e)} ${full.width.toStringAsFixed(0)}x${full.height.toStringAsFixed(0)}');
    final r = HitTestResult();
    t.binding.hitTestInView(r, vis.center, t.view.viewId);
    bool inside(RenderObject? o) {
      while (o != null) {
        if (o == rb) return true;
        o = o.parent;
      }
      return false;
    }

    if (!r.path.any((h) => h.target is RenderObject && inside(h.target as RenderObject))) {
      out.add('点不到 ${_label(e)} @${vis.center.dx.toStringAsFixed(0)},${vis.center.dy.toStringAsFixed(0)}');
    }
  }
  return out.toList();
}

String _label(Element e) {
  final s = StringBuffer();
  void v(Element c) {
    final w = c.widget;
    if (w is RichText) s.write(w.text.toPlainText());
    if (w is Icon) s.write('[图标]');
    c.visitChildren(v);
  }

  v(e);
  final x = s.toString().replaceAll(RegExp('[\uE000-\uF8FF]'), '');
  return '${e.widget.runtimeType}「${_short(x)}」';
}

/// 这一页（或这个弹窗）里能上下滚的那一块；没有就是 null
ScrollableState? mainScroll(WidgetTester t, {Finder? within}) {
  final f = within == null ? find.byType(Scrollable) : find.descendant(of: within.last, matching: find.byType(Scrollable));
  ScrollableState? best;
  double h = 0;
  for (final e in f.evaluate()) {
    final s = (e as StatefulElement).state as ScrollableState;
    if (s.axisDirection != AxisDirection.down && s.axisDirection != AxisDirection.up) continue;
    if (!s.position.hasContentDimensions || s.position.maxScrollExtent <= 0) continue;
    final d = s.position.viewportDimension;
    if (d >= h) {
      h = d;
      best = s;
    }
  }
  return best;
}
