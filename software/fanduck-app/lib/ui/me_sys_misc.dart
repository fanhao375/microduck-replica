import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../robot/robot.dart';
import 'theme.dart';
import 'widgets.dart';

/// 几个页面共用的小东西：说明卡片、右侧的值、「详细信息」、两个字的小键、打开电脑版。

/// 列表行右侧的值 + ›（原型「设置」那一组，值写在右边）。
Widget rowValue(String? value, {bool chevron = true, Color? color}) => Row(
  mainAxisSize: MainAxisSize.min,
  children: [
    if (value != null && value.isNotEmpty)
      ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 132),
        child: Text(
          value,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(fontSize: 13, color: color ?? Q.ink2),
        ),
      ),
    if (chevron) const Icon(Icons.chevron_right, color: Q.ink3),
  ],
);

/// 给懂行的人看的（参数、版本、地址）：平时收成一行，点开才看。一条都没有就不出现
class MoreInfo extends StatefulWidget {
  final List<Widget> children;
  const MoreInfo(this.children, {super.key});
  @override
  State<MoreInfo> createState() => _MoreInfoState();
}

class _MoreInfoState extends State<MoreInfo> with AutomaticKeepAliveClientMixin {
  bool _open = false;

  // 展开以后滑走再滑回来，还是展开的
  @override
  bool get wantKeepAlive => _open;

  void _toggle() {
    setState(() => _open = !_open);
    updateKeepAlive();
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    if (widget.children.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: QGroup([
        QRow(title: '详细信息', trailing: foldIcon(_open), onTap: _toggle),
        if (_open) ...widget.children,
      ]),
    );
  }
}

/// 放在 [MoreInfo] 里的一段原话（它自己报的，给懂行的人看）
Widget saidRow(String t) => Container(
  width: double.infinity,
  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
  child: Text(t, style: tSmall),
);

/// 点一下展开、再点收起的那一行，右边的箭头
Widget foldIcon(bool open) => Icon(open ? Icons.expand_less : Icons.expand_more, color: Q.ink3);

/// 只有两个字的小键（刷新、复制、收起）：样子同 LinkText，旁边多占一块，才好点。
/// 平时放在一行的最右边，往左占；[left] 是贴着左边的，往右占
Widget tinyLink(String text, VoidCallback onTap, {bool left = false}) => GestureDetector(
  behavior: HitTestBehavior.opaque,
  onTap: onTap,
  child: Padding(
    padding: EdgeInsets.fromLTRB(left ? 0 : 24, 8, left ? 24 : 4, 8),
    child: Text(
      text,
      style: const TextStyle(color: Q.accentInk, fontWeight: FontWeight.w700, fontSize: 14),
    ),
  ),
);

/// 给一句话补上句号（已经以标点结尾的不补）。
String withStop(String s) =>
    s.isEmpty || '。！？…：.!?'.contains(s[s.length - 1]) ? s : '$s。';

/// 电脑版（它自己的网页，Studio）的地址；还不知道 IP 时是 null。
String? studioUrl(Robot r) => r.ip == null ? null : 'http://${r.ip}:8000';

/// 「打开电脑版」现在点不了的原因；能点时是 null。
String? openDesktopBlockedWhy(Robot r) =>
    r.ip == null ? '先连上它，才能打开电脑版' : null;

/// 用手机浏览器打开电脑版。打不开（没有浏览器等）就把地址复制好并照实说。
/// 只是打开网页，不给它发任何指令。
Future<void> openDesktopStudio(BuildContext context) async {
  final r = RobotScope.read(context);
  final url = studioUrl(r);
  if (url == null) {
    r.toast(openDesktopBlockedWhy(r) ?? '', bad: true);
    return;
  }
  await openUrl(r, url);
}

/// 用手机浏览器打开一个网址；打不开就把网址复制好，照实说
Future<void> openUrl(Robot r, String url) async {
  var ok = false;
  try {
    ok = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
  } catch (_) {}
  if (ok) return;
  await Clipboard.setData(ClipboardData(text: url));
  r.toast('没打开浏览器，网址已经复制好了', bad: true);
}

/// 它设了登录密码没有：true / false / null（读不到）。
/// 登录后看 state.auth.has_password；没登录时看 /api/session 回的 has_password。
bool? webPasswordSet(Robot r) {
  final a = r.studioState?['auth'];
  if (a is Map && a['has_password'] is bool) return a['has_password'] as bool;
  if (r.studio.status == 'login') return r.studio.hasPassword;
  return null;
}
