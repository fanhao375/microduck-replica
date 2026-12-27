import 'package:material_ui/material_ui.dart';

import '../robot/calib_save.dart';
import '../robot/calib_zero.dart';
import '../robot/robot.dart';
import 'beep.dart';
import 'calib_board.dart';
import 'calib_imu_run.dart';
import 'calib_save.dart';
import 'calib_step.dart';
import 'home_power.dart';
import 'me_hw_common.dart';
import 'me_pages.dart';
import 'setup_list.dart';
import 'theme.dart';
import 'widgets.dart';

/// 从「舵机」列表点过来的：接手以后接着做哪件事
enum ServoDo { zero, hold, mid }

/// 标定 › 舵机 › 调零位：把它摆直，点一下，这时候的样子就记成零位。一共三处：左腿、右腿、头和嘴。
/// 做法和安全上的规矩在 lib/robot/calib_zero.dart 里，这里只管画、只管问人。
class CalibZeroPage extends StatefulWidget {
  /// 照着图一步一步调；平时是和电脑版一样的列表
  final bool guided;

  /// 一打开就接手，接好了接着做这件。要扶住的话，点过来之前已经说过了
  final (ServoDo, List<int>)? first;
  const CalibZeroPage({super.key, this.guided = false, this.first});
  @override
  State<CalibZeroPage> createState() => _CalibZeroPageState();
}

class _CalibZeroPageState extends State<CalibZeroPage> {
  late final Robot r = RobotScope.read(context);
  late final ZeroDesk desk = ZeroDesk.of(r);
  ZeroPart? _picked;
  bool _one = false, _gone = false, _told = false;
  late bool _guided = widget.guided;

  /// 出厂状态：零位和 IMU 都调过才肯存。调完零位先去校准 IMU
  bool get _factory => r.studioState?['mode'] == 'commissioning' && !(SetupView.of(r)?.ok('imu') ?? true);

  /// 现在去存，它肯不肯：出厂的还要校准 IMU；第一次调的要三处都调过
  bool get _canSave {
    final c = r.studioState?['commit'], items = c is Map ? c['items'] : null;
    return !_factory && !(items is List && items.any((x) => x is Map && x['key'] == 'servo' && x['ok'] == false));
  }

  static const _pics = {ZeroPart.left: 'zero_l', ZeroPart.right: 'zero_r', ZeroPart.head: 'zero_h'};
  static const _how = {
    ZeroPart.left: '有颜色的这条腿伸直，脚掌和小腿成直角',
    ZeroPart.right: '有颜色的这条腿伸直，脚掌和小腿成直角',
    ZeroPart.head: '脖子竖直，头端平朝正前，嘴轻轻合上',
  };

  ZeroPart get _part => _picked ?? ZeroPart.values.firstWhere((p) => !desk.partDone(p), orElse: () => ZeroPart.head);

  /// 列表长，出错的那句在最上面，手指在下面看不到：再弹一下
  String? _heard;
  void _hear() {
    final say = desk.note;
    if (say == _heard) return;
    _heard = say;
    if (say != null && !_guided && desk.phase == DeskPhase.open) r.toast(say);
  }

  @override
  void initState() {
    super.initState();
    _heard = desk.note;
    desk.addListener(_hear);
    if (widget.first != null) WidgetsBinding.instance.addPostFrameCallback((_) => _begin());
  }

  late bool _coming = widget.first != null;
  Future<void> _begin() async {
    final (what, ids) = widget.first!;
    final wasSoft = desk.soft; // 本来就软着：人已经摆好了；硬着的接手时会软下来，摆的样子就没了
    final ok = mounted && await desk.open();
    if (!mounted) return;
    setState(() => _coming = false);
    if (!ok) return;
    switch (what) {
      case ServoDo.zero:
        _told = true;
        await _look();
      case ServoDo.hold:
        if (ids.isNotEmpty) await desk.hold(ids, true);
      case ServoDo.mid:
        wasSoft ? await _mid(ids) : r.toast(ids.length == 1 ? '先摆正${jointName(ids.first)}，再点「中位」' : '先把它摆直，再点「一键校准」');
    }
  }

  @override
  void dispose() {
    desk.removeListener(_hear);
    if (!_gone) desk.leaveIdle();
    super.dispose();
  }

  Future<void> _set(List<int> ids) async {
    final part = _part;
    final ask = await desk.zero(ids);
    if (!mounted) return;
    if (ask != null) {
      Beep.wrong();
      final go = await askSheet3(
        context,
        title: ask.stance ? '看着像站着的样子' : '和原来差得多',
        lines: ask.stance
            ? const ['零位要腿伸直、脖子竖直，和图上一样。', '先扶住它，点「重新摆」它会松开。']
            : [
                '${[for (final e in ask.far.entries) '${jointName(e.key)}差 ${e.value.round()}°'].join('、')}。',
                '没换过舵机的话，多半是没摆直。',
                '先扶住它，点「重新摆」它会松开。',
              ],
        ok: '重新摆',
        okColor: Q.solid,
        no: '就这样',
        cancel: false,
        // 它刚突然变硬，人多半正伸手去点「卸力」，「就这样」正好滑到那个位置
        hold: const Duration(seconds: 1),
      );
      // 点到外面去了：先不动，它还撑着，页面上有「松开重摆」
      if (!mounted || go == null) return;
      if (go) {
        await desk.free(ids);
        return;
      }
      await desk.zeroAnyway(ids);
      if (!mounted) return;
    }
    if (!ids.every(desk.done.contains)) {
      if (desk.note != null) Beep.wrong();
      return;
    }
    desk.allDone ? Beep.done() : Beep.step();
    if (_picked == part && desk.partDone(part)) setState(() => _picked = null);
  }

  /// 全部回零位：它自己伸直，人看哪颗歪。这次头一回先说要托住
  Future<void> _look() async {
    if (desk.doing != null) return;
    if (desk.lookBlock case final String why) return r.toast(why);
    if (!_told) {
      final ok = await askSheet(
        context,
        title: '双手托住 ${r.duckName}',
        lines: ['脚离开桌面，手别放在关节缝里。', '它会自己慢慢伸直。', if (desk.onlySaid) '零位不是在这里调的，看着不对就点「停」。'],
        ok: '托好了，开始',
        okColor: Q.solid,
      );
      if (!ok || !mounted) return;
      _told = true;
    }
    if (await desk.look()) {
      Beep.step();
    } else if (mounted && desk.note != null) {
      Beep.wrong();
    }
  }

  /// 「中位」：先撑住，列出每颗差几度，点了确认才写
  Future<void> _mid(List<int> ids) async {
    final ask = await desk.zero(ids, list: true);
    if (!mounted) return;
    if (ask == null) {
      if (desk.note != null) Beep.wrong();
      return;
    }
    final ok = await askSheet(
      context,
      title: ids.length == 1 ? '把${jointName(ids.first)}现在的位置记成零位？' : '把 ${ids.length} 颗现在的位置记成零位？',
      lines: [
        if (ids.length > 1) '要腿伸直、头摆正、嘴合上。',
        [for (final e in ask.diff.entries) '${jointName(e.key)} ${signed(e.value)}'].join('　'),
        if (ask.stance) '看着像站着的样子，不是零位。' else if (ask.far.isNotEmpty) '${jointNames(ask.far.keys)}和原来差得多。没换过舵机的话，多半没摆直。',
      ],
      ok: '记成零位',
      okColor: Q.solid,
    );
    if (!ok || !mounted) return;
    await desk.zeroAnyway(ids);
    if (mounted) ids.every(desk.done.contains) ? Beep.step() : Beep.wrong();
  }

  Future<void> _undo() async {
    final ok = await askSheet(context, title: '撤销上一次？', lines: const ['换回上一次记零位之前的。'], ok: '撤销', okColor: Q.solid);
    if (ok && mounted) await desk.restore(last: true);
  }

  /// 列表上的「保存」
  void _keep() {
    if (desk.lookBlock case final String why) return r.toast(why);
    _next();
  }

  Future<void> _start() async {
    if (desk.soft || await okToRelaxFor(context, r)) await desk.open();
  }

  /// 不调了：它硬着的话会软下来，先说
  Future<void> _quit() async {
    final ok = await askSheet(context, title: '先扶住 ${r.duckName}', lines: const ['退出时它会软下来，再重启一下。'], ok: '退出', okColor: Q.solid);
    if (ok && await desk.close()) _pop();
  }

  void _save() {
    _gone = true;
    Navigator.of(context).pushReplacement(MaterialPageRoute<void>(builder: (_) => const CalibSavePage()));
  }

  Future<void> _next() async {
    if (!_factory) return _save();
    if (!await desk.close() || !mounted) return;
    _gone = true;
    Navigator.of(context).pushReplacement(MaterialPageRoute<void>(builder: (_) => const ImuRunPage()));
  }

  void _pop() {
    if (!mounted) return;
    _gone = true;
    Navigator.of(context).pop();
  }

  Future<void> _leave() async {
    if (desk.doing != null) return r.toast('等它做完这一步');
    if (desk.touched.isEmpty) {
      if (desk.stiff(zeroJoints.keys)) return _quit();
      desk.leaveIdle();
      return _pop();
    }
    final back = desk.canRestore, can = _canSave;
    final pick = await askSheet3(
      context,
      title: '零位还没保存',
      lines: [
        '不保存，它站起来可能会歪、会倒，手柄也先别按。',
        if (back) '恢复以后，这几处下次还要重新调。' else '先扶住它，退出时它会软下来。',
      ],
      ok: can ? '去保存' : '接着调',
      okColor: Q.solid,
      no: back ? '恢复原来的' : '先退出',
    );
    if (pick == null || !mounted) return;
    if (pick) return can ? _save() : null;
    if (back && !await desk.restore()) return;
    if (mounted) await _quit();
  }

  @override
  Widget build(BuildContext context) {
    robotOf(context);
    return ListenableBuilder(
      listenable: desk,
      builder: (context, _) => PopScope(
        canPop: !desk.live && desk.doing == null,
        onPopInvokedWithResult: (did, _) => did ? _gone = true : _leave(),
        // 这一页开着时一直说自己在看舵机页：它才推每颗的读数，也不会当成没人在调
        child: StudioView(route: '/servos', child: _page(context)),
      ),
    );
  }

  Widget _page(BuildContext context) {
    if (CalibSaver.of(r).running) return StepPage(title: '调零位', relax: false, children: [waitCard('正在保存，等它重启好')]);
    if (!r.studioReady) {
      final on = desk.mine && r.studio.status != 'login'; // 登录失效了不会自己连：给「去登录」
      return StepPage(title: '调零位', relax: false, children: [on ? cutCard(r)! : studioBlocker(context)!]);
    }
    if (_coming && desk.phase == DeskPhase.closed) return StepPage(title: '调零位', children: [waitCard('正在准备，扶住它')]);
    return switch (desk.phase) {
      DeskPhase.unknown => const StepPage(title: '调零位', children: [loadingCard]),
      DeskPhase.opening => StepPage(title: '调零位', children: [waitCard('正在准备，扶住它')]),
      DeskPhase.closing => StepPage(title: '调零位', children: [waitCard('它软下来了，扶住它')]),
      DeskPhase.booting => StepPage(title: '调零位', children: [waitCard('它在重启，等几秒')]),
      DeskPhase.open when !desk.mine => StepPage(
        title: '调零位',
        button: '接着调',
        onTap: desk.adopt,
        other: '不调了',
        onOther: _quit,
        children: [_note(), const QCard(child: Text('舵机已经在调了', style: tItem)), const SizedBox(height: 10), const _Pc()],
      ),
      DeskPhase.open => _open(context),
      DeskPhase.stuck => StepPage(
        title: '调零位',
        button: '再试一次',
        onTap: desk.open,
        children: [_note(), noteCard('它没启动起来，可能还硬着，先扶住。再试一次还不行，就关机再开。', warn: true, top: 0)],
      ),
      DeskPhase.closed => StepPage(
        title: '调零位',
        button: '开始',
        onTap: _start,
        children: [
          _note(),
          PicAndText(
            pic: _pic(context, ZeroPart.left),
            text: const [
              Text('把每颗舵机摆到零位', style: tH2),
              SizedBox(height: 4),
              Text('腿伸直、头摆正、嘴合上，和图上一样', style: tBody),
            ],
          ),
          const SizedBox(height: 10),
          noteCard('先扶住它，或者放平在桌上。开始后它会软下来，遥控先停。', warn: true, top: 0),
          const SizedBox(height: 10),
          const _Pc(),
        ],
      ),
    };
  }

  Widget _note() => desk.note == null
      ? const SizedBox.shrink()
      : Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: noteCard(desk.note!, warn: true, top: 0),
        );

  Widget _pic(BuildContext context, ZeroPart p) => Image.asset('assets/img/${_pics[p]}.webp', height: picHeight(context), fit: BoxFit.contain);

  Widget _open(BuildContext context) {
    if (!_guided) {
      return CalibBoard(
        desk: desk,
        note: _note(),
        pic: (p) => _pic(context, p),
        onZero: _look,
        open: widget.first?.$2.length == 1 ? widget.first!.$2.first : null,
        onMid: _mid,
        onUndo: _undo,
        onGuide: () => setState(() => _guided = true),
        mainText: desk.touched.isEmpty ? '退出' : (_factory ? '去校准 IMU' : '保存'),
        onMain: desk.touched.isEmpty ? _leave : _keep,
      );
    }
    // 都调好了才卸力的：不用解开，直接去保存
    if (desk.latched && (desk.holding > 0 || !desk.allDone || _picked != null)) {
      return StepPage(
        title: '调零位',
        button: '接着摆',
        busy: desk.doing == 'unlatch',
        onTap: desk.unlatch,
        children: [
          _note(),
          noteCard(desk.holding > 0 ? '还有舵机硬着，再点一次「卸力」' : '它软下来了，扶好再接着摆', warn: true, top: 0),
          const SizedBox(height: 10),
          _dots(),
        ],
      );
    }
    if (desk.checking) return StepPage(title: '调零位', children: [waitCard('断了一下，正在看记上没有。先别动它')]);
    if (desk.allDone && _picked == null) {
      return StepPage(
        title: '调零位',
        button: _factory ? '去校准 IMU' : '保存',
        onTap: _next,
        children: [
          _note(),
          DoneCard('三处都调好了', more: _factory ? '先扶住它，点下去它会软下来' : '${_up ? '现在它自己撑着' : '有的地方是软的，先扶住它'}。保存了才算数'),
          const SizedBox(height: 10),
          _dots(),
          Padding(padding: const EdgeInsets.fromLTRB(4, 14, 4, 4), child: LinkText('一颗一颗看', onTap: () => setState(() => _guided = false))),
        ],
      );
    }
    final part = _part, busy = desk.doing;
    final done = desk.partDone(part), left = desk.left(part);
    final stiff = !done && desk.stiff(left) && desk.frame != null && busy == null;
    return StepPage(
      title: '调零位',
      relaxNow: busy == 'zero',
      button: done ? '松开重调' : (stiff ? '松开重摆' : '摆好了'),
      busy: busy == 'free' || busy == 'zero',
      onTap: busy != null
          ? null
          : done
          ? () => desk.free(part.ids)
          : stiff
          ? () => desk.free(left)
          : () => _set(left),
      other: desk.allDone && busy == null ? '不重调' : null,
      onOther: () => setState(() => _picked = null),
      children: [
        _dots(part),
        const SizedBox(height: 10),
        _note(),
        if (desk.hot.isNotEmpty && busy == null) ...[
          noteCard('${jointNames(desk.hot)}很烫，松开歇一会儿', warn: true, top: 0),
          const SizedBox(height: 10),
        ],
        if (desk.silent.isNotEmpty) ...[
          noteCard('${jointNames(desk.silent)}没反应，看看插头松没松', warn: true, top: 0),
          const SizedBox(height: 10),
        ],
        PicAndText(
          pic: _pic(context, part),
          text: [
            Text(
              busy == 'zero' ? '扶住别动' : _how[part]!,
              style: tItem.copyWith(fontSize: 18, height: 1.35),
            ),
            const SizedBox(height: 4),
            Text(busy == 'zero' ? '正在记，马上好' : done || stiff ? '先扶住它，点下去这里会松开' : '摆直扶稳了再点，手别放在关节缝里', style: tBody),
          ],
        ),
        Align(
          alignment: Alignment.centerLeft,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(4, 14, 4, 4),
            child: Wrap(
              spacing: 24,
              children: [
                LinkText(_one ? '收起' : '只调一颗', onTap: () => setState(() => _one = !_one)),
                LinkText('回到列表', onTap: () => setState(() => _guided = false)),
              ],
            ),
          ),
        ),
        if (_one) QGroup([for (final i in part.ids) _joint(i, busy)]),
      ],
    );
  }

  /// 一颗：现在离零位几度，单独调它
  Widget _joint(int id, String? busy) {
    final raw = desk.raw(id), done = desk.done.contains(id), stiff = desk.holds(id) == true;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 6, 10, 6),
      child: Row(
        children: [
          Expanded(child: Text(done ? '${jointName(id)} ✓' : jointName(id), style: tItem.copyWith(fontSize: 15))),
          Text(raw == null ? '—' : '${ZeroDesk.degOf(raw - ZeroDesk.mid).toStringAsFixed(1)}°', style: tSmall.copyWith(fontSize: 14)),
          const SizedBox(width: 10),
          QButton.soft(
            stiff ? '松开' : '调这颗',
            height: 40,
            expand: false,
            onTap: busy != null ? null : () => stiff ? desk.free([id]) : _set([id]),
          ),
        ],
      ),
    );
  }

  /// 三处都硬着、撑得住
  bool get _up => zeroJoints.keys.every((i) => desk.holds(i) == true);

  Widget _dots([ZeroPart? now]) => StepDots(
    names: [for (final p in ZeroPart.values) p.name],
    ok: (i) => desk.partDone(ZeroPart.values[i]),
    now: now?.index,
    height: 44,
    onPick: desk.doing != null || desk.latched && !desk.allDone ? null : (i) => setState(() => _picked = ZeroPart.values[i]),
  );
}

class _Pc extends StatelessWidget {
  const _Pc();
  @override
  Widget build(BuildContext context) => footNote('电脑上开着舵机页的，先关掉');
}

/// 它站着、坐着：先扶住才能让它软下来
Future<bool> okToRelaxFor(BuildContext context, Robot r, {String ok = '扶好了，开始'}) => askSheet(
  context,
  title: '先扶住 ${r.duckName}',
  lines: const ['它会马上软下来。'],
  ok: ok,
  okColor: Q.solid,
);
