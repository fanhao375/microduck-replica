import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_webrtc/flutter_webrtc.dart';

import 'errors.dart';

/// 画面和摇杆：鸭子上 mediad 的 WebRTC（照鸭子自己的 mediad/webclient、DuckBuddy signalling.rs）。
/// 信令 ws://IP:8443：welcome → list → startSession → 鸭子发 offer → 我们 answer，ICE 双向；
/// 鸭子建 control（可靠，可能还有 teleop）数据通道，一行一个 JSON-RPC。
class MediaLink {
  MediaLink({
    this.port = 8443,
    this.tick = const Duration(seconds: 5),
    this.retryAfter = const Duration(seconds: 5),
    this.graceAfterDrop = const Duration(seconds: 3),
    Future<RTCPeerConnection> Function(Map<String, dynamic>)? createPeer,
  }) : _createPeer = createPeer ?? createPeerConnection;

  final int port;

  /// 看门狗多久看一次；连续 [_maxIdle] 次什么都没收到就整个重连
  final Duration tick;
  final Duration retryAfter;

  /// 连接报「断开」后等多久再重连（WiFi 抖一下它常常自己就好了）
  final Duration graceAfterDrop;
  final Future<RTCPeerConnection> Function(Map<String, dynamic>) _createPeer;

  static const _maxIdle = 3;
  Timer? _watch;
  int _idle = 0;
  num _lastBytes = 0;

  /// 每次关掉 / 重连加一：老连接迟到的回调和 await 靠它认出自己过期了
  int _gen = 0;
  bool _opening = false;
  bool _gotTrack = false;

  WebSocket? _ws;
  RTCPeerConnection? _pc;
  String? _sid;
  RTCDataChannel? _control, _teleop;
  final RTCVideoRenderer renderer = RTCVideoRenderer();
  bool _rendererReady = false;
  bool want = false;
  String? ip;
  Timer? _retry;
  int _nextId = 1;
  int? _videoId, _subId;

  /// robot.subscribe 的回复（里面有这台鸭子的情绪动作列表等）
  void Function(Map<String, dynamic> result)? onSubscribed;
  final Map<int, Completer<dynamic>> _pending = {};

  /// off / noip / connecting / noproducer / live / lost / error
  String state = 'off';
  /// microduck 报的画面安装角度（顺时针，度）。显示用 Robot.videoTurns，它还加上了用户自己转的
  int rotate = 0;
  bool hasVideo = false;

  void Function()? onChange;
  void Function(Map<String, dynamic> state)? onRobotState;

  bool get controlOpen =>
      _control?.state == RTCDataChannelState.RTCDataChannelOpen;

  Future<void> _ensureRenderer() async {
    if (!_rendererReady) {
      await renderer.initialize();
      _rendererReady = true;
    }
  }

  /// 画面要顺时针转几个 90°：microduck 报的安装角度 + 用户在摄像头页自己转的
  static int turnsOf(int robotDeg, int userDeg) =>
      ((robotDeg + userDeg) ~/ 90) % 4;

  void _set(String s) {
    state = s;
    onChange?.call();
  }

  Future<void> open(String? addr) async {
    want = true;
    if (addr != null && addr != ip) {
      _drop();
      ip = addr;
      _set('connecting');
    }
    if (!want || _ws != null || _opening) return;
    if (ip == null) {
      _set('noip');
      return;
    }
    final gen = _gen;
    _opening = true;
    WebSocket ws;
    try {
      await _ensureRenderer();
      if (gen != _gen) return;
      _set('connecting');
      final connecting = WebSocket.connect('ws://$ip:$port');
      ws = await connecting.timeout(
        const Duration(seconds: 6),
        onTimeout: () {
          // 超时以后才连上的那条没人要，关掉
          connecting.then((w) => w.close(), onError: (_) {});
          throw TimeoutException('media');
        },
      );
    } catch (e) {
      if (gen != _gen) return;
      // 端口直接拒绝 = microduck 上的视频服务（mediad）没开，多半是没检测到摄像头
      final refused = e is SocketException && (e.osError?.errorCode == 111 || e.osError?.errorCode == 61 || e.message.toLowerCase().contains('refused'));
      _set(refused ? 'noservice' : 'lost');
      _scheduleRetry(refused ? retryAfter * 6 : retryAfter);
      return;
    } finally {
      if (gen == _gen) _opening = false;
    }
    if (gen != _gen) {
      unawaited(ws.close().catchError((_) {})); // 等的时候已经关掉画面 / 换了一台
      return;
    }
    _ws = ws;
    _startWatch(gen);
    // 一条一条按顺序处理：鸭子在 sessionStarted 后一二十毫秒就发 offer，
    // 那时 RTCPeerConnection 可能还没建好，并行处理会把 offer 丢掉，画面就一直打不开
    var queue = Future<void>.value();
    ws.listen(
      (data) => queue = queue
          .then((_) => _ws == ws ? _onSignal(ws, data) : null)
          .catchError((_) {}), // 这次没协商成：看门狗会重连
      onDone: () {
        if (_ws != ws) return;
        _drop();
        _set('lost');
        _scheduleRetry(retryAfter);
      },
      onError: (_) {},
    );
  }

  /// App 回到前台：正等着重试的话现在就试，不等那几秒 / 几十秒。
  /// 连着的不动，真断了由看门狗发现。
  void wake() {
    if (!want || _ws != null || _opening || _retry?.isActive != true) return;
    _retry?.cancel();
    open(null);
  }

  void _scheduleRetry(Duration d) {
    _retry?.cancel();
    if (want) _retry = Timer(d, () => open(null));
  }

  /// 丢掉现在这条连接。不等对方回应：鸭子断电时 close() 要等好几秒，
  /// 等完再清理会把这期间新建的连接一起清掉。
  void _drop() {
    _gen++;
    _opening = false;
    _watch?.cancel();
    _retry?.cancel();
    final ws = _ws;
    _ws = null;
    if (ws != null) unawaited(ws.close().catchError((_) {}));
    _teardown();
  }

  void _reconnect() {
    if (!want) return;
    _drop();
    _set('lost');
    open(null);
  }

  /// 鸭子直接断电、WiFi 断开时，手机这头的连接不会报错，只是再也收不到东西。
  /// 视频数据在涨、或者控制通道还有消息，就算活着；连续几次都没有就重连。
  void _startWatch(int gen) {
    _watch?.cancel();
    _idle = 0;
    _lastBytes = 0;
    _watch = Timer.periodic(tick, (_) async {
      _idle++;
      final pc = _pc;
      if (pc != null) {
        try {
          num bytes = 0;
          for (final s in await pc.getStats().timeout(tick)) {
            if (s.type != 'inbound-rtp') continue;
            final b = s.values['bytesReceived'];
            bytes += b is num ? b : num.tryParse('$b') ?? 0;
          }
          if (gen != _gen || pc != _pc) return;
          if (bytes > _lastBytes) _idle = 0;
          _lastBytes = bytes;
        } catch (_) {}
      }
      if (gen == _gen && _idle >= _maxIdle) _reconnect();
    });
  }

  void _send(WebSocket ws, Map<String, dynamic> m) {
    if (ws.readyState == WebSocket.open) ws.add(jsonEncode(m));
  }

  Future<void> _onSignal(WebSocket ws, dynamic data) async {
    Map<String, dynamic> m;
    try {
      m = jsonDecode(data as String) as Map<String, dynamic>;
    } catch (_) {
      return;
    }
    final type = m['type'];
    if (type == 'welcome') {
      _send(ws, {'type': 'list'});
    } else if (type == 'list') {
      final producers = (m['producers'] as List?) ?? [];
      if (producers.isEmpty) {
        _idle = 0; // 信令通着，只是摄像头还没好
        _set('noproducer');
        _retry?.cancel();
        _retry = Timer(
          const Duration(seconds: 5),
          () => _send(ws, {'type': 'list'}),
        );
        return;
      }
      if (_sid == null)
        _send(ws, {
          'type': 'startSession',
          'peerId': (producers.first as Map)['id'],
        });
    } else if (type == 'sessionStarted') {
      await _makePeer(ws, m['sessionId'] as String?);
    } else if (type == 'peer' && m['sessionId'] == _sid && _pc != null) {
      final sdp = m['sdp'];
      final ice = m['ice'];
      if (sdp is Map && sdp['type'] == 'offer') {
        final pc = _pc!;
        await pc.setRemoteDescription(
          RTCSessionDescription(sdp['sdp'] as String, 'offer'),
        );
        final ans = await pc.createAnswer({});
        await pc.setLocalDescription(ans);
        if (pc != _pc) return;
        _send(ws, {
          'type': 'peer',
          'sessionId': _sid,
          'sdp': {'type': 'answer', 'sdp': ans.sdp},
        });
      } else if (ice is Map && ice['candidate'] != null) {
        try {
          await _pc!.addCandidate(
            RTCIceCandidate(
              ice['candidate'] as String,
              (ice['sdpMid'] as String?) ?? '',
              (ice['sdpMLineIndex'] as num?)?.toInt() ?? 0,
            ),
          );
        } catch (_) {}
      }
    } else if (type == 'endSession' || type == 'error') {
      _teardown();
      _retry?.cancel();
      _retry = Timer(
        const Duration(seconds: 2),
        () => _send(ws, {'type': 'list'}),
      );
    }
  }

  Future<void> _makePeer(WebSocket ws, String? sid) async {
    _teardown();
    final pc = await _createPeer({
      'iceServers': [],
      'sdpSemantics': 'unified-plan',
    });
    if (_ws != ws) {
      unawaited(pc.close().catchError((_) {}));
      return;
    }
    _pc = pc;
    _sid = sid;
    _lastBytes = 0;
    pc.onIceCandidate = (c) {
      if (pc == _pc && c.candidate != null && _sid != null) {
        _send(ws, {
          'type': 'peer',
          'sessionId': _sid,
          'ice': {'candidate': c.candidate, 'sdpMLineIndex': c.sdpMLineIndex},
        });
      }
    };
    pc.onTrack = (e) {
      if (pc != _pc || e.track.kind != 'video') return;
      if (e.streams.isNotEmpty) renderer.srcObject = e.streams.first;
      _gotTrack = true;
      hasVideo = true;
      _set('live');
    };
    pc.onDataChannel = (dc) {
      if (pc != _pc) return;
      if (dc.label == 'teleop') {
        _teleop = dc;
      } else {
        _control = dc;
      }
      dc.onMessage = (msg) {
        if (pc == _pc) _onControl(msg.text);
      };
      dc.onDataChannelState = (s) {
        if (s == RTCDataChannelState.RTCDataChannelOpen) _controlOpened(dc);
        onChange?.call();
      };
      if (dc.state == RTCDataChannelState.RTCDataChannelOpen)
        _controlOpened(dc);
    };
    pc.onConnectionState = (s) {
      if (pc != _pc) return;
      if (s == RTCPeerConnectionState.RTCPeerConnectionStateFailed ||
          s == RTCPeerConnectionState.RTCPeerConnectionStateDisconnected) {
        hasVideo = false;
        _set('lost');
        _retry?.cancel();
        _retry = Timer(graceAfterDrop, () {
          if (pc == _pc) _reconnect();
        });
      } else if (s == RTCPeerConnectionState.RTCPeerConnectionStateConnected &&
          state == 'lost') {
        _retry?.cancel(); // 自己恢复了
        hasVideo = _gotTrack;
        _set(_gotTrack ? 'live' : 'connecting');
      }
    };
  }

  RTCDataChannel? _openedDc;

  void _controlOpened(RTCDataChannel dc) {
    if (dc != _control || identical(dc, _openedDc)) return; // 只在打开时发一次订阅
    _openedDc = dc;
    _subId = _nextId++;
    dc.send(
      RTCDataChannelMessage(
        jsonEncode({
          'jsonrpc': '2.0',
          'id': _subId,
          'method': 'robot.subscribe',
          'params': {'hz': 10},
        }),
      ),
    );
    _videoId = _nextId++;
    dc.send(
      RTCDataChannelMessage(
        jsonEncode({
          'jsonrpc': '2.0',
          'id': _videoId,
          'method': 'media.video',
          'params': {},
        }),
      ),
    );
    onChange?.call();
  }

  void _onControl(String text) {
    _idle = 0;
    for (final line in text.split('\n')) {
      if (line.trim().isEmpty) continue;
      Map<String, dynamic> m;
      try {
        m = jsonDecode(line) as Map<String, dynamic>;
      } catch (_) {
        continue;
      }
      final id = m['id'];
      if (id != null && id == _subId) {
        if (m['result'] is Map)
          onSubscribed?.call(Map<String, dynamic>.from(m['result'] as Map));
        continue;
      }
      if (id != null && id == _videoId) {
        _video(m['result']);
        continue;
      }
      if (id is int && _pending.containsKey(id)) {
        final w = _pending.remove(id)!;
        if (m['error'] != null) {
          final err = m['error'];
          w.completeError(
            QError(
              'refused',
              err is Map ? err['message']?.toString() : err.toString(),
            ),
          );
        } else {
          w.complete(m['result']);
        }
        continue;
      }
      if (m['method'] == 'media.video') {
        _video(m['params']);
      } else if (m['method'] == 'robot.state' && m['params'] is Map) {
        onRobotState?.call(Map<String, dynamic>.from(m['params'] as Map));
      }
    }
  }

  void _video(dynamic info) {
    if (info is Map && info['rotate'] is num) {
      rotate = (info['rotate'] as num).toInt();
      onChange?.call();
    }
  }

  void _teardown() {
    for (final w in _pending.values) {
      if (!w.isCompleted) w.completeError(QError('not_connected'));
    }
    _pending.clear();
    try {
      _pc?.close();
    } catch (_) {}
    _pc = null;
    _sid = null;
    _control = null;
    _teleop = null;
    _gotTrack = false;
    hasVideo = false;
    if (_rendererReady) renderer.srcObject = null;
    onChange?.call();
  }

  Future<void> close({bool keepWant = false}) async {
    if (!keepWant) want = false;
    _drop();
    _set(keepWant ? 'connecting' : 'off');
  }

  /// 换一只：关掉，地址也忘掉。不忘的话，「开画面」会用旧地址连回原来那只
  void leave() {
    want = false;
    _drop();
    ip = null;
    rotate = 0;
    _set('off');
  }

  /// 连续意图（摇杆）：通知、不等回话；有 teleop 走 teleop。
  bool notify(String method, Map<String, dynamic> params) {
    if (!controlOpen) return false;
    final dc = _teleop?.state == RTCDataChannelState.RTCDataChannelOpen
        ? _teleop!
        : _control!;
    dc.send(
      RTCDataChannelMessage(
        jsonEncode({'jsonrpc': '2.0', 'method': method, 'params': params}),
      ),
    );
    return true;
  }

  Future<dynamic> request(
    String method, [
    Map<String, dynamic>? params,
    Duration timeout = const Duration(seconds: 8),
  ]) async {
    var p = params == null
        ? <String, dynamic>{}
        : Map<String, dynamic>.from(params);
    for (var i = 0; ; i++) {
      try {
        return await _request1(method, p, timeout);
      } catch (e) {
        final f = unknownField(e);
        if (i < 3 && f != null && p.containsKey(f)) {
          p = Map<String, dynamic>.from(p)..remove(f);
          continue;
        }
        rethrow;
      }
    }
  }

  Future<dynamic> _request1(
    String method,
    Map<String, dynamic>? params,
    Duration timeout,
  ) {
    if (!controlOpen) return Future.error(QError('no_wifi_link'));
    final id = _nextId++;
    final c = Completer<dynamic>();
    _pending[id] = c;
    _control!.send(
      RTCDataChannelMessage(
        jsonEncode({
          'jsonrpc': '2.0',
          'id': id,
          'method': method,
          'params': params ?? {},
        }),
      ),
    );
    return c.future.timeout(
      timeout,
      onTimeout: () {
        _pending.remove(id);
        throw QError('timeout');
      },
    );
  }
}
