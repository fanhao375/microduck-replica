import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'ducks.dart';
import 'me_net.dart';
import 'nav.dart';
import 'pair.dart';
import 'theme.dart';
import 'widgets.dart';

export 'calib_imu.dart';
export 'calib_imu_run.dart';
export 'calib_mic.dart';
export 'calib_save.dart';
export 'calib_servo.dart';
export 'calib_zero.dart';
export 'me_about.dart';
export 'me_battery.dart';
export 'me_login.dart';
export 'me_models.dart';
export 'me_net.dart';
export 'me_pad.dart';
export 'nav.dart';

// 各个小页面共用的几样东西；页面自己都在上面那几个文件里。

/// 一句话 + 一个键。没连上、没登录时放在页面最上面：说哪儿不通，点一下就去解决
Widget fixBar(String text, String button, VoidCallback onTap, {double top = 10}) => Padding(
  padding: EdgeInsets.only(top: top),
  child: QCard(
    color: Q.warnSoft,
    padding: const EdgeInsets.fromLTRB(16, 10, 10, 10),
    child: Row(
      children: [
        Expanded(
          child: Text(text, style: const TextStyle(color: Q.warnInk, height: 1.45)),
        ),
        const SizedBox(width: 10),
        QButton.dark(button, height: 42, expand: false, onTap: onTap),
      ],
    ),
  ),
);

/// 要连上、登录了才有内容的页面：还差什么，点哪里。都好了是 null
Widget? studioBlocker(BuildContext context) {
  final r = robotOf(context);
  if (r.studioReady) return null;
  // 在标定页右边那一块里，它是第一样，和左边那一列对齐
  final top = PaneScope.of(context) ? 0.0 : 10.0;
  // 画面通着时 link 是「已连上」，没登录要先看这个
  if (r.studio.status == 'login') return fixBar('要先登录', '去登录', () => signIn(context), top: top);
  return switch (r.link) {
    DuckLink.none => fixBar('还没有鸭子', '加一只', () => openAddDuck(context), top: top),
    DuckLink.connecting => noteCard('正在连…', warn: true, top: top),
    DuckLink.poweringOff || DuckLink.poweredOff => noteCard('它关机了', warn: true, top: top),
    DuckLink.bleOnly when r.ip == null => fixBar('它还没连 WiFi', '去连', () => push(context, const PairWifi(onboarding: false)), top: top),
    DuckLink.bleOnly => fixBar('手机和它要连同一个 WiFi', '怎么连', () => push(context, const NetPage()), top: top),
    // 能遥控，电脑版那个软件还没回应
    DuckLink.on || DuckLink.login => noteCard('它还没准备好，等几秒。一直这样就关机再开。', warn: true, top: top),
    DuckLink.off || DuckLink.lost => fixBar(r.connectError ?? '先连上它', '连接', () => connectDuck(context), top: top),
  };
}

Widget kv(String k, String v) => Padding(
  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
  child: Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      SizedBox(width: 110, child: Text(k, style: tSmall)),
      Expanded(
        child: Text(v, style: const TextStyle(fontWeight: FontWeight.w600)),
      ),
    ],
  ),
);
