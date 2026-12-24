import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'me_pages.dart' show fixBar, push;
import 'me_sys_misc.dart';
import 'me_update.dart';
import 'theme.dart';
import 'widgets.dart';

/// 看它身上零件的那几页（标定页六项、手柄、电池）共用的小东西。

/// 每一项最上面那张卡：[text] 大字说现在怎么样，[label] 小字说这是什么
class StatusCard extends StatelessWidget {
  final String text;
  final String? label;
  final Color? color;

  /// 大字下面还要放的：进度条、音量、补一句
  final List<Widget> below;
  const StatusCard(this.text, {super.key, this.label, this.color, this.below = const []});
  @override
  Widget build(BuildContext context) => QCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (label != null) Text(label!, style: tSmall),
        Text(text, style: tH2.copyWith(fontSize: 21, color: color)),
        ...below,
      ],
    ),
  );
}

/// 还在读：和 [StatusCard] 差不多高的一张卡，只转圈
const loadingCard = QCard(
  child: SizedBox(
    height: 60,
    child: Center(child: CircularProgressIndicator(strokeWidth: 2.6, color: Q.accent)),
  ),
);

/// 一行参数：名字在左、值在右；一行放不下时值换到下面，不挤成一条
Widget infoRow(String k, String v) => Container(
  width: double.infinity,
  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
  child: Wrap(
    alignment: WrapAlignment.spaceBetween,
    crossAxisAlignment: WrapCrossAlignment.center,
    spacing: 12,
    runSpacing: 2,
    children: [
      Text(k, style: tSmall),
      Text(v, style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600, height: 1.4)),
    ],
  ),
);

/// 页面底下一直在的一条：刚做成了什么，接着点哪里。[text] 是 null 就没有这一条
class PageWithBar extends StatelessWidget {
  final Widget page;
  final String? text, button;
  final VoidCallback? onTap;
  const PageWithBar({super.key, required this.page, this.text, this.button, this.onTap});

  @override
  Widget build(BuildContext context) => Column(
    children: [
      Expanded(child: MediaQuery.removePadding(context: context, removeBottom: text != null, child: page)),
      if (text != null)
        Material(
          color: Q.okSoft,
          child: SafeArea(
            top: false,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 60),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(18, 8, 14, 8),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        text!,
                        style: const TextStyle(color: Q.okInk, height: 1.4, fontWeight: FontWeight.w600),
                      ),
                    ),
                    if (button != null) ...[
                      const SizedBox(width: 10),
                      QButton.dark(button!, height: 42, expand: false, onTap: onTap),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
    ],
  );
}

/// App 里还做不了、要去电脑版做的事：一句话加「打开电脑版」。一页只放一处，在最下面
class DesktopOnly extends StatelessWidget {
  final String what;
  const DesktopOnly(this.what, {super.key});
  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(4, 18, 4, 8),
        child: Text(what, style: tSmall),
      ),
      QButton.light(
        '打开电脑版',
        onTap: openDesktopBlockedWhy(robotOf(context)) == null ? () => openDesktopStudio(context) : null,
      ),
    ],
  );
}

/// 它的软件太旧、没有这一项
Widget needUpdate(BuildContext context, {String what = '这一项'}) =>
    fixBar('$what要更新软件后才有', '去更新', () => push(context, const UpdatePage()), top: PaneScope.of(context) ? 0 : 10);

/// 是数字（不是 NaN / 无穷）才给，别的一律 null
num? numOf(dynamic v) => v is num && v.isFinite ? v : null;

Map<String, dynamic>? mapOf(dynamic v) =>
    v is Map ? Map<String, dynamic>.from(v) : null;

/// 数字转文字：整数不带小数点，别的最多 [digits] 位
String numText(num v, {int digits = 1}) {
  if (v == v.roundToDouble()) return v.round().toString();
  return v.toStringAsFixed(digits);
}

/// Studio 推的某一种帧，太旧的不算（页面关过、Studio 不再推时，上一次留下的不能当成现在的读数）
Map<String, dynamic>? freshFrame(Robot r, String t, {int maxAgeMs = 3000}) {
  final f = r.frame(t);
  final at = r.lastFrameAt[t];
  if (f == null || at == null) return null;
  if (DateTime.now().difference(at).inMilliseconds > maxAgeMs) return null;
  return f;
}

/// 手柄整份快照（平时 1 秒一帧），太旧的不算
Map<String, dynamic>? freshPad(Robot r, {int maxAgeMs = 5000}) {
  final s = r.padSnapshot;
  final at = r.lastFrameAt['pad'];
  if (s == null || at == null) return null;
  if (DateTime.now().difference(at).inMilliseconds > maxAgeMs) return null;
  return s;
}

/// 这一页开着的时候，告诉 Studio「现在在看哪一页」（心跳里的 route / pad_visible），它才推这一页要的帧；
/// 页面关了自动还原。只影响 Studio 推什么，不接管舵机总线、不让 microduck 动。
/// [watchPad]：每 2 秒续一次「有人在看手柄」（pad.op watch，和电脑版手柄页一样）。Studio 这时才去读
/// 记着哪些手柄、手柄有没有输入；不续的话这些 20 秒后就变成「读不到」。
/// [enabled] 为 false 时不占这个 route（比如别人正在调舵机时，不能让 Studio 以为这边也在看舵机页）。
class StudioView extends StatefulWidget {
  final String route;
  final bool padVisible, watchPad, enabled;
  final Widget child;
  const StudioView({
    super.key,
    required this.route,
    this.padVisible = false,
    this.watchPad = false,
    this.enabled = true,
    required this.child,
  });
  @override
  State<StudioView> createState() => _StudioViewState();
}

class _StudioViewState extends State<StudioView> {
  late final Robot _robot;
  int? _view;
  Timer? _watch;
  bool _sending = false, _logged = false;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    if (widget.enabled) _enter();
  }

  @override
  void didUpdateWidget(StudioView old) {
    super.didUpdateWidget(old);
    if (old.enabled != widget.enabled ||
        old.route != widget.route ||
        old.padVisible != widget.padVisible ||
        old.watchPad != widget.watchPad) {
      _leave();
      if (widget.enabled) _enter();
    }
  }

  @override
  void dispose() {
    _leave();
    super.dispose();
  }

  void _enter() {
    _view = _robot.studio.enterView(
      route: widget.route,
      padVisible: widget.padVisible,
    );
    if (widget.watchPad) {
      _tick();
      _watch = Timer.periodic(const Duration(seconds: 2), (_) => _tick());
    }
  }

  void _leave() {
    _watch?.cancel();
    _watch = null;
    final v = _view;
    _view = null;
    if (v != null) _robot.studio.leaveView(v);
  }

  Future<void> _tick() async {
    // App 在后台时不续租（Robot.studioPad 也会挡），也不往指令记录里记
    if (!_robot.studio.visible) return;
    if (_sending || !_robot.studioReady) return;
    _sending = true;
    String result;
    try {
      await _robot.studioPad({
        'op': 'watch',
      }, timeout: const Duration(seconds: 3));
      result = 'ok（这一页开着时每 2 秒续一次，只记这一条）';
    } catch (e) {
      result = '失败：${describe(e)}';
    }
    _sending = false;
    // 续租一秒不到一次，指令记录里只留第一条
    if (!_logged) {
      _logged = true;
      _robot.logCmd('pad.op watch', null, 'Studio', result, 0);
    }
  }

  @override
  Widget build(BuildContext context) => widget.child;
}
