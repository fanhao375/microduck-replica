import 'package:app_settings/app_settings.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/app_update.dart';
import '../robot/robot.dart';
import 'app_update.dart';
import 'ducks.dart';
import 'feedback.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'pair.dart';
import 'theme.dart';
import 'widgets.dart';

/// 底栏第五页「我的」：我有哪几只鸭子。连着的那只一张大卡片，点开是它的设备页；其他的一只一行。
/// 右上角「编辑」：忘记一只、全部忘记
class MePage extends StatefulWidget {
  const MePage({super.key});
  @override
  State<MePage> createState() => _MePageState();
}

class _MePageState extends State<MePage> {
  bool _edit = false;

  /// 只按 IP 连过的没有后 4 位，问的时候带上地址，免得忘错一只
  static String _name(KnownRobot k) {
    final ip = k.tail == null ? k.addr : null;
    return ip == null ? k.label : '${k.label}（$ip）';
  }

  /// 忘记连着的那只会断开，断开以后它不会自己停
  static String _then(String next, bool on) => on ? '会断开，它在走就先让它停下。$next。' : next;

  Future<void> _forget(KnownRobot k) async {
    final r = RobotScope.read(context);
    final on = r.current?.id == k.id && r.anyLink;
    if (!await confirmSheet(
      context,
      title: '忘记 ${_name(k)}？',
      body: _then(k.ipOnly ? '下次要重新输 IP' : '下次要重新配对', on),
      ok: '忘记',
      danger: true,
    )) {
      return;
    }
    final gone = await r.forget(k.id);
    if (!mounted) return;
    if (gone == false) await bondLeft(context, k);
    if (mounted) _after(r);
  }

  Future<void> _forgetAll() async {
    final r = RobotScope.read(context);
    if (!await confirmSheet(
      context,
      title: '忘记全部 ${r.known.length} 只？',
      body: _then('下次都要重新配对，再输一遍 PIN 和登录密码', r.anyLink),
      ok: '全部忘记',
      danger: true,
    )) {
      return;
    }
    await r.forgetAll();
    if (mounted) _after(r);
  }

  /// 一只都不剩了：回首页，从加一只开始
  void _after(Robot r) {
    if (r.known.isEmpty) goHome(context);
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final k = r.current;
    return Container(
      decoration: const BoxDecoration(gradient: Q.pageGradient),
      child: SafeArea(
        bottom: false,
        child: ListView(
          // 底栏浮在内容上面，它的高度在 bottom padding 里
          padding: EdgeInsets.fromLTRB(16, 8, 16, MediaQuery.paddingOf(context).bottom + 20),
          children: [
            ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 44),
              child: Row(
                children: [
                  const Expanded(child: Text('我的鸭子', style: tTitle)),
                  if (k != null)
                    QButton.light(_edit ? '完成' : '编辑', height: 44, expand: false, onTap: () => setState(() => _edit = !_edit)),
                ],
              ),
            ),
            const SizedBox(height: 14),
            if (k == null) ...[
              const SizedBox(height: 30),
              const Center(child: Opacity(opacity: 0.45, child: RobotPic())),
              const SizedBox(height: 16),
              const Text('还没有鸭子', style: tH2, textAlign: TextAlign.center),
              const SizedBox(height: 20),
              QButton('加一只', onTap: () => openAddDuck(context)),
              const SizedBox(height: 30),
            ] else ...[
              _Now(k, end: _edit ? _forgetKey(k) : null),
              const SizedBox(height: 12),
              if (!_edit || r.others.isNotEmpty)
                QGroup([
                  for (final o in r.others)
                    _Line(
                      o,
                      _edit
                          ? _forgetKey(o)
                          : QButton.soft('连接', height: 40, expand: false, onTap: () => switchDuck(context, o)),
                    ),
                  if (!_edit) _Line(null, _go, onTap: () => openAddDuck(context)),
                ]),
              const SizedBox(height: 12),
            ],
            if (_edit && k != null) ...[
              if (r.known.length > 1) QButton('全部忘记', bg: Q.card, fg: Q.danger, height: 48, onTap: _forgetAll),
            ] else
              QGroup([
                QRow(title: '反馈问题', onTap: () => push(context, const FeedbackPage())),
                ListenableBuilder(
                  listenable: AppUpdate.of(r),
                  builder: (context, _) {
                    final o = AppUpdate.of(r).offer;
                    return QRow(
                      title: 'App 更新',
                      trailing: rowValue(o == null ? r.appVersion.split('（').first : '有新版 ${o.version}', color: o == null ? null : Q.accentInk),
                      onTap: () => push(context, const AppUpdatePage()),
                    );
                  },
                ),
                QRow(title: '关于', onTap: () => push(context, const AboutPage())),
              ]),
          ],
        ),
      ),
    );
  }

  Widget _forgetKey(KnownRobot k) =>
      QButton('忘记', bg: Q.field, fg: Q.danger, height: 40, expand: false, onTap: () => _forget(k));
}

/// 手机系统里和它的配对没删掉：不取消，下次会一直停在「正在连…」
Future<void> bondLeft(BuildContext context, KnownRobot k) async {
  final go = await confirmSheet(
    context,
    title: '还差一步：取消 ${k.label} 的配对',
    // 它的蓝牙名是「duck 加现在的 IP」，会变；地址不会
    body: '在手机的蓝牙设置里点开「duck」开头的，地址是 ${k.id} 的才是它，点「取消配对」。\n不取消，下次会连不上。',
    ok: '去蓝牙设置',
    cancel: '知道了',
  );
  if (go) await AppSettings.openAppSettings(type: AppSettingsType.bluetooth);
}

/// 右边的箭头，和下面「反馈问题」那一组对齐
const _go = Padding(padding: EdgeInsets.only(right: 4), child: Icon(Icons.chevron_right, color: Q.ink3));

/// 现在这只：点整张进它的设备页。没连上时变淡，右边是「连接」；[end]：编辑时右边换成「忘记」
class _Now extends StatelessWidget {
  final KnownRobot k;
  final Widget? end;
  const _Now(this.k, {this.end});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final l = r.link, on = r.anyLink || l == DuckLink.login;
    final pct = on ? r.batteryPct : null;
    final info = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        DuckName(k.tail, size: 21),
        DuckIp(r.ipLine(k), size: 14),
        const SizedBox(height: 5),
        Row(
          children: [
            const LinkDot(),
            const SizedBox(width: 6),
            Flexible(
              child: Text(
                [r.connText, if (pct != null) '${pct.round()}%'].join(' · '),
                style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: Q.inkm),
              ),
            ),
          ],
        ),
        if (on && end == null)
          const Padding(padding: EdgeInsets.only(top: 4), child: Text('电池、WiFi、手柄、更新', style: tSmall))
        else if (!on && k.ssid != null)
          Padding(padding: const EdgeInsets.only(top: 4), child: Text('上次在「${wifiName(k.ssid!)}」', style: tSmall)),
      ],
    );
    return QCard(
      padding: const EdgeInsets.fromLTRB(14, 16, 12, 16),
      onTap: end == null ? () => openDuck(context) : null,
      child: Row(
        children: [
          Opacity(opacity: on ? 1 : 0.45, child: const RobotPic(size: 78)),
          const SizedBox(width: 14),
          Expanded(child: info),
          const SizedBox(width: 8),
          if (end != null)
            end!
          else if (on || l == DuckLink.poweringOff)
            _go
          else
            QButton.dark('连接', height: 42, expand: false, busy: l == DuckLink.connecting, onTap: () => connectDuck(context)),
        ],
      ),
    );
  }
}

/// 其他的一只一行：名字、上次的 IP、上次在哪个 WiFi 看见它。最后一行是「加一只」，字和上面的名字对齐
class _Line extends StatelessWidget {
  final KnownRobot? k;
  final Widget end;
  final VoidCallback? onTap;
  const _Line(this.k, this.end, {this.onTap});
  @override
  Widget build(BuildContext context) {
    final k = this.k, ip = k == null ? null : robotOf(context).ipLine(k);
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 10, 12, 10),
        child: Row(
          children: [
            k == null ? const SizedBox(width: 36, height: 36, child: Icon(Icons.add, size: 24)) : const DuckAvatar(size: 36),
            const SizedBox(width: 12),
            Expanded(
              child: k == null
                  ? const Text('加一只', style: tItem)
                  : Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        DuckName(k.tail, size: 16),
                        DuckIp(ip),
                        if (k.ssid != null) Text('${ip == null ? '上次' : ''}在「${wifiName(k.ssid!)}」', style: tSmall),
                      ],
                    ),
            ),
            const SizedBox(width: 10),
            end,
          ],
        ),
      ),
    );
  }
}
