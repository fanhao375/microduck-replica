import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'me_hw_common.dart';
import 'nav.dart';
import 'pair.dart';
import 'theme.dart';
import 'widgets.dart';

/// 它连着哪个 WiFi、电脑版的几个网址、存过的 WiFi。设备页、「WiFi」页、「电脑版」页都从这里拿。
/// 地址：Studio state 帧里的 net{known, mode, ssid, signal, ip4, ip_now, hostname, url_local, url_host,
///   urls:[{kind(ip|host|local), url}], hotspot{ssid}}；Studio 没连着时只有 App 自己知道的那个 IP。
/// 存过的 WiFi：让它扫一遍（Studio /ws net.op {op:'scan'} → {networks:[{ssid, signal, saved}], cached}，
///   或蓝牙 net.scan），列出其中 saved 为真的。所以只列得出现在扫得到的。
/// 字段照 microduck-replica studio/net.py 写的，真机上还没对过。

String? _text(dynamic v) {
  final s = v?.toString().trim() ?? '';
  return s.isEmpty ? null : s;
}

/// Studio 报的网络状态（它自己知道配网状态时才算）；没连 Studio 或它不知道是 null
Map<String, dynamic>? studioNetKnown(Robot r) {
  final n = r.studioNet;
  return n != null && n['known'] == true ? n : null;
}

/// 它的 WiFi：连着一个、开着自己的热点、正在连、没连、没找到无线网卡
enum NetKind { wifi, hotspot, joining, none, broken }

/// [ssid] 只有连着时才有；读不到名字是 null
typedef DuckNet = ({NetKind kind, String? ssid, num? signal});

/// 蓝牙读到的优先，没有就用 Studio 报的；都没读到是 null。WiFi 明明通着、蓝牙却说没连，那是以前读到的，不算
DuckNet? netNow(Robot r) {
  if (r.studioNet?['mode'] == 'hotspot') return (kind: NetKind.hotspot, ssid: null, signal: null);
  final n = (r.controlOpen || r.studioReady) && !r.robotOnWifi && !r.viaHotspot ? null : r.netStatus;
  if (n != null) {
    final kind = switch (n['state']) {
      'connected' => r.robotOnWifi ? NetKind.wifi : (r.viaHotspot ? NetKind.hotspot : NetKind.none), // 它自己的热点不算 WiFi
      'connecting' => NetKind.joining,
      'unavailable' => NetKind.broken,
      _ => NetKind.none,
    };
    return (kind: kind, ssid: kind == NetKind.wifi ? _text(n['ssid']) : null, signal: kind == NetKind.wifi ? numOf(n['signal']) : null);
  }
  final s = studioNetKnown(r);
  if (s == null) return null;
  final ssid = _text(s['ssid']);
  return (kind: ssid == null ? NetKind.none : NetKind.wifi, ssid: ssid, signal: numOf(s['signal']));
}

/// 设备页 WiFi 那一行右边写什么，要人动手的 [warn] 是 true；没读到是 null
({String text, bool warn})? netBrief(Robot r) {
  final n = netNow(r);
  if (n == null) return null;
  switch (n.kind) {
    case NetKind.hotspot:
      return (text: '还连着它的热点', warn: true);
    case NetKind.joining:
      return (text: '正在连…', warn: false);
    case NetKind.none:
      return (text: '没连上', warn: true);
    case NetKind.broken:
      return (text: '没找到无线网卡', warn: true);
    case NetKind.wifi:
      if (!r.netMismatch) return n.ssid == null ? null : (text: wifiName(n.ssid!), warn: false);
      if (r.phoneOnWifi == false) return (text: '手机没连 WiFi', warn: true);
      return (text: r.phoneSsid != null && r.phoneSsid == n.ssid ? '手机连不到它' : '和手机不一样', warn: true);
  }
}

String signalText(num v) => v >= 60 ? '强' : (v >= 35 ? '一般' : '弱');

/// 电脑版的几个网址，每个带「复制」。读不到主机名时只有 IP 那一个，IP 也不知道就是空的
List<(String, String)> desktopUrls(Robot r) {
  final n = studioNetKnown(r);
  String? local, host, ip;
  final urls = n?['urls'];
  if (urls is List) {
    for (final u in urls) {
      if (u is! Map) continue;
      final url = _text(u['url']);
      if (url == null) continue;
      switch (u['kind']) {
        case 'local':
          local ??= url;
        case 'host':
          host ??= url;
        case 'ip':
          ip ??= url;
      }
    }
  }
  local ??= _text(n?['url_local']);
  host ??= _text(n?['url_host']);
  final name = _text(n?['hostname']);
  if (name != null) {
    local ??= 'http://$name.local:8000/';
    host ??= 'http://$name:8000/';
  }
  // 它自己列了地址就照它的；列表里没有 IP 那一行（或 Studio 没连着）才用别处知道的那个 IP
  if (ip == null) {
    final v = _text(n?['ip_now']) ?? _text(n?['ip4']) ?? r.ip;
    if (v != null) ip = 'http://${v.split('/').first}:8000/';
  }
  return [
    if (ip != null) (ip, '手机、电脑都能打开'),
    if (local != null) (local, '苹果手机、苹果电脑'),
    if (host != null) (host, 'Windows 电脑'),
  ];
}

class NetAddresses extends StatelessWidget {
  const NetAddresses({super.key});

  /// 显示时不带 http:// 和结尾的斜杠；https 的留着，免得抄错
  static String _show(String url) {
    var s = url.startsWith('http://') ? url.substring(7) : url;
    while (s.endsWith('/')) {
      s = s.substring(0, s.length - 1);
    }
    return s;
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return QGroup([
      for (final (url, who) in desktopUrls(r))
        QRow(
          title: _show(url),
          sub: who,
          trailing: QButton.soft(
            '复制',
            height: 40,
            expand: false,
            onTap: () async {
              await Clipboard.setData(ClipboardData(text: url));
              r.toast('复制好了');
            },
          ),
        ),
    ]);
  }
}

/// 存过的 WiFi：只看。打开这一块才让它扫（扫的时候它的 WiFi 会忙一下）
class NetSavedWifi extends StatefulWidget {
  const NetSavedWifi({super.key});
  @override
  State<NetSavedWifi> createState() => _NetSavedWifiState();
}

class _NetSavedWifiState extends State<NetSavedWifi> {
  /// (名字, 信号)；还没读到是 null
  List<(String, num?)>? _nets;
  bool _busy = false, _cached = false;
  String? _err;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _read());
  }

  Future<void> _read() async {
    if (!mounted || _busy) return;
    final r = RobotScope.read(context);
    setState(() {
      _busy = true;
      _err = null;
    });
    try {
      final out = <(String, num?)>[];
      final seen = <String>{};
      var cached = false;
      // Studio 知道配网状态就走 Studio；不然有蓝牙走蓝牙
      if (r.studioReady && (studioNetKnown(r) != null || !r.bleConnected)) {
        final d = await r.studioCmd('net.op', {
          'op': 'scan',
        }, const Duration(seconds: 25));
        final list = d is Map ? d['networks'] : null;
        cached = d is Map && d['cached'] == true;
        for (final n in list is List ? list : const []) {
          if (n is! Map || n['saved'] != true) continue;
          final ssid = _text(n['ssid']);
          if (ssid == null || !seen.add(ssid)) continue;
          out.add((ssid, numOf(n['signal'])));
        }
      } else {
        for (final n in await r.wifiScan()) {
          if (!n.saved || !seen.add(n.ssid)) continue;
          out.add((n.ssid, n.signal));
        }
      }
      if (!mounted) return;
      setState(() {
        _nets = out;
        _cached = cached;
      });
    } catch (e) {
      if (mounted) setState(() => _err = describe(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final now = netNow(r)?.ssid;
    // 正在用的排最前
    final nets = [...?_nets]..sort((a, b) => (b.$1 == now ? 1 : 0) - (a.$1 == now ? 1 : 0));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final (ssid, signal) in nets)
          QRow(
            title: wifiName(ssid),
            trailing: ssid == now ? const Text('正在用', style: tSmall) : null,
            sub: ssid == now || signal == null ? null : '信号${signalText(signal)}',
            onTap: ssid == now ? null : () => push(context, PairWifi(onboarding: false, preselect: ssid)),
          ),
        if (_err != null) noteCard(_err!, warn: true),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 14),
          child: _busy
              ? const Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.4)))
              : Row(
                  children: [
                    Expanded(
                      child: Text(switch (_nets) {
                        null => '',
                        [] => '附近没有它存过的 WiFi',
                        _ => _cached ? '这是它开热点以前找到的' : '只列得出附近有的',
                      }, style: tSmall),
                    ),
                    LinkText('再找一次', onTap: _read),
                  ],
                ),
        ),
      ],
    );
  }
}
