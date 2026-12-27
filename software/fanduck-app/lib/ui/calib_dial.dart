import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../robot/imu_wizard.dart';
import 'theme.dart';

/// 校准 IMU 的圆盘，照 Studio 网页那个搬过来的（web/imu.js 的 DirPad，按 200 × 200 画，再放大到 [size]）。
/// 上边是它的前，左边是它自己的左边：人站在它身后看，正好对得上。中间那个点是站好，四边各一个。
/// 会动的点是它现在往哪边歪、歪了几度；停在两圈虚线中间，绿圈走满就打上勾。下一个该做的一闪一闪。
class ImuDial extends StatefulWidget {
  final double size;
  final Set<ImuStep> done;

  /// 下一个该做的；正停着数的那边
  final ImuStep? next, holding;

  /// 现在歪几度；null 就不画那个点（还在等它站好）
  final double? tilt;

  /// 往哪边。还不知道哪边是前时是 null：画成一个圈，只看歪得够不够
  final double? dir;

  /// 数到哪了，0 到 1
  final double progress;
  final bool tooFar;
  const ImuDial({
    super.key,
    required this.size,
    this.done = const {},
    this.next,
    this.holding,
    this.tilt,
    this.dir,
    this.progress = 0,
    this.tooFar = false,
  });

  @override
  State<ImuDial> createState() => _ImuDialState();
}

class _ImuDialState extends State<ImuDial> with SingleTickerProviderStateMixin {
  late final _blink = AnimationController(vsync: this, duration: const Duration(milliseconds: 1100));

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _run();
  }

  @override
  void didUpdateWidget(ImuDial old) {
    super.didUpdateWidget(old);
    _run();
  }

  /// 没有要做的、或者手机关了动画，就不闪
  void _run() {
    if (widget.next == null || MediaQuery.disableAnimationsOf(context)) {
      _blink
        ..stop()
        ..value = 0;
    } else if (!_blink.isAnimating) {
      _blink.repeat();
    }
  }

  @override
  void dispose() {
    _blink.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final w = widget, names = [for (final s in ImuStep.values) if (w.done.contains(s)) s.name];
    final tilt = w.tilt, dir = w.dir;
    // 读数一秒来十次，中间补上，点才走得顺
    final to = tilt == null ? _c : (dir == null ? _c + Offset(0, -_r(tilt)) : _at(tilt, dir));
    return Semantics(
      image: true,
      label: names.isEmpty ? '圆盘，还没做' : '圆盘，做好了：${names.join('、')}',
      child: RepaintBoundary(
        child: SizedBox.square(
          dimension: w.size,
          child: TweenAnimationBuilder<Offset>(
            tween: Tween(end: to),
            duration: const Duration(milliseconds: 110),
            builder: (context, live, _) => CustomPaint(
              painter: _Face(
                w,
                live: tilt == null ? null : live,
                blink: _blink,
                text: DefaultTextStyle.of(context).style,
              ),
            ),
          ),
        ),
      ),
    );
  }
}

// ---------- 尺寸照网页的：圆心 100,100；歪 32° 到半径 80
const _c = Offset(100, 100);
double _r(double tilt) => math.min(tilt, 32) / 32 * 80;
Offset _at(double tilt, double dir) => _c - Offset(math.sin(dir * math.pi / 180), math.cos(dir * math.pi / 180)) * _r(tilt);

class _Face extends CustomPainter {
  final ImuDial d;
  final Offset? live;
  final Animation<double> blink;
  final TextStyle text;
  _Face(this.d, {required this.live, required this.blink, required this.text}) : super(repaint: blink);

  static Paint _fill(Color c) => Paint()..color = c;
  static Paint _line(Color c, double w) => Paint()
    ..color = c
    ..style = PaintingStyle.stroke
    ..strokeWidth = w
    ..strokeCap = StrokeCap.round;

  @override
  void paint(Canvas canvas, Size size) {
    final k = size.width / 200;
    canvas.scale(k);
    canvas
      ..drawCircle(_c, 98, _fill(Q.bg))
      ..drawCircle(_c, 98, _line(Q.line, 1));
    _dashes(canvas, _r(ImuRules.tiltGo));
    _dashes(canvas, _r(ImuRules.tiltMax));
    for (final s in ImuStep.leans) {
      final did = d.done.contains(s);
      _dot(canvas, s, _at(20, s.dir), 13);
      // 小屏幕上圆盘缩小了，字不跟着缩
      final word = TextPainter(
        text: TextSpan(
          text: s.name,
          style: text.copyWith(
            fontSize: 14 / math.min(k, 1),
            height: 1,
            fontWeight: FontWeight.w700,
            color: did ? Q.okInk : (s == d.next || s == d.holding ? Q.ink : Q.ink2),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      word.paint(canvas, _at(32, s.dir) + (_at(32, s.dir) - _c) / 80 * 6 - Offset(word.width / 2, word.height / 2));
      word.dispose();
    }
    _dot(canvas, ImuStep.still, _c, 11);
    // 停了多久：绿圈套在正在做的那个点外面
    final on = d.holding ?? (d.next == ImuStep.still ? ImuStep.still : null);
    if (on != null && d.progress > 0) {
      final still = on == ImuStep.still;
      canvas.drawArc(
        Rect.fromCircle(center: still ? _c : _at(20, on.dir), radius: still ? 17 : 19),
        -math.pi / 2,
        2 * math.pi * d.progress.clamp(0, 1),
        false,
        _line(Q.ok, 4),
      );
    }
    final p = live;
    if (p == null) return;
    final color = d.tooFar ? Q.danger : (d.holding != null ? Q.ok : Q.ink);
    if (d.dir == null && d.tilt! > 3) {
      canvas.drawCircle(_c, (p - _c).distance, _line(color, 4));
      return;
    }
    canvas
      ..drawCircle(p, 7.5, _fill(Colors.white))
      ..drawCircle(p, 6, _fill(color));
  }

  void _dashes(Canvas canvas, double r) {
    final n = (2 * math.pi * r / 7).round(), step = 2 * math.pi / n;
    for (var i = 0; i < n; i++) {
      canvas.drawArc(Rect.fromCircle(center: _c, radius: r), i * step, step * 3 / 7, false, _line(Q.ink3, 1)..strokeCap = StrokeCap.butt);
    }
  }

  void _dot(Canvas canvas, ImuStep s, Offset at, double r) {
    final did = d.done.contains(s);
    canvas.drawCircle(at, r, _fill(did ? Q.ok : Colors.white));
    if (did) {
      final tick = Path()
        ..moveTo(at.dx - 5.5, at.dy)
        ..relativeLineTo(4, 4)
        ..relativeLineTo(7, -8);
      canvas.drawPath(tick, _line(Colors.white, 2.5)..strokeJoin = StrokeJoin.round);
    } else if (s == d.holding) {
      canvas.drawCircle(at, r, _line(Q.ok, 3));
    } else if (s == d.next) {
      // 一闪一闪：1.1 秒一回，最淡时还剩四分之一
      final a = 0.625 + 0.375 * math.cos(blink.value * 2 * math.pi);
      canvas.drawCircle(at, r, _line(Q.orange.withValues(alpha: a), 3));
    } else {
      canvas.drawCircle(at, r, _line(Q.border, 2));
    }
  }

  @override
  bool shouldRepaint(_Face old) => old.d != d || old.live != live || old.text != text;
}
