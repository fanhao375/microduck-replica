// 关于：App 和它的软件版本，别的收在「详细信息」。给开发看的指令记录页也在这个文件里。
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import '../robot/updates.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

class AboutPage extends StatefulWidget {
  const AboutPage({super.key});
  @override
  State<AboutPage> createState() => _AboutPageState();
}

class _AboutPageState extends State<AboutPage> {
  /// 它的软件版本：和「软件更新」页写的是同一个数。读不到（没登录、软件太旧）才拿主程序的版本顶上
  String? _installed;
  int? _readFor;
  bool _reading = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final r = robotOf(context);
    if (!r.studioReady || _readFor == r.duckNo) return;
    _readFor = r.duckNo;
    _installed = null;
    _read(r);
  }

  Future<void> _read(Robot r) async {
    final no = r.duckNo;
    _reading = true;
    String? v;
    try {
      v = UpdateView(await r.studioApi('/api/updates')).installed;
    } catch (_) {}
    if (!mounted || no != r.duckNo) return;
    setState(() {
      _installed = v;
      _reading = false;
    });
  }

  static String? _mediaText(String s) => switch (s) {
    'live' => '已连上',
    'off' => '没打开',
    'noip' => '还不知道它的 IP',
    'connecting' => '正在连…',
    'lost' => '断开了，正在重连',
    'noproducer' => '摄像头还没准备好',
    'noservice' => '它没开视频服务',
    _ => null,
  };

  static String? _studioText(String s) => switch (s) {
    'ready' => '已连上',
    'login' => '要先登录',
    'connecting' => '正在连…',
    'unreachable' => '没回应',
    'off' => '没连上',
    _ => null,
  };

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final build = r.softwareBuild;
    final version = _reading ? null : _installed ?? build;
    final api = r.apiVersion == null
        ? null
        : '${r.apiVersion}${switch (r.apiFrom) {
            'gatt' => '（蓝牙特征读到的）',
            'hello' => '（打招呼时它报的）',
            _ => '',
          }}';
    // 读不到的不列
    final more = <(String, String?)>[
      if (build != version) ('主程序版本', build),
      ('固件接口版本', api),
      ('蓝牙程序版本', r.daemonVersion ?? (r.helloError == null ? null : '没读到（${r.helloError}）')),
      ('源码版本', r.revision),
      ('它有的技能', r.robotSkills?.map((id) => skillNames[id] ?? id).join('、')),
      ('蓝牙', r.bleConnected ? '已连上' : '没连上'),
      ('画面', _mediaText(r.media.state)),
      ('遥控', r.controlOpen ? '已连上' : '没连上'),
      ('电脑版', _studioText(r.studio.status)),
      ('IP', r.ip),
    ];
    return SubPage(
      title: '关于',
      who: false,
      children: [
        const SizedBox(height: 10),
        QGroup([
          kv('App 版本', r.appVersion),
          if (version != null) kv('它的软件版本', version),
        ]),
        MoreInfo([
          for (final (k, v) in more)
            if (v != null && v.isNotEmpty) kv(k, v),
        ]),
      ],
    );
  }
}

/// 最近 50 条指令：时间、指令、参数（不含密码）、走哪条路、结果、耗时。可以复制发给开发。
class CmdLogPage extends StatelessWidget {
  const CmdLogPage({super.key});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    // 复制时放在最前面，页面上收在「详细信息」里
    final head = 'App ${r.appVersion} · 固件接口 ${r.apiVersion ?? '—'}${r.apiFrom == 'gatt' ? '(特征)' : ''} · 蓝牙程序 ${r.daemonVersion ?? '—'} · '
        '蓝牙${r.bleConnected ? '连着' : '没连'} · WiFi 通道${r.controlOpen ? '通' : '不通'} · Studio ${r.studio.status} · IP ${r.ip ?? '—'}'
        '${r.bleRefused.isEmpty ? '' : ' · 蓝牙不收：${r.bleRefused.join('、')}'}';
    return SubPage(title: '指令记录', who: false, lead: '最近 50 条，给开发看的', children: [
      Row(children: [
        Expanded(
          child: QButton('复制全部', height: 44, onTap: () async {
            final text = [head, ...r.cmdLog.map((e) => e.line)].join('\n');
            await Clipboard.setData(ClipboardData(text: text));
            r.toast('复制好了');
          }),
        ),
      ]),
      MoreInfo([
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          child: Text(head, style: tSmall),
        ),
      ]),
      const SizedBox(height: 10),
      if (r.cmdLog.isEmpty) noteCard('还没发过指令'),
      for (final e in r.cmdLog)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: QCard(
            padding: const EdgeInsets.all(12),
            color: e.result.startsWith('失败') ? Q.warnSoft : null,
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('${e.t.toIso8601String().substring(11, 19)}  ${e.who}  ${e.method}', style: tItem.copyWith(fontSize: 14.5)),
              if (e.params.isNotEmpty) Text(e.params, style: tSmall),
              Text('走：${e.via} · ${e.ms} ms', style: tSmall),
              Text(e.result, style: tSmall.copyWith(color: e.result.startsWith('失败') ? Q.warnInk : Q.ink)),
            ]),
          ),
        ),
    ]);
  }
}
