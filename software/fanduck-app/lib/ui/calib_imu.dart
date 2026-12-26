import 'package:material_ui/material_ui.dart';

import 'calib_imu_run.dart';
import 'me_hw_imu.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'widgets.dart';

/// 标定 › IMU：平衡传感器好不好、现在歪多少，校准。
class ImuPage extends StatelessWidget {
  const ImuPage({super.key});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    // 只看，不发任何 imu.op。不切心跳 route 到 '/imu'：那会让 Studio 10 次 / 秒推 imu，这页用的读数状态帧里都有
    return SubPage(
      title: '平衡传感器（IMU）',
      children: [
        if (blk != null)
          blk
        else ...[
          const ImuStatusCard(),
          const SizedBox(height: 10),
          QButton('校准', onTap: () => push(context, const ImuRunPage())),
          MoreInfo(imuDetailRows(r)),
        ],
      ],
    );
  }
}
