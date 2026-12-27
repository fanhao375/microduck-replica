// App 更新：认哪个发布、比版本、断了接着下、下错了不装
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:fanduck/robot/app_update.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/harness.dart';

final apk = List<int>.generate(5000, (i) => i % 251);
Map<String, dynamic> rel(String v, {String? tag, bool pre = false, bool draft = false, String? digest, String? url, int n = 1}) {
  final t = tag ?? 'fanduck-v$v';
  return {
    'tag_name': t,
    'prerelease': pre,
    'draft': draft,
    'body': '- 改了 $v',
    'assets': [
      for (var i = 0; i < n; i++)
        {
          'name': 'fanduck-$v.apk',
          'size': apk.length,
          'digest': digest ?? 'sha256:${sha256.convert(apk)}',
          'browser_download_url': url ?? '$appDownloadBase$t/fanduck-$v.apk',
        },
    ],
  };
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory tmp;
  late FakeRobot robot;
  final installed = <String>[];
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    tmp = Directory.systemTemp.createTempSync('fanduck_up');
    installed.clear();
    // 建 Robot 时会碰到录音、蓝牙这些插件，这里都没有：一律回「好」
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.allMessagesHandler = (_, handler, message) async =>
        handler == null ? const StandardMethodCodec().encodeSuccessEnvelope(null) : handler(message);
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(
      const MethodChannel('fanduck/app'),
      (c) async {
        installed.add((c.arguments as Map)['path'] as String);
        return null;
      },
    );
  });
  tearDown(() => tmp.deleteSync(recursive: true));

  AppUpdate make(List<Map<String, dynamic>> list, Future<http.StreamedResponse> Function(http.BaseRequest q)? down, {int status = 200}) {
    final r = FakeRobot()..appVersion = '1.0.9（10）';
    return AppUpdate(
      robot = r,
      cache: () async => tmp,
      client: () => MockClient.streaming((q, _) async {
        if ('${q.url}' == appReleasesApi) {
          return http.StreamedResponse(Stream.value(utf8.encode(jsonEncode(list))), status);
        }
        return down!(q);
      }),
    )..watching = () => true;
  }

  test('只认正式的 fanduck-v，挑最高的', () {
    final got = AppRelease.newest([
      rel('2026.12.20', tag: 'microduck-software-v2026.12.20'),
      rel('1.0.9'),
      rel('1.0.10'),
      rel('1.0.12', pre: true),
      rel('1.0.13', draft: true),
      rel('1.0.14', url: 'https://example.com/fanduck-v1.0.14/a.apk'),
      rel('1.0.15', digest: ''),
      rel('1.0.16', n: 2),
      rel('1.0.17', n: 0),
      rel('1.0', tag: 'fanduck-v1.0'),
    ]);
    expect(got?.version, '1.0.10');
    expect(AppRelease.newest([]), isNull);
    expect(() => AppRelease.newest({'message': 'rate limit'}), throwsFormatException);
  });

  test('一样的、旧的不提；新的提，下次打开不用再查', () async {
    for (final v in ['1.0.9', '1.0.8']) {
      final u = make([rel(v)], null);
      await u.check();
      expect(u.offer, isNull);
      expect(u.known, isTrue);
    }
    final u = make([rel('1.0.10')], null);
    await u.check();
    expect(u.offer?.version, '1.0.10');
    final again = make([], null, status: 500);
    await again.start();
    expect(again.offer?.version, '1.0.10');
  });

  test('没查成：自己点的要说，打开时悄悄查的不说', () async {
    final u = make([], null, status: 403);
    await u.start();
    expect(u.error, isNull);
    expect(u.known, isFalse);
    await u.check();
    expect(u.error, contains('没查成'));
  });

  test('断了接着下，核对对了才装；再点不重下', () async {
    final ranges = <String?>[];
    final u = make([rel('1.0.10')], (q) async {
      final g = q.headers['Range'];
      ranges.add(g);
      if (g == null) {
        Stream<List<int>> half() async* {
          yield apk.sublist(0, 2000);
          throw const SocketException('断');
        }
        return http.StreamedResponse(half(), 200);
      }
      return http.StreamedResponse(Stream.value(apk.sublist(2000)), 206);
    });
    await u.check();
    await u.update();
    expect(u.error, contains('下载断了'));
    expect(installed, isEmpty);
    await u.update();
    expect(ranges, [null, 'bytes=2000-']);
    expect(u.error, isNull);
    expect(File(installed.single).readAsBytesSync(), apk);
    await u.update();
    expect(ranges.length, 2);
    expect(installed.length, 2);
  });

  test('服务器不肯接着下：从头来，不接错', () async {
    var n = 0;
    final u = make([rel('1.0.10')], (q) async => http.StreamedResponse(Stream.value(n++ == 0 ? apk.sublist(0, 100) : apk), 200));
    await u.check();
    await u.update();
    expect(installed, isEmpty);
    await u.update();
    expect(File(installed.single).readAsBytesSync(), apk);
  });

  test('内容不对、太长：不装，也不留着', () async {
    for (final bad in [List.filled(apk.length, 7), [...apk, 1]]) {
      final u = make([rel('1.0.10')], (q) async => http.StreamedResponse(Stream.value(bad), 200));
      await u.check();
      await u.update();
      expect(u.error, contains('不对'));
      expect(installed, isEmpty);
      expect(tmp.listSync(recursive: true).whereType<File>(), isEmpty);
    }
  });

  test('点取消：停下，不报错', () async {
    late AppUpdate u;
    Stream<List<int>> slow() async* {
      yield apk.sublist(0, 1000);
      u.stop();
      yield apk.sublist(1000);
    }
    u = make([rel('1.0.10')], (q) async => http.StreamedResponse(slow(), 200));
    await u.check();
    await u.update();
    expect(u.error, isNull);
    expect(u.downloading, isFalse);
    expect(installed, isEmpty);
  });

  test('装好新版以后，下载过的安装包清掉', () async {
    File('${tmp.path}/app_update/old.apk').createSync(recursive: true);
    await make([], null).start();
    expect(Directory('${tmp.path}/app_update').existsSync(), isFalse);
  });

  test('没在看、或者鸭子在走：不弹安装界面，等人点「安装」', () async {
    for (final walk in [false, true]) {
      installed.clear();
      final u = make([rel('1.0.10')], (q) async => http.StreamedResponse(Stream.value(apk), 200));
      if (walk) {
        setScene(robot, 'standing');
        robot.studio.state!['posture'] = 'walking';
        expect(robot.driving, isTrue);
      } else {
        u.watching = null;
      }
      await u.check();
      await u.update();
      expect(installed, isEmpty);
      expect(u.ready, isTrue);
      await u.update();
      expect(installed.length, 1);
    }
  });

  test('下好的正在核对时点取消：不弹', () async {
    final u = make([rel('1.0.10')], (q) async => http.StreamedResponse(Stream.value(apk), 200));
    await u.check();
    await u.update();
    final f = u.update();
    u.stop();
    await f;
    expect(installed.length, 1);
    expect(u.error, isNull);
  });

  test('悄悄查到一半人来看：没查成要说', () async {
    final u = make([], null, status: 500);
    final f = u.check(quiet: true);
    await u.check();
    await f;
    expect(u.error, contains('没查成'));
  });

  test('列表漏了附件：单独再问一次', () async {
    final asked = <String>[];
    final u = AppUpdate(
      FakeRobot()..appVersion = '1.0.9（10）',
      cache: () async => tmp,
      client: () => MockClient((q) async {
        asked.add(q.url.path);
        if (q.url.path.endsWith('/7')) return http.Response.bytes(utf8.encode(jsonEncode(rel('1.0.10'))), 200);
        return http.Response.bytes(utf8.encode(jsonEncode([rel('1.0.10', n: 0)..['id'] = 7, rel('1.0.8', n: 0)..['id'] = 6])), 200);
      }),
    );
    await u.check();
    expect(asked.length, 2);
    expect(u.offer?.version, '1.0.10');
  });
}
