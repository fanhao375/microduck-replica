// 标定页：总览、舵机、IMU、摄像头、测距、麦克风
import 'package:fanduck/robot/studio_link.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'case.dart';
import 'data.dart';

Case _c(CalibTab tab, String name, void Function(FakeRobot r) tweak, {String scene = 'standing', Act? act, String? modal}) =>
    Case(name, tab: HomeTab.calib, calib: tab, scene: scene, tweak: tweak, act: act, modal: modal);

Act _tap(Finder f) =>
    (t, r) => tapOn(t, f);

/// 清单头上报的情况：[unknown] 时每一步都判不出来
void _head(FakeRobot r, String kind, String text, {bool unknown = false}) {
  fullRobot(r);
  final o = r.studio.state!['onboarding'] = onboarding(false);
  o['header'] = {'ok': kind == 'ok', 'kind': kind, 'text': text};
  if (!unknown) return;
  for (final row in o['rows'] as List) {
    row
      ..['state'] = 'unk'
      ..['text'] = '连上主程序才判得出'
      ..remove('note');
  }
  o['next'] = null;
}

/// 零位调过、还没存
void unsavedZero(FakeRobot r) {
  fullRobot(r);
  r.studio.state!
    ..['mode'] = 'motion'
    ..['commit'] = {'dirty': true, 'dirty_why': ['舵机零位记录比上次成功写入新'], 'items': <dynamic>[]};
}

/// 几颗没反应。[session]：正在调舵机，读数是总线上的
void _badServos(FakeRobot r, {bool session = false}) {
  fullRobot(r);
  final f = servoFrameData(bad: true, source: session ? 'bus' : 'robotd');
  final rows = f['rows'] as List;
  rows[9]['temp'] = 72;
  r.studio.state!['servos'] = {
    'online': 10,
    'total': 15,
    'stale': ['Left Hip Yaw', 'Left Knee', 'Head Pitch', 'Mouth', 'Right Hip Pitch'],
    'hottest': {'name': 'Mouth', 'c': 72},
  };
  if (session) r.studio.state!['posture'] = 'servo_session';
  putFrame(r, 'servo', f);
}

void _imu(FakeRobot r, String status, double? tilt) {
  fullRobot(r);
  r.studio.state!
    ..['imu'] = {'status': status, 'source': 'bus'}
    ..['tilt_deg'] = tilt;
  putFrame(r, 'imu', {
    'source': 'bus',
    'reader': {'state': status == 'missing' ? 'missing' : 'streaming', 'errors': 12},
    'temperature_c': 41.25,
  });
}

void _camera(FakeRobot r, Map<String, dynamic> reply) {
  fullRobot(r);
  r.studio.replies['/api/camera'] = reply;
}

/// 放着测试画面；[note] 是它自己说的原因
void _testPicture(FakeRobot r, String? note) {
  final v = r.media.hasVideo;
  final c = camera();
  (c['data'] as Map)
    ..['source'] = 'test'
    ..['auto'] = {'note': note};
  _camera(r, c);
  r.media.hasVideo = v;
}

void _tof(FakeRobot r, Map<String, dynamic> reply) {
  fullRobot(r);
  r.studio.replies['/api/tof'] = reply;
}

/// 前面什么都没有：64 格都没目标
Map<String, dynamic> _emptyTof() {
  final f = tof();
  (f['data'] as Map)
    ..['status'] = List.filled(64, 255)
    ..['simulated'] = false;
  return f;
}

void _mic(FakeRobot r, Map<String, dynamic> change) {
  fullRobot(r);
  final f = mic();
  (f['data'] as Map).addAll(change);
  r.studio.replies['/api/microphone'] = f;
}

final _more = tx('详细信息');

List<Case> calibCases() => [
  _c(CalibTab.overview, '标定-差几步', (r) => _head(r, 'commissioning', '标定模式：做完 IMU 粗校，第 3 步写完会自动切运动模式')),
  _c(CalibTab.overview, '标定-详细信息', fullRobot, act: _tap(_more)),
  _c(CalibTab.overview, '标定-都做完', (r) {
    fullRobot(r);
    r.studio.state!['onboarding'] = onboarding(true);
  }),
  _c(CalibTab.overview, '标定-正在调舵机', (r) => _head(r, 'servo', '在舵机页调舵机（主程序按计划停着）：清单先停在调之前的样子')),
  _c(CalibTab.overview, '标定-动不了', (r) => _head(r, 'absent', '主程序没在跑：连不上 robotd', unknown: true)),
  _c(CalibTab.overview, '标定-卡在启动', (r) => _head(r, 'starting', '等待 IMU 数据（来源：bus）', unknown: true)),
  _c(CalibTab.overview, '标定-没清单', (r) {
    fullRobot(r);
    r.studio.state!.remove('onboarding');
  }),
  _c(CalibTab.overview, '标定-离线', offline),
  _c(CalibTab.servo, '舵机-逐颗', fullRobot),
  _c(CalibTab.servo, '舵机-没保存', unsavedZero),
  _c(CalibTab.servo, '舵机-坏的', _badServos),
  _c(CalibTab.servo, '舵机-正在调', (r) => _badServos(r, session: true)),
  _c(CalibTab.servo, '舵机-都没反应', (r) {
    fullRobot(r);
    r.studio.lastFrame.remove('servo');
    r.studio.state!
      ..['servos'] = {'online': 0, 'total': 15, 'stale': <String>[], 'hottest': null}
      ..remove('joints');
  }),
  _c(CalibTab.servo, '舵机-只有角度', (r) {
    fullRobot(r);
    r.studio.lastFrame.remove('servo');
  }),
  _c(CalibTab.servo, '舵机-离线', offline),
  _c(CalibTab.servo, '舵机-一颗', fullRobot, act: _tap(tx('左髋转向'))),
  _c(CalibTab.servo, '舵机-重启确认', fullRobot, modal: 'sheet', act: _tap(tx('重启舵机'))),
  _c(CalibTab.imu, 'IMU-好', fullRobot),
  _c(CalibTab.imu, 'IMU-没校准', (r) => _imu(r, 'unverified', 1.2)),
  _c(CalibTab.imu, 'IMU-歪多了', (r) => _imu(r, 'ok', 128.4)),
  _c(CalibTab.imu, 'IMU-没反应+详细信息', (r) => _imu(r, 'missing', null), act: _tap(_more)),
  _c(CalibTab.imu, 'IMU-正在调舵机', (r) {
    fullRobot(r);
    r.studio.state!
      ..['posture'] = 'servo_session'
      ..remove('imu')
      ..remove('tilt_deg');
  }),
  _c(CalibTab.imu, 'IMU-要登录', login),
  _c(CalibTab.camera, '摄像头-有画面', scene: 'video', (r) {
    final v = r.media.hasVideo;
    fullRobot(r);
    r.media.hasVideo = v;
  }),
  _c(CalibTab.camera, '摄像头-测试画面', scene: 'video', (r) => _testPicture(r, null)),
  _c(
    CalibTab.camera,
    '摄像头-没接好',
    scene: 'video',
    (r) => _testPicture(r, '开机认到了摄像头，但真实画面起不来，已退回测试画面。关机重插排线，再开机。'),
  ),
  _c(CalibTab.camera, '摄像头-没服务+详细信息', (r) => _camera(r, camera(power: 'absent', err: true)), act: _tap(_more)),
  _c(CalibTab.camera, '摄像头-关着', (r) => _camera(r, camera(power: 'off')), scene: 'camoff'),
  _c(CalibTab.camera, '摄像头-画面关着', fullRobot, scene: 'camoff'),
  _c(CalibTab.camera, '摄像头-断了', (r) {
    fullRobot(r);
    r.media.state = 'lost';
  }),
  _c(CalibTab.camera, '摄像头-老软件', (r) {
    fullRobot(r);
    r.studio.knowns
      ..['/api/camera'] = false
      ..['/api/sensors/power'] = false;
  }),
  _c(CalibTab.camera, '摄像头-没读到', (r) {
    fullRobot(r);
    r.studio.replies['/api/camera'] = StudioResponse(503, {'ok': false, 'error': '摄像头配置读不出来：Permission denied'});
  }),
  _c(CalibTab.camera, '摄像头-离线', offline),
  _c(CalibTab.camera, '摄像头-没地址', (r) {
    fresh(r);
    r.media.want = true;
    r.media.state = 'noip';
  }),
  _c(CalibTab.camera, '摄像头-要登录没有接口', (r) {
    login(r);
    r.studio.knowns['/api/camera'] = false;
  }),
  _c(CalibTab.camera, '摄像头-关掉确认', fullRobot, modal: 'sheet', act: _tap(find.byType(Switch))),
  _c(CalibTab.tof, 'ToF-读着', fullRobot),
  _c(CalibTab.tof, 'ToF-点一格', fullRobot, act: _tap(tx('384'))),
  _c(CalibTab.tof, 'ToF-前面没东西', (r) => _tof(r, _emptyTof())),
  _c(CalibTab.tof, 'ToF-关着', (r) => _tof(r, tof(power: 'off'))),
  _c(CalibTab.tof, 'ToF-没有', (r) => _tof(r, tof(power: 'absent'))),
  _c(
    CalibTab.tof,
    'ToF-出错',
    (r) => _tof(r, tof(state: 'unavailable', reason: 'ToF 服务未在线：[Errno 2] No such file or directory: /run/tofd/tof.sock')),
    act: _tap(_more),
  ),
  _c(CalibTab.tof, 'ToF-要登录', login),
  _c(CalibTab.mic, '麦克风', fullRobot),
  _c(CalibTab.mic, '麦克风-没在听', (r) => _mic(r, {'listening': false, 'capture_state': 'off', 'microphone_source': 'external_j9'})),
  _c(CalibTab.mic, '麦克风-耳机断开了+详细信息', (r) => _mic(r, {
    'microphone_source': 'onboard',
    'microphone_fallback': true,
    'notice': '蓝牙耳机 AirPods Pro（第二代）断开了，先用板载麦克风；耳机回来会自动换回去',
  }), act: _tap(_more)),
  _c(CalibTab.mic, '麦克风-耳机重连', (r) => _mic(r, {
    'microphone_source': 'bluetooth',
    'capture_state': 'recovering',
    'microphone_level_dbfs': null,
    'error': '蓝牙收音中断，正在重试（1/3）',
  })),
  _c(CalibTab.mic, '麦克风-录音断了', (r) => _mic(r, {
    'microphone_source': 'onboard',
    'listening': false,
    'capture_state': 'failed',
    'microphone_level_dbfs': null,
    'error': '录音已中断，请重新开启监听或重试自测',
  })),
  _c(CalibTab.mic, '麦克风-没有', (r) {
    fullRobot(r);
    r.studio.knowns['/api/microphone'] = false;
  }),
  _c(CalibTab.mic, '麦克风-读错', (r) {
    fullRobot(r);
    r.studio.replies['/api/microphone'] = StudioResponse(503, {'ok': false, 'error': '连不上语音服务（/run/duck-echo/audio.sock）：Connection refused'});
  }),
];
