import 'package:app_settings/app_settings.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/hotspot.dart';
import '../robot/robot.dart';
import 'ducks.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'pair.dart';
import 'theme.dart';
import 'widgets.dart';

// 蓝牙连不上时的另一条路：手机先连到它自己开的热点，再经它的 Studio 让它连上家里的 WiFi，然后把它找回来。
// 热点名和密码照 microduck-replica 的 studio/net.py（Microduck-98d6 / microduck）。别的镜像可能不一样，
// 所以写「一般是」；「我连上了」要真的连到热点上的 Studio 才放行。

/// 手机现在连着哪个 WiFi；不知道是 null。是它的热点就把它的 IP 写在下面一行
String? _phoneNow(Robot r) {
  if (r.phoneOnWifi == false) return '手机现在没连 WiFi';
  final s = r.phoneSsid;
  if (s == null) return null;
  final its = s.toLowerCase().startsWith('microduck-');
  return '手机现在连着「${wifiName(s)}」${its ? '\nIP ${Robot.hotspotIp}' : ''}';
}

void _phoneWifi() => AppSettings.openAppSettings(type: AppSettingsType.wifi);

// ============================================================================
/// 先连它的热点：三步
class PairHotspot extends StatefulWidget {
  /// true：第一次用，连好进首页；false：连好回遥控页
  final bool onboarding;
  const PairHotspot({super.key, this.onboarding = true});
  @override
  State<PairHotspot> createState() => _PairHotspotState();
}

class _PairHotspotState extends State<PairHotspot> {
  bool _busy = false;
  String? _err;
  late final AppLifecycleListener _life;

  @override
  void initState() {
    super.initState();
    // 从系统的 WiFi 设置回来：重新看一眼手机连的是哪个 WiFi
    _life = AppLifecycleListener(onResume: _readPhone);
    WidgetsBinding.instance.addPostFrameCallback((_) => _readPhone());
  }

  @override
  void dispose() {
    _life.dispose();
    super.dispose();
  }

  Future<void> _readPhone() async {
    if (!mounted) return;
    await RobotScope.read(context).readPhoneNet();
    if (mounted) setState(() {});
  }

  Future<void> _next() async {
    final svc = HotspotService.of(RobotScope.read(context));
    setState(() {
      _busy = true;
      _err = null;
    });
    try {
      await svc.attach();
      if (!mounted) return;
      push(context, PairHotspotWifi(fromPair: true, onboarding: widget.onboarding));
    } catch (e) {
      if (mounted) setState(() => _err = describe(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _step(int n, String title, [String? sub, Widget? button]) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          width: 28,
          height: 28,
          alignment: Alignment.center,
          decoration: const BoxDecoration(color: Q.accentSoft, shape: BoxShape.circle),
          child: Text(
            '$n',
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Q.accentInk),
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(padding: const EdgeInsets.only(top: 2), child: Text(title, style: tItem)),
              if (sub != null) Padding(padding: const EdgeInsets.only(top: 3), child: Text(sub, style: tSmall)),
              if (button != null) Padding(padding: const EdgeInsets.only(top: 10), child: button),
            ],
          ),
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final phone = _phoneNow(r);
    return SubPage(
      title: '先连它的热点',
      who: false,
      children: [
        QCard(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: Column(
            children: [
              _step(
                1,
                '去手机 WiFi，选「Microduck」开头的',
                '开机两三分钟后才有。它连着 WiFi 时没有。${r.current?.tail == null ? '' : '后 4 位可能和 App 里的不一样，${r.known.length > 1 ? '有好几个就先关掉别的鸭子' : '不用管'}。'}',
                QButton.soft('去手机 WiFi 设置', height: 44, expand: false, onTap: _phoneWifi),
              ),
              _step(2, '密码一般是 microduck'),
              _step(3, '回来点「我连上了」', '手机提示「无互联网」时，选「保持连接」'),
            ],
          ),
        ),
        const SizedBox(height: 14),
        QButton('我连上了', busy: _busy, onTap: _next),
        if (_err != null) noteCard(_err!, warn: true),
        if (phone != null)
          Padding(
            padding: const EdgeInsets.only(top: 10),
            child: Text(phone, textAlign: TextAlign.center, style: tSmall),
          ),
      ],
    );
  }
}

// ============================================================================
/// 手机连着它的热点时：选家里的 WiFi、输密码，它就关掉热点去连；然后在家里的 WiFi 上把它找回来
class PairHotspotWifi extends StatefulWidget {
  /// true：从「先连它的热点」来的；false：本来就连着它的热点，从 WiFi 页来的
  final bool fromPair;
  final bool onboarding;
  const PairHotspotWifi({super.key, this.fromPair = false, this.onboarding = false});
  @override
  State<PairHotspotWifi> createState() => _PairHotspotWifiState();
}

class _PairHotspotWifiState extends State<PairHotspotWifi> {
  late final HotspotService _svc;
  late final Robot _robot;
  bool _finding = false;

  bool _attaching = true, _scanning = false, _sending = false, _adopting = false, _loginBusy = false;
  String? _attachErr, _loginErr;
  Object? _scanErr;
  HotspotScan? _scan;

  /// 刚才哪个没连上、为什么
  (String, String)? _failed;

  /// 没连上的那一次：刚才的，或者热点自己记着的上一次
  (String, String)? get _lastFail {
    final lt = _svc.lastTry;
    return _failed ??
        (lt == null || lt['ok'] != false ? null : ('${lt['ssid'] ?? '这个 WiFi'}', HotspotService.tryText(lt)));
  }

  /// 试过但没连上的地址：不自动再连同一个
  String? _triedIp;
  final _draft = WifiDraft();
  final _loginPw = TextEditingController();

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _svc = HotspotService.of(_robot);
    _svc.addListener(_onSvc);
    WidgetsBinding.instance.addPostFrameCallback((_) => _start());
  }

  @override
  void dispose() {
    _svc.removeListener(_onSvc);
    _svc.detach();
    _draft.pw.dispose();
    _loginPw.dispose();
    super.dispose();
  }

  void _onSvc() {
    if (!mounted) return;
    if (_finding) {
      final f = _svc.find;
      if (f == FindState.found && _svc.foundIp != null && _svc.foundIp != _triedIp && !_adopting) {
        _adopt(_svc.foundIp!);
      } else if (f == FindState.failed) {
        // 热点又回来了：回到选 WiFi 那一步，把它说的原因摆出来
        _finding = false;
        _failed = (_svc.targetSsid ?? '这个 WiFi', _svc.failText ?? '再试一次');
        _scan = null;
        _scanErr = null;
      }
    }
    setState(() {});
    // 刚接上 / 刚登录好：自己扫一遍
    if (!_finding && _svc.ready && _scan == null && _scanErr == null && !_scanning) _doScan();
  }

  Future<void> _start() async {
    if (!mounted) return;
    setState(() {
      _attaching = true;
      _attachErr = null;
    });
    String? err;
    try {
      await _svc.attach();
    } catch (e) {
      err = describe(e);
    }
    if (!mounted) return;
    setState(() {
      _attaching = false;
      _attachErr = err;
    });
    if (_svc.ready && _scan == null && !_scanning) _doScan();
  }

  Future<void> _doScan() async {
    if (_scanning) return;
    setState(() {
      _scanning = true;
      _scanErr = null;
    });
    try {
      final s = await _svc.scan();
      if (!mounted) return;
      setState(() {
        _scan = s;
        // 上次没连上的那个先点开，原因就写在它的密码下面
        final last = _lastFail?.$1;
        if (s.nets.any((n) => n.ssid == last)) _draft.open ??= last;
      });
    } catch (e) {
      if (mounted) setState(() => _scanErr = e);
    } finally {
      if (mounted) setState(() => _scanning = false);
    }
  }

  Future<void> _login() async {
    setState(() {
      _loginBusy = true;
      _loginErr = null;
    });
    try {
      await _svc.login(_loginPw.text);
      _loginPw.clear();
      if (mounted && _svc.ready) _doScan();
    } catch (e) {
      if (mounted) setState(() => _loginErr = describe(e));
    } finally {
      if (mounted) setState(() => _loginBusy = false);
    }
  }

  /// 遥控页上还连着另一只时，换走以前先看能不能走。App 本来就经热点连着它的不用问
  Future<bool> _mayGo() async => _svc.shared || await mayLeaveDuck(context);

  Future<void> _go(String ssid, String psk) async {
    final ok = await confirmSheet(
      context,
      title: '让${_whose(_robot, '它')}去连「${wifiName(ssid)}」？',
      body: '手机会断开，这是正常的。把手机连回「${wifiName(ssid)}」，等一下就好。\n没连成的话，它的热点会再出现。',
      ok: '连接',
    );
    if (!ok || !mounted || !await _mayGo() || !mounted) return;
    setState(() {
      _sending = true;
      _failed = null;
    });
    try {
      await _svc.connect(ssid, psk);
      if (!mounted) return;
      setState(() => _finding = true);
      _svc.startFind();
    } catch (e) {
      if (mounted) setState(() => _failed = (ssid, describe(e)));
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _adopt(String ip) async {
    if (_adopting) return;
    setState(() => _adopting = true);
    try {
      await _svc.adopt(ip);
      if (!mounted) return;
      await _after();
    } catch (e) {
      _triedIp = ip;
      _robot.toast(describe(e), bad: true);
      // 点地址时把还在进行的寻找停了；没接上就接着找，不然页面会一直转圈、也没有「再找一次」
      if (mounted && _finding && _svc.find == FindState.idle) _svc.startFind();
    } finally {
      if (mounted) setState(() => _adopting = false);
    }
  }

  /// 用新地址连上以后去哪
  Future<void> _after() async {
    await askWhichDuck(context);
    if (!mounted) return;
    _robot.toast('连上了 ${_robot.duckName}');
    if (!widget.fromPair) {
      Navigator.of(context).maybePop();
    } else if (widget.onboarding) {
      await finishSetup(context);
    } else {
      goTab(context, HomeTab.remote);
    }
  }

  /// 先不连，用它的热点：就经热点用它
  Future<void> _useHotspot() async {
    final ip = _svc.address;
    if (ip == null || _adopting || !await _mayGo() || !mounted) return;
    setState(() => _adopting = true);
    try {
      await _svc.adopt(ip);
      if (!mounted) return;
      await askWhichDuck(context);
      if (!mounted) return;
      _robot.toast('连上了 ${_robot.duckName}');
      widget.onboarding ? goHome(context) : goTab(context, HomeTab.remote);
    } catch (e) {
      _robot.toast(describe(e), bad: true);
    } finally {
      if (mounted) setState(() => _adopting = false);
    }
  }

  Future<void> _byIp() async {
    final ok = await askIpAndConnect(context, onStart: () => setState(() => _adopting = true));
    if (!mounted) return;
    setState(() => _adopting = false);
    if (!ok) return;
    await _svc.detach();
    if (mounted) await _after();
  }

  void _byBle() {
    final nav = Navigator.of(context)..popUntil((x) => x.isFirst);
    // 第一次用时，最下面那一页就是找鸭子的
    if (!widget.onboarding) nav.push(MaterialPageRoute<void>(builder: (_) => const PairBle(onboarding: false)));
  }

  // ---------------------------------------------------------------- 画

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return _finding
        ? SubPage(title: _findTitle, who: false, children: _findView(r))
        : SubPage(title: '让${_whose(r, '它')}连上家里的 WiFi', who: false, children: _pickView());
  }

  /// 正在配的是哪只：它报的名字对得上记着的，就写 App 里的名字。热点名的后 4 位和 App 里的不是一回事，不写出来
  String _whose(Robot r, String or) {
    final w = _svc.who;
    final k = w == null ? null : r.known.where((k) => k.host == w).firstOrNull;
    return k == null || k.tail == null ? or : ' ${k.label} ';
  }

  List<Widget> _pickView() {
    final st = _svc.status;
    final err = _scanErr, scan = _scan;
    // 开着热点时它找不了新的，给的是开热点以前那份：再找也一样
    final old = scan != null && scan.cached && scan.nets.isNotEmpty;
    return [
      if (st == 'login')
        _loginCard()
      else if (!_svc.ready)
        _attaching || st == 'connecting'
            ? const QCard(child: Text('正在连它的热点…', style: tBody))
            : fixBar(_attachErr ?? '断开了，看看手机还连着它的热点没有', '再试', _start)
      else
        WifiPick(
          draft: _draft,
          nets: scan?.nets,
          scanning: _scanning,
          scanErr: err == null ? null : describe(err),
          onScan: old ? null : _doScan,
          empty: '没找到 WiFi，在下面手动输入',
          note: old ? '${_ago(scan.scanAt)}找到的，开着热点时找不了新的' : null,
          failed: _lastFail,
          busy: _sending,
          onConnect: _go,
        ),
      if (err is QError && err.code == 'refused')
        Padding(
          padding: const EdgeInsets.fromLTRB(4, 4, 4, 0),
          child: Wrap(
            spacing: 18,
            children: [
              LinkText('用蓝牙连 ›', onTap: _byBle),
              LinkText('输入 IP 连接 ›', onTap: _adopting ? () {} : _byIp),
            ],
          ),
        ),
      if (widget.fromPair && _svc.address != null) ...[
        const SizedBox(height: 18),
        QButton.light('先不连，用它的热点', busy: _adopting, onTap: _useHotspot),
      ],
    ];
  }

  Widget _loginCard() => QCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('要先登录', style: tItem),
        const SizedBox(height: 10),
        TextField(
          controller: _loginPw,
          obscureText: true,
          enabled: !_loginBusy,
          decoration: InputDecoration(hintText: '它的登录密码', errorText: _loginErr, errorMaxLines: 3),
          onSubmitted: (_) => _login(),
        ),
        const SizedBox(height: 10),
        QButton('登录', height: 48, busy: _loginBusy, onTap: _login),
      ],
    ),
  );

  /// 它那边的钟和手机对不上时，不写具体多久
  static String _ago(DateTime? at) {
    final m = at == null ? -1 : DateTime.now().difference(at).inMinutes;
    if (m < 0 || m >= 24 * 60) return '以前';
    return m < 1 ? '刚才' : (m < 60 ? '$m 分钟前' : '${m ~/ 60} 小时前');
  }

  /// 这一轮找完了，没自己接上
  bool get _over =>
      !_adopting && (_svc.find == FindState.timeout || _svc.find == FindState.many || _svc.find == FindState.found);

  /// 认不出是不是它的那几个地址
  List<String> get _maybe =>
      _svc.find == FindState.many || _svc.find == FindState.finding ? _svc.foundMany : const [];

  String get _findTitle => _adopting
      ? '找到了，正在连…'
      : _maybe.isNotEmpty
      ? '找到 ${_maybe.length} 只'
      : _over
      ? '还没找到它'
      : '正在找它…';

  /// 这个地址以前是记着的哪一只的
  KnownRobot? _was(Robot r, String ip) =>
      r.known.where((k) => k.ip == ip && !k.ipOnly && k.host != _svc.hostname).firstOrNull;

  List<Widget> _findView(Robot r) {
    final home = wifiName(_svc.targetSsid ?? '家里的 WiFi'), host = _svc.hostname;
    final phone = _phoneNow(r);
    final back = r.phoneSsid == null || r.phoneSsid != _svc.targetSsid; // 手机还没连回去（或者不知道）
    final lost = _over && _maybe.isEmpty;
    final low = MediaQuery.sizeOf(context).height < 480; // 横着拿手机：图小一点，下面的键才露得出来
    final say = _adopting
        ? null
        : _maybe.isNotEmpty && !_over
        ? '还在找，认出来会自己连上'
        : _maybe.length > 1
        ? _maybe.where((e) => _was(r, e) == null).length == 1
              ? '没写名字的多半就是它，点「连接」'
              : '分不出哪只是它。先关掉别的鸭子，再找一次。'
        : _maybe.isNotEmpty
        ? '家里只有这一只，就点「连接」'
        : lost
        ? (back ? '手机连回「$home」，再找一次' : '它可能没连上「$home」')
        : (back ? '手机连回「$home」，等一下就好' : '等一下就好，最多 3 分钟');
    return [
      if (_maybe.isEmpty && !(low && lost)) Center(child: ScanRings(size: low ? 90 : 160, scanning: !_over)),
      if (say != null) Text(say, textAlign: _maybe.isEmpty ? TextAlign.center : null, style: tItem.copyWith(height: 1.4)),
      if (lost)
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Text(
            '${back ? '还是没有，就' : ''}连回它的热点再找，能看到为什么没连上',
            textAlign: TextAlign.center,
            style: tBody,
          ),
        ),
      if (_maybe.isEmpty && !_adopting && phone != null)
        Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Text(phone, textAlign: TextAlign.center, style: tSmall),
        ),
      if (_maybe.isNotEmpty) ...[
        const SizedBox(height: 12),
        QGroup([
          for (final ip in [..._maybe.where((e) => _was(r, e) == null), ..._maybe.where((e) => _was(r, e) != null)])
            QRow(
              title: ip,
              sub: _was(r, ip) == null ? null : '以前是 ${_was(r, ip)!.label}',
              trailing: QButton.dark('连接', height: 42, expand: false, onTap: _adopting ? null : () => _adopt(ip)),
            ),
        ]),
      ],
      const SizedBox(height: 16),
      if (lost) ...[QButton('去手机 WiFi 设置', onTap: _phoneWifi), const SizedBox(height: 8)],
      if (_over)
        QButton.soft('再找一次', onTap: () {
          _triedIp = null;
          _svc.startFind();
        }),
      if (!_over && !_adopting && _maybe.isEmpty && back) QButton.soft('去手机 WiFi 设置', onTap: _phoneWifi),
      const SizedBox(height: 8),
      Center(child: LinkText('输入 IP 连接 ›', onTap: _adopting ? () {} : _byIp)),
      if (host != null) ...[
        const SizedBox(height: 8),
        MoreInfo([
          _info('路由器里的名字', host),
          _info(
            '电脑浏览器里打开',
            '$host.local:8000',
            QButton.soft(
              '复制',
              height: 40,
              expand: false,
              onTap: () async {
                await Clipboard.setData(ClipboardData(text: '$host.local:8000'));
                r.toast('复制好了');
              },
            ),
          ),
        ]),
      ],
    ];
  }
}

Widget _info(String name, String value, [Widget? button]) => Padding(
  padding: const EdgeInsets.fromLTRB(16, 10, 12, 10),
  child: Row(
    children: [
      Expanded(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [Text(name, style: tSmall), Text(value, style: tItem.copyWith(fontSize: 15))],
        ),
      ),
      ?button,
    ],
  ),
);
