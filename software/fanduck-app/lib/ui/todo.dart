import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'me_hw_battery.dart';
import 'me_pages.dart';
import 'me_sys_logs.dart';
import 'theme.dart';
import 'widgets.dart';

// 「要处理的事」：它自己报的（Studio state 帧的 todo），换成一句好懂的话，能去看的给一个键。
// 遥控页头像上的红点、设备页最上面那张卡、「要处理的事」那一页都从这里拿。

class DuckTodo {
  final String key, text;

  /// 多半是哪儿的毛病、还要注意什么
  final String? more;

  /// 要紧：先别让它走
  final bool urgent;

  /// 去哪一页看；没有就只说一句
  final void Function(BuildContext context)? go;

  /// 只是要等一会儿的，不用亮红点
  final bool quiet;
  const DuckTodo(this.key, this.text, {this.more, this.urgent = false, this.go, this.quiet = false});

  Color get bg => urgent ? const Color(0xFFFDE7E6) : Q.warnSoft;
  Color get ink => urgent ? Q.dangerInk : Q.warnInk;
}

/// 有舵机没反应时的那句话（「右膝、左踝没反应」）；都好、或者不知道是 null
String? servoTrouble(Robot r) {
  final sv = r.servos;
  final names = r.staleServos;
  if (names.isNotEmpty) return '${names.take(3).join('、')}${names.length > 3 ? '等 ${names.length} 个舵机' : ''}没反应';
  if (sv != null && sv.$1 < sv.$2) return '${sv.$2 - sv.$1} 个舵机没反应';
  return null;
}

/// 主程序在标定模式：能站不能走
bool calibUnfinished(Robot r) => r.posture == 'commissioning' || r.studioState?['mode'] == 'commissioning';

/// 现在要处理的事，要紧的在前。没登录、没连上时不知道，是空的
List<DuckTodo> todosOf(Robot r) {
  final out = <DuckTodo>[];
  void add(DuckTodo t) {
    if (!out.any((x) => x.key == t.key || x.text == t.text)) out.add(t);
  }

  void battery(BuildContext c) => push(c, const BatteryPage());
  void imu(BuildContext c) => openCalib(c, CalibTab.imu);
  void servos(BuildContext c) => openCalib(c, CalibTab.servo);
  void servo(String who) => add(DuckTodo('servo_stale', '$who，先别让它走', more: '看看插头松没松', urgent: true, go: servos));
  // 多数没电了也不会自己停；它的设置里开了「没电自动坐下关机」的才会，调舵机时也不管
  final empty = batteryEmptyNote(batteryInfo(r));
  final sv = servoTrouble(r);
  if (sv != null) servo(sv);
  if (calibUnfinished(r)) add(DuckTodo('calib', '标定没做完，还不能走', go: openCalib));
  for (final t in r.todo) {
    final bad = t['level'] == 'error', msg = '${t['msg'] ?? ''}';
    switch (t['key']) {
      case 'battery_low_volt' when msg.startsWith('电源'):
        // 没装电池，接着可调电源在用
        add(DuckTodo('battery', '电源电压低，检查电源和线', urgent: true, go: battery));
      case 'battery' || 'battery_low_volt':
        add(
          bad
              ? DuckTodo(
                  'battery',
                  '电量低，先让它坐下充电',
                  more: '$empty。卸力以后也在耗电，不用就关电源、取下电池。',
                  urgent: true,
                  go: battery,
                )
              : DuckTodo('battery', '电量不多了，准备充电', go: battery),
        );
      case 'imu_frozen' || 'imu_missing':
        add(DuckTodo('imu', '平衡传感器没反应，先别让它走', more: '看看它的线松没松', urgent: true, go: imu));
      case 'imu_unverified':
        // 标定没做完时上面已经说了
        if (!calibUnfinished(r)) add(DuckTodo('imu', '平衡传感器没校准，走路会往前冲', go: imu));
      case 'servo_stale':
        if (sv == null) servo('有舵机没反应');
      case 'cpu':
        // 「不是热的」：系统把速度压低了，和温度没关系
        add(
          msg.contains('热的')
              ? DuckTodo('cpu', '主板变慢了，动作可能会卡', go: battery)
              : DuckTodo(
                  'cpu',
                  msg.contains('过热') ? '主板太烫，动作会变慢' : '主板有点烫',
                  more: '让它歇一会儿，或者加个散热片、小风扇',
                  go: battery,
                ),
        );
      case 'loop':
        add(DuckTodo('loop', '它反应变慢了，动作可能会卡', go: battery));
      case 'walk_unloaded':
        add(DuckTodo('walk_unloaded', '走路模型没装上，能站不能走', urgent: true, go: (c) => push(c, const ModelsPage())));
      case 'absent':
        add(const DuckTodo('absent', '它没反应，先扶住它', more: '舵机可能还使着劲，别硬掰。一直这样就关电源再开', urgent: true));
      case 'servo_session':
        add(DuckTodo('servo_session', '正在调舵机，现在遥控不了', go: (c) => push(c, const CalibZeroPage()), quiet: true));
      case 'starting':
        // 卡在等什么，它自己说得出来的有这两种
        const stuck = '一直这样就关机，看看线松没松';
        add(switch (msg) {
          _ when msg.contains('IMU') => DuckTodo('starting', '它还在启动，在等平衡传感器', more: stuck, go: imu, quiet: true),
          _ when msg.contains('总线') => DuckTodo('starting', '它还在启动，在等舵机', more: stuck, go: servos, quiet: true),
          _ when msg.contains('一直') => const DuckTodo('starting', '它一直在启动', more: '能用就不用管，不行就关机再开', quiet: true),
          _ => const DuckTodo('starting', '它还在启动，稍等', quiet: true),
        });
      case 'health':
        add(const DuckTodo('health', '电量、温度读不到了，关机再开试试'));
      default:
        // 新软件多报的：它的原话，前半句当标题，剩下的和它的建议写在下面
        final at = msg.indexOf(RegExp('[：:，,。；;]'));
        final head = (at < 0 ? msg : msg.substring(0, at)).trim();
        final rest = [if (at >= 0) msg.substring(at + 1).trim(), '${t['hint'] ?? ''}'.trim()].where((s) => s.isNotEmpty).join('\n');
        if (head.isEmpty) break;
        add(
          DuckTodo(
            '${t['key'] ?? head}',
            head,
            more: rest.isEmpty ? null : rest,
            urgent: bad,
            go: (c) => push(c, const MeSysLogsPage(warnOnly: true)),
          ),
        );
    }
  }
  return [...out.where((t) => t.urgent), ...out.where((t) => !t.urgent)];
}

/// 头像上的红点：有没看过的才亮；打开设备页就灭，再出新的再亮
class TodoSeen {
  static TodoSeen of(Robot r) => r.ext<TodoSeen>((_) => TodoSeen());
  final _seen = <String>{};
  int? _duck;

  Set<String> _now(Robot r) {
    if (_duck != r.duckNo) {
      _duck = r.duckNo; // 换了一只：重新算
      _seen.clear();
    }
    return {for (final t in todosOf(r)) if (!t.quiet) t.key};
  }

  bool fresh(Robot r) {
    if (!r.studioReady) return false;
    final now = _now(r);
    _seen.retainWhere(now.contains); // 好了又坏的，再亮一次
    return now.any((k) => !_seen.contains(k));
  }

  void mark(Robot r) {
    if (r.studioReady) _seen.addAll(_now(r));
  }
}

/// 设备页最上面那张卡点开：一件一张，要紧的是红的
class TodoPage extends StatelessWidget {
  const TodoPage({super.key});
  @override
  Widget build(BuildContext context) {
    final blk = studioBlocker(context);
    final list = todosOf(robotOf(context));
    return SubPage(
      title: '要处理的事',
      children: [
        ?blk,
        const SizedBox(height: 6),
        if (blk == null && list.isEmpty)
          const QCard(
            child: Row(
              children: [
                Icon(Icons.check_circle, color: Q.ok, size: 22),
                SizedBox(width: 10),
                Text('都好了', style: tItem),
              ],
            ),
          ),
        for (final t in list) _TodoCard(t),
      ],
    );
  }
}

/// 一件事的字。[brief]：只写那一句，别的点进去看
class TodoText extends StatelessWidget {
  final DuckTodo t;
  final bool brief;
  const TodoText(this.t, {super.key, this.brief = false});
  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(t.text, style: TextStyle(fontSize: 16, height: 1.4, fontWeight: FontWeight.w700, color: t.ink)),
      if (!brief && t.more != null)
        Padding(
          padding: const EdgeInsets.only(top: 2),
          child: Text(t.more!, style: TextStyle(fontSize: 13, height: 1.45, color: t.ink)),
        ),
    ],
  );
}

class _TodoCard extends StatelessWidget {
  final DuckTodo t;
  const _TodoCard(this.t);
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: QCard(
      color: t.bg,
      padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
      child: Row(
        children: [
          Expanded(child: TodoText(t)),
          if (t.go != null) ...[
            const SizedBox(width: 12),
            QButton.light('去看', height: 42, expand: false, onTap: () => t.go!(context)),
          ],
        ],
      ),
    ),
  );
}
