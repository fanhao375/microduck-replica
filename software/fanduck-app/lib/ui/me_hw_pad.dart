import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'me_hw_common.dart';
import 'me_pages.dart' show fixBar, kv, studioBlocker;
import 'me_sys_misc.dart';
import 'me_update.dart';
import 'nav.dart';
import 'theme.dart';
import 'widgets.dart';

/// 手柄现在怎么样、配过的手柄、「测急停」。数据全部来自 Studio 推的手柄快照（t:'pad'）：
///   status{known, error, driver, pads[{mac, name, paired, trusted, connected}], active}
///   estop{ok, state(ok|unknown|bad), checks[{key, label, ok, why}]}
///   live{state(off|connecting|waiting|attached), device{name}, last_ms}
///   estop_test{state(idle|need_torque|armed|pressed|released|passed|failed), why, fix, ms, held_long, failed_at, held_s}
/// 没有哪个字段就不显示哪一块。字段照 microduck-replica studio/pad.py 写的，真机上还没对过。

/// 手柄急停管不管用
enum PadEstop {
  good('急停管用', Icons.check_circle_rounded, Q.ok, Q.okInk),
  untested('急停没测过', Icons.help_rounded, Q.orange, Q.warnInk),
  unsure('还不确定急停管不管用', Icons.help_rounded, Q.orange, Q.warnInk),
  bad('急停不管用，别用手柄走', Icons.cancel_rounded, Q.danger, Q.dangerInk);

  final String text;
  final IconData icon;
  final Color mark, ink;
  const PadEstop(this.text, this.icon, this.mark, this.ink);
}

/// 手柄现在怎么样。看快照；老软件没有快照，退回 state.pad 的摘要
class PadNow {
  /// 连上没有；null = 读不到，或者还没读到（看 [failed]）
  final bool? on;
  final bool failed;
  final String? name;

  /// 配过的；读不到是空的
  final List<Map> pads;

  /// 没连上手柄时是 null
  final PadEstop? estop;

  /// 读到了，一个都没配过
  final bool never;

  /// 急停不管用、不确定时，一条一句怎么了、怎么办
  final List<String> fix;
  const PadNow._({
    this.on,
    this.failed = false,
    this.name,
    this.pads = const [],
    this.estop,
    this.never = false,
    this.fix = const [],
  });

  factory PadNow.of(Robot r) {
    final snap = freshPad(r);
    if (snap == null) {
      final p = r.pad;
      final failed = p?['known'] == false;
      final on = p == null || failed ? null : p['connected'] == true;
      return PadNow._(
        on: on,
        failed: failed,
        name: _name(p?['name']),
        estop: on != true
            ? null
            : p?['estop_ok'] != true
            ? PadEstop.bad
            : (_tested(r, null) ? PadEstop.good : PadEstop.untested),
      );
    }
    final status = mapOf(snap['status']) ?? const <String, dynamic>{};
    final live = mapOf(snap['live']);
    final active = mapOf(status['active']);
    final known = status['known'] == true;
    final on = active != null || live?['state'] == 'attached' ? true : (known ? false : null);
    final estop = on == true ? _estopOf(r, snap) : null;
    return PadNow._(
      on: on,
      failed: on == null && status['error'] != null,
      name: _name(active?['name'] ?? mapOf(live?['device'])?['name']),
      pads: known ? _maps(status['pads']) : const [],
      estop: estop,
      never: on == false && _maps(status['pads']).isEmpty,
      fix: estop == PadEstop.bad || estop == PadEstop.unsure
          ? [
              for (final c in _maps(mapOf(snap['estop'])?['checks']))
                if (c['ok'] != true) _fixOf(c).say,
            ]
          : const [],
    );
  }
}

List<Map> _maps(dynamic v) => v is List ? v.whereType<Map>().toList() : const [];

String? _name(dynamic v) => v == null || '$v'.trim().isEmpty ? null : '$v'.trim();

/// 现在这个手柄的急停真的测过没有。它自己记着，换了手柄、更新过软件就不算；老软件不记，只看这次开机测没测过
bool _tested(Robot r, Map<String, dynamic>? test) {
  final row = _maps(mapOf(r.studioState?['onboarding'])?['rows']).where((e) => e['key'] == 'estop').firstOrNull;
  // marked：是人点的「已完成」，不是真按过
  if (row == null) return test?['state'] == 'passed';
  return row['state'] == 'ok' && row['marked'] == null;
}

PadEstop? _estopOf(Robot r, Map<String, dynamic> snap) {
  final estop = mapOf(snap['estop']), test = mapOf(snap['estop_test']);
  if (estop == null) return null;
  if (test?['failed_at'] == 'readback') return PadEstop.bad; // 上次测：松开 Select，它没卸力
  return switch (estop['state'] ?? (estop['ok'] == true ? 'ok' : null)) {
    'ok' => _tested(r, test) ? PadEstop.good : PadEstop.untested,
    'bad' => PadEstop.bad,
    _ => PadEstop.unsure,
  };
}

/// 没过的那一条：怎么了、怎么办；[button] 是点了能去解决的键
typedef _Fix = ({String say, String? button, void Function(BuildContext)? go});

_Fix _fixOf(Map c) {
  _Fix fix(String say, [String? button, void Function(BuildContext)? go]) => (say: say, button: button, go: go);
  final no = c['ok'] == false;
  final why = '${c['why'] ?? ''}';
  return switch (c['key']) {
    'pad' when no && why.contains('还没配') => fix('还没配过手柄，要在电脑版里配', '打开电脑版', openDesktopStudio),
    'pad' => fix(no ? '先打开手柄，它会自己连上' : '读不到手柄，等一会儿再看'),
    'padd' => fix('收不到手柄按键，关机再开试试'),
    'robotd' when why.contains('调舵机') => fix('正在调舵机，手柄先用不了'),
    'robotd' when why.contains('调试模式') => fix('标定没做完，还不能走', '去标定', openCalib),
    'robotd' => fix('它还没准备好，等一会儿。\n一直这样就扶住它，关电源再开。'),
    'netpad' => fix(no ? '它设成了网络手柄，蓝牙手柄和急停都不管用，要在电脑上改回来' : '手柄设置读不到，急停不一定管用，别用手柄走'),
    'input' => fix('收不到手柄按键，要在电脑版里重新配对', '打开电脑版', openDesktopStudio),
    _ => fix('「${c['label'] ?? c['key']}」没通过'),
  };
}

/// 最上面那张卡：现在这个手柄、急停管不管用；「按住 Select 2 秒会关机」一直在，没连上也在
class PadStatusCard extends StatelessWidget {
  const PadStatusCard({super.key});

  Widget _line(IconData icon, Color mark, Color ink, String text, [List<String> more = const []]) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Icon(icon, size: 21, color: mark),
      const SizedBox(width: 9),
      Expanded(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              text,
              style: TextStyle(fontSize: 15, height: 1.4, fontWeight: FontWeight.w600, color: ink),
            ),
            for (final m in more) Text(m, style: tBody),
          ],
        ),
      ),
    ],
  );

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final p = PadNow.of(r);
    final on = p.on == true;
    final (title, sub) = on
        ? (p.name ?? '手柄', '已连上')
        : p.on == false
        ? (p.never ? ('还没配过手柄', '要在电脑版里配') : ('没连上手柄', '打开手柄，它会自己连上'))
        : p.failed
        ? ('读不到手柄', '等一会儿再看，一直这样就关机再开')
        : ('正在读手柄…', null);
    return QCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (r.studioReady) ...[
            Row(
              children: [
                Container(
                  width: 46,
                  height: 46,
                  decoration: BoxDecoration(color: on ? Q.okSoft : Q.field, shape: BoxShape.circle),
                  child: Icon(Icons.sports_esports_rounded, color: on ? Q.okInk : Q.ink2),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(title, style: tItem.copyWith(fontSize: 17, height: 1.3)),
                      if (sub != null)
                        Text(
                          sub,
                          style: on ? tBody.copyWith(color: Q.okInk, fontWeight: FontWeight.w600) : tBody,
                        ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            if (p.never) ...[
              QButton.dark('打开电脑版', onTap: openDesktopBlockedWhy(r) != null ? null : () => openDesktopStudio(context)),
              const SizedBox(height: 12),
            ],
            if (p.estop case final e?) ...[_line(e.icon, e.mark, e.ink, e.text, p.fix), const SizedBox(height: 8)],
          ],
          _line(Icons.warning_rounded, Q.orange, Q.warnInk, '按住 Select 2 秒会关机'),
        ],
      ),
    );
  }
}

/// 配过的手柄：名字、连没连上
class PadKnownPage extends StatelessWidget {
  const PadKnownPage({super.key});

  /// 没配对好、或者关机再开以后不会自己连的：App 里修不了，要在电脑版里重新配
  static bool _broken(Map p) => p['paired'] == false || p['trusted'] == false;

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final pads = PadNow.of(r).pads;
    final blk = studioBlocker(context);
    return SubPage(
      title: '配过的手柄',
      children: [
        ?blk,
        if (blk == null && pads.isEmpty) noteCard('读不到手柄，等一会儿再看', warn: true),
        if (pads.isNotEmpty)
          QGroup([
            for (final p in pads)
              QRow(
                title: _name(p['name']) ?? '没名字的手柄',
                sub: _broken(p) ? '要在电脑版里重新配对' : (p['connected'] == true ? '已连上' : '没连上'),
                subColor: _broken(p) ? Q.warnInk : (p['connected'] == true ? Q.okInk : null),
              ),
          ]),
        if (pads.any(_broken)) ...[
          const SizedBox(height: 12),
          QButton.light('打开电脑版', onTap: openDesktopBlockedWhy(r) != null ? null : () => openDesktopStudio(context)),
        ],
        MoreInfo([
          for (final p in pads)
            kv(
              _name(p['name']) ?? '没名字的手柄',
              [
                if (p['mac'] != null) '${p['mac']}',
                if (p['paired'] == false) '没配对',
                if (p['trusted'] == false) '没信任',
              ].join(' · '),
            ),
        ]),
      ],
    );
  }
}

// ----------------------------------------------------------------------------
/// 测急停（原型 MePadEstop）。App 只发「开始看」/「不看了」（pad.op estop_test start / cancel），
/// 不发任何让它动的指令：站起来是用户按手柄 Start，卸力是用户按手柄 Select，Studio 在旁边看扭矩有没有真的关掉。
class PadEstopPage extends StatefulWidget {
  const PadEstopPage({super.key});
  @override
  State<PadEstopPage> createState() => _PadEstopPageState();
}

class _PadEstopPageState extends State<PadEstopPage> {
  static const _done = {'idle', 'passed', 'failed'};
  static const _at = {'need_torque': 0, 'armed': 1, 'pressed': 1, 'released': 2};

  /// 没通过时停在哪一步（照 Studio 网页 pad.js 的 FAIL_AT）、怎么办
  static const _fails = <String, (int, String)>{
    'torque': (0, '它没站起来。按 Start，等它站好再按 Select。'),
    'press': (1, '没收到 Select。Xbox 手柄上是「视图」键，Switch 是 −，PS 是 Create。'),
    'early_off': (1, '还没按 Select，它就已卸力。按 Start 站起来，再测一次。'),
    'long': (1, '按太久了，它可能正在坐下关机。等它停稳，关机了就重新开机，再测一次。'),
    'pressed_off': (1, '还没松开 Select，它就已卸力。按 Start 站起来，再测一次。'),
    'pressed_unknown': (1, '按得太快了。再测一次，按下停半秒再松开。'),
    'readback': (2, '松开 Select，它没卸力。托住它，点右上角「卸力」，还不行就关电源。'),
    'relax': (2, '测的时候有人点了「卸力」，这次不算。按 Start 站起来，再测一次。'),
    'studio': (2, '没测成，再测一次。'),
  };

  late final Robot _robot;
  bool _busy = false;
  // 这次测试是不是在这一页点开始的：是的话离开时替用户点「不测了」；别的页面（电脑）开始的不碰
  bool _startedHere = false;

  /// 上一次看到的测试。快照断了（太旧）还照它显示：正在测的时候按钮不会跳回「开始测」，没过的原因也还看得到
  Map<String, dynamic>? _last;
  String get _state => _last?['state']?.toString() ?? 'idle';

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
  }

  @override
  void dispose() {
    if (_startedHere && !_done.contains(_state)) {
      _robot.studioPad({'op': 'estop_test', 'action': 'cancel'}, log: true).then((_) {}, onError: (_) {});
    }
    super.dispose();
  }

  Future<void> _start() async {
    final yes = await confirmSheet(
      context,
      title: '先托住 ${_robot.duckName}',
      body: '放在架子上也行。短按 Select，它会马上软下来。\n别按住，按满 2 秒它会坐下并关机。',
      ok: '托住了，开始',
    );
    if (!yes || !mounted) return;
    setState(() => _busy = true);
    final sent = await _robot.run('开始测急停', () => _robot.studioPad({'op': 'estop_test', 'action': 'start'}, log: true));
    if (sent) _startedHere = true;
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _cancel() async {
    setState(() => _busy = true);
    final sent = await _robot.run('不测了', () => _robot.studioPad({'op': 'estop_test', 'action': 'cancel'}, log: true));
    if (sent) _startedHere = false;
    if (mounted) setState(() => _busy = false);
  }

  String _stepState(int i) {
    if (_state == 'passed') return 'ok';
    if (_state == 'failed') {
      final f = _fails[_last?['failed_at']]?.$1 ?? 2;
      return i < f ? 'ok' : (i == f ? 'fail' : 'todo');
    }
    final at = _at[_state];
    if (at == null) return 'todo';
    return i < at ? 'ok' : (i == at ? 'doing' : 'todo');
  }

  /// 一步：粗的是要做的，下面是要当心的
  Widget _step(int i, String s, String text, [String? care]) {
    final (bg, fg) = switch (s) {
      'ok' => (Q.ok, Colors.white),
      'doing' => (Q.accent, Colors.white),
      'fail' => (Q.danger, Colors.white),
      _ => (Q.field, Q.ink2),
    };
    return Padding(
      padding: EdgeInsets.only(top: i == 0 ? 0 : 14),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 28,
            height: 28,
            alignment: Alignment.center,
            decoration: BoxDecoration(color: bg, shape: BoxShape.circle),
            child: s == 'ok'
                ? Icon(Icons.check, size: 16, color: fg)
                : s == 'fail'
                ? Icon(Icons.close, size: 16, color: fg)
                : Text('${i + 1}', style: TextStyle(fontSize: 13, color: fg)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Padding(
                  padding: const EdgeInsets.only(top: 3),
                  child: Text(text, style: const TextStyle(fontSize: 16, height: 1.35, fontWeight: FontWeight.w600)),
                ),
                if (care != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(care, style: const TextStyle(fontSize: 14, height: 1.45, color: Q.warnInk)),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  /// 一张带颜色的卡：粗的是结果，下面是怎么办
  Widget _say(
    String title,
    List<String> lines, {
    required Color bg,
    required Color fg,
    String? button,
    VoidCallback? onTap,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: QCard(
      color: bg,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: TextStyle(fontSize: 17, height: 1.35, fontWeight: FontWeight.w700, color: fg),
          ),
          for (final l in lines)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(l, style: TextStyle(fontSize: 14, height: 1.5, color: fg)),
            ),
          if (button != null)
            Padding(
              padding: const EdgeInsets.only(top: 10),
              child: QButton.dark(button, height: 44, onTap: onTap),
            ),
        ],
      ),
    ),
  );

  static const _red = Color(0xFFFDE7E6);

  /// 还不能测：没过的检查，一条一句。[said]：上面那张卡说过「别用手柄走」了，这里只说怎么办
  Widget _notReady(List<Map> bad, bool said) {
    final fixes = [for (final c in bad) _fixOf(c)];
    final others = bad.where((c) => c['key'] != 'pad');
    final no = !said && others.any((c) => c['ok'] == false);
    final say = [for (final f in fixes) f.say];
    final act = fixes.where((f) => f.button != null).firstOrNull;
    final title = no ? PadEstop.bad.text : (said || others.isEmpty ? say.removeAt(0) : PadEstop.unsure.text);
    return _say(
      title,
      say,
      bg: no ? _red : Q.warnSoft,
      fg: no ? Q.dangerInk : Q.warnInk,
      button: act?.button,
      onTap: act == null ? null : () => act.go!(context),
    );
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    final snap = freshPad(r);
    final estop = mapOf(snap?['estop']);
    final test = mapOf(snap?['estop_test']);
    if (test != null) _last = test;
    final running = !_done.contains(_state);
    final checks = _maps(estop?['checks']);
    final ready = blk == null && test != null && estop?['ok'] == true;
    // 正在测的时候只说真的没过的；还没核对的先不打断
    final bad = checks.where((c) => running ? c['ok'] == false : c['ok'] != true).toList();
    final why = _last?['why']?.toString() ?? '';
    final held = numOf(test?['held_s']);
    final long = running && test?['held_long'] == true;
    final ms = numOf(test?['ms']);
    final live = mapOf(snap?['live']);
    final last = live?['state'] == 'attached' ? numOf(live?['last_ms']) : null;
    final failed = _state == 'failed' ? _last : null;

    return StudioView(
      route: '/pad',
      padVisible: true,
      watchPad: true,
      child: SubPage(
        relax: true,
        title: '测急停',
        children: [
          ?blk,
          if (blk == null && snap == null) noteCard('没读到手柄，等几秒', warn: true),
          if (blk == null && snap != null && (estop == null || test == null))
            fixBar('更新软件后才能测急停', '去更新', () => push(context, const UpdatePage())),
          const SizedBox(height: 10),
          if (long)
            _say(
              '快松开 Select！',
              ['${held == null ? '' : '已经按了 ${numText(held)} 秒，'}按满 2 秒它会坐下并关机'],
              bg: _red,
              fg: Q.dangerInk,
            ),
          if (_state == 'passed' && ready) _say('急停管用', ['按 Start，它就站起来'], bg: Q.okSoft, fg: Q.okInk),
          if (failed != null)
            _say(
              failed['failed_at'] == 'readback' ? PadEstop.bad.text : '急停没通过，别用手柄走',
              [_fails[failed['failed_at']]?.$2 ?? (why.isEmpty ? '再测一次' : why)],
              bg: _red,
              fg: Q.dangerInk,
            ),
          if (bad.isNotEmpty) _notReady(bad, failed != null),
          QCard(
            child: Column(
              children: [
                _step(0, _stepState(0), '托住它，按 Start 让它站起来'),
                _step(
                  1,
                  _stepState(1),
                  '短按一下 Select',
                  long
                      ? null
                      : _state == 'pressed'
                      ? '松开！${held == null ? '' : '已经按了 ${numText(held)} 秒'}'
                      : '${_state == 'need_torque' && why.isNotEmpty ? '先别按，等这一步亮了再按。\n' : ''}'
                            '它会马上软下来，一直托着。别按住，按满 2 秒会关机。',
                ),
                _step(2, _stepState(2), '等它卸力'),
              ],
            ),
          ),
          const SizedBox(height: 14),
          if (running)
            QButton.light('不测了', height: 52, busy: _busy, onTap: _cancel)
          else if (_state == 'passed')
            QButton.light('再测一次', height: 52, busy: _busy, onTap: ready ? _start : null)
          else
            QButton.dark(_state == 'idle' ? '开始测' : '再测一次', height: 52, busy: _busy, onTap: ready ? _start : null),
          if (checks.isNotEmpty)
            MoreInfo([
              for (final c in checks)
                kv(switch (c['key']) {
                  'pad' => '手柄连上了',
                  'padd' => '手柄服务开着',
                  'robotd' => '它准备好了',
                  'netpad' => '没开网络手柄',
                  'input' => '收得到按键',
                  _ => '${c['label'] ?? c['key']}',
                }, [c['ok'] == true ? '✓' : (c['ok'] == false ? '✗' : '？'), ?_name(c['why'])].join(' ')),
              if (last != null) kv('上次按手柄', last < 1000 ? '刚刚' : '${(last / 1000).floor()} 秒前'),
              if (ms != null) kv('上次测', '松开 Select 到卸力 ${ms.round()} 毫秒'),
              if (failed != null) kv('没通过', [why, ?_name(failed['fix'])].join('\n')),
            ]),
        ],
      ),
    );
  }
}
