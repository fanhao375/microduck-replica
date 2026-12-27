import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import '../robot/updates.dart';
import 'duck_settings.dart';
import 'ducks.dart';
import 'me_hw2_net.dart';
import 'me_hw_battery.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'me_update.dart';
import 'pair_ways.dart';
import 'theme.dart';
import 'todo.dart';
import 'widgets.dart';

/// 设备页（点头像进来）：现在这一只。最上面是它的名字、连没连上、换一只；
/// 下面是它的电池、WiFi、手柄、软件更新和设置。没连上时只有一个「连接」
class DuckPage extends StatefulWidget {
  const DuckPage({super.key});
  @override
  State<DuckPage> createState() => _DuckPageState();
}

class _DuckPageState extends State<DuckPage> {
  /// 给哪一只读过更新情况（[Robot.duckNo]）：打开这页读一次，换了一只、刚登录好再读
  int? _readFor;
  bool _newVersion = false, _broken = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final r = robotOf(context);
    if (ModalRoute.of(context)?.isCurrent ?? true) TodoSeen.of(r).mark(r);
    if (!r.studioReady || _readFor == r.duckNo) return;
    _readFor = r.duckNo;
    _newVersion = _broken = false;
    _readUpdate(r);
  }

  /// 只看它存着的那一份：不叫它去查，也不下载。读不到就当没有，不打扰人
  Future<void> _readUpdate(Robot r) async {
    if (r.studio.known('/api/updates') == false) return;
    final no = r.duckNo;
    try {
      final v = UpdateView(await r.studioApi('/api/updates'));
      if (!mounted || no != r.duckNo) return;
      setState(() {
        _newVersion = v.newVersion != null;
        _broken = v.nativeStuck;
      });
    } catch (_) {}
  }

  Future<void> _openUpdate(Robot r) async {
    if (!await signIn(context) || !mounted) return;
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const UpdatePage()));
    if (mounted && r.studioReady) _readUpdate(r); // 可能刚更新完
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    if (r.current == null) {
      return SubPage(
        title: '',
        children: [
          const Center(child: Opacity(opacity: 0.45, child: RobotPic())),
          const SizedBox(height: 16),
          const Text('还没有鸭子', style: tH2, textAlign: TextAlign.center),
          const SizedBox(height: 20),
          QButton('加一只', onTap: () => openAddDuck(context)),
        ],
      );
    }
    final rest = _shown(r) ? _panel(r) : _offline(r);
    if (!_land(context)) return SubPage(title: '', children: [const _Who(), const _Others(), ...rest]);
    // 横屏：左边是哪一只，右边是它的几样东西，还是一屏看完
    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(gradient: Q.pageGradient),
        child: SafeArea(
          child: Row(
            children: [
              Expanded(
                flex: 2,
                child: ListView(
                  padding: const EdgeInsets.fromLTRB(16, 8, 0, 16),
                  children: const [Align(alignment: Alignment.centerLeft, child: BackPill()), _Who(), _Others()],
                ),
              ),
              Expanded(
                flex: 3,
                child: Center(
                  child: ListView(shrinkWrap: true, padding: const EdgeInsets.fromLTRB(20, 0, 16, 12), children: rest),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// 连着：先是最要紧的一件事，再是它的几样东西
  List<Widget> _panel(Robot r) {
    final gap = SizedBox(height: _land(context) ? 8 : 12); // 横屏矮，挤一挤才放得下
    final pct = r.batteryPct, low = batteryBarColor(batteryInfo(r), pct);
    final net = netBrief(r);
    final pad = r.pad, padOn = pad?['connected'] == true, noStop = padOn && pad?['estop_ok'] == false;
    return [
      const _Alert(),
      gap,
      QGroup([
        _Item(
          batteryIcon(pct),
          '电池',
          pct == null ? null : '${pct.round()}%',
          color: low == Q.ok ? null : low,
          onTap: () => pct == null ? pushSignedIn(context, const BatteryPage()) : push(context, const BatteryPage()),
        ),
        _Item(
          Icons.wifi,
          'WiFi',
          net?.text,
          color: net?.warn == true ? Q.orange : null,
          onTap: () => push(context, const NetPage()),
        ),
        _Item(
          Icons.sports_esports_outlined,
          '手柄',
          pad == null || pad['known'] == false ? null : (noStop ? '急停不管用' : (padOn ? '已连上' : '没连上')),
          color: noStop ? Q.danger : null,
          onTap: () => push(context, const PadPage()),
        ),
        _Item(
          Icons.system_update_alt,
          '软件更新',
          _broken ? '没装完' : (_newVersion ? '有新版' : null),
          color: _broken ? Q.danger : (_newVersion ? Q.orange : null),
          dot: _newVersion && !_broken,
          onTap: () => _openUpdate(r),
        ),
      ]),
      gap,
      QGroup([
        _Item(
          Icons.settings_outlined,
          '设置',
          webPasswordSet(r) == false ? '没设密码' : null,
          color: webPasswordSet(r) == false ? Q.orange : null,
          onTap: () => push(context, const DuckSettingsPage()),
        ),
      ]),
    ];
  }

  List<Widget> _offline(Robot r) {
    final l = r.link, busy = l == DuckLink.connecting;
    final down = l == DuckLink.poweringOff || l == DuckLink.poweredOff;
    final say = r.pairing
        ? '手机弹出「配对」时，点「配对」'
        : (busy ? null : r.connectError ?? (down || r.hungUp ? null : '看看它的灯在不在闪。连着别的手机，先关那台的蓝牙。'));
    return [
      if (down) ...[
        const SizedBox(height: 14),
        const QCard(
          color: Q.warnSoft,
          child: Center(
            child: Text('灯灭了再断电', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: Q.warnInk)),
          ),
        ),
      ],
      const SizedBox(height: 20),
      if (l != DuckLink.poweringOff) QButton('连接', busy: busy, onTap: () => connectDuck(context)),
      if (say != null)
        Padding(
          padding: const EdgeInsets.only(top: 14),
          child: Text(say, style: tBody, textAlign: TextAlign.center),
        ),
      if (!down) ...[
        const SizedBox(height: 6),
        Center(child: LinkText('连不上？换个办法 ›', onTap: () => push(context, const PairWaysPage()))),
        // 手柄直接连它，手机没连上也在用
        Center(child: LinkText('手柄每个键做什么 ›', onTap: () => push(context, const PadKeyTablePage()))),
      ],
    ];
  }
}

/// 照连着的样子写：连着，或者只差登录
bool _shown(Robot r) => r.link != DuckLink.poweringOff && (r.anyLink || r.link == DuckLink.login);

bool _land(BuildContext context) => MediaQuery.orientationOf(context) == Orientation.landscape;

/// 屏幕矮的小手机：图放左边，省出高度
bool _short(BuildContext context) => !_land(context) && MediaQuery.sizeOf(context).height < 760;

/// 是哪一只：图、名字、连没连上。让它叫一声，就知道是身边的哪一只
class _Who extends StatelessWidget {
  const _Who();
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final k = r.current!;
    final on = _shown(r);
    // 蓝牙叫不了的那几只也变灰
    final can = r.controlOpen || r.studioReady || (r.bleConnected && !r.bleRefused.contains('robot.sound'));
    final state = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const LinkDot(size: 9),
        const SizedBox(width: 7),
        Flexible(
          child: Text(
            r.connText,
            style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: Q.inkm),
          ),
        ),
      ],
    );
    Widget pic(double size) => Opacity(opacity: on ? 1 : 0.45, child: RobotPic(size: size));
    final chirp = QButton.light(
      '叫一声',
      icon: Icons.volume_up_outlined,
      height: 40,
      shrink: true,
      onTap: can ? () => r.sound('chirp', '叫一声') : null,
    );
    final keys = Row(
      children: [
        Expanded(child: chirp),
        const SizedBox(width: 10),
        Expanded(
          child: QButton('断开连接', height: 40, bg: Q.card, fg: Q.dangerInk, shrink: true, onTap: () => hangUpDuck(context)),
        ),
      ],
    );
    if (_short(context)) {
      return Row(
        children: [
          pic(84),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                DuckName(k.tail, size: 24),
                DuckIp(r.ipLine(k)),
                const SizedBox(height: 4),
                state,
                if (on) ...[const SizedBox(height: 8), keys],
              ],
            ),
          ),
        ],
      );
    }
    final land = _land(context);
    return Column(
      children: [
        pic(land ? 112 : 140),
        const SizedBox(height: 8),
        DuckName(k.tail, size: land ? 24 : 28),
        DuckIp(r.ipLine(k), size: land ? 15 : 16),
        const SizedBox(height: 6),
        state,
        if (on) ...[SizedBox(height: land ? 8 : 12), keys],
      ],
    );
  }
}

/// 换一只：手机里记着的其他几只，点一下就换过去
class _Others extends StatelessWidget {
  const _Others();
  @override
  Widget build(BuildContext context) {
    final list = robotOf(context).others;
    if (list.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: Wrap(
        alignment: _short(context) ? WrapAlignment.start : WrapAlignment.center,
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 8,
        runSpacing: 8,
        children: [
          const Text('换一只', style: tSmall),
          for (final k in list.take(3)) _Chip(k.tail ?? k.addr ?? 'microduck', avatar: true, onTap: () => switchDuck(context, k)),
          if (list.length > 3) _Chip('全部 ›', onTap: () => goTab(context, HomeTab.mine)),
        ],
      ),
    );
  }
}

class _Chip extends StatelessWidget {
  final String text;
  final bool avatar;
  final VoidCallback onTap;
  const _Chip(this.text, {this.avatar = false, required this.onTap});
  @override
  Widget build(BuildContext context) => Material(
    color: Q.card,
    shape: const StadiumBorder(side: BorderSide(color: Q.line)),
    child: InkWell(
      customBorder: const StadiumBorder(),
      onTap: onTap,
      child: Padding(
        padding: EdgeInsets.fromLTRB(avatar ? 5 : 14, 5, 13, 5),
        child: SizedBox(
          height: 30,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (avatar) ...[const DuckAvatar(size: 30), const SizedBox(width: 7)],
              Flexible(
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text(text, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
                ),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

/// 最多一张：没登录先登录；不然就是最要紧的那件事，别的点开看
class _Alert extends StatelessWidget {
  const _Alert();
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    if (r.studio.status == 'login') {
      return fixBar('登录后才能用语音、聊天和更新', '去登录', () => signIn(context));
    }
    final list = todosOf(r);
    if (list.isEmpty) return const SizedBox.shrink();
    final t = list.first, more = list.length - 1;
    final go = more > 0 ? () => push(context, const TodoPage()) : (t.go == null ? null : () => t.go!(context));
    return Padding(
      padding: EdgeInsets.only(top: _land(context) ? 0 : 12),
      child: QCard(
        color: t.bg,
        padding: const EdgeInsets.fromLTRB(16, 14, 10, 14),
        onTap: go,
        child: Row(
          children: [
            Expanded(child: TodoText(t, brief: more > 0)),
            if (more > 0)
              Padding(
                padding: const EdgeInsets.only(left: 12),
                child: Text('还有 $more 件', style: TextStyle(fontSize: 13, color: t.ink)),
              ),
            if (go != null) Icon(Icons.chevron_right, color: t.ink),
          ],
        ),
      ),
    );
  }
}

/// 一样东西一行：左边是什么，右边是它现在怎么样。WiFi 名字长，右边可以折行
class _Item extends StatelessWidget {
  final IconData icon;
  final String title;
  final String? value;
  final Color? color;
  final bool dot;
  final VoidCallback onTap;
  const _Item(this.icon, this.title, this.value, {this.color, this.dot = false, required this.onTap});
  @override
  Widget build(BuildContext context) => QRow(
    icon: icon,
    title: title,
    onTap: onTap,
    trailing: Expanded(
      flex: 2,
      child: Row(
        mainAxisAlignment: MainAxisAlignment.end,
        children: [
          if (dot) ...[
            Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
            const SizedBox(width: 6),
          ],
          if (value != null)
            Flexible(
              child: Text(
                value!,
                textAlign: TextAlign.end,
                style: TextStyle(fontSize: 14, color: color ?? Q.ink2, fontWeight: color == null ? null : FontWeight.w600),
              ),
            ),
          const Icon(Icons.chevron_right, color: Q.ink3),
        ],
      ),
    ),
  );
}
