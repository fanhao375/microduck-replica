import 'package:material_ui/material_ui.dart';

import 'ducks.dart';
import 'me_pages.dart';
import 'pair.dart';
import 'pair_hotspot.dart';
import 'widgets.dart';

/// 连不上时的另外两条路：先连它的热点，或者输入 IP。
/// 「加一只」「连 WiFi」和没连上时的设备页都进这里
class PairWaysPage extends StatefulWidget {
  final bool onboarding;
  const PairWaysPage({super.key, this.onboarding = false});
  @override
  State<PairWaysPage> createState() => _PairWaysPageState();
}

class _PairWaysPageState extends State<PairWaysPage> {
  /// 正在按输入的 IP 连
  bool _busy = false;

  Future<void> _byIp() async {
    final ok = await askIpAndConnect(context, onStart: () => setState(() => _busy = true));
    if (!mounted) return;
    setState(() => _busy = false);
    if (!ok) return;
    await askWhichDuck(context);
    if (!mounted) return;
    final r = RobotScope.read(context);
    r.toast('连上了 ${r.duckName}');
    goHome(context);
  }

  @override
  Widget build(BuildContext context) => SubPage(
    title: '换个办法',
    who: false,
    children: [
      QGroup([
        QRow(
          title: '先连它的热点',
          sub: '选「Microduck」开头的 WiFi，密码一般是 microduck',
          onTap: _busy ? null : () => push(context, PairHotspot(onboarding: widget.onboarding)),
        ),
        QRow(
          title: '输入 IP 连接',
          sub: _busy ? '正在连…' : '它已经连着 WiFi 时用',
          trailing: _busy
              ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2.4))
              : null,
          onTap: _busy ? null : _byIp,
        ),
      ]),
    ],
  );
}
