// 在手柄、电脑上开关了自由活动这些，App 过一会儿自己跟上：不能还写着「它在自己走」，也不能它在走却不提醒
import 'package:fanduck/robot/robot.dart';
import 'package:fanduck/ui/home_states.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/ducks.dart';

class ModeMedia extends WorldMedia {
  ModeMedia(super.w);
  bool roam = false;
  @override
  Future<dynamic> request(String method, [Map<String, dynamic>? params, Duration timeout = const Duration(seconds: 8)]) async =>
      method == 'robot.mode' ? {'laser': false, 'soccer': false, 'autonomous': roam} : await super.request(method, params, timeout);
}

class ModeRobot extends WorldRobot {
  ModeRobot(World w) : _m = ModeMedia(w), super(w);
  final ModeMedia _m;
  @override
  ModeMedia get media => _m;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  Future<void> until(bool Function() ok) async {
    for (var t = 0; !ok(); t += 50) {
      if (t > 4000) fail('等了 4 秒也没跟上');
      await Future<void>.delayed(const Duration(milliseconds: 50));
    }
  }

  test('手柄上开、关自由活动，App 跟着变', () async {
    Robot.netEvery = const Duration(milliseconds: 400);
    addTearDown(() => Robot.netEvery = const Duration(seconds: 10));
    final w = World();
    final a = Duck('98:D6:BB:12:3F:2A', 'duck-3f2a', ip: '192.168.0.23');
    w.ducks.add(a);
    (await robotIn(w, known: [{'id': a.id, 'name': 'duck', 'ip': a.ip, 'ssid': 'Home', 'host': a.host}], current: a.id)).dispose();
    final r = ModeRobot(w);
    addTearDown(r.dispose);
    await r.init('测试版');
    final watch = RoamWatch.of(r);
    await until(() {
      r.readGamesIfUnknown();
      return r.gameOn != null;
    });
    expect(watch.on, false);
    r.media.roam = true;
    await until(() => watch.on);
    r.media.roam = false;
    await until(() => !watch.on);
  });

  test('深蹲、抖一抖还没装上：说清怎么让它装上；别的动作还是说更新软件', () async {
    final w = World();
    final a = Duck('98:D6:BB:12:3F:2A', 'duck-3f2a', ip: '192.168.0.23');
    w.ducks.add(a);
    final r = await robotIn(w, known: [{'id': a.id, 'name': 'duck', 'ip': a.ip, 'ssid': 'Home', 'host': a.host}], current: a.id);
    addTearDown(r.dispose);
    await until(() => r.controlOpen);
    r.robotSkills = {'roulade'};
    r.said.clear();
    await r.skill('crouch');
    await r.skill('kick_left');
    await Future<void>.delayed(const Duration(milliseconds: 20));
    expect(r.said, ['「深蹲」还没装上。软件更新到最新，再扶住它卸力，等 1 分钟', '它还没有「左脚踢」，更新软件试试']);
  });
}
