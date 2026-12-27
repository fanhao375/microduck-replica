// 点头像的设备页、设置、登录密码、电脑版、我的鸭子、登录、WiFi、要处理的事
import 'package:fanduck/robot/app_update.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/app_update.dart';
import 'package:fanduck/ui/duck_page.dart';
import 'package:fanduck/ui/duck_settings.dart';
import 'package:fanduck/ui/me_page.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:fanduck/ui/todo.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'case.dart';
import 'data.dart';

List<Case> meCases() => [
  // 我的鸭子：没有、一只、两只、五只（有一只只按 IP 连过）
  const Case('我的-没有', tab: HomeTab.mine, tweak: fresh),
  Case('我的-一只', tab: HomeTab.mine, tweak: (r) => _ducks(r, 1)),
  Case('我的-两只', tab: HomeTab.mine, tweak: (r) => _ducks(r, 2)),
  Case('我的-五只', tab: HomeTab.mine, tweak: (r) => _ducks(r, 5)),
  Case('我的-五只没连上', tab: HomeTab.mine, scene: 'offline', tweak: (r) => setDucks(r, 5)),
  Case('我的-正在连', tab: HomeTab.mine, scene: 'offline', tweak: (r) => r.linkIs = DuckLink.connecting),
  Case('我的-断开了', tab: HomeTab.mine, scene: 'offline', tweak: (r) => r.linkIs = DuckLink.lost),
  const Case('我的-要登录', tab: HomeTab.mine, tweak: login),
  const Case('我的-只连了蓝牙', tab: HomeTab.mine, tweak: mismatch),
  Case('我的-关机了', tab: HomeTab.mine, scene: 'offline', tweak: (r) => r.linkIs = DuckLink.poweredOff),
  Case('我的-现在这只只有IP', tab: HomeTab.mine, tweak: _ipOnly),
  Case('我的-编辑', tab: HomeTab.mine, tweak: (r) => _ducks(r, 5), act: (t, r) => tapOn(t, tx('编辑'))),
  Case('我的-编辑一只', tab: HomeTab.mine, scene: 'offline', act: (t, r) => tapOn(t, tx('编辑'))),
  Case('我的-忘记连着的', tab: HomeTab.mine, modal: 'sheet', tweak: (r) => _ducks(r, 5), act: (t, r) => _forget(t, 0)),
  Case('我的-忘记别的', tab: HomeTab.mine, modal: 'sheet', tweak: (r) => _ducks(r, 5), act: (t, r) => _forget(t, 1)),
  Case('我的-忘记只有IP的', tab: HomeTab.mine, modal: 'sheet', tweak: (r) => _ducks(r, 5), act: (t, r) => _forget(t, 3)),
  Case('我的-全部忘记', tab: HomeTab.mine, modal: 'sheet', tweak: (r) => _ducks(r, 5), act: (t, r) async {
    await tapOn(t, tx('编辑'));
    await tapOn(t, tx('全部忘记'));
  }),
  Case('我的-手机里的配对没删掉', tab: HomeTab.mine, modal: 'sheet', tweak: (r) => _ducks(r, 2), act: (t, r) async {
    bondLeft(t.element(find.byType(MePage)), r.known.first);
    await settle(t);
  }),

  // App 更新
  Case('我的-App有新版', tab: HomeTab.mine, tweak: (r) => _app(r, offer: true)),
  Case('App更新-最新', page: _appPage, tweak: (r) => _app(r)),
  Case('App更新-有新版', page: _appPage, tweak: (r) => _app(r, offer: true)),
  Case('App更新-正在走', page: _appPage, tweak: (r) {
    _app(r, offer: true);
    r.studio.state!['posture'] = 'walking';
  }),
  Case('App更新-下载中', page: _appPage, tweak: (r) => _app(r, offer: true)
    ..downloading = true
    ..progress = 0.42),
  Case('App更新-没查成', page: _appPage, tweak: (r) => _app(r)
    ..checkedAt = null
    ..error = '没查成。手机连不上 GitHub，换个网络再试'),

  // 点头像的设备页
  Case('设备-一只', page: _duck, tweak: (r) => _ducks(r, 1)),
  Case('设备-两只', page: _duck, tweak: (r) => _ducks(r, 2)),
  Case('设备-自己断开了', page: _duck, tweak: (r) {
    _ducks(r, 2);
    r.hangUp();
  }),
  Case('设备-五只', page: _duck, tweak: (r) => _ducks(r, 5)),
  Case('设备-只有IP', page: _duck, tweak: _ipOnly),
  const Case('设备-好几件事', page: _duck, tweak: fullRobot),
  Case('设备-一件不急的事', page: _duck, tweak: (r) => _todo(r, [todoItems[3]])),
  Case('设备-一件要紧的事', page: _duck, tweak: (r) {
    _ducks(r, 1);
    r.studio.state!['servos'] = {'online': 13, 'total': 15, 'stale': ['右膝', '左踝']};
  }),
  Case('设备-动不了', page: _duck, tweak: (r) => _todo(r, [
    {'key': 'absent', 'level': 'error', 'msg': '鸭子主程序没在跑', 'hint': '停掉 robotd 不会卸力，舵机可能还顶着'},
  ])),
  Case('设备-有新版', page: _duck, tweak: (r) {
    _ducks(r, 1);
    r.studio.replies['/api/updates'] = updates('offer');
  }),
  Case('设备-没装完', page: _duck, tweak: (r) {
    _ducks(r, 1);
    r.studio.replies['/api/updates'] = updates('failed');
  }),
  Case('设备-急停不管用', page: _duck, tweak: (r) {
    _ducks(r, 1);
    r.studio.state!['pad'] = {'known': true, 'connected': true, 'name': 'Xbox Wireless Controller', 'estop_ok': false};
  }),
  Case('设备-手柄没连没设密码', page: _duck, tweak: (r) {
    _ducks(r, 1);
    r.studio.state!
      ..['pad'] = {'known': true, 'connected': false}
      ..['auth'] = {'has_password': false};
  }),
  Case('设备-电量低', page: _duck, tweak: (r) => _low(r, 24, false)),
  Case('设备-电量很低', page: _duck, tweak: (r) => _low(r, 11, true)),
  Case('设备-它的热点', page: _duck, tweak: (r) {
    _ducks(r, 1);
    r.studio.state!['net'] = netHotspot();
  }),
  const Case('设备-只连了蓝牙', page: _duck, tweak: mismatch),
  Case('设备-手机没连WiFi', page: _duck, tweak: (r) {
    mismatch(r);
    r.phoneOnWifi = false;
    r.phoneSsid = null;
  }),
  const Case('设备-没连WiFi', page: _duck, tweak: noWifi),
  const Case('设备-要登录', page: _duck, tweak: login),
  Case('设备-没连上', page: _duck, scene: 'offline', tweak: (r) => setDucks(r, 3)),
  Case('设备-没连上有原因', page: _duck, scene: 'offline', tweak: (r) => r.connectError = '没找到它。看看它的灯在不在闪；连着别的手机要先断开'),
  Case('设备-正在连', page: _duck, scene: 'offline', tweak: (r) => r.linkIs = DuckLink.connecting),
  Case('设备-正在配对', page: _duck, scene: 'offline', tweak: (r) => r
    ..bleState = 'connecting'
    ..connectStep = '配对'),
  Case('设备-断开了', page: _duck, scene: 'offline', tweak: (r) => r.linkIs = DuckLink.lost),
  Case('设备-正在关机', page: _duck, tweak: (r) => r.poweringOff = true),
  Case('设备-关机了', page: _duck, scene: 'offline', tweak: (r) => r.linkIs = DuckLink.poweredOff),
  const Case('设备-一只都没有', page: _duck, tweak: fresh),

  // 设置、电脑版、登录密码
  const Case('设置', page: _settings, tweak: fullRobot),
  Case('设置-没设密码', page: _settings, tweak: (r) {
    _noPassword(r);
    r.studio.replies['/api/ssh'] = ssh(on: false, active: true, keys: 0);
  }),
  const Case('设置-没连上', page: _settings, tweak: offline),
  const Case('电脑版', page: _desktop, tweak: fullRobot),
  const Case('电脑版-没登录', page: _desktop, tweak: login),
  const Case('电脑版-没连WiFi', page: _desktop, tweak: noWifi),
  Case('电脑版-没地址', page: _desktop, scene: 'offline', tweak: (r) => r.ip = null),
  const Case('登录密码', page: _password, tweak: fullRobot),
  const Case('登录密码-没设', page: _password, tweak: _noPassword),
  const Case('登录密码-没登录', page: _password, tweak: login),
  Case('登录密码-改不了', page: _password, tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/password'] = StudioResponse(403, {'ok': false, 'error': '要重新输一次现在的密码才能改'});
  }, act: (t, r) async {
    await t.enterText(find.byType(TextField).at(0), 'abcdef');
    await t.enterText(find.byType(TextField).at(1), 'abcdef');
    await tapOn(t, tx('改密码'));
  }),
  Case('登录密码-退出', page: _password, modal: 'sheet', tweak: fullRobot, act: (t, r) => tapOn(t, tx('退出登录'))),

  Case('登录页', page: _login, tweak: login),
  Case('登录页-报错', page: _login, tweak: (r) {
    login(r);
    r.studio.replies['/api/login'] = StudioResponse(403, {'ok': false, 'error': '密码不对，连续错 5 次会锁一会儿', 'wait': 27.4});
  }, act: (t, r) => tapOn(t, find.widgetWithText(InkWell, '登录'))),
  Case('登录页-只有IP', page: _login, tweak: (r) {
    login(r);
    r.currentId = 'ip:192.168.100.145';
    r.ip = '192.168.100.145';
  }),
  Case('登录页-没设密码', page: _login, tweak: (r) {
    login(r);
    r.studio.hasPassword = false;
  }),
  const Case('登录页-已登录', page: _login, tweak: fullRobot),
  Case('登录页-没地址', page: _login, scene: 'offline', tweak: (r) => r.ip = null),

  // WiFi
  Case('WiFi-一样', page: _net, tweak: (r) {
    ble(r);
    r.phoneSsid = r.robotSsid;
  }),
  const Case('WiFi-名字不一样也连得上', page: _net, tweak: ble),
  const Case('WiFi-不一样', page: _net, tweak: mismatch),
  Case('WiFi-名字一样连不到', page: _net, tweak: (r) {
    mismatch(r);
    r.phoneSsid = r.robotSsid;
  }),
  Case('WiFi-手机的名字读不到', page: _net, tweak: (r) {
    mismatch(r);
    r.phoneSsid = null;
  }),
  Case('WiFi-手机没连', page: _net, tweak: (r) {
    mismatch(r);
    r
      ..phoneOnWifi = false
      ..phoneOnMobile = true
      ..phoneSsid = null;
  }),
  const Case('WiFi-它没连', page: _net, tweak: noWifi),
  Case('WiFi-它的热点', page: _net, tweak: (r) {
    fullRobot(r);
    r.phoneOnWifi = true;
    r.studio.state!['net'] = netHotspot();
  }),
  Case('WiFi-没登录', page: _net, tweak: (r) {
    login(r);
    r.phoneOnWifi = true;
    r.phoneSsid = 'HUAWEI-Home-5G';
  }),
  Case('WiFi-没连上', page: _net, tweak: (r) {
    offline(r);
    r.phoneOnWifi = true;
    r.phoneSsid = 'HUAWEI-Home-5G';
  }),
  Case('WiFi-存过的', page: _net, tweak: ble, act: (t, r) => tapOn(t, tx('存过的 WiFi'), waits: 10)),
  Case('WiFi-存过的都不在附近', page: _net, tweak: (r) {
    ble(r);
    r.onWifiScan = null;
    r.studio.onCmd = null;
  }, act: (t, r) => tapOn(t, tx('存过的 WiFi'), waits: 10)),
  Case('WiFi-详细信息', page: _net, tweak: ble, act: (t, r) => tapOn(t, tx('详细信息'), waits: 10)),

  // 要处理的事
  const Case('要处理的事', page: _todos, tweak: fullRobot),
  Case('要处理的事-每一种', page: _todos, tweak: (r) {
    _todo(r, [
      for (final (k, l, m) in const [
        ('absent', 'error', '主程序没在跑'),
        ('walk_unloaded', 'error', '走路模型没加载'),
        ('imu_frozen', 'error', 'IMU 读数卡住了'),
        ('servo_session', 'info', '正在调舵机'),
        ('starting', 'info', '主程序一直报启动中'),
        ('battery', 'warn', '电量约 24%'),
        ('cpu', 'warn', '主板被限速了（不是热的）'),
        ('loop', 'warn', '控制频率只有 43.2 Hz'),
        ('health', 'warn', '健康检查读不到'),
        ('disk_full', 'warn', '存储快满了：只剩 120 MB'),
      ])
        {'key': k, 'level': l, 'msg': m, if (k == 'disk_full') 'hint': '删掉几段录像'},
    ]);
    r.studio.state!['posture'] = 'commissioning';
    r.studio.state!['servos'] = {'online': 13, 'total': 15, 'stale': ['右膝', '左踝']};
  }),
  Case('要处理的事-在等舵机', page: _todos, tweak: (r) {
    _low(r, 11, true);
    r.studio.state!['battery']['shutdown'] = true;
    r.studio.state!['todo'].add({'key': 'starting', 'level': 'warn', 'msg': '等待总线设备响应'});
  }),
  Case('要处理的事-都好了', page: _todos, tweak: (r) => _ducks(r, 1)),
  const Case('要处理的事-没连上', page: _todos, tweak: offline),
];

Widget _duck() => const DuckPage();
Widget _settings() => const DuckSettingsPage();
Widget _desktop() => const DesktopPage();
Widget _password() => const PasswordPage();
Widget _login() => const LoginPage();
Widget _net() => const NetPage();
Widget _todos() => const TodoPage();

/// 连着、一切正常，手机里记着 [n] 只
void _ducks(FakeRobot r, int n) {
  setDucks(r, n);
  r.studio.state!
    ..['net'] = netWifi()
    ..['pad'] = {'known': true, 'connected': true, 'name': 'Xbox Wireless Controller', 'estop_ok': true};
}

/// 现在这只只按 IP 连过，不知道后 4 位
void _ipOnly(FakeRobot r) {
  _ducks(r, 4);
  r.currentId = 'ip:192.168.0.45';
  r.ip = '192.168.0.45';
}

void _todo(FakeRobot r, List<Map<String, dynamic>> items) {
  _ducks(r, 1);
  r.studio.state!['todo'] = items;
}

void _low(FakeRobot r, int pct, bool red) {
  _todo(r, [
    {'key': 'battery', 'level': red ? 'error' : 'warn', 'msg': '电量约 $pct%'},
  ]);
  r.studio.state!['battery'] = {'pct': pct, 'volts': 6.9, 'warn_pct': 30, 'red_pct': 15, 'warn': true, 'red': red};
}

void _noPassword(FakeRobot r) {
  fullRobot(r);
  r.studio.state!['auth'] = {'has_password': false};
}

/// 编辑状态下点第 [i] 个「忘记」，从上到下
Future<void> _forget(WidgetTester t, int i) async {
  await tapOn(t, tx('编辑'));
  await tapOn(t, tx('忘记').at(i));
}

Widget _appPage() => const AppUpdatePage();

/// 不上网的 App 更新
class _FakeAppUpdate extends AppUpdate {
  final bool has;
  _FakeAppUpdate(super.r, this.has);
  @override
  AppRelease? get offer => has
      ? const AppRelease(version: '1.0.37', url: '', sha256: '', size: 16996083, notes: '## 1.0.37\n- 标定页能调舵机零位\n- 修了换鸭子以后动作发错的问题')
      : null;
  @override
  Future<void> check({bool quiet = false}) async {}
}

_FakeAppUpdate _app(FakeRobot r, {bool offer = false}) {
  _ducks(r, 1);
  r.appVersion = '1.0.36（37）';
  return (r.ext<AppUpdate>((x) => _FakeAppUpdate(x, offer)) as _FakeAppUpdate)..checkedAt = DateTime.now();
}
