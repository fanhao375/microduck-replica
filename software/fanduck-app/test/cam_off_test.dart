// 自己关了画面以后：没登录的、没有 Studio 的，摇杆和卸力走的那条路跟着一起关了。
// 卸力要自己把它接回来再发，「重新连接」也要连得回来。
import 'package:fanduck/robot/robot.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/ducks.dart';

const id = '98:D6:BB:12:3F:2A';
Future<void> ms(int n) => Future<void>.delayed(Duration(milliseconds: n));
Future<void> until(bool Function() ok, {int max = 6000}) async {
  for (var t = 0; !ok(); t += 20) {
    if (t > max) fail('等了 $max 毫秒也没等到');
    await ms(20);
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  WorldRobot? robot;
  setUp(() => Robot.wifiPatience = const Duration(seconds: 2));
  tearDown(() => robot?.dispose());
  Future<(WorldRobot, Duck)> one(Duck d) async {
    final w = World()..ducks.add(d);
    final r = robot = await robotIn(w, known: [
      {'id': d.ble ? d.id : 'ip:${d.ip}', 'name': 'duck', 'ip': d.ip, 'ssid': 'Home'},
    ], current: d.ble ? d.id : 'ip:${d.ip}');
    await until(() => r.controlOpen);
    await r.media.close();
    expect(r.controlOpen, false);
    d.got.clear();
    r.said.clear();
    return (r, d);
  }

  test('没登录、关了画面：点一下卸力就卸了，先说扶住它', () async {
    final (r, d) = await one(Duck(id, 'duck-aaaa', ip: '192.168.0.23', login: false));
    expect(r.link, DuckLink.login);
    final go = r.relax();
    await ms(1);
    expect(r.said, ['先扶住它，正在连…'], reason: '马上就说，不等连上');
    expect(await go, true);
    await ms(1);
    expect(d.got, contains('WiFi robot.relax'));
    expect(r.said.last, '已经叫它卸力，看它软了再松手', reason: '没登录就读不到它软没软，不能说「已卸力」');
  });

  test('没登录、关了画面、摄像头也没开：卸不了就快点说，不干等 6 秒', () async {
    final (r, d) = await one(Duck(id, 'duck-aaaa', ip: '192.168.0.23', login: false));
    d.video = false;
    final t0 = DateTime.now();
    expect(await r.relax(), false);
    await ms(1);
    expect(DateTime.now().difference(t0).inMilliseconds, lessThan(1500));
    expect(r.said.last, contains('先扶住它'));
    expect(r.said.last, contains('登录'));
  });

  test('没连蓝牙、没登录、关了画面：也一样卸得了', () async {
    final (r, d) = await one(Duck(id, 'duck-aaaa', ip: '192.168.0.23', ble: false, login: false));
    expect(r.anyLink, false);
    expect(await r.relax(), true);
    expect(d.got, contains('WiFi robot.relax'));
  });

  test('没有 Studio、只用 WiFi 连着、关了画面：点「重新连接」连得回来', () async {
    final (r, _) = await one(Duck(id, 'duck-aaaa', ip: '192.168.0.23', ble: false, studio: false));
    final t0 = DateTime.now();
    expect(await r.reconnect(), true);
    expect(DateTime.now().difference(t0).inMilliseconds, lessThan(1500));
    expect(r.controlOpen, true);
  });
}
