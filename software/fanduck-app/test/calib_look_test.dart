// 回零位看看、一颗一颗微调：什么时候才许它自己动、怎么停、记下来的准不准。
import 'dart:async';

import 'package:fanduck/robot/calib_zero.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/fake_bus.dart';

const all15 = [20, 21, 22, 23, 24, 30, 31, 32, 33, 34, 10, 11, 12, 13, 14];
int moves(Bench b) => b.sent('servo.op move');

void main() {
  busTest('回零位：不倒数，15 颗都撑住了才慢慢走，走到就好', (b) async {
    await b.open();
    b.duck.pose([23, 13], 60);
    await b.run(1);
    final f = b.z.look();
    await b.until(() => moves(b) > 0, max: 2, what: '马上就走');
    expect(b.duck.servos.values.every((s) => s.torque == 1), isTrue, reason: '先都撑住');
    expect(await b.wait(f), isTrue, reason: b.z.note);
    expect(moves(b), 1);
    for (final i in all15) {
      expect((b.z.raw(i)! - 2048).abs(), lessThan(steps(ZeroDesk.degOf(57).ceil())));
      expect(b.duck.servos[i]!.torque, 1);
    }
    expect(b.z.touched, isEmpty, reason: '只是看，零位没动');
    expect(b.duck.writes, isEmpty);
  });

  busTest('歪 5 度的那颗：点 5 下转正，记下来就准，别的不动', (b) async {
    await b.open();
    expect(await b.wait(b.z.look()), isTrue, reason: b.z.note);
    for (var i = 0; i < 5; i++) {
      expect(await b.wait(b.z.nudge(23, -1)), isTrue);
      await b.run(.3);
    }
    expect(b.z.nudged, {23});
    expect((b.z.raw(23)! - 2048 + steps(5)).abs(), lessThan(4));
    final s = b.duck.servos[23]!;
    expect((s.phys - s.home).abs(), lessThan(5), reason: '转到真正直的地方');
    final ask = await b.wait(b.z.zero([23], list: true));
    expect(ask!.diff[23], closeTo(-5, .5), reason: '写之前先列出来');
    expect(b.duck.writes, isEmpty);
    expect(await b.wait(b.z.zeroAnyway([23])), isTrue, reason: b.z.note);
    expect(b.duck.writes, {23: 1});
    expect(s.wrong.abs(), lessThan(.6));
    expect(b.z.done, contains(23));
    expect(b.z.touched, {23});
    expect(b.z.nudged, isEmpty);
    expect(b.z.unsaved, isTrue);
    // 接着微调，从新的位置起步
    await b.run(.3);
    await b.wait(b.z.nudge(23, 1));
    await b.run(.3);
    expect((b.z.raw(23)! - 2048 - steps(1)).abs(), lessThan(5));
  });

  busTest('转过去又转回来：不算要记的', (b) async {
    await b.open();
    await b.wait(b.z.look());
    await b.wait(b.z.nudge(20, 1));
    expect(b.z.nudged, {20});
    await b.wait(b.z.nudge(20, -1));
    expect(b.z.nudged, isEmpty);
  });

  busTest('腿坠着 3 度也往点的那边转，不会倒着走', (b) async {
    b.duck.servos[22]!.sag = -steps(3);
    await b.open();
    expect(await b.wait(b.z.look()), isTrue, reason: b.z.note);
    final was = b.z.raw(22)!;
    await b.wait(b.z.nudge(22, 1));
    await b.run(.4);
    expect(b.z.raw(22)!, greaterThan(was + 5));
  });

  for (final (what, wait) in const [('刚点下', .1), ('正在走', 2.0)]) {
    busTest('$what的时候点「停」：停在原地，还撑着', (b) async {
      await b.open();
      b.duck.pose(all15, 100);
      await b.run(1);
      final f = b.z.look();
      await b.run(wait);
      expect(b.z.doing, 'look');
      unawaited(b.z.halt());
      expect(await b.wait(f), isFalse);
      await b.run(.5);
      final at = b.z.raw(23)!;
      await b.run(3);
      expect(b.z.raw(23)! - at, inInclusiveRange(-5, 5));
      if (wait > 1) expect(moves(b), 1);
      if (wait > 1) expect(b.duck.servos[23]!.torque, 1);
    });

    busTest('$what的时候点「卸力」：软下来，不会自己再硬', (b) async {
      await b.open();
      b.duck.pose(all15, 100);
      await b.run(1);
      final f = b.z.look();
      await b.run(wait);
      unawaited(b.r.studio.cmd('relax').then((_) {}, onError: (_) {}));
      expect(await b.wait(f), isFalse);
      await b.run(4);
      expect(b.duck.servos.values.every((s) => s.torque == 0), isTrue);
      expect(b.z.latched, isTrue);
    });
  }

  busTest('卡住的那颗：说是哪颗，停下不硬顶', (b) async {
    await b.open();
    b.duck.pose([23], 40);
    b.duck.servos[23]!.stuck = true;
    await b.run(1);
    expect(await b.wait(b.z.look()), isFalse);
    expect(b.z.note, contains('左膝没到位'));
    expect(b.sent('servo.op stop'), 1);
  });

  busTest('微调时卡住：几下跟不上就停', (b) async {
    await b.open();
    await b.wait(b.z.look());
    b.duck.servos[23]!.stuck = true;
    var ok = true;
    for (var i = 0; i < 12 && ok; i++) {
      ok = await b.wait(b.z.nudge(23, 1));
      await b.run(.2);
    }
    expect(ok, isFalse);
    expect(b.z.note, contains('转不动'));
  });

  busTest('没调过零位的不动它', (b) async {
    await b.open();
    expect(await b.wait(b.z.look()), isFalse);
    expect(b.z.note, contains('还没调过零位'));
    expect(moves(b), 0);
    expect(b.sent('servo.op torque on=1'), 0);
  }, duck: () => FakeDuck(centered: false));

  busTest('离零位太远：不动它', (b) async {
    await b.open();
    b.duck.pose([32], 140);
    await b.run(1);
    expect(await b.wait(b.z.look()), isFalse);
    expect(b.z.note, contains('太远'));
    expect(moves(b), 0);
  });

  busTest('有一颗没反应：不动它', (b) async {
    b.duck.servos[12]!.mute = true;
    await b.open();
    expect(await b.wait(b.z.look()), isFalse);
    expect(b.z.note, contains('没反应'));
    expect(moves(b), 0);
  });

  busTest('正在走时断了：不重发', (b) async {
    await b.open();
    b.duck.pose(all15, 100);
    await b.run(1);
    final f = b.z.look();
    await b.run(2);
    b.studio.drop(reach: true);
    expect(await b.wait(f), isFalse);
    await b.run(8);
    expect(moves(b), 1);
    expect(b.z.note, isNotNull);
  });

  busTest('松着的时候，微调、拖滑块都不发', (b) async {
    await b.open();
    await b.wait(b.z.nudge(23, 1));
    await b.wait(b.z.turn(23, 2100));
    expect(b.sent('servo.op goal') + moves(b), 0);
    expect(b.z.note, contains('先点「保持」'));
  });

  busTest('保持、松开：只动点的那颗，调好的还算调好', (b) async {
    await b.open();
    expect(await b.wait(b.z.hold([23], true)), isTrue);
    expect([for (final x in b.duck.servos.values) if (x.torque == 1) x.id], [23]);
    await b.wait(b.z.zero([23], list: true));
    await b.wait(b.z.zeroAnyway([23]));
    expect(b.z.done, {23});
    expect(await b.wait(b.z.hold([23], false)), isTrue);
    expect(b.duck.servos[23]!.torque, 0);
    expect(b.z.done, {23});
  });

  busTest('卸过力以后点「保持」：先解锁再撑住', (b) async {
    await b.open();
    await b.duck.pc(b, 'relax');
    await b.run(.5);
    expect(b.z.latched, isTrue);
    expect(await b.wait(b.z.hold([20], true)), isTrue, reason: b.z.note);
    expect(b.duck.servos[20]!.torque, 1);
    expect(b.sent('servo.op unlatch'), 1);
  });

  busTest('手在抖、刚卸过力：点「中位」也马上弹框', (b) async {
    await b.open();
    await b.duck.pc(b, 'relax');
    await b.run(.5);
    b.duck.pose([23], 12);
    ZeroAsk? ask;
    unawaited(b.z.zero([23], list: true).then((x) => ask = x));
    await b.until(() => ask != null, max: 1.5, what: '弹框');
    expect(b.duck.servos[23]!.torque, 1);
    expect(b.duck.writes, isEmpty);
  });

  busTest('弹框以后它动过了：确认也不写', (b) async {
    await b.open();
    await b.wait(b.z.zero([23], list: true));
    await b.duck.pc(b, 'relax');
    await b.run(.5);
    expect(await b.wait(b.z.zeroAnyway([23])), isFalse);
    expect(b.duck.writes, isEmpty);
    expect(b.z.note, isNotNull);
  });

  busTest('松着点「中位」：不倒数，马上撑住、列出来；不确认就不写', (b) async {
    await b.open();
    final ask = await b.wait(b.z.zero([30], list: true));
    expect(ask, isNotNull);
    expect(b.duck.servos[30]!.torque, 1);
    await b.run(3);
    expect(b.duck.writes, isEmpty);
    expect(b.z.touched, isEmpty);
  });

  busTest('一键校准 15 颗，再撤销上一次：回到原来的', (b) async {
    await b.open();
    final was = {for (final s in b.duck.servos.values) s.id: s.off};
    final ask = await b.wait(b.z.zero(all15, list: true));
    expect(ask!.diff.length, 15);
    expect(await b.wait(b.z.zeroAnyway(all15)), isTrue, reason: b.z.note);
    expect(b.z.allDone, isTrue);
    expect(await b.wait(b.z.restore(last: true)), isTrue, reason: b.z.note);
    expect({for (final s in b.duck.servos.values) s.id: s.off}, was);
  });

  busTest('撤销只撤最近一次', (b) async {
    await b.open();
    for (final i in [20, 21]) {
      await b.wait(b.z.zero([i], list: true));
      await b.wait(b.z.zeroAnyway([i]));
    }
    expect(await b.wait(b.z.restore(last: true)), isTrue, reason: b.z.note);
    expect(b.sent('servo.op undo'), 1);
    expect(b.z.touched, {20});
    expect(b.z.canRestore, isTrue);
  });

  busTest('拖滑块：慢慢转过去，中途能停；卡住就不硬顶', (b) async {
    await b.open();
    await b.wait(b.z.hold(all15, true));
    expect(await b.wait(b.z.turn(32, 2048 + steps(45))), isTrue, reason: b.z.note);
    expect((ZeroDesk.degOf(b.z.raw(32)! - 2048) - 45).abs(), lessThan(ZeroDesk.reach + 1));
    await b.run(1);
    final f = b.z.turn(32, 2048 - steps(80));
    await b.run(1);
    unawaited(b.z.halt());
    await b.wait(f);
    expect(ZeroDesk.degOf(b.z.raw(32)! - 2048), greaterThan(-60));
    b.duck.servos[33]!.stuck = true;
    expect(await b.wait(b.z.turn(33, 2048 + steps(40))), isFalse);
    expect(b.z.note, contains('没转到'));
  });
}
