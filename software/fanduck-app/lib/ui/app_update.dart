// App 更新：现在的版本、有没有新版、下载、安装。鸭子的「软件更新」在 me_update.dart
import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../robot/app_update.dart';
import '../robot/robot.dart';
import 'theme.dart';
import 'widgets.dart';

class AppUpdatePage extends StatefulWidget {
  const AppUpdatePage({super.key});
  @override
  State<AppUpdatePage> createState() => _AppUpdatePageState();
}

class _AppUpdatePageState extends State<AppUpdatePage> {
  late final Robot _r = RobotScope.read(context);
  late final AppUpdate _u = AppUpdate.of(_r);

  @override
  void initState() {
    super.initState();
    _u.watching = _watching;
    scheduleMicrotask(() {
      if (mounted) _u.check();
    });
  }

  bool _watching() =>
      mounted &&
      (ModalRoute.of(context)?.isCurrent ?? false) &&
      WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed;

  @override
  void dispose() {
    if (_u.watching == _watching) _u.watching = null;
    super.dispose();
  }

  /// 发布说明一行一条，去掉 Markdown 记号
  static List<String> _news(AppRelease o) => [
    for (final raw in o.notes.split('\n'))
      if (raw.replaceAll(RegExp(r'^\s*#+\s*|\*\*|`'), '').trim() case final l when l.isNotEmpty && l != o.version)
        l.replaceFirst(RegExp(r'^[-*]\s+'), '· '),
  ];

  Future<void> _browser() async {
    var ok = false;
    try {
      ok = await launchUrl(Uri.parse(appReleasesPage), mode: LaunchMode.externalApplication);
    } catch (_) {}
    if (!ok) _r.toast('打不开浏览器', bad: true);
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _u,
    builder: (context, _) {
      final r = robotOf(context), u = _u, o = u.offer;
      final now = r.appVersion.split('（').first;
      final news = o == null ? const <String>[] : _news(o);
      final title = o != null
          ? '有新版 ${o.version}'
          : u.checking
          ? '正在检查…'
          : u.known && u.error == null
          ? '已经是最新的'
          : 'App $now';
      return SubPage(
        title: 'App 更新',
        who: false,
        children: [
          if (u.error != null) noteCard(u.error!, warn: true),
          const SizedBox(height: 10),
          QCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: tItem.copyWith(fontSize: 18, height: 1.4)),
                if (!title.contains(now)) Text('现在的版本 $now', style: tBody),
                if (news.isNotEmpty) ...[
                  const SizedBox(height: 14),
                  const Text('改了什么', style: tSection),
                  for (final l in news)
                    Padding(
                      padding: const EdgeInsets.only(top: 4),
                      child: Text(l, style: tBody),
                    ),
                ],
                if (o != null) ...[
                  // 装的时候 App 会被关掉，它在走就没人管了
                  if (r.driving == true)
                    Padding(
                      padding: const EdgeInsets.only(top: 14),
                      child: Text('安装时 App 会关掉，先让鸭子停下', style: tBody.copyWith(color: Q.warnInk)),
                    ),
                  const SizedBox(height: 16),
                  if (u.downloading) ...[
                    Text('正在下载 ${(u.progress * 100).floor()}%', style: tBody),
                    const SizedBox(height: 10),
                    LinearProgressIndicator(
                      value: u.progress == 0 ? null : u.progress,
                      minHeight: 6,
                      borderRadius: BorderRadius.circular(3),
                      color: Q.orange,
                      backgroundColor: Q.field,
                    ),
                    const SizedBox(height: 14),
                    QButton.soft('取消', height: 46, onTap: u.stop),
                  ] else
                    QButton(u.ready ? '安装' : '更新（${(o.size / 1e6).round()} MB）', height: 48, busy: u.opening, onTap: u.busy ? null : u.update),
                ],
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 4),
            child: Row(
              children: [
                LinkText('用浏览器下载', onTap: _browser),
                const Spacer(),
                if (!u.busy) LinkText('检查更新', onTap: u.check),
              ],
            ),
          ),
        ],
      );
    },
  );
}
