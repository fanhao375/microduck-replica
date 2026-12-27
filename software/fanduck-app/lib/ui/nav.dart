import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'duck_page.dart';
import 'me_login.dart';
import 'pair.dart';
import 'widgets.dart';

// 去哪一页都从这里走：底栏五页、标定页左边那一列、点头像的设备页、登录、加一只。

/// 底栏五页，从左到右
enum HomeTab {
  remote('遥控', Icons.sports_esports_outlined),
  calib('标定', Icons.tune),
  voice('语音', Icons.mic_none),
  play('功能', Icons.auto_awesome_outlined),
  mine('我的', Icons.person_outline);

  final String label;
  final IconData icon;
  const HomeTab(this.label, this.icon);
}

/// 「标定」页左边那一列，从上到下
enum CalibTab {
  overview('总览'),
  servo('舵机'),
  imu('IMU'),
  camera('摄像头'),
  tof('测距'),
  mic('麦克风');

  final String label;
  const CalibTab(this.label);
}

/// 现在在底栏哪一页、标定页停在哪一项。别的页面用 [goTab]、[openCalib] 换，首页的外框（home_shell.dart）听它
class NavState extends ChangeNotifier {
  static NavState of(Robot r) => r.ext<NavState>((_) => NavState());

  HomeTab tab = HomeTab.remote;
  CalibTab calib = CalibTab.overview;

  /// 「功能」页停在哪一块：玩法 / 动作 / 表情
  int play = 0;

  void go(HomeTab t, {CalibTab? calib}) {
    tab = t;
    if (calib != null) this.calib = calib;
    notifyListeners();
  }
}

/// 打开一页；等它的话，等到那一页关掉
Future<void> push(BuildContext context, Widget page) =>
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));

/// 回到首页，换到底栏的某一页
void goTab(BuildContext context, HomeTab tab, {CalibTab? calib}) {
  final nav = NavState.of(RobotScope.read(context));
  Navigator.of(context).popUntil((x) => x.isFirst);
  nav.go(tab, calib: calib);
}

/// 去「标定」页，直接停在某一项
void openCalib(BuildContext context, [CalibTab tab = CalibTab.overview]) => goTab(context, HomeTab.calib, calib: tab);

/// 点头像：现在这一只的设备页。一只都没加过时直接去加
void openDuck(BuildContext context) =>
    RobotScope.read(context).current == null ? openAddDuck(context) : push(context, const DuckPage());

/// 加一只
void openAddDuck(BuildContext context) => push(context, const PairBle(onboarding: false));

/// 要登录了才有内容的页面：没登录先去登录，登好直接进那一页。没连上的照样进去，由那一页说怎么办
Future<void> pushSignedIn(BuildContext context, Widget page) async {
  if (await signIn(context) && context.mounted) push(context, page);
}

/// 没登录就先去登录页。返回 true：不用登录，或者登好了
Future<bool> signIn(BuildContext context) async {
  if (RobotScope.read(context).studio.status != 'login') return true;
  final ok = await Navigator.of(context).push<bool>(MaterialPageRoute(builder: (_) => const LoginPage()));
  return ok == true;
}
