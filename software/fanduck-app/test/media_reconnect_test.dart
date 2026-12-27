import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:fanduck/robot/media_link.dart';

const ms10 = Duration(milliseconds: 10);

class FakeTrack implements MediaStreamTrack {
  @override
  String? get kind => 'video';
  @override
  dynamic noSuchMethod(Invocation i) => null;
}

class FakePeer implements RTCPeerConnection {
  int bytes = 0;
  bool flowing = true, closed = false, offered = false;
  @override
  void Function(RTCTrackEvent)? onTrack;
  @override
  void Function(RTCPeerConnectionState)? onConnectionState;
  @override
  void Function(RTCIceCandidate)? onIceCandidate;
  @override
  void Function(RTCDataChannel)? onDataChannel;
  @override
  Future<void> setRemoteDescription(RTCSessionDescription d) async {
    offered = true;
    onTrack?.call(RTCTrackEvent(streams: [], track: FakeTrack()));
  }
  @override
  Future<RTCSessionDescription> createAnswer([Map<String, dynamic>? c]) async =>
      RTCSessionDescription('answer', 'answer');
  @override
  Future<void> setLocalDescription(RTCSessionDescription d) async {}
  @override
  Future<List<StatsReport>> getStats([MediaStreamTrack? t]) async {
    if (flowing && offered) bytes += 1000;
    return [
      StatsReport('v', 'inbound-rtp', 0, {'bytesReceived': bytes}),
    ];
  }

  @override
  Future<void> close() async => closed = true;
  @override
  dynamic noSuchMethod(Invocation i) => null;
}

/// 假的 mediad：sessionStarted 后马上发 offer（真鸭子实测隔 10–22 毫秒）
class FakeDuck {
  late HttpServer http;
  int sessions = 0, answers = 0;
  bool producer = true, offers = true;

  Future<void> start() async {
    http = await HttpServer.bind('127.0.0.1', 0);
    http.listen((q) async {
      final ws = await WebSocketTransformer.upgrade(q);
      void s(Object o) => ws.add(jsonEncode(o));
      s({'type': 'welcome'});
      ws.listen((d) {
        final m = jsonDecode(d as String) as Map;
        if (m['type'] == 'list') {
          s({
            'type': 'list',
            'producers': [
              if (producer) {'id': 'p'},
            ],
          });
        } else if (m['type'] == 'startSession') {
          final id = 's${++sessions}';
          s({'type': 'sessionStarted', 'sessionId': id});
          if (offers) {
            s({
              'type': 'peer',
              'sessionId': id,
              'sdp': {'type': 'offer', 'sdp': 'x'},
            });
          }
        } else if (m['type'] == 'peer') {
          answers++;
        }
      });
    });
  }
}

Future<void> until(bool Function() ok, {int ms = 3000}) async {
  final t = DateTime.now();
  while (!ok()) {
    if (DateTime.now().difference(t).inMilliseconds > ms) fail('等超时了');
    await Future<void>.delayed(ms10);
  }
}

Future<void> wait(int ms) => Future<void>.delayed(Duration(milliseconds: ms));

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  HttpOverrides.global = null;
  late FakeDuck duck;
  late MediaLink link;
  late List<FakePeer> peers;

  setUp(() async {
    binding.defaultBinaryMessenger.setMockMethodCallHandler(
      const MethodChannel('FlutterWebRTC.Method'),
      (c) async => c.method == 'createVideoRenderer' ? {'textureId': 1} : null,
    );
    duck = FakeDuck();
    await duck.start();
    peers = [];
    link = MediaLink(
      port: duck.http.port,
      tick: const Duration(milliseconds: 60),
      retryAfter: const Duration(milliseconds: 60),
      graceAfterDrop: const Duration(milliseconds: 80),
      createPeer: (_) async {
        await wait(40); // 手机建连接比 offer 到得慢
        final p = FakePeer();
        peers.add(p);
        return p;
      },
    );
  });
  tearDown(() async {
    await link.close();
    await duck.http.close(force: true);
  });

  test('offer 比手机准备好得早，也不会丢', () async {
    await link.open('127.0.0.1');
    await until(() => link.state == 'live' && duck.answers == 1);
    await wait(500);
    expect(duck.sessions, 1, reason: '画面正常时不该重连');
    expect(link.hasVideo, true);
  });

  test('鸭子断电：没有任何报错，只是收不到东西，也会重连', () async {
    await link.open('127.0.0.1');
    await until(() => link.state == 'live');
    peers.first.flowing = false;
    await until(() => duck.sessions == 2 && link.state == 'live');
    expect(peers.first.closed, true);
    expect(link.hasVideo, true);
  });

  test('鸭子一直不发 offer：会重试，好了就有画面', () async {
    duck.offers = false;
    await link.open('127.0.0.1');
    await until(() => duck.sessions >= 2);
    duck.offers = true;
    await until(() => link.state == 'live');
  });

  test('连接报断开后重连', () async {
    await link.open('127.0.0.1');
    await until(() => link.state == 'live');
    peers.first.onConnectionState!(
      RTCPeerConnectionState.RTCPeerConnectionStateDisconnected,
    );
    expect(link.state, 'lost');
    await until(() => duck.sessions == 2 && link.state == 'live');
  });

  test('抖一下自己恢复：画面回来，不重连', () async {
    await link.open('127.0.0.1');
    await until(() => link.state == 'live');
    final p = peers.first;
    p.onConnectionState!(
      RTCPeerConnectionState.RTCPeerConnectionStateDisconnected,
    );
    p.onConnectionState!(
      RTCPeerConnectionState.RTCPeerConnectionStateConnected,
    );
    expect(link.state, 'live');
    expect(link.hasVideo, true);
    await wait(300);
    expect(duck.sessions, 1);
  });

  test('关掉马上再开：新画面不会被旧连接的清理带走', () async {
    await link.open('127.0.0.1');
    await until(() => link.state == 'live');
    unawaited(link.close());
    await link.open('127.0.0.1');
    await until(() => link.state == 'live');
    await wait(400);
    expect(link.state, 'live');
    expect(duck.sessions, 2);
  });

  test('关掉画面后不会自己又连上', () async {
    await link.open('127.0.0.1');
    await until(() => link.state == 'live');
    peers.first.flowing = false;
    await link.close();
    await wait(500);
    expect(link.state, 'off');
    expect(duck.sessions, 1);
  });

  test('切回 App：正等着重试的马上重连，连着的不动', () async {
    final port = duck.http.port;
    await duck.http.close(force: true);
    final l = link = MediaLink(port: port, createPeer: (_) async => FakePeer());
    await l.open('127.0.0.1');
    await until(() => l.state == 'noservice'); // 自己要等 30 秒才再试
    l.wake();
    await until(() => l.state == 'noservice');
    final again = await HttpServer.bind('127.0.0.1', port);
    var hits = 0;
    again.listen((q) async {
      hits++;
      (await WebSocketTransformer.upgrade(q)).listen((_) {});
    });
    await wait(200);
    expect(hits, 0);
    l.wake();
    await until(() => hits == 1);
    l.wake();
    await wait(200);
    expect(hits, 1);
    await l.close();
    l.wake();
    await wait(200);
    expect(hits, 1);
    await again.close(force: true);
  });

  test('摄像头还没好：等着，不反复重连，好了就有画面', () async {
    duck.producer = false;
    // 真的是每 5 秒问一次、看门狗 15 秒；这里看门狗也用 5 秒一次
    final l = link = MediaLink(
      port: duck.http.port,
      createPeer: (_) async => FakePeer(),
    );
    var drops = 0;
    l.onChange = () {
      if (l.state == 'lost') drops++;
    };
    await l.open('127.0.0.1');
    await until(() => l.state == 'noproducer');
    await wait(17000);
    expect(l.state, 'noproducer');
    expect(drops, 0);
    duck.producer = true;
    await until(() => l.state == 'live', ms: 7000);
  });
}
