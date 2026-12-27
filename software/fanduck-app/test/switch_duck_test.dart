// 换一只：屏幕上写着谁，指令就只能到谁那里。
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/ducks.dart';

const idA = '98:D6:BB:12:3F:2A', idB = '98:D6:BB:77:98:D6';

Map<String, dynamic> saved(Duck d, {String? host, String? pin}) => {'id': d.id, 'name': 'duck', 'ip': d.ip, 'ssid': 'Home', 'host': ?host, 'pin': ?pin};
Future<void> ms(int n) => Future<void>.delayed(Duration(milliseconds: n));
Future<void> until(bool Function() ok, {int max = 6000}) async {
  for (var t = 0; !ok(); t += 20) {
    if (t > max) fail('等了 $max 毫秒也没等到');
    await ms(20);
  }
}

/// 真的让它动的指令（读状态的不算）
Iterable<String> moves(Duck d) => d.got.where((g) => !g.startsWith('PIN') && !RegExp('robot.(health|policies|skills|mode)').hasMatch(g));

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late World w;
  late Duck a, b;
  WorldRobot? robot;
  setUp(() {
    Robot.wifiPatience = const Duration(seconds: 2);
    w = World();
    a = Duck(idA, 'duck-aaaa', ip: '192.168.0.23');
    b = Duck(idB, 'duck-bbbb', ip: '192.168.0.31');
    w.ducks.addAll([a, b]);
  });
  tearDown(() => robot?.dispose());

  Future<WorldRobot> withA({List<Map<String, dynamic>>? known, Map<String, Object> prefs = const {}}) async {
    final r = robot = await robotIn(w, known: known ?? [saved(a, host: a.host), saved(b, host: b.host)], current: idA, prefs: prefs);
    await until(() => r.link == DuckLink.on);
    return r;
  }

  test('名字：microduck 加蓝牙地址后 4 位', () {
    expect(KnownRobot(idA, 'x', null).label, 'microduck-3F2A');
    expect(KnownRobot(idB, 'x', null).tail, '98D6');
    expect(KnownRobot('ip:192.168.0.23', 'x', null).label, 'microduck');
    final j = KnownRobot.fromJson(KnownRobot(idA, 'x', '1.2.3.4', 'Home', 'duck-aaaa', '123456').toJson());
    expect([j.id, j.ip, j.ssid, j.host, j.pin], [idA, '1.2.3.4', 'Home', 'duck-aaaa', '123456']);
  });

  test('从甲换到没连 WiFi 的乙：动作一个都不会到甲那里', () async {
    final r = await withA();
    expect(r.duckName, 'microduck-3F2A');
    b
      ..ip = null
      ..wifi = false;
    r.known.last.ip = null;
    a.got.clear();
    final go = r.use(r.known.last);
    await ms(1);
    expect(r.duckName, 'microduck-98D6', reason: '名字马上换，不等连上');
    expect(r.media.ip, null, reason: '甲的画面通道当场断开');
    expect(r.studio.ip, null, reason: '甲的 Studio 当场断开');
    expect(await go, true);
    expect(r.connText, '只连了蓝牙');
    expect(await r.skill('roulade'), false);
    expect(await r.relax(), false);
    expect(await r.sound('chirp', '叫一声'), false);
    r.setSticks(ly: 1);
    await ms(300);
    expect(moves(a), isEmpty);
    expect(r.said.where((t) => t.contains('发送中') || t.contains('已发给')), isEmpty);
    expect(r.said, contains('没卸力：手机和它要连同一个 WiFi，先扶住它'));
  });

  test('打开 App：WiFi 通了就进去，不干等蓝牙', () async {
    a.bleTakes = const Duration(seconds: 4);
    final r = robot = await robotIn(w, known: [saved(a, host: a.host)], current: idA);
    final t0 = DateTime.now();
    expect(await r.launch(), 'home');
    expect(DateTime.now().difference(t0).inMilliseconds, lessThan(1500));
    await until(() => r.link == DuckLink.on);
    expect(r.bleConnecting, true, reason: '蓝牙在后台接着连');
  });

  test('乙没开机：名字是乙、写着没连上，点动作只说没连上', () async {
    final r = await withA();
    b
      ..ble = false
      ..wifi = false;
    a.got.clear();
    final go = r.use(r.known.last);
    await ms(1);
    expect(r.connText, '正在连…');
    b.ip = null; // 地址上也没人
    expect(await go.timeout(const Duration(seconds: 20)), false);
    expect(r.duckName, 'microduck-98D6');
    expect(r.connText, '没连上');
    expect(r.connectError, isNotEmpty);
    expect(await r.skill('crouch'), false);
    expect(r.said.last, '还没连上它');
    expect(moves(a), isEmpty);
  }, timeout: const Timeout(Duration(seconds: 40)));

  test('乙换好以后指令只到乙', () async {
    final r = await withA();
    a.got.clear();
    expect(await r.use(r.known.last), true);
    await until(() => r.link == DuckLink.on);
    expect(r.said.last, '连上了 microduck-98D6');
    expect(await r.skill('crouch'), true);
    expect(moves(a), isEmpty);
    expect(moves(b), contains('WiFi robot.do'));
    expect(r.said.last, '连上了 microduck-98D6', reason: '做成了不再弹字');
  });

  test('正在连甲时改连乙：甲那次让位，最后连着的是乙', () async {
    a
      ..bleTakes = const Duration(milliseconds: 600)
      ..wifi = false;
    b.wifi = false;
    final r = robot = await robotIn(w, known: [saved(a), saved(b)], current: idA);
    final first = r.connect(idA, 'x').then<Object?>((_) => null, onError: (Object e) => e);
    await ms(50);
    final second = r.connect(idB, 'x');
    await second;
    expect(isMoot(await first), true);
    await ms(700);
    expect(r.duckName, 'microduck-98D6');
    expect(r.ble.on, b);
    expect(r.bleConnected, true);
    expect(r.connectError, null);
  });

  test('动作还在等 WiFi 时换了一只：不会发给新的那只', () async {
    final r = await withA(known: [saved(a, host: a.host), saved(b, host: b.host)]);
    // 甲的 WiFi 断了、还在重连，这时点了前滚翻
    r.studio.leave();
    r.studio.ip = a.ip;
    a.wifi = false;
    r.media.on = null;
    r.media.state = 'connecting';
    await r.connect(idA, 'x');
    a.got.clear();
    r.media.state = 'connecting';
    final roll = r.skill('roulade');
    await ms(100);
    expect(await r.use(r.known.last), true);
    await until(() => r.link == DuckLink.on);
    expect(await roll, false);
    await ms(300);
    expect(moves(b), isEmpty, reason: '那一下是给甲的');
    expect(moves(a), isEmpty);
  });

  test('断开连接：它先停下，三条路都断，不自己连回去；还记着它，点连接能连上', () async {
    Robot.netEvery = const Duration(milliseconds: 200);
    addTearDown(() => Robot.netEvery = const Duration(seconds: 10));
    final r = await withA();
    await r.connect(idA, 'x');
    a.login = true;
    r.setSticks(ly: 1);
    r.studio.leave();
    r.studio.ip = a.ip;
    await until(() => a.got.contains('WiFi robot.move 走'));
    r.hangUp();
    expect(a.got.last, 'WiFi robot.move', reason: '最后一条是速度 0');
    a.login = false;
    a.got.clear();
    await ms(1500);
    expect([r.link, r.connText, r.anyLink, r.ip, r.media.ip, r.studio.ip], [DuckLink.off, '没连上', false, null, null, null]);
    expect(r.ble.connected, false);
    expect([r.hungUp, r.duckName, r.known.length], [true, 'microduck-3F2A', 2]);
    expect(await r.skill('crouch'), false);
    expect(moves(a), isEmpty);
    expect(await r.reconnect(), true);
    await until(() => r.link == DuckLink.on);
    expect(r.hungUp, false);
    await ms(300); // 还在问它是哪一只，等问完再收场
  });

  test('手还推着摇杆就换：甲马上停，乙不会跟着走', () async {
    final r = await withA();
    a.login = b.login = true;
    r.setSticks(ly: 1);
    r.studio.leave(); // 只剩画面通道：直发那条路
    r.studio.ip = a.ip;
    await until(() => a.got.contains('WiFi robot.move 走'));
    final go = r.use(r.known.last);
    await ms(1);
    expect(a.got.last, 'WiFi robot.move', reason: '最后一条是速度 0');
    expect(r.ly, 0);
    await go;
    await ms(400);
    expect(moves(b).where((g) => g.contains('走')), isEmpty);
  });

  test('第一次连的没连成：不留在列表里，名字回到原来那只，写断开了（它还开着机）', () async {
    final r = await withA(known: [saved(a, host: a.host)]);
    b
      ..ble = false
      ..wifi = false;
    Object? err;
    try {
      await r.connect(idB, 'microduck');
    } catch (e) {
      err = e;
    }
    expect(err, isA<QError>());
    expect(r.known.map((k) => k.id), [idA]);
    expect(r.duckName, 'microduck-3F2A');
    expect(r.connText, '断开了');
    expect(r.ip, null, reason: '不偷偷去连');
    r.clearError();
    expect(r.connectError, null);
  });

  test('第一次连成了：进列表，PIN 各记各的', () async {
    a.pin = '111111';
    b.pin = '222222';
    final r = await withA(known: [saved(a, host: a.host)], prefs: {'pin': '111111'});
    expect(r.known.single.pin, '111111', reason: '1.0.33 以前共用的 PIN 归到现在这只');
    r.askPin = (_) async => '222222';
    b.got.clear();
    await r.connect(idB, 'microduck');
    expect(b.got.where((g) => g.startsWith('PIN')), ['PIN 000000', 'PIN 222222'], reason: '不拿甲的 PIN 去试乙：错 3 次会锁住');
    expect(r.known.map((k) => (k.tail, k.pin)), [('98D6', '222222'), ('3F2A', '111111')]);
    b.got.clear();
    a.got.clear();
    await r.connect(idA, 'microduck');
    expect(a.got.where((g) => g.startsWith('PIN')), ['PIN 111111']);
  });

  test('PIN 弹框点了取消：不说 PIN 不对', () async {
    b.pin = '222222';
    final r = await withA(known: [saved(a, host: a.host)]);
    r.askPin = (_) async => null;
    Object? err;
    try {
      await r.connect(idB, 'microduck');
    } catch (e) {
      err = e;
    }
    expect(isMoot(err), true);
    expect(r.connectError, null);
  });

  test('输 IP 连到早就记着的那只：并成一只', () async {
    final r = await withA();
    b.ip = '192.168.0.99'; // 路由器给乙换了地址
    await r.connectWifi('http://192.168.0.99:8000/');
    await until(() => r.duckName == 'microduck-98D6');
    expect(r.known.length, 2);
    expect(r.known.firstWhere((k) => k.id == idB).ip, '192.168.0.99');
    expect(r.current!.id, idB);
  });

  test('输 IP 连到没见过的：单独一只，不改甲记着的地址', () async {
    final c = Duck('AA:BB:CC:DD:EE:FF', 'duck-cccc', ip: '192.168.0.50');
    w.ducks.add(c);
    final r = await withA();
    await r.connectWifi('192.168.0.50');
    expect(r.known.length, 3);
    expect(r.current!.ipOnly, true);
    expect(r.duckName, 'microduck');
    expect(r.known.firstWhere((k) => k.id == idA).ip, '192.168.0.23');
    // 后来用蓝牙连上同一只：两条并成一条
    await r.connect(c.id, 'microduck');
    expect(r.known.length, 3);
    expect(r.known.where((k) => k.ipOnly), isEmpty);
    expect(r.duckName, 'microduck-EEFF');
  });

  test('输了一个没人的 IP：说没连上，甲还记着原来的地址', () async {
    final r = await withA();
    Object? err;
    try {
      await r.connectWifi('192.168.0.77');
    } catch (e) {
      err = e;
    }
    expect(describe(err), contains('没连上'));
    expect(r.known.map((k) => k.ip), ['192.168.0.23', '192.168.0.31']);
    expect(r.duckName, 'microduck-3F2A');
    expect(() => r.connectWifi('abc'), throwsA(isA<QError>()));
  }, timeout: const Timeout(Duration(seconds: 40)));

  test('记着的地址现在是另一只的：断开，不会屏幕写着甲、指令发给乙', () async {
    a
      ..ble = false
      ..ip = null;
    b.ip = '192.168.0.23'; // 甲以前的地址给了乙
    final r = robot = await robotIn(
      w,
      known: [
        {...saved(a, host: a.host), 'ip': '192.168.0.23'},
        {...saved(b, host: b.host), 'ip': '192.168.0.31'},
      ],
      current: idA,
    );
    await until(() => r.connectError != null);
    expect(r.duckName, 'microduck-3F2A');
    expect(r.controlOpen || r.studioReady, false);
    expect(r.known.map((k) => k.ip), [null, '192.168.0.23'], reason: '地址归到乙名下');
    b.got.clear();
    expect(await r.skill('roulade'), false);
    expect(moves(b), isEmpty);
  });

  test('忘记现在这只：断干净，名字回到剩下的那只，没连上', () async {
    final r = await withA();
    await r.forget(idA);
    expect(r.known.map((k) => k.id), [idB]);
    expect(r.duckName, 'microduck-98D6');
    expect(r.connText, '没连上');
    expect(r.media.ip, null);
    a.got.clear();
    expect(await r.skill('crouch'), false);
    expect(moves(a), isEmpty);
    await r.forgetAll();
    expect(r.connText, '还没加过');
    expect(r.current, null);
  });

  test('断开以后写「断开了」，没连上过的写「没连上」', () async {
    final r = await withA();
    a
      ..wifi = false
      ..ble = false;
    r.media
      ..on = null
      ..state = 'lost';
    r.studio
      ..on = null
      ..status = 'unreachable';
    r.media.onChange!();
    expect(r.connText, '断开了');
  });

  test('关机时换了一只：「关机了」不算到新的那只头上', () async {
    final r = await withA();
    expect(await r.shutdown(), true);
    expect(r.connText, '正在关机…');
    await r.use(r.known.last);
    expect(r.poweringOff, false);
    await ms(1200);
    expect(r.said.where((t) => t.contains('关机')), isEmpty);
    expect(r.connText, '已连上');
  });

  test('每只的玩法、动作、电量不带到下一只', () async {
    final r = await withA();
    r
      ..gameOn = {'laser': true}
      ..robotSkills = {'crouch'}
      ..health = {'battery': {'percent': 12}};
    final no = r.duckNo;
    b.wifi = false;
    r.known.last.ip = null;
    final go = r.use(r.known.last);
    await ms(1);
    expect([r.gameOn, r.robotSkills, r.health, r.batteryPct], [null, null, null, null]);
    expect(r.duckNo, greaterThan(no));
    await go;
  });
}
