import 'package:app_settings/app_settings.dart';
import 'package:material_ui/material_ui.dart';

import 'ducks.dart';
import 'me_hw2_net.dart';
import 'me_pages.dart';
import 'pair.dart';
import 'pair_hotspot.dart';
import 'pair_ways.dart';
import 'theme.dart';
import 'widgets.dart';

/// 设备页 › WiFi：它连的哪个、手机连的哪个，两边不通时怎么办，给它换一个
class NetPage extends StatefulWidget {
  const NetPage({super.key});
  @override
  State<NetPage> createState() => _NetPageState();
}

class _NetPageState extends State<NetPage> {
  @override
  void initState() {
    super.initState();
    // 一打开就再测一次：它的网络、手机的网络、手机连不连得到它
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final r = RobotScope.read(context);
      r.refreshNet();
      r.checkReach();
    });
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final net = netNow(r);
    // 只连了蓝牙不用提醒：下面那张卡就在说 WiFi
    final blk = r.studio.status == 'login' && net == null
        ? fixBar('要先登录', '去登录', () => signIn(context))
        : (r.anyLink ? null : studioBlocker(context));
    void change({String? to}) => push(context, PairWifi(onboarding: false, preselect: to));
    return SubPage(
      title: 'WiFi',
      children: [
        ?blk,
        const SizedBox(height: 10),
        const _TwoSides(),
        const SizedBox(height: 10),
        if (net?.kind == NetKind.hotspot)
          QButton.dark('连家里的 WiFi', onTap: () => push(context, const PairHotspotWifi()))
        else if (r.netMismatch) ...[
          QButton.dark('去手机 WiFi 设置', onTap: () => AppSettings.openAppSettings(type: AppSettingsType.wifi)),
          const SizedBox(height: 8),
          QButton.light('让它换 WiFi', onTap: () => change(to: r.phoneSsid)),
        ] else if (net?.kind == NetKind.none)
          QButton.dark('连 WiFi', onTap: change)
        else if (r.anyLink)
          QButton.soft('让它换 WiFi', onTap: change),
        const SizedBox(height: 18),
        const _More(),
        // 都好好的时候不提「连不上」
        if (!r.anyLink || r.netMismatch || net != null && net.kind != NetKind.wifi) ...[
          const SizedBox(height: 8),
          Center(child: LinkText('连不上？换个办法 ›', onTap: () => push(context, const PairWaysPage()))),
        ],
      ],
    );
  }
}

/// 它连的、手机连的，各写一个名字。两边不通时整张变橙，下面说一句怎么办
class _TwoSides extends StatelessWidget {
  const _TwoSides();

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final net = netNow(r), kind = net?.kind;
    final last = r.current?.ssid;
    final its = switch (kind) {
      NetKind.wifi => net!.ssid ?? '连着，名字读不到',
      NetKind.hotspot || NetKind.none => '没连上',
      NetKind.joining => '正在连…',
      NetKind.broken => '没找到无线网卡',
      null => r.bleConnected ? '正在读…' : (r.anyLink || last == null ? null : '上次是「$last」'),
    };
    final phone = kind == NetKind.hotspot
        ? '它的热点'
        : switch (r.phoneOnWifi) {
            true => r.phoneSsid,
            false => r.phoneOnMobile ? '在用移动数据' : '没连上',
            null => null,
          };
    final same = r.phoneSsid != null && r.phoneSsid == net?.ssid;
    final say = switch (kind) {
      NetKind.hotspot => '连上家里的 WiFi，手机就不用来回切',
      NetKind.none => '连上 WiFi，才能看画面、推摇杆、卸力',
      NetKind.broken => '关机再开试试',
      NetKind.wifi when r.netMismatch && same => '名字一样，手机却连不到它。别用访客 WiFi，再把路由器的「设备隔离」关掉。',
      NetKind.wifi when r.netMismatch => '连同一个 WiFi，才能看画面、推摇杆、卸力',
      _ => null,
    };
    // 路由器的 2.4G 和 5G 常常名字不一样，连得上就没事
    final fine = say == null && r.anyLink && !same && r.phoneSsid != null && net?.ssid != null;
    Widget line(Widget icon, String label, Widget value) => Row(
      children: [
        SizedBox(width: 38, child: icon),
        const SizedBox(width: 14),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(label, style: tSmall), value]),
        ),
      ],
    );
    return QCard(
      color: say != null ? Q.warnSoft : null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (its != null) ...[
            line(const DuckAvatar(size: 38), '它连的 WiFi', Text(wifiName(its), style: tItem)),
            const SizedBox(height: 14),
          ],
          line(
            const Icon(Icons.smartphone, size: 26),
            '手机连的 WiFi',
            phone != null
                ? Text(wifiName(phone), style: tItem)
                // 安卓给了「位置信息」权限才让看 WiFi 名
                : GestureDetector(
                    behavior: HitTestBehavior.opaque,
                    onTap: r.askPhoneSsid,
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(0, 2, 24, 8),
                      child: Text('点这里显示', style: tItem.copyWith(color: Q.accentInk)),
                    ),
                  ),
          ),
          if (say != null)
            Padding(
              padding: const EdgeInsets.only(top: 14),
              child: Text(say, style: const TextStyle(color: Q.warnInk, height: 1.45, fontWeight: FontWeight.w600)),
            )
          else if (fine)
            const Padding(padding: EdgeInsets.only(top: 12), child: Text('名字不一样，但是连得上，不用管', style: tSmall)),
        ],
      ),
    );
  }
}

/// 平时不用看的，点开才有：存过的 WiFi、信号和地址
class _More extends StatelessWidget {
  const _More();
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final signal = netNow(r)?.signal;
    final host = studioNetKnown(r)?['hostname']?.toString() ?? '';
    return QGroup([
      if (r.anyLink) const ExpansionTile(title: Text('存过的 WiFi', style: tItem), shape: Border(), children: [NetSavedWifi()]),
      ExpansionTile(
        title: const Text('详细信息', style: tItem),
        shape: const Border(),
        children: [
          if (signal != null) kv('信号', '$signal（${signalText(signal)}）'),
          if (r.current case final k?)
            if (r.ipLine(k) case final v?) kv('IP', v),
          if (host.isNotEmpty) kv('主机名', host),
          kv('蓝牙', r.bleConnected ? '已连上' : '没连上'),
          kv('画面和摇杆', r.controlOpen ? '已连上' : (r.media.state == 'connecting' ? '正在连…' : '没连上')),
          const SizedBox(height: 8),
        ],
      ),
    ]);
  }
}
