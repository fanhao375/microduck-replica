import 'dart:math' as math;

/// 校准 IMU 时怎么看人做的动作。只有算术，不碰网络、不碰界面。
///
/// 就是 Studio 网页上那个圆盘的判法（web/imu.js 的 feed()），它又和后端 imu_calib.py 一句一句对应：
/// 先在桌上站好 3 秒，再前后左右各歪一次，先做哪边都行；每次先端平停一下当零点，再歪 12° 到 30°、停 1 秒。
/// 数从哪来：state 帧里的 gravity（重力在它身上指哪边）。后端收到以后还会自己再判一遍。
/// 和网页不一样的几处：
/// - 头一下一定是「前」（头往下低）。IMU 装转了的话，读数会把前认成别的边：四个点照样点得满，算出来的方向却是错的，
///   走起来往旁边冲。头一下对上了，后面三边照读数认就不会错。
/// - 出厂、IMU 重新装过时，存着的方向信不过（[DialRun.trust] 是 false）：头一下往哪边低，哪边就是前，后面照它认。
/// - 读数断了超过 1 秒，正在数的那一段重数：断的时候它动没动，这边不知道。
/// - 站好时晃没晃照后端那样量。网页的量法差一点，偶尔它放过去的后端不收，人要整遍做完才知道。
/// - 站好时读到的是躺着、倒着（歪 45° 以上）也不收：多半是 IMU 装的方向变了。

typedef V3 = List<double>;

double _dot(V3 a, V3 b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
V3 _sub(V3 a, V3 b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
V3 _scale(V3 a, double k) => [a[0] * k, a[1] * k, a[2] * k];
V3 _cross(V3 a, V3 b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

V3? unitOf(V3 a) {
  final n = math.sqrt(_dot(a, a));
  return n.isFinite && n > 1e-9 ? _scale(a, 1 / n) : null;
}

/// 两个方向差几度。长度不用管：读数留 6 位小数以后就不是正好 1 了，不除掉的话 1.8° 附近会和后端判得不一样
double angleDeg(V3 a, V3 b) => math.acos((_dot(a, b) / math.sqrt(_dot(a, a) * _dot(b, b))).clamp(-1.0, 1.0)) * 180 / math.pi;

V3? meanDir(Iterable<V3> vs) {
  var s = <double>[0, 0, 0];
  for (final v in vs) {
    s = [s[0] + v[0], s[1] + v[1], s[2] + v[2]];
  }
  return unitOf(s);
}

double spreadDeg(List<V3> vs) {
  final m = meanDir(vs);
  return m == null ? 0 : vs.fold(0.0, (a, v) => math.max(a, angleDeg(v, m)));
}

/// 90% 的读数离平均（或者离 [from]）多远以内：一两个乱跳的不算晃
double spreadP90(List<V3> vs, [V3? from]) {
  final m = from ?? meanDir(vs);
  if (m == null) return 0;
  final ds = [for (final v in vs) angleDeg(v, m)]..sort();
  return ds[(0.9 * (ds.length - 1)).floor()];
}

V3? trimmedMeanDir(List<V3> vs) {
  final m = meanDir(vs);
  if (m == null) return null;
  final lim = spreadP90(vs);
  return meanDir(vs.where((v) => angleDeg(v, m) <= lim + 1e-9)) ?? m;
}

/// 相对 [g0] 歪了几度，往哪边（0 前、90 左、180 后、-90 右；没歪时是 null）。[ahead]：读数里哪边是前
({double tilt, double? dir}) tiltOf(V3 g0, V3 g, [V3 ahead = const [1, 0, 0]]) {
  final up = _scale(g0, -1), t = angleDeg(g0, g), a = _level(ahead, up), b = _level(_sub(g, g0), up);
  if (a == null || b == null) return (tilt: t, dir: null);
  return (tilt: t, dir: math.atan2(_dot(_cross(a, b), up), _dot(a, b)) * 180 / math.pi);
}

/// [v] 压平到水平面里（[up] 朝上）的方向
V3? _level(V3 v, V3 up) => unitOf(_sub(v, _scale(up, _dot(v, up))));

double dirDiff(double a, double b) => (((a - b) % 360 + 540) % 360 - 180).abs();

enum ImuStep {
  still('still', '站好', 0),
  fwd('fwd', '前', 0),
  back('back', '后', 180),
  left('left', '左', 90),
  right('right', '右', -90);

  final String key, name;

  /// 往这边歪时读到的方向
  final double dir;
  const ImuStep(this.key, this.name, this.dir);

  /// 要歪的四边
  static const leans = [fwd, back, left, right];
}

class ImuSample {
  final double t;
  final V3 g;
  const ImuSample(this.t, this.g);
}

abstract final class ImuRules {
  // 和后端 RULES 同名同值
  static const stillMinN = 15, refMinN = 5;
  static const stillSpread = 1.5, level = 5.0, refSpread = 1.5, holdBand = 1.8;
  // 这边自己的，比后端严
  static const stillS = 3.0, holdMinN = 8, holdS = 1.0, tiltGo = 12.0, tiltMax = 30.0, dirMax = 35.0, maxN = 600;

  /// 读数断了这么久，正在数的重数
  static const gapS = 1.0;

  /// 站好时离正着最多差这么多。再多就是躺着、倒着，或者 IMU 装的方向变了：一直这样 [lyingS] 秒就不再叫人扶正
  static const standMax = 45.0, lyingS = 5.0;

  /// 已经在数了，掉到 12° 下面这么多以内照样数（后端 10° 就收）：不然正好停在边上的，永远数不满
  static const tiltSlack = 1.0;

  /// 还没歪够 12° 时，往别的边歪了这么多才说歪错边；再少当它没端平
  static const wrongGo = 8.0;

  /// 该说什么，看最近 [nearS] 秒停在哪儿：离平均都在 [waver] 以内，手在晃也算停在这儿。晃得更厉害就看最近 [farS] 秒的平均
  static const nearS = 0.75, waver = 4.0, farS = 2.0;
}

/// 接着上一个读数 [last] 往下数吗。null：同一个读数又来了一次，不要。
/// false：断了；或者钟往回跳了一大截，是它重启过、从头走了。都要重数
bool? _joins(double? last, double t) {
  if (last == null) return true;
  final dt = t - last;
  return dt.abs() > ImuRules.gapS ? false : (dt > 0 ? true : null);
}

/// 从最后一个往回数，和它差不多的那一串（中间夹着一个乱跳的跳过去）
List<int> _runBack(List<V3> gs, int end) {
  final last = gs[end], idx = [end];
  var j = end - 1;
  while (j >= 0) {
    if (angleDeg(gs[j], last) <= ImuRules.holdBand) {
      idx.add(j--);
    } else if (j >= 1 && angleDeg(gs[j - 1], last) <= ImuRules.holdBand) {
      j--;
    } else {
      break;
    }
  }
  return idx.reversed.toList();
}

/// 停住的那一段。最后一个本身乱跳时从倒数第二个数
List<int> findHold(List<V3> gs) {
  if (gs.isEmpty) return const [];
  final best = _runBack(gs, gs.length - 1);
  if (gs.length < 2) return best;
  final alt = _runBack(gs, gs.length - 2);
  return alt.length > best.length + 1 ? alt : best;
}

/// [before] 之前最后一次端平：连着 5 个都离站好时 5° 以内，自己也不晃
V3? findRef(List<V3> gs, V3 g0, int before) {
  for (var end = before; end >= ImuRules.refMinN; end--) {
    final win = gs.sublist(end - ImuRules.refMinN, end);
    if (win.every((v) => angleDeg(g0, v) <= ImuRules.level) && spreadDeg(win) <= ImuRules.refSpread) return meanDir(win);
  }
  return null;
}

/// 这一下读到的，叫人怎么做
enum ImuCue {
  /// 照着做就行
  none,

  /// 站好时在晃
  moving,

  /// 要先端平停一下，才量得出歪了多少。站好那一步出现：读到的是躺着或者倒着，不是真没站着，就是 IMU 装的方向变了
  level,

  /// 歪得不够
  more,

  /// 歪过头了
  tooFar,

  /// 歪对了，停住别动，正在数：是 [DialRun.holding] 那边。手在晃、一直数不满时也是它
  hold,

  /// 歪在两边中间
  skew,

  /// 头一下没往前：[DialRun.seen] 是读到的那边
  wrong,

  /// [DialRun.seen] 那边做过了，换一边
  again,
}

enum ImuEvent { step, all, wrong }

/// 它停在哪儿、该说什么。[to]：现在收的几边里离它最近的，[off] 是差几度
typedef _Spot = ({ImuCue cue, double tilt, double? dir, ImuStep to, double off});

/// 圆盘走一遍：中间站好 3 秒，四边各歪一次。每来一个读数喂一次 [feed]
class DialRun {
  /// 它存着的方向信不信得过。信不过时，头一下往哪边低，哪边就是前
  final bool trust;
  DialRun({this.trust = true});

  /// 做好的几步，和每一步的读数
  final Set<ImuStep> done = {};
  final Map<ImuStep, List<ImuSample>> buf = {};
  V3? g0;

  /// 读数里哪边是前
  V3 _ahead = const [1, 0, 0];

  /// 「前」对上过一次了：后面照读数认，先做哪边都行
  bool _met = false;
  List<ImuSample> _seg = [];
  double? _last, _t0;

  ImuCue cue = ImuCue.none;

  /// 正停着数的那边；没停在哪边是 null
  ImuStep? holding;

  /// 站好数到哪了、停住数到哪了：0 到 1
  double progress = 0;

  /// 现在歪几度、往哪边。端平过就从那一下算起，够不够 12° 也是这么算的；没有就从站好时算起。
  /// [dir] 是 null：没歪，或者还不知道哪边是前
  double tilt = 0;
  double? dir;

  /// 上一次读到的、不该做的那边（一直读到躺着的，是 [ImuStep.still]）；头一下连着错了几次
  ImuStep? seen, _wrongAt;
  int wrongs = 0;
  bool _wrongHeld = false;

  /// 站好时读到的是躺着的，从第几秒起
  double? _lying;

  bool get complete => done.length == ImuStep.values.length;

  /// 下一个该做的。站好、前以后，剩下的先做哪边都行，这里只是挑一个来说
  ImuStep? get next {
    for (final s in ImuStep.values) {
      if (!done.contains(s)) return s;
    }
    return null;
  }

  bool get _sure => _met || done.contains(ImuStep.fwd);
  bool get _blind => !trust && !_sure;

  /// 正在数的这一段作废：断了、它自己动了。做好的几步留着
  void restartStep() {
    if (!done.contains(ImuStep.still)) buf.remove(ImuStep.still);
    _seg = [];
    progress = 0;
    holding = null;
    cue = ImuCue.none;
    _wrongHeld = false;
    _lying = null;
  }

  /// 后端说这几步要重做
  void redo(Iterable<ImuStep> steps) {
    done.removeAll(steps);
    steps.forEach(buf.remove);
    if (!done.contains(ImuStep.still)) g0 = null;
    // 「前」是照头一下定的，那一下不算了就要重新定
    if (!trust && !done.contains(ImuStep.fwd)) _met = false;
    _last = null;
    seen = _wrongAt = null;
    wrongs = 0;
    restartStep();
  }

  /// [t]：这个读数是它的第几秒（它自己的钟）；[g]：重力朝哪
  ImuEvent? feed(double t, V3 g) {
    final u = unitOf(g);
    if (complete || u == null || !t.isFinite) return null;
    final joins = _joins(_last, t);
    if (joins == null) return null;
    if (!joins) {
      restartStep();
      if (t < _last!) _t0 = null;
    }
    _last = t;
    final s = ImuSample(double.parse((t - (_t0 ??= t)).toStringAsFixed(3)), [for (final x in u) double.parse(x.toStringAsFixed(6))]);
    return done.contains(ImuStep.still) ? _lean(s) : _still(s);
  }

  ImuEvent? _still(ImuSample s) {
    final b = buf.putIfAbsent(ImuStep.still, () => [])..add(s);
    final gs = [for (final x in b) x.g], down = trimmedMeanDir(gs);
    if (down == null || spreadP90(gs, down) > ImuRules.stillSpread) {
      b
        ..clear()
        ..add(s);
      cue = ImuCue.moving;
    } else if (trust && angleDeg(down, const [0, 0, -1]) > ImuRules.standMax) {
      b.clear();
      progress = 0;
      cue = ImuCue.level;
      if (s.t - (_lying ??= s.t) < ImuRules.lyingS) return null;
      seen = ImuStep.still;
      wrongs = 2;
      return ImuEvent.wrong;
    } else {
      _lying = null;
    }
    progress = _part(b.last.t - b.first.t, ImuRules.stillS, b.length, ImuRules.stillMinN);
    if (progress > 0.3) cue = ImuCue.none;
    if (progress < 1) return null;
    g0 = down;
    return _add(ImuStep.still);
  }

  /// 时间和个数都要够，才算数满
  static double _part(double s, double needS, int n, int needN) => math.min(1, math.min((s + 1e-6) / needS, n / needN));

  ImuEvent? _lean(ImuSample s) {
    final g0 = this.g0!;
    _seg.add(s);
    if (_seg.length > ImuRules.maxN) _seg.removeRange(0, _seg.length - ImuRules.maxN);
    final gs = [for (final x in _seg) x.g];
    final flat = findRef(gs, g0, gs.length), live = tiltOf(flat ?? g0, s.g, _ahead);
    tilt = live.tilt;
    dir = _blind ? null : live.dir;
    progress = 0;
    final was = holding;
    holding = null;
    // 停住的那一段、它之前最后一次端平：和后端数的是同一段
    final hold = findHold(gs), base = findRef(gs, g0, hold.first) ?? g0;
    final held = [for (final i in hold) gs[i]], now = _judge(base, held, was);
    // 上一边做完还没放平，或者端着在晃：歪哪边都不算。刚站好、还在桌上的头几个读数不催
    if (flat == null) {
      if (now.cue == ImuCue.tooFar) {
        cue = ImuCue.tooFar;
      } else if (now.cue != ImuCue.none || gs.length >= ImuRules.holdMinN) {
        cue = ImuCue.level;
      }
      return null;
    }
    final part = _part(_seg[hold.last].t - _seg[hold.first].t, ImuRules.holdS, hold.length, ImuRules.holdMinN);
    if (now.cue == ImuCue.hold) {
      progress = part;
      holding = now.to;
      if (part >= 1) {
        if (_blind) _ahead = _level(_sub(meanDir(held)!, base), _scale(base, -1))!;
        buf[now.to] = List.of(_seg);
        return _add(now.to);
      }
    }
    if (!_fits(ImuCue.wrong, now) && !_fits(ImuCue.skew, now)) _wrongHeld = false; // 离开错的那边了，再歪错算下一回

    // 该说什么。停稳了：照正在数的那一段说，免得叫人停住、那一段却没在数。手在晃：看最近这一小会儿大概在哪儿。
    // 还在动：先前说的还对得上就留着，免得一闪一闪；对不上了看最近 2 秒，刚离开端平时那 2 秒还是平的，不会抢着说
    final near = _recent(ImuRules.nearS), still = near.length >= 4 && spreadDeg(near) <= ImuRules.waver;
    if (still || cue == ImuCue.none || !_fits(cue, now)) {
      final counted = hold.length >= 3 && (still || now.tilt >= ImuRules.tiltGo);
      _show(counted ? now : _judge(base, still ? near : _recent(ImuRules.farS), was));
      if (!still && !_fits(cue, now)) cue = ImuCue.none;
    }
    // 头一下停稳了却不是往前，算歪错一次。停在斜里的也算：IMU 装斜了的话，怎么对正都读到斜的
    final off = cue == ImuCue.wrong || cue == ImuCue.skew && !_sure;
    if (!off || now.cue != cue || now.tilt < ImuRules.tiltGo || part < 1 || _wrongHeld) return null;
    _wrongHeld = true;
    seen = _nearest(now.dir!, const [ImuStep.back, ImuStep.left, ImuStep.right]);
    wrongs = seen == _wrongAt ? wrongs + 1 : 1; // 两次歪的不是同一边，是人没做准，不是它记错
    _wrongAt = seen;
    return ImuEvent.wrong;
  }

  List<V3> _recent(double seconds) => [
    for (final x in _seg)
      if (_seg.last.t - x.t <= seconds) x.g,
  ];

  /// 停在 [gs] 这儿的话该说什么。头一下只收「前」，以后没做过的几边都收。[was]：刚才正数着哪边
  _Spot _judge(V3 base, List<V3> gs, ImuStep? was) {
    final g = meanDir(gs) ?? gs.last, at = tiltOf(base, g, _ahead), d = at.dir;
    var to = ImuStep.fwd, off = _blind ? 0.0 : 180.0;
    if (!_blind && d != null) {
      for (final s in _sure ? ImuStep.leans : const [ImuStep.fwd]) {
        if (done.contains(s) || dirDiff(d, s.dir) >= off) continue;
        to = s;
        off = dirDiff(d, s.dir);
      }
    }
    final ImuCue cue;
    if (at.tilt > ImuRules.tiltMax) {
      cue = ImuCue.tooFar;
    } else if (d == null && !_blind || at.tilt <= ImuRules.level || angleDeg(g0!, g) <= ImuRules.level) {
      cue = ImuCue.none; // 端着，等它歪
    } else if (off <= 90 - ImuRules.dirMax) {
      final go = to == was ? ImuRules.tiltGo - ImuRules.tiltSlack : ImuRules.tiltGo;
      cue = at.tilt < go ? ImuCue.more : (off > ImuRules.dirMax ? ImuCue.skew : ImuCue.hold);
    } else {
      cue = at.tilt < ImuRules.wrongGo ? ImuCue.level : (_sure ? ImuCue.again : ImuCue.wrong);
    }
    return (cue: cue, tilt: at.tilt, dir: d, to: to, off: off);
  }

  /// 它到了 [at] 这儿，[c] 这句话还对得上吗。比下判断时松一点（5°、10°），免得在边上来回换
  static bool _fits(ImuCue c, _Spot at) {
    final out = at.cue != ImuCue.none, here = at.off <= 65, there = at.off >= 45;
    return switch (c) {
      ImuCue.none => true,
      ImuCue.more => !out || here && at.tilt <= ImuRules.tiltGo + 5,
      ImuCue.tooFar => at.tilt >= ImuRules.tiltMax - 5,
      ImuCue.wrong || ImuCue.again => out && there,
      ImuCue.level => out && there && at.tilt <= ImuRules.wrongGo + 5,
      _ => out && here && at.tilt >= ImuRules.tiltGo - 5 && at.tilt <= ImuRules.tiltMax + 5,
    };
  }

  void _show(_Spot at) {
    cue = at.cue;
    if (cue == ImuCue.wrong || cue == ImuCue.again) seen = _nearest(at.dir!, ImuStep.leans);
  }

  static ImuStep _nearest(double d, List<ImuStep> of) => of.reduce((a, b) => dirDiff(d, b.dir) < dirDiff(d, a.dir) ? b : a);

  ImuEvent _add(ImuStep s) {
    done.add(s);
    if (s == ImuStep.fwd) _met = true;
    _seg = [];
    progress = 0;
    holding = null;
    cue = ImuCue.none;
    seen = _wrongAt = null;
    wrongs = 0;
    _wrongHeld = false;
    return complete ? ImuEvent.all : ImuEvent.step;
  }

  /// 交给后端算的：平铺一列，每个写着是哪一步的
  List<Map<String, dynamic>> payload() => [
    for (final s in ImuStep.values)
      for (final x in buf[s] ?? const <ImuSample>[]) {'step': s.key, 't': x.t, 'g': x.g},
  ];
}

// ---------- 两种装法差多少
/// 四元数 w x y z
typedef Quat = List<double>;

Quat _qMul(Quat a, Quat b) => [
  a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
  a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
  a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1],
  a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0],
];
Quat _qInv(Quat q) => [q[0], -q[1], -q[2], -q[3]];
V3 _turn(Quat q, V3 v) => _qMul(_qMul(q, [0, ...v]), _qInv(q)).sublist(1);
Quat _qUnit(Quat q) {
  final n = math.sqrt(q.fold(0.0, (a, x) => a + x * x));
  return [for (final x in q) x / n];
}

/// [pitch] 前后（+ 往前）、[roll] 左右（+ 往左）、[yaw] 朝向（+ 往左）、[total] 一共。
/// [stand]：站着时读到歪几度；歪得多就是换了一面装，朝向没法比
typedef Apart = ({double total, double pitch, double roll, double yaw, double stand});

/// 新装法 [got] 和 [want]（四元数，芯片 → 身体）差几度。拆法、正负号和后端的 parts 一样
Apart apart(Quat got, Quat want) {
  const deg = 180 / math.pi;
  final r = _qMul(_qUnit(got), _qInv(_qUnit(want))), g0 = _turn(_qInv(r), const [0, 0, -1]), up = _scale(g0, -1);
  final a = _level(const [1, 0, 0], up), b = _turn(_qInv(r), const [1, 0, 0]);
  return (
    total: 2 * math.acos(math.min(1, r[0].abs())) * deg,
    pitch: math.atan2(g0[0], -g0[2]) * deg,
    roll: math.atan2(g0[1], -g0[2]) * deg,
    yaw: a == null ? 0 : math.atan2(_dot(_cross(a, b), up), _dot(a, b)) * deg,
    stand: angleDeg(g0, const [0, 0, -1]),
  );
}

/// 状态帧里的重力读数能不能用：太旧的、主程序不在的、IMU 没了或者冻住的都不要。[t] 是它自己的钟（秒）
({double t, V3 g})? gravityOf(Map<String, dynamic> st) {
  // 冻住时时间照走、数不变，看着像站得特别稳。标定模式不看这一项，网页也是（那时数从总线来，它管不着）
  final imu = st['imu'];
  if (st['mode'] != 'commissioning' && imu is Map && (imu['status'] == 'missing' || imu['status'] == 'frozen')) return null;
  final g = st['gravity'], age = st['joints_age_ms'], ns = st['state_t_ns'];
  if (g is! List || g.length != 3 || g.any((x) => x is! num || !x.isFinite)) return null;
  if (age is! num || age >= 1000 || st['robotd_ok'] == false || ns is! num) return null;
  return (t: ns / 1e9, g: [for (final x in g) (x as num).toDouble()]);
}
