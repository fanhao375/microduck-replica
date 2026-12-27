import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'ducks.dart';
import 'me_hw2_net.dart';
import 'me_pages.dart';
import 'me_sys_access.dart';
import 'me_sys_misc.dart';
import 'pair.dart';
import 'theme.dart';
import 'widgets.dart';

/// 设备页 › 设置：设一次就不常动的几样，都是现在这一只的
class DuckSettingsPage extends StatefulWidget {
  const DuckSettingsPage({super.key});
  @override
  State<DuckSettingsPage> createState() => _DuckSettingsPageState();
}

class _DuckSettingsPageState extends State<DuckSettingsPage> {
  /// 给哪一只读过远程连接（[Robot.duckNo]）；读不到就不写
  int? _readFor;
  bool _sshOn = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final r = robotOf(context);
    if (!r.studioReady || _readFor == r.duckNo) return;
    _readFor = r.duckNo;
    _sshOn = false;
    _readSsh(r);
  }

  Future<void> _readSsh(Robot r) async {
    final no = r.duckNo;
    try {
      if (!await r.studio.has('/api/ssh')) return;
      final b = await r.studioApi('/api/ssh', json: {'action': 'status'});
      final v = b is Map ? b['ssh'] : null;
      if (!mounted || no != r.duckNo) return;
      setState(() => _sshOn = v is Map && v['password_login'] == true && v['ssh_active'] != false);
    } catch (_) {}
  }

  Future<void> _openSsh(Robot r) async {
    if (!await signIn(context) || !mounted) return;
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const MeSysAccessPage()));
    if (mounted && r.studioReady) _readSsh(r); // 可能刚打开、刚关掉
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return SubPage(
      title: '设置',
      children: [
        QGroup([
          QRow(
            title: '登录密码',
            trailing: webPasswordSet(r) == false ? rowValue('没设', color: Q.orange) : null,
            onTap: () => pushSignedIn(context, const PasswordPage()),
          ),
          QRow(title: '走路和站立模型', onTap: () => pushSignedIn(context, const ModelsPage())),
          QRow(title: '远程连接（SSH）', trailing: _sshOn ? rowValue('开着') : null, onTap: () => _openSsh(r)),
          QRow(title: '电脑版', onTap: () => push(context, const DesktopPage())),
        ]),
      ],
    );
  }
}

/// 设置 › 电脑版：几个网址各带「复制」，也可以直接用手机打开
class DesktopPage extends StatelessWidget {
  const DesktopPage({super.key});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final has = desktopUrls(r).isNotEmpty;
    return SubPage(
      title: '电脑版',
      lead: has ? '电脑和它连同一个 WiFi，打开下面的网址' : null,
      children: [
        if (has) ...[
          const NetAddresses(),
          const SizedBox(height: 14),
          QButton.dark('用手机打开', onTap: r.ip == null ? null : () => openDesktopStudio(context)),
        ] else if (r.bleConnected)
          fixBar('它还没连 WiFi', '去连', () => push(context, const PairWifi(onboarding: false)))
        else
          fixBar(r.connectError ?? '先连上它', '连接', () => connectDuck(context)),
      ],
    );
  }
}
