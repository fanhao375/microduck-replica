import 'package:material_ui/material_ui.dart';

import 'me_hw_battery.dart';
import 'me_hw_common.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

/// 电池：还有多少电、该不该充、主板烫不烫。设一次就不动的（型号、低于多少提醒、电压校准）在「电池设置」里
class BatteryPage extends StatelessWidget {
  const BatteryPage({super.key});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final pct = r.batteryPct, volts = r.batteryVolts;
    // 它自己的电量估算（低没低、现在准不准）；没登录、没连上是 null
    final bat = batteryInfo(r);
    // 接着台架电源时不算电量，大字写电压
    final bench = bat?['preset'] == 'bench';
    final big = bench
        ? (volts == null ? null : '${volts.toStringAsFixed(2)} V')
        : (pct == null ? null : '${pct.round()}%');
    final low = batteryLow(bat), how = batteryModeNote(bat);
    final temp = r.boardTemp, board = boardTrouble(r);
    final alert = BatteryRedAlert.of(r);
    return SubPage(
      title: '电池',
      children: [
        ?studioBlocker(context),
        if (big != null) ...[
          const SizedBox(height: 10),
          QCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(big, style: const TextStyle(fontSize: 44, height: 1.2, fontWeight: FontWeight.w800)),
                if (!bench) ...[
                  const SizedBox(height: 8),
                  LinearProgressIndicator(
                    value: clamp01(pct! / 100),
                    minHeight: 10,
                    borderRadius: BorderRadius.circular(5),
                    color: batteryBarColor(bat, pct),
                    backgroundColor: Q.field,
                  ),
                ],
                if (low != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(low.$1, style: tItem.copyWith(color: low.$2 ? Q.dangerInk : Q.accentInk)),
                  ),
                if (how != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Text(how, style: tBody),
                  ),
              ],
            ),
          ),
        ] else if (r.studioReady)
          noteCard('还没读到电量，等一会儿', warn: true),
        const SizedBox(height: 10),
        QGroup([
          ListenableBuilder(
            listenable: alert,
            builder: (_, _) => QRow(
              title: '电量低时手机震一下',
              sub: 'App 开着才会震',
              trailing: Switch(value: alert.on, onChanged: alert.set),
            ),
          ),
          if (temp != null || board != null)
            QRow(
              title: '主板',
              sub: board,
              subColor: Q.accentInk,
              trailing: temp == null
                  ? null
                  : Text('${temp.round()}°', style: tItem.copyWith(color: board == null ? Q.ink2 : Q.accentInk)),
            ),
          if (r.studioReady)
            QRow(
              title: '电池设置',
              sub: !bench && numOf(bat?['cal_offset_v']) == 0 ? '没校准过，电量可能偏低' : null,
              onTap: () => push(context, const BatterySettingsPage()),
            ),
        ]),
        footNote('${batteryEmptyNote(bat)}。用完记得关机再断电。'),
        MoreInfo([
          if (volts != null && !bench) kv('电压', '${volts.toStringAsFixed(2)} V'),
          ...cpuDetailRows(r),
        ]),
      ],
    );
  }
}
