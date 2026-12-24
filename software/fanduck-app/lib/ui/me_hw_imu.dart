import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'me_hw_common.dart';
import 'me_hw_servo.dart' show servoSessionOpen;
import 'theme.dart';
import 'widgets.dart';

/// IMU 页的只读部分。数据：
///   state 帧：imu{status(missing|frozen|unverified|ok), source}、tilt_deg、
///     guard（主程序的 home_start_guard：max_joint_error_deg、tilt_tolerance_deg …）
///   t:'imu' 帧（Studio 每 0.5 秒推一次）：source、reader{state, errors}、temperature_c
/// 有哪个字段显示哪一行，没有就不显示。字段照 microduck-replica studio/state.py、imu.py 写的，真机上还没对过。

const _chipCn = <String, String>{
  'bus': '总线小板（ID 200）',
  'bno08x': 'BNO085',
  'lsm6dsv16x': 'LSM6DSV16X',
};

/// 歪多少度以内才让走，主程序自己报的；没报是 null
num? _tolerance(Robot r) => numOf(mapOf(r.studioState?['guard'])?['tilt_tolerance_deg']);

String _deg(num v) => '${v.toStringAsFixed(1)}°';

/// 现在好不好，一句话
class ImuStatusCard extends StatelessWidget {
  const ImuStatusCard({super.key});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final tilt = r.tiltDeg, limit = _tolerance(r);
    final (text, color) = switch (r.imuStatus) {
      'ok' when tilt == null => ('正常', Q.okInk),
      'ok' when limit != null && tilt! > limit => ('歪了 ${_deg(tilt)}，扶正才能走', Q.accentInk),
      'ok' => ('正常', Q.okInk),
      'unverified' => ('没校准，走路会往前冲', Q.accentInk),
      'frozen' || 'missing' => ('没反应，先别让它走', Q.dangerInk),
      _ => (servoSessionOpen(r) ? '正在调舵机，读不到' : '还没读到', Q.ink2),
    };
    return StatusCard(
      text,
      label: '平衡传感器（IMU）',
      color: color,
      below: [
        if (const {'frozen', 'missing'}.contains(r.imuStatus)) const Text('看看它的线松没松', style: tBody),
      ],
    );
  }
}

/// 芯片、角度、读数这几行；没报的不列
List<Widget> imuDetailRows(Robot r) {
  final st = r.studioState;
  final f = freshFrame(r, 'imu');
  final source = (f?['source'] ?? mapOf(st?['imu'])?['source'])?.toString();
  final err = numOf(mapOf(st?['guard'])?['max_joint_error_deg']);
  final reader = mapOf(f?['reader']);
  final errors = numOf(reader?['errors']);
  final state = switch (r.imuStatus == 'frozen' ? 'frozen' : reader?['state'] ?? r.imuStatus) {
    'streaming' => '正常',
    'frozen' => '卡住了',
    'missing' => '没读到',
    'ok' || 'unverified' || null => null,
    final other => '$other',
  };
  final temp = numOf(f?['temperature_c']);
  final tilt = r.tiltDeg, limit = _tolerance(r);
  final now = servoSessionOpen(r) ? '正在调舵机' : r.postureText;
  return [
    if (tilt != null) infoRow('歪了', _deg(tilt)),
    if (limit != null) infoRow('歪多少还能走', '${numText(limit)}° 以内'),
    if (err != null) infoRow('离站好最多差', _deg(err)),
    if (now != null) infoRow('它现在', now),
    if (source != null && source.isNotEmpty) infoRow('芯片', _chipCn[source] ?? source),
    if (state != null || errors != null)
      infoRow('读数', [?state, if (errors != null) '读错 ${errors.round()} 次'].join(' · ')),
    if (temp != null) infoRow('芯片温度', '${temp.toStringAsFixed(1)}°C'),
  ];
}
