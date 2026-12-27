import 'package:material_ui/material_ui.dart';

import 'ducks.dart';
import 'me_hw2_cam.dart';
import 'me_hw2_tof.dart';
import 'me_pages.dart';
import 'setup_list.dart';
import 'theme.dart';
import 'widgets.dart';

/// 底栏第二页「标定」：左边一列选看哪一样，右边就换成哪一样。
class CalibPage extends StatelessWidget {
  const CalibPage({super.key});

  Widget _pane(CalibTab t) => switch (t) {
    CalibTab.overview => const SetupListPage(),
    CalibTab.servo => const ServoPage(),
    CalibTab.imu => const ImuPage(),
    CalibTab.camera => const MeHw2CamPage(),
    CalibTab.tof => const MeHw2TofPage(),
    CalibTab.mic => const MicPage(),
  };

  @override
  Widget build(BuildContext context) {
    final nav = NavState.of(RobotScope.read(context));
    return Container(
      decoration: const BoxDecoration(gradient: Q.pageGradient),
      child: SafeArea(
        bottom: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
          child: Column(
            children: [
              const TabHead('标定'),
              const SizedBox(height: 12),
              Expanded(
                child: ListenableBuilder(
                  listenable: nav,
                  builder: (context, _) => Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _Side(now: nav.calib, onPick: (t) => nav.go(HomeTab.calib, calib: t)),
                      const SizedBox(width: 10),
                      Expanded(
                        child: PaneScope(
                          key: ValueKey(nav.calib),
                          child: _pane(nav.calib),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// 左边那一列。横屏矮、放不下时在里面滑
class _Side extends StatelessWidget {
  final CalibTab now;
  final ValueChanged<CalibTab> onPick;
  const _Side({required this.now, required this.onPick});
  @override
  Widget build(BuildContext context) {
    final k = MediaQuery.textScalerOf(context).scale(1);
    return SizedBox(
      width: 66 * (k > 1 ? k : 1),
      child: ListView(
        primary: false,
        padding: EdgeInsets.only(bottom: MediaQuery.paddingOf(context).bottom + 20),
        children: [
          for (final t in CalibTab.values)
            Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Semantics(
                button: true,
                selected: t == now,
                child: Material(
                  color: t == now ? Q.solid : Colors.transparent,
                  borderRadius: BorderRadius.circular(16),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(16),
                    onTap: () => onPick(t),
                    child: Container(
                      height: 46,
                      alignment: Alignment.center,
                      child: Text(
                        t.label,
                        maxLines: 1,
                        style: TextStyle(
                          fontSize: 14.5,
                          fontWeight: t == now ? FontWeight.w700 : FontWeight.w500,
                          color: t == now ? Colors.white : Q.inkm,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
