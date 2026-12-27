import 'dart:async';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/services.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:gal/gal.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/drive.dart';
import '../robot/robot.dart';
import 'ducks.dart';
import 'favorites.dart';
import 'func_play.dart' show poseBlocker;
import 'func_record.dart';
import 'home_power.dart';
import 'home_states.dart';
import 'me_hw_battery.dart';
import 'me_pages.dart';
import 'q_icons.dart';
import 'theme.dart';
import 'todo.dart';
import 'widgets.dart';

export 'home_shell.dart';

// ============================================================================
/// 画面：WebRTC 视频。只在画面出来以后才放；没有画面时竖屏是 [NoPicture]、横屏是浅色底，都不放假画面
class VideoBox extends StatelessWidget {
  final bool cover;
  const VideoBox({super.key, this.cover = true});

  /// 画面已经出来了
  static bool live(Robot r) => r.media.hasVideo && r.media.state == 'live' && r.sureItsIt;

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return ColoredBox(
      color: r.link == DuckLink.lost ? Q.video2 : Q.video, // 断开了：底色浅一点（原型 H3）
      child: live(r)
          ? RotatedBox(
              quarterTurns: r.videoTurns,
              child: RTCVideoView(
                r.media.renderer,
                objectFit: cover
                    ? RTCVideoViewObjectFit.RTCVideoViewObjectFitCover
                    : RTCVideoViewObjectFit.RTCVideoViewObjectFitContain,
              ),
            )
          : null,
    );
  }
}

/// 没有画面时写在画面里的：正在开就转圈，用户能处理的才写一句（带「›」的点了过去）。
/// 没连上、自己关了画面都不写。一直 44 高，和右上角的圆键一样
class VideoNote extends StatelessWidget {
  final Color ink;
  const VideoNote({super.key, required this.ink});

  /// 要写的那一句，和点了去哪；不用写是 null
  static (String, void Function(BuildContext)?)? _say(Robot r) {
    if (r.link == DuckLink.bleOnly) {
      // 手机和它不在同一个 WiFi 的卡片开着时，上面已经说了
      if (netCardUp(r) || homeCamOff(r)) return null;
      // 手机连得到它：不是 WiFi 的事，下面照画面自己的原因说
      if (r.reachable != true) {
        // 它自己没连 WiFi 时，上面的提醒已经说了推不了摇杆
        final say = r.netStatus == null || r.robotOnWifi ? '连同一个 WiFi，才能看画面、推摇杆 ›' : '连同一个 WiFi 才有画面 ›';
        return (say, (c) => push(c, const NetPage()));
      }
    } else if (r.link != DuckLink.on && r.link != DuckLink.login) {
      return null;
    }
    if (VideoBox.live(r)) return null;
    return switch (r.media.state) {
      'noservice' => ('摄像头没开 ›', (c) => openCalib(c, CalibTab.camera)),
      'noproducer' => ('摄像头在启动，稍等', null),
      'lost' => ('画面断开了，正在重连…', null),
      _ => null,
    };
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final note = _say(r);
    final Widget what;
    if (note != null) {
      what = Text(note.$1, maxLines: 1, style: TextStyle(color: ink, fontSize: 14));
    } else if (const {DuckLink.on, DuckLink.login, DuckLink.bleOnly}.contains(r.link) &&
        r.media.want &&
        !VideoBox.live(r) &&
        !netCardUp(r)) {
      what = SizedBox.square(dimension: 28, child: CircularProgressIndicator(strokeWidth: 2.6, color: ink));
    } else {
      return const SizedBox.shrink();
    }
    final go = note?.$2;
    return Semantics(
      button: go != null,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: go == null ? null : () => go(context),
        child: SizedBox(
          height: 44,
          child: Center(widthFactor: 1, child: FittedBox(fit: BoxFit.scaleDown, child: what)),
        ),
      ),
    );
  }
}

/// 画面上的小牌子：28 高、12 号字、底色 rgba(0,0,0,.45)。
class _Chip extends StatelessWidget {
  final String text;
  const _Chip(this.text);
  @override
  Widget build(BuildContext context) => Container(
    constraints: const BoxConstraints(minHeight: 28),
    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
    decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.45), borderRadius: BorderRadius.circular(14)),
    child: Text(
      text,
      maxLines: 2, // 屏幕窄、字又调大了的，折成两行，不截断
      overflow: TextOverflow.ellipsis,
      style: const TextStyle(color: Colors.white, fontSize: 12),
    ),
  );
}

/// 画面上的圆按钮：44 大、底色 rgba(0,0,0,.45)、原型的 18 号 SVG 图标。
/// light：横屏没有画面时用白底黑图标（原型 WarmLandscape 画面关着的样子）。
class _RoundIcon extends StatelessWidget {
  final String svg;
  final VoidCallback onTap;
  final String tip;
  final bool light;
  const _RoundIcon(this.svg, this.tip, this.onTap, {this.light = false});
  static const bg = Color(0x73000000), fg = Colors.white;
  @override
  Widget build(BuildContext context) => Tooltip(
    message: tip,
    child: GestureDetector(
      onTap: onTap,
      child: Container(
        width: 44,
        height: 44,
        decoration: BoxDecoration(color: light ? Q.card : bg, shape: BoxShape.circle),
        alignment: Alignment.center,
        child: QIcon(svg, color: light ? Q.ink : fg, width: 18, height: 18),
      ),
    ),
  );
}

/// 顶栏的电量：快没电变橙、再低变红（按它自己报的线）。点了进电池页；没连着、没有数就不画
class _Battery extends StatelessWidget {
  const _Battery();
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final pct = r.batteryPct;
    if (pct == null || !r.anyLink) return const SizedBox.shrink();
    final level = batteryBarColor(batteryInfo(r), pct);
    final (fg, bg) = level == Q.danger
        ? (Q.dangerInk, const Color(0xFFFDE7E6))
        : level == Q.orange
        ? (Q.accentInk, Q.warnSoft)
        : (Q.ink, Q.card);
    return Semantics(
      button: true,
      label: '电量',
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: () => push(context, const BatteryPage()),
        child: SizedBox(
          height: 44,
          child: Center(
            widthFactor: 1,
            child: Container(
              height: 32,
              padding: const EdgeInsets.symmetric(horizontal: 10),
              decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(16)),
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                QIcon(QSvg.battery, color: fg, width: 20, height: 11, fill: pct / 100),
                const SizedBox(width: 5),
                Text('${pct.round()}%', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: fg)),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

void toggleCamera(Robot r) {
  if (r.media.want) {
    r.media.close();
  } else {
    r.media.open(r.ip);
  }
}

// ---------------------------------------------------------------------------
// 拍照存相册（原型没有；按钮加在画面右上角，只在真的有画面时出现）

/// 快门图标（原型里没有这个，线宽照旁边几个）
const _svgShutter =
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" stroke="{c}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.6" fill="{c}" stroke="none"/></svg>';

/// 把手机上正在放的那一帧存进相册。只在手机上做，不给 microduck 发任何东西。
class _PhotoShot extends ChangeNotifier {
  final Robot r;
  _PhotoShot(this.r);

  static _PhotoShot of(Robot r) => r.ext<_PhotoShot>((x) => _PhotoShot(x));

  /// 正在存（取帧用的是同一个临时文件，不能两张一起拍）
  bool busy = false;
  bool _dead = false;

  @override
  void dispose() {
    _dead = true;
    super.dispose();
  }

  Future<void> take() async {
    if (busy) return;
    final m = r.media;
    final tracks = m.renderer.srcObject?.getVideoTracks() ?? const <MediaStreamTrack>[];
    if (!VideoBox.live(r) || tracks.isEmpty) {
      r.toast('没拍到，再点一次', bad: true);
      return;
    }
    busy = true;
    notifyListeners();
    try {
      // 取的是下一帧；画面卡住没有新帧时它不会回话，所以自己限 2 秒
      final buf = await tracks.first.captureFrame().timeout(const Duration(seconds: 2));
      var bytes = buf.asUint8List();
      // 取到的帧没有转过；照屏幕上显示的方向（安装角度 + 用户自己转的）转好再存
      final turns = r.videoTurns;
      if (turns != 0) bytes = await _turned(bytes, turns);
      final t = DateTime.now();
      String two(int v) => v.toString().padLeft(2, '0');
      await Gal.putImageBytes(
        bytes,
        album: 'microduck',
        name: 'fanduck_${t.year}${two(t.month)}${two(t.day)}_${two(t.hour)}${two(t.minute)}${two(t.second)}',
      );
      r.toast('存到相册了');
    } on TimeoutException {
      r.toast('没拍到，再点一次', bad: true);
    } on GalException catch (e) {
      r.toast(e.type == GalExceptionType.permissionDenied ? '去手机设置里允许 fanduck 存照片' : '没存上，再拍一次', bad: true);
    } catch (e) {
      debugPrint('[photo] $e');
      r.toast('没存上，再拍一次', bad: true);
    } finally {
      busy = false;
      if (!_dead) notifyListeners();
    }
  }

  /// 顺时针转 turns 个 90°（和 VideoBox 里 RotatedBox 的方向一致）。转过的存成 PNG（这里只能压 PNG）。
  static Future<Uint8List> _turned(Uint8List src, int turns) async {
    final codec = await ui.instantiateImageCodec(src);
    final img = (await codec.getNextFrame()).image;
    final w = img.width, h = img.height;
    final ow = turns.isOdd ? h : w, oh = turns.isOdd ? w : h;
    final rec = ui.PictureRecorder();
    ui.Canvas(rec)
      ..translate(ow / 2, oh / 2)
      ..rotate(turns * math.pi / 2)
      ..translate(-w / 2, -h / 2)
      ..drawImage(img, Offset.zero, ui.Paint());
    final pic = rec.endRecording();
    final out = await pic.toImage(ow, oh);
    final data = await out.toByteData(format: ui.ImageByteFormat.png);
    img.dispose();
    out.dispose();
    pic.dispose();
    codec.dispose();
    if (data == null) throw StateError('转正失败');
    return data.buffer.asUint8List();
  }
}

/// 「拍照」圆键：正在存的时候变淡、点了不重复拍
class _PhotoButton extends StatelessWidget {
  const _PhotoButton();
  @override
  Widget build(BuildContext context) {
    final p = _PhotoShot.of(RobotScope.read(context));
    return ListenableBuilder(
      listenable: p,
      builder: (context, _) => Opacity(
        opacity: p.busy ? 0.5 : 1,
        child: _RoundIcon(_svgShutter, '拍照', p.take),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// 摇杆两种模式：走路 / 头

String stickCapL(StickMode m) => switch (m) {
  StickMode.walk => '走',
  StickMode.head => '转头',
};

String stickCapR(StickMode m) => switch (m) {
  StickMode.walk => '转身',
  StickMode.head => '歪头',
};

// ---------------------------------------------------------------------------
/// 左上角那一块：头像、名字、连得怎么样。点哪儿都进它的设备页（一只都没加过时去加）
class _DuckTap extends StatelessWidget {
  final Widget child;
  const _DuckTap({required this.child});

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return Semantics(
      button: true,
      label: [
        r.duckName,
        if (r.current case final k?) ?r.ipLine(k),
        homeHeat(r) ?? r.connText,
        if (TodoSeen.of(r).fresh(r)) '有要处理的事',
      ].join('，'),
      child: Material(
        type: MaterialType.transparency,
        child: InkWell(
          borderRadius: BorderRadius.circular(22),
          onTap: () => openDuck(context),
          child: ExcludeSemantics(child: child),
        ),
      ),
    );
  }
}

/// 头像：没连上时变淡；有没看过的「要处理的事」时右上角亮一个小红点
class _Avatar extends StatelessWidget {
  final double size;
  const _Avatar(this.size);

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return Stack(
      clipBehavior: Clip.none,
      children: [
        DuckAvatar(size: size, dim: homeDimmed(r)),
        if (TodoSeen.of(r).fresh(r))
          Positioned(
            right: -1,
            top: -1,
            child: Container(
              width: 12,
              height: 12,
              decoration: BoxDecoration(
                color: Q.danger,
                shape: BoxShape.circle,
                border: Border.all(color: Colors.white, width: 1.5),
              ),
            ),
          ),
      ],
    );
  }
}

/// 竖屏左上角：名字、IP、连得怎么样，主板太烫时最后一行换成那一句
class _DuckHead extends StatelessWidget {
  const _DuckHead();

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final k = r.current;
    final heat = homeHeat(r);
    const small = TextStyle(fontSize: 12, height: 1.25);
    return _DuckTap(
      child: Row(
        children: [
          const _Avatar(40),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Flexible(child: DuckName(k?.tail)),
                    const Icon(Icons.chevron_right, size: 18, color: Q.ink3),
                  ],
                ),
                DuckIp(k == null ? null : r.ipLine(k), size: 12.5),
                Row(
                  children: [
                    if (heat == null) ...[const LinkDot(), const SizedBox(width: 5)],
                    Flexible(
                      child: Text(
                        heat ?? r.connText,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: heat == null
                            ? small.copyWith(color: Q.ink2)
                            : small.copyWith(color: Q.accentInk, fontWeight: FontWeight.w600),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// 横屏左上角的牌子：和竖屏同一块，排成一行；连上了写电量，没连上写连得怎么样
class _DuckPlate extends StatelessWidget {
  /// 压在画面上：黑底白字
  final bool onVideo;
  const _DuckPlate({required this.onVideo});

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final ink = onVideo ? Colors.white : Q.ink;
    final pct = r.link == DuckLink.on ? r.batteryPct : null;
    final level = pct == null ? Q.ok : batteryBarColor(batteryInfo(r), pct);
    // 黑底上用浅一点的红和橙才看得清
    final low = level == Q.danger
        ? (onVideo ? const Color(0xFFFF9C9C) : Q.dangerInk)
        : level == Q.orange
        ? (onVideo ? Q.accent2 : Q.accentInk)
        : null;
    return DecoratedBox(
      decoration: BoxDecoration(color: _plateBg(onVideo), borderRadius: BorderRadius.circular(22)),
      child: _DuckTap(
        child: Container(
          height: 44,
          padding: const EdgeInsets.only(left: 6, right: 16),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const _Avatar(32),
              const SizedBox(width: 8),
              DuckName(r.current?.tail, size: 15, ink: ink),
              const SizedBox(width: 10),
              const LinkDot(),
              const SizedBox(width: 5),
              Text(
                pct == null ? r.connText : '${pct.round()}%',
                style: TextStyle(
                  color: low ?? ink.withValues(alpha: 0.8),
                  fontSize: 13,
                  fontWeight: low == null ? FontWeight.w500 : FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// 横屏顶栏牌子的底：压在画面上半透明黑，没有画面时白
Color _plateBg(bool onVideo) => onVideo ? Colors.black.withValues(alpha: 0.45) : Q.card;

/// 「动作」菜单：动作、情绪、声音都在这里。收藏过的排最前；这只鸭子没有的变灰
Future<void> showActionsMenu(BuildContext context) async {
  final fav = FavService.of(RobotScope.read(context));
  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true, // 横屏挖孔那一侧由它让开，卡片里左右一样宽
    backgroundColor: Colors.transparent,
    constraints: const BoxConstraints(maxWidth: 900), // 横屏铺开，三组一屏看得全
    builder: (c) => Container(
      margin: const EdgeInsets.all(10),
      padding: const EdgeInsets.fromLTRB(18, 18, 18, 10),
      constraints: BoxConstraints(
        maxHeight: MediaQuery.sizeOf(c).height * (MediaQuery.orientationOf(c) == Orientation.landscape ? 0.96 : 0.8),
      ),
      decoration: BoxDecoration(
        color: Q.card,
        borderRadius: BorderRadius.circular(26),
      ),
      child: SafeArea(
        top: false,
        child: ListenableBuilder(
          listenable: fav,
          builder: (c, _) {
            final r = robotOf(c);
            // 「坐下 / 站起」每只都有，它的清单里不一定列出来；叫声不在清单里
            bool missing(String id) => !const {'sit_toggle', 'chirp', 'greet'}.contains(id) && r.hasSkill(id) == false;
            Widget chips(Iterable<(String, String)> all, void Function((String, String)) run) => Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final e in fav.first(all, (e) => e.$1))
                  ActionChip(
                    label: Text(e.$2),
                    backgroundColor: Q.card,
                    shape: const StadiumBorder(side: BorderSide(color: Q.line)),
                    onPressed: missing(e.$1) ? null : () => run(e),
                  ),
              ],
            );
            final land = MediaQuery.orientationOf(c) == Orientation.landscape, pose = poseBlocker(c, top: land ? 0 : 10);
            return ListView(
              shrinkWrap: true,
              padding: EdgeInsets.zero,
              children: [
                // 横屏矮：先点哪个键的那条放在标题右边，三组才一屏看得全
                if (land && pose != null)
                  Row(
                    children: [
                      const Text('动作', style: tH2),
                      const SizedBox(width: 16),
                      Expanded(child: pose),
                    ],
                  )
                else ...[
                  const Text('动作', style: tH2),
                  ?pose,
                ],
                if ([...skillNames.keys, if (r.emotionsSupported) for (final e in emotions) e.$1].where(missing).toSet() case final gone when gone.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(gone.difference(const {'crouch', 'idle_chest'}).isEmpty ? '灰的还没装上：更新到最新，再扶住它卸力，等 1 分钟' : '灰的它还没有，更新软件试试', style: tSmall),
                ],
                const SizedBox(height: 12),
                chips([for (final e in skillNames.entries) (e.key, e.value)], (e) async {
                  Navigator.pop(c);
                  if (e.$1 != 'sit_toggle') {
                    r.skill(e.$1);
                    return;
                  }
                  // 躺着时「坐下 / 站起」会让它站起来：跟别处一样先问一句（用页面的 context，菜单已经关了）
                  // 页面已经没了（比如菜单开着时转了屏）就问不了：躺着时宁可不发
                  if (mayRise(r) && (!context.mounted || !await okToStand(context))) return;
                  r.sit();
                }),
                if (r.emotionsSupported) ...[
                  const SizedBox(height: 16),
                  const Text('情绪', style: tSection),
                  const SizedBox(height: 8),
                  chips(emotions, (e) {
                    Navigator.pop(c);
                    r.skill(e.$1, e.$2);
                  }),
                ],
                const SizedBox(height: 16),
                const Text('声音', style: tSection),
                const SizedBox(height: 8),
                chips(const [('chirp', '叫一声'), ('greet', '打招呼')], (e) => r.sound(e.$1, e.$2)),
              ],
            );
          },
        ),
      ),
    ),
  );
}

// ============================================================================
/// 平板、展开的折叠屏：摇杆可以更大，也不用贴着两边
bool _roomy(double width) => width >= 560;

/// 手机上摇杆多大（缩放前）
const _phoneStick = 170.0;

/// 摇杆上面留的空、下面那行字（隔 8 + 一行 13 号字，跟着系统字号变），一共多高
double _stickPad(BuildContext context) => 8 + 12 + MediaQuery.textScalerOf(context).scale(13) * 1.4;

enum _Part { alerts, video, keys, sticks }

/// 竖屏遥控页怎么分高度。提醒条和中间几排按键按自己的高排，
/// 剩下的先保证摇杆 120，再保证画面 110，再把摇杆补到手机上的大小，还有多的按画面 5、摇杆 4 分。
/// 很矮的屏上（分屏）提醒条才封顶，在里面滑着看，给摇杆留 120；摇杆现在推不了就不用留。
class _RemoteSplit extends MultiChildLayoutDelegate {
  static const _video = 110.0, _stick = 120.0, _oneAlert = 70.0, _gap = 8.0;

  /// 摇杆那一块除了摇杆本身还要的高
  final double pad;

  /// 摇杆推得了（连着 WiFi）
  final bool driving;
  _RemoteSplit(this.pad, {required this.driving});

  @override
  void performLayout(Size size) {
    final w = size.width, h = size.height;
    double row(_Part p, double most) =>
        layoutChild(p, BoxConstraints(minWidth: w, maxWidth: w, maxHeight: math.max(0, most))).height;
    final keys = row(_Part.keys, h);
    final most = math.max(_oneAlert, h - keys - (driving ? _stick + pad : 0) - _gap);
    var alerts = row(_Part.alerts, most);
    if (alerts >= most) alerts += _gap; // 封了顶：截断的那条下面留一条缝，不贴着画面
    final free = math.max(0.0, h - keys - alerts);
    final least = math.max(free - _video, math.min(free, _stick + pad));
    var sticks = math.max(free * 4 / 9, math.min(_phoneStick + pad, least));
    if (free - sticks < _VideoPane.least) sticks = free; // 画面只剩一条了（分屏，或者提醒占满了）：不如不画，都给摇杆
    layoutChild(_Part.video, BoxConstraints.tight(Size(w, free - sticks)));
    layoutChild(_Part.sticks, BoxConstraints.tight(Size(w, sticks)));
    positionChild(_Part.alerts, Offset.zero);
    positionChild(_Part.video, Offset(0, alerts));
    positionChild(_Part.keys, Offset(0, alerts + free - sticks));
    positionChild(_Part.sticks, Offset(0, h - sticks));
  }

  @override
  bool shouldRelayout(_RemoteSplit old) => old.pad != pad || old.driving != driving;
}

/// H1 遥控页（竖屏）
class PortraitRemote extends StatelessWidget {
  const PortraitRemote({super.key});

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    return Container(
      decoration: const BoxDecoration(gradient: Q.pageGradient),
      child: SafeArea(
        bottom: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
          child: Column(
            children: [
              const Row(
                children: [
                  Expanded(child: _DuckHead()),
                  SizedBox(width: 8),
                  _Battery(),
                  SizedBox(width: 8),
                  PowerButton(),
                ],
              ),
              const SizedBox(height: 10),
              Expanded(
                child: CustomMultiChildLayout(
                  delegate: _RemoteSplit(_stickPad(context), driving: !sticksDimmed(r)),
                  children: [
                    LayoutId(id: _Part.alerts, child: const _Alerts()),
                    LayoutId(id: _Part.video, child: const _VideoPane()),
                    LayoutId(id: _Part.keys, child: const _KeyRows()),
                    LayoutId(id: _Part.sticks, child: const _Sticks()),
                  ],
                ),
              ),
              // 让出浮着的底栏：Scaffold（extendBody）把底栏的真实高度放在了 bottom padding 里，再留 12
              SizedBox(height: MediaQuery.paddingOf(context).bottom + 12),
            ],
          ),
        ),
      ),
    );
  }
}

/// 顶栏下面：录动作的那条一直在最上面（「停止」「去保存」要看得到），再加最急的一条提醒
class _Alerts extends StatelessWidget {
  const _Alerts();
  @override
  Widget build(BuildContext context) => const _AlertStack([RecordingBar(), HomeAlert()]);
}

/// 提醒摞在一起。放不下时在里面滑，右边一直露着滑块，看得出下面还有
class _AlertStack extends StatefulWidget {
  final List<Widget> children;
  const _AlertStack(this.children);
  @override
  State<_AlertStack> createState() => _AlertStackState();
}

class _AlertStackState extends State<_AlertStack> {
  final _scroll = ScrollController();

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MediaQuery.removePadding(
    context: context,
    removeBottom: true, // 不去掉的话滑块会给底栏让位，短得看不见
    child: Scrollbar(
      controller: _scroll,
      thumbVisibility: true,
      child: SingleChildScrollView(
        controller: _scroll,
        child: Column(children: widget.children),
      ),
    ),
  );
}

/// 画面框：有画面放画面，没有就放一张鸭子图（[NoPicture]）；右上角是拍照、开关画面、横屏三个圆键
class _VideoPane extends StatelessWidget {
  const _VideoPane();

  /// 再矮就不画了
  static const least = 64.0;

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final hint = homeHint(r);
    final live = VideoBox.live(r);
    return LayoutBuilder(
      builder: (context, box) => box.maxHeight < least
          ? const SizedBox.shrink()
          : ClipRRect(
              borderRadius: BorderRadius.circular(24),
              child: Stack(
                      fit: StackFit.expand,
                      children: [
                        if (live) ...[
                          const VideoBox(),
                          if (hint != null)
                            Positioned(
                              left: 12,
                              right: 12,
                              bottom: 12,
                              child: Align(alignment: Alignment.centerLeft, child: _Chip(hint)),
                            ),
                        ] else
                          NoPicture(
                            // 自己关掉的：图下面放一个「开画面」
                            note: homeCamOff(r)
                                ? SizedBox(
                                    width: 128,
                                    child: QButton('开画面', height: 44, shrink: true, onTap: () => toggleCamera(r)),
                                  )
                                : const VideoNote(ink: Q.ink2),
                            hint: hint,
                          ),
                        Positioned(
                          right: 10,
                          top: 10,
                          child: Row(
                            children: [
                              // 拍照：只在真的有画面时出现
                              if (VideoBox.live(r)) ...[
                                const _PhotoButton(),
                                const SizedBox(width: 8),
                              ],
                              _RoundIcon(
                                r.media.want ? QSvg.camOff : QSvg.camera,
                                r.media.want ? '关画面' : '开画面',
                                () => toggleCamera(r),
                                light: !live,
                              ),
                              const SizedBox(width: 8),
                              // 锁在横屏，直到点「回到竖屏」或离开遥控页（不再过一会儿就放开，不然锁了屏幕旋转的手机会马上转回来）
                              _RoundIcon(
                                QSvg.fullscreen,
                                '横屏',
                                () => SystemChrome.setPreferredOrientations([
                                  DeviceOrientation.landscapeLeft,
                                  DeviceOrientation.landscapeRight,
                                ]),
                                light: !live,
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
            ),
    );
  }
}

/// 画面和摇杆中间的两排：姿态键和「动作」、摇杆管什么。没连上或正在关机时变淡、点不动
class _KeyRows extends StatelessWidget {
  const _KeyRows();
  @override
  Widget build(BuildContext context) => HomeDim(
    off: cantDrive(robotOf(context)),
    child: Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              // 姿态键按姿势亮 / 灰，躺着点「站立锁定」先问一次（home_states.dart）
              const Expanded(flex: 8, child: PoseSwitch()),
              const SizedBox(width: 8),
              Expanded(
                flex: 3,
                child: QButton.light('动作 ▾', height: 46, shrink: true, onTap: () => showActionsMenu(context)),
              ),
            ],
          ),
          const SizedBox(height: 8),
          // 很窄的屏幕上整个缩小，不溢出
          const FittedBox(fit: BoxFit.scaleDown, child: SizedBox(width: 228, child: _ModeSeg())),
        ],
      ),
    ),
  );
}

/// 竖屏的两个摇杆。没连上、只连着蓝牙时变淡、推不动
class _Sticks extends StatelessWidget {
  const _Sticks();
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final mode = r.stickMode;
    return HomeDim(
      off: sticksDimmed(r) || cantDrive(r),
      child: LayoutBuilder(
        builder: (context, box) {
          final roomy = _roomy(box.maxWidth);
          // 宽和高都要看：两个摇杆中间至少空 36，再窄的屏幕上也不会挨在一起
          final s = [
            roomy ? 220.0 : _phoneStick,
            box.maxHeight - _stickPad(context),
            (box.maxWidth - 36) / 2,
          ].reduce(math.min);
          // 分屏分得太矮、放不下：不画，免得盖住上面的按键
          if (s < 40) return const SizedBox.shrink();
          return Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Row(
              // 手机上一直贴两边：提醒条出来、摇杆变小时也不往中间挤。平板上均匀摆开，不离得太远
              mainAxisAlignment: roomy ? MainAxisAlignment.spaceEvenly : MainAxisAlignment.spaceBetween,
              children: [
                Joystick(
                  size: s,
                  label: stickCapL(mode),
                  onChanged: (x, y) => r.setSticks(lx: x, ly: y),
                ),
                // 右摇杆：走路只有左右（转身）；管头时上下也有用
                Joystick(
                  size: s,
                  knob: Q.stickRight,
                  vertical: mode != StickMode.walk,
                  label: stickCapR(mode),
                  onChanged: (x, y) => r.setSticks(rx: x, ry: y),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}

/// 摇杆管什么：走路 / 头，竖屏横屏一样。宽由外面给
class _ModeSeg extends StatelessWidget {
  const _ModeSeg();
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    Widget seg(String t, StickMode m) {
      final on = r.stickMode == m;
      return Expanded(
        child: Semantics(
          button: true,
          selected: on,
          child: GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTap: () => r.setStickMode(m),
            child: Container(
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: on ? Q.card : null,
                borderRadius: BorderRadius.circular(17),
                boxShadow: on
                    ? [BoxShadow(color: Q.ink.withValues(alpha: 0.08), blurRadius: 6)]
                    : null,
              ),
              child: Text(
                t,
                maxLines: 1,
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: on ? FontWeight.w800 : FontWeight.w500,
                ),
              ),
            ),
          ),
        ),
      );
    }

    return Container(
      height: 40,
      padding: const EdgeInsets.all(3),
      decoration: BoxDecoration(
        color: Q.field,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        children: [
          seg('走路', StickMode.walk),
          seg('头', StickMode.head),
        ],
      ),
    );
  }
}

// ============================================================================
/// 横屏顶栏中间的状态牌（原型 WarmLandscape：36 高、黑底白字 14/500）
class _StatePill extends StatelessWidget {
  final String text;
  const _StatePill(this.text);
  @override
  Widget build(BuildContext context) => Container(
    height: 36,
    padding: const EdgeInsets.symmetric(horizontal: 16),
    decoration: BoxDecoration(color: Q.solid, borderRadius: BorderRadius.circular(18)),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Flexible(
          child: Text(
            text,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(color: Colors.white, fontSize: 14, fontWeight: FontWeight.w500),
          ),
        ),
      ],
    ),
  );
}

/// 横屏没有画面时，顶栏和按钮之间那块空处：一张按姿势选的图（放得下才放），下面是 [VideoNote]
class _NoVideoArea extends StatelessWidget {
  const _NoVideoArea();
  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) => Column(
      children: [
        Expanded(
          child: LayoutBuilder(
            builder: (context, b) {
              // 原型是 190 的圆；空处小就跟着小，太小就不放
              final s = math.min(190.0, math.min(b.maxHeight - 8, b.maxWidth));
              if (s < 56) return const SizedBox.shrink();
              return Center(child: RobotPic(size: s, img: homeDown(robotOf(context)) ? 'sitstand' : 'walk'));
            },
          ),
        ),
        // 一行都放不下才不写
        if (box.maxHeight >= 48) const VideoNote(ink: Q.ink2),
      ],
    ),
  );
}

/// C2 横屏遥控（原型 WarmLandscape）：有画面时画面铺满、牌子压在画面上；
/// 没有画面时是浅色底，中间放一张按姿势选的图。两个摇杆在左下角、右下角。
class LandscapeRemote extends StatelessWidget {
  final VoidCallback onMenu;
  const LandscapeRemote({super.key, required this.onMenu});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final mode = r.stickMode;
    // 有画面：深色、牌子半透明黑底白字；没有画面：浅色底、牌子白底黑字
    final live = VideoBox.live(r);
    final ink = live ? Colors.white : Q.ink;
    // 顶栏中间那句：走不了时该怎么办，或者主板太烫
    final hint = homeHint(r) ?? homeHeat(r);

    // 中间下方那两排，都是 344 宽：摇杆管什么和「动作」、姿态键
    Widget controls(BoxConstraints box) => FittedBox(
      fit: BoxFit.scaleDown,
      child: SizedBox(
        width: 344,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                const Expanded(child: _ModeSeg()),
                const SizedBox(width: 8),
                SizedBox(
                  width: 104,
                  child: QButton.light('动作 ▾', height: 40, shrink: true, onTap: () => showActionsMenu(context)),
                ),
              ],
            ),
            const SizedBox(height: 8),
            // 姿态键照原型 54 高、圆角 16、18 号字；屏幕矮就用 44
            PoseSwitch(
              height: box.maxHeight >= 250 ? 54 : 44,
              onVideo: live,
              radius: 16,
              fontSize: box.maxHeight >= 250 ? 18 : null,
            ),
          ],
        ),
      ),
    );
    // 顶栏
    final k = MediaQuery.textScalerOf(context).scale(1);
    Widget topBar(BuildContext context, BoxConstraints box) {
      // 除了中间那句提示，这一排最少要这么宽（有画面时多一个拍照键）
      final need = (live ? 380 : 328) + 230 * k;
      // 提示太长，或者屏幕不够宽（近方形的折叠屏、分屏）：中间放不下，挪到下面单独一行，不截断。一个字按 14 宽算
      final below = hint != null && box.maxWidth < need + 32 + hint.length * 14 * k;
      return Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // 再窄（左右分屏）就整排缩小，不会把右边的电源键挤出屏幕
          FittedBox(
            fit: BoxFit.scaleDown,
            child: SizedBox(
              width: math.max(box.maxWidth, need),
              child: Row(
                children: [
                  // 照原型 WarmLandscape 顶栏：左上「回到竖屏」、是哪一只、中间状态牌、右边画面开关和电源键
                  _RoundIcon(
                    QSvg.exitFull,
                    '回到竖屏',
                    // 锁在竖屏，直到再点「横屏」或离开遥控页（不再过一会儿就放开，不然横着拿的手机会马上转回去）
                    () => SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]),
                    light: !live,
                  ),
                  const SizedBox(width: 8),
                  _RoundIcon(QSvg.menu, '其他页面', onMenu, light: !live),
                  const SizedBox(width: 8),
                  _DuckPlate(onVideo: live),
                  const SizedBox(width: 8),
                  Expanded(child: hint == null || below ? const SizedBox.shrink() : Center(child: _StatePill(hint))),
                  const SizedBox(width: 8),
                  // 拍照：只在真的有画面时出现
                  if (live) ...[
                    const _PhotoButton(),
                    const SizedBox(width: 8),
                  ],
                  GestureDetector(
                    onTap: () => toggleCamera(r),
                    child: Container(
                      height: 44,
                      padding: const EdgeInsets.symmetric(horizontal: 14),
                      decoration: BoxDecoration(color: _plateBg(live), borderRadius: BorderRadius.circular(22)),
                      child: Row(mainAxisSize: MainAxisSize.min, children: [
                        QIcon(r.media.want ? QSvg.camOff : QSvg.camera, color: ink, width: 18, height: 18),
                        const SizedBox(width: 6),
                        Text(r.media.want ? '关画面' : '开画面', style: TextStyle(color: ink, fontSize: 14, fontWeight: FontWeight.w500)),
                      ]),
                    ),
                  ),
                  const SizedBox(width: 8),
                  const PowerButton(),
                ],
              ),
            ),
          ),
          if (below) Padding(padding: const EdgeInsets.only(top: 6), child: _StatePill(hint)),
        ],
      );
    }

    // 摇杆下面那行字要的高：隔 6 + 一行 13 号字
    final labelH = 6 + 13 * 1.6 * k;
    // 两个摇杆，和它们中间的几排按键
    Widget sticks(BuildContext context, BoxConstraints area) {
      // 摇杆照原型 170；屏幕矮或者窄就小一点（中间至少留 300 宽）
      final s = math
          .min(170.0, math.min(area.maxHeight - labelH, (area.maxWidth - 300) / 2))
          .clamp(110.0, 170.0)
          .toDouble();
      Widget stick(Joystick j, String label) => HomeDim(
        off: sticksDimmed(r) || cantDrive(r),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            j,
            const SizedBox(height: 6),
            SizedBox(
              width: s,
              child: Text(
                label,
                textAlign: TextAlign.center,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  color: live ? Colors.white70 : Q.ink,
                  fontSize: 13,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ),
          ],
        ),
      );
      return Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          stick(
            Joystick(
              size: s,
              label: null,
              onChanged: (x, y) => r.setSticks(lx: x, ly: y),
            ),
            stickCapL(mode),
          ),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 8),
              child: LayoutBuilder(
                builder: (context, box) => Column(
                  children: [
                    // 姿势图和为什么没有画面，在顶栏和按钮之间的空处，不压到按钮上
                    Expanded(child: live ? const SizedBox.shrink() : const _NoVideoArea()),
                    // 按钮比空处还高（很矮的屏幕又有提醒条）就整体缩小，不溢出
                    ConstrainedBox(
                      constraints: BoxConstraints(maxHeight: box.maxHeight),
                      child: FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.bottomCenter,
                        child: SizedBox(
                          width: box.maxWidth,
                          child: HomeDim(off: cantDrive(r), child: controls(box)),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          // 右摇杆：走路只有左右（转身）；管头时上下也有用
          stick(
            Joystick(
              size: s,
              knob: Q.stickRight,
              vertical: mode != StickMode.walk,
              onChanged: (x, y) => r.setSticks(rx: x, ry: y),
            ),
            stickCapR(mode),
          ),
        ],
      );
    }

    return Stack(
      fit: StackFit.expand,
      children: [
        if (live)
          const VideoBox(cover: false)
        else
          const ColoredBox(color: Q.bg),
        SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 8),
            child: Column(
              children: [
                LayoutBuilder(builder: topBar),
                Expanded(
                  child: LayoutBuilder(
                    builder: (context, box) => Column(
                      children: [
                        // 屏幕矮、字又大时提醒条封顶（在里面滑着看），给摇杆留 110 和下面那行字
                        ConstrainedBox(
                          constraints: BoxConstraints(maxHeight: math.max(70, box.maxHeight - 110 - labelH)),
                          child: const _AlertStack([RecordingBar(dark: true), HomeAlert(landscape: true)]),
                        ),
                        Expanded(child: LayoutBuilder(builder: sticks)),
                      ],
                    ),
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
