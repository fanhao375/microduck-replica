import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:fanduck/robot/imu_wizard.dart';
import 'package:flutter_test/flutter_test.dart';

// 校准 IMU 的圆盘怎么数。没有真机：读数是合成的，一只手拿着它端平、歪、停、放平，带手抖、带噪声。
// 「交给后端算」那一组把做完的读数写到 out/imu_cross.json，再叫 out/cross.py 用真的 imu_calib.py 算；没有那个脚本就跳过。
// 单独重算：python3 -I out/cross.py

// ---------------- 转动（四元数 w x y z，和后端一个写法） ----------------

typedef Quat = List<double>;

Quat qMul(Quat a, Quat b) => [
  a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
  a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
  a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1],
  a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0],
];
Quat qInv(Quat q) => [q[0], -q[1], -q[2], -q[3]];
V3 qTurn(Quat q, V3 v) => qMul(qMul(q, [0, ...v]), qInv(q)).sublist(1);

double rad(double d) => d * math.pi / 180;

/// 绕 [axis] 转几度
Quat turn(V3 axis, double deg) => [math.cos(rad(deg) / 2), for (final x in unitOf(axis)!) x * math.sin(rad(deg) / 2)];
Quat rpy(double roll, double pitch, double yaw) => qMul(qMul(turn([0, 0, 1], yaw), turn([0, 1, 0], pitch)), turn([1, 0, 0], roll));
V3 cross(V3 a, V3 b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
double dot(V3 a, V3 b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/// 从站直歪 [tilt] 度、往 [dir] 那边时，重力在它身上指哪（0 前、90 左、180 后、-90 右）
V3 bodyG(double tilt, double dir) => [math.sin(rad(tilt)) * math.cos(rad(dir)), math.sin(rad(tilt)) * math.sin(rad(dir)), -math.cos(rad(tilt))];

const tilts = ImuStep.leans;

/// 还没做的
List<ImuStep> todo(DialRun run) => [for (final s in ImuStep.values) if (!run.done.contains(s)) s];

// ---------------- 拿着它的手 ----------------

/// 喂进去一个读数以后它说了什么
typedef Said = ({double t, ImuEvent? event, ImuCue cue, ImuStep? seen, double progress});

/// 歪了多少用两个数记：往前几度 [x]、往左几度 [y]，都从它站好时算。每个动作出一串读数，喂给 [run]
class Hand {
  Hand({DialRun? run, this.hz = 10, this.shake = 0, this.noise = 0.0015, this.mount = const [1, 0, 0, 0], int seed = 1})
    : run = run ?? DialRun(),
      _rnd = math.Random(seed) {
    _waves = [for (var i = 0; i < 6; i++) (0.3 + 3.7 * _rnd.nextDouble(), 2 * math.pi * _rnd.nextDouble(), 2 * math.pi * _rnd.nextDouble())];
  }

  final DialRun run;
  final double hz, noise;

  /// 手抖：两个方向各平均抖几度。站在桌上、没人碰的时候不抖
  final double shake;

  /// IMU 装歪了多少：读数 = 真的重力反过来转这么多（读数系 → 机身系，和后端的 correction 一个意思）
  final Quat mount;
  final math.Random _rnd;
  late final List<(double, double, double)> _waves;

  double t = 1000, x = 0, y = 0;
  bool inHand = false;

  /// 哪一步出的什么事
  final List<(ImuStep, ImuEvent)> events = [];

  double _gauss() => math.sqrt(-2 * math.log(1 - _rnd.nextDouble())) * math.cos(2 * math.pi * _rnd.nextDouble());

  /// 这一刻的读数。不往前走时间
  V3 read() {
    var a = x, b = y;
    if (inHand) {
      for (final (f, p, q) in _waves) {
        a += shake * math.sin(2 * math.pi * f * t + p) / math.sqrt(3);
        b += shake * math.sin(2 * math.pi * f * t + q) / math.sqrt(3);
      }
    }
    final g = qTurn(qInv(mount), bodyG(math.sqrt(a * a + b * b), math.atan2(b, a) * 180 / math.pi));
    return [for (final v in g) v + noise * _gauss()];
  }

  Said send() {
    final was = {...run.done}, e = run.feed(t, read());
    if (e != null) events.add((run.done.difference(was).firstOrNull ?? run.next!, e));
    t += 1 / hz;
    return (t: t, event: e, cue: run.cue, seen: run.seen, progress: run.progress);
  }

  List<Said> _for(double s, void Function(double k) move) {
    final n = (s * hz).round();
    return [
      for (var i = 1; i <= n; i++) ...[
        () {
          move(i / n);
          return send();
        }(),
      ],
    ];
  }

  /// 停着
  List<Said> hold(double s) => _for(s, (_) {});

  /// 挪过去：先慢后快再慢。[even]：一样快
  List<Said> to(double tilt, double dir, {double s = 0.8, (double, double) from = (0, 0), bool even = false}) {
    final x0 = x, y0 = y, x1 = from.$1 + tilt * math.cos(rad(dir)), y1 = from.$2 + tilt * math.sin(rad(dir));
    return _for(s, (u) {
      final k = even ? u : u * u * u * (10 - 15 * u + 6 * u * u);
      x = x0 + (x1 - x0) * k;
      y = y0 + (y1 - y0) * k;
    });
  }

  /// 歪着来回晃：[amp] 度，每秒 [f] 下
  List<Said> sway(double tilt, double dir, double amp, double f, double s) {
    final t0 = t;
    return _for(s, (_) {
      final w = tilt + amp * math.sin(2 * math.pi * f * (t - t0));
      x = w * math.cos(rad(dir));
      y = w * math.sin(rad(dir));
    });
  }

  /// 站在桌上，没人碰
  List<Said> stand([double s = 3.4]) {
    x = y = 0;
    inHand = false;
    final r = hold(s);
    inHand = true;
    return r;
  }

  /// 做一步：放平停一下，再歪、停住。[level]：手里端平时离真的平差多少
  List<Said> act(ImuStep k, {double tilt = 15, double hold = 1.3, double move = 0.8, double flat = 0.8, double skew = 0, (double, double) level = (0, 0)}) => [
    ...to(0, 0, from: level),
    ...this.hold(flat),
    ...to(tilt, k.dir + skew, s: move, from: level),
    ...this.hold(hold),
  ];
}

/// 开始 [after] 秒以后都说过哪些提示
Set<ImuCue> said(List<Said> l, {double after = 0}) => {
  for (final s in l)
    if (s.t > l.first.t + after) s.cue,
};
List<ImuEvent> eventsOf(List<Said> l) => [for (final s in l) ?s.event];

/// 只剩 [want] 这一边没做：站好了、手里端着，等着歪它
Hand ready({ImuStep want = ImuStep.fwd, double hz = 10, double shake = 0.1, Quat mount = const [1, 0, 0, 0], int seed = 1}) {
  final run = DialRun()
    ..done.addAll(ImuStep.values)
    ..redo([ImuStep.still, want]);
  final h = Hand(run: run, hz: hz, shake: shake, mount: mount, seed: seed);
  h.stand();
  expect(h.run.next, want);
  h.hold(1.2);
  return h;
}

/// 芯片轴和机身轴对齐的装法，一共 24 种；头一种是装对的
final mounts = <Quat>[
  for (final up in <Quat>[
    rpy(0, 0, 0),
    rpy(180, 0, 0),
    rpy(90, 0, 0),
    rpy(-90, 0, 0),
    rpy(0, 90, 0),
    rpy(0, -90, 0),
  ])
    for (final yaw in [0.0, 90.0, 180.0, -90.0]) qMul(turn([0, 0, 1], yaw), up),
];

const allDone = [
  (ImuStep.still, ImuEvent.step),
  (ImuStep.fwd, ImuEvent.step),
  (ImuStep.back, ImuEvent.step),
  (ImuStep.left, ImuEvent.step),
  (ImuStep.right, ImuEvent.all),
];

void main() {
  group('前后左右', () {
    // 不用 bodyG 的式子：真的把它转过去，看哪一点变低，再算重力在它身上指哪
    final low = <ImuStep, V3>{
      ImuStep.fwd: [1, 0, 0], // 嘴
      ImuStep.back: [-1, 0, 0], // 尾巴
      ImuStep.left: [0, 1, 0], // 它自己的左翅膀
      ImuStep.right: [0, -1, 0],
    };
    low.forEach((step, point) {
      test('它${step.name}边低下去 15°，读到的就是往${step.name}', () {
        final pose = turn(cross([0, 0, 1], point), 15); // 机身 → 世界
        expect(qTurn(pose, point)[2], closeTo(-math.sin(rad(15)), 1e-9), reason: '这一点真的低下去了');
        final at = tiltOf(const [0, 0, -1], qTurn(qInv(pose), [0, 0, -1]));
        expect(at.tilt, closeTo(15, 1e-6));
        expect(dirDiff(at.dir!, step.dir), closeTo(0, 1e-6));
      });
    });

    test('往左歪：站在它后面看是左边低，站在它对面看是右边低', () {
      final pose = turn(cross([0, 0, 1], low[ImuStep.left]!), 15);
      final wing = qTurn(pose, low[ImuStep.left]!);
      V3 leftHand(V3 facing) => cross([0, 0, 1], facing);
      expect(dot(wing, leftHand([1, 0, 0])), greaterThan(0.9), reason: '在后面，跟它朝一个方向');
      expect(dot(wing, leftHand([-1, 0, 0])), lessThan(-0.9), reason: '在对面');
      expect(tiltOf(const [0, 0, -1], qTurn(qInv(pose), [0, 0, -1])).dir, closeTo(90, 1e-6));
    });

    test('量角度不看长度：重力没化成 1 也一样', () {
      expect(angleDeg([0, 0, -0.98], [0, 0, -1.02]), closeTo(0, 1e-9));
      expect(angleDeg([0, 0, -9.8], bodyG(15, 30)), closeTo(15, 1e-9));
      expect(tiltOf([0, 0, -0.97], [for (final v in bodyG(15, 90)) v * 1.03]).tilt, closeTo(15, 1e-9));
      expect(dirDiff(-170, 170), closeTo(20, 1e-9));
    });
  });

  group('正常做', () {
    for (final hz in [10.0, 5.0]) {
      test('一秒 ${hz.toInt()} 个读数：五步按顺序做完', () {
        final h = Hand(hz: hz, shake: 0.2);
        final still = h.stand();
        for (var i = 1; i < still.length; i++) {
          if (still[i].event != null) break;
          expect(still[i].progress, greaterThan(still[i - 1].progress), reason: '站好的进度一直往上走');
        }
        for (final k in tilts) {
          expect(h.run.next, k);
          final l = h.act(k, flat: 1.2, hold: 1.7);
          expect(eventsOf(l), [k == ImuStep.right ? ImuEvent.all : ImuEvent.step], reason: k.key);
          final upTo = l.takeWhile((s) => s.event == null).toList();
          expect(upTo.last.cue, ImuCue.hold);
          expect(upTo.last.progress, inInclusiveRange(0.7, 0.999), reason: '没做完就不能是满的');
        }
        expect(h.events, allDone);
        expect(h.run.complete, true);
        expect(h.run.next, null);
        final p = h.run.payload();
        expect([for (final s in ImuStep.values) p.indexWhere((x) => x['step'] == s.key)], isNot(contains(-1)));
        expect(p.map((x) => x['step']).toSet().toList(), ['still', 'fwd', 'back', 'left', 'right']);
        for (var i = 1; i < p.length; i++) {
          expect(p[i]['t'], greaterThan(p[i - 1]['t']));
        }
        expect(h.run.feed(h.t, h.read()), null, reason: '做完了再来读数不管');
        expect(jsonDecode(jsonEncode(p)), p);
      });
    }

    // 每次停 1.2 秒，一秒 10 个读数
    for (final (name, tilt, move) in [('只歪 13°', 13.0, 0.8), ('歪到 28°', 28.0, 1.0), ('动作慢、2 秒才到位', 16.0, 2.0), ('动作快、半秒到位', 15.0, 0.5)]) {
      test('$name、每次停 1.2 秒，也做得完', () {
        for (var seed = 1; seed <= 20; seed++) {
          final h = Hand(shake: 0.2, seed: seed);
          h.stand();
          for (final k in tilts) {
            h.act(k, tilt: tilt, move: move, hold: 1.2, level: (0.5, -0.5));
          }
          expect(h.events, allDone, reason: '第 $seed 个人');
        }
      });
    }

    test('头一下是前，剩下的先做哪边都行：六种顺序都走得完，做的是哪边就记成哪边', () {
      for (final rest in const [
        [ImuStep.back, ImuStep.left, ImuStep.right],
        [ImuStep.back, ImuStep.right, ImuStep.left],
        [ImuStep.left, ImuStep.back, ImuStep.right],
        [ImuStep.left, ImuStep.right, ImuStep.back],
        [ImuStep.right, ImuStep.back, ImuStep.left],
        [ImuStep.right, ImuStep.left, ImuStep.back],
      ]) {
        for (var seed = 1; seed <= 5; seed++) {
          final h = Hand(shake: 0.2, seed: seed)..stand();
          for (final k in [ImuStep.fwd, ...rest]) {
            final l = h.act(k);
            expect(l.lastWhere((s) => s.progress > 0).cue, ImuCue.hold);
          }
          expect([for (final e in h.events) e.$1], [ImuStep.still, ImuStep.fwd, ...rest]);
          expect(h.events.last.$2, ImuEvent.all);
          for (final (k, b) in [for (final k in tilts) (k, h.run.buf[k]!)]) {
            expect(dirDiff(tiltOf(h.run.g0!, b.last.g).dir!, k.dir), lessThan(6), reason: '${k.key} 那一段停在 ${k.key} 那边');
          }
        }
      }
    });

    test('停着数的时候说得出是哪边；还没做完不算', () {
      final h = Hand(shake: 0.1)..stand();
      h.act(ImuStep.fwd);
      h.act(ImuStep.right, hold: 0.6);
      expect((h.run.holding, h.run.next, h.run.done.length), (ImuStep.right, ImuStep.back, 2));
      expect(h.run.progress, inInclusiveRange(0.3, 0.99));
      h.to(0, 0);
      expect((h.run.holding, h.run.progress), (null, 0));
    });

    test('提示不闪：一步里最多换四次', () {
      for (var seed = 1; seed <= 20; seed++) {
        final h = Hand(shake: 0.3, seed: seed);
        h.stand();
        for (final k in tilts) {
          final l = h.act(k, hold: 1.4).map((s) => s.cue).toList();
          var n = 0;
          for (var i = 1; i < l.length; i++) {
            if (l[i] != l[i - 1]) n++;
          }
          expect(n, lessThanOrEqualTo(4), reason: '第 $seed 个人 ${k.key} $l');
        }
      }
    });
  });

  group('做错了', () {
    test('往反方向歪：说歪错边、说是哪边，同一次只记一回', () {
      final h = ready();
      final l = [...h.to(16, 180), ...h.hold(3)];
      expect(eventsOf(l), [ImuEvent.wrong]);
      expect(said(l, after: 1.2), {ImuCue.wrong});
      expect((h.run.seen, h.run.wrongs, h.run.next), (ImuStep.back, 1, ImuStep.fwd));
      h.to(0, 0);
      expect(h.hold(1).last.cue, ImuCue.none);
      expect(eventsOf([...h.to(16, 180), ...h.hold(1.5)]), [ImuEvent.wrong], reason: '放平过，再歪错算第二回');
      expect(h.run.wrongs, 2);
      h.act(ImuStep.fwd);
      expect(h.run.complete, true);
      expect((h.run.seen, h.run.wrongs), (null, 0));
    });

    test('头一下往旁边歪：不收，说得出是哪边', () {
      for (final side in [90.0, -90.0]) {
        final h = Hand(shake: 0.1)..stand();
        h.hold(1);
        final l = [...h.to(16, side), ...h.hold(2)];
        expect(eventsOf(l), [ImuEvent.wrong]);
        expect(dirDiff(h.run.seen!.dir, side), 0);
        expect(h.run.done, {ImuStep.still});
      }
    });

    test('做过的又做一遍：说做过了，不算错，也不冲掉原来的', () {
      final h = Hand(shake: 0.1)..stand();
      h.act(ImuStep.fwd);
      h.act(ImuStep.left);
      final was = h.run.buf[ImuStep.fwd];
      final l = h.act(ImuStep.fwd, hold: 2.5);
      expect(eventsOf(l), isEmpty);
      expect(l.last.cue, ImuCue.again);
      expect((h.run.seen, h.run.wrongs), (ImuStep.fwd, 0));
      expect(h.run.buf[ImuStep.fwd], same(was));
      h.act(ImuStep.right);
      h.act(ImuStep.back);
      expect(h.run.complete, true);
    });

    test('斜着歪 45°：说歪斜了，不收。头一下的算歪错一次（可能是 IMU 装斜了），后面的不算', () {
      for (final want in tilts) {
        for (final side in [-52.0, -45.0, -38.0, 38.0, 45.0, 52.0]) {
          for (final hz in [10.0, 5.0]) {
            final h = ready(want: want, hz: hz);
            final l = [...h.to(16, want.dir + side), ...h.hold(4)];
            expect(eventsOf(l), want == ImuStep.fwd ? [ImuEvent.wrong] : isEmpty, reason: '${want.key} $side');
            expect(said(l, after: 2.5), {ImuCue.skew}, reason: '${want.key} $side');
            h.to(16, want.dir);
            h.hold(2);
            expect(h.run.complete, true, reason: '转正了就收');
          }
        }
      }
    });

    test('歪不够：一直说再歪一点，歪够了就收', () {
      for (final tilt in [7.0, 9.0, 11.0]) {
        final h = ready();
        final l = [...h.to(tilt, 0), ...h.hold(4)];
        expect(said(l, after: 1.8), {ImuCue.more}, reason: '$tilt');
        expect(eventsOf([...h.to(15, 0, s: 0.4), ...h.hold(1.2)]), [ImuEvent.all]);
      }
    });

    test('正好停在 12° 边上：叫人停住就一定在数，不会干等', () {
      for (final hz in [10.0, 5.0]) {
        for (var tilt = 11.6; tilt < 12.5; tilt += 0.1) {
          for (var seed = 1; seed <= 5; seed++) {
            final h = ready(hz: hz, shake: 0.2, seed: seed);
            var idle = 0.0;
            for (final s in [...h.to(tilt, 0), ...h.hold(8)]) {
              idle = s.cue == ImuCue.hold && s.progress == 0 ? idle + 1 / hz : 0;
              expect(idle, lessThan(0.7), reason: '$hz 个一秒，停在 ${tilt.toStringAsFixed(1)}°，第 $seed 个人');
            }
          }
        }
      }
    });

    test('歪过头：说太多了，回来一点就收', () {
      final h = ready();
      expect(said([...h.to(36, 0), ...h.hold(3)], after: 1), {ImuCue.tooFar});
      expect(h.run.next, ImuStep.fwd);
      h.to(24, 0);
      expect(eventsOf(h.hold(1.3)), [ImuEvent.all]);
    });

    test('做完一步没端平就接着歪：叫先端平，端平停一下就好', () {
      final h = ready();
      h.run.redo([ImuStep.fwd, ImuStep.back]);
      h.act(ImuStep.fwd);
      expect(h.run.next, ImuStep.back);
      final l = [...h.to(16, 180, s: 0.9), ...h.hold(3)];
      expect(eventsOf(l), isEmpty);
      expect(said(l), {ImuCue.level});
      h.to(0, 0);
      final flat = h.hold(1);
      expect(flat.last.cue, ImuCue.none, reason: '端平记下了，可以歪了');
      expect(flat.first.cue, ImuCue.level, reason: '还没记下就不能叫人歪');
      expect(eventsOf([...h.to(16, 180), ...h.hold(1.2)]), [ImuEvent.all]);
    });

    test('往错的那边歪得又不够：不能叫人再歪一点', () {
      for (final (tilt, cue) in [(6.5, ImuCue.level), (10.0, ImuCue.wrong)]) {
        for (final dir in [180.0, 90.0, -90.0]) {
          final h = ready();
          final l = [...h.to(tilt, dir), ...h.hold(4)];
          expect(said(l, after: 1.8), {cue}, reason: '往 $dir 歪 $tilt°');
          expect(h.run.wrongs, 0, reason: '没歪够，不记次数');
        }
      }
    });

    test('歪错边以后直接换到对的那边、还不够：改说再歪一点', () {
      for (final hz in [10.0, 5.0]) {
        final h = ready(hz: hz);
        h.to(16, 180);
        expect(eventsOf(h.hold(2)), [ImuEvent.wrong]);
        h.to(10, 0, s: 0.5);
        expect(said(h.hold(4), after: 1.8), {ImuCue.more});
        expect(eventsOf([...h.to(15, 0, s: 0.4), ...h.hold(2)]), [ImuEvent.all]);
      }
    });

    test('从来没往要的那边歪过，就绝不会收', () {
      for (var seed = 1; seed <= 150; seed++) {
        final r = math.Random(seed), want = tilts[seed % 4], h = ready(want: want, hz: seed.isEven ? 10 : 5, shake: 0.8 * r.nextDouble(), seed: seed);
        for (var i = 0; i < 12; i++) {
          h.to(34 * r.nextDouble(), want.dir + 50 + 260 * r.nextDouble(), s: 0.3 + 3 * r.nextDouble());
          h.hold(3 * r.nextDouble());
          if (r.nextBool()) h.to(0, 0, s: 0.3 + r.nextDouble());
          if (r.nextBool()) h.hold(1.5 * r.nextDouble());
        }
        expect(h.run.next, want, reason: '第 $seed 个人');
      }
    });
  });

  group('IMU 装转了', () {
    test('转了 90° 或 180° 的 23 种装法：一直照叫的低头，一步都不算成', () {
      var right = 0;
      for (final m in mounts) {
        for (var seed = 1; seed <= 3; seed++) {
          final h = Hand(mount: m, shake: 0.3, seed: seed)..stand(4);
          for (var i = 0; i < 4 && !h.run.done.contains(ImuStep.fwd); i++) {
            h.act(ImuStep.fwd, hold: 1.6);
          }
          if ((m[0].abs() - 1).abs() < 1e-9) {
            right++;
            expect(h.run.done, {ImuStep.still, ImuStep.fwd});
          } else {
            expect(h.run.done.difference({ImuStep.still}), isEmpty, reason: '$m');
          }
        }
      }
      expect(right, 3);
    });

    test('重新认方向：24 种装法都走得完，做的是哪边就记成哪边', () {
      for (final m in mounts) {
        for (final rest in const [
          [ImuStep.back, ImuStep.left, ImuStep.right],
          [ImuStep.right, ImuStep.left, ImuStep.back],
        ]) {
          final h = Hand(run: DialRun(trust: false), mount: m, shake: 0.3)..stand();
          h.hold(0.8);
          h.to(16, 5);
          expect((h.run.dir, h.run.tilt > 12), (null, true), reason: '还不知道哪边是前，只说得出歪了多少');
          h.hold(1.3);
          for (final k in rest) {
            h.act(k, skew: 4);
          }
          expect([for (final e in h.events) e.$1], [ImuStep.still, ImuStep.fwd, ...rest], reason: '$m');
        }
      }
    });

    test('重新认方向时「前」要重做：重新照那一下定，不沿用做歪的', () {
      final h = Hand(run: DialRun(trust: false), mount: rpy(0, 0, 90), shake: 0.1)..stand();
      h.act(ImuStep.fwd, skew: 30);
      h.act(ImuStep.back);
      h.run.redo([ImuStep.fwd]);
      h.act(ImuStep.fwd);
      h.hold(1);
      h.to(16, 90);
      h.hold(0.5);
      expect(dirDiff(h.run.dir!, 90), lessThan(6));
    });

    test('绕竖直的轴转了 90°：往前歪读成往旁边；转了 180°：读成往后。连着错两回就看得出来', () {
      for (final (yaw, seen) in [(90.0, ImuStep.right), (-90.0, ImuStep.left), (180.0, ImuStep.back)]) {
        final h = Hand(mount: rpy(0, 0, yaw), shake: 0.2);
        h.stand();
        h.act(ImuStep.fwd, hold: 1.5);
        h.act(ImuStep.fwd, hold: 1.5);
        expect((h.run.wrongs, h.run.seen, h.run.next), (2, seen, ImuStep.fwd));
      }
    });

    test('头一下两次歪的不是同一边：是人没做准，不能说「两次都读到往后」', () {
      final h = Hand(shake: 0.2)..stand();
      h.act(ImuStep.left, hold: 1.5);
      expect((h.run.wrongs, h.run.seen), (1, ImuStep.left));
      h.act(ImuStep.back, hold: 1.5);
      expect((h.run.wrongs, h.run.seen), (1, ImuStep.back));
      h.act(ImuStep.back, hold: 1.5);
      expect((h.run.wrongs, h.run.seen, h.run.done.length), (2, ImuStep.back, 1));
    });

    test('IMU 装斜了 45°：往前倾总读到斜的，两次也停下问，不能一直叫人对正', () {
      for (final (yaw, seen) in [(45.0, ImuStep.right), (-45.0, ImuStep.left)]) {
        final h = Hand(mount: rpy(0, 0, yaw), shake: 0.2)..stand();
        expect(said(h.act(ImuStep.fwd, hold: 1.5), after: 1.7).contains(ImuCue.skew), true);
        h.act(ImuStep.fwd, hold: 1.5);
        expect((h.run.wrongs, h.run.seen, h.run.done.length), (2, seen, 1));
      }
    });

    test('平常的装法：正着装差 0°，转了半圈差 180°，斜了 30° 看得出 30°；换了一面装，站着就歪 90°', () {
      const h = 0.7071067811865476, usual = [h, 0.0, h, 0.0];
      expect(apart(usual, [-h, 0, -h, 0]).total, closeTo(0, .01), reason: '整个取负是同一个方向');
      for (final yaw in [0.0, 30.0, -30.0, 180.0]) {
        final a = apart(qMul(rpy(0, 0, yaw), usual), usual);
        expect([a.total, a.yaw.abs(), a.stand], [closeTo(yaw.abs(), .01), closeTo(yaw.abs(), .01), closeTo(0, .01)]);
      }
      expect(apart(usual, const [1.0, 0.0, 0.0, 0.0]).stand, closeTo(90, .01), reason: 'LSM6DSV16X 出厂存的是芯片自己的轴');
    });

    test('站好时读到的是躺着、倒着：不往下走，叫先放平', () {
      for (final g in <V3>[
        [0, 0, 1],
        [0, 1, 0],
        [-1, 0, 0],
        bodyG(50, 30),
      ]) {
        final fresh = DialRun(trust: false), run = DialRun();
        for (var i = 0; i < 35; i++) {
          fresh.feed(i / 10, g);
        }
        expect(fresh.done, {ImuStep.still}, reason: '重新认方向的：装成什么样都先认下来');
        for (var i = 0; i < 45; i++) {
          expect(run.feed(i / 10, g), null);
        }
        expect((run.next, run.cue, run.progress), (ImuStep.still, ImuCue.level, 0));
        for (var i = 45; i < 76; i++) {
          run.feed(i / 10, [0, 0, -1]);
        }
        expect(run.next, ImuStep.fwd, reason: '扶正了照常数');
      }
    });

    test('一直读到躺着的：过 5 秒就说，不让人干等；中间断过、扶正过的重新算', () {
      final run = DialRun();
      var i = 0;
      List<ImuEvent?> lie(int n) => [for (var k = 0; k < n; k++) run.feed(i++ / 10, [0, 0, 1])];
      expect(lie(45).nonNulls, isEmpty);
      for (var k = 0; k < 20; k++) {
        run.feed(i++ / 10, [0, 0, -1]);
      }
      expect(lie(45).nonNulls, isEmpty, reason: '中间扶正过');
      i += 30;
      expect(lie(45).nonNulls, isEmpty, reason: '中间断过');
      expect(lie(8).nonNulls.first, ImuEvent.wrong);
      expect((run.seen, run.wrongs, run.done.length), (ImuStep.still, 2, 0));
    });
  });

  group('读数有毛病', () {
    test('站好数到一半断 2 秒：重新数满 3 秒', () {
      final h = Hand();
      h.stand(2.5);
      h.t += 2;
      expect(eventsOf(h.stand(2.8)), isEmpty);
      expect(eventsOf(h.stand(0.5)), [ImuEvent.step]);
      expect(h.run.buf[ImuStep.still]!.length, 31);
    });

    test('停住数到一半断 2 秒：这一段重来、叫先端平，前面做好的不丢', () {
      final h = Hand(shake: 0.1);
      h.stand();
      h.act(ImuStep.fwd);
      final fwd = h.run.buf[ImuStep.fwd];
      final l = h.act(ImuStep.back, hold: 0.5);
      expect(l.last.cue, ImuCue.hold);
      h.t += 2;
      final after = h.hold(3);
      expect(eventsOf(after), isEmpty, reason: '断的时候动没动不知道');
      expect(said(after), {ImuCue.level});
      expect(h.run.buf[ImuStep.fwd], same(fwd));
      for (final k in tilts.skip(1)) {
        h.act(k);
      }
      expect(h.run.complete, true);
    });

    test('断不到 1 秒的接着数', () {
      final h = Hand();
      h.stand(1.5);
      h.t += 0.6;
      expect(eventsOf(h.stand(1.2)), [ImuEvent.step]);
    });

    test('同一个读数来好几遍，和来一遍一样', () {
      final a = Hand(shake: 0.3), b = DialRun(), c = DialRun();
      final seq = <(double, V3)>[];
      for (var i = 0; i < 34; i++) {
        seq.add((a.t, a.read()));
        a.t += 0.1;
      }
      a.inHand = true;
      for (final k in tilts) {
        for (final (tilt, n) in [(0.0, 12), (15.0, 15)]) {
          a.x = tilt * math.cos(rad(k.dir));
          a.y = tilt * math.sin(rad(k.dir));
          for (var i = 0; i < n; i++) {
            seq.add((a.t, a.read()));
            a.t += 0.1;
          }
        }
      }
      for (final (t, g) in seq) {
        b.feed(t, g);
        for (var i = 0; i < 3; i++) {
          c.feed(t, g);
        }
      }
      expect(b.complete, true);
      expect(jsonEncode(c.payload()), jsonEncode(b.payload()));
    });

    test('它的主程序卡住、一直推同一个读数：数不上去', () {
      final run = DialRun();
      for (var i = 0; i < 500; i++) {
        run.feed(7, [0, 0, -1]);
      }
      expect(run.next, ImuStep.still);
      expect(run.progress, lessThan(0.1));
    });

    test('晚到的旧读数不要', () {
      final run = DialRun();
      for (var i = 0; i < 20; i++) {
        run.feed(i / 10, [0, 0, -1]);
        run.feed(i / 10 - 0.5, bodyG(30, 0));
      }
      expect(run.cue, ImuCue.none);
      expect(run.buf[ImuStep.still]!.length, 20);
    });

    test('它重启了、钟从头走：正在数的重来，接着能做完，前面的不丢', () {
      final h = Hand(shake: 0.1);
      h.stand();
      h.act(ImuStep.fwd);
      h.act(ImuStep.back, hold: 0.4);
      h.t = 3;
      expect(h.hold(1).last.cue, ImuCue.level);
      for (final k in tilts.skip(1)) {
        h.act(k);
      }
      expect(h.run.complete, true);

      final s = Hand()..stand(1.5);
      s.t = 2;
      expect(eventsOf(s.stand()), [ImuEvent.step], reason: '站好那一步也一样');
    });

    test('坏读数跳过去：不是数、无穷大、全是 0、时间不是数', () {
      final h = Hand(shake: 0.2);
      void junk() {
        for (final g in <V3>[
          [double.nan, 0, -1],
          [0, double.infinity, -1],
          [0, 0, 0],
        ]) {
          expect(h.run.feed(h.t - 0.05, g), null);
        }
        expect(h.run.feed(double.nan, [0, 0, -1]), null);
        expect(h.run.feed(double.infinity, [0, 0, -1]), null);
      }

      for (var i = 0; i < 34; i++) {
        junk();
        h.stand(0.1);
      }
      expect(h.run.next, ImuStep.fwd);
      for (final k in tilts) {
        for (final act in [() => h.to(0, 0), () => h.hold(0.8), () => h.to(15, k.dir), () => h.hold(1.3)]) {
          junk();
          act();
        }
      }
      expect(h.events, allDone);
      expect(h.run.payload().every((x) => (x['t'] as double).isFinite && (x['g'] as List<double>).every((v) => v.isFinite)), true);
    });

    test('一直是坏读数：不出错，也不往前走', () {
      final run = DialRun();
      for (var i = 0; i < 100; i++) {
        run.feed(i / 10, [double.nan, double.nan, double.nan]);
      }
      expect((run.next, run.progress, run.buf[ImuStep.still]), (ImuStep.still, 0, null));
    });

    test('夹着一两个乱跳的，不影响', () {
      final h = Hand(shake: 0.1);
      for (var i = 0; i < 40 && h.run.next == ImuStep.still; i++) {
        h.x = i % 13 == 6 ? 25 : 0;
        h.send();
      }
      expect(h.run.next, ImuStep.fwd);
      expect(angleDeg(h.run.g0!, const [0, 0, -1]), lessThan(0.3), reason: '乱跳的没把「正」拉偏');
      h.x = 0;
      h.hold(1);
      h.to(16, 0);
      final x = h.x;
      for (var i = 0; i < 14 && h.run.next == ImuStep.fwd; i++) {
        h.x = i == 5 ? -10 : x;
        h.send();
      }
      expect(h.run.next, ImuStep.back);
    });
  });

  group('补做', () {
    Hand finished() {
      final h = Hand(shake: 0.2)..stand();
      for (final k in tilts) {
        h.act(k);
      }
      expect(h.run.complete, true);
      return h;
    }

    test('后端说左右重做：只补这两步，别的原样留着', () {
      final h = finished(), run = h.run, kept = {for (final s in [ImuStep.still, ImuStep.fwd, ImuStep.back]) s: run.buf[s]}, g0 = run.g0;
      final old = run.buf[ImuStep.left];
      run.redo([ImuStep.right, ImuStep.left]);
      expect(run.complete, false);
      expect(todo(run), [ImuStep.left, ImuStep.right]);
      expect(run.payload().map((x) => x['step']).toSet(), {'still', 'fwd', 'back'});
      h.events.clear();
      h.act(ImuStep.left);
      h.act(ImuStep.right);
      expect(h.events, [(ImuStep.left, ImuEvent.step), (ImuStep.right, ImuEvent.all)]);
      kept.forEach((s, b) => expect(run.buf[s], same(b)));
      expect(run.g0, same(g0));
      expect(run.buf[ImuStep.left], isNot(same(old)));
      expect(run.payload().map((x) => x['step']).toSet().length, 5);
    });

    test('只重做站好：歪的四步留着', () {
      final h = finished(), fwd = h.run.buf[ImuStep.fwd];
      h.run.redo([ImuStep.still]);
      expect((h.run.next, h.run.g0), (ImuStep.still, null));
      expect(eventsOf(h.stand()), [ImuEvent.all]);
      expect(h.run.buf[ImuStep.fwd], same(fwd));
      expect(h.run.g0, isNotNull);
    });

    test('做到一半说前面的要重做：没做完的也还在', () {
      final h = Hand(shake: 0.1)..stand();
      h.act(ImuStep.fwd);
      h.act(ImuStep.back);
      h.run.redo([ImuStep.fwd]);
      expect(todo(h.run), [ImuStep.fwd, ImuStep.left, ImuStep.right]);
      for (final k in [ImuStep.fwd, ImuStep.left, ImuStep.right]) {
        h.act(k);
      }
      expect(h.run.complete, true);
    });

    test('这一步作废重来：站好时、停住时都行，做好的不丢', () {
      final h = Hand(shake: 0.1)..stand(2.5);
      h.run.restartStep();
      expect(h.run.progress, 0);
      expect(eventsOf(h.stand(2.8)), isEmpty, reason: '要重新数满');
      h.stand(0.5);
      h.act(ImuStep.fwd);
      final fwd = h.run.buf[ImuStep.fwd];
      h.act(ImuStep.back, hold: 0.6);
      h.run.restartStep();
      expect((h.run.next, h.run.cue, h.run.progress), (ImuStep.back, ImuCue.none, 0));
      expect(said(h.hold(2)), {ImuCue.level}, reason: '还歪着，要先放平');
      for (final k in tilts.skip(1)) {
        h.act(k);
      }
      expect(h.run.complete, true);
      expect(h.run.buf[ImuStep.fwd], same(fwd));
    });
  });

  group('不会一声不吭', () {
    test('端平到歪很慢（3、5、8 秒）：停在 15° 会说再歪一点，照做就收', () {
      for (final hz in [10.0, 5.0]) {
        for (final s in [3.0, 5.0, 8.0]) {
          for (final even in [true, false]) {
            final h = ready(hz: hz);
            h.to(15, 0, s: s, even: even);
            if (h.run.next != ImuStep.fwd) continue; // 路上就够了
            final l = h.hold(5);
            if (eventsOf(l).isEmpty) expect(said(l, after: 1.5), {ImuCue.more}, reason: '$hz 个一秒，$s 秒到位');
            if (h.run.next == ImuStep.fwd) h.to(18, 0, s: 0.5);
            h.hold(2);
            expect(h.run.complete, true, reason: '$hz 个一秒，$s 秒到位');
          }
        }
      }
    });

    test('手里端平时已经往前偏了 4°，再歪到 15°：也说再歪一点', () {
      final h = ready();
      h.to(4, 0);
      h.hold(1);
      h.to(15, 0);
      expect(said(h.hold(5), after: 1), {ImuCue.more});
      expect(h.run.tilt, closeTo(11, 0.5), reason: '写给人看的度数和判的是同一个：从端平那一下算');
      expect(eventsOf([...h.to(17.5, 0, s: 0.4), ...h.hold(1.2)]), [ImuEvent.all]);
    });

    test('放平放歪了：一直说端平，不会一会儿叫再歪一点、一会儿叫端平', () {
      for (final off in [6.0, 8.0, 10.0]) {
        final h = ready();
        h.run.redo([ImuStep.fwd, ImuStep.back]);
        h.act(ImuStep.fwd);
        final l = <Said>[];
        for (var i = 0; i < 3; i++) {
          l.addAll([...h.to(off, 180), ...h.hold(3), ...h.to(18, 180), ...h.hold(2)]);
        }
        expect(eventsOf(l), isEmpty);
        expect(said(l), {ImuCue.level}, reason: '偏了 $off°');
        h.to(off, 180);
        h.hold(0.5);
        expect(h.run.tilt, closeTo(off, 0.6), reason: '还差几度、往哪边，界面写得出来');
        expect(dirDiff(h.run.dir!, 180), lessThan(5));
      }
    });

    test('端着在晃、平不下来：说端平', () {
      final h = ready();
      h.run.redo([ImuStep.fwd, ImuStep.back]);
      h.act(ImuStep.fwd);
      h.to(0, 0);
      expect(said(h.sway(0, 0, 7, 0.9, 6)), {ImuCue.level});
      h.to(0, 0);
      expect(h.hold(1).last.cue, ImuCue.none);
    });

    test('歪着来回晃：对的那边说停住，不够说再歪一点，错的那边说歪错边', () {
      for (final hz in [10.0, 5.0]) {
        for (final f in [0.7, 1.3, 2.3]) {
          for (final (tilt, dir, cue) in [(18.0, 0.0, ImuCue.hold), (8.5, 0.0, ImuCue.more), (18.0, 90.0, ImuCue.wrong), (18.0, 45.0, ImuCue.skew)]) {
            final h = ready(hz: hz);
            h.to(tilt, dir);
            final l = h.sway(tilt, dir, 3, f, 12);
            if (eventsOf(l).contains(ImuEvent.all)) continue; // 晃着也碰巧数满了
            final late = l.where((s) => s.t > l.first.t + 2).toList();
            final n = late.where((s) => s.cue == cue).length / late.length;
            expect(n, greaterThan(0.75), reason: '$hz 个一秒，歪 $tilt° 往 $dir，一秒晃 $f 下：$cue 只占 ${(n * 100).round()}%');
          }
        }
      }
    });

    test('停在哪儿都有话说，说的也对', () {
      // 差几度方向、歪了几度 → 该说什么。null：该收
      ImuCue? should(double off, double tilt) {
        if (tilt > 30) return ImuCue.tooFar;
        if (tilt < 5) return ImuCue.none;
        if (off <= 35) return tilt < 12 ? ImuCue.more : null;
        if (off <= 55) return tilt < 12 ? ImuCue.more : ImuCue.skew;
        return tilt < 8 ? ImuCue.level : ImuCue.wrong; // 不是头一下的：做过了
      }

      for (final want in tilts) {
        for (final hz in [10.0, 5.0]) {
          for (final off in [0.0, 20.0, -20.0, 30.0, 45.0, -45.0, 62.0, -62.0, 90.0, -90.0, 118.0, 135.0, -160.0, 180.0]) {
            for (final tilt in [3.0, 6.5, 10.0, 14.0, 22.0, 28.0, 33.0]) {
              final h = ready(want: want, hz: hz);
              final l = [...h.to(tilt, want.dir + off), ...h.hold(4)];
              var cue = should(off.abs(), tilt);
              final why = '${want.key} $hz 差 $off° 歪 $tilt°';
              if (cue == ImuCue.wrong && want != ImuStep.fwd) cue = ImuCue.again;
              if (cue == null) {
                expect(h.run.complete, true, reason: why);
                continue;
              }
              expect(h.run.next, want, reason: why);
              expect(said(l, after: 2.5), {cue}, reason: why);
              if (cue == ImuCue.wrong || cue == ImuCue.again) {
                expect(dirDiff(h.run.seen!.dir, want.dir + off), lessThanOrEqualTo(47), reason: why);
                expect(h.run.seen, isNot(want), reason: why);
              }
            }
          }
        }
      }
    });

    // 提示说什么就做什么。端平会偏、歪得有多有少、方向会斜、手会抖、有快有慢
    for (final (name, hz, bias, shake, slow) in [
      ('手稳', 10.0, 2.0, 0.2, 0.8),
      ('手抖', 10.0, 2.0, 0.9, 0.8),
      ('端不平', 10.0, 7.0, 0.2, 0.8),
      ('动作慢', 10.0, 3.0, 0.3, 4.0),
      ('手稳', 5.0, 2.0, 0.2, 0.8),
      ('动作慢、端不平', 5.0, 6.0, 0.4, 3.0),
    ]) {
      test('跟着提示做、剩下的随便挑，都走得完：$name、一秒 ${hz.toInt()} 个读数', () {
        for (var seed = 1; seed <= 40; seed++) {
          final (secs, quiet, at) = follow(seed, hz: hz, bias: bias, shake: shake, slow: slow);
          expect(at, null, reason: '第 $seed 个人 $secs 秒还停在 $at');
          expect(quiet, lessThan(slow + 2), reason: '第 $seed 个人歪着等了 $quiet 秒没人理');
        }
      });
    }
  });

  group('状态帧里的重力能不能用', () {
    Map<String, dynamic> frame([Map<String, dynamic> more = const {}]) => {
      't': 'state',
      'mode': 'motion',
      'gravity': [0.044, 0.016, -0.999],
      'joints_age_ms': 40,
      'state_t_ns': 12500000000,
      'robotd_ok': true,
      'imu': {'status': 'ok'},
      ...more,
    };

    test('正常的收，时间用它自己的钟', () {
      final r = gravityOf(frame())!;
      expect(r.t, 12.5);
      expect(r.g, [0.044, 0.016, -0.999]);
      expect(gravityOf(frame({'gravity': [0, 0, -1]}))!.g, [0.0, 0.0, -1.0], reason: '整数也行');
      expect(gravityOf(frame({'imu': null})), isNotNull);
      expect(gravityOf(frame({'imu': {'status': 'unverified'}})), isNotNull);
    });

    test('旧的、没有的、不成样的不收', () {
      for (final bad in <Map<String, dynamic>>[
        {'gravity': null},
        {'gravity': [0, 0]},
        {'gravity': ['0', 0, -1]},
        {'gravity': [double.nan, 0, -1]},
        {'joints_age_ms': null},
        {'joints_age_ms': 1000},
        {'state_t_ns': null},
        {'robotd_ok': false},
      ]) {
        expect(gravityOf(frame(bad)), null, reason: '$bad');
      }
    });

    test('IMU 冻住、没了：时间照走、数不变，不能当成站得稳；标定模式不看这一项', () {
      for (final s in ['frozen', 'missing']) {
        expect(gravityOf(frame({'imu': {'status': s}})), null);
        expect(gravityOf(frame({'imu': {'status': s}, 'mode': 'commissioning'})), isNotNull);
      }
    });
  });

  group('交给后端算', () {
    final dir = '${Directory.current.path}/out', script = File('$dir/cross.py');
    const old = [0.7071067811865476, 0.0, 0.7071067811865476, 0.0];
    final skip = script.existsSync() ? null : '没有 out/cross.py';

    test('各种装歪、各种手，做完的读数后端都收，算出来差不到 1°', () {
      final cases = <Map<String, dynamic>>[];
      void add(String group, Hand h, [List<double>? skews]) {
        expect(h.run.complete, true, reason: '$group 没做完，停在 ${h.run.next}（${h.run.cue}）');
        cases.add({'group': group, 'name': '${h.hz} 个一秒，手抖 ${h.shake}°', 'mount': h.mount, 'skews': ?skews, 'samples': h.run.payload()});
      }

      for (final (roll, pitch, yaw) in [
        (0.0, 0.0, 0.0),
        (4.0, 0.0, 0.0),
        (-3.0, 0.0, 0.0),
        (0.0, 4.0, 0.0),
        (0.0, -4.5, 0.0),
        (0.0, 0.0, 6.0),
        (0.0, 0.0, -9.0),
        (0.0, 0.0, 20.0),
        (2.0, -3.0, 4.0),
        (-1.5, 4.5, 3.0),
        (-6.0, 7.0, -12.0),
        (9.0, -8.0, 15.0),
      ]) {
        for (final hz in [10.0, 5.0]) {
          for (var seed = 1; seed <= 6; seed++) {
            final r = math.Random(seed * 100 + hz.toInt()), h = Hand(hz: hz, shake: 0.1 + 0.4 * r.nextDouble(), mount: rpy(roll, pitch, yaw), seed: seed);
            h.stand(3.6);
            for (final k in tilts) {
              for (var i = 0; i < 5 && h.run.next == k; i++) {
                h.act(k, tilt: 15 + 9 * r.nextDouble(), hold: 2.2, move: 0.6 + r.nextDouble(), flat: 1.6, level: (3 * r.nextDouble() - 1.5, 3 * r.nextDouble() - 1.5));
              }
            }
            add('$roll $pitch $yaw', h);
          }
        }
      }
      // 重新认方向：24 种装法，再各歪几度。头一下斜了几度，前就跟着偏几度，后端会拿四边平均
      for (final (i, m) in mounts.indexed) {
        final r = math.Random(i), h = Hand(run: DialRun(trust: false), shake: 0.2, mount: qMul(rpy(3 * r.nextDouble(), -3 * r.nextDouble(), 2), m), seed: i);
        h.stand(3.6);
        for (final k in [ImuStep.fwd, ...([...tilts.skip(1)]..shuffle(r))]) {
          for (var n = 0; n < 5 && !h.run.done.contains(k); n++) {
            h.act(k, tilt: 17, hold: 2);
          }
        }
        add('重新认方向（24 种装法）', h);
      }
      // 人歪得不正：每次斜几度
      for (var seed = 1; seed <= 12; seed++) {
        final r = math.Random(seed), h = Hand(shake: 0.3, mount: rpy(1, -2, 3), seed: seed), skews = [for (final _ in tilts) 10 * r.nextDouble() - 5];
        h.stand();
        for (final (i, k) in tilts.indexed) {
          for (var n = 0; n < 5 && h.run.next == k; n++) {
            h.act(k, tilt: 17, hold: 2, skew: skews[i]);
          }
        }
        add('手斜着歪几度', h, skews);
      }
      // 晃得厉害、夹着乱跳的读数：站好那一步最容易两边判得不一样
      for (var seed = 1; seed <= 40; seed++) {
        final r = math.Random(seed), h = Hand(shake: 0.2, seed: seed, noise: 0.004 + 0.008 * r.nextDouble());
        while (h.run.next == ImuStep.still && h.t < 1100) {
          h.x = 1.3 * math.sin(h.t * (1 + r.nextInt(2))) + (r.nextInt(12) == 0 ? 9 : 0);
          h.send();
        }
        h.inHand = true;
        for (final k in tilts) {
          for (var i = 0; i < 9 && h.run.next == k; i++) {
            h.act(k, tilt: 18, hold: 2.5);
          }
        }
        if (h.run.complete) add('站着在晃、有乱跳', h, [12]);
      }

      final r = math.Random(5), sums = <Map<String, dynamic>>[];
      for (var i = 0; i < 300; i++) {
        final h = Hand(shake: 1.6 * r.nextDouble(), seed: i)..inHand = true, gs = <V3>[], g0 = unitOf(bodyG(4 * r.nextDouble(), 360 * r.nextDouble()))!;
        for (final tilt in [3 * r.nextDouble(), 10 + 15 * r.nextDouble()]) {
          h.x = tilt * math.cos(i.toDouble());
          h.y = tilt * math.sin(i.toDouble());
          for (var n = 0; n < 6 + r.nextInt(20); n++) {
            gs.add([for (final v in unitOf(h.read())!) double.parse(v.toStringAsFixed(6))]);
            h.t += 0.1;
          }
        }
        final hold = findHold(gs), mean = trimmedMeanDir(gs)!, at = tiltOf(g0, gs.last);
        sums.add({'gs': gs, 'g0': g0, 'hold': hold, 'ref': findRef(gs, g0, hold.first), 'mean': mean, 'spread': spreadP90(gs, mean), 'tilt': [at.tilt, at.dir]});
      }

      File('$dir/imu_cross.json').writeAsStringSync(jsonEncode({'old_mount': old, 'cases': cases, 'math': sums}));
      final p = Process.runSync('python3', ['-I', script.path, '$dir/imu_cross.json']);
      print('${p.stdout}${p.stderr}');
      expect(p.exitCode, 0);
    }, skip: skip);

    test('两种装法差多少，拆成前后、左右、朝向：和后端的 parts 一样', () {
      for (final (roll, pitch, yaw) in [(4.0, -3.0, 7.0), (0.0, 0.0, 20.0), (-6.0, 7.0, -12.0), (1.0, 2.0, 170.0), (2.0, 0.0, -90.0)]) {
        final h = Hand(run: DialRun(trust: false), shake: 0.05, mount: rpy(roll, pitch, yaw))..stand();
        for (final k in tilts) {
          h.act(k, tilt: 18);
        }
        final f = File('$dir/imu_one.json')..writeAsStringSync(jsonEncode({'old_mount': old, 'samples': h.run.payload()}));
        final p = Process.runSync('python3', ['-I', script.path, '--solve', f.path]);
        expect(p.exitCode, 0, reason: '${p.stderr}');
        final r = jsonDecode(p.stdout as String) as Map<String, dynamic>, parts = r['parts'] as Map<String, dynamic>;
        final a = apart([for (final x in r['mount'] as List) (x as num).toDouble()], old);
        for (final (mine, key) in [(a.total, 'total'), (a.pitch, 'pitch'), (a.roll, 'roll'), (a.yaw, 'yaw'), (a.stand, 'stand_tilt')]) {
          expect(mine, closeTo(parts['${key}_deg'] as num, 0.02), reason: '$roll $pitch $yaw 的 $key');
        }
      }
    }, skip: skip);

    test('左边歪斜了 26°：后端说重做哪几步，补完就过', () {
      Map<String, dynamic> solve(DialRun run) {
        final f = File('$dir/imu_one.json')..writeAsStringSync(jsonEncode({'old_mount': old, 'samples': run.payload()}));
        final p = Process.runSync('python3', ['-I', script.path, '--solve', f.path]);
        expect(p.exitCode, 0, reason: '${p.stderr}');
        return jsonDecode(p.stdout as String) as Map<String, dynamic>;
      }

      final h = Hand(shake: 0.2, mount: rpy(1, 2, -3));
      h.stand();
      for (final k in tilts) {
        h.act(k, tilt: 18, skew: k == ImuStep.left ? 26 : 0);
      }
      expect(h.run.complete, true);
      var r = solve(h.run);
      expect(r['ok'], false);
      print('后端：${r['reason']} 补做 ${r['redo']}');
      final fwd = h.run.buf[ImuStep.fwd];
      final again = [for (final s in ImuStep.values) if ((r['redo'] as List).contains(s.key)) s];
      expect(again, contains(ImuStep.left));
      h.run.redo(again);
      while (!h.run.complete && h.t < 1200) {
        h.act(h.run.next!, tilt: 18);
      }
      r = solve(h.run);
      expect(r['ok'], true, reason: '${r['reason']}');
      expect(h.run.buf[ImuStep.fwd], same(fwd));
    }, skip: skip);
  });
}

/// 提示说什么就做什么的人。回（用了几秒，歪着等、没人理他的最长几秒，停在哪一步没做完）
(double, double, ImuStep?) follow(int seed, {required double hz, required double bias, required double shake, required double slow}) {
  final r = math.Random(seed * 31), h = Hand(hz: hz, shake: shake, seed: seed), run = h.run;
  double u(double a) => a * (2 * r.nextDouble() - 1);
  h.stand();
  var lx = u(bias), ly = u(bias), amp = 0.0, off = 0.0, flat = true; // 端平偏多少；要歪几度、斜几度；是不是在端平
  var tx = 0.0, ty = 0.0, since = h.t, told = h.t, quiet = 0.0, heard = h.t;
  var side = ImuStep.fwd; // 打算歪哪边
  final cues = <ImuCue>[];
  void level() {
    flat = true;
    tx = lx;
    ty = ly;
    since = told = h.t;
  }

  void tilt() {
    flat = false;
    tx = lx + amp * math.cos(rad(side.dir + off));
    ty = ly + amp * math.sin(rad(side.dir + off));
    since = h.t;
  }

  void next() {
    amp = 15 + u(3);
    off = u(10);
    final open = todo(run);
    side = run.done.contains(ImuStep.fwd) ? open[r.nextInt(open.length)] : ImuStep.fwd;
    cues.clear();
    level();
  }

  next();
  while (!run.complete && h.t < 1000 + 180) {
    final dx = tx - h.x, dy = ty - h.y, d = math.sqrt(dx * dx + dy * dy), v = 15 / slow / hz, there = d <= v;
    h.x = there ? tx : h.x + dx / d * v;
    h.y = there ? ty : h.y + dy / d * v;
    final e = h.send().event;
    if (e == ImuEvent.step || e == ImuEvent.all) {
      heard = h.t;
      if (!run.complete) next();
      continue;
    }
    if (run.cue != ImuCue.none || flat) heard = h.t;
    quiet = math.max(quiet, h.t - heard);
    cues.add(run.cue);
    final lag = (0.4 * hz).round(); // 看到提示到动手
    if (cues.length <= lag || !there || h.t - since < 0.5) continue;
    switch (cues[cues.length - 1 - lag]) {
      case ImuCue.level when !flat:
        level();
      case ImuCue.level:
        // 屏幕上写着还差几度、往哪边：1.5 秒没用就照着挪
        if (h.t - told > 1.5) {
          lx /= 2;
          ly /= 2;
          level();
        }
      case ImuCue.more:
        amp += 3;
        tilt();
      case ImuCue.tooFar:
        amp -= 5;
        tilt();
      case ImuCue.skew || ImuCue.wrong || ImuCue.again:
        off *= 0.4;
        level();
      case ImuCue.none when flat:
        tilt();
      case ImuCue.none || ImuCue.hold || ImuCue.moving:
        break;
    }
  }
  return (h.t - 1000, quiet, run.next);
}
