// 录一段动作、播放、灵动。数据和指令在 lib/robot/motion.dart。
import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/motion.dart';
import '../robot/robot.dart';
import 'func_play.dart';
import 'home_states.dart' show tapStandKey;
import 'me_pages.dart';
import 'theme.dart';
import 'widgets.dart';

const _recRed = Color(0xFFFF4D3D);

/// 别的手机、电脑占着动作功能
const _others = '另一台设备正在用，等它停下';

/// 遥控页上「正在录」的横条（原型 H6）；没在录的时候什么都不画。dark：横屏深色底上用。
/// 另外两种时候也画：正在播放（它在自己动，这里能马上停）、录完了还没保存（到 60 秒自己停的也算）。
class RecordingBar extends StatefulWidget {
  final bool dark;
  const RecordingBar({super.key, this.dark = false});

  @override
  State<RecordingBar> createState() => _RecordingBarState();
}

class _RecordingBarState extends State<RecordingBar> {
  late final MotionService _svc;

  @override
  void initState() {
    super.initState();
    _svc = MotionService.of(RobotScope.read(context));
    _svc.enter(MotionSpot.remote);
  }

  @override
  void dispose() {
    _svc.leave(MotionSpot.remote);
    super.dispose();
  }

  void _openPage() => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const FuncRecordPage()));

  Future<void> _finish() async {
    final st = await _svc.finishRecording();
    if (st == 'draft' && mounted) _openPage();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _svc,
    builder: (context, _) {
      final s = _svc;
      if (s.unavailableWhy != null || !s.mine) return const SizedBox.shrink();
      final busy = s.pending != null;
      String title, btn;
      String? sub;
      VoidCallback? onTap;
      var dot = _recRed;
      if (s.recording) {
        title = '${_labels[s.state]} ${motionTime(s.elapsed)} / 1:00';
        btn = '停止';
        onTap = busy ? null : _finish;
      } else if (s.playing) {
        final total = s.duration;
        title = '${_labels[s.state]} ${motionTime(s.elapsed)}${total == null ? '' : ' / ${motionTime(total)}'}';
        sub = _round(s);
        btn = '停止';
        onTap = () => s.stop();
        dot = Q.accent2;
      } else if (s.state == 'draft') {
        title = '录好了，还没保存';
        btn = '去保存';
        onTap = _openPage;
        dot = Q.accent2;
      } else {
        return const SizedBox.shrink();
      }
      final bar = Semantics(
        container: true,
        liveRegion: true,
        child: Container(
          margin: widget.dark ? const EdgeInsets.only(top: 8) : const EdgeInsets.only(bottom: 10),
          padding: const EdgeInsets.fromLTRB(14, 6, 6, 6),
          decoration: BoxDecoration(
            color: widget.dark ? Colors.black.withValues(alpha: 0.62) : Q.solid,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Row(
            children: [
              Container(
                width: 10,
                height: 10,
                decoration: BoxDecoration(color: dot, shape: BoxShape.circle),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: Colors.white, fontSize: 14, fontWeight: FontWeight.w600),
                    ),
                    if (sub != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 1),
                        child: Text(sub, style: TextStyle(color: Colors.white.withValues(alpha: 0.7), fontSize: 12, height: 1.3)),
                      ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              _SmallBtn(btn, onTap: onTap),
            ],
          ),
        ),
      );
      return widget.dark ? ConstrainedBox(constraints: const BoxConstraints(maxWidth: 560), child: bar) : bar;
    },
  );
}

/// 现在在干什么
const _labels = {
  'recording': '正在录',
  'record_paused': '录制暂停了',
  'playing': '正在播放',
  'play_paused': '播放暂停了',
};

/// 播放好几次时，现在第几次
String? _round(MotionService s) {
  final loop = s.loop, loops = s.loops;
  return s.playing && loop != null && loops != null && loops > 1 ? '第 $loop / $loops 次' : null;
}

const _livelySub = '头和嘴会随便动动';

/// 玩法「灵动」那一行。开不了的时候开关是灰的，小字写原因。
class LivelyToggle extends StatefulWidget {
  /// 这一页最上面已经说了为什么动不了，这里不再说一遍
  final bool quiet;
  const LivelyToggle({super.key, this.quiet = false});

  @override
  State<LivelyToggle> createState() => _LivelyToggleState();
}

class _LivelyToggleState extends State<LivelyToggle> {
  late final MotionService _svc;

  @override
  void initState() {
    super.initState();
    _svc = MotionService.of(RobotScope.read(context));
    _svc.enter(MotionSpot.actions);
  }

  @override
  void dispose() {
    _svc.leave(MotionSpot.actions);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _svc,
    builder: (context, _) {
      final s = _svc;
      final on = s.livelyOn;
      final blocked = s.livelyBlocked;
      if (blocked == lackUpdate) return lackRow(context, Icons.lightbulb_outline, '灵动', _livelySub, lackUpdate);
      // 随乐律动是这条连接开的：打开灵动时先把它关掉
      final music = s.unavailableWhy == null && s.idleRunning && s.idleKind == 'music' && s.mine;
      final canOff = on && s.mine && s.unavailableWhy == null;
      final canOn = !on && (blocked == null || music);
      final why = widget.quiet || canOff || canOn ? null : (s.other ? _others : blocked);
      return QRow(
        icon: Icons.lightbulb_outline,
        title: '灵动',
        sub: why ?? (canOff ? '离开遥控和功能页就停' : (music ? '打开会先关掉随乐律动' : _livelySub)),
        subColor: why == null ? null : Q.warnInk,
        trailing: Switch(
          value: on,
          onChanged: s.pending == null && (canOff || canOn) ? (v) => s.setLively(v) : null,
        ),
      );
    },
  );
}

/// 录一段动作、播放（原型 F3 / F3a）。
class FuncRecordPage extends StatefulWidget {
  const FuncRecordPage({super.key});

  @override
  State<FuncRecordPage> createState() => _FuncRecordPageState();
}

class _FuncRecordPageState extends State<FuncRecordPage> {
  late final Robot _robot;
  late final MotionService _svc;
  late final int _view;
  final _name = TextEditingController();
  int _loops = 1;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _svc = MotionService.of(_robot);
    _svc.enter(MotionSpot.page);
    // 这一页开着时让 Studio 把手柄快照推快一点（10 Hz），计时和列表跟得上
    _view = _robot.studio.enterView(padVisible: true);
    _name.addListener(_typed);
  }

  @override
  void dispose() {
    _svc.leave(MotionSpot.page);
    _robot.studio.leaveView(_view);
    _name.dispose();
    super.dispose();
  }

  void _typed() => setState(() {});

  /// 开始录就回遥控页去操作，「正在录」和停止在那一页最上面
  Future<void> _start() async {
    if (!await _svc.startRecording() || !mounted) return;
    Navigator.of(context).maybePop();
    _svc.goRemote.go();
  }

  Future<void> _save() async {
    final ok = await _svc.saveDraft(_name.text);
    if (!ok || !mounted) return;
    _name.clear();
    FocusScope.of(context).unfocus();
  }

  Future<void> _discard() async {
    final ok = await confirmSheet(context, title: '这段不要了？', body: '扔掉就找不回来', ok: '扔掉', danger: true);
    if (ok) await _svc.discardDraft();
  }

  Future<void> _edit(MotionClip c) async {
    final res = await showModalBottomSheet<(String, String)>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _ClipSheet(clip: c),
    );
    if (res == null || !mounted) return;
    if (res.$1 == 'rename') {
      await _svc.rename(c, res.$2);
      return;
    }
    final ok = await confirmSheet(context, title: '删除「${c.name}」？', body: '删了找不回来', ok: '删除', danger: true);
    if (ok) await _svc.remove(c);
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _svc,
    builder: (context, _) {
      final s = _svc;
      final un = s.unavailableWhy;
      // 正在录、正在播放、等着保存：最上面就是那张卡，别的话都不放
      final busy = un == null && (s.recording || s.playing || s.state == 'draft');
      return SubPage(
        relax: true,
        title: '录一段动作',
        children: [
          if (un == lackUpdate)
            fixBar(lackUpdate, '去更新', () => openLack(context, lackUpdate))
          else if (un != null)
            studioBlocker(context) ?? footNote('正在读…')
          else ...[
            if (!busy) ?_blocker(context, s),
            const SizedBox(height: 10),
            if (s.state == 'draft')
              _draftCard(s)
            else if (busy)
              _liveCard(s)
            else
              _startCard(s),
            ?_trouble(s),
            ..._library(s),
            details([
              if (s.other) '占着的是${s.otherBy}',
              ?s.serverError,
              ?s.postureLabel,
              ?s.lastResult,
              ?s.libraryWarning,
            ]),
          ],
        ],
      );
    },
  );

  /// 现在录不了、放不了：怎么了、点哪里
  Widget? _blocker(BuildContext context, MotionService s) {
    final b = moveBlocker(context);
    if (b != null) return b;
    final why = s.other ? _others : s.recordBlocked;
    if (why == null) return null;
    // 刚做过踢腿、翻滚这些，要先站住再走一次
    if (why.contains('「站立锁定」')) return fixBar(why, '站立锁定', () => tapStandKey(context));
    return noteCard(why, warn: true);
  }

  /// 上一次没做成的，换成一句人话；原话在「详细信息」里
  Widget? _trouble(MotionService s) {
    final err = s.serverError, pose = s.postureLabel;
    final String say;
    if (err != null) {
      final t = refusalText(err);
      say = RegExp('No space|Errno 28').hasMatch(err) ? '没存上，它的存储满了' : (t == err ? '没做成，再试一次' : t);
    } else if (pose != null && RegExp('未知|超过').hasMatch(pose)) {
      say = '坐下 / 站起没做好，后面的没做';
    } else {
      return null;
    }
    return footNote(say, color: Q.warnInk);
  }

  Widget _startCard(MotionService s) {
    // 它自己在动（灵动，或者电脑版里开的随乐律动）：录得了，播放不了
    final idle = s.idleRunning && s.mine ? (s.livelyOn ? '灵动' : '随乐律动') : null;
    return QCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          QButton(
            '● 开始录制',
            height: 52,
            busy: s.pending == 'record_start',
            onTap: s.recordBlocked == null && s.pending == null && s.clips.length < 20 ? _start : null,
          ),
          const SizedBox(height: 10),
          if (s.clips.length >= 20)
            Text('存满了，先删一段再录', style: tSmall.copyWith(color: Q.warnInk))
          else
            const Text('最多 60 秒，离开遥控和功能页就停。踢腿、翻滚、深蹲、抖一抖、捡东西、情绪和「呜哇」录不进去。', style: tSmall),
          if (idle != null)
            Padding(
              padding: const EdgeInsets.only(top: 14),
              child: Row(
                children: [
                  Expanded(child: Text('$idle开着，停了才能播放', style: tBody)),
                  const SizedBox(width: 10),
                  QButton.soft('停止$idle', height: 42, expand: false, busy: s.pending == 'stop', onTap: () => s.stop()),
                ],
              ),
            ),
        ],
      ),
    );
  }

  /// 正在录、正在播放：到几秒了，和最显眼的「停止」
  Widget _liveCard(MotionService s) {
    final rec = s.recording;
    final el = s.elapsed, total = rec ? 60.0 : s.duration;
    final round = _round(s);
    return QCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              _Tag(_labels[s.state]!, hot: rec),
              const Spacer(),
              if (round != null) Text(round, style: const TextStyle(fontSize: 13, color: Q.ink2)),
            ],
          ),
          const SizedBox(height: 10),
          Text.rich(
            TextSpan(
              text: '${motionTime(el)} ',
              style: const TextStyle(fontSize: 34, fontWeight: FontWeight.w700, letterSpacing: 0.5, color: Q.ink),
              children: [
                if (total != null)
                  TextSpan(
                    text: '/ ${rec ? '1:00' : motionTime(total)}',
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w400, letterSpacing: 0, color: Q.ink2),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: Container(
              height: 8,
              color: Q.field,
              alignment: Alignment.centerLeft,
              child: FractionallySizedBox(
                widthFactor: total == null || total <= 0 ? 0 : clamp01(el / total),
                child: Container(color: rec ? _recRed : Q.accent),
              ),
            ),
          ),
          const SizedBox(height: 16),
          if (s.mine)
            QButton.danger(
              '停止',
              height: 56,
              icon: Icons.stop_rounded,
              busy: s.pending == 'record_finish' || s.pending == 'stop',
              // 正在放的随时能停；正在录的等别的指令回了话再停
              onTap: rec ? (s.pending != null ? null : () => s.finishRecording()) : () => s.stop(),
            )
          else
            const Text(_others, style: TextStyle(fontSize: 14, color: Q.warnInk)),
        ],
      ),
    );
  }

  Widget _draftCard(MotionService s) {
    final secs = s.draft?.seconds, why = s.draft?.reason ?? '';
    final full = why.contains('60 秒');
    // 自己点的停止，它说的是「录制结束，尚未保存」；别的都是中途断了
    final cut = why.isNotEmpty && !full && !why.startsWith('录制结束，尚未保存');
    final can = s.pending == null;
    return QCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '${cut ? '录到一半停了' : '录好了'}，还没保存',
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600, color: Q.ink),
          ),
          const SizedBox(height: 4),
          if (full)
            const Text('录满 60 秒，自动停了', style: tBody)
          else if (secs != null)
            Text(motionTime(secs), style: tBody),
          const SizedBox(height: 14),
          if (s.other)
            const Text('现在还不能保存。刚才断过的话，等半分钟；别的设备录的，去那边保存。', style: TextStyle(fontSize: 14, height: 1.5, color: Q.warnInk))
          else ...[
            TextField(
              controller: _name,
              maxLength: 32,
              textInputAction: TextInputAction.done,
              decoration: const InputDecoration(hintText: '起个名字，比如：打招呼', counterText: ''),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: QButton(
                    '保存',
                    height: 50,
                    busy: s.pending == 'save',
                    onTap: can && _name.text.trim().isNotEmpty ? _save : null,
                  ),
                ),
                const SizedBox(width: 8),
                QButton.light('不要了', height: 50, expand: false, busy: s.pending == 'discard', onTap: can ? _discard : null),
              ],
            ),
          ],
        ],
      ),
    );
  }

  List<Widget> _library(MotionService s) {
    final clips = s.clips;
    final free = !s.other && s.pending == null;
    final canPlay = free && s.state == 'idle', canEdit = free && !s.running;
    final bad = s.libraryWarning, n = bad == null ? null : RegExp(r'\d+').firstMatch(bad)?.group(0);
    return [
      SectionTitle(
        '存好的动作',
        // 20 段是 Studio 定的上限（motion_store.py MAX_RECORDINGS）
        trailing: clips.isEmpty ? null : Text('${clips.length} / 20 段', style: tSmall),
      ),
      if (clips.isEmpty)
        const QCard(child: Text('还没有存好的动作', style: tBody))
      else ...[
        const Padding(
          padding: EdgeInsets.fromLTRB(4, 0, 4, 10),
          child: Text('播放时它会自己走，路线会有点不一样。放在地上，周围留空。', style: TextStyle(fontSize: 13, height: 1.45, color: Q.warnInk)),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(4, 0, 4, 10),
          child: Row(
            children: [
              const Text('播放几次', style: TextStyle(fontSize: 14, color: Q.ink)),
              const SizedBox(width: 12),
              Expanded(
                child: _Seg(value: _loops, onChanged: (v) => setState(() => _loops = v)),
              ),
            ],
          ),
        ),
        QGroup([for (final c in clips) _clipRow(c, canPlay, canEdit)]),
      ],
      if (bad != null) footNote('有${n == null ? '几' : ' $n '}段打不开，别的能用', color: Q.warnInk),
    ];
  }

  /// 存好的一段：点它就播放，右边「⋯」里改名、删除
  /// 正在播放的那一行自己变成停止键：存得多时，最上面那个「停止」滑出屏幕了
  Widget _clipRow(MotionClip c, bool canPlay, bool canEdit) {
    final now = _svc.playing && _svc.mine && _svc.playId == c.id;
    return Row(
      children: [
        Expanded(
          child: Opacity(
            opacity: canPlay || now ? 1 : 0.45,
            child: InkWell(
              onTap: now ? () => _svc.stop() : (canPlay ? () => _svc.play(c, _loops) : null),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(14, 12, 4, 12),
                child: Row(
                  children: [
                    Icon(now ? Icons.stop_circle_rounded : Icons.play_circle_fill_rounded, size: 34, color: now ? Q.dangerInk : Q.accent),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            c.name.isEmpty ? '（没有名字）' : c.name,
                            style: const TextStyle(fontSize: 15, height: 1.35, fontWeight: FontWeight.w500, color: Q.ink),
                          ),
                          const SizedBox(height: 2),
                          Text(now ? '正在播放，点这里停' : motionTime(c.seconds), style: now ? tSmall.copyWith(color: Q.dangerInk) : tSmall),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
        IconButton(tooltip: '改名、删除', onPressed: canEdit ? () => _edit(c) : null, icon: const Icon(Icons.more_horiz)),
        const SizedBox(width: 4),
      ],
    );
  }
}

/// 卡片左上角的小牌子（正在录 / 正在播放）
class _Tag extends StatelessWidget {
  final String text;
  final bool hot;
  const _Tag(this.text, {this.hot = false});

  @override
  Widget build(BuildContext context) => Container(
    height: 24,
    padding: const EdgeInsets.symmetric(horizontal: 10),
    decoration: BoxDecoration(
      color: hot ? _recRed : Q.accent,
      borderRadius: BorderRadius.circular(12),
    ),
    // 用 widthFactor 1 居中：写成 Container 的 alignment 会撑满一整行
    child: Center(
      widthFactor: 1,
      child: Text(
        text,
        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w500, color: Colors.white),
      ),
    ),
  );
}

/// 44 高的浅色小按钮（录制条上的「停止」「去保存」）
class _SmallBtn extends StatelessWidget {
  final String text;
  final VoidCallback? onTap;
  const _SmallBtn(this.text, {this.onTap});

  @override
  Widget build(BuildContext context) => Opacity(
    opacity: onTap == null ? 0.45 : 1,
    child: Material(
      color: Q.bg,
      borderRadius: BorderRadius.circular(22),
      child: InkWell(
        borderRadius: BorderRadius.circular(22),
        onTap: onTap,
        child: Container(
          height: 44,
          padding: const EdgeInsets.symmetric(horizontal: 16),
          alignment: Alignment.center,
          child: Text(
            text,
            style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: Q.ink),
          ),
        ),
      ),
    ),
  );
}

/// 播放次数：1 次 / 3 次 / 5 次（Studio 只收这三个数）
class _Seg extends StatelessWidget {
  final int value;
  final ValueChanged<int> onChanged;
  const _Seg({required this.value, required this.onChanged});

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(3),
    decoration: BoxDecoration(color: Q.field, borderRadius: BorderRadius.circular(18)),
    child: Row(
      children: [
        for (final n in const [1, 3, 5])
          Expanded(
            child: Semantics(
              button: true,
              selected: n == value,
              child: GestureDetector(
                behavior: HitTestBehavior.opaque,
                onTap: () => onChanged(n),
                child: Container(
                  height: 32,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: n == value ? Q.card : null,
                    borderRadius: BorderRadius.circular(15),
                    boxShadow: n == value
                        ? [BoxShadow(color: Q.ink.withValues(alpha: 0.12), blurRadius: 6, offset: const Offset(0, 2))]
                        : null,
                  ),
                  child: Text(
                    '$n 次',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: n == value ? FontWeight.w700 : FontWeight.w500,
                      color: Q.ink,
                    ),
                  ),
                ),
              ),
            ),
          ),
      ],
    ),
  );
}

/// 存好的动作右边「⋯」弹的卡片：改名、删除。返回 ('rename', 新名字) 或 ('delete', '')
class _ClipSheet extends StatefulWidget {
  final MotionClip clip;
  const _ClipSheet({required this.clip});

  @override
  State<_ClipSheet> createState() => _ClipSheetState();
}

class _ClipSheetState extends State<_ClipSheet> {
  late final _name = TextEditingController(text: widget.clip.name);

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.clip;
    final n = _name.text.trim();
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: Container(
        margin: const EdgeInsets.all(12),
        padding: const EdgeInsets.fromLTRB(20, 22, 20, 16),
        decoration: BoxDecoration(color: Q.card, borderRadius: BorderRadius.circular(26)),
        child: SafeArea(
          top: false,
          left: false, // 卡片居中，碰不到挖孔：左右不用再让，不然内容会偏到一边
          right: false,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                TextField(
                  controller: _name,
                  maxLength: 32,
                  onChanged: (_) => setState(() {}),
                  decoration: const InputDecoration(hintText: '起个新名字', counterText: ''),
                ),
                const SizedBox(height: 14),
                QButton(
                  '改名',
                  height: 48,
                  onTap: n.isNotEmpty && n != c.name ? () => Navigator.pop(context, ('rename', n)) : null,
                ),
                const SizedBox(height: 8),
                QButton(
                  '删除',
                  height: 48,
                  bg: Q.field,
                  fg: Q.dangerInk,
                  onTap: () => Navigator.pop(context, ('delete', '')),
                ),
                const SizedBox(height: 8),
                QButton.soft('取消', onTap: () => Navigator.pop(context)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
