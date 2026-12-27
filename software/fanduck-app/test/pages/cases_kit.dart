// 电池、软件更新、反馈问题、日志、关于、远程连接
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/feedback.dart';
import 'package:fanduck/ui/me_hw_battery.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:fanduck/ui/me_sys_access.dart';
import 'package:fanduck/ui/me_sys_logs.dart';
import 'package:fanduck/ui/me_update.dart';
import 'package:fanduck/ui/widgets.dart' show RobotScope;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'case.dart';
import 'data.dart';

List<Case> kitCases() => [
  Case('电池', page: () => const BatteryPage(), tweak: fullRobot),
  // 平时的样子：够用、不烫、没校准过
  Case('电池-平时', page: () => const BatteryPage(), tweak: (r) {
    fullRobot(r);
    r.studio.state!['battery'] = {...r.studio.state!['battery'] as Map, 'pct': 62, 'mode': 'calm', 'cal_offset_v': 0.0};
    r.studio.state!['cpu'] = {'c': 57.6, 'hot': false, 'throttled': null, 'src': 'studio'};
  }),
  Case('电池-电量低', page: () => const BatteryPage(), tweak: (r) {
    fullRobot(r);
    r.studio.state!['battery'] = {...r.studio.state!['battery'] as Map, 'pct': 12, 'mode': 'calm', 'warn': true, 'red': true};
  }),
  Case('电池-台架', page: () => const BatteryPage(), tweak: (r) {
    fullRobot(r);
    r.studio.state!['battery'] = {...r.studio.state!['battery'] as Map, 'pct': null, 'mode': 'bench', 'preset': 'bench', 'low_volt': true, 'volts': 6.71};
  }),
  Case('电池-没读到', page: () => const BatteryPage(), tweak: (r) {
    fullRobot(r);
    r.studio.state!['battery'] = {'pct': null, 'mode': 'no_data', 'why': '读不到电压', 'volts': null};
    r.studio.state!['cpu'] = {'c': null, 'throttled': null, 'why': '在调舵机：主程序按计划停着，不报温度'};
  }, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('电池-详细信息', page: () => const BatteryPage(), tweak: fullRobot, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('电池-离线', page: () => const BatteryPage(), tweak: offline),
  Case('电池设置', page: () => const BatteryPage(), tweak: fullRobot, act: (t, r) async {
    await tapOn(t, tx('电池设置'));
    await settle(t);
  }),
  _bat('电池设置-台架', tweak: (r) => r.studio.onCmd = (n, a) async => batteryPayload({'preset': 'bench'})),
  _bat('电池设置-太旧', tweak: (r) => r.studio.onCmd = (n, a) async => throw QError('refused', '这一版还不支持「battery.op」')),
  _bat('电池设置-没读到', tweak: (r) => r.studio.onCmd = (n, a) async => throw QError('timeout')),
  _bat('电池设置-离线', tweak: offline),
  // 已卸力、没校准过、两个百分比挨到头，量错了
  _bat('电池设置-校准没算成', tweak: (r) {
    r.studio.state!['posture'] = 'limp';
    r.studio.onCmd = (n, a) async => a?['op'] == 'calibrate'
        ? {'ok': false, 'offset': 0.92, 'confirm': false, 'reason': '你量的 8.42 V 跟舵机读数 7.50 V 差了 +0.92 V，超过 ±0.5 V：多半是量错了（量 HAT 的电池输入端）'}
        : batteryPayload({'cal_offset_v': 0.0, 'red_pct': 25});
  }, act: (t, r) async {
    await tapOn(t, tx('＋'));
    await tapOn(t, tx('校准'));
  }),
  _bat('电池设置-恢复默认', act: (t, r) => tapOn(t, tx('恢复默认'))),
  _bat('电池设置-保存确认', modal: 'sheet', act: (t, r) async {
    for (var i = 0; i < 3; i++) {
      await t.ensureVisible(tx('＋').at(0));
      await t.tap(tx('＋').at(0), warnIfMissed: false);
      await t.tap(tx('−').at(1), warnIfMissed: false);
      await t.tap(tx('＋').at(2), warnIfMissed: false);
      await t.pump();
    }
    await tapOn(t, tx('台架电源（不算电量）'));
    await tapOn(t, tx('保存'));
  }),
  _bat('电池设置-校准确认', modal: 'sheet', tweak: (r) => r.studio.onCmd = (n, a) async =>
      a?['op'] == 'calibrate' ? {'ok': true, 'offset': 0.42, 'confirm': true, 'servo_v': 7.5, 'reason': ''} : batteryPayload(), act: (t, r) async {
    await tapOn(t, tx('＋'));
    await tapOn(t, tx('校准'));
  }),
  _bat('电池设置-填电压', modal: 'dialog', act: (t, r) => tapOn(t, tx('点这里填'))),
  _upd('更新-最新', updates('latest')),
  _upd('更新-有新版', updates('offer')),
  _upd('更新-改了什么全部', updates('offer'), act: (t, r) => tapOn(t, tx('全部'))),
  _upd('更新-更多', updates('latest'), act: (t, r) => tapOn(t, tx('更多'))),
  // 从要装玩法组件的地方跳过来：「更多」已经展开
  Case('更新-组件可装', page: () => const UpdatePage(more: true), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/updates'] = updates('native_new');
  }),
  _upd('更新-先更新再装组件', {...updates('offer'), 'native': updates('native_new')['native']}, act: (t, r) => tapOn(t, tx('更多'))),
  _upd('更新-老服务', updates('offline_offer'), act: (t, r) => tapOn(t, tx('更多'))),
  _upd('更新-下载中', updates('downloading')),
  // 玩法组件装到一半停了：不用展开就看得到「继续恢复」
  _upd('更新-装到一半停了', updates('failed')),
  _upd('更新-装到一半停了-更多', updates('failed'), act: (t, r) => tapOn(t, tx('更多'))),
  _upd('更新-正在装组件', _native({'active': true, 'submitting': true, 'phase': 'replacing', 'current': false})),
  _upd('更新-正在恢复组件', _native({'active': true, 'submitting': true, 'phase': 'restoring', 'current': false})),
  // 装的时候它自己重启过，或者半路断过电：报回来的一样，看不出还在不在装
  _upd('更新-组件还没装完', _native({'active': true, 'phase': 'verifying', 'current': false, 'restorable': false})),
  // 弄完了自己展开「更多」，看得到「装好了」
  _upd('更新-组件刚装好', _native({'active': true, 'submitting': true, 'phase': 'replacing', 'current': false}), act: (t, r) async {
    r.studio.replies['/api/updates'] = updates('latest');
    await t.pump(const Duration(seconds: 3));
    await settle(t);
  }),
  _upd('更新-组件没装成', _native({
    'current': false, 'restorable': false, 'phase': null, //
    'request_error': '请求未取得最终结果；请重新读取实际状态：先完成标定并进入普通运动控制，关闭策略并卸力，再安装配套驱动',
  }), act: (t, r) => tapOn(t, tx('更多'))),
  _upd('更新-更新不了', {'ok': true, 'available': false, 'busy': false, 'native': <String, dynamic>{}}, act: (t, r) => tapOn(t, tx('更多'))),
  _upd('更新-连不上外网', {...updates('latest'), 'source_state': 'network_error'}),
  _upd('更新-太旧', null, more: (r) => r.studio.knowns['/api/updates'] = false),
  _upd('更新-断线', updates('downloading'), act: (t, r) async {
    r.studio.replies['/api/updates'] = (dynamic _) async => throw QError('studio', '断了');
    await t.pump(const Duration(seconds: 3));
    await settle(t);
  }),
  _upd('更新-被拒', null, more: (r) {
    r.studio.replies['/api/updates'] = StudioResponse(503, {'ok': false, 'code': 'service', 'error': '更新服务暂时没有回应，请稍后重试'});
  }),
  _upd('更新-没设登录密码', null, more: (r) {
    r.studio.replies['/api/updates'] = StudioResponse(403, {'ok': false, 'code': 'password_required', 'error': '请先在设置中配置网页密码，再使用软件更新'});
  }),
  _upd('更新-确认', updates('offer'), modal: 'sheet', act: (t, r) => tapOn(t, tx('更新'))),
  _upd('更新-装组件确认', updates('native_new'), modal: 'sheet', act: (t, r) async {
    await tapOn(t, tx('更多'));
    await tapOn(t, tx('安装'));
  }),
  _upd('更新-恢复组件确认', updates('latest'), modal: 'sheet', act: (t, r) async {
    await tapOn(t, tx('更多'));
    await tapOn(t, tx('恢复旧的'));
  }),
  _upd('更新-继续恢复确认', updates('failed'), modal: 'sheet', act: (t, r) => tapOn(t, tx('继续恢复'))),
  _upd('更新-退回确认', _native({'restorable': false, 'phase': 'restored', 'current': false}), modal: 'sheet', act: (t, r) async {
    await tapOn(t, tx('更多'));
    await tapOn(t, tx('退回上一版'));
  }),
  Case('更新-要登录', page: () => const UpdatePage(), tweak: login),
  _ssh('远程', null),
  _ssh('远程-关着', ssh(on: false)),
  _ssh('远程-关着没钥匙', ssh(on: false, keys: 0)),
  _ssh('远程-没设登录密码', ssh(on: false, active: false, keys: 0), more: (r) {
    r.studio.state!['auth'] = {'has_password': false};
  }),
  _ssh('远程-没在运行', ssh(active: false)),
  _ssh('远程-读不到', ssh(on: null, active: null)),
  _ssh('远程-出错', StudioResponse(503, {'ok': false, 'error': '系统小助手没回话：/run/microduck-helper/helper.sock 不在。先更新网页和语音软件'})),
  _ssh('远程-太旧', null, more: (r) => r.studio.knowns['/api/ssh'] = false),
  Case('远程-要登录', page: () => const MeSysAccessPage(), tweak: login),
  Case('远程-没连上', page: () => const MeSysAccessPage(), tweak: offline),
  _ssh('远程-关掉确认', null, modal: 'sheet', act: (t, r) => tapOn(t, find.byType(Switch))),
  _ssh('远程-关掉确认没钥匙', ssh(keys: 0), modal: 'sheet', act: (t, r) => tapOn(t, find.byType(Switch))),
  _ssh('远程-改密码页', null, act: (t, r) => tapOn(t, tx('改 SSH 密码'))),
  _ssh('远程-改密码确认', null, modal: 'sheet', act: (t, r) async {
    await tapOn(t, tx('改 SSH 密码'));
    await _typePw(t, 'abcdefgh1');
    await tapOn(t, tx('改密码'));
  }),
  _ssh('远程-打开页', ssh(on: false), act: (t, r) async {
    await tapOn(t, find.byType(Switch));
    await _typePw(t, 'abc');
    await tapOn(t, tx('打开'));
  }),
  _ssh('远程-打开确认', ssh(on: false), modal: 'sheet', act: (t, r) async {
    await tapOn(t, find.byType(Switch));
    await _typePw(t, 'abcdefgh1');
    await tapOn(t, tx('打开'));
  }),
  _ssh('远程-钥匙页', null, act: (t, r) => tapOn(t, tx('登记的钥匙'))),
  _ssh('远程-钥匙页没有', ssh(keys: 0), act: (t, r) => tapOn(t, tx('登记的钥匙'))),
  Case('反馈', page: () => const FeedbackPage(), tweak: fullRobot),
  Case('反馈-包好了', page: () => const FeedbackPage(), tweak: fullRobot, act: (t, r) => tapOn(t, tx('存到手机'))),
  Case('反馈-没打成', page: () => _badZip(QError('studio', '它没回应，等几秒再试')), tweak: fullRobot, act: (t, r) => tapOn(t, tx('发给别人'))),
  Case('反馈-没这个功能', page: () => _badZip(QError('missing')), tweak: fullRobot, act: (t, r) => tapOn(t, tx('发给别人'))),
  Case('反馈-没连上', page: () => const FeedbackPage(), tweak: offline),
  Case('反馈-要登录', page: () => const FeedbackPage(), tweak: login),
  Case('日志-满', page: () => const MeSysLogsPage(), tweak: fullRobot),
  Case('日志-警告', page: () => const MeSysLogsPage(warnOnly: true), tweak: fullRobot),
  Case('日志-没有警告', page: () => const MeSysLogsPage(warnOnly: true), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/logs?limit=500'] = {'ok': true, 'items': [logItems(5).last]};
  }),
  Case('日志-读错', page: () => const MeSysLogsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/logs?limit=500'] = StudioResponse(500, {'ok': false, 'error': '日志目录满了：/var/lib/microduck-studio/logs 只剩 0 字节'});
  }),
  Case('日志-没连上', page: () => const MeSysLogsPage(), tweak: offline),
  Case('关于', page: () => const AboutPage(), tweak: _versions),
  Case('关于-详细信息', page: () => const AboutPage(), tweak: _versions, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('关于-没连上', page: () => const AboutPage(), tweak: offline),
  Case('指令记录', page: () => const CmdLogPage(), tweak: _logs),
  Case('指令记录-详细信息', page: () => const CmdLogPage(), tweak: _logs, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('指令记录-空', page: () => const CmdLogPage(), tweak: offline),
];

void _versions(FakeRobot r) {
  ble(r);
  r
    ..apiVersion = 55
    ..apiFrom = 'gatt'
    ..helloError = 'Updater is not answering: connection refused (/run/updaterd.sock)'
    ..revision = '3f2a91c5b7d84e0f9a1b2c3d4e5f60718293a4b5'
    ..robotSkills = {'sit_toggle', 'kick_left', 'kick_right', 'roulade', 'ground_pick', 'crouch', 'idle_chest', 'handstand', 'hop_stable', 'crouch_and_look_around_slowly'};
}

void _logs(FakeRobot r) {
  ble(r);
  r.bleRefused.addAll(['robot.move', 'robot.sound', 'robot.head', 'robot.shutdown']);
  _cmds(r);
}

/// [v]：读 SSH 状态时回什么；null 就用 data.dart 里那份（开着、有钥匙）
Case _ssh(String name, dynamic v, {Act? act, String? modal, void Function(FakeRobot r)? more}) =>
    Case(name, page: () => const MeSysAccessPage(), tweak: (r) {
      fullRobot(r);
      if (v != null) r.studio.replies['/api/ssh'] = v;
      more?.call(r);
    }, act: act, modal: modal);

Future<void> _typePw(WidgetTester t, String pw) async {
  await settle(t);
  await t.enterText(find.byType(TextField).at(0), pw);
  await t.enterText(find.byType(TextField).at(1), pw);
}

/// 打包时出错的反馈页（测试台里打包总是成功）
Widget _badZip(QError e) {
  final r = _BadZipRobot(e);
  setScene(r, 'standing');
  fullRobot(r);
  return RobotScope(robot: r, child: const FeedbackPage());
}

class _BadZipRobot extends FakeRobot {
  _BadZipRobot(QError e) : studio = _BadZipStudio(e);
  @override
  final FakeStudio studio;
}

class _BadZipStudio extends FakeStudio {
  final QError e;
  _BadZipStudio(this.e);
  @override
  Future<StudioFile> downloadFile(String path, {Duration timeout = const Duration(seconds: 60)}) async => throw e;
}

Case _bat(String name, {void Function(FakeRobot r)? tweak, Act? act, String? modal}) =>
    Case(name, page: () => const BatterySettingsPage(), tweak: (r) {
      fullRobot(r);
      tweak?.call(r);
    }, act: act, modal: modal);

Case _upd(String name, Map<String, dynamic>? v, {Act? act, String? modal, void Function(FakeRobot r)? more}) =>
    Case(name, page: () => const UpdatePage(), tweak: (r) {
      fullRobot(r);
      if (v != null) r.studio.replies['/api/updates'] = v;
      more?.call(r);
    }, act: act, modal: modal);

/// 软件是最新的，玩法组件换成另一种情况
Map<String, dynamic> _native(Map<String, dynamic> over) {
  final v = updates('latest');
  v['native'] = {...v['native'] as Map, ...over};
  return v;
}

void _cmds(FakeRobot r) {
  r.logCmd('system.authenticate', {'pin': '123456'}, '蓝牙', '{"authenticated":true}', 212);
  r.logCmd('POST /api/ai', {'op': 'save', 'connection': {'name': 'DeepSeek', 'provider': 'openai_compatible', 'base_url': 'https://ark.cn-beijing.volces.com/api/v3', 'api_key': 'sk-1'}}, 'Studio', '失败：studio Key 不对', 1203);
  r.logCmd('robot.move', {'vx': 0.123456789, 'vy': -0.2, 'vyaw': 1.5}, '蓝牙（不收） → WiFi', '失败：refused robot.move is not available over Bluetooth on this build (needs video channel)', 33);
  for (var i = 0; i < 12; i++) {
    r.logCmd('pad.op skill', {'name': 'crouch_and_look_around_slowly'}, 'Studio', '{"ok":true}', 12 + i);
  }
}
