import 'package:material_ui/material_ui.dart';

import '../robot/calib_zero.dart';
import 'setup_list.dart';
import 'calib_board.dart';
import 'calib_imu_run.dart';
import 'calib_save.dart';
import 'calib_zero.dart';
import 'home_power.dart';
import 'me_hw_common.dart';
import 'me_hw_servo.dart';
import 'me_pages.dart';
import 'theme.dart';
import 'widgets.dart';

/// 标定 › 舵机：点进来就是 15 颗的列表，和电脑版一个样子。平时只看读数，不碰它；
/// 点「回零位」「保持」「中位」才接手（它会软下来，先叫人扶住），接好以后接着做刚点的那件。
class ServoPage extends StatefulWidget {
  const ServoPage({super.key});
  @override
  State<ServoPage> createState() => _ServoPageState();
}

class _ServoPageState extends State<ServoPage> {
  int? _open;

  Future<void> _do(ServoDo what, List<int> ids) async {
    final r = RobotScope.read(context), desk = ZeroDesk.of(r);
    // 已经在调了、没启动好：那一页自己会说
    if (desk.phase != DeskPhase.closed) return push(context, const CalibZeroPage());
    if (what == ServoDo.zero) {
      if (desk.lookBlock case final String why) return r.toast(why);
      final ok = await askSheet(
        context,
        title: '双手托住 ${r.duckName}',
        lines: ['脚离开桌面，手别放在关节缝里。', '它先软下来，再自己慢慢伸直。', if (desk.onlySaid) '零位不是在这里调的，看着不对就点「停」。'],
        ok: '托好了，开始',
        okColor: Q.solid,
      );
      if (!ok) return;
    } else if (!desk.soft && !await okToRelaxFor(context, r)) {
      return;
    }
    if (mounted) push(context, CalibZeroPage(first: (what, ids)));
  }

  /// 按舵机号找这一行：还没推逐颗读数时只有名字和角度
  static Map? _rowOf(List<Map> rows, int id) {
    for (final x in rows) {
      if (x['id'] == id || '${x['en']}'.replaceAll(' ', '_') == zeroJoints[id]) return x;
    }
    return null;
  }

  List<Widget> _list(List<Map> rows) => [
    ServoTools(
      onZero: () => _do(ServoDo.zero, const []),
      onHold: () => _do(ServoDo.hold, zeroJoints.keys.toList()),
      onMid: () => _do(ServoDo.mid, zeroJoints.keys.toList()),
    ),
    for (final p in ZeroPart.values) ...[
      Padding(padding: const EdgeInsets.fromLTRB(4, 14, 4, 6), child: Text(p.name, style: tSection)),
      QGroup([for (final i in p.ids) _row(i, _rowOf(rows, i))]),
    ],
    const SizedBox(height: 14),
  ];

  Widget _row(int id, Map? x) {
    final deg = x?['deg'] is num && x?['fresh'] != false ? (x!['deg'] as num).toDouble() : null, held = x?['torque'] == 1;
    return ServoRow(
      id: id,
      deg: deg,
      held: held,
      onTap: () => setState(() => _open = _open == id ? null : id),
      // 现在撑着的，点一下是要松开：接手以后本来就是松的
      onHold: () => _do(ServoDo.hold, held ? const [] : [id]),
      onMid: () => _do(ServoDo.mid, [id]),
      more: _open != id
          ? null
          : ServoMore(id: id, deg: deg, held: held, row: x, onNudge: (_) => _do(ServoDo.hold, [id]), onTurn: (_) => _do(ServoDo.hold, [id])),
    );
  }

  Future<void> _reboot(BuildContext context) async {
    final r = RobotScope.read(context);
    final ok = await askSheet(
      context,
      title: '重启 ${r.duckName} 的舵机？',
      lines: const ['先扶住它，或者放平在桌上。它会软下来，不会自己站起来。', '舵机过载锁住、不听指令时用。'],
      ok: '重启',
    );
    if (ok) r.rebootMotors();
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    final session = servoSessionOpen(r);
    final silent = silentText(r);
    // 出厂的零位和 IMU 都调过才肯存：先带去校准 IMU，和调零位那页一样
    final imuFirst = r.studioState?['mode'] == 'commissioning' && !(SetupView.of(r)?.ok('imu') ?? true);
    // 逐颗读数：这一页开着时让 Studio 推舵机帧（心跳 route '/servos'），只看，不开舵机会话、不上力不卸力。
    // 正在调舵机时这边不占舵机页的位置，免得影响 Studio 的自动交还
    return StudioView(
      route: '/servos',
      enabled: !session,
      child: SubPage(
        title: '舵机',
        children: [
          if (blk != null) ...[blk, const SizedBox(height: 10)],
          // 重启舵机走蓝牙也行：手机和它不在一个 WiFi、还没登录时照样能点
          if (blk == null || r.linked) ...[
            if (session)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: fixBar('正在调舵机，现在遥控不了', '接着调', () => push(context, const CalibZeroPage()), top: blk == null ? 0 : 10),
              ),
            if (blk == null && !session && ZeroDesk.of(r).unsaved)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: fixBar(
                  '零位还没保存',
                  imuFirst ? '去校准 IMU' : '保存',
                  () => push(context, imuFirst ? const ImuRunPage() : const CalibSavePage()),
                  top: 0,
                ),
              ),
            if (silent != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: QCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(silent, style: tItem.copyWith(color: Q.dangerInk, height: 1.4)),
                      const Text('先别让它走，看看插头松没松', style: tBody),
                    ],
                  ),
                ),
              ),
            if (blk == null && !session && servoRows(r).isNotEmpty)
              ..._list(servoRows(r))
            // 只连着蓝牙，或者有人在调：只列读数。有人在调时，没推新的过来，手里的角度是调之前的，不列
            else if ((!session || servoFrame(r) != null) && (blk == null || servoRows(r).isNotEmpty))
              const ServoReadings(key: ValueKey('each')),
            const ServoTiles(),
            QButton.soft(
              '重启舵机',
              busy: r.busy.contains('重启舵机'),
              onTap: session ? null : () => _reboot(context),
            ),
          ],
        ],
      ),
    );
  }
}
