import 'dart:async';
import 'dart:convert';

import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';

import 'errors.dart';

/// 蓝牙通道（鸭子上的 btd）。协议照官方 duck-ble / btd、DuckBuddy core/src/link.rs：
/// - GATT 服务 6f5d2a10-…，一个 RPC 特征 6f5d2a11-…，读写和通知都走它；
/// - 一行一个 JSON-RPC 2.0（换行分帧，没有包头），按 20 字节一块写出，收到的块拼成行；
/// - 先读一次特征：老固件要求加密读，安卓会弹「配对」；新驱动（control.62 的 btd，带
///   --insecure-no-pairing）不加密，直接读到，读回的 1 个字节是 btd 的接口版本；
/// - 再 hello（能回就用，不回就跳过）→ system.authenticate {pin}。
/// btd 不收 robot.move / head / stop / mode / subscribe：这些走 WiFi 视频通道。
class BleLink {
  static final service = Uuid.parse('6f5d2a10-3b47-4c8e-9a1f-2d7e8c4b6019');
  static final rpcChar = Uuid.parse('6f5d2a11-3b47-4c8e-9a1f-2d7e8c4b6019');
  static const chunk = 20;

  final FlutterReactiveBle ble = FlutterReactiveBle();

  StreamSubscription<ConnectionStateUpdate>? _conn;
  StreamSubscription<List<int>>? _notify;
  QualifiedCharacteristic? _qc;
  final List<int> _buf = [];
  int _nextId = 1;
  final Map<int, Completer<dynamic>> _waiting = {};
  Future<void> _writing = Future.value();
  String? deviceId;

  /// 连接时那次「配对读」读回的接口版本（特征值第 1 个字节）；没读到是 null。
  /// hello 没人回答时（新驱动上 updaterd 不在），用它判断这台 microduck 有哪些功能。
  int? gattApi;

  /// 断开（对方关机、走远）时调用。
  void Function()? onGone;

  /// 鸭子主动推来的通知（method + params）。
  void Function(String method, dynamic params)? onNotify;

  bool get connected => _qc != null;

  /// 每次开始连、断开都加一：上一次还没连完的那次靠它认出自己过期了。
  /// 不认的话，正在连甲时改点乙，20 秒后甲那次超时会重置插件、回头再连甲，乙就掉了。
  int _gen = 0;
  Completer<void>? _opening;

  Stream<DiscoveredDevice> scan({bool requireLocation = false}) =>
      ble.scanForDevices(
        withServices: [service],
        scanMode: ScanMode.lowLatency,
        requireLocationServicesEnabled: requireLocation,
      );

  /// 连 GATT、触发配对、打开通知。每一步都限时，不会一直转圈。
  Future<void> connect(String id, {void Function(String step)? step}) async {
    final gen = ++_gen;
    void alive() {
      if (gen != _gen) throw QError('superseded');
    }

    await _close();
    await _resetting; // 上一次没连上、正在重置插件：等它弄完，不然刚发起的连接会被一起清掉
    alive();
    deviceId = id;
    gattApi = null;
    step?.call('连蓝牙');
    try {
      await _open(id);
      alive();
    } on QError catch (e) {
      alive();
      if (e.code != 'gatt') rethrow;
      // 没连上：把蓝牙插件整个重置一遍。安卓这边的插件按地址记着「连接器」，旧的没清掉时
      // 新的连接请求会挂在旧连接器上，根本交不到系统手里——手机转满时间报「连到一半没反应」，
      // microduck 那边一条请求都收不到，只能杀掉 App 才好（2026-12-18 用手机的蓝牙记录和
      // duck-98d6 上的抓包对上了：17:43 以后 App 一次都没向系统登记过连接）。
      // 完全没回音的那种就是这个毛病，重置完马上再连一次；有明确失败原因的不重试，
      // 但也重置，免得下一次踩到。
      await _resetPlugin();
      alive();
      if (e.detail != _noAnswer) rethrow;
      await _open(id);
      alive();
    }
    try {
      await ble.requestMtu(deviceId: id, mtu: 247);
    } catch (_) {}
    try {
      await ble.discoverAllServices(id);
    } catch (_) {}
    alive();
    final qc = QualifiedCharacteristic(
      serviceId: service,
      characteristicId: rpcChar,
      deviceId: id,
    );
    // 老固件是加密读：第一次会失败并弹出系统配对框，配好以后再读就通了（DuckBuddy BleCentral 同样做法）。
    // 新驱动不加密，第一次就读到；读回的第 1 个字节是 btd 的接口版本，留着备用。
    step?.call('配对');
    Object? last;
    for (var i = 0; i < 12; i++) {
      try {
        final v = await ble
            .readCharacteristic(qc)
            .timeout(const Duration(seconds: 8));
        alive();
        if (v.isNotEmpty) gattApi = v.first;
        last = null;
        break;
      } catch (e) {
        alive();
        last = e;
        await Future<void>.delayed(const Duration(milliseconds: 2500));
        alive();
      }
    }
    if (last != null) {
      await disconnect();
      throw QError('bond', last.toString());
    }
    _buf.clear();
    _notify = ble
        .subscribeToCharacteristic(qc)
        .listen(_onChunk, onError: (_) {});
    _qc = qc;
    await Future<void>.delayed(const Duration(milliseconds: 300));
    alive();
  }

  static const _noAnswer = '插件没有回音';

  /// 发起连接，等到连上；断开 / 出错 / 20 秒没回音都抛 QError('gatt')。
  Future<void> _open(String id) async {
    await _conn?.cancel();
    final ready = _opening = Completer<void>();
    _conn = ble
        .connectToDevice(id: id, connectionTimeout: const Duration(seconds: 15))
        .listen(
          (u) {
            if (u.connectionState == DeviceConnectionState.connected) {
              if (!ready.isCompleted) ready.complete();
            } else if (u.connectionState ==
                DeviceConnectionState.disconnected) {
              if (!ready.isCompleted) {
                ready.completeError(QError('gatt', u.failure?.message));
              } else {
                _gone();
              }
            }
          },
          onError: (Object e) {
            if (!ready.isCompleted) {
              ready.completeError(QError('gatt', e.toString()));
            } else {
              _gone();
            }
          },
        );
    await ready.future.timeout(
      const Duration(seconds: 20),
      onTimeout: () => throw QError('gatt', _noAnswer),
    );
  }

  /// 把蓝牙插件关掉再初始化：安卓端会丢掉它记着的全部连接器，换一个新的蓝牙客户端。
  Future<void> _resetPlugin() => _resetting = _doReset().whenComplete(() => _resetting = null);
  Future<void>? _resetting;

  Future<void> _doReset() async {
    await _conn?.cancel();
    _conn = null;
    try {
      await ble.deinitialize().timeout(const Duration(seconds: 3));
    } catch (_) {}
    try {
      await ble.initialize().timeout(const Duration(seconds: 3));
    } catch (_) {}
    await Future<void>.delayed(const Duration(milliseconds: 300));
  }

  void _gone() {
    _qc = null;
    for (final w in _waiting.values) {
      if (!w.isCompleted) w.completeError(QError('not_connected'));
    }
    _waiting.clear();
    onGone?.call();
  }

  Future<void> disconnect() {
    _gen++;
    return _close();
  }

  Future<void> _close() async {
    final open = _opening;
    _opening = null;
    // 还在等的那次连接马上收场，不让它等满 20 秒
    if (open != null && !open.isCompleted) open.completeError(QError('superseded'));
    final had = _conn != null;
    await _notify?.cancel();
    _notify = null;
    await _conn?.cancel();
    _conn = null;
    _qc = null;
    for (final w in _waiting.values) {
      if (!w.isCompleted) w.completeError(QError('not_connected'));
    }
    _waiting.clear();
    if (had) await Future<void>.delayed(const Duration(milliseconds: 200));
  }

  void _onChunk(List<int> data) {
    _buf.addAll(data);
    int at;
    while ((at = _buf.indexOf(10)) >= 0) {
      final lineBytes = _buf.sublist(0, at);
      _buf.removeRange(0, at + 1);
      final line = utf8.decode(lineBytes, allowMalformed: true).trim();
      if (line.isEmpty) continue;
      Map<String, dynamic> m;
      try {
        m = jsonDecode(line) as Map<String, dynamic>;
      } catch (_) {
        continue;
      }
      final id = m['id'];
      if (id is int && _waiting.containsKey(id)) {
        final w = _waiting.remove(id)!;
        if (m['error'] != null) {
          final err = m['error'];
          w.completeError(
            QError(
              'refused',
              err is Map
                  ? (err['message']?.toString() ?? jsonEncode(err))
                  : err.toString(),
            ),
          );
        } else {
          w.complete(m['result']);
        }
      } else if (m['method'] is String) {
        onNotify?.call(m['method'] as String, m['params']);
      }
    }
  }

  Future<void> _write(String line) {
    final qc = _qc;
    if (qc == null) return Future.error(QError('not_connected'));
    final bytes = utf8.encode('$line\n');
    // 一次只写一条，按块顺序写完再写下一条，两条指令的块不会交错
    _writing = _writing.catchError((_) {}).then((_) async {
      for (var i = 0; i < bytes.length; i += chunk) {
        final end = i + chunk < bytes.length ? i + chunk : bytes.length;
        await ble.writeCharacteristicWithResponse(
          qc,
          value: bytes.sublist(i, end),
        );
      }
    });
    return _writing;
  }

  /// 发一条指令；老固件说「unknown field xxx」时去掉这个参数再发一次（最多去 3 个）。
  Future<dynamic> call(
    String method, [
    Map<String, dynamic>? params,
    Duration timeout = const Duration(seconds: 8),
  ]) async {
    var p = params == null
        ? <String, dynamic>{}
        : Map<String, dynamic>.from(params);
    for (var i = 0; ; i++) {
      try {
        return await _call1(method, p, timeout);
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

  Future<dynamic> _call1(
    String method,
    Map<String, dynamic>? params,
    Duration timeout,
  ) {
    if (_qc == null) return Future.error(QError('not_connected'));
    final id = _nextId++;
    final c = Completer<dynamic>();
    _waiting[id] = c;
    _write(
      jsonEncode({
        'jsonrpc': '2.0',
        'id': id,
        'method': method,
        'params': params ?? {},
      }),
    ).catchError((Object e) {
      if (!c.isCompleted) c.completeError(QError('gatt', e.toString()));
      _waiting.remove(id);
    });
    return c.future.timeout(
      timeout,
      onTimeout: () {
        _waiting.remove(id);
        throw QError('timeout');
      },
    );
  }
}

/// 广播里的厂商数据（公司 ID 0xFFFF）：4 字节 IPv4，有时后面再跟 1 个标记字节。
/// 0x01 = 扩展广播的副本，0x02 = 正连着别的手机、暂时不能连（control.62 duck-ble adv.rs）。
/// 老固件只有 4 字节地址，没有标记。
class BleAdvert {
  final String? ip; // 0.0.0.0（还没连 WiFi）也记成 null
  final bool busy;
  const BleAdvert(this.ip, this.busy);

  static const _busyMark = 0x02;

  /// [data] 是插件给的厂商数据。安卓和 iOS 一般带 2 字节公司 ID 前缀（小端 FF FF）；
  /// 也兼容没有前缀的情况。认不出来返回 null。
  static BleAdvert? parse(List<int> data) {
    var d = data;
    if (d.length >= 6 && d[0] == 0xFF && d[1] == 0xFF) {
      d = d.sublist(2);
    }
    if (d.length != 4 && d.length != 5) return null;
    final ip = d.sublist(0, 4).every((b) => b == 0) ? null : d.sublist(0, 4).join('.');
    return BleAdvert(ip, d.length == 5 && d[4] == _busyMark);
  }
}
