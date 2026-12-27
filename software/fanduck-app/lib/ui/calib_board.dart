import 'package:material_ui/material_ui.dart';

import '../robot/calib_zero.dart';
import 'calib_step.dart';
import 'home_power.dart';
import 'theme.dart';
import 'widgets.dart';

/// 「+1.2°」「−0.3°」
String signed(double deg) => '${deg >= .05 ? '+' : (deg <= -.05 ? '−' : '')}${deg.abs().toStringAsFixed(1)}°';

/// 调零位的列表，照电脑版舵机页（Studio web/servo.js）搬的：15 颗分三组，每颗「保持」「中位」，
/// 点开一颗有滑块、− ＋ 和读数；上面是全部保持、全部回零位、一键校准、撤销。
/// 和那边不一样的两处：滑块松手才转，而且慢（一秒最多 45 度）；「中位」先撑住再量。
class CalibBoard extends StatefulWidget {
  final ZeroDesk desk;
  final Widget note;
  final Widget Function(ZeroPart p) pic;
  final VoidCallback onZero, onUndo, onGuide, onMain;
  final void Function(List<int> ids) onMid;
  final String mainText;

  /// 一打开就点开哪颗
  final int? open;
  const CalibBoard({
    super.key,
    required this.desk,
    required this.note,
    required this.pic,
    required this.onZero,
    required this.onMid,
    required this.onUndo,
    required this.onGuide,
    required this.mainText,
    required this.onMain,
    this.open,
  });
  @override
  State<CalibBoard> createState() => _CalibBoardState();
}

class _CalibBoardState extends State<CalibBoard> {
  late int? _open = widget.open;

  /// 正在给哪几颗记零位：「别动」写在那颗的键上
  List<int> _mids = const [];

  ZeroDesk get desk => widget.desk;
  static final _all = [for (final p in ZeroPart.values) ...p.ids];

  void _mid(List<int> ids) {
    _mids = ids;
    widget.onMid(ids);
  }

  @override
  Widget build(BuildContext context) {
    final busy = desk.doing, moving = busy == 'look' || busy == 'turn', idle = busy == null && !desk.checking;
    final up = _all.every((i) => desk.holds(i) == true);
    final part = ZeroPart.values.firstWhere((p) => p.ids.contains(_open), orElse: () => ZeroPart.left);
    return StepPage(
      title: '调零位',
      relaxNow: moving || busy == 'zero',
      button: moving ? '停' : widget.mainText,
      busy: busy == 'undo' || busy == 'close',
      onTap: moving ? desk.halt : (idle ? widget.onMain : null),
      children: [
        widget.note,
        if (desk.checking) ...[waitCard('断了一下，正在看记上没有。先别动它'), const SizedBox(height: 10)],
        if (desk.latched) ...[noteCard(desk.holding > 0 ? '还有舵机硬着，再点一次「卸力」' : '它软下来了，先扶住', warn: true, top: 0), const SizedBox(height: 10)],
        if (desk.hot.isNotEmpty) ...[noteCard('${jointNames(desk.hot)}很烫，松开歇一会儿', warn: true, top: 0), const SizedBox(height: 10)],
        if (desk.silent.isNotEmpty) ...[noteCard('${jointNames(desk.silent)}没反应，看看插头松没松', warn: true, top: 0), const SizedBox(height: 10)],
        QCard(child: Center(child: SizedBox(height: picHeight(context) * .8, child: widget.pic(part)))),
        const SizedBox(height: 10),
        ServoTools(
          onZero: idle ? widget.onZero : null,
          holdText: up ? '全部松开' : '全部保持',
          onHold: idle ? () => up ? _loosen() : desk.hold(_all, true) : null,
          midText: busy == 'zero' && _mids.length > 1 ? '别动' : '一键校准',
          onMid: idle ? () => _mid(_all) : null,
          onUndo: idle && desk.canRestore ? widget.onUndo : null,
        ),
        for (final p in ZeroPart.values) ...[
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 16, 4, 6),
            child: Text(p.name, style: tSection),
          ),
          QGroup([for (final i in p.ids) _row(i, idle)]),
        ],
        Padding(padding: const EdgeInsets.fromLTRB(4, 14, 4, 4), child: LinkText('照着图一步步调', onTap: () => idle ? widget.onGuide() : null)),
      ],
    );
  }

  Future<void> _loosen() async {
    final ok = await askSheet(context, title: '先扶住它', lines: const ['它会马上软下来。'], ok: '松开', okColor: Q.solid);
    if (ok) await desk.hold(_all, false);
  }

  Widget _row(int id, bool idle) {
    final raw = desk.raw(id), held = desk.holds(id) == true, open = _open == id;
    final mark = desk.nudged.contains(id) ? ' · 没记' : (desk.touched.contains(id) && desk.done.contains(id) ? ' · 记好了' : '');
    final counting = desk.doing == 'zero' && _mids.length == 1 && _mids.first == id;
    final now = raw == null ? null : ZeroDesk.degOf(raw - ZeroDesk.mid);
    return ServoRow(
      id: id,
      deg: now,
      mark: mark,
      held: held,
      midText: counting ? '别动' : '中位',
      onTap: () => setState(() => _open = open ? null : id),
      onHold: idle ? () => desk.hold([id], !held) : null,
      onMid: idle ? () => _mid([id]) : null,
      more: open
          ? ServoMore(
              id: id,
              deg: now,
              held: held,
              row: desk.row(id),
              onNudge: idle && held ? (deg) => desk.nudge(id, deg) : null,
              onTurn: idle && held ? (deg) => desk.turn(id, ZeroDesk.mid + (deg * 4096 / 360).round()) : null,
            )
          : null,
    );
  }
}

/// 上面四个键：两排。标定 › 舵机 和调的时候那一页同一个样子
class ServoTools extends StatelessWidget {
  final VoidCallback? onZero, onHold, onMid, onUndo;
  final String holdText, midText;
  const ServoTools({super.key, this.onZero, this.onHold, this.onMid, this.onUndo, this.holdText = '全部保持', this.midText = '一键校准'});
  @override
  Widget build(BuildContext context) => Column(
    children: [
      Row(
        children: [
          Expanded(child: QButton('回零位', height: 48, shrink: true, onTap: onZero)),
          const SizedBox(width: 8),
          Expanded(child: QButton.soft(holdText, height: 48, shrink: true, onTap: onHold)),
        ],
      ),
      const SizedBox(height: 8),
      Row(
        children: [
          Expanded(child: QButton.soft(midText, height: 48, shrink: true, onTap: onMid)),
          const SizedBox(width: 8),
          Expanded(child: QButton.soft('撤销上一次', height: 48, shrink: true, onTap: onUndo)),
        ],
      ),
    ],
  );
}

/// 一颗一行：名字、编号和角度、「保持 / 松」、「中位」；点开了下面是 [more]
class ServoRow extends StatelessWidget {
  final int id;
  final double? deg;
  final String mark, midText;
  final bool held;
  final VoidCallback onTap;
  final VoidCallback? onHold, onMid;
  final Widget? more;
  const ServoRow({super.key, required this.id, this.deg, this.mark = '', this.midText = '中位', required this.held, required this.onTap, this.onHold, this.onMid, this.more});
  @override
  Widget build(BuildContext context) {
    final name = jointName(id);
    return Column(
      children: [
        InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(14, 6, 8, 6),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(name, style: tItem.copyWith(fontSize: 15)),
                      Text('$id · ${deg == null ? '读不到' : signed(deg!)}$mark', style: tSmall),
                    ],
                  ),
                ),
                const SizedBox(width: 4),
                Semantics(
                  toggled: held,
                  label: name,
                  child: QButton(
                    held ? '保持' : '松',
                    height: 44,
                    expand: false,
                    fontSize: 14,
                    bg: held ? Q.okSoft : Q.field,
                    fg: held ? Q.okInk : Q.inkm,
                    onTap: onHold,
                  ),
                ),
                const SizedBox(width: 4),
                Semantics(
                  label: name,
                  child: QButton(midText, height: 44, expand: false, fontSize: 14, bg: Q.solid, onTap: onMid),
                ),
              ],
            ),
          ),
        ),
        ?more,
      ],
    );
  }
}

/// 点开的一颗：滑块（松手才转）、− ＋、读数
class ServoMore extends StatefulWidget {
  final int id;
  final double? deg;
  final bool held;
  final Map? row;
  final void Function(double deg)? onNudge;
  final Future<void> Function(double deg)? onTurn;
  const ServoMore({super.key, required this.id, this.deg, required this.held, this.row, this.onNudge, this.onTurn});
  @override
  State<ServoMore> createState() => _ServoMoreState();
}

class _ServoMoreState extends State<ServoMore> {
  double? _drag;
  static const span = 90.0;

  Widget _key(IconData icon, String say, double deg) => Semantics(
    button: true,
    label: '${jointName(widget.id)}$say 1 度',
    excludeSemantics: true,
    child: IconButton.filledTonal(
      style: IconButton.styleFrom(minimumSize: const Size(48, 48), backgroundColor: Q.field, foregroundColor: Q.inkm),
      icon: Icon(icon),
      onPressed: widget.onNudge == null ? null : () => widget.onNudge!(deg),
    ),
  );

  String? _num(String k, String unit, [int d = 0]) => widget.row?[k] is num ? '${(widget.row![k] as num).toStringAsFixed(d)}$unit' : null;

  @override
  Widget build(BuildContext context) {
    final can = widget.onTurn != null;
    final facts = [?_num('volt', ' V', 1), ?_num('temp', '°C'), if (_num('load', '') case final String x) '负载 $x', if (_num('raw', '') case final String x) '读数 $x'];
    return Padding(
      padding: const EdgeInsets.fromLTRB(8, 0, 8, 10),
      child: Column(
        children: [
          Row(
            children: [
              _key(Icons.remove_rounded, '减', -1),
              Expanded(
                child: Slider(
                  min: -span,
                  max: span,
                  value: (_drag ?? widget.deg ?? 0).clamp(-span, span),
                  activeColor: Q.accent,
                  semanticFormatterCallback: (v) => signed(v),
                  onChanged: can ? (v) => setState(() => _drag = v) : null,
                  onChangeEnd: can
                      ? (v) async {
                          await widget.onTurn!(v);
                          if (mounted) setState(() => _drag = null);
                        }
                      : null,
                ),
              ),
              _key(Icons.add_rounded, '加', 1),
            ],
          ),
          Text(
            _drag != null ? '转到 ${signed(_drag!)}' : (widget.held ? facts.join(' · ') : '松着：可以用手摆。点一下「松」就保持住'),
            style: tSmall,
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }
}
