// 标定 › 总览：还差几步，每一步做没做。这一页只看，点一行直接去做那一步。
import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'calib_imu_run.dart';
import 'calib_save.dart';
import 'me_hw_common.dart';
import 'me_hw_pad.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

/// 它报的标定清单（state 帧里的 onboarding）。字段照 Studio 的 onboard.py：
/// {header:{ok, kind, text}, rows:[{key, n, title, state: ok|skip|todo|no|unk, text, note, marked}], next, all_done}。
/// 只读：这里什么指令都不发，要做的都在点进去的那一页里。
class SetupView {
  final List<Map<String, dynamic>> rows;
  final Map<String, dynamic>? header;
  final String? next;
  final bool allDone;
  SetupView._(this.rows, this.header, this.next, this.allDone);

  /// 读不到（没连上、这只不给清单、形状不认识）是 null
  static SetupView? of(Robot r) {
    final o = r.studioState?['onboarding'];
    if (o is! Map || o['rows'] is! List) return null;
    final rows = (o['rows'] as List)
        .whereType<Map>()
        .map((e) => Map<String, dynamic>.from(e))
        .toList();
    if (rows.isEmpty) return null;
    final done = o['all_done'] is bool
        ? o['all_done'] as bool
        : rows.every((e) => e['state'] == 'ok' || e['state'] == 'skip');
    return SetupView._(
      rows,
      o['header'] is Map ? Map<String, dynamic>.from(o['header'] as Map) : null,
      o['next']?.toString(),
      done,
    );
  }

  /// 这一步它说做好了没有
  bool ok(String key) => rows.any((e) => e['key'] == key && e['state'] == 'ok');

  int get total => rows.length;
  int get done =>
      rows.where((e) => e['state'] == 'ok' || e['state'] == 'skip').length;

  /// 还差几步：它判成 todo / no 的
  int get left =>
      rows.where((e) => e['state'] == 'todo' || e['state'] == 'no').length;
  int get unknown => rows.where((e) => e['state'] == 'unk').length;

  String get headline {
    if (allDone) return '都标定好了';
    if (left > 0) return '还差 $left 步';
    return unknown == total ? '还看不出差几步' : '有 $unknown 步不确定';
  }

  /// 它现在不正常时补一句（header 里是给电脑版写的原话，换成好懂的）；正常是 null
  String? get trouble {
    final h = header;
    if (h == null || h['ok'] == true) return null;
    final text = '${h['text'] ?? ''}';
    return switch (h['kind']) {
      'servo' => '正在调舵机，现在遥控不了',
      'absent' => '它没反应，先扶住它。一直这样就关电源再开。',
      'stuck_calib' => '现在还站不起来',
      'commissioning' => text.contains('出错') ? '舵机没反应，看看插头松没松' : '现在还不能走',
      'starting' when text.contains('一直') => '它一直在启动。能用就不用管，不行就关机再开。',
      'starting' when text.contains('IMU') => '它在等平衡传感器。一直这样就关机，看看线松没松。',
      'starting' when text.contains('总线') => '它在等舵机。一直这样就关机，看看线松没松。',
      'starting' || 'connecting' => '它还在启动，稍等',
      'error' => null, // 清单没算出来：大字已经说了
      _ => '它还没准备好',
    };
  }
}

class SetupListPage extends StatelessWidget {
  const SetupListPage({super.key});

  /// 六步的名字，按它给的 key 对
  static const _names = <String, String>{
    'servo': '舵机零位',
    'imu': 'IMU 方向',
    'commit': '保存',
    'pad': '手柄',
    'estop': '急停',
    'walk': '走几步试试',
  };

  static String _name(Map<String, dynamic> row) =>
      _names[row['key']] ?? row['title']?.toString() ?? '第 ${row['n'] ?? '?'} 步';

  /// 做过的去看看好不好，没做的直接去做
  void _go(BuildContext context, String? key, bool ok) {
    switch (key) {
      case 'servo':
        openCalib(context, CalibTab.servo);
      case 'imu':
        ok ? openCalib(context, CalibTab.imu) : push(context, const ImuRunPage());
      case 'pad':
        push(context, const PadPage());
      case 'estop':
        push(context, const PadEstopPage());
      case 'walk':
        goTab(context, HomeTab.remote);
      case 'commit':
        push(context, const CalibSavePage());
      default:
        openDesktopStudio(context);
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    final v = SetupView.of(r);
    final st = r.studioState;
    // 刚连上还没收到，或者它刚开机、还没算出来
    final waiting = st == null || st.containsKey('onboarding') && st['onboarding'] == null;
    return SubPage(
      title: '标定',
      children: [
        if (blk != null)
          blk
        else ...[
          if (waiting)
            loadingCard
          else if (v == null)
            needUpdate(context, what: '标定步骤')
          else ...[
            _head(v),
            const SizedBox(height: 10),
            QGroup([
              for (final row in v.rows)
                _StepRow(
                  row: row,
                  name: _name(row),
                  current: !v.allDone && row['key'] == v.next,
                  onTap: () => _go(context, row['key']?.toString(), row['state'] == 'ok'),
                ),
            ]),
            MoreInfo(_details(r, v)),
          ],
        ],
      ],
    );
  }

  Widget _head(SetupView v) {
    final trouble = v.trouble;
    return StatusCard(
      v.headline,
      color: v.allDone ? Q.okInk : null,
      below: [
        if (!v.allDone) ...[
          const SizedBox(height: 10),
          Semantics(
            label: '完成 ${v.done} / ${v.total}',
            child: LinearProgressIndicator(
              value: v.done / v.total,
              minHeight: 6,
              borderRadius: BorderRadius.circular(3),
              color: Q.accent,
              backgroundColor: Q.field,
            ),
          ),
        ],
        if (trouble != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(trouble, style: tBody.copyWith(color: Q.accentInk)),
          ),
      ],
    );
  }

  /// 每一步它是怎么判的，原话
  static List<Widget> _details(Robot r, SetupView v) {
    final now = r.studioState?['mode'] == 'motion' ? '能站能走' : r.postureText;
    final head = v.header?['ok'] == true ? null : v.header?['text']?.toString();
    return [
      if (now != null) infoRow('它现在', now),
      if (head != null && head.isNotEmpty) infoRow('它的原话', head),
      for (final row in v.rows)
        if ([
              if (row['marked'] == 'done') '手动标了完成',
              for (final k in ['text', 'note'])
                if ('${row[k] ?? ''}'.isNotEmpty) '${row[k]}',
            ]
            case final said when said.isNotEmpty)
          infoRow(_name(row), said.join('\n')),
    ];
  }
}

class _StepRow extends StatelessWidget {
  final Map<String, dynamic> row;
  final String name;

  /// 下一个要做的：标出来
  final bool current;
  final VoidCallback onTap;
  const _StepRow({
    required this.row,
    required this.name,
    required this.current,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final ok = row['state'] == 'ok';
    final (tag, color) = switch (row['state']) {
      'ok' => ('完成', Q.okInk),
      'skip' => ('跳过了', Q.ink2),
      'todo' || 'no' => current ? ('去做', Q.accentInk) : ('没做', Q.ink2),
      _ => ('不确定', Q.ink2),
    };
    return InkWell(
      onTap: onTap,
      child: Container(
        color: current ? Q.accentSofter : null,
        constraints: const BoxConstraints(minHeight: 52),
        padding: const EdgeInsets.fromLTRB(14, 9, 8, 9),
        child: Row(
          children: [
            Container(
              width: 26,
              height: 26,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: ok ? Q.ok : (current ? Q.accent : Q.field),
              ),
              child: Text(
                ok ? '✓' : '${row['n'] ?? ''}',
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                  color: ok || current ? Colors.white : Q.inkm,
                ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(child: Text(name, style: tItem.copyWith(fontSize: 15.5))),
            const SizedBox(width: 6),
            Text(
              tag,
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: color),
            ),
            const Icon(Icons.chevron_right, color: Q.ink3, size: 20),
          ],
        ),
      ),
    );
  }
}
