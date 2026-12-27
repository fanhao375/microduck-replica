import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../robot/imu_run.dart';
import '../robot/imu_wizard.dart';
import '../robot/robot.dart';
import 'beep.dart';
import 'calib_dial.dart';
import 'calib_save.dart';
import 'calib_step.dart';
import 'calib_zero.dart';
import 'home_power.dart';
import 'me_hw_common.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

/// 标定 › IMU › 校准，就是 Studio 网页上那个圆盘：站好 3 秒，双手托着它前后左右各歪一次，算出安装方向的四元数。
/// 点一下「开始」，后面不用再碰手机：做好一边响一声、打上勾，四边都好了自己去算。
/// 怎么数、怎么算在 lib/robot/imu_wizard.dart、imu_run.dart；圆盘怎么画在 calib_dial.dart。
class ImuRunPage extends StatefulWidget {
  const ImuRunPage({super.key});
  @override
  State<ImuRunPage> createState() => _ImuRunPageState();
}

class _ImuRunPageState extends State<ImuRunPage> with WidgetsBindingObserver {
  late final Robot r = RobotScope.read(context);
  late final ImuRun run = ImuRun(r)
    ..onEvent = (e) => switch (e) {
      ImuEvent.step => Beep.step(),
      ImuEvent.all => Beep.done(),
      ImuEvent.wrong => Beep.wrong(),
    };

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    run.dispose();
    super.dispose();
  }

  /// 切到后台就看不见读数了：停下，回来重新开始
  @override
  void didChangeAppLifecycleState(AppLifecycleState s) {
    if (s == AppLifecycleState.paused && run.running) run.stop();
  }

  /// [fresh]：IMU 重新装过，从头认哪边是前
  Future<void> _start({bool fresh = false}) async {
    if (!run.standing) {
      final ok = await askSheet(
        context,
        title: '先托稳 ${r.duckName}',
        lines: const ['先扶正、托稳。它会站起来，手别放在关节缝里。'],
        ok: '托稳了，站起来',
        okColor: Q.solid,
      );
      if (!ok || !mounted) return;
    }
    if (fresh) run.remounted = true;
    await run.start();
  }

  void _go(Widget page) => Navigator.of(context).pushReplacement(MaterialPageRoute<void>(builder: (_) => page));

  Future<void> _save() async {
    if (!await run.keep()) return run.note == null ? null : Beep.wrong();
    if (mounted) _go(const CalibSavePage());
  }

  /// 算好了、没什么要问的，还没存
  bool get _unsaved => run.stage == ImuStage.result && run.doubts.isEmpty && !run.same;

  Future<void> _leave() async {
    if (run.keeping) return;
    if (!run.running) {
      final go = await askSheet3(context, title: '还没保存', lines: const ['不保存，它还用原来的方向。'], ok: '去保存', okColor: Q.solid, no: '不要了');
      if (go == null || !mounted) return;
      return go ? _save() : Navigator.of(context).pop();
    }
    final ok = await askSheet(context, title: '还没校准完', lines: const ['先把它放到桌上。'], ok: '不校了', okColor: Q.solid, cancel: '接着校');
    if (!ok || !mounted) return;
    run.stop();
    Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    robotOf(context);
    return ListenableBuilder(
      listenable: run,
      builder: (context, _) => PopScope(
        canPop: !run.running && !run.keeping && !_unsaved,
        onPopInvokedWithResult: (did, _) {
          if (!did) _leave();
        },
        child: StudioView(route: '/imu', child: _page(context)),
      ),
    );
  }

  Widget _page(BuildContext context) {
    if (!r.studioReady && (r.studio.status == 'login' || !run.running && run.stage != ImuStage.result)) {
      return StepPage(title: '校准 IMU', relax: false, children: [studioBlocker(context)!]);
    }
    return switch (run.stage) {
      ImuStage.look => _look(context),
      ImuStage.standing => StepPage(title: '校准 IMU', relaxNow: true, children: [?cutCard(r), waitCard('它在站起来，托稳')]),
      ImuStage.moving => _do(context, run.dial!),
      ImuStage.solving => StepPage(title: '校准 IMU', children: [?cutCard(r), waitCard('正在算，把它放回桌上')]),
      ImuStage.result => _result(context),
    };
  }

  // ---------- 开始之前
  Widget _look(BuildContext context) {
    if (!run.known) return const StepPage(title: '校准 IMU', children: [loadingCard]);
    void fresh() => _start(fresh: true);
    final turned = run.turned;
    if (turned != null) {
      return StepPage(
        title: '校准 IMU',
        button: '再来一遍',
        onTap: _start,
        other: '重新认方向',
        onOther: fresh,
        children: [
          noteCard(
            turned == ImuStep.still
                ? '它站着，读到的却是歪倒的。\n真的站正了的话，是它记的方向不对，点「重新认方向」。'
                : '先把它放回桌上。\n叫它往前倾，两次都读到往「${turned.name}」。\n没做反的话，是它记的方向不对，点「重新认方向」。',
            warn: true,
            top: 0,
          ),
        ],
      );
    }
    final (why, text, tap) = switch (run.block) {
      ImuBlock.servo => ('正在调舵机，调完再来', '去调零位', () => _go(const CalibZeroPage())),
      ImuBlock.zero => ('先调舵机零位，再校准 IMU', '去调零位', () => _go(const CalibZeroPage())),
      ImuBlock.unsaved => ('调好的零位还没保存', '去保存', () => _go(const CalibSavePage())),
      ImuBlock.saving => ('正在保存，等它重启好', null, null),
      ImuBlock.desktop => ('这次要在电脑版上校准', '打开电脑版', () => openDesktopStudio(context)),
      ImuBlock.finish => ('上次校准好了。先扶住它，卸力后它会重启', '卸力', () => askRelax(context)),
      ImuBlock.sensor => ('没读到 IMU，看看它的线松没松', null, null),
      ImuBlock.booting => ('它还没启动好，等几秒', null, null),
      ImuBlock.busy => ('别处正在校准', null, null),
      null => (null, null, null),
    };
    if (why != null) {
      return StepPage(title: '校准 IMU', button: text, onTap: tap, children: [noteCard(why, warn: true, top: 0)]);
    }
    final off = run.jointsOff;
    if (off != null) {
      return StepPage(
        title: '校准 IMU',
        button: '去调零位',
        onTap: () => _go(const CalibZeroPage()),
        children: [noteCard('有关节差了 ${off.round()}°，先调舵机零位', warn: true, top: 0)],
      );
    }
    return StepPage(
      title: '校准 IMU',
      relaxNow: run.wild,
      button: '开始',
      onTap: _start,
      children: [
        if (run.note != null) ...[noteCard(run.note!, warn: true, top: 0), const SizedBox(height: 10)],
        PicAndText(
          pic: Image.asset('assets/img/imu_back.webp', height: picHeight(context), fit: BoxFit.contain),
          text: const [
            Text('前后左右各歪一次', style: tH2),
            SizedBox(height: 4),
            Text('站在它身后，双手托住身体两侧，离桌面一点点', style: tBody),
          ],
        ),
        const SizedBox(height: 10),
        noteCard('在平桌上做。拿起来以后别松手。', warn: true, top: 0),
        if (!run.factory)
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 14, 4, 4),
            child: Align(
              alignment: Alignment.centerLeft,
              child: LinkText('IMU 重新装过', onTap: fresh),
            ),
          ),
      ],
    );
  }

  // ---------- 圆盘
  Widget _do(BuildContext context, DialRun d) {
    final still = d.next == ImuStep.still, first = d.next == ImuStep.fwd;
    final to = d.holding ?? d.next ?? ImuStep.still;
    final hint = switch (d.cue) {
      ImuCue.moving => '动了一下，重新数',
      ImuCue.level => still ? '没放正，扶正再松手' : '先端平停一下',
      ImuCue.more => '再歪一点',
      ImuCue.tooFar => '歪多了，回来一点',
      ImuCue.hold => '停住，别动',
      ImuCue.skew => first ? '歪斜了，头正着往下' : '歪斜了，对准一个点',
      ImuCue.wrong => '读到往「${d.seen?.name}」。头往下，再倾一次',
      ImuCue.again => '「${d.seen?.name}」做过了，换一边',
      ImuCue.none when still => '站好 3 秒',
      ImuCue.none when first => d.trust ? '双手托起来，头那边往下' : '双手托起来，头那边往下，别做反',
      ImuCue.none => '剩下的先做哪边都行',
    };
    final bad = const {ImuCue.wrong, ImuCue.skew, ImuCue.tooFar}.contains(d.cue);
    return StepPage(
      title: '校准 IMU',
      relaxNow: true,
      children: [
        ?cutCard(r),
        PicAndText(
          pic: ImuDial(
            size: _dialSize(context),
            done: d.done,
            next: d.next,
            holding: d.holding,
            tilt: still ? null : d.tilt,
            // 头一下不画往哪边：IMU 装转了的话点会往旁边跑，人照着点拨到「前」，错的方向就当成准的了
            dir: first ? null : d.dir,
            progress: d.progress,
            tooFar: d.cue == ImuCue.tooFar,
          ),
          text: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.baseline,
              textBaseline: TextBaseline.alphabetic,
              children: [
                Expanded(child: Text(_say(to), style: tH2)),
                if (!still)
                  Padding(
                    padding: const EdgeInsets.only(left: 8),
                    child: Text(
                      '${d.tilt.toStringAsFixed(1)}°',
                      style: tTitle.copyWith(
                        fontFeatures: const [FontFeature.tabularFigures()],
                        color: d.cue == ImuCue.tooFar ? Q.danger : (d.holding != null ? Q.okInk : Q.ink),
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 4),
            Container(
              constraints: const BoxConstraints(minHeight: 44),
              alignment: Alignment.topLeft,
              child: Text(hint, style: tItem.copyWith(color: bad ? Q.dangerInk : Q.ink2, height: 1.35)),
            ),
          ],
        ),
        if (run.note != null) noteCard(run.note!, warn: true),
      ],
    );
  }

  /// 越大越好：手机放在旁边，人两只手托着它看
  static double _dialSize(BuildContext context) {
    final s = MediaQuery.sizeOf(context);
    return s.width > s.height ? (s.height * 0.5).clamp(130, 300) : math.min(s.width - 72, s.height * 0.42).clamp(150, 420);
  }

  static String _say(ImuStep s) => switch (s) {
    ImuStep.still => '放在桌上，手离开',
    ImuStep.fwd => '整只往前倾',
    ImuStep.back => '整只往后仰',
    ImuStep.left => '往它的左边歪',
    ImuStep.right => '往它的右边歪',
  };

  // ---------- 算好了
  Widget _result(BuildContext context) {
    final ask = run.doubts.isNotEmpty;
    // 大键永远是稳妥的那个
    final (main, tap, other, tap2) = ask
        ? (run.onlyAsk ? ('对，去保存', _save, '不对，重做', _start) : ('重做一遍', _start, '没问题', _save))
        : (run.same ? ('好了', () async => Navigator.of(context).pop(), '存新的', _save) : ('保存', _save, null, null));
    return StepPage(
      title: '校准 IMU',
      button: main,
      busy: run.keeping,
      onTap: tap,
      other: run.keeping ? null : other,
      onOther: tap2,
      children: [
        ?cutCard(r),
        if (run.note != null) ...[noteCard(run.note!, warn: true, top: 0), const SizedBox(height: 10)],
        if (ask) ...[noteCard('先把它放回桌上。\n${run.doubts.join('\n')}', warn: true, top: 0), const SizedBox(height: 10)],
        _Numbers(run),
        if (!ask) noteCard(run.same ? '可以把它放下了' : '先把它放回桌上，再点「保存」'),
      ],
    );
  }
}

/// 算出来的安装方向：四元数，和原来差几度
class _Numbers extends StatelessWidget {
  final ImuRun run;
  const _Numbers(this.run);

  static String _deg(double v) => v.abs() < 0.05 ? '0.0°' : '${v > 0 ? '+' : '−'}${v.abs().toStringAsFixed(1)}°';

  @override
  Widget build(BuildContext context) {
    final q = run.quat ?? const [], total = run.part('total')?.abs();
    const digits = [FontFeature.tabularFigures()];
    return QCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (total != null) Text(
              '${run.same ? '方向是准的，只' : (run.factory ? '和平常的装法' : '和原来')}差 ${total.toStringAsFixed(1)}°',
              style: tH2,
            ),
          const SizedBox(height: 6),
          if (!run.odd) Wrap(
            spacing: 14,
            runSpacing: 2,
            children: [
              for (final (name, key) in const [('前后', 'pitch'), ('左右', 'roll'), ('朝向', 'yaw')])
                if (run.part(key) case final v?) Text('$name ${_deg(v)}', style: tBody.copyWith(fontFeatures: digits)),
            ],
          ),
          const SizedBox(height: 14),
          const Text('四元数', style: tSection),
          const SizedBox(height: 6),
          Row(
            children: [
              for (final (i, v) in q.indexed) ...[
                if (i > 0) const SizedBox(width: 6),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 4),
                    decoration: BoxDecoration(color: Q.bg, borderRadius: BorderRadius.circular(10)),
                    child: Column(
                      children: [
                        Text('wxyz'[i], style: tSmall),
                        const SizedBox(height: 2),
                        FittedBox(
                          fit: BoxFit.scaleDown,
                          child: Text(v.toStringAsFixed(4).replaceFirst('-', '−'), style: tItem.copyWith(fontSize: 15, fontFeatures: digits)),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ],
          ),
        ],
      ),
    );
  }
}
