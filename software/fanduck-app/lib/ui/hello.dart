import 'dart:async';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/scheduler.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'theme.dart';

/// 打开 App 时 microduck 打招呼：慢慢升上来看着你，在玻璃上哈口气、画一颗心，眯眼笑着捧给你；
/// 心鼓起来炸成一片小爱心，慢慢散掉，再露出首页。
///
/// 盖在整个 App 上面放，下面照常在连鸭子，不耽误时间；点一下就跳过。只在 App 重新打开时放，从后台回来不放。
/// 鸭子是官方 3D 模型拍的 190 帧（assets/img/hello.webp，每秒 24 帧，透明底），一帧一帧解，不占多少内存；
/// 雾、画的线和爱心由 [_HeartPainter] 现画。不给鸭子发任何东西，也不出声。
class HelloCover extends StatefulWidget {
  final Widget child;

  /// 放完了（或者跳过、放不了）
  final VoidCallback? onDone;
  const HelloCover({super.key, required this.child, this.onDone});

  static const asset = 'assets/img/hello.webp';
  static const frames = 190, fps = 24.0;

  /// 哈气、开始画、画完、心变红、话出现、炸开、开始露出首页、全放完（秒）。前四个要和拍的画面对上
  static const huff = 1.35, draw = 2.1, drawn = 3.5, fill = 4.6, sayAt = 5.1, burst = 6.1, leaveAt = 8.2, end = 8.7;

  /// 轻轻震一下的时刻：心跳两下；炸开时重一点
  static const beats = [5.05, 5.35, burst];

  static ui.Codec? _codec;

  /// 启动时先把文件读好，画第一帧时就能放
  static Future<void> warm() async {
    try {
      final b = await rootBundle.load(asset);
      _codec = await ui.instantiateImageCodec(b.buffer.asUint8List(b.offsetInBytes, b.lengthInBytes));
    } catch (_) {
      _codec = null; // 放不了就直接进首页
    }
  }

  @override
  State<HelloCover> createState() => _HelloCoverState();
}

class _HelloCoverState extends State<HelloCover> with SingleTickerProviderStateMixin {
  late final Ticker _ticker = createTicker(_tick);
  final _t = ValueNotifier<double>(0);
  ui.Codec? _codec;
  ui.Image? _img;
  int _shown = -1;
  bool _busy = false, _done = false, _started = false;
  Duration _last = Duration.zero;
  int _buzzed = 0;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    _codec = HelloCover._codec;
    HelloCover._codec = null;
    // 手机里关了动画的人，不放
    if (_codec == null || MediaQuery.disableAnimationsOf(context)) {
      _done = true;
      _free();
      WidgetsBinding.instance.addPostFrameCallback((_) => widget.onDone?.call());
      return;
    }
    _ticker.start();
  }

  void _tick(Duration now) {
    var dt = (now - _last).inMicroseconds / 1e6;
    _last = now;
    final want = math.min(HelloCover.frames - 1, (_t.value * HelloCover.fps).floor());
    // 刚打开时手机忙，解得慢：时间等一等画面，不跳着放
    if (want - _shown > 2) dt = 0;
    if (_shown < want && !_busy) _next();
    _t.value += math.min(dt, 0.1);
    if (_buzzed < HelloCover.beats.length && _t.value >= HelloCover.beats[_buzzed]) {
      _buzzed++;
      _buzzed == HelloCover.beats.length ? HapticFeedback.mediumImpact() : HapticFeedback.lightImpact();
    }
    if (_t.value >= HelloCover.end || now.inSeconds >= 14) _finish();
  }

  Future<void> _next() async {
    _busy = true;
    try {
      final f = await _codec!.getNextFrame();
      if (!mounted || _done) return f.image.dispose();
      _img?.dispose();
      _img = f.image;
      _shown++;
    } catch (_) {
      if (mounted) _finish();
    } finally {
      _busy = false;
      if (_done) _free();
    }
  }

  void _finish() {
    if (_done) return;
    _ticker.stop();
    setState(() => _done = true);
    if (!_busy) _free();
    widget.onDone?.call();
  }

  void _free() {
    _img?.dispose();
    _img = null;
    _codec?.dispose();
    _codec = null;
  }

  @override
  void dispose() {
    _done = true;
    _ticker.dispose();
    if (!_busy) _free();
    _t.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Stack(
    fit: StackFit.expand,
    children: [
      // 放的时候读屏不念下面的页面
      ExcludeSemantics(excluding: !_done, child: widget.child),
      if (!_done)
        Positioned.fill(
          child: Semantics(
            label: 'microduck 在跟你打招呼，点一下跳过',
            button: true,
            child: GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: _finish,
              child: ExcludeSemantics(
                child: ValueListenableBuilder(valueListenable: _t, builder: (context, t, _) => _scene(context, t)),
              ),
            ),
          ),
        ),
    ],
  );

  Widget _scene(BuildContext context, double t) {
    final stay = 1 - _seg(t, HelloCover.leaveAt, HelloCover.end);
    return LayoutBuilder(
      builder: (_, box) {
        final v = _View(box.biggest), h = _BigHeart.at(t, v);
        final say = _seg(t, HelloCover.sayAt, HelloCover.sayAt + .2) * (1 - _seg(t, HelloCover.burst - .2, HelloCover.burst - .05));
        return Stack(
          fit: StackFit.expand,
          children: [
            Opacity(
              opacity: stay,
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: RadialGradient(
                    radius: .9,
                    colors: [Color.lerp(Q.bg, Q.card, .5)!, Color.lerp(Q.bg, Q.accentSoft, (t / .5).clamp(0, 1))!],
                  ),
                ),
              ),
            ),
            if (_img != null) CustomPaint(painter: _FramePainter(_img!, _shown, v, 1 - _seg(t, HelloCover.leaveAt - .3, HelloCover.leaveAt + .1))),
            CustomPaint(painter: _CloudPainter(t, v, stay)),
            CustomPaint(painter: _HeartPainter(t, v)),
            if (say > 0)
              Positioned(
                left: 16 * h.s, // 全角「！」右边空半格，往右挪一点才居中
                right: 0,
                top: h.c.dy - 60 * h.s,
                height: 100 * h.s,
                child: Center(
                  child: Opacity(
                    opacity: say,
                    child: Text(
                      '你好呀！',
                      maxLines: 1,
                      softWrap: false,
                      textScaler: TextScaler.noScaling,
                      style: Theme.of(context).textTheme.bodyMedium!.copyWith(
                        fontSize: 66 * h.s * (.85 + .15 * say),
                        height: 1.2,
                        fontWeight: FontWeight.w700,
                        color: Colors.white,
                        decoration: TextDecoration.none,
                      ),
                    ),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}

double _seg(double t, double a, double b) => Curves.easeInOut.transform(((t - a) / (b - a)).clamp(0.0, 1.0));
double _bump(double t, double a, double b, double c, double d) => _seg(t, a, b) * (1 - _seg(t, c, d));

/// 近景：只露头、脖子和胸口，腿在屏幕外面。y = 1000 是身子底边：横屏贴着屏幕底边；
/// 竖屏高，整只往上提一截，捧着的心才不会太低，身子底边藏在一团白云后面。
/// 坐标按 540 宽算，中间 470 一定看得到；鸭子的图左右各多 110，横屏时身子不会被切掉。
class _View {
  final Size size;
  late final double k = math.min(size.width / 470, size.height / 860);
  late final double lift = math.min(120, math.max(0, size.height / k - 860) * .66);
  late final double _cut = 1000 + lift - size.height / k;
  _View(this.size);
  Offset at(double x, double y) => Offset(size.width / 2 + (x - 270) * k, (y - _cut) * k);
  Rect get frame => at(-110, 0) & Size(760 * k, 1010 * k);
}

/// 一颗心的轮廓：u 从 0 到 1 绕一圈，从上面的凹处起笔；宽 32、高约 29
Offset _outline(double u) {
  final a = u * math.pi * 2, x = math.sin(a);
  return Offset(16 * x * x * x, -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)));
}

final Path _heart = Path()..addPolygon([for (var i = 0; i < 120; i++) _outline(i / 120)], true);

/// 大爱心此刻在哪、多大（s = 1 时和画的那条线一样大）
class _BigHeart {
  final Offset c;
  final double s;
  const _BigHeart(this.c, this.s);

  static _BigHeart at(double t, _View v) {
    const f = HelloCover.fill, b = HelloCover.burst;
    final drop = _seg(t, f + .22, f + .64); // 从脸前落到胸前，捧着
    final rush = Curves.easeInCubic.transform(((t - b + .24) / .24).clamp(0.0, 1.0)); // 炸之前先一缩，再冲到眼前
    final y = 545 + 240 * drop - 24 * math.sin(math.pi * drop) - 155 * rush;
    final beat = 1 + .07 * (_bump(t, 5.02, 5.1, 5.11, 5.24) + _bump(t, 5.32, 5.4, 5.41, 5.54)) - .12 * _bump(t, b - .42, b - .26, b - .24, b - .1);
    final s = (1 + .1 * _bump(t, f, f + .16, f + .2, f + .4)) * (1 - drop) + .74 * drop;
    return _BigHeart(v.at(270, y), (s * beat + 1.05 * rush) * v.k);
  }
}

class _HeartPainter extends CustomPainter {
  final double t;
  final _View v;
  _HeartPainter(this.t, this.v);

  static const _hs = 12.0, _red = Color(0xFFF0384A), _count = 64;
  static final _fillPaint = Paint()
    ..shader = const RadialGradient(
      center: Alignment(-.35, -.45),
      radius: .85,
      colors: [Color(0xFFFF8E8C), _red, Color(0xFFC91530)],
      stops: [0, .45, 1],
    ).createShader(const Rect.fromLTRB(-16, -13, 16, 17));

  void _one(Canvas c, Offset at, double s, double turn, double alpha, {bool soft = false}) {
    c.save();
    c.translate(at.dx, at.dy);
    c.rotate(turn);
    c.scale(s);
    c.drawPath(_heart, _fillPaint..color = Color.fromRGBO(0, 0, 0, alpha));
    c.translate(-8.2, -7.6);
    c.rotate(-.7);
    final shine = Paint()..color = Colors.white.withValues(alpha: .55 * alpha);
    if (soft) shine.maskFilter = const MaskFilter.blur(BlurStyle.normal, .6);
    c.drawOval(Rect.fromCenter(center: Offset.zero, width: 5.6, height: 2.8), shine);
    c.restore();
  }

  @override
  void paint(Canvas c, Size size) {
    if (t < HelloCover.burst) {
      _fogAndLine(c, size);
      final k = _seg(t, HelloCover.fill, HelloCover.fill + .3);
      if (k == 0) return;
      final h = _BigHeart.at(t, v), s = h.s * _hs;
      c.drawPath(
        _heart.transform((Matrix4.translationValues(h.c.dx, h.c.dy + 12 * h.s, 0)..scaleByDouble(s, s, 1, 1)).storage),
        Paint()
          ..color = const Color(0xFF8C1020).withValues(alpha: .28 * k)
          ..maskFilter = MaskFilter.blur(BlurStyle.normal, 16 * h.s),
      );
      _one(c, h.c, s, 0, k, soft: true);
    } else {
      _bits(c, size);
    }
  }

  /// 炸开：先往四周冲，越来越慢，再慢慢往上飘、变小、变淡。每颗的去向按序号算，次次一样
  void _bits(Canvas c, Size size) {
    final u = t - HelloCover.burst, h = _BigHeart.at(HelloCover.burst, v), unit = math.min(size.width, size.height) / 400;
    if (u < .35) {
      final r = size.longestSide * .75;
      c.drawRect(
        Offset.zero & size,
        Paint()..shader = ui.Gradient.radial(h.c, r, [Colors.white.withValues(alpha: .85 * (1 - _seg(u, 0, .35))), Colors.white.withValues(alpha: 0)]),
      );
    }
    double rnd(int i, int n) {
      final x = math.sin(i * 12.9898 + n * 78.233) * 43758.5453;
      return x - x.floorToDouble();
    }

    for (var i = 0; i < _count; i++) {
      final life = 1.6 + .75 * rnd(i, 1), p = u / life;
      if (p >= 1) continue;
      final a = i * 2.399963, far = .25 + .75 * math.sqrt(rnd(i, 2));
      final go = 1 - math.exp(-2.9 * u), from = _outline(i / _count) * (h.s * _hs * .7);
      final sway = math.sin(u * (2 + rnd(i, 3)) + i) * 9 * unit * (u / 2);
      final to = Offset(math.cos(a) * size.width * .56, math.sin(a) * size.height * .46) * far;
      final at = h.c + from * (1 - go) + to * go + Offset(sway, -46 * unit * u * u * (.5 + rnd(i, 4) * .6));
      final big = (.5 + 1.5 * rnd(i, 5) * rnd(i, 6) + .35 * rnd(i, 7)) * unit;
      final grow = Curves.easeOut.transform((u / .18).clamp(0.0, 1.0)), gone = _seg(p, .42, 1);
      _one(c, at, big * (.7 + .3 * grow) * (1 - .45 * gone), (rnd(i, 8) - .5) * 1.1 + sway * .012, 1 - gone);
    }
  }

  /// 哈在玻璃上的白雾；嘴画过的地方擦干净，留下一条红线
  void _fogAndLine(Canvas c, Size size) {
    const f = HelloCover.fill;
    final grow = Curves.easeOutCubic.transform(((t - HelloCover.huff - .1) / .8).clamp(0.0, 1.0));
    final fade = (1 - .5 * _seg(t, HelloCover.drawn, HelloCover.drawn + .5)) * (1 - _seg(t, f, f + .35));
    if (grow == 0 || fade == 0) return;
    final raw = ((t - HelloCover.draw) / (HelloCover.drawn - HelloCover.draw)).clamp(0.0, 1.0), pen = (_seg(raw, 0, 1) + raw) / 2;
    final line = Path();
    for (var i = 0; i <= 160 * pen; i++) {
      final o = _outline(i / 160) * _hs, q = v.at(270 + o.dx, 545 + o.dy);
      i == 0 ? line.moveTo(q.dx, q.dy) : line.lineTo(q.dx, q.dy);
    }
    Paint pencil(double w, Color col) => Paint()
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..strokeWidth = w * v.k
      ..color = col;

    c.saveLayer(Offset.zero & size, Paint()..color = Color.fromRGBO(0, 0, 0, .85 * fade * math.min(1, grow * 1.6)));
    for (final (x, y, r, a) in const [(0, 0, 300, .62), (-110, -50, 190, .3), (120, -30, 200, .3), (10, 110, 210, .28), (-30, -130, 190, .25)]) {
      final o = v.at(270 + x * grow, 570 + y * grow), rr = r * (.35 + .65 * grow) * v.k;
      Color w(double k) => Colors.white.withValues(alpha: a * k);
      c.drawCircle(o, rr, Paint()..shader = ui.Gradient.radial(o, rr, [w(1), w(.75), w(0)], [0, .6, 1]));
    }
    if (pen > 0) c.drawPath(line, pencil(30, Colors.black)..blendMode = BlendMode.dstOut);
    c.restore();

    final ink = 1 - _seg(t, f, f + .3);
    if (pen == 0 || ink == 0) return;
    c.drawPath(line, pencil(27, _red.withValues(alpha: .28 * ink)));
    c.drawPath(line, pencil(13, _red.withValues(alpha: ink)));
    c.drawPath(line.shift(Offset(-3, -3) * v.k), pencil(3.5, Colors.white.withValues(alpha: .55 * ink)));
  }

  @override
  bool shouldRepaint(_HeartPainter old) => old.t != t || old.v.size != v.size;
}

/// 竖屏时底下的一团白云，慢慢飘；microduck 从它后面升上来
class _CloudPainter extends CustomPainter {
  final double t, alpha;
  final _View v;
  _CloudPainter(this.t, this.v, this.alpha);

  @override
  void paint(Canvas c, Size s) {
    if (v.lift <= 0 || alpha <= 0) return;
    Path row(double dy, double shift, double drift) {
      final p = Path()..addRect(Rect.fromLTRB(0, v.at(0, 1010 + dy).dy, s.width, s.height));
      for (var i = -1; i <= 6; i++) {
        final r = 74.0 + 22 * math.sin(i * 2.3 + shift);
        final o = v.at(270 + (i - 2.5) * 98 + shift * 20 + drift * math.sin(t * .8 + i), 1000 + dy + 8 * math.cos(i * 1.7 + shift));
        p.addOval(Rect.fromCircle(center: o, radius: r * v.k));
      }
      return p;
    }

    final up = (1 - Curves.easeOut.transform((t / .6).clamp(0.0, 1.0))) * 200 * v.k;
    c.saveLayer(Offset.zero & s, Paint()..color = Color.fromRGBO(0, 0, 0, alpha));
    c.translate(0, up);
    c.drawPath(row(-14, 1.4, 7), Paint()..color = Color.lerp(Q.accentSoft, Q.card, .55)!);
    c.drawPath(row(46, 0, -6), Paint()..color = Q.card);
    c.restore();
  }

  @override
  bool shouldRepaint(_CloudPainter old) => old.t != t || old.alpha != alpha || old.v.size != v.size;
}

class _FramePainter extends CustomPainter {
  final ui.Image img;
  final int n;
  final _View v;
  final double alpha;
  _FramePainter(this.img, this.n, this.v, this.alpha);

  @override
  void paint(Canvas c, Size s) => c.drawImageRect(
    img,
    Offset.zero & Size(img.width.toDouble(), img.height.toDouble()),
    v.frame,
    Paint()
      ..filterQuality = FilterQuality.medium
      ..color = Color.fromRGBO(0, 0, 0, alpha),
  );
  @override
  bool shouldRepaint(_FramePainter old) => old.n != n || old.alpha != alpha || old.v.size != v.size;
}

/// 根页面（首页、第一次的连接页、启动页）套上它：返回手势滑两次才退出 App，头一次只提示一句。
class ExitTwice extends StatefulWidget {
  final Widget child;

  /// 先问页面自己要不要用这一下（比如收起侧边菜单），用了返回 true
  final bool Function()? onBack;
  final void Function(String) say;
  const ExitTwice({super.key, required this.child, required this.say, this.onBack});

  static const window = Duration(seconds: 2);

  @override
  State<ExitTwice> createState() => _ExitTwiceState();
}

class _ExitTwiceState extends State<ExitTwice> {
  Timer? _armed;

  @override
  void dispose() {
    _armed?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: false,
    onPopInvokedWithResult: (gone, _) {
      if (gone) return;
      final nav = Navigator.of(context);
      if (nav.canPop()) return nav.pop(); // 下面还有页面，照常返回
      if (widget.onBack?.call() ?? false) return;
      if (_armed?.isActive ?? false) {
        _armed!.cancel();
        SystemNavigator.pop();
        return;
      }
      _armed = Timer(ExitTwice.window, () {});
      widget.say('再滑一次退出');
    },
    child: widget.child,
  );
}
