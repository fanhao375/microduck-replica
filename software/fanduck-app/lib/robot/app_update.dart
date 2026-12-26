/// App 自己的更新：到 GitHub 的发布页查新版 → 下载 → 核对 → 交给手机系统安装。
/// 鸭子的软件更新是另一回事，在 updates.dart。
///
/// 安装包放在 fanhao375/microduck-replica 的 Releases，标签写成 fanduck-v1.0.36，里面放一个 .apk。
/// 鸭子的软件也发在那里（microduck-software-v…），两边只认自己的标签，互不影响。
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'robot.dart';

const _repo = 'fanhao375/microduck-replica';
const appReleasesPage = 'https://github.com/$_repo/releases';
const appReleasesApi = 'https://api.github.com/repos/$_repo/releases?per_page=100';
const appDownloadBase = 'https://github.com/$_repo/releases/download/';

/// 1.0.36 → [1, 0, 36]；「1.0.35（36）」也认
List<int>? parseVersion(String s) {
  final m = RegExp(r'^(\d+)\.(\d+)\.(\d+)(?!\d)').firstMatch(s);
  return m == null ? null : [for (var i = 1; i <= 3; i++) int.parse(m[i]!)];
}

int compareVersion(List<int> a, List<int> b) {
  for (var i = 0; i < 3; i++) {
    if (a[i] != b[i]) return a[i].compareTo(b[i]);
  }
  return 0;
}

class AppRelease {
  final String version, url, sha256, notes;
  final int size;
  const AppRelease({required this.version, required this.url, required this.sha256, required this.size, this.notes = ''});

  Map<String, dynamic> toJson() => {'version': version, 'url': url, 'sha256': sha256, 'size': size, 'notes': notes};

  /// 存在手机里的、网上来的都走这里：版本、地址、校验值有一样不对就不要
  static AppRelease? fromJson(dynamic j) {
    if (j is! Map) return null;
    final v = j['version'], u = j['url'], h = j['sha256'], n = j['size'], t = j['notes'];
    if (v is! String || !RegExp(r'^\d{1,4}\.\d{1,4}\.\d{1,6}$').hasMatch(v)) return null;
    if (u is! String || !u.startsWith('${appDownloadBase}fanduck-v$v/') || !u.endsWith('.apk')) return null;
    if (h is! String || !RegExp(r'^[0-9a-f]{64}$').hasMatch(h)) return null;
    if (n is! int || n <= 0) return null;
    return AppRelease(version: v, url: u, sha256: h, size: n, notes: t is String ? t : '');
  }

  /// 发布列表里版本最高的那个 App。草稿、预发布、没放安装包的不算
  static AppRelease? newest(dynamic list) {
    if (list is! List) throw const FormatException('不是发布列表');
    AppRelease? best;
    for (final e in list) {
      if (e is! Map || e['draft'] == true || e['prerelease'] == true) continue;
      final tag = e['tag_name'], assets = e['assets'];
      if (tag is! String || !tag.startsWith('fanduck-v') || assets is! List) continue;
      final apks = [
        for (final a in assets)
          if (a is Map && '${a['name']}'.endsWith('.apk')) a,
      ];
      if (apks.length != 1) continue;
      final a = apks.single, d = '${a['digest']}';
      final r = fromJson({
        'version': tag.substring('fanduck-v'.length),
        'url': a['browser_download_url'],
        'sha256': d.startsWith('sha256:') ? d.substring(7) : null,
        'size': a['size'],
        'notes': e['body'],
      });
      if (r == null) continue;
      if (best == null || compareVersion(parseVersion(r.version)!, parseVersion(best.version)!) > 0) best = r;
    }
    return best;
  }
}

class AppUpdate extends ChangeNotifier {
  static AppUpdate of(Robot r) => r.ext<AppUpdate>((r) => AppUpdate(r));

  final Robot r;
  final http.Client Function() _client;
  final Future<Directory> Function() _cache;
  AppUpdate(this.r, {http.Client Function()? client, Future<Directory> Function()? cache})
    : _client = client ?? http.Client.new,
      _cache = cache ?? getTemporaryDirectory;

  static const _channel = MethodChannel('fanduck/app');
  static const _key = 'appUpdate';

  AppRelease? _found;
  DateTime? checkedAt;
  bool checking = false, downloading = false;

  /// 正在交给系统安装
  bool opening = false;

  /// 0～1
  double progress = 0;
  String? error;

  /// 查没查成过。没查成不能说「已经是最新的」
  bool get known => checkedAt != null;
  bool get busy => checking || downloading || opening;

  http.Client? _down;
  bool _dead = false;

  /// 比现在装着的新才算
  AppRelease? get offer {
    final f = _found, now = parseVersion(r.appVersion);
    if (f == null || now == null) return null;
    return compareVersion(parseVersion(f.version)!, now) > 0 ? f : null;
  }

  void _tell() {
    if (!_dead) notifyListeners();
  }

  /// 打开 App 时：先用上次查到的，过了半天再悄悄查一次。没查成不说
  Future<void> start() async {
    try {
      final j = jsonDecode((await SharedPreferences.getInstance()).getString(_key) ?? 'null');
      if (j is Map) {
        _found = AppRelease.fromJson(j['found']);
        final at = j['at'];
        if (at is int) checkedAt = DateTime.fromMillisecondsSinceEpoch(at);
        _tell();
      }
    } catch (_) {}
    if (offer == null) await _clean();
    final age = checkedAt == null ? null : DateTime.now().difference(checkedAt!);
    if (age == null || age.isNegative || age > const Duration(hours: 12)) await check(quiet: true);
  }

  /// 正在查的这次没查成要不要说。悄悄查到一半人打开了更新页，也要说
  bool _loud = false;

  Future<void> check({bool quiet = false}) async {
    if (checking && !quiet) _loud = true;
    if (busy) return;
    checking = true;
    _loud = !quiet;
    error = null;
    _tell();
    final c = _client();
    try {
      final list = await _json(c, appReleasesApi);
      if (list is! List) throw const FormatException('不是发布列表');
      // GitHub 的列表偶尔漏掉附件（鸭子的更新程序也遇到过）：比现在新的，单独再问一次
      final now = parseVersion(r.appVersion);
      for (var i = 0; i < list.length; i++) {
        final e = list[i], tag = e is Map ? '${e['tag_name']}' : '';
        if (e is! Map || !tag.startsWith('fanduck-v') || e['draft'] == true || e['prerelease'] == true) continue;
        final v = parseVersion(tag.substring('fanduck-v'.length)), a = e['assets'];
        if (a is List && a.isNotEmpty || v == null || now == null || compareVersion(v, now) <= 0 || e['id'] is! int) continue;
        list[i] = await _json(c, '${appReleasesApi.split('?').first}/${e['id']}');
      }
      _found = AppRelease.newest(list);
      checkedAt = DateTime.now();
      final sp = await SharedPreferences.getInstance();
      await sp.setString(_key, jsonEncode({'at': checkedAt!.millisecondsSinceEpoch, 'found': _found?.toJson()}));
    } catch (_) {
      if (_loud) error = '没查成。手机连不上 GitHub，换个网络再试';
    } finally {
      c.close();
      checking = false;
      _tell();
    }
  }

  static Future<dynamic> _json(http.Client c, String url) async {
    final res = await c
        .get(Uri.parse(url), headers: const {'Accept': 'application/vnd.github+json', 'User-Agent': 'fanduck-app'})
        .timeout(const Duration(seconds: 15));
    if (res.statusCode != 200) throw HttpException('${res.statusCode}');
    return jsonDecode(utf8.decode(res.bodyBytes));
  }

  Future<Directory> _dir() async => Directory('${(await _cache()).path}/app_update');

  /// 装完了，或者没有新版：下载过的不留
  Future<void> _clean() async {
    try {
      final d = await _dir();
      if (await d.exists()) await d.delete(recursive: true);
    } catch (_) {}
  }

  void cancel() => _down?.close();

  /// 更新页告诉这里：人现在正看着它吗。没看着就不弹安装界面：
  /// 在后台弹，系统会悄悄拦掉；正在遥控时弹，会盖住摇杆
  bool Function()? watching;

  /// 下载好了、还没弹安装界面的那一个
  String? _ready;
  bool get ready => _ready != null && _ready == offer?.sha256;

  /// 下载，核对，打开系统的安装界面。断了再点会接着下；下好的不重下
  Future<void> update() async {
    final rel = offer;
    if (rel == null || busy) return;
    final asked = ready; // 点的是「安装」
    downloading = true;
    progress = 0;
    error = null;
    _tell();
    final c = _down = _client();
    File? done;
    try {
      done = await _fetch(c, rel);
      if (_cancelled) done = null;
    } on _Bad {
      error = '下载的安装包不对，再试一次';
    } on FileSystemException {
      error = '存不下，手机空间可能满了';
    } catch (_) {
      if (!_cancelled) error = '下载断了，再点一次会接着下';
    } finally {
      c.close();
      _down = null;
      _cancelled = false;
      downloading = false;
      _ready = done == null ? null : rel.sha256;
      opening = done != null && (asked || ((watching?.call() ?? false) && r.driving != true));
      _tell();
    }
    if (done == null || !opening) return;
    try {
      await _channel.invokeMethod<void>('install', {'path': done.path});
    } catch (_) {
      error = '打不开安装界面，用浏览器下载';
    } finally {
      opening = false;
      _tell();
    }
  }

  bool _cancelled = false;

  /// 人点了「取消」：不算出错
  void stop() {
    if (!downloading) return;
    _cancelled = true;
    cancel();
  }

  Future<File> _fetch(http.Client c, AppRelease rel) async {
    final dir = await _dir();
    await dir.create(recursive: true);
    // 名字带校验值：同一个版本重新发过，不会接到旧的后面
    final name = 'fanduck-${rel.version}-${rel.sha256.substring(0, 12)}.apk';
    final file = File('${dir.path}/$name'), part = File('${dir.path}/$name.part');
    await for (final f in dir.list()) {
      if (f.path != file.path && f.path != part.path) await f.delete(recursive: true);
    }
    if (await file.exists()) {
      if (await _good(file, rel)) return file;
      await file.delete();
    }
    var have = await part.exists() ? await part.length() : 0;
    if (have > rel.size) {
      await part.delete();
      have = 0;
    }
    if (have < rel.size) {
      final req = http.Request('GET', Uri.parse(rel.url))..headers['User-Agent'] = 'fanduck-app';
      if (have > 0) req.headers['Range'] = 'bytes=$have-';
      final res = await c.send(req).timeout(const Duration(seconds: 20));
      if (res.statusCode == 200) {
        have = 0; // 不让接着下：从头来
      } else if (res.statusCode != 206 || have == 0) {
        throw HttpException('${res.statusCode}');
      }
      final out = await part.open(mode: have > 0 ? FileMode.append : FileMode.write);
      try {
        await for (final b in res.stream.timeout(const Duration(seconds: 30))) {
          if (_cancelled) throw const HttpException('取消');
          have += b.length;
          if (have > rel.size) {
            await part.delete();
            throw _Bad();
          }
          await out.writeFrom(b);
          final p = have / rel.size;
          if (p - progress >= 0.01 || p == 1) {
            progress = p;
            _tell();
          }
        }
      } finally {
        await out.close();
      }
      if (have < rel.size) throw const HttpException('没下完');
    }
    if (!await _good(part, rel)) {
      await part.delete();
      throw _Bad();
    }
    if (_cancelled) throw const HttpException('取消');
    return part.rename(file.path);
  }

  static Future<bool> _good(File f, AppRelease rel) async =>
      await f.length() == rel.size && '${await sha256.bind(f.openRead()).first}' == rel.sha256;

  @override
  void dispose() {
    _dead = true;
    cancel();
    super.dispose();
  }
}

class _Bad implements Exception {}
