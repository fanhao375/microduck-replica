import 'package:material_ui/material_ui.dart';

import '../robot/calib_save.dart';
import '../robot/robot.dart';
import 'beep.dart';
import 'calib_imu_run.dart';
import 'calib_step.dart';
import 'calib_zero.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'widgets.dart';

/// 标定 › 保存：调好的零位、校准好的 IMU 存进它里面。不存，它站起来用的还是旧的。
/// 走开也不要紧：存的过程在 lib/robot/calib_save.dart 里，不跟着这一页。
class CalibSavePage extends StatefulWidget {
  const CalibSavePage({super.key});
  @override
  State<CalibSavePage> createState() => _CalibSavePageState();
}

class _CalibSavePageState extends State<CalibSavePage> {
  late final Robot r = RobotScope.read(context);
  late final CalibSaver save = CalibSaver.of(r)..clear();

  Future<void> _start() async {
    await save.start();
    if (!mounted) return;
    if (save.step == SaveStep.done) Beep.done();
    if (save.step == SaveStep.failed) Beep.wrong();
  }

  /// 上次没存成，它可能还硬着、又站起来了：先叫人扶住，别一点就倒
  Future<void> _again() async {
    if (save.soft || await okToRelaxFor(context, r, ok: '扶好了，保存')) await _start();
  }

  void _go(Widget page) => Navigator.of(context).pushReplacement(MaterialPageRoute<void>(builder: (_) => page));

  @override
  Widget build(BuildContext context) {
    robotOf(context);
    return ListenableBuilder(listenable: save, builder: (context, _) => _page(context));
  }

  Widget _page(BuildContext context) {
    if (save.running) {
      return StepPage(
        title: '保存',
        relax: false,
        children: [
          waitCard(switch (save.step) {
            SaveStep.relaxing => '它要软下来，扶住它',
            SaveStep.writing => '正在保存，别断电',
            _ => '等它准备好',
          }),
          if (!r.studioReady)
            noteCard('断开了，正在连。${save.step == SaveStep.writing ? '它会自己存完。' : '还没开始存，先别走开。'}', warn: true)
          else if (save.step == SaveStep.writing)
            footNote('约 20 秒，它会重启一次'),
        ],
      );
    }
    if (save.step == SaveStep.done) {
      return StepPage(
        title: '保存',
        relax: false,
        button: '去遥控',
        onTap: () => goTab(context, HomeTab.remote),
        children: const [DoneCard('保存好了', more: '第一次站起来，双手扶着。站歪了先别走，回来重新调')],
      );
    }
    final blk = studioBlocker(context);
    if (blk != null) return StepPage(title: '保存', relax: false, children: [blk]);
    if (save.step == SaveStep.failed) {
      final (text, tap) = switch (save.need) {
        SaveNeed.servo => ('去调零位', () => _go(const CalibZeroPage())),
        SaveNeed.imu => ('去校准 IMU', () => _go(const ImuRunPage())),
        SaveNeed.desktop => ('打开电脑版', () => openDesktopStudio(context)),
        null => ('再保存一次', _again),
      };
      return StepPage(
        title: '保存',
        relax: false,
        button: text,
        onTap: tap,
        children: [noteCard(save.say ?? '没存上，再试一次', warn: true, top: 0)],
      );
    }
    if (!save.pending && save.saved) {
      return StepPage(
        title: '保存',
        relax: false,
        button: '好了',
        onTap: () => Navigator.of(context).pop(),
        children: const [DoneCard('都存好了')],
      );
    }
    return StepPage(
      title: '保存',
      relax: false,
      button: '保存',
      onTap: _start,
      children: [noteCard('先扶住 ${r.duckName}，或者放平在桌上。\n保存时它会软下来，再重启约 20 秒。', warn: true, top: 0)],
    );
  }
}
