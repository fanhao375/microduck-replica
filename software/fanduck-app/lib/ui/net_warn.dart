import 'package:app_settings/app_settings.dart';
import 'package:material_ui/material_ui.dart';

import 'me_pages.dart';
import 'hello.dart';
import 'pair.dart';
import 'theme.dart';
import 'widgets.dart';

/// 蓝牙连着、它也连着 WiFi，但手机连不到它：说怎么办，给三个键
class NetWarnCard extends StatelessWidget {
  /// true：点过「先不管」也显示，也没有「先不管」（连 WiFi 那一页用）
  final bool force;
  const NetWarnCard({super.key, this.force = false});

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    if (!force && (!r.netMismatch || r.mismatchDismissed)) return const SizedBox.shrink();
    final its = r.robotSsid, phone = r.phoneSsid;
    final say = its != null && its == phone
        ? '别用访客 WiFi，换主 WiFi 再试'
        : '${its == null ? '手机和它要连同一个 WiFi' : '手机也连「${wifiName(its)}」'}，\n才能看画面、推摇杆、卸力'
              '${its != null && phone == null && r.phoneOnWifi == true ? '。\n已经连着它，就别用访客 WiFi' : ''}';
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Q.warnSoft,
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('手机连不到它', style: tItem.copyWith(color: Q.warnInk)),
          const SizedBox(height: 4),
          Text(
            say,
            style: const TextStyle(
              color: Q.warnInk,
              fontSize: 14,
              height: 1.45,
            ),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _btn('去手机 WiFi 设置', true, () => AppSettings.openAppSettings(type: AppSettingsType.wifi)),
              _btn('让它换 WiFi', false, () => push(context, PairWifi(onboarding: false, preselect: phone))),
              if (!force) _btn('先不管', false, r.dismissMismatch),
            ],
          ),
        ],
      ),
    );
  }

  Widget _btn(String t, bool dark, VoidCallback f) => Material(
    color: dark ? Q.solid : Q.card,
    borderRadius: BorderRadius.circular(18),
    child: InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: f,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
        child: Text(
          t,
          style: TextStyle(
            color: dark ? Colors.white : Q.ink,
            fontWeight: FontWeight.w700,
            fontSize: 13.5,
          ),
        ),
      ),
    ),
  );
}

/// 打开 App：正在找上次那只，最多 6 秒，然后去首页（没找到也去）或者连 WiFi
class LaunchPage extends StatefulWidget {
  const LaunchPage({super.key});
  @override
  State<LaunchPage> createState() => _LaunchPageState();
}

class _LaunchPageState extends State<LaunchPage> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _go());
  }

  Future<void> _go() async {
    final r = RobotScope.read(context);
    // 至少停 1 秒，免得一闪而过
    final results = await Future.wait([
      r.launch(),
      Future<String>.delayed(const Duration(milliseconds: 1000), () => ''),
    ]);
    final where = results.first;
    if (!mounted) return;
    final nav = Navigator.of(context);
    if (where == 'pair') {
      nav.pushReplacement(MaterialPageRoute<void>(builder: (_) => ExitTwice(say: r.toast, child: const PairBle())));
      return;
    }
    goHome(context);
    if (where == 'wifi') nav.push(MaterialPageRoute<void>(builder: (_) => const PairWifi(onboarding: false)));
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(gradient: Q.pageGradient),
        child: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(28),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  // 横着拿手机打开：图小一点，下面的字才放得下
                  RobotPic(size: MediaQuery.sizeOf(context).height < 480 ? 100 : 170),
                  const SizedBox(height: 26),
                  Text('正在找 ${r.duckName}…', style: tH2, textAlign: TextAlign.center),
                  const SizedBox(height: 22),
                  const SizedBox(
                    width: 26,
                    height: 26,
                    child: CircularProgressIndicator(strokeWidth: 2.6),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
