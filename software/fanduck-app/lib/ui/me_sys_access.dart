import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'me_update.dart';
import 'theme.dart';
import 'widgets.dart';

/// 远程连接（SSH）：开关、改 SSH 密码、看登记的钥匙、复制连接命令和给 AI 的说明。
/// 走 Studio 的 POST /api/ssh：action status / on {password, confirm} / off。
/// 打开、关掉、改密码都会改主板的系统登录方式，所以每一个都是用户点了、在确认卡片上同意了才发。
/// 钥匙只能看（登记、删掉在电脑版里做）。
class MeSysAccessPage extends StatefulWidget {
  const MeSysAccessPage({super.key});
  @override
  State<MeSysAccessPage> createState() => _MeSysAccessPageState();
}

class _MeSysAccessPageState extends State<MeSysAccessPage> {
  static const _path = '/api/ssh';

  Map<String, dynamic>? _ssh;
  String? _err;
  bool _loading = false, _busy = false;
  String? _loadedFor; // 给哪个地址读过了（Studio 连上、登录好以后自动读一次）

  Future<void> _load() async {
    final r = RobotScope.read(context);
    if (!r.studioReady || _loading) return;
    final ip = r.ip;
    setState(() {
      if (_loadedFor != ip) _ssh = null; // 换了一只：上一只的状态不能留着
      _loadedFor = ip;
      _loading = true;
      _err = null;
    });
    try {
      // 它的 Studio 有没有 SSH 开关（探的时候不带登录）
      if (!await r.studio.has(_path) && r.studio.known(_path) == false) {
        if (mounted) setState(() => _ssh = null);
        return;
      }
      final b = await r.studioApi(
        _path,
        json: {'action': 'status'},
        timeout: const Duration(seconds: 15),
      );
      if (!mounted || r.ip != ip) return;
      setState(() => _ssh = _view(b));
    } catch (e) {
      if (mounted) setState(() => _err = describe(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  static Map<String, dynamic>? _view(dynamic b) =>
      b is Map && b['ssh'] is Map
      ? Map<String, dynamic>.from(b['ssh'] as Map)
      : null;

  List<Map<String, dynamic>> get _keys =>
      ((_ssh?['key_list'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();

  int? get _keyCount {
    final n = _ssh?['keys'];
    if (n is num) return n.toInt();
    return _ssh?['key_list'] is List ? (_ssh!['key_list'] as List).length : null;
  }

  String? get _user {
    final u = _ssh?['user']?.toString();
    return u != null && RegExp(r'^[A-Za-z_][A-Za-z0-9_-]*$').hasMatch(u)
        ? u
        : null;
  }

  Future<void> _turnOff() async {
    final r = RobotScope.read(context);
    final n = _keyCount;
    final yes = await confirmSheet(
      context,
      title: '关掉 SSH 密码登录？',
      body: n != null && n > 0 ? '以后只有登记过钥匙的电脑能连 ${r.duckName}' : '以后电脑就连不上 ${r.duckName} 了，要用时再打开',
      ok: '关掉',
      danger: true,
    );
    if (!yes || !mounted) return;
    setState(() {
      _busy = true;
      _err = null;
    });
    try {
      final b = await r.studioApi(
        _path,
        json: {'action': 'off'},
        timeout: const Duration(seconds: 60),
        log: true,
      );
      final v = _view(b);
      if (mounted && v != null) setState(() => _ssh = v);
      r.toast('关掉了');
    } catch (e) {
      if (mounted) setState(() => _err = describe(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    if (mounted && _err != null) await _reloadKeepingError();
  }

  /// 没做成时再读一次真实状态（开关别停在猜的位置），失败原因留着
  Future<void> _reloadKeepingError() async {
    final keep = _err;
    await _load();
    if (mounted && _err == null && keep != null) setState(() => _err = keep);
  }

  Future<void> _setPassword({required bool change}) async {
    final v = await Navigator.of(context).push<Map<String, dynamic>>(
      MaterialPageRoute(
        builder: (_) => _SshPasswordPage(change: change, user: _user),
      ),
    );
    if (v != null && mounted) {
      setState(() {
        _ssh = v;
        _err = null;
      });
    } else if (mounted) {
      // 没做成也可能改了一半，读一次真实状态
      _load();
    }
  }

  Future<void> _copy(String text, String done) async {
    final r = RobotScope.read(context);
    await Clipboard.setData(ClipboardData(text: text));
    r.toast(done);
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    if (r.studioReady && _loadedFor != r.ip && !_loading) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _load();
      });
    }
    return SubPage(
      title: '远程连接（SSH）',
      lead: '让电脑，或者电脑上的 AI，连进它的主板调试',
      children: [
        if (blk != null)
          blk
        else if (r.studio.known(_path) == false)
          fixBar('更新软件后才有', '去更新', () => push(context, const UpdatePage()))
        else ...[
          if (_err != null) noteCard(_err!, warn: true),
          ..._body(context),
        ],
      ],
    );
  }

  List<Widget> _body(BuildContext context) {
    final r = robotOf(context);
    final ssh = _ssh, user = _user;
    final on = ssh?['password_login'], active = ssh?['ssh_active'];
    final n = _keyCount;
    // 没设登录密码的，谁连上它的 WiFi 都进得来：不让打开
    final needPw = on == false && webPasswordSet(r) == false;
    final idle = !_busy && !_loading;
    final cmd = user != null && r.ip != null ? 'ssh $user@${r.ip}' : null;
    final ready = cmd != null && active == true && (on == true || (n ?? 0) > 0);
    return [
      if (needPw) fixBar('要先设登录密码，才能打开', '去设', () => push(context, const PasswordPage())),
      const SizedBox(height: 10),
      QGroup([
        QRow(
          title: 'SSH 密码登录',
          sub: ssh == null
              ? (_loading ? '正在读…' : '没读到')
              : on == null
              ? '读不到，现在不能开关'
              : null,
          trailing: Switch(
            value: on == true,
            onChanged: idle && on is bool && !needPw
                ? (v) => v ? _setPassword(change: false) : _turnOff()
                : null,
          ),
        ),
        if (on == true)
          QRow(
            title: '改 SSH 密码',
            onTap: idle ? () => _setPassword(change: true) : null,
          ),
        if (ssh != null)
          QRow(
            title: '登记的钥匙',
            sub: '登记过的电脑，不输密码也能连',
            trailing: rowValue(n == null ? null : '$n 把'),
            onTap: () => push(context, _SshKeysPage(keys: _keys)),
          ),
      ]),
      Align(
        alignment: Alignment.centerRight,
        child: _loading || _busy
            ? const Padding(
                padding: EdgeInsets.symmetric(horizontal: 4, vertical: 8),
                child: Text('稍等…', style: tSmall),
              )
            : tinyLink('刷新', _load),
      ),
      if (cmd != null) ...[
        const SectionTitle('连接命令'),
        QCard(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: double.infinity,
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                decoration: BoxDecoration(
                  color: Q.bg,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  cmd,
                  style: const TextStyle(fontFamily: 'monospace', fontSize: 13, color: Q.ink),
                ),
              ),
              const SizedBox(height: 10),
              Text(
                ready
                    ? '${on == true ? '' : '登记过的'}电脑和它连同一个 WiFi，输这条就能连。给 AI 的不含密码。'
                    : active == false
                    ? '它的 SSH 没在运行，现在连不上'
                    : active == null
                    ? 'SSH 在不在运行没读到，点「刷新」再看'
                    : '现在连不上，先打开上面的开关',
                style: ready ? tSmall : tSmall.copyWith(color: Q.warnInk),
              ),
              const SizedBox(height: 12),
              QButton.dark(
                '复制给 AI 的说明',
                height: 44,
                onTap: ready
                    ? () => _copy(_aiNote(r.duckName, r.ip!, user!, cmd, on == true), '复制好了，发给电脑上的 AI')
                    : null,
              ),
              const SizedBox(height: 8),
              QButton.soft('只复制命令', height: 44, onTap: () => _copy(cmd, '复制好了')),
            ],
          ),
        ),
      ],
    ];
  }

  /// 给电脑上的 AI 助手的连接说明（照电脑版那一段）：只有地址、账号、连接方式，没有密码
  static String _aiNote(
    String bot,
    String host,
    String user,
    String cmd,
    bool byPassword,
  ) =>
      '请通过 SSH 连接我的 $bot 机器人的主板，先只读检查连接和服务状态。\n'
      '主板地址：$host\n'
      '用户名：$user\n'
      'SSH 端口：22\n'
      '登录命令：$cmd\n'
      '认证方式：${byPassword ? 'SSH 系统登录密码（由我在终端提示时输入）' : '这台电脑上已登记公钥对应的 SSH 私钥'}\n'
      '电脑要能访问这个主板地址；网页登录密码只用来控制网页，SSH 登录用系统密码或登记过的钥匙。';
}

/// 设 / 改 SSH 密码：两次输入 → 确认卡片 → POST /api/ssh {action:'on', password, confirm}。
/// 做成了带着新的 SSH 状态回上一页。
class _SshPasswordPage extends StatefulWidget {
  final bool change;
  final String? user;
  const _SshPasswordPage({required this.change, required this.user});
  @override
  State<_SshPasswordPage> createState() => _SshPasswordPageState();
}

class _SshPasswordPageState extends State<_SshPasswordPage> {
  final _a = TextEditingController(), _b = TextEditingController();
  bool _busy = false, _show = false;
  String? _errA, _errB, _msg;

  String get _ok => widget.change ? '改密码' : '打开';

  @override
  void dispose() {
    _a.dispose();
    _b.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final r = RobotScope.read(context);
    final len = _a.text.length;
    final errA = len < 8 || len > 64 ? '要 8–64 位' : null;
    final errB = errA == null && _a.text != _b.text ? '两次输入不一样' : null;
    setState(() {
      _errA = errA;
      _errB = errB;
      _msg = null;
    });
    if (errA != null || errB != null) return;
    FocusScope.of(context).unfocus();
    final who = widget.user == null ? '主板账号' : '主板账号 ${widget.user} ';
    final yes = await confirmSheet(
      context,
      title: widget.change ? '改 ${r.duckName} 的 SSH 密码？' : '打开 ${r.duckName} 的 SSH？',
      body: widget.change
          ? '$who的密码会换成它，以后都用新密码登录'
          : '$who的密码会换成它。同一个 WiFi 里知道密码的电脑都能登录主板。\n用完记得关掉。',
      ok: _ok,
    );
    if (!yes || !mounted) return;
    setState(() => _busy = true);
    try {
      // 密码不进指令记录（logCmd 会把 password、confirm 遮成 ***）
      final b = await r.studioApi(
        '/api/ssh',
        json: {'action': 'on', 'password': _a.text, 'confirm': _b.text},
        timeout: const Duration(seconds: 60),
        log: true,
      );
      if (!mounted) return;
      // 回包里没带新状态就回 null，上一页自己再读一次
      Navigator.of(context).pop(_MeSysAccessPageState._view(b));
      r.toast(widget.change ? '改好了' : '打开了');
    } catch (e) {
      if (mounted) setState(() => _msg = describe(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    final eye = IconButton(
      tooltip: _show ? '隐藏密码' : '显示密码',
      icon: Icon(
        _show ? Icons.visibility_off_outlined : Icons.visibility_outlined,
        color: Q.ink2,
      ),
      onPressed: () => setState(() => _show = !_show),
    );
    return SubPage(
      title: widget.change ? '改 SSH 密码' : '打开 SSH 密码登录',
      lead: '电脑连它的主板时输这个，和登录密码不是一个',
      children: [
        ?blk,
        const SizedBox(height: 6),
        TextField(
          controller: _a,
          obscureText: !_show,
          enabled: !_busy,
          maxLength: 64,
          textInputAction: TextInputAction.next,
          onChanged: (_) {
            if (_errA != null) setState(() => _errA = null);
          },
          decoration: InputDecoration(
            labelText: widget.change ? '新密码（8–64 位）' : 'SSH 密码（8–64 位）',
            errorText: _errA,
            suffixIcon: eye,
            counterText: '',
          ),
        ),
        const SizedBox(height: 8),
        TextField(
          controller: _b,
          obscureText: !_show,
          enabled: !_busy,
          maxLength: 64,
          textInputAction: TextInputAction.done,
          onSubmitted: (_) {
            if (r.studioReady && !_busy) _submit();
          },
          onChanged: (_) {
            if (_errB != null) setState(() => _errB = null);
          },
          decoration: InputDecoration(
            labelText: '再输一次',
            errorText: _errB,
            counterText: '',
          ),
        ),
        if (_msg != null) noteCard(_msg!, warn: true),
        const SizedBox(height: 14),
        QButton(
          _ok,
          busy: _busy,
          onTap: !r.studioReady || _busy ? null : _submit,
        ),
      ],
    );
  }
}

/// 登记的 SSH 公钥：只看。登记、删掉在电脑版里做。
class _SshKeysPage extends StatelessWidget {
  final List<Map<String, dynamic>> keys;
  const _SshKeysPage({required this.keys});

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final why = openDesktopBlockedWhy(r);
    return SubPage(
      title: '登记的钥匙',
      children: [
        const SizedBox(height: 10),
        if (keys.isEmpty)
          const QCard(child: Text('还没登记过', style: tBody))
        else
          QGroup([
            for (final k in keys)
              QRow(
                title: (k['comment']?.toString() ?? '').isEmpty
                    ? '没写名字'
                    : k['comment'].toString(),
                sub: [
                  if (k['type'] != null) k['type'].toString(),
                  if (k['fp'] != null) _fp(k['fp'].toString()),
                ].join(' '),
              ),
          ]),
        footNote(why ?? '加钥匙、删钥匙要用电脑版'),
        const SizedBox(height: 12),
        QButton.soft(
          '打开电脑版',
          onTap: why != null ? null : () => openDesktopStudio(context),
        ),
      ],
    );
  }

  static String _fp(String fp) => fp.length > 19 ? '${fp.substring(0, 19)}…' : fp;
}
