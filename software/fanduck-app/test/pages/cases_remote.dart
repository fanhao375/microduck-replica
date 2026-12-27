// 遥控页：每一种连接状态、一次一条的提醒、画面上那几句、弹出来的菜单和确认
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/ui/duck_page.dart';
import 'package:fanduck/ui/home_power.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart' show BleStatus;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'case.dart';
import 'data.dart';
import 'data_play.dart' as p;

/// 开着画面
void live(FakeRobot r) {
  fullRobot(r);
  r.media
    ..hasVideo = true
    ..state = 'live'
    ..control = true;
  r.studio.state!
    ..['todo'] = <Map>[]
    ..['cpu'] = {'c': 58, 'hot': false}
    ..['onboarding'] = onboarding(true);
}

/// 开着画面，再改它报的几样东西
void Function(FakeRobot) _with(Map<String, dynamic> state) => (r) {
  live(r);
  r.studio.state!.addAll(state);
};

const _stale = {
  'servos': {'online': 13, 'total': 15, 'stale': ['右膝', '左踝']},
};

/// 蓝牙连着，手机也和它在同一个 WiFi，可它没有 Studio
void bleOnlySameNet(FakeRobot r) {
  ble(r);
  r
    ..ip = '192.168.0.23'
    ..netStatus = {'state': 'connected', 'ssid': 'Home', 'ip4': '192.168.0.23/24'}
    ..phoneOnWifi = true
    ..phoneSsid = 'Home'
    ..reachable = true;
  r.studio
    ..status = 'unreachable'
    ..state = null;
}

void Function(FakeRobot) _noPicture(void Function(FakeRobot) base, String state) => (r) {
  base(r);
  r.media
    ..want = true
    ..hasVideo = false
    ..control = false
    ..state = state;
};

void Function(FakeRobot) _shut(void Function(FakeRobot) base) => (r) {
  base(r);
  r.media
    ..want = false
    ..hasVideo = false
    ..control = false
    ..state = 'off';
};

/// 连着连着断了，走的是真的那条路：玩法开没开这时会被清掉
Future<void> _drop(WidgetTester t, FakeRobot r) async {
  r.changed();
  await t.pump();
  r.studio.status = 'off';
  r.studio.state = null;
  r.media
    ..control = false
    ..hasVideo = false
    ..state = 'lost'
    ..onChange!();
  await settle(t);
  expect(r.link, DuckLink.lost);
  expect(r.gameOn, null);
}

/// 点一下，打开的是这一页；再回来
Future<void> _opens<T>(WidgetTester t, Finder f) async {
  await tapOn(t, f, last: false, waits: 6);
  expect(find.byType(T), findsOneWidget);
  t.state<NavigatorState>(find.byType(Navigator).first).pop();
  await settle(t);
}

/// 点提醒条上的「去看」，到了标定页的这一项；再回来
Act _look(CalibTab to) => (t, r) async {
  await tapOn(t, tx('去看'), waits: 6);
  expect((NavState.of(r).tab, NavState.of(r).calib), (HomeTab.calib, to));
  NavState.of(r).go(HomeTab.remote);
  await settle(t);
};

/// 横过来再点：电源菜单转屏会自己收起来，要先横着
Act _sideways(Act act) => (t, r) async {
  setPhone(t, userPhone.landscape);
  await settle(t);
  await act(t, r);
};

Future<void> _power(WidgetTester t, FakeRobot r) => tapOn(t, find.byType(PowerButton), last: false, waits: 6);
Future<void> _moves(WidgetTester t, FakeRobot r) => tapOn(t, tx('动作 ▾'));

List<Case> remoteCases() => [
  // ---- 连着
  Case('遥控-有画面', tweak: live, act: (t, r) async {
    await _opens<DuckPage>(t, has('98D6'));
    await _opens<BatteryPage>(t, tx('86%'));
  }),
  for (final s in scenes) Case('遥控-$s', scene: s),
  Case('遥控-头', tweak: live, act: (t, r) => tapOn(t, tx('头'))),
  Case('遥控-没连过蓝牙的', tweak: (r) {
    live(r);
    r
      ..currentId = knownThree[1].id
      ..ip = '192.168.100.145';
  }),
  // 画面通道通了就能开：没登录不占遥控页的地方
  Case('遥控-能开-没登录', tweak: (r) {
    live(r);
    r.studio
      ..status = 'login'
      ..state = null;
  }, act: (t, r) async {
    expect(r.link, DuckLink.on);
    expect(has('登录'), findsNothing);
  }),

  // ---- 没连上的几种
  Case('遥控-一只都没加过', scene: 'offline', tweak: fresh),
  const Case('遥控-没连上', tweak: offline),
  Case('遥控-没连上-有原因', tweak: (r) {
    offline(r);
    r.connectError = '没找到它。看看它开机没有，手机靠近点；别的手机连着它也会找不到';
  }),
  Case('遥控-没连上-手机蓝牙没开', scene: 'offline', tweak: (r) => r.connectError = '手机蓝牙没开，打开再试'),
  Case('遥控-正在连', tweak: (r) {
    offline(r);
    r.linkIs = DuckLink.connecting;
  }),
  Case('遥控-正在连-要配对', tweak: (r) {
    offline(r);
    r
      ..bleState = 'connecting'
      ..connectStep = '配对';
  }),
  const Case('遥控-断开了', tweak: live, act: _drop),
  Case('遥控-断开了-再试没成', tweak: live, act: (t, r) async {
    r.connectError = '没连上，靠近点再试。它连着别的手机的话，先断开';
    await _drop(t, r);
  }),
  Case('遥控-断开了-开着跟随', tweak: (r) {
    live(r);
    p.setPad(r, p.pad(m: p.motion(follow: true)));
  }, act: (t, r) async {
    await _drop(t, r);
    expect(tx('它还在自己走，快去看着它'), findsOneWidget);
    expect(has('自己停下'), findsNothing);
  }),
  for (final g in ['laser', 'soccer', 'autonomous'])
    Case('遥控-断开了-开着$g', tweak: (r) {
      live(r);
      r.gameOn = {'laser': false, 'soccer': false, 'autonomous': false, g: true};
    }, act: (t, r) async {
      await _drop(t, r);
      expect(tx('它还在自己走，快去看着它'), findsOneWidget);
      // 又去连、没连上：它还在走，这句不能没了
      if (g == 'autonomous') r.connectError = '没找到它。看看它开机没有，手机靠近点；别的手机连着它也会找不到';
      r.changed();
      await settle(t);
      expect(tx('它还在自己走，快去看着它'), findsOneWidget);
    }),
  // 又去连：连的时候、要配对的时候，这句也一直在
  Case('遥控-断开了-还在自己走-要配对', tweak: (r) {
    live(r);
    p.setPad(r, p.pad(m: p.motion(follow: true)));
  }, act: (t, r) async {
    await _drop(t, r);
    r.bleState = 'connecting';
    for (final step in ['连接', '配对']) {
      r.connectStep = step;
      r.changed();
      await settle(t);
      expect(r.link, DuckLink.connecting);
      expect(tx('它还在自己走，快去看着它'), findsOneWidget, reason: step);
    }
  }),
  Case('遥控-断开了-玩法关了', tweak: (r) {
    live(r);
    r.gameOn = {'laser': true, 'soccer': false, 'autonomous': false};
  }, act: (t, r) async {
    r.changed();
    r.gameOn = {'laser': false, 'soccer': false, 'autonomous': false};
    await _drop(t, r);
    expect(tx('它会自己停下站好'), findsOneWidget);
  }),
  const Case('遥控-只连了蓝牙-它没连WiFi', tweak: noWifi),
  const Case('遥控-只连了蓝牙-不同网', tweak: mismatch),
  Case('遥控-只连了蓝牙-卡片收起了', tweak: (r) {
    mismatch(r);
    r.mismatchDismissed = true;
  }, act: (t, r) => _opens<NetPage>(t, has('连同一个 WiFi，才能看画面、推摇杆'))),
  const Case('遥控-要登录', tweak: login),
  Case('遥控-要登录-蓝牙连着', tweak: (r) {
    ble(r);
    login(r);
  }),
  // 自己关了画面：没登录的、没有 Studio 的，摇杆也跟着断了，要说清楚开了画面就行
  Case('遥控-要登录-关了画面', tweak: _shut(login)),
  Case('遥控-只连了蓝牙-关了画面', tweak: _shut(bleOnlySameNet)),
  // 画面出不来不是登录、WiFi 的事：照画面自己的原因说
  for (final (m, say) in [('lost', '画面断开了，正在重连…'), ('noproducer', '摄像头在启动，稍等'), ('noservice', '摄像头没开 ›')]) ...[
    Case('遥控-要登录-画面$m', tweak: _noPicture(login, m), act: (t, r) async => expect(tx(say), findsOneWidget)),
    Case('遥控-只连了蓝牙-画面$m', tweak: _noPicture(bleOnlySameNet, m), act: (t, r) async => expect(tx(say), findsOneWidget)),
  ],
  Case('遥控-正在关机', tweak: (r) {
    live(r);
    r.poweringOff = true;
  }),
  Case('遥控-关机了', tweak: (r) {
    offline(r);
    r.poweredOff = true;
  }),

  // ---- 提醒：一次一条
  const Case('遥控-有要处理的事', tweak: fullRobot),
  Case('遥控-红点', tweak: _with({'todo': [todoItems[1]]})),
  Case('遥控-主板太烫', tweak: _with({'cpu': {'c': 86.4, 'hot': true, 'throttled': true}})),
  Case('遥控-有点烫', tweak: _with({'cpu': {'c': 80.2, 'hot': true, 'throttled': false}})),
  Case('遥控-电量不多', tweak: _with({'battery': {'pct': 24, 'volts': 7.1, 'warn': true, 'red': false}})),
  Case('遥控-电量低', tweak: _with({'battery': {'pct': 11, 'volts': 6.8, 'warn': true, 'red': true}})),
  Case('遥控-舵机没反应', tweak: _with(_stale), act: _look(CalibTab.servo)),
  // 站起来会摔，不叫人点「站立锁定」
  Case('遥控-舵机没反应-已卸力', tweak: _with({..._stale, 'posture': 'limp'}), act: (t, r) async {
    expect(tx('已卸力'), findsOneWidget);
  }),
  Case('遥控-标定没做完', tweak: _with({'posture': 'commissioning', 'mode': 'commissioning'}), act: _look(CalibTab.overview)),
  Case('遥控-录动作', tweak: (r) {
    live(r);
    p.setPad(r, p.pad(m: p.motion(), ms: p.studioMotion(state: 'recording', mine: true, elapsed: 42.3)));
  }),
  Case('遥控-录动作暂停', tweak: (r) {
    live(r);
    p.setPad(r, p.pad(m: p.motion(), ms: p.studioMotion(state: 'record_paused', mine: true, elapsed: 59.9)));
  }),
  Case('遥控-播放动作', tweak: (r) {
    live(r);
    p.setPad(r, p.pad(m: p.motion(), ms: p.studioMotion(state: 'playing', mine: true, elapsed: 12.4, duration: 58.5, loop: 3, loops: 5)));
  }),
  Case('遥控-录动作又有舵机没反应', tweak: (r) {
    _with(_stale)(r);
    p.setPad(r, p.pad(m: p.motion(), ms: p.studioMotion(state: 'recording', mine: true, elapsed: 42.3)));
  }),

  // ---- 画面上的几句
  Case('遥控-已卸力', tweak: _with({'posture': 'limp', 'tilt_deg': 88.4})),
  Case('遥控-正在调舵机', tweak: _with({'posture': 'servo_session'})),
  Case('遥控-还在启动', tweak: _with({'posture': 'starting'})),
  Case('遥控-动不了', tweak: _with({'posture': 'absent'})),
  Case('遥控-只剩蓝牙又会自己走', tweak: (r) {
    mismatch(r);
    r.gameOn = {'laser': false, 'soccer': false, 'autonomous': true};
  }),
  Case('遥控-站着又开着自由活动', tweak: (r) {
    _with({'posture': 'holding'})(r);
    r.gameOn = {'laser': false, 'soccer': false, 'autonomous': true};
  }),
  Case('遥控-手机蓝牙没开', tweak: (r) {
    offline(r);
    r.connectError = describe(QError('ble_off'));
    r.bleStatus = BleStatus.poweredOff;
  }),
  Case('遥控-正在开画面', tweak: (r) {
    live(r);
    r.media
      ..hasVideo = false
      ..state = 'connecting';
  }),
  Case('遥控-画面断了', tweak: (r) {
    live(r);
    r.media
      ..control = false
      ..hasVideo = false
      ..state = 'lost';
  }),
  Case('遥控-没摄像头又已卸力', tweak: (r) {
    _with({'posture': 'limp'})(r);
    r.media
      ..control = false
      ..hasVideo = false
      ..state = 'noservice';
  }, act: (t, r) async {
    await tapOn(t, tx('摄像头没开 ›'), waits: 6);
    expect(NavState.of(r).calib, CalibTab.camera);
    NavState.of(r).go(HomeTab.remote);
    await settle(t);
  }),

  // ---- 动作菜单
  Case('遥控-动作菜单', tweak: (r) {
    live(r);
    p.full(r);
  }, modal: 'sheet', act: _moves),
  Case('遥控-动作菜单-收藏了几个', tweak: (r) {
    _with({'posture': 'policy'})(r);
    p.full(r);
  }, prefs: const {'pins2': <String>['handstand', 'roulade', 'crouch', 'greet']}, modal: 'sheet', act: (t, r) async {
    await _moves(t, r);
    // 收藏过的在最前面，先收藏的在前
    final x = [for (final s in ['前滚翻', '深蹲', '坐下 / 站起']) t.getTopLeft(tx(s))];
    expect(x[0].dx < x[1].dx && x[0].dy == x[1].dy, true);
    expect(x[2].dy > x[0].dy || x[2].dx > x[1].dx, true);
    expect(t.getTopLeft(tx('打招呼')).dx, lessThan(t.getTopLeft(tx('叫一声')).dx));
  }),
  Case('遥控-动作菜单-它没有的多', tweak: (r) {
    live(r);
    r
      ..apiVersion = 43
      ..robotSkills = {'kick_left', 'kick_right', 'roulade'}
      ..robotEmotions = ['yes', 'no', 'laugh'];
  }, modal: 'sheet', act: (t, r) async {
    await _moves(t, r);
    ActionChip chip(String s) => t.widget(find.widgetWithText(ActionChip, s));
    for (final s in ['深蹲', '抖一抖', '低头捡东西', '兴奋']) {
      expect(chip(s).onPressed, null, reason: s);
    }
    for (final s in ['坐下 / 站起', '左脚踢', '同意', '叫一声', '打招呼']) {
      expect(chip(s).onPressed, isNotNull, reason: s);
    }
  }),

  // ---- 电源键
  const Case('遥控-电源菜单', tweak: live, modal: 'menu', act: _power),
  Case('遥控-电源菜单-横着开', tweak: live, modal: 'menu', act: _sideways(_power)),
  const Case('遥控-电源菜单-只连蓝牙', tweak: mismatch, modal: 'menu', act: _power),
  Case('遥控-电源菜单-不能关机', tweak: _with({'auth': {'has_password': false}}), modal: 'menu', act: (t, r) async {
    r.media.control = false;
    r.changed();
    await _power(t, r);
  }),
  const Case('遥控-电源菜单-没连上', tweak: offline, modal: 'menu', act: _power),
  const Case('遥控-电源菜单-要登录', tweak: login, modal: 'menu', act: _power),
  Case('遥控-电源菜单-要登录-关了画面', tweak: _shut(login), modal: 'menu', act: _power),
  Case('遥控-问卸力', tweak: live, modal: 'sheet', act: (t, r) async {
    await _power(t, r);
    await tapOn(t, tx('卸力'));
  }),
  Case('遥控-问关机', tweak: live, modal: 'sheet', act: (t, r) async {
    await _power(t, r);
    await tapOn(t, tx('关机'));
  }),
  Case('遥控-躺着站起来', tweak: _with({'posture': 'limp', 'tilt_deg': 88.4}), modal: 'sheet', act: (t, r) => tapOn(t, tx('站立锁定'))),
];
