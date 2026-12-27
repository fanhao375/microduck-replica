import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  HttpOverrides.global = null;

  // 端口是固定的 8000：绑在 ::1 上，不和电脑上别的程序（127.0.0.1:8000）抢
  test('鸭子突然断电：几秒没消息就不再当它连着，等着的指令马上说断了', () async {
    final http = await HttpServer.bind('::1', 8000);
    StudioLink.quietLimit = 2;
    addTearDown(() => StudioLink.quietLimit = 6);
    var conns = 0, power = true;
    http.listen((q) async {
      if (!power) return; // 断电：谁来都不回应
      if (q.uri.path != '/ws') {
        q.response.write(jsonEncode({'ok': true, 'csrf': 'c'}));
        await q.response.close();
        return;
      }
      final ws = await WebSocketTransformer.upgrade(q);
      conns++;
      ws.add(jsonEncode({'t': 'hello'}));
      final t = Timer.periodic(const Duration(milliseconds: 500), (_) {
        if (power) ws.add(jsonEncode({'t': 'state'}));
      });
      ws.listen((_) {}, onDone: t.cancel);
    });
    final s = StudioLink()..ip = '[::1]';
    await s.open();
    await Future<void>.delayed(const Duration(milliseconds: 3500));
    expect((conns, s.ready), (1, true), reason: '一直有消息：不换');
    power = false;
    final said = s.cmd('relax').then<Object?>((_) => null, onError: (Object e) => e);
    final t0 = DateTime.now();
    final e = await said;
    expect(e is QError ? e.code : e, 'cut');
    expect(DateTime.now().difference(t0).inMilliseconds, lessThan(4000));
    expect(s.ready, false);
    s.leave();
    await http.close(force: true);
  });

  test('切回 App：没消息的旧连接换新的，还活着的不动', () async {
    final http = await HttpServer.bind('::1', 8000);
    var conns = 0, talking = false;
    http.listen((q) async {
      if (q.uri.path != '/ws') {
        q.response.headers.contentType = ContentType.json;
        q.response.write(jsonEncode({'ok': true, 'csrf': 'c'}));
        await q.response.close();
        return;
      }
      final ws = await WebSocketTransformer.upgrade(q);
      conns++;
      ws.add(jsonEncode({'t': 'hello'}));
      final t = Timer.periodic(const Duration(milliseconds: 200), (_) {
        if (talking) ws.add(jsonEncode({'t': 'state'}));
      });
      ws.listen((_) {}, onDone: t.cancel);
    });
    final s = StudioLink()
      ..ip = '[::1]';
    await s.open();
    await Future<void>.delayed(const Duration(milliseconds: 300));
    expect((conns, s.ready), (1, true));

    await s.wake(); // 一直没消息：换一条
    await Future<void>.delayed(const Duration(milliseconds: 300));
    expect((conns, s.ready), (2, true));

    talking = true;
    await s.wake(); // 有消息：不动
    expect((conns, s.ready), (2, true));
    await s.close();
    await http.close(force: true);
  });
}
