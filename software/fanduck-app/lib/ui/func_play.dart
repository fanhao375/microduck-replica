// 玩法设置：追激光、自由活动、跟随怎么玩，还有三个小习惯。功能页和它里面几页共用的几样也在这里。
// 都要登录：开关 pad.op {op:follow|chorale|chorale_accept, on}，设置 GET / POST /api/play。
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/play_conf.dart';
import '../robot/robot.dart';
import 'home_states.dart' show tapStandKey;
import 'me_hw_common.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'me_update.dart';
import 'theme.dart';
import 'todo.dart';
import 'widgets.dart';

// ---------------------------------------------------------------------------
// 功能页和它里面几页共用的

/// 它缺了东西才用不了的两种说法，点了都去软件更新
const lackKit = '要先装「玩法组件」', lackUpdate = '更新软件后才有';
void openLack(BuildContext context, String lack) => push(context, UpdatePage(more: lack == lackKit));

/// 它每秒报一次的：哪些玩法有、开没开、哪些动作现在能做。没连上、太旧的不算
Map<String, dynamic>? playMotion(Robot r) => mapOf(freshPad(r)?['motion']);

/// 缺了什么才没有这个玩法；null = 有，或者还不知道（照样能点，没有的话它自己会说）
String? playLack(Robot r, String key) {
  // 它自己报了有没有追激光就以它为准：Studio 按接口版本猜，会把定制主程序（v43 带追激光）判成没有
  if (key == 'laser' && r.laserSupported != null) return r.laserSupported! ? null : lackKit;
  final motion = playMotion(r);
  final f = mapOf(motion?['control_features']) ?? mapOf(r.studioState?['control_features']);
  final has = f?[key == 'laser' ? 'laser_track' : key];
  if (has is bool) return has ? null : lackKit;
  if (const {'follow', 'chorale'}.contains(key)) return motion == null ? null : lackUpdate;
  return r.gameSupported(key) ? null : lackUpdate;
}

/// 现在做不了动作：怎么了、点哪里，只说最该先解决的那一条。能做了是 null
Widget? moveBlocker(BuildContext context) {
  final r = robotOf(context);
  if (r.poweringOff) return noteCard('正在关机，先别断电', warn: true);
  final blk = studioBlocker(context);
  if (blk != null) return blk;
  final servo = servoTrouble(r);
  if (servo != null) return fixBar('$servo，先别让它走', '去看', () => openCalib(context, CalibTab.servo));
  if (calibUnfinished(r)) return fixBar('标定没做完，还不能走', '去看', () => openCalib(context));
  final pose = poseBlocker(context);
  if (pose != null && r.posture != 'holding') return pose;
  final block = playMotion(r)?['block'];
  if (block is String && block.isNotEmpty) return noteCard(refusalText(block), warn: true);
  return pose;
}

/// 只看它现在的姿势：躺着、坐着、站着没开始走时，要先点哪个键
Widget? poseBlocker(BuildContext context, {double top = 10}) {
  final r = robotOf(context);
  return switch (r.posture) {
    'servo_session' => fixBar('正在调舵机，现在遥控不了', '去看', () => push(context, const CalibZeroPage()), top: top),
    'starting' => noteCard('它还在启动，稍等', warn: true, top: top),
    'absent' => noteCard('它没反应，先扶住它。一直这样就关电源再开', warn: true, top: top),
    'sitting' => fixBar('坐着呢，先站起来', '站立锁定', () => tapStandKey(context), top: top),
    'limp' => fixBar('已卸力，先站起来', '站立锁定', () => tapStandKey(context), top: top),
    _ => r.driving == false ? fixBar('先点「开始走路」，它才会做动作', '开始走路', () => r.policyOn(), top: top) : null,
  };
}

/// 给懂行的人看的（默认值、它自己的原话）：收在「详细信息」里，点开才看。一条都没有就不出现
Widget details(List<String> said) => MoreInfo([for (final x in said) saidRow(x)]);

/// App 里做不了、要去电脑上弄的一行
Widget desktopRow(BuildContext context, String title) => QRow(
  title: title,
  trailing: QButton.soft(
    '打开电脑版',
    height: 40,
    expand: false,
    onTap: openDesktopBlockedWhy(robotOf(context)) != null ? null : () => openDesktopStudio(context),
  ),
);

// ---------------------------------------------------------------------------
// 功能页「玩法」里的几行

const _names = {'follow': '跟随', 'chorale': '合唱', 'chorale_accept': '允许合唱', 'idle': '东张西望', 'greet': '开机打招呼'};

/// 打开 / 关上跟随、合唱、允许合唱。跟随打开前先问：它会自己走，而且关机再开也还开着。
/// 合唱要先允许：还没允许时问一句，顺手打开。
Future<bool> setPlayMode(BuildContext context, String key, bool on) async {
  final r = RobotScope.read(context);
  Future<bool> send(String k, bool v, {String? done}) => r.run(
    '${_names[k]}${k == 'chorale' ? (v ? '开始' : '停止') : (v ? '打开' : '关上')}',
    () => r.studioPad({'op': k, 'on': v}, timeout: const Duration(seconds: 20), log: true),
    done: done,
  );
  if (on && key == 'follow') {
    final yes = await confirmSheet(
      context,
      title: '让 ${r.duckName} 跟着走？',
      body: '${r.driving == true ? '' : '点「开始走路」以后，'}它看到人或鸭子就会自己走过去。\n放在地上，周围留空，别放桌上。\n'
          '关机再开也还开着，不玩了记得关。',
      ok: '打开',
    );
    if (!yes) return false;
  }
  final motion = playMotion(r);
  if (on && key == 'chorale' && mapOf(motion?['mode_states'])?['chorale_accept'] != true) {
    final live = mapOf(motion?['control_features'])?['live_play'] == true;
    final yes = await confirmSheet(
      context,
      title: '让 ${r.duckName} 一起唱？',
      body: '会打开「允许合唱」。一起唱的每只都要打开。${live ? '' : '\n关机再开以后才能一起唱。'}',
      ok: '打开',
    );
    if (!yes || !await send('chorale_accept', true, done: live ? null : '关机再开以后就能一起唱')) return false;
    if (!live) return false;
  }
  return send(key, on);
}

/// 缺了东西用不了的玩法：开关是灰的，点了去装。缺什么写在这一组最上面，不用每行都写
Widget lackRow(BuildContext context, IconData icon, String title, String sub, String lack) => QRow(
  icon: icon,
  title: title,
  sub: sub,
  trailing: const Switch(value: false, onChanged: null),
  onTap: () => openLack(context, lack),
);

/// 跟随、合唱两行。开没开看它每秒报的那一份。
class PlayModeRow extends StatefulWidget {
  final String mode;
  final IconData icon;
  final String sub;
  const PlayModeRow(this.mode, {super.key, required this.icon, required this.sub});
  @override
  State<PlayModeRow> createState() => _PlayModeRowState();
}

class _PlayModeRowState extends State<PlayModeRow> {
  /// 点了、它还没报上来时先画成要去的那边
  bool? _want;
  Timer? _drop;

  @override
  void dispose() {
    _drop?.cancel();
    super.dispose();
  }

  Future<void> _set(bool on) async {
    setState(() => _want = on);
    final ok = await setPlayMode(context, widget.mode, on);
    if (!mounted) return;
    if (!ok) return setState(() => _want = null);
    _drop?.cancel();
    _drop = Timer(const Duration(seconds: 4), () {
      if (mounted) setState(() => _want = null);
    });
  }

  /// 开着的时候换成现在怎么样了
  String? _now(Map<String, dynamic>? motion) {
    if (widget.mode == 'follow') {
      // 摄像头好的时候它报的是「looking at 2 Hz」这种，别的都是还看不见
      final camera = mapOf(motion?['follow_info'])?['camera'];
      if (camera is String && !camera.contains('looking')) return '摄像头没准备好，等一会儿';
      return '关机再开也还开着，不玩了记得关';
    }
    final sing = mapOf(motion?['chorale_info']);
    if (sing == null) return null;
    const parts = {'bass': '低音', 'tenor': '男高音', 'alto': '女低音', 'soprano': '女高音'};
    final part = parts[sing['part']];
    if (part == null) return '在找附近的鸭子';
    return '在唱$part部${sing['voices'] is int ? '，一共 ${sing['voices']} 只' : ''}';
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final motion = playMotion(r);
    final now = mapOf(motion?['mode_states'])?[widget.mode];
    final on = (_want ?? now) == true;
    final lack = playLack(r, widget.mode);
    // 关随时能关；打开要它支持
    if (lack != null && !on) return lackRow(context, widget.icon, _names[widget.mode]!, widget.sub, lack);
    return QRow(
      icon: widget.icon,
      title: _names[widget.mode]!,
      // 点了还没确认、或者它还没回，先不说「开着」的话
      sub: (on && now == true ? _now(motion) : null) ?? widget.sub,
      trailing: Switch(value: on, onChanged: now is bool && _want == null ? _set : null),
    );
  }
}

// ---------------------------------------------------------------------------
// 玩法设置页

/// 跟随、合唱的开关在功能页，这里只有怎么玩和三个小习惯
class PlayPage extends StatefulWidget {
  const PlayPage({super.key});
  @override
  State<PlayPage> createState() => _PlayPageState();
}

class _PlayPageState extends State<PlayPage> {
  late final Robot _robot;
  PlayView? _v;
  String? _err;
  bool _loading = false, _busy = false, _missing = false;
  Timer? _poll;

  /// 点了、还没读到的开关：要去的那边
  final Map<String, bool> _want = {};

  /// 改了还没存的设置
  final Map<String, Map<String, dynamic>> _edit = {};

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _load();
    _poll = Timer.periodic(const Duration(seconds: 1), (_) => _load());
  }

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    if (_loading || !_robot.studioReady || !_robot.studio.visible || _missing) return;
    _loading = true;
    try {
      final b = await _robot.studioApi('/api/play', timeout: const Duration(seconds: 6));
      if (mounted) _take(b);
    } catch (e) {
      await _robot.studio.has('/api/play');
      if (!mounted) return;
      setState(() {
        _missing = _robot.studio.known('/api/play') == false;
        _err = describe(e);
      });
    } finally {
      _loading = false;
    }
  }

  void _take(dynamic body) {
    final d = body is Map ? mapOf(body['data']) : null;
    if (d == null) return;
    setState(() {
      _v = PlayView(d);
      _err = null;
    });
  }

  Future<void> _switch(String key, bool on) async {
    if (_busy || _want.containsKey(key) || !mounted) return;
    setState(() {
      _busy = true;
      _want[key] = on;
    });
    final v = _v!;
    final ok = switch (key) {
      'idle' => await _post('idle', v.idleSwitch(on), '${_names[key]}${on ? '打开' : '关上'}'),
      'greet' => await _post('audio', {'greet': on}, '${_names[key]}${on ? '打开' : '关上'}'),
      _ => await setPlayMode(context, key, on),
    };
    if (!mounted) return;
    setState(() => _busy = false);
    // 读到真的变了（最多 5 秒）才放下
    final until = DateTime.now().add(const Duration(seconds: 5));
    while (ok && mounted && _v?.sw(key) != on && DateTime.now().isBefore(until)) {
      await Future<void>.delayed(const Duration(milliseconds: 300));
      await _load();
    }
    if (mounted) setState(() => _want.remove(key));
  }

  Future<bool> _post(String section, Map<String, dynamic> values, String label) => _robot.run(label, () async {
    final b = await _robot.studioApi(
      '/api/play',
      json: {'section': section, 'values': values},
      timeout: const Duration(seconds: 30),
      log: true,
    );
    if (mounted) _take(b);
  });

  Future<void> _save(String section, Map<String, dynamic> values, String label) async {
    if (_busy) return;
    setState(() => _busy = true);
    final ok = await _post(section, values, label);
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (ok) _edit.remove(section);
    });
  }

  /// 一个小习惯：[s] 是它的设置在哪一段，[has] 这只有没有它
  Widget _toggle(String key, String s, String sub, {bool has = true}) {
    final v = _v!, on = _want[key] ?? v.sw(key);
    final can = !_busy && !_want.containsKey(key) && on != null && v.customized(s) == null && (has || on);
    return QRow(
      title: _names[key]!,
      sub: on == null ? '没读到，等一会儿再试' : sub,
      trailing: Switch(value: on == true, onChanged: can ? (x) => _switch(key, x) : null),
    );
  }

  /// 一种玩法怎么玩：选项是一排键，数字是 − 值 ＋。改了才有「保存」，和默认的不一样才有「恢复默认」
  Widget _settings(String s) {
    final v = _v!;
    final form = _edit[s] ?? v.form(s);
    void set(String k, Object value) => setState(() => _edit[s] = {...form, k: value});
    final edited = _edit.containsKey(s), differs = v.differs(s);
    final fields = [
      for (final f in v.fields(s))
        if (!f.isNumber || form[f.key] is num) f,
    ];
    return QCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final (i, f) in fields.indexed) ...[
            if (i > 0) const SizedBox(height: 14),
            if (f.isNumber)
              _number(s, f, form[f.key] as num, set)
            else ...[
              Text(f.label, style: tBody),
              const SizedBox(height: 6),
              Row(
                children: [
                  for (final (i, o) in f.options.indexed) ...[
                    if (i > 0) const SizedBox(width: 8),
                    Expanded(
                      child: PickChip(o.$2, on: form[f.key] == o.$1, onTap: _busy ? null : () => set(f.key, o.$1)),
                    ),
                  ],
                ],
              ),
            ],
          ],
          if (edited || differs)
            Padding(
              padding: const EdgeInsets.only(top: 16),
              child: Row(
                children: [
                  if (edited) ...[
                    Expanded(
                      child: QButton('保存', height: 46, onTap: _busy ? null : () => _save(s, v.saveValues(s, form), '保存设置')),
                    ),
                    const SizedBox(width: 8),
                  ],
                  Expanded(
                    child: QButton.soft(
                      '恢复默认',
                      height: 46,
                      onTap: _busy
                          ? null
                          : () => differs ? _save(s, v.resetValues(s), '恢复默认') : setState(() => _edit.remove(s)),
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  static String _show(PlayField f, num v) => numText(v, digits: f.unit == '秒' ? 1 : 2);

  Widget _number(String s, PlayField f, num value, void Function(String, Object) set) {
    final r = _v!.range(s, f.key);
    return Row(
      children: [
        Expanded(child: Text(f.label, style: tBody)),
        StepPicker(
          '${_show(f, value)} ${f.unit}',
          label: f.label,
          onMinus: _busy || (r != null && value <= r.$1) ? null : () => set(f.key, _v!.bump(s, f, value, -1)),
          onPlus: _busy || (r != null && value >= r.$2) ? null : () => set(f.key, _v!.bump(s, f, value, 1)),
        ),
      ],
    );
  }

  /// 要装玩法组件才有的：主程序里的叫法 → 页面上的叫法
  static const _kit = {'laser_track': '追激光', 'autonomous': '自由活动', 'follow': '跟随', 'chorale': '合唱', 'quiet_defaults': '东张西望'};

  /// 设置那几段在页面上叫什么
  static const _parts = {
    'laser': '追激光',
    'autonomous': '自由活动',
    'follow': '跟随',
    'audio': '开机打招呼',
    'idle': '东张西望',
    'chorale': '允许合唱',
  };

  /// 默认多少、能设多少，和它自己的原话
  List<String> _said(PlayView v) => [
    ?v.configError,
    for (final MapEntry(key: s, value: name) in _parts.entries) ...[
      ?v.customized(s),
      for (final f in v.fields(s))
        if ((v.defaults(s)[f.key], v.range(s, f.key)) case (final num def, (final lo, final hi)))
          '$name · ${f.label}：默认 ${_show(f, def)} ${f.unit}，能设 ${_show(f, lo)}–${_show(f, hi)}',
    ],
    if (mapOf(playMotion(_robot)?['follow_info'])?['camera'] case final String camera) '跟随的摄像头：$camera',
  ];

  @override
  Widget build(BuildContext context) {
    robotOf(context);
    final blk = studioBlocker(context);
    final v = _v;
    final broken = v?.configError != null;
    final lacks = v == null || broken
        ? const <String>[]
        : [for (final e in _kit.entries) if (!v.feature(e.key)) e.value];
    // 在电脑上手写过的几段，这里改不了
    final byHand = [
      if (v != null)
        for (final e in _parts.entries)
          if (v.customized(e.key) != null) e.value,
    ];
    bool can(String s, String feature) => v!.feature(feature) && v.customized(s) == null && v.values(s).isNotEmpty;
    List<Widget> part(String s, String feature, {String? foot}) =>
        can(s, feature) ? [SectionTitle(_parts[s]!), _settings(s), if (foot != null) footNote(foot)] : const [];
    return UnsavedGuard(
      dirty: _edit.isNotEmpty,
      drop: () => setState(_edit.clear),
      child: SubPage(
        relax: true,
        title: '玩法设置',
        children: [
          ?blk,
          if (blk == null && _missing)
            fixBar(lackUpdate, '去更新', () => openLack(context, lackUpdate))
          else if (blk == null && v == null)
            _err == null ? footNote('正在读…') : noteCard('没读到，正在重试', warn: true),
          if (blk == null && v != null) ...[
            if (broken) fixBar('它的设置文件坏了，去电脑版修', '打开电脑版', () => openDesktopStudio(context)),
            if (lacks.isNotEmpty) fixBar('${lacks.join('、')}要先装「玩法组件」', '去装', () => openLack(context, lackKit)),
            if (byHand.isNotEmpty) noteCard('${byHand.join('、')}在电脑上手动改过，这里改不了', warn: true),
            if (!broken) ...[
              ...part('laser', 'laser_track'),
              ...part('autonomous', 'autonomous', foot: '没装距离传感器时，它只在原地转转看看'),
              ...part('follow', 'follow'),
              const SectionTitle('小习惯'),
              QGroup([
                _toggle('greet', 'audio', '开机时叫一声'),
                _toggle('idle', 'idle', '站久了会左右看看、打哈欠', has: v.feature('quiet_defaults')),
                _toggle('chorale_accept', 'chorale', '一起唱的每只都要打开', has: v.feature('chorale')),
              ]),
              if (can('idle', 'quiet_defaults')) ...[const SizedBox(height: 10), _settings('idle')],
              // 上面三种玩法改了马上就算数；这几样，早一点的玩法组件只在开机时读
              if ((v.feature('quiet_defaults') && !v.live('idle')) || (v.feature('chorale') && !v.live('chorale')))
                footNote('小习惯改完，关机再开才生效'),
            ],
            details(_said(v)),
          ],
        ],
      ),
    );
  }
}

/// 一排里选一个的键
class PickChip extends StatelessWidget {
  final String text;
  final bool on;
  final VoidCallback? onTap;
  const PickChip(this.text, {super.key, required this.on, this.onTap});

  @override
  Widget build(BuildContext context) => Semantics(
    button: true,
    selected: on,
    child: Opacity(
      opacity: onTap == null ? 0.5 : 1,
      child: Material(
        color: on ? Q.accentSoft : Q.field,
        borderRadius: BorderRadius.circular(14),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Container(
            height: 44,
            alignment: Alignment.center,
            padding: const EdgeInsets.symmetric(horizontal: 8),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                text,
                style: TextStyle(fontSize: 14, fontWeight: on ? FontWeight.w600 : FontWeight.w500, color: on ? Q.accentInk : Q.ink),
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

/// − 值 ＋
class StepPicker extends StatelessWidget {
  final String text, label;
  final VoidCallback? onMinus, onPlus;
  const StepPicker(this.text, {super.key, required this.label, this.onMinus, this.onPlus});

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      IconButton(tooltip: '$label 减', onPressed: onMinus, icon: const Icon(Icons.remove_circle_outline)),
      SizedBox(
        width: 76,
        child: FittedBox(
          fit: BoxFit.scaleDown,
          child: Text(text, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
        ),
      ),
      IconButton(tooltip: '$label 加', onPressed: onPlus, icon: const Icon(Icons.add_circle_outline)),
    ],
  );
}
