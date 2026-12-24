import 'package:material_ui/material_ui.dart';

import '../robot/calib_save.dart';
import '../robot/calib_zero.dart';
import '../robot/errors.dart';
import '../robot/motion.dart';
import '../robot/robot.dart';
import 'home_power.dart';
import 'home_states.dart';
import 'nav.dart';
import 'pair.dart';
import 'theme.dart';
import 'widgets.dart';

// 「现在是哪一只」在全 App 的样子：名字、状态点、标题旁边的小牌子；还有连它、换一只。

/// 连得怎么样，用颜色说：绿 = 已连上，橙 = 只连了蓝牙或者要登录，红 = 断开了，灰 = 没连
Color linkColor(DuckLink l) => switch (l) {
  DuckLink.on => Q.ok,
  DuckLink.bleOnly || DuckLink.login => Q.orange,
  DuckLink.lost => Q.danger,
  _ => Q.ink3,
};

/// 名字旁边的状态点；正在连、正在关机时转圈
class LinkDot extends StatelessWidget {
  final double size;
  const LinkDot({super.key, this.size = 8});
  @override
  Widget build(BuildContext context) {
    final l = robotOf(context).link;
    if (l == DuckLink.connecting || l == DuckLink.poweringOff) {
      return SizedBox(
        width: size + 2,
        height: size + 2,
        child: const CircularProgressIndicator(strokeWidth: 1.6, color: Q.ink2),
      );
    }
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(color: linkColor(l), shape: BoxShape.circle),
    );
  }
}

/// 鸭子的名字 microduck-3F2A：前半截淡，后 4 位加粗，好几只时一眼看后面。放不下就整体缩小，后 4 位从不截掉
class DuckName extends StatelessWidget {
  /// 哪一只的后 4 位；只按 IP 连过的不知道，是 null
  final String? tail;
  final double size;

  /// 压在画面上时用白字
  final Color ink;
  const DuckName(this.tail, {super.key, this.size = 17, this.ink = Q.ink});
  @override
  Widget build(BuildContext context) {
    final t = tail;
    return FittedBox(
      fit: BoxFit.scaleDown,
      alignment: Alignment.centerLeft,
      child: Text.rich(
        TextSpan(
          children: t == null
              ? [const TextSpan(text: 'microduck')]
              : [
                  TextSpan(
                    text: 'microduck-',
                    style: TextStyle(fontWeight: FontWeight.w500, color: ink.withValues(alpha: 0.62)),
                  ),
                  TextSpan(text: t),
                ],
        ),
        maxLines: 1,
        softWrap: false,
        style: TextStyle(fontSize: size, fontWeight: FontWeight.w700, color: ink, height: 1.25),
      ),
    );
  }
}

/// 名字下面那一行：它的 IP（[Robot.ipLine]）。放不下就整体缩小，数字从不截掉；不知道就不占地方
class DuckIp extends StatelessWidget {
  final String? line;
  final double size;
  const DuckIp(this.line, {super.key, this.size = 13});
  @override
  Widget build(BuildContext context) => line == null
      ? const SizedBox.shrink()
      : FittedBox(
          fit: BoxFit.scaleDown,
          alignment: Alignment.centerLeft,
          child: Text(
            line!,
            maxLines: 1,
            softWrap: false,
            style: TextStyle(fontSize: size, fontWeight: FontWeight.w500, color: Q.inkm, height: 1.3),
          ),
        );
}

/// 鸭子的圆头像（和 App 图标同一张）。没连上时变淡
class DuckAvatar extends StatelessWidget {
  final double size;
  final bool dim;
  const DuckAvatar({super.key, this.size = 40, this.dim = false});
  @override
  Widget build(BuildContext context) => Opacity(
    opacity: dim ? 0.45 : 1,
    child: ClipOval(
      child: Container(
        width: size,
        height: size,
        color: const Color(0xFFFFE9C7),
        child: Image.asset('assets/img/avatar.png', fit: BoxFit.cover, excludeFromSemantics: true),
      ),
    ),
  );
}

/// 标题旁边的小牌子：头像、后 4 位、状态点。点了进它的设备页
class DuckTag extends StatelessWidget {
  const DuckTag({super.key});
  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final k = r.current;
    return Semantics(
      button: true,
      label: k == null ? '加一只' : '${k.label}，${r.connText}',
      child: Material(
        color: Q.card,
        shape: const StadiumBorder(side: BorderSide(color: Q.line)),
        child: InkWell(
          customBorder: const StadiumBorder(),
          onTap: () => openDuck(context),
          child: ExcludeSemantics(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(5, 5, 12, 5),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const DuckAvatar(size: 32),
                  const SizedBox(width: 7),
                  Text(
                    k == null ? '加一只' : (k.tail ?? 'microduck'),
                    style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
                  ),
                  if (k != null) ...[const SizedBox(width: 7), const LinkDot()],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// 标定、语音、功能三页最上面一行：标题、现在是哪一只、红色「卸力」
class TabHead extends StatelessWidget {
  final String title;
  const TabHead(this.title, {super.key});
  @override
  Widget build(BuildContext context) => Row(
    children: [
      Expanded(child: Text(title, style: tTitle, maxLines: 1)),
      const DuckTag(),
      const SizedBox(width: 8),
      const RelaxButton(),
    ],
  );
}

// ---------------------------------------------------------------------------
// 连它、换一只

void _armPin(BuildContext context, Robot r) {
  // PIN 对话框挂在根导航上：连接中途页面被换掉也能弹出来
  final root = Navigator.of(context, rootNavigator: true);
  r.askPin = (left) => askPinDialog(root.context, left);
}

/// 连现在这一只；一只都没加过就去加。没连上的原因写在遥控页的黑条和设备页上
Future<void> connectDuck(BuildContext context) async {
  final r = RobotScope.read(context);
  if (r.current == null) return openAddDuck(context);
  _armPin(context, r);
  await r.reconnect();
}

/// 换 WiFi 只能走蓝牙（官方的 net.connect 不收 WiFi 来的）：靠 WiFi 连着它时，单独把蓝牙连上，WiFi 不断
Future<void> connectBle(BuildContext context) async {
  final r = RobotScope.read(context), k = r.current;
  if (k == null || !r.anyLink) return connectDuck(context);
  if (k.ipOnly) return openAddDuck(context); // 只记得地址，不知道附近哪一只是它
  _armPin(context, r);
  try {
    await r.connect(k.id, k.name);
  } catch (e) {
    if (!isMoot(e) && r.connectError == null) r.toast(describe(e), bad: true);
  }
}

/// 换到记着的另一只：回遥控页，名字马上变，然后去连
Future<void> switchDuck(BuildContext from, KnownRobot k) async {
  final context = Navigator.of(from, rootNavigator: true).context; // 问话时转屏，点的那一排会被换掉
  final r = RobotScope.read(context);
  if (r.current?.id == k.id) {
    goTab(context, HomeTab.remote);
    if (!r.anyLink) await connectDuck(context);
    return;
  }
  if (!await mayLeaveDuck(context) || !context.mounted) return;
  _armPin(context, r);
  goTab(context, HomeTab.remote);
  await r.use(k);
}

/// 断开现在这只，先问一句：还记着它，不会自己连回去
Future<void> hangUpDuck(BuildContext from) async {
  final context = Navigator.of(from, rootNavigator: true).context;
  final r = RobotScope.read(context), no = r.duckNo;
  if (await mayLeaveDuck(context, to: '断开') && no == r.duckNo) r.hangUp();
}

/// 要离开现在这只了（换一只、连一只新的、断开），能走才返回 true。[to]：话里怎么说这件事。
/// 正在录或播放时先不让走；它开着会自己走的玩法时先问一句，不然它会接着自己走。
Future<bool> mayLeaveDuck(BuildContext context, {String to = '换'}) async {
  final r = RobotScope.read(context);
  final m = MotionService.peek(r);
  if (m != null && m.mine && (m.recording || m.playing)) {
    r.toast(m.recording ? '正在录动作，先停下再$to' : '正在播放动作，先停下再$to', bad: true);
    return false;
  }
  // 断着的不拦：它要是断电了，等它存完要等五分钟。已经在存的，换走了它也会自己存完
  if (CalibSaver.of(r).running && r.studioReady) {
    r.toast('正在保存，等它存完再$to', bad: true);
    return false;
  }
  // 腿还撑着、主程序停着：换走就没人管了
  if (ZeroDesk.of(r).live) {
    r.toast('正在调舵机，先退出再$to', bad: true);
    return false;
  }
  final roaming = await _roaming(r);
  if (!context.mounted) return false;
  if (roaming.isEmpty) {
    return to != '断开' ||
        await confirmSheet(context, title: '断开 ${r.duckName}？', body: '它在走的话会先停下。它不会关机，点「连接」就能连回来。', ok: '断开', danger: true);
  }
  final off = await askSheet3(
    context,
    title: '${r.duckName} 还会自己走',
    lines: ['它开着「${roaming.values.join('、')}」，${to == '换' ? '换走' : to}以后没人看着它。'],
    ok: '关掉再$to',
    okColor: Q.solid,
    no: '直接$to',
  );
  if (off == null || !context.mounted) return false;
  if (off) {
    for (final g in roaming.keys) {
      final ok = g == 'follow'
          ? await r.run(
              '关掉跟随',
              () => r.studioPad({'op': 'follow', 'on': false}, timeout: const Duration(seconds: 10), log: true),
              no: '没关掉',
            )
          : await r.setGame(g, false);
      if (!ok || !context.mounted) return false; // 没关成：原因 run 已经说了，先不换
    }
  }
  return true;
}

/// 现在这只开着哪些会自己走的玩法。没连着就问不到，当作没有
Future<Map<String, String>> _roaming(Robot r) async {
  if (!r.anyLink) return const {};
  if (r.linked) {
    try {
      await r.readGames().timeout(const Duration(seconds: 1));
    } catch (_) {}
  }
  return modesOn(r);
}

/// 刚按 IP 连上一只、又认不出是记着的哪一只：问一句，对上了就并成一只，名字后面有那 4 位
Future<void> askWhichDuck(BuildContext context) async {
  final r = RobotScope.read(context);
  final me = r.current;
  if (me == null || !me.ipOnly) return;
  final may = [
    for (final k in r.known)
      if (!k.ipOnly && (k.host == null || me.host == null)) k,
  ];
  if (may.isEmpty) return;
  final k = await showModalBottomSheet<KnownRobot>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    backgroundColor: Colors.transparent,
    builder: (c) => Container(
      margin: const EdgeInsets.all(12),
      padding: const EdgeInsets.fromLTRB(20, 22, 20, 16),
      decoration: BoxDecoration(color: Q.card, borderRadius: BorderRadius.circular(26)),
      child: SafeArea(
        top: false,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('刚连上的是哪一只？', style: tH2.copyWith(fontSize: 20)),
              const SizedBox(height: 8),
              Row(
                children: [
                  const Expanded(child: Text('分不清就让它叫一声', style: tBody)),
                  QButton.soft('叫一声', height: 40, expand: false, onTap: () => r.sound('chirp', '叫一声')),
                ],
              ),
              const SizedBox(height: 14),
              for (final e in may)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: QButton.light(e.label, onTap: () => Navigator.pop(c, e)),
                ),
              QButton.soft('都不是，是新的一只', onTap: () => Navigator.pop(c)),
            ],
          ),
        ),
      ),
    ),
  );
  if (k != null && r.current?.id == me.id) r.sameAs(k);
}
