import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/motion.dart';
import '../robot/robot.dart';
import 'ducks.dart';
import 'favorites.dart';
import 'func_manage.dart';
import 'func_play.dart';
import 'func_record.dart';
import 'func_stunts.dart';
import 'home_states.dart';
import 'me_pages.dart';
import 'nav.dart';
import 'voice_brain.dart';
import 'theme.dart';
import 'widgets.dart';

/// 功能，分三块：玩法（自己会玩的）、动作（动作、组合动作、更多）、表情（头、声音、情绪）
class ActionsPage extends StatefulWidget {
  const ActionsPage({super.key});
  @override
  State<ActionsPage> createState() => _ActionsPageState();
}

class _ActionsPageState extends State<ActionsPage> {
  /// 刚让它做的动作（卡片上画一圈）
  String? _doing;
  Timer? _doingTimer;

  /// 自己编的组合动作多了先收起来
  bool _allCombos = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final r = RobotScope.read(context);
      if (r.anyLink) r.readGames();
    });
  }

  @override
  void dispose() {
    _doingTimer?.cancel();
    super.dispose();
  }

  /// 点动作卡。microduck 不回报动作做完没有，那一圈照原型在它收下以后留 2.2 秒。
  Future<void> _runSkill(String id) async {
    final ok = await RobotScope.read(context).skill(id);
    if (!ok || !mounted) return;
    setState(() => _doing = id);
    _doingTimer?.cancel();
    _doingTimer = Timer(const Duration(milliseconds: 2200), () {
      if (mounted) setState(() => _doing = null);
    });
  }

  /// 「坐下 / 站起」：软着、坐着时这个键是让它站起来，躺着就先问一次（和遥控页一样）。
  Future<void> _sit() async {
    final r = RobotScope.read(context);
    if (mayRise(r) && !await okToStand(context)) return;
    r.sit();
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final fav = FavService.of(r), nav = NavState.of(r);
    final blk = moveBlocker(context);
    final off = !r.anyLink;
    final motion = playMotion(r);
    // 这次连接还没读到玩法开没开：连着就去读一次（每次连接只自动读一次）
    if (r.gameOn == null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => r.readGamesIfUnknown());
    }
    // 踢球原型里没有：确实有（接口版本够）才多出这一行
    final soccer = r.apiVersion != null && r.gameSupported('soccer');
    // 缺了什么才有几行是灰的：在这一组最上面说一次
    final lacks = <String?>{
      if (!off) ...[
        for (final k in const ['laser', 'autonomous', 'follow', 'chorale']) playLack(r, k),
        if (MotionService.of(r).livelyBlocked == lackUpdate) lackUpdate,
      ],
    };
    final lack = lacks.contains(lackUpdate) ? lackUpdate : (lacks.contains(lackKit) ? lackKit : null);
    // 没有摄像头就看不见的几样
    final blind = [
      if (r.studioReady && r.media.state == 'noservice') ...[
        if (playLack(r, 'laser') == null) '追激光',
        if (soccer) '踢球',
        if (playLack(r, 'follow') == null) '跟随',
      ],
    ];
    Widget game(IconData icon, String key, String title, String sub) {
      final lack = off ? null : playLack(r, key);
      if (lack != null) return lackRow(context, icon, title, sub, lack);
      final on = modeOn(r, key);
      return QRow(
        icon: icon,
        title: title,
        sub: sub,
        trailing: off || on != null
            ? Switch(value: on == true, onChanged: off ? null : (v) => r.setGame(key, v))
            // 不知道开没开：不画成「关」，开 / 关各一个键，点了才发
            : Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  _Mini('开', () => r.setGame(key, true)),
                  const SizedBox(width: 6),
                  _Mini('关', () => r.setGame(key, false)),
                ],
              ),
      );
    }

    Widget tile(String id, String label) {
      final missing = r.hasSkill(id) == false;
      final busy = r.busy.contains(label) || _doing == id;
      final pinned = fav.has(id);
      return Expanded(
        child: Opacity(
          opacity: missing ? 0.4 : 1,
          child: Container(
            decoration: BoxDecoration(
              color: Q.card,
              borderRadius: BorderRadius.circular(20),
              border: Border.all(color: Q.line),
            ),
            // 正在做：3 px 的一圈（画在上面，不挤里面的东西）
            foregroundDecoration: busy
                ? BoxDecoration(
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: Q.accent, width: 3),
                  )
                : null,
            child: Stack(
              children: [
                GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () => _runSkill(id),
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(minHeight: 124, minWidth: double.infinity),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        const SizedBox(height: 8),
                        RobotPic(size: 80, img: id),
                        const SizedBox(height: 4),
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 8),
                          child: Text(
                            label,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: tItem.copyWith(fontSize: 15),
                          ),
                        ),
                        const SizedBox(height: 10),
                      ],
                    ),
                  ),
                ),
                Positioned(
                  top: 2,
                  right: 2,
                  child: Semantics(
                    button: true,
                    toggled: pinned,
                    label: '放到遥控页「动作」最前面：$label',
                    child: GestureDetector(
                      behavior: HitTestBehavior.opaque,
                      onTap: () => fav.toggle(id),
                      child: SizedBox(
                        width: 44,
                        height: 44,
                        child: ExcludeSemantics(
                          child: Icon(
                            pinned ? Icons.star_rounded : Icons.star_outline_rounded,
                            size: 24,
                            color: pinned ? Q.orange : Q.border,
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      );
    }

    // 按钮上的字就是 Robot.run 用的名字，正在发的那个变淡
    Widget btn(String t, VoidCallback f, {bool dim = false}) => _Btn(t, dim: dim || r.busy.contains(t), onTap: f);
    // 组合动作：它报了实际配的就用它的，没有（没登录、还没收到）用内置的那几个。「打招呼」在声音那一组，不放两个
    final all = <(String, String)>[
      if (motion?['combos'] case final List rows)
        for (final c in rows.whereType<Map>())
          if (c['id'] != null) (c['id'].toString(), (c['name'] ?? c['id']).toString()),
    ];
    final combos = [
      for (final c in all.isEmpty ? Robot.studioCombos : all)
        if (c.$1 != 'hello') c,
    ];
    final few = _allCombos || combos.length <= 6 ? combos : combos.take(6);
    // 能做动作时，打招呼是边叫边点头；不能动时只叫一声
    final greets = r.studioReady && r.driving == true && (all.isEmpty || all.any((c) => c.$1 == 'hello'));
    return Container(
      decoration: const BoxDecoration(gradient: Q.pageGradient),
      child: SafeArea(
        bottom: false,
        child: ListView(
          padding: EdgeInsets.fromLTRB(16, 8, 16, MediaQuery.paddingOf(context).bottom + 20), // 底栏的真实高度（带系统导航条）在 bottom padding 里
          children: [
            const TabHead('功能'),
            const SizedBox(height: 12),
            Center(
              child: SegBar(
                labels: const ['玩法', '动作', '表情'],
                selected: nav.play,
                expand: false,
                height: 38,
                onTap: (i) => setState(() => nav.play = i),
              ),
            ),
            const SizedBox(height: 12),
            ?blk,
            // 没连上时整页变淡，照样能点：点了会说「还没连上它」，带「去连接」
            Opacity(
              opacity: off || cantDrive(r) ? 0.45 : 1,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (nav.play == 0) ...[
                  if (lack != null)
                    fixBar('灰色的$lack', lack == lackKit ? '去装' : '去更新', () => openLack(context, lack)),
                  if (blind.isNotEmpty)
                    fixBar('摄像头没开，${blind.join('、')}用不了', '去看', () => openCalib(context, CalibTab.camera)),
                  if (lack != null || blind.isNotEmpty) const SizedBox(height: 10),
                  QGroup([
                    game(Icons.flare, 'laser', '追激光', '会自己跟着激光点走'),
                    if (soccer) game(Icons.sports_soccer, 'soccer', '踢球', '会自己走过去踢紫色的球'),
                    game(Icons.auto_awesome, 'autonomous', '自由活动', '会自己到处走，放在地上玩'),
                    const PlayModeRow('follow', icon: Icons.directions_walk_rounded, sub: '会自己跟着人或别的鸭子走'),
                    const PlayModeRow('chorale', icon: Icons.music_note_rounded, sub: '和附近的鸭子一起唱'),
                    LivelyToggle(quiet: blk != null),
                    QRow(
                      icon: Icons.tune_rounded,
                      title: '玩法设置',
                      sub: '跟谁、走多快、开机打招呼',
                      onTap: () => push(context, const PlayPage()),
                    ),
                  ]),
                  ] else if (nav.play == 1) ...[
                  ListenableBuilder(
                    listenable: fav,
                    builder: (context, _) => Column(
                      children: [
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            tile('crouch', '深蹲'),
                            const SizedBox(width: 10),
                            tile('idle_chest', '抖一抖'),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            tile('roulade', '前滚翻'),
                            const SizedBox(width: 10),
                            tile('ground_pick', '低头捡东西'),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 10),
                  _grid(3, [
                    btn('坐下 / 站起', _sit),
                    btn('左脚踢', () => r.skill('kick_left'), dim: r.hasSkill('kick_left') == false),
                    btn('右脚踢', () => r.skill('kick_right'), dim: r.hasSkill('kick_right') == false),
                  ]),
                  const SectionTitle('组合动作'),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final c in few)
                        _Btn(
                          c.$2,
                          pad: 18,
                          dim: r.busy.contains(c.$2) || (!off && !r.studioReady),
                          onTap: () => r.studioCombo(c.$1, c.$2),
                        ),
                      if (few.length < combos.length)
                        _Btn('全部 ${combos.length} 个', pad: 18, onTap: () => setState(() => _allCombos = true)),
                    ],
                  ),
                  const SectionTitle('更多'),
                  QGroup([
                    QRow(
                      icon: Icons.format_list_bulleted_rounded,
                      title: '全部动作',
                      onTap: () => push(context, const FuncManagePage()),
                    ),
                    QRow(
                      icon: Icons.fiber_manual_record_outlined,
                      title: '录一段动作',
                      sub: '录下你的遥控，一点就再做一遍',
                      onTap: () => push(context, const FuncRecordPage()),
                    ),
                    QRow(
                      icon: Icons.sports_gymnastics_rounded,
                      title: '倒立和跳跃',
                      sub: '容易摔，要有人护着',
                      onTap: () => push(context, const StuntsPage()),
                    ),
                  ]),
                  ] else ...[
                  const SectionTitle('头'),
                  _grid(5, [
                    btn('点头', () => r.headGesture('nod')),
                    btn('摇头', () => r.headGesture('shake')),
                    btn('歪头', () => r.headGesture('tilt')),
                    btn('张嘴', () => r.headGesture('mouth')),
                    btn('回正', () => r.headGesture('center')),
                  ]),
                  const SectionTitle('声音'),
                  _grid(5, [
                    btn('叫一声', () => r.sound('chirp', '叫一声')),
                    btn('打招呼', () => greets ? r.studioCombo('hello', '打招呼') : r.sound('greet', '打招呼')),
                    btn('嘎？', () => r.sound('inquire', '嘎？')),
                    btn('咕', () => r.sound('coo', '咕')),
                    btn('呜哇', () => r.sound('wheee', '呜哇')),
                  ]),
                  const SectionTitle('情绪'),
                  if (r.emotionsKnown == false)
                    QGroup([
                      QRow(title: lackKit, onTap: () => openLack(context, lackKit)),
                    ])
                  else ...[
                    // 还不知道有没有时照样能点，没有的它自己会说
                    _grid(4, [
                      for (final e in emotions) btn(e.$2, () => r.skill(e.$1, e.$2)),
                    ]),
                    footNote('「崩溃」做完会坐下'),
                  ],
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// 一排排一样宽的按钮（原型的 grid）：每排 cols 个，最后一排不满的空着。
Widget _grid(int cols, List<Widget> items) => Column(
  children: [
    for (var i = 0; i < items.length; i += cols)
      Padding(
        padding: EdgeInsets.only(top: i == 0 ? 0 : 8),
        child: Row(
          children: [
            for (var k = 0; k < cols; k++) ...[
              if (k > 0) const SizedBox(width: 8),
              Expanded(child: i + k < items.length ? items[i + k] : const SizedBox.shrink()),
            ],
          ],
        ),
      ),
  ],
);

/// 原型的动作按钮：48 高、白底、圆头，自己多宽就多宽。字太长就缩小，不换行。
/// [dim]：正在发，或者现在做不了，变淡（照样能点，点了会说为什么）
class _Btn extends StatelessWidget {
  final String text;
  final bool dim;

  /// 字两边留多宽
  final double pad;
  final VoidCallback onTap;
  const _Btn(this.text, {required this.onTap, this.dim = false, this.pad = 8});

  @override
  Widget build(BuildContext context) => Opacity(
    opacity: dim ? 0.55 : 1,
    child: Material(
      color: Q.card,
      shape: const StadiumBorder(side: BorderSide(color: Q.line)),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Container(
          height: 48,
          padding: EdgeInsets.symmetric(horizontal: pad),
          child: Center(
            widthFactor: 1,
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                text,
                maxLines: 1,
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w500, color: Q.ink),
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

/// 玩法行右边的小键（不知道开没开时代替开关）
class _Mini extends StatelessWidget {
  final String text;
  final VoidCallback onTap;
  const _Mini(this.text, this.onTap);

  @override
  Widget build(BuildContext context) => Material(
    color: Q.card,
    shape: const StadiumBorder(side: BorderSide(color: Q.line)),
    clipBehavior: Clip.antiAlias,
    child: InkWell(
      onTap: onTap,
      child: Container(
        height: 34,
        constraints: const BoxConstraints(minWidth: 44),
        padding: const EdgeInsets.symmetric(horizontal: 10),
        alignment: Alignment.center,
        child: Text(text, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w500, color: Q.ink)),
      ),
    ),
  );
}
