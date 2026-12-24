import 'dart:async';
import 'dart:convert';

import 'package:app_settings/app_settings.dart';
import 'package:flutter/services.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';
import 'package:material_ui/material_ui.dart';
import 'package:permission_handler/permission_handler.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'ducks.dart';
import 'home.dart';
import 'me_pages.dart';
import 'net_warn.dart';
import 'pair_ways.dart';
import 'theme.dart';
import 'widgets.dart';

/// 第一次用的进度条。step：0 找到它 1 连 WiFi
class _Steps extends StatelessWidget {
  final int step;
  const _Steps(this.step);
  @override
  Widget build(BuildContext context) {
    const names = ['找到它', '连 WiFi'];
    return Row(
      children: [
        for (var i = 0; i < names.length; i++)
          Expanded(
            child: Padding(
              padding: EdgeInsets.only(right: i < names.length - 1 ? 8 : 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    height: 4,
                    decoration: BoxDecoration(
                      color: i <= step ? Q.accent : Q.line,
                      borderRadius: BorderRadius.circular(2),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    '${i + 1} · ${names[i]}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 12.5,
                      fontWeight: i == step ? FontWeight.w800 : FontWeight.w500,
                      color: i == step ? Q.ink : Q.ink2,
                    ),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

/// 第一次用时上面有进度条（[step]），第一页没有「返回」；平时从别处进来的就是普通的子页面
Widget _page(BuildContext context, {int? step, required String title, required List<Widget> children}) {
  if (step == null) return SubPage(title: title, who: title != '加一只', children: children);
  return Scaffold(
    body: Container(
      decoration: const BoxDecoration(gradient: Q.pageGradient),
      child: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
          children: [
            if (Navigator.of(context).canPop()) ...[
              const Align(alignment: Alignment.centerLeft, child: BackPill()),
              const SizedBox(height: 14),
            ] else
              const SizedBox(height: 6),
            _Steps(step),
            const SizedBox(height: 22),
            Text(title, style: tTitle),
            const SizedBox(height: 10),
            ...children,
          ],
        ),
      ),
    ),
  );
}

/// 第一次用的几步走完了：记下来，进首页
Future<void> finishSetup(BuildContext context) async {
  await RobotScope.read(context).markSetupDone();
  if (context.mounted) goHome(context);
}

void goHome(BuildContext context) {
  Navigator.of(context).pushAndRemoveUntil(
    MaterialPageRoute(builder: (_) => const HomeShell()),
    (_) => false,
  );
}

/// 刚才输的 IP。没连上时再打开还在，不用重打
String? _typedIp;

/// 输入 IP 连接。连上了返回 true；没连上的原因弹出来。
/// 点了「连接」以后最多要等 15 秒，[onStart] 里让页面转圈
Future<bool> askIpAndConnect(BuildContext context, {VoidCallback? onStart}) async {
  final r = RobotScope.read(context);
  // 已经连着一只，就是要连另一只：不填现在这只的地址。附近只有一只在蓝牙里报了地址，就填它的
  final air = {for (final f in r.found) if (f.id != r.currentId) ?f.advIp};
  final ctl = TextEditingController(text: _typedIp ?? (r.anyLink ? null : r.ip ?? r.current?.ip) ?? (air.length == 1 ? air.first : ''));
  final v = await showDialog<String>(
    context: context,
    builder: (c) => TypeDialog(
      title: '输入 IP 连接',
      lead: const [
        Text('手机和它要连同一个 WiFi。IP 写在「加一只」里它的名字下面；那里没有，就看手机设置的蓝牙列表，像「duck 192.168.1.23」。', style: tBody),
        SizedBox(height: 12),
      ],
      field: TextField(
        controller: ctl,
        autofocus: true,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        onSubmitted: (v) => Navigator.pop(c, v),
        decoration: const InputDecoration(hintText: '192.168.1.23'),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c), child: const Text('取消')),
        FilledButton(
          onPressed: () => Navigator.pop(c, ctl.text),
          child: const Text('连接'),
        ),
      ],
    ),
  );
  final ip = v?.trim() ?? '';
  if (ip.isEmpty || !context.mounted) return false;
  _typedIp = ip;
  if (ip != r.ip && !await mayLeaveDuck(context)) return false;
  onStart?.call();
  try {
    await r.connectWifi(ip);
    _typedIp = null;
    return true;
  } catch (e) {
    if (!isMoot(e)) r.toast(describe(e), bad: true);
    return false;
  }
}

/// 上一次问 PIN 时连的是第几只、还能试几次：接着又来问，就是刚才输错了
(int, int)? _asked;

/// 问 PIN，[left] 是还能试几次。取消返回 null。
/// 走到这里，出厂的 000000 已经自动试过了（Robot._authenticate）
Future<String?> askPinDialog(BuildContext context, int left) {
  // 发起连接的页面已经关掉了：不在没了的页面上弹框（会抛英文错），当作没输 PIN
  if (!context.mounted) return Future.value(null);
  final r = RobotScope.read(context);
  final wrong = _asked == (r.duckNo, left + 1);
  _asked = (r.duckNo, left);
  final last = '还能试 $left 次，${left > 1 ? '都错' : '再错'}会锁住';
  final ctl = TextEditingController();
  void done(BuildContext c) {
    if (ctl.text.length == 6) Navigator.pop(c, ctl.text);
  }

  Widget field(BuildContext c, {required String hint, required String helper}) => TextField(
    controller: ctl,
    autofocus: true,
    keyboardType: TextInputType.number,
    inputFormatters: [FilteringTextInputFormatter.digitsOnly],
    maxLength: 6,
    onSubmitted: (_) => done(c),
    decoration: InputDecoration(
      hintText: hint,
      counterText: '',
      helperText: helper,
      helperMaxLines: 2,
      errorText: wrong ? '不对，再试一次\n$helper' : null,
      errorMaxLines: 3,
    ),
  );

  return showDialog<String>(
    context: context,
    barrierDismissible: false,
    builder: (c) => TypeDialog(
      title: '输入 ${r.duckName} 的 PIN',
      // 横着打字时标题和说明会收起来：是哪只、去哪看，写在输入框这里
      fieldTight: field(c, hint: '${r.duckName} 的 6 位 PIN', helper: '贴纸上序列号的后 6 位，$last'),
      lead: const [
        Text('看机身贴纸上序列号的后 6 位', style: tBody),
        SizedBox(height: 2),
        Text('000000 试过了，不对', style: tSmall),
        SizedBox(height: 14),
      ],
      field: field(c, hint: '6 位数字', helper: last),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c), child: const Text('取消')),
        ValueListenableBuilder(
          valueListenable: ctl,
          builder: (_, v, _) => FilledButton(
            onPressed: v.text.length == 6 ? () => done(c) : null,
            child: const Text('确定'),
          ),
        ),
      ],
    ),
  );
}

// ============================================================================
/// 附近的一只。信号每次广播都在跳，取平均，几行才不会在手指底下换来换去
class _Near {
  FoundRobot duck;
  double level;
  DateTime heard = DateTime.now();
  _Near(this.duck) : level = duck.rssi.toDouble();
}

/// 一句现成的原因：第一句当大字，后面的当小字
(String, String?) _twoLines(String s) {
  final i = s.indexOf('。');
  return i < 0 || i == s.length - 1 ? (s, null) : (s.substring(0, i), s.substring(i + 1));
}

/// 加一只：一打开就找附近的鸭子，点「连接」
class PairBle extends StatefulWidget {
  /// true：第一次用，连上后接着连 WiFi；false：平时加一只，连上就回遥控页
  final bool onboarding;
  const PairBle({super.key, this.onboarding = true});
  @override
  State<PairBle> createState() => _PairBleState();
}

class _PairBleState extends State<PairBle> {
  late final Robot _r = RobotScope.read(context);
  late final AppLifecycleListener _life;

  /// 附近的几只，离手机近的在上面
  final List<_Near> _near = [];

  /// 正在连的那一只
  String? _busyId;

  /// 没找到、没连上的原因
  String? _err;

  bool _looking = true;

  /// 找满一轮（15 秒）了：附近有几只、就是没有自己那只的，这时也给「连不上？换个办法」
  bool _slow = false;

  /// 已经找过一轮：在这之前 Robot 里那份名单还是上次的
  bool _live = false;
  Future<void>? _starting;
  Timer? _again;

  /// 被别的页盖住时停下不找，回来接着找
  bool _top = true, _paused = false;

  /// 去系统设置里开蓝牙、给权限了：回来再找一次
  bool _fixing = false;
  bool _blocked = false;

  /// 第一次用时已经连上一只，又点了「换一只」
  bool _other = false;

  @override
  void initState() {
    super.initState();
    _life = AppLifecycleListener(
      onResume: () {
        if (!_fixing) return;
        _fixing = false;
        _find();
      },
    );
    if (widget.onboarding && _r.bleConnected) {
      _looking = false;
    } else {
      _soon(_find);
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final r = robotOf(context);
    if (_live && _busyId == null) _hear(r.found);
    final top = ModalRoute.of(context)?.isCurrent ?? true;
    if (top && !_top && _paused) _soon(_find);
    _top = top;
    // 蓝牙、位置信息刚打开：马上接着找
    final blocked = r.bleStatus == BleStatus.poweredOff || r.bleStatus == BleStatus.locationServicesDisabled;
    if (_blocked && !blocked) _soon(_find);
    _blocked = blocked;
    // 找到一半蓝牙用不了了：马上说，不等这一轮找完
    if (_again?.isActive == true && _scanErr != null) {
      _again!.cancel();
      _soon(_roundOver);
    }
  }

  @override
  void dispose() {
    _again?.cancel();
    _life.dispose();
    _r.stopScan();
    super.dispose();
  }

  void _soon(VoidCallback f) => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (mounted) f();
  });

  bool _isMine(FoundRobot f) => _r.anyLink && _r.current?.id == f.id;

  /// 找的时候手机这边出的错。connectError 里也可能是原来那只没连上，那句和这一页没关系
  String? get _scanErr =>
      const ['permission', 'no_ble'].map((c) => describe(QError(c))).where((s) => s == _r.connectError).firstOrNull;

  /// 找一轮，15 秒。找到了就一轮接一轮（[next]）：手机挪到哪只旁边，顺序要跟得上。
  /// 一只都没有就停下说原因
  Future<void> _find({String? err, bool next = false}) async {
    _again?.cancel();
    if (!mounted || _busyId != null) return;
    _paused = false;
    setState(() {
      _looking = true;
      _err = err;
      // 刚才在连接、在别的页，没在听：不算「没声音」
      if (!next) {
        for (final e in _near) {
          e.heard = DateTime.now();
        }
      }
    });
    await (_starting = _r.startScan());
    if (!mounted || _busyId != null) return;
    final why = _r.connectError; // 蓝牙没开、没给权限
    setState(() {
      _live = true;
      _hear(_r.found);
      if (why == null) return;
      _looking = false;
      _err = why;
    });
    if (why == null) _again = Timer(const Duration(milliseconds: 15500), _roundOver);
  }

  void _roundOver() {
    if (!mounted || _busyId != null) return;
    if (!_top) {
      _paused = true;
      return;
    }
    _slow = true;
    _hear(_r.found);
    final bad = _scanErr;
    if (bad == null && _near.any((e) => !_isMine(e.duck))) {
      _find(err: _err, next: true);
      return;
    }
    setState(() {
      _looking = false;
      _err = bad ?? (_near.isEmpty ? describe(QError('not_found')) : '没找到别的。看看那只开机没有，手机靠近点；别的手机连着也会找不到');
    });
  }

  /// 把刚听到的并进名单：十几秒没声音的去掉；比上面那只强出一截才往上挪
  void _hear(List<FoundRobot> found) {
    for (final f in found) {
      final n = _near.where((e) => e.duck.id == f.id).firstOrNull;
      if (n == null) {
        final i = _near.indexWhere((e) => e.level < f.rssi);
        _near.insert(i < 0 ? _near.length : i, _Near(f));
      } else if (!identical(n.duck, f)) {
        n.duck = f;
        n.level += (f.rssi - n.level) * 0.3;
        n.heard = DateTime.now();
      }
    }
    _near.removeWhere((e) => e.duck.id != _busyId && DateTime.now().difference(e.heard).inSeconds > 12);
    for (var i = 1; i < _near.length; i++) {
      for (var j = i; j > 0 && _near[j].level > _near[j - 1].level + 5; j--) {
        _near.insert(j - 1, _near.removeAt(j));
      }
    }
  }

  Future<void> _connect(FoundRobot f) async {
    final r = _r;
    setState(() {
      _busyId = f.id;
      _err = null;
    });
    // 记着的那只：和「换一只」一样连，不当成新的
    final k = widget.onboarding ? null : r.known.where((e) => e.id == f.id).firstOrNull;
    if (k != null) {
      await switchDuck(context, k);
      _stay();
      return;
    }
    if (!await mayLeaveDuck(context)) return _stay();
    if (!mounted) return;
    _again?.cancel();
    await _starting; // 新的一轮刚要开始：等它收好，别和连接抢蓝牙
    if (!mounted) return;
    // 连接中途退出这一页也要能问 PIN：对话框挂在根导航上，不跟着这一页走
    final root = Navigator.of(context, rootNavigator: true);
    r.askPin = (left) => askPinDialog(root.context, left);
    var ok = false;
    String? why;
    try {
      await r.connect(f.id, f.name);
      ok = true;
    } catch (e) {
      if (!isMoot(e)) why = describe(e);
    }
    if (ok && !(mounted && widget.onboarding)) r.toast('连上了 ${r.duckName}');
    if (!mounted) {
      // 没等连完就走开了：弹一下就好，留着会写到遥控页那一只头上
      if (why == null) return;
      r.toast(why, bad: true);
      r.clearError();
      return;
    }
    _busyId = null;
    if (!ok) {
      _find(err: why);
      return;
    }
    setState(() => _looking = _other = false);
    if (widget.onboarding) return;
    final nav = Navigator.of(context);
    goTab(context, HomeTab.remote);
    if (!r.robotOnWifi) nav.push(MaterialPageRoute<void>(builder: (_) => const PairWifi(onboarding: false)));
  }

  /// 没走成（正在录动作、不想换了）：还在这一页，接着找
  void _stay() {
    if (!mounted || ModalRoute.of(context)?.isActive == false) return;
    _busyId = null;
    _find();
  }

  /// 手机这边还差什么，点哪里去开
  ({String head, String? more, String button, VoidCallback go})? _fix(Robot r) {
    if (r.bleStatus == BleStatus.poweredOff) {
      return (
        head: '手机蓝牙没开',
        more: null,
        button: '打开蓝牙',
        go: () => AppSettings.openAppSettings(type: AppSettingsType.bluetooth),
      );
    }
    if (r.bleStatus == BleStatus.locationServicesDisabled) {
      return (
        head: '手机的「位置信息」没开',
        more: '打开它，才能找到鸭子',
        button: '去打开',
        go: () => AppSettings.openAppSettings(type: AppSettingsType.location),
      );
    }
    if (r.permForever) {
      return (
        head: '没有蓝牙权限',
        more: '去设置里允许「${permIsLocation ? '位置信息' : '附近的设备'}」',
        button: '去设置',
        go: openAppSettings,
      );
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final busy = _busyId != null;
    // 第一次用：连上了，等着点下一步
    final done = widget.onboarding && r.bleConnected && !busy && !_other;
    final fix = busy || done ? null : _fix(r);
    final ducks = done || fix != null ? const <_Near>[] : _near;
    final none = ducks.every((e) => _isMine(e.duck));
    final denied = _err == describe(QError('permission')); // 刚才没允许，还能再问一次
    final (String head, String? more) = busy
        ? ('正在连…', r.pairing ? '手机弹出「配对」时，点「配对」' : null)
        : done
        ? ('连上了', null)
        : fix != null
        ? (fix.head, fix.more)
        : denied
        ? ('没有蓝牙权限', _err)
        : _err != null
        ? _twoLines(_err!)
        : none
        ? ('正在找…', '打开它背后的电源，手机拿到旁边')
        : ducks.length == 1
        ? ('找到它了', null)
        : ('找到 ${ducks.length} 只', '手机贴着哪只，哪只就排最上面');
    // 横着拿手机，地方矮：有东西可点时不画图，让键露出来
    final low = MediaQuery.sizeOf(context).height < 480;
    final pic = !low || (!busy && !done && fix == null && _looking && ducks.isEmpty);
    return PopScope(
      onPopInvokedWithResult: (gone, _) {
        if (gone) r.clearError();
      },
      child: _page(
        context,
        step: widget.onboarding ? 0 : null,
        title: widget.onboarding ? '连接你的鸭子' : '加一只',
        children: [
          if (pic)
            Center(
              child: ScanRings(
                size: low ? 90 : (ducks.isNotEmpty ? 130 : 210),
                scanning: busy || (fix == null && _looking),
                done: done,
              ),
            ),
          const SizedBox(height: 4),
          Text(head, textAlign: TextAlign.center, style: tH2),
          if (more != null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text(more, textAlign: TextAlign.center, style: busy ? tItem : tBody),
            ),
          if (done) ...[
            const SizedBox(height: 4),
            Center(child: DuckName(r.current?.tail)),
            Center(child: DuckIp(r.current == null ? null : r.ipLine(r.current!), size: 14)),
            const SizedBox(height: 20),
            QButton('下一步：连 WiFi', onTap: () => push(context, const PairWifi())),
            const SizedBox(height: 6),
            Center(
              child: LinkText(
                '不是这只？换一只 ›',
                onTap: () {
                  _other = true;
                  _find();
                },
              ),
            ),
          ] else if (fix != null) ...[
            const SizedBox(height: 18),
            QButton(
              fix.button,
              onTap: () {
                _fixing = true;
                fix.go();
              },
            ),
          ] else if (!busy && !_looking) ...[
            const SizedBox(height: 18),
            QButton(denied ? '去允许' : '再找一次', onTap: _find),
          ],
          if (ducks.isNotEmpty) ...[
            const SizedBox(height: 16),
            QGroup([for (final n in ducks) _row(n)]),
          ],
          const SizedBox(height: 10),
          if (_other && r.bleConnected && !busy)
            Center(child: LinkText('还是用 ${r.duckName} ›', onTap: () => setState(() => _other = false))),
          if (!busy && !done && (_slow || _err != null || fix != null))
            Center(
              child: LinkText('连不上？换个办法 ›', onTap: () => push(context, PairWaysPage(onboarding: widget.onboarding))),
            ),
          if (widget.onboarding)
            Center(
              child: LinkText(
                '先进去看看 ›',
                onTap: () {
                  r.clearError();
                  goHome(context);
                },
              ),
            ),
        ],
      ),
    );
  }

  Widget _row(_Near n) {
    final f = n.duck;
    final me = _busyId == f.id, mine = !me && _isMine(f);
    final k = _r.known.where((k) => k.id == f.id).firstOrNull;
    final ip = (mine ? null : f.ipLine) ?? (k == null ? null : _r.ipLine(k));
    final sub = f.busy && !mine
        ? '连着别的手机，先关掉那台的蓝牙'
        : ['信号${_bars(n.level)}', if (!mine && k != null) '连过'].join(' · ');
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 10, 12, 10),
      child: Row(
        children: [
          const DuckAvatar(size: 36),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [DuckName(f.tail, size: 16), DuckIp(ip), Text(sub, style: tSmall)],
            ),
          ),
          const SizedBox(width: 10),
          if (mine)
            Text('已连上', style: tItem.copyWith(fontSize: 14, color: Q.okInk))
          else if (!f.busy)
            QButton.dark('连接', height: 42, expand: false, busy: me, onTap: _busyId != null ? null : () => _connect(f)),
        ],
      ),
    );
  }

  static String _bars(double level) => level >= -60 ? '强' : (level >= -75 ? '一般' : '弱');
}

// ============================================================================
/// 点开的 WiFi 和输到一半的密码。由页面留着：没连上退回来时还在
class WifiDraft {
  final pw = TextEditingController();

  /// 点开的那一行；手动输入的名字
  String? open, typed;
}

/// 选 WiFi：点一个，在它下面输密码、点「连接」。「连 WiFi」和连着它的热点时共用
class WifiPick extends StatefulWidget {
  final WifiDraft draft;

  /// null：还没找过
  final List<WifiNet>? nets;
  final bool scanning;
  final String? scanErr;

  /// 「重新找」。null：找也找不到新的，不放这个键
  final VoidCallback? onScan;

  /// 一个都没找到时写什么；名单下面的一句小字
  final String empty;
  final String? note;

  /// 它现在连着的、手机现在连着的
  final String? using, phone;

  /// 刚才哪个没连上、为什么
  final (String, String)? failed;

  /// 正在连：键转圈，别的先点不动
  final bool busy;
  final void Function(String ssid, String psk) onConnect;
  const WifiPick({
    super.key,
    required this.draft,
    required this.nets,
    required this.scanning,
    required this.onScan,
    required this.empty,
    required this.onConnect,
    this.scanErr,
    this.note,
    this.using,
    this.phone,
    this.failed,
    this.busy = false,
  });
  @override
  State<WifiPick> createState() => _WifiPickState();
}

class _WifiPickState extends State<WifiPick> {
  /// 看得见密码；是点开的（马上弹键盘），不是一进来就开着的
  bool _show = false, _tapped = false;
  String? _bad;

  WifiDraft get _d => widget.draft;

  void _open(String? ssid) {
    _d.open = ssid;
    _d.pw.clear();
    _bad = null;
    _tapped = true;
  }

  /// 照它那边的规矩（studio/net.py）：名字 1–32 字节；密码 8–63 个字符，或者 64 位十六进制
  static String? _check(String ssid, String psk, {required bool emptyOk}) {
    if (utf8.encode(ssid).length > 32) return 'WiFi 名字太长了';
    if (psk.isEmpty) return emptyOk ? null : '要输密码';
    if (psk.length < 8) return '密码至少 8 位';
    if (psk.length > 63 && !RegExp(r'^[0-9a-fA-F]{64}$').hasMatch(psk)) return '密码太长了';
    return null;
  }

  void _go(String ssid, WifiNet? n) {
    final open = n?.open ?? false;
    final psk = open ? '' : _d.pw.text;
    // 手动输入的不知道有没有密码；它存过的也要再输一遍（它不会用自己记着的）
    final bad = _check(ssid, psk, emptyOk: open || n == null);
    setState(() => _bad = bad);
    if (bad != null) return;
    FocusScope.of(context).unfocus();
    widget.onConnect(ssid, psk);
  }

  Future<void> _type() async {
    final c = TextEditingController();
    final v = await showDialog<String>(
      context: context,
      builder: (d) => TypeDialog(
        title: '手动输入 WiFi 名',
        lead: const [
          Text('名字分大小写，隐藏的 WiFi 连不了', style: tBody),
          SizedBox(height: 12),
        ],
        field: TextField(
          controller: c,
          autofocus: true,
          onSubmitted: (v) => Navigator.pop(d, v),
          decoration: const InputDecoration(hintText: 'WiFi 名'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(d, c.text), child: const Text('好')),
        ],
      ),
    );
    final ssid = v?.trim() ?? '';
    if (ssid.isEmpty || !mounted) return;
    setState(() {
      _open(ssid);
      _d.typed = widget.nets?.any((n) => n.ssid == ssid) == true ? null : ssid;
    });
  }

  @override
  Widget build(BuildContext context) {
    final failed = widget.failed;
    final first = widget.scanning && widget.nets == null; // 第一次还没找完：先别说「没看到」
    final rows = [
      if (_d.typed != null) _row(_d.typed!, null),
      for (final n in widget.nets ?? const <WifiNet>[]) _row(n.ssid, n),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (failed != null && failed.$1 != _d.open) noteCard('没连上「${wifiName(failed.$1)}」：${failed.$2}', warn: true),
        SectionTitle(
          '附近的 WiFi',
          trailing: widget.scanning
              ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
              : (widget.onScan == null ? null : LinkText('重新找', onTap: widget.busy ? () {} : widget.onScan!)),
        ),
        if (rows.isNotEmpty && widget.scanErr != null) noteCard(widget.scanErr!, warn: true),
        if (rows.isNotEmpty)
          QGroup(rows)
        else
          QCard(
            child: Text(
              widget.scanErr ?? (widget.nets == null || widget.scanning ? '正在找…' : widget.empty),
              style: tBody,
            ),
          ),
        if (widget.note != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 8, 4, 0),
            child: Text(widget.note!, style: tSmall),
          ),
        if (!first)
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 6, 4, 0),
            child: Wrap(
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 8,
              children: [
                const Text('没看到你的 WiFi？它只能连 2.4G 的', style: tSmall),
                LinkText('手动输入 ›', onTap: widget.busy ? () {} : _type),
              ],
            ),
          ),
      ],
    );
  }

  /// 一行 WiFi，点一下在下面输密码，再点收起。n == null 是手动输入的
  Widget _row(String ssid, WifiNet? n) {
    final open = _d.open == ssid;
    final sig = n?.signal ?? 100;
    final notes = [
      if (ssid == widget.using) '正在用' else if (n?.saved == true) '存过',
      if (ssid == widget.phone) '手机连着',
      if (n?.open == true) '不用密码',
      if (sig < 35) '信号弱',
    ].join(' · ');
    return Column(
      children: [
        Semantics(
          button: true,
          expanded: open,
          child: InkWell(
            onTap: widget.busy ? null : () => setState(() => _open(open ? null : ssid)),
            child: Ink(
              color: open ? Q.accentSofter : null,
              child: ConstrainedBox(
                constraints: const BoxConstraints(minHeight: 56),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 8, 12, 8),
                  child: Row(
                    children: [
                      Icon(
                        sig >= 60 ? Icons.wifi : (sig >= 35 ? Icons.wifi_2_bar : Icons.wifi_1_bar),
                        size: 20,
                        color: sig >= 35 ? Q.ink : Q.ink3,
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            // 两个 WiFi 常常只差最后几个字：放不下就缩小，不截掉
                            FittedBox(
                              fit: BoxFit.scaleDown,
                              alignment: Alignment.centerLeft,
                              child: Text(ssid, maxLines: 1, softWrap: false, style: tItem),
                            ),
                            if (notes.isNotEmpty) Text(notes, style: tSmall),
                          ],
                        ),
                      ),
                      const SizedBox(width: 8),
                      Icon(open ? Icons.expand_less : Icons.expand_more, color: Q.ink3),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
        if (open) _password(ssid, n),
      ],
    );
  }

  Widget _password(String ssid, WifiNet? n) {
    final failed = widget.failed;
    final why = _bad ?? (failed?.$1 == ssid ? failed!.$2 : null);
    const warn = TextStyle(color: Q.warnInk, height: 1.45);
    return Container(
      color: Q.accentSofter,
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: n?.security == 'enterprise'
            ? const [Text('这个要用账号登录，它连不了，换一个', style: warn)]
            : [
                if (n?.open != true) ...[
                  TextField(
                    controller: _d.pw,
                    autofocus: _tapped,
                    obscureText: !_show,
                    enabled: !widget.busy,
                    textInputAction: TextInputAction.go,
                    // 键盘出来时，下面的「连接」也要露出来
                    scrollPadding: const EdgeInsets.only(bottom: 120),
                    onSubmitted: (_) => _go(ssid, n),
                    onChanged: (_) {
                      if (_bad != null) setState(() => _bad = null);
                    },
                    decoration: InputDecoration(
                      hintText: n == null ? 'WiFi 密码（没有就空着）' : (n.saved ? 'WiFi 密码（存过的也要再输）' : 'WiFi 密码'),
                      errorText: why?.startsWith('密码') == true ? why : null,
                      errorMaxLines: 3,
                      suffixIcon: IconButton(
                        tooltip: _show ? '不显示密码' : '显示密码',
                        icon: Icon(_show ? Icons.visibility_off : Icons.visibility),
                        onPressed: () => setState(() => _show = !_show),
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                ],
                if (why != null && (n?.open == true || !why.startsWith('密码'))) ...[Text(why, style: warn), const SizedBox(height: 10)],
                QButton('连接', height: 48, busy: widget.busy, onTap: () => _go(ssid, n)),
                if (widget.busy)
                  const Padding(
                    padding: EdgeInsets.only(top: 8),
                    child: Text('手机别走远，最多等 1 分钟', textAlign: TextAlign.center, style: tSmall),
                  ),
              ],
      ),
    );
  }
}

// ============================================================================
/// 让它连上家里的 WiFi
class PairWifi extends StatefulWidget {
  /// true：第一次用，连好进首页；false：平时来换 WiFi，连好就回刚才那一页
  final bool onboarding;

  /// 先点开哪一个（比如「让它换到手机这个 WiFi」）
  final String? preselect;
  const PairWifi({super.key, this.onboarding = true, this.preselect});
  @override
  State<PairWifi> createState() => _PairWifiState();
}

class _PairWifiState extends State<PairWifi> {
  final _draft = WifiDraft();
  List<WifiNet>? _nets;
  String? _scanErr;
  (String, String)? _failed;
  bool _linked = false, _scanning = false, _sending = false;

  /// 它连上了这个，但是手机还连不到它
  String? _apart;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final r = robotOf(context);
    // 一连上它就自己找一遍
    if (r.bleConnected && !_linked) _soon(_scan);
    _linked = r.bleConnected;
    // 手机也连到同一个 WiFi 了：不用再点，接着走
    if (_apart != null && r.reachable == true && (ModalRoute.of(context)?.isCurrent ?? true)) {
      _apart = null;
      _soon(_done);
    }
  }

  @override
  void dispose() {
    _draft.pw.dispose();
    super.dispose();
  }

  void _soon(VoidCallback f) => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (mounted) f();
  });

  Future<void> _scan() async {
    if (_scanning || _sending) return;
    final r = RobotScope.read(context);
    setState(() {
      _scanning = true;
      _scanErr = null;
    });
    try {
      final n = await r.wifiScan();
      if (!mounted) return;
      _nets = n;
      // 手机现在连着的那个，多半就是要选的。第一次用、它已经连着一个时不点开：上面有「就用这个」
      final now = r.robotOnWifi ? r.robotSsid : null;
      if (now == null || !widget.onboarding) {
        _draft.open ??= [
          widget.preselect,
          r.phoneSsid,
        ].where((s) => s != null && s != now && n.any((e) => e.ssid == s)).firstOrNull;
      }
    } catch (e) {
      _scanErr = isMoot(e) ? null : describe(e);
    }
    if (mounted) setState(() => _scanning = false);
  }

  Future<void> _send(String ssid, String psk) async {
    final r = RobotScope.read(context);
    setState(() {
      _sending = true;
      _failed = null;
    });
    try {
      await r.wifiConnect(ssid, psk);
    } catch (e) {
      final why = isMoot(e) ? null : describe(e);
      if (!mounted) {
        // 没等它连完就走开了：弹一下
        if (why != null) r.toast('没连上「${wifiName(ssid)}」：$why', bad: true);
        return;
      }
      setState(() {
        _sending = false;
        _failed = why == null ? null : (ssid, why);
      });
      return;
    }
    // 从手机连得到它吗（访客网络、路由器隔离设备时连不到）
    for (var i = 0; i < 4; i++) {
      await r.checkReach();
      if (!mounted) return;
      if (r.reachable == true) {
        r.toast('它连上「${wifiName(ssid)}」了');
        setState(() => _sending = false);
        return _done();
      }
      await Future<void>.delayed(const Duration(seconds: 2));
      if (!mounted) return;
    }
    setState(() {
      _sending = false;
      _apart = ssid;
    });
  }

  /// 连好了（或者先跳过）：第一次用进首页，平时回刚才那一页
  Future<void> _done() async {
    if (widget.onboarding) return finishSetup(context);
    await Navigator.of(context).maybePop();
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final now = r.robotOnWifi ? r.robotSsid : null;
    return _page(
      context,
      step: widget.onboarding ? 1 : null,
      title: '让它连上家里的 WiFi',
      children: [
        if (_apart != null) ...[
          const SizedBox(height: 4),
          Text('它连上「${wifiName(r.robotSsid ?? _apart!)}」了', style: tItem.copyWith(color: Q.okInk)),
          const SizedBox(height: 12),
          const NetWarnCard(force: true),
          const SizedBox(height: 6),
          QButton.soft(widget.onboarding ? '知道了，下一步' : '知道了', onTap: _done),
        ] else ...[
          // WiFi 连着也不行：选好了、输了密码才被它拒绝，不如先说
          if (!r.bleConnected && !_sending)
            r.link == DuckLink.connecting || r.bleConnecting
                ? noteCard(r.anyLink ? '正在用蓝牙连…' : '正在连…', warn: true)
                : fixBar(r.connectError ?? (r.anyLink ? '换 WiFi 要用蓝牙，手机拿到它旁边' : '先连上它'), '连接', () => connectBle(context))
          else ...[
            if (widget.onboarding && now != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: QCard(
                  color: Q.okSoft,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('它已经连着「${wifiName(now)}」', style: tItem.copyWith(color: Q.okInk)),
                      const SizedBox(height: 10),
                      QButton('就用这个', height: 46, onTap: _sending ? null : _done),
                    ],
                  ),
                ),
              ),
            WifiPick(
              draft: _draft,
              nets: _nets,
              scanning: _scanning,
              scanErr: _scanErr,
              onScan: _scan,
              empty: '没找到 WiFi。把它拿近路由器，再点「重新找」。',
              using: now,
              phone: r.phoneSsid,
              failed: _failed,
              busy: _sending,
              onConnect: _send,
            ),
          ],
          const SizedBox(height: 10),
          if (!_sending)
            Center(
              child: LinkText('连不上？换个办法 ›', onTap: () => push(context, PairWaysPage(onboarding: widget.onboarding))),
            ),
          if (widget.onboarding) Center(child: LinkText('先跳过 ›', onTap: _done)),
        ],
      ],
    );
  }
}

/// 圆底上的鸭子：正在找、正在连时外面一圈圈扩散，连上了右下角打个勾
class ScanRings extends StatefulWidget {
  final double size;
  final bool scanning, done;
  const ScanRings({super.key, this.size = 210, required this.scanning, this.done = false});
  @override
  State<ScanRings> createState() => _ScanRingsState();
}

class _ScanRingsState extends State<ScanRings> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1600),
  );

  void _sync() {
    if (widget.scanning && !MediaQuery.disableAnimationsOf(context)) {
      if (!_c.isAnimating) _c.repeat();
    } else {
      _c.stop();
      _c.value = 0;
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _sync();
  }

  @override
  void didUpdateWidget(ScanRings old) {
    super.didUpdateWidget(old);
    _sync();
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  Widget _ring(double phase) {
    final still = MediaQuery.disableAnimationsOf(context);
    return AnimatedBuilder(
      animation: _c,
      builder: (context, _) {
        if (!widget.scanning) return const SizedBox.shrink();
        final t = (_c.value + phase) % 1.0;
        final e = Curves.easeOut.transform(t);
        return Opacity(
          opacity: still ? 0.4 : 0.8 * (1 - e),
          child: Transform.scale(
            scale: still ? 1.0 : 0.72 + 0.53 * e,
            child: Container(
              width: widget.size,
              height: widget.size,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                border: Border.all(color: Q.accent, width: 2),
              ),
            ),
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.size;
    return SizedBox(
      // 圈最大扩到 1.25 倍，地方留够，不压到标题
      width: s * 1.25,
      height: s * 1.25,
      child: Stack(
        alignment: Alignment.center,
        children: [
          _ring(0),
          _ring(0.67),
          _ring(0.34),
          RobotPic(size: s * 0.72, img: 'sitstand'),
          if (widget.done)
            Positioned(
              right: s * 0.255,
              bottom: s * 0.255,
              child: Container(
                width: s * 0.23,
                height: s * 0.23,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: Q.ok,
                  border: Border.all(color: Q.bg, width: 4),
                ),
                child: Icon(Icons.check, size: s * 0.105, color: Colors.white),
              ),
            ),
        ],
      ),
    );
  }
}
