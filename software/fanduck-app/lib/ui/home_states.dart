import 'dart:async';

import 'package:app_settings/app_settings.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart' show BleStatus;
import 'package:material_ui/material_ui.dart';

import '../robot/calib_save.dart';
import '../robot/calib_zero.dart';
import '../robot/errors.dart';
import '../robot/robot.dart';
import 'ducks.dart';
import 'home_power.dart';
import 'me_hw_common.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart' show openDesktopStudio;
import 'net_warn.dart';
import 'pair.dart';
import 'q_icons.dart';
import 'theme.dart';
import 'todo.dart';
import 'widgets.dart';

// 遥控页（竖屏、横屏一样）跟着它现在的样子变的几处：顶栏下面的提醒、该怎么办的那一句、哪些键点不动、
// 姿态键、画面关着时的面板。只读 Robot 现有的状态，发指令的只有「站立锁定」「开始走路」两个键（用户点了才发）。

// ---------------------------------------------------------------------------
// 哪些键点不动

/// 没连上、正在关机：姿态键、「动作」、「走路 / 头」都变淡
bool homeDimmed(Robot r) => !r.anyLink || r.poweringOff;

/// 连着也开不了它：正在调舵机，或者它自己停了。这时按键和摇杆都变淡，推了没反应才不奇怪
bool cantDrive(Robot r) => homeDimmed(r) || const {'servo_session', 'absent'}.contains(r.posture);

/// 摇杆要走 WiFi：只连着蓝牙、还没登录时推了也没用
bool sticksDimmed(Robot r) => r.link != DuckLink.on;

/// 一直包在外面（不随状态增删这一层，里面摇杆的状态不会丢），[off] 时变淡并且不收触摸
class HomeDim extends StatelessWidget {
  final bool off;
  final Widget child;
  const HomeDim({super.key, required this.off, required this.child});
  @override
  Widget build(BuildContext context) => IgnorePointer(
    ignoring: off,
    child: Opacity(opacity: off ? 0.45 : 1, child: child),
  );
}

// ---------------------------------------------------------------------------
// 断开以后它还会不会自己走

/// 开着跟随、追激光、踢球、自由活动时，没人连着它也照样走。这几样断开以后就读不到了，
/// 所以连着的时候一直记着最后一次读到的；读不到的时候不改。
class RoamWatch {
  final Robot _r;
  int? _duck;
  bool _byPad = false, _byGame = false;

  /// 断开以前最后看到的：它软着，或者坐着
  bool wasDown = false;

  RoamWatch(this._r) {
    _look();
    _r.addListener(_look);
  }

  static RoamWatch of(Robot r) => r.ext<RoamWatch>((r) => RoamWatch(r));

  /// 最后一次知道的：它开着会自己走的玩法
  bool get on => _byPad || _byGame;

  void _look() {
    // 换了一只，或者它关机了：前面记的不算
    if (_duck != _r.duckNo || _r.poweredOff) {
      _duck = _r.duckNo;
      _byPad = _byGame = wasDown = false;
    }
    if (_r.posture != null) wasDown = homeDown(_r);
    final modes = mapOf(mapOf(freshPad(_r)?['motion'])?['mode_states']);
    if (modes != null) _byPad = const ['follow', 'laser_track', 'autonomous'].any((k) => modes[k] == true);
    final games = _r.gameOn;
    if (games != null) {
      _byGame = games.containsValue(true);
    } else if (_r.controlOpen) {
      // 玩法也可能是用手柄、电脑打开的：每次连上读一次
      scheduleMicrotask(_r.readGamesIfUnknown);
    }
  }
}

/// 会自己走的玩法（laser / soccer / follow / autonomous）现在开没开，不知道是 null。手柄、电脑也能开关它们，
/// 所以看它每秒报的那份；刚在 App 里点过的几秒，先看 App 自己记的
bool? modeOn(Robot r, String key) {
  final mine = r.gameOn?[key];
  final said = mapOf(mapOf(freshPad(r)?['motion'])?['mode_states'])?[key == 'laser' ? 'laser_track' : key];
  return said is bool && !(mine != null && r.gameJustSet(key)) ? said : mine;
}

/// 现在开着哪些会自己走的玩法：叫法照功能页
Map<String, String> modesOn(Robot r) => {
  for (final e in const {'follow': '跟随', ...Robot.gameNames}.entries)
    if (modeOn(r, e.key) == true) e.key: e.value,
};

// ---------------------------------------------------------------------------
// 顶栏下面的提醒

const _svgWarn =
    '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/></svg>';

const _svgTarget =
    '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/></svg>';

/// 手机和它不在同一个 WiFi 的那张卡片现在开着
bool netCardUp(Robot r) => r.link == DuckLink.bleOnly && r.netMismatch && !r.mismatchDismissed;

/// 遥控页的提醒，一次只出最急的一条：没连上 → 手机和它不在同一个 WiFi → 舵机没反应 → 标定没做完。
/// 没轮到的在它的设备页里都有。都好的时候什么都不画
class HomeAlert extends StatelessWidget {
  /// 横屏：不占满一行，排在两个摇杆上面正中间
  final bool landscape;
  const HomeAlert({super.key, this.landscape = false});

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final bar = _pick(context, r);
    if (bar == null) return const SizedBox.shrink();
    if (!landscape) return bar;
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      // 卡片宽一点，三个键排得进一行，就矮一些
      child: SizedBox(width: bar is NetWarnCard ? 820 : 560, child: bar),
    );
  }

  Widget? _pick(BuildContext context, Robot r) {
    if (r.poweringOff) return null;
    final link = _link(context, r);
    if (link != null) return link;
    if (netCardUp(r)) return const NetWarnCard();
    final servo = servoTrouble(r);
    if (servo != null) {
      return _Bar(
        '$servo，先别让它走',
        icon: _svgWarn,
        bg: Q.warnSoft,
        keys: [('去看', () => openCalib(context, CalibTab.servo))],
      );
    }
    if (calibUnfinished(r)) {
      return _Bar(
        '标定没做完，还不能走',
        icon: _svgTarget,
        bg: Q.accentSoft,
        keys: [('去看', () => openCalib(context))],
      );
    }
    return null;
  }

  /// 还没连上时该做的下一步。现在怎么了写在名字下面，这里不重复；能遥控了是 null
  Widget? _link(BuildContext context, Robot r) {
    final roam = RoamWatch.of(r).on;
    final why = r.connectError;
    final other = [if (r.others.isNotEmpty) (_swap, () => openDuck(context))];
    (String, VoidCallback) go(String t) => (t, () => connectDuck(context));
    // 它还在自己走：这句一直在上面，该做的下一步写成下面的小字
    Widget bar(String say, List<(String, VoidCallback)> keys, {bool tall = false}) => roam
        ? _Bar(_roaming, more: say, bg: Q.danger, keys: keys, tall: tall)
        : _Bar(say, keys: keys, tall: tall);
    switch (r.link) {
      case DuckLink.none:
        return _Bar('先加一只鸭子', keys: [('加一只', () => openAddDuck(context))]);
      case DuckLink.connecting:
        if (r.anyLink) return roam ? _walks : null; // 蓝牙已经通了，还在连 WiFi：能用的键已经亮了
        if (r.pairing) return bar('手机弹出「配对」时，点「配对」', other);
        if (roam) return _Bar(_roaming, bg: Q.danger, keys: other);
        return _Bar(
          r.current?.ipOnly == true || r.bleStatus == BleStatus.poweredOff ? '手机和它要连同一个 WiFi' : '手机离它近一点',
          keys: other,
        );
      case DuckLink.off || DuckLink.lost || DuckLink.poweredOff:
        if (why != null) {
          // 手机这边要先打开、先允许的：键直接带过去。蓝牙打开以后，键自己变回「再试」
          final off = r.bleStatus == BleStatus.poweredOff && why == describe(QError('ble_off'));
          final deny = why == describe(QError('permission_forever'));
          return bar(off ? '手机蓝牙没开' : why, [
            ...other,
            if (off)
              ('打开蓝牙', () => AppSettings.openAppSettings(type: AppSettingsType.bluetooth))
            else if (deny)
              ('去设置', () => AppSettings.openAppSettings())
            else
              go('再试'),
          ], tall: !landscape && why.length > 22);
        }
        if (roam) return _Bar(_roaming, bg: Q.danger, keys: [go('重新连接')]);
        return switch (r.link) {
          DuckLink.off => _Bar(r.hungUp ? '已断开连接' : '先打开它的电源', keys: [...other, go('连接')]),
          // 本来就软着、坐着的，断开以后不会站起来
          DuckLink.lost => _Bar(RoamWatch.of(r).wasDown ? '手机离它近一点' : '它会自己停下站好', keys: [go('重新连接')]),
          _ => _Bar('灯灭了再断电', keys: [go('连接')]),
        };
      case DuckLink.login:
        // 画面右上角就有「开画面」，这里不再放一个
        return bar(homeCamOff(r) ? '开画面或登录后才能遥控' : '登录后才能遥控', [('去登录', () => signIn(context))]);
      case DuckLink.bleOnly:
        if (roam) return _walks; // 这时卸不了力：先说怎么让它停
        if (r.netStatus != null && !r.robotOnWifi) {
          return _Bar('它还没连 WiFi，推不了摇杆', keys: [('去连', () => push(context, const PairWifi(onboarding: false)))]);
        }
        if (homeCamOff(r) && r.reachable != false) return const _Bar('开了画面才能推摇杆', keys: []);
        return null;
      case DuckLink.on || DuckLink.poweringOff:
        return null;
    }
  }

  static const _roaming = '它还在自己走，快去看着它';
  static const _walks = _Bar('它会自己走，看好它', more: '要它停，点「站立锁定」', icon: _svgWarn, bg: Q.warnSoft, keys: []);
}

const _swap = '换一只';

/// 一条提醒：一句话、最多两个键（最该点的在最右边）。黑底是没连上，红底是它自己在走，黄底是它身上有毛病
class _Bar extends StatelessWidget {
  final String text;

  /// 下面再补一句小字
  final String? more;

  /// 黄底的那几条前面有个小图标
  final String? icon;
  final Color bg;
  final List<(String, VoidCallback)> keys;

  /// 字长（没连上的原因）：键放到下面一行，字占满整条
  final bool tall;
  const _Bar(this.text, {required this.keys, this.more, this.icon, this.bg = Q.solid, this.tall = false});

  @override
  Widget build(BuildContext context) {
    final light = icon != null;
    final fg = light ? Q.warnInk : Colors.white;
    final words = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          text,
          style: TextStyle(color: fg, fontWeight: FontWeight.w700, fontSize: 14.5, height: 1.4),
        ),
        if (more != null)
          Text(more!, style: TextStyle(color: fg.withValues(alpha: 0.85), fontSize: 12.5, height: 1.4)),
      ],
    );
    final row = [
      for (final (t, f) in keys) ...[
        const SizedBox(width: 8),
        ConstrainedBox(
          constraints: const BoxConstraints(minWidth: 76),
          child: QButton(
            t,
            height: 42,
            expand: false,
            bg: t == _swap ? Colors.white.withValues(alpha: 0.18) : Q.card,
            fg: t == _swap ? Colors.white : Q.ink,
            onTap: f,
          ),
        ),
      ],
    ];
    return Semantics(
      container: true,
      liveRegion: true,
      child: Container(
        margin: const EdgeInsets.only(bottom: 10),
        padding: EdgeInsets.fromLTRB(light ? 14 : 16, tall ? 12 : 8, 8, 8),
        constraints: const BoxConstraints(minHeight: 58),
        decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(18)),
        child: tall
            ? Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(padding: const EdgeInsets.only(right: 8), child: words),
                  const SizedBox(height: 8),
                  Row(mainAxisAlignment: MainAxisAlignment.end, children: row),
                ],
              )
            : Row(
                children: [
                  if (light) ...[QIcon(icon!, color: fg, width: 22, height: 22), const SizedBox(width: 10)],
                  Expanded(child: words),
                  ...row,
                ],
              ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// 该怎么办的那一句

/// 主板太烫：竖屏写在名字下面。不烫、没连着是 null。
/// 它自己报了 hot 就用它的（到 80 才算、降到 77 才不算，不会来回跳），没报就按 80 度算
String? homeHeat(Robot r) {
  if (!r.anyLink) return null;
  final c = mapOf(r.studioState?['cpu']);
  if (c?['throttled'] == true) return '主板太烫，歇一会儿';
  final hot = c?['hot'] is bool ? c!['hot'] == true : (r.boardTemp ?? 0) >= 80;
  return hot ? '有点烫，歇一会儿' : null;
}

/// 坐着 / 卸了力（「开始走路」这时不能点）。Studio 报了姿势就只看它；
/// 没有 Studio 才用主程序上次说的坐着 / 没回零位（那两个值可能是旧的，不拿来压过 Studio）。
bool homeDown(Robot r) {
  final p = r.posture;
  if (p != null) return p == 'limp' || p == 'sitting';
  return r.isDown;
}

/// 竖屏写在画面左下、横屏写在顶栏中间：只在走不了的时候说该怎么办，平时是 null。
/// 没连上、舵机没反应、标定没做完在提醒条里，这里不重复
String? homeHint(Robot r) {
  if (r.poweringOff) return '正在关机，先别断电';
  if (!r.anyLink) return null;
  switch (r.posture) {
    case 'servo_session':
      return '正在调舵机，现在遥控不了';
    case 'starting':
      return '它还在启动，稍等';
    case 'absent':
      return '它没反应，先扶住它。一直这样就关电源再开';
  }
  final (now, how) = switch (r.posture) {
    'sitting' => ('坐着呢', '先点「站立锁定」'),
    'limp' => ('已卸力', '点「站立锁定」站起来'),
    // 没有 Studio：只知道主程序说的坐着 / 没回零位
    null when r.seated == true => ('坐着呢', '先点「站立锁定」'),
    null when r.homed == false => ('还没站好', '先点「站立锁定」'),
    _ => (null, null),
  };
  // 上次开了忘了关的：一「开始走路」它就自己走了
  if (now == null && r.posture == 'holding' && servoTrouble(r) == null) {
    final modes = modesOn(r).values;
    if (modes.isNotEmpty) return '开着「${modes.join('、')}」，它会自己走';
  }
  // 有舵机没反应：站起来会摔，不叫人点「站立锁定」
  return now == null || servoTrouble(r) != null ? now : '$now，$how';
}

// ---------------------------------------------------------------------------
// 姿态键

/// 叫它站起来之前。正在保存标定、上次没存好：不让。调过零位还没保存：先问，站起来可能会歪。
/// 倾斜超过 30° 也先问一次（Studio 网页手柄也是这么问的：stand 且 tilt_deg > 30）。
/// 都不用问，或者用户说就这样、托稳了，返回 true。
Future<bool> okToStand(BuildContext context) async {
  final r = RobotScope.read(context);
  if (CalibSaver.of(r).running) {
    r.toast('正在保存，等它重启好', bad: true);
    return false;
  }
  if (CalibSaver.of(r).broken) {
    final go = await askSheet(
      context,
      title: '标定没存好，先别让它站',
      lines: const ['站起来可能会乱动。去电脑版看看。'],
      ok: '打开电脑版',
      okColor: Q.solid,
      cancel: '知道了',
    );
    if (go && context.mounted) unawaited(openDesktopStudio(context));
    return false;
  }
  if (ZeroDesk.of(r).unsaved) {
    final save = await askSheet3(
      context,
      title: '调好的零位还没保存',
      lines: const ['现在站起来可能会歪、会倒。要站就先双手扶住。'],
      ok: '去保存',
      okColor: Q.solid,
      no: '照样站',
    );
    if (save == null || !context.mounted) return false;
    if (save) {
      push(context, const CalibSavePage());
      return false;
    }
  }
  final tilt = r.tiltDeg;
  if (tilt == null || tilt <= 30) return true;
  return askSheet(
    context,
    title: '${r.duckName} 现在是躺着的',
    lines: ['先用手托稳，站起来时腿会突然用力'],
    ok: '托稳了，站起来',
    okColor: Q.accent,
  );
}

/// 这一下可能会让它站起来，要先看能不能站（[okToStand]）。没登录 Studio 时看上次问来的，
/// 问不到、又有零位没保存，也当成会。
bool mayRise(Robot r) {
  final save = CalibSaver.of(r);
  if (r.driving ?? (r.seated == false && r.homed == true)) return false;
  return r.isDown || save.running || save.broken || r.driving == null && ZeroDesk.of(r).unsaved;
}

/// 点了「站立锁定」：要站起来的先看能不能站（[okToStand]）。它在走的时候这一下是叫它停，马上发，什么都不问。
Future<void> tapStandKey(BuildContext context) async {
  final r = RobotScope.read(context);
  var asked = false;
  if (mayRise(r) && !(asked = await okToStand(context))) return;
  // 上次问来的可能旧了（别处卸的力）：发之前它再问一遍，其实是软的，照样先问人
  r.still(ask: asked ? null : () async => context.mounted && await okToStand(context));
}

/// 点了单独的「站起来」：躺着就先问。
Future<void> tapStandUp(BuildContext context) async {
  final r = RobotScope.read(context);
  if (!await okToStand(context)) return;
  r.standUp();
}

Color _keyOff(bool onVideo) => onVideo ? Colors.white.withValues(alpha: 0.92) : Q.field;

/// 「站立锁定」键：坐着或卸了力时点它是站起来；它站着的时候亮（黑底）。
class StandKey extends StatelessWidget {
  final double height;

  /// 横屏压在画面上：没亮时用半透明白底
  final bool onVideo;
  final double? radius, fontSize;

  /// 放在 PoseSwitch 的底条里：没亮时不画自己的底
  final bool inTrack;
  const StandKey({super.key, this.height = 46, this.onVideo = false, this.radius, this.fontSize, this.inTrack = false});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final on = r.posture == 'holding' && !r.isDown;
    return QButton(
      '站立锁定',
      height: height,
      radius: radius,
      fontSize: fontSize,
      bg: on ? Q.solid : (inTrack ? Colors.transparent : _keyOff(onVideo)),
      fg: on ? Colors.white : Q.ink,
      busy: r.busy.contains('站立锁定') || r.busy.contains('站起来'),
      shrink: true,
      onTap: () => tapStandKey(context),
    );
  }
}

/// 「开始走路」键：能走了 / 正在走时亮；坐着、卸了力、标定没做完时不能点（为什么写在画面上和提醒条里）。
/// 不知道姿势时照样能点。
class PolicyKey extends StatelessWidget {
  final double height;
  final bool onVideo;
  final double? radius, fontSize;
  final bool inTrack;
  const PolicyKey({super.key, this.height = 46, this.onVideo = false, this.radius, this.fontSize, this.inTrack = false});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final on = r.driving == true;
    final blocked = homeDown(r) || calibUnfinished(r);
    return QButton(
      '开始走路',
      height: height,
      radius: radius,
      fontSize: fontSize,
      bg: on ? Q.accent : (inTrack ? Colors.transparent : _keyOff(onVideo)),
      fg: on ? Colors.white : Q.ink,
      busy: r.busy.contains('开始走路'),
      shrink: true,
      onTap: blocked ? null : () => r.policyOn(),
    );
  }
}

/// 「站立锁定 | 开始走路」开关：一条底上并排两半，现在是哪种就哪一半亮；
/// 坐着 / 卸了力时两半都不亮，点「站立锁定」站起来，「开始走路」点不动。
class PoseSwitch extends StatelessWidget {
  final double height;
  final bool onVideo;
  final double? radius, fontSize;
  const PoseSwitch({super.key, this.height = 46, this.onVideo = false, this.radius, this.fontSize});
  @override
  Widget build(BuildContext context) {
    const pad = 3.0;
    final corner = radius ?? height / 2;
    return Container(
      height: height,
      padding: const EdgeInsets.all(pad),
      decoration: BoxDecoration(color: _keyOff(onVideo), borderRadius: BorderRadius.circular(corner)),
      child: Row(
        children: [
          Expanded(
            child: StandKey(height: height - pad * 2, radius: corner - pad, fontSize: fontSize, inTrack: true),
          ),
          Expanded(
            child: PolicyKey(height: height - pad * 2, radius: corner - pad, fontSize: fontSize, inTrack: true),
          ),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// 画面关着

/// 用户自己把画面关了（知道它的地址、没在连）
bool homeCamOff(Robot r) => !r.media.want && r.media.state == 'off' && r.ip != null;

/// 没有画面时代替黑框的浅色面板：中间一张按真实姿势选的鸭子图（坐着 / 卸力用坐姿图），
/// 下面是 [note]（为什么没画面）和 [hint]（走不了时该怎么办）。没连上时图变淡
class NoPicture extends StatelessWidget {
  final Widget? note;
  final String? hint;
  const NoPicture({super.key, this.note, this.hint});

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Q.accentSoft, Q.card]),
      ),
      child: LayoutBuilder(
        builder: (context, box) {
          // 矮的时候没地方放图：那句话和右上角的圆键排在同一行
          final low = box.maxHeight < 170;
          return Column(
            children: [
              if (low)
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 10, 122, 0),
                  child: SizedBox(height: 44, child: Align(alignment: Alignment.centerLeft, child: note)),
                )
              else
                const SizedBox(height: 40), // 右上角那排圆键
              Expanded(
                child: LayoutBuilder(
                  builder: (context, b) {
                    final s = b.maxHeight.clamp(0.0, 180.0);
                    if (s < 48) return const SizedBox.shrink();
                    return Center(
                      child: Opacity(
                        opacity: homeDimmed(r) ? 0.45 : 1,
                        child: Image.asset(
                          'assets/img/${homeDown(r) ? 'sitstand' : 'walk'}.webp',
                          width: s,
                          height: s,
                          fit: BoxFit.contain,
                          excludeFromSemantics: true,
                        ),
                      ),
                    );
                  },
                ),
              ),
              if (!low && note != null) Padding(padding: const EdgeInsets.symmetric(horizontal: 12), child: note),
              if (hint != null)
                Padding(
                  padding: const EdgeInsets.fromLTRB(14, 0, 14, 0),
                  child: Text(
                    hint!,
                    maxLines: 2,
                    textAlign: TextAlign.center,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 13, color: Q.ink2),
                  ),
                ),
              const SizedBox(height: 10),
            ],
          );
        },
      ),
    );
  }
}
