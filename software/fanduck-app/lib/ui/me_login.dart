import 'package:material_ui/material_ui.dart';

import 'dart:async';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'ducks.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

/// 密码框右边的小眼睛
Widget _eye(bool shown, VoidCallback onTap) => IconButton(
  tooltip: shown ? '隐藏密码' : '显示密码',
  icon: Icon(shown ? Icons.visibility_off_outlined : Icons.visibility_outlined, color: Q.ink2),
  onPressed: onTap,
);

/// 登录现在这一只。登好了 pop(true)：nav.dart 的 signIn 靠它接着往下走
class LoginPage extends StatefulWidget {
  const LoginPage({super.key});
  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _pw = TextEditingController();
  bool _remember = true, _busy = false, _show = false;
  String? _err; // 写在密码框下面，键盘挡不到

  @override
  void dispose() {
    _pw.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    final r = RobotScope.read(context);
    setState(() {
      _busy = true;
      _err = null;
    });
    try {
      await r.studio.login(_pw.text, remember: _remember);
      if (mounted) Navigator.of(context).pop(true); // 键一直转到这一页走掉
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _err = describe(e);
        _busy = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final done = r.studioReady && !_busy, none = !done && r.studio.hasPassword == false;
    final ip = r.current?.tail == null ? r.ip : null; // 没有后 4 位的，靠地址认
    return SubPage(
      title: '登录 ${r.duckName}',
      lead: ip,
      children: done
          ? [
              noteCard('已经登录了'),
              const SizedBox(height: 14),
              QButton.soft('改登录密码', onTap: () => push(context, const PasswordPage())),
            ]
          : r.ip == null
          ? [fixBar('先连上它再登录', '连接', () => connectDuck(context))]
          : none
          ? [
              noteCard('它还没设登录密码。先去电脑版设一个，再回来登录。', warn: true),
              const SizedBox(height: 14),
              QButton.dark('打开电脑版', onTap: () => openDesktopStudio(context)),
            ]
          : [
              const Text('和打开电脑版用的是同一个密码', style: tBody),
              const SizedBox(height: 18),
              TextField(
                controller: _pw,
                autofocus: true,
                obscureText: !_show,
                textInputAction: TextInputAction.done,
                onSubmitted: (_) {
                  if (!_busy) _login();
                },
                onChanged: (_) {
                  if (_err != null) setState(() => _err = null);
                },
                decoration: InputDecoration(
                  labelText: '登录密码',
                  errorText: _err,
                  errorMaxLines: 4,
                  suffixIcon: _eye(_show, () => setState(() => _show = !_show)),
                ),
              ),
              const SizedBox(height: 4),
              MergeSemantics(
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () => setState(() => _remember = !_remember),
                  child: Row(
                    children: [
                      Checkbox(value: _remember, onChanged: (v) => setState(() => _remember = v ?? true)),
                      const Expanded(child: Text('30 天内不用再输', style: TextStyle(fontSize: 15))),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 10),
              QButton('登录', busy: _busy, onTap: _login),
            ],
    );
  }
}

/// 设置 › 登录密码：设一个、改一个（Studio /api/password {action:"set", password, confirm}，要已登录，至少 6 位），
/// 还有退出登录
class PasswordPage extends StatefulWidget {
  const PasswordPage({super.key});
  @override
  State<PasswordPage> createState() => _PasswordPageState();
}

class _PasswordPageState extends State<PasswordPage> {
  final _a = TextEditingController(), _b = TextEditingController();
  bool _busy = false, _show = false;
  String? _errA, _errB; // 写在输入框下面，键盘挡不到
  String? _msg; // 服务器返回的失败原因

  @override
  void dispose() {
    _a.dispose();
    _b.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final r = RobotScope.read(context);
    final first = webPasswordSet(r) == false;
    final errA = _a.text.length < 6 ? '密码至少 6 位' : null;
    final errB = errA == null && _a.text != _b.text ? '两次输入不一样' : null;
    setState(() {
      _errA = errA;
      _errB = errB;
      _msg = null;
    });
    if (errA != null || errB != null) return; // 键盘留着，直接接着改
    FocusScope.of(context).unfocus(); // 收键盘，转圈和结果都看得到
    setState(() => _busy = true);
    try {
      await r.studio.api('/api/password', json: {'action': 'set', 'password': _a.text, 'confirm': _b.text});
      r.logCmd('studio /api/password set', {'password': '***'}, 'Studio', 'ok', 0);
      if (first) unawaited(r.studio.open(force: true)); // 旧连接几秒后会被它断开，用刚拿到的登录先换一条
      if (!mounted) return;
      // 改好了就离开这一页：不让人对着两个空输入框猜有没有改成
      Navigator.of(context).pop();
      r.toast(first ? '密码设好了' : '密码改好了');
    } catch (e) {
      r.logCmd('studio /api/password set', {'password': '***'}, 'Studio', '失败：${describe(e)}', 0);
      if (mounted) setState(() => _msg = describe(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _logout(Robot r) async {
    if (await confirmSheet(context, title: '退出 ${r.duckName} 的登录？', body: '下次要重新输密码', ok: '退出登录')) {
      await r.studio.logout();
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    final none = webPasswordSet(r) == false;
    return SubPage(
      title: '登录密码',
      children: blk != null
          ? [blk]
          : [
              if (none)
                noteCard('还没设密码。同一个 WiFi 里、连着它热点的人，都能控制它。', warn: true)
              else
                const Text('改完以后，别的手机和电脑要重新登录', style: tBody),
              const SizedBox(height: 18),
              TextField(
                controller: _a,
                obscureText: !_show,
                enabled: !_busy,
                textInputAction: TextInputAction.next,
                onChanged: (_) {
                  if (_errA != null) setState(() => _errA = null);
                },
                decoration: InputDecoration(
                  labelText: '新密码（至少 6 位）',
                  errorText: _errA,
                  suffixIcon: _eye(_show, () => setState(() => _show = !_show)),
                ),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: _b,
                obscureText: !_show,
                enabled: !_busy,
                textInputAction: TextInputAction.done,
                onSubmitted: (_) => _submit(),
                onChanged: (_) {
                  if (_errB != null) setState(() => _errB = null);
                },
                decoration: InputDecoration(labelText: '再输一次', errorText: _errB),
              ),
              if (_msg != null) noteCard(_msg!, warn: true), // 放在按钮上面，离输入框近
              const SizedBox(height: 14),
              QButton(none ? '设密码' : '改密码', busy: _busy, onTap: _submit),
              // 没设密码时退出也没用：不用密码照样连得上
              if (!none) ...[const SizedBox(height: 10), QButton.soft('退出登录', onTap: () => _logout(r))],
            ],
    );
  }
}
