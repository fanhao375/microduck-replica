// 全部动作：看有哪些动作、绑在哪个键上，点进去「试一下」。换手柄键在 me_pad_keys.dart，倒立和跳跃在 func_stunts.dart；导入动作包还没做。
import 'package:material_ui/material_ui.dart';

import '../robot/act_names.dart';
import '../robot/errors.dart';
import '../robot/robot.dart';
import 'favorites.dart';
import 'func_play.dart';
import 'func_stunts.dart';
import 'home_states.dart' show mayRise, okToStand;
import 'me_pad_keys.dart';
import 'me_pages.dart';
import 'theme.dart';
import 'widgets.dart';

/// 动作是哪来的：坏了去哪里修、参数能不能改，都看它
enum _Kind {
  /// 出厂的 5 个：只能换模型
  builtin,

  /// 随 Studio 一起发的（深蹲、抖一抖、倒立、跳跃）：和导入的一样，电脑版里能改参数、装上、移除
  bundled,
  imported,

  /// 在电脑上手动写进设置的：只能做、能绑键
  manual,

  /// Studio 没列、但它自己报告有的
  robot,
}

/// 「全部动作」里的一行。
class _Act {
  final String name;

  /// 原来的英文代号：没有中文名时带着，好分得清是哪个
  final String? code;

  /// 不认得、名字是「导入的动作」这种的：代号要写在下面
  final bool vague;
  final _Kind kind;

  /// robot.do 认的名字；导入了还没装上的是 null
  final String? skill;

  /// 绑着的手柄键（a / x / lb… 或改按键里的 south / lb+north…）；没绑、读不到都是空的
  final List<String> buttons;
  final double? seconds;

  /// none 还没装 / loaded 装好了 / failed 没加载成功；null = 不知道（照样能点，做不了它自己会说）
  final String? state;

  /// 没加载成功的原话
  final String? error;

  /// assets/img/ 里的图；没有就不配图
  final String? pic;

  /// 倒立 / 跳跃：有自己的页面
  final bool stunt;
  const _Act({
    this.stunt = false,
    this.code,
    this.vague = false,
    required this.name,
    required this.kind,
    required this.skill,
    required this.buttons,
    this.seconds,
    this.state,
    this.error,
    this.pic,
  });

  _Act titled(String title, String Function(String) unique, {required bool vague}) => _Act(
    stunt: stunt,
    name: unique(title),
    code: hasChinese(name) ? null : name,
    vague: vague,
    kind: kind,
    skill: skill,
    buttons: buttons,
    seconds: seconds,
    state: state,
    error: error,
    pic: pic,
  );

  bool get toggle => skill == 'sit_toggle';

  /// 不是出厂带的，写从哪来
  String? get from => switch (kind) {
    _Kind.imported => '导入的',
    _Kind.manual => '电脑上加的',
    _ => null,
  };

  /// 导入的，装好了还没试过
  bool get fresh => kind == _Kind.imported && state == 'loaded';

  /// Robot.run 用的名字（和功能页上同一个动作共用「正在发」的状态）
  String get runLabel => skillNames[skill] ?? name;

  /// 做多久；坐下 / 站起没有这个数，读不到也是 null
  String? get durationText => toggle || seconds == null ? null : _secs(seconds!);

  /// 现在做不了的原因；能做是 null
  String? get blockedWhy => switch (state) {
    'none' => '还没装上',
    null when skill == null => '现在读不到，等一会儿再试',
    null || 'loaded' => null,
    _ => switch (kind) {
      _Kind.builtin => '用不了，要换模型',
      _Kind.manual => '用不了',
      _ => '用不了，去电脑版重装',
    },
  };
}

String _secs(double v) {
  final t = (v * 10).round() / 10;
  return '${t == t.roundToDouble() ? t.round() : t} 秒';
}

String? _text(dynamic v) => v is String && v.isNotEmpty ? v : null;
double? _num(dynamic v) => v is num && v.isFinite ? v.toDouble() : null;
List<Map> _maps(dynamic v) => v is List ? v.whereType<Map>().toList() : const [];

/// 出厂的 5 个：技能名、模型页里的运行槽（顺序照原型 F4）
const _builtin = {
  'ground_pick': 'ground_pick',
  'roulade': 'roulade',
  'kick_left': 'kick_left',
  'kick_right': 'kick_right',
  'sit_toggle': 'sitstand',
};
const _bundled = {'crouch', 'idle_chest'};
const _keyNames = {'a': 'A', 'x': 'X', 'lb': 'LB', 'rb': 'RB', 'dpad_down': '十字下'};

/// Studio GET /api/models 回的那一份（data 里面的）：2026.11.4 有 items / slots / bindings / buttons，
/// 新一点的多 actions / manual_actions / skill_durations。没读到时 v 是 null。
class _Lib {
  final Map<String, dynamic>? v;
  const _Lib(this.v);

  List<Map> get bindings => _maps(v?['bindings']);

  String keyLabel(String button) {
    for (final b in [..._maps(v?['buttons']), ...bindings]) {
      if (b['button'] == button && _text(b['label']) != null) return b['label'] as String;
    }
    return _keyNames[button] ?? button;
  }

  /// 出厂的 5 个 + Studio 列出来的（导入的、电脑上加的）+ microduck 自己报告有的。
  /// 列表整理照 Studio 网页的 actionList（web/actions.js）。
  List<_Act> actions(Robot r) {
    // Studio 这次没读到主程序（顶层带 error）：槽位和按键都是空的，不能说成「没装」
    final libErr = _text(v?['error']) != null;
    List<String> keysOf(String? skill) => libErr
        ? const []
        : [
            for (final b in bindings)
              if (skill != null && b['skill'] == skill && b['button'] != null) b['button'].toString(),
          ];
    List<String> own(Map a, String? skill) =>
        !libErr && a['buttons'] is List ? [for (final x in a['buttons'] as List) x.toString()] : keysOf(skill);
    final durations = v?['skill_durations'] is Map ? v!['skill_durations'] as Map : const {};
    final slots = _maps(v?['slots']);
    final out = <_Act>[];
    final seen = <String>{};
    for (final MapEntry(key: skill, value: slotName) in _builtin.entries) {
      final slot = slots.where((s) => s['slot'] == slotName).firstOrNull;
      String? state, error;
      if (slot != null && !(libErr && _text(slot['path']) == null && _text(slot['error']) == null)) {
        error = _text(slot['error']);
        state = error != null ? 'failed' : (_text(slot['path']) == null ? 'none' : 'loaded');
      } else if (v == null && r.hasSkill(skill) != true) {
        // Studio 读不到时，只列 microduck 自己报告有的
        continue;
      }
      out.add(_Act(
        name: skillNames[skill]!,
        kind: _Kind.builtin,
        skill: skill,
        buttons: keysOf(skill),
        seconds: _num(durations[skill]),
        state: state,
        error: error,
        pic: actionPics[skill],
      ));
      seen.add(skill);
    }
    for (final a in _maps(v?['actions'])) {
      final skill = _text(a['skill']);
      final suggest = a['suggest'] is Map ? a['suggest'] as Map : const {};
      final params = a['params'] is Map ? a['params'] as Map : const {};
      final id = skill ?? _text(suggest['name']);
      final state = _text(a['state']);
      // 主程序没读到时，「没加载」只是没读到，不是真的没装
      final unknown = libErr && state != 'loaded';
      final stunt = stuntSkills.containsKey(id) || a['pack'] is Map;
      out.add(_Act(
        name: _text(a['name']) ?? id ?? '（没有名字）',
        kind: stunt || _bundled.contains(id) ? _Kind.bundled : _Kind.imported,
        skill: skill,
        buttons: own(a, id),
        seconds: _num(params['duration']) ?? _num(suggest['duration']),
        state: unknown ? null : state,
        error: unknown ? null : _text(a['error']),
        pic: actionPics[id],
        stunt: stunt,
      ));
      if (skill != null) seen.add(skill);
    }
    for (final m in _maps(v?['manual_actions'])) {
      final skill = _text(m['skill']) ?? _text(m['name']);
      if (skill == null) continue;
      final params = m['params'] is Map ? m['params'] as Map : const {};
      out.add(_Act(
        name: _text(m['name']) ?? skill,
        kind: _Kind.manual,
        skill: skill,
        buttons: own(m, skill),
        seconds: _num(params['duration']),
        state: libErr ? null : _text(m['state']),
        pic: actionPics[skill],
      ));
      seen.add(skill);
    }
    // 2026.11.4 的 Studio 不列深蹲、抖一抖；microduck 自己说有（robot.skills / robot.policies）就列出来
    for (final e in skillNames.entries) {
      if (seen.contains(e.key) || r.hasSkill(e.key) != true) continue;
      out.add(_Act(
        name: e.value,
        kind: _Kind.robot,
        skill: e.key,
        buttons: keysOf(e.key),
        pic: actionPics[e.key],
      ));
    }
    // 苏醒这个 App 不提供：机器人装了也不列
    out.removeWhere((a) => removedSkills.contains(a.skill));
    return _titled(out);
  }
}

/// 英文代号换成中文名；不认得的写「导入的动作」「电脑上加的动作」，有好几个就编号
List<_Act> _titled(List<_Act> all) {
  final titles = [for (final a in all) actTitle(a.name, a.skill)];
  String vague(_Act a) => a.kind == _Kind.manual ? '电脑上加的动作' : '导入的动作';
  final count = <String, int>{}, nth = <String, int>{};
  for (final (i, a) in all.indexed) {
    final t = titles[i] ?? vague(a);
    count[t] = (count[t] ?? 0) + 1;
  }
  return [
    for (final (i, a) in all.indexed)
      if (titles[i] == a.name && count[a.name] == 1) a else a.titled(titles[i] ?? vague(a), (t) => count[t] == 1 ? t : '$t ${nth[t] = (nth[t] ?? 0) + 1}', vague: titles[i] == null),
  ];
}

/// 小牌子：绑着的键、新动作的提醒
class _Tag extends StatelessWidget {
  final String text;
  final bool warn;
  const _Tag(this.text, {this.warn = false});

  @override
  Widget build(BuildContext context) => Container(
    constraints: const BoxConstraints(minHeight: 24),
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
    decoration: BoxDecoration(color: warn ? Q.warnSoft : Q.bg, borderRadius: BorderRadius.circular(12)),
    child: Text(
      text,
      style: TextStyle(fontSize: 12, fontWeight: FontWeight.w500, height: 1.3, color: warn ? Q.warnInk : Q.ink),
    ),
  );
}

/// 全部动作（原型 F4）。数据是 Studio 的 GET /api/models，只读。
class FuncManagePage extends StatefulWidget {
  const FuncManagePage({super.key});

  @override
  State<FuncManagePage> createState() => _FuncManagePageState();
}

class _FuncManagePageState extends State<FuncManagePage> {
  Map<String, dynamic>? _v;
  String? _err;
  bool _loading = false, _wasReady = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // Studio 连上（或登录好）的那一下读一次
    final ready = robotOf(context).studioReady;
    if (ready && !_wasReady) _load();
    _wasReady = ready;
  }

  Future<void> _load() async {
    if (_loading) return;
    _loading = true;
    final r = RobotScope.read(context);
    try {
      final b = await r.studioApi('/api/models');
      final d = Map<String, dynamic>.from((b is Map && b['data'] is Map ? b['data'] : b) as Map);
      // 能改按键的 microduck，哪个键做什么以「改按键」里那份为准；/api/models 的 bindings 只有五个键，而且改了不跟着变
      final keys = await padKeyRows(r, d);
      if (keys != null) {
        d['bindings'] = keys;
        d['actions'] = [for (final a in _maps(d['actions'])) {...a}..remove('buttons')];
        d['manual_actions'] = [for (final a in _maps(d['manual_actions'])) {...a}..remove('buttons')];
      }
      if (!mounted) return;
      setState(() {
        _v = d;
        _err = null;
      });
    } catch (e) {
      if (mounted) setState(() => _err = describe(e));
    } finally {
      _loading = false;
      if (mounted) setState(() {});
    }
  }

  /// 进去一页，回来再读一次：可能装了、移除了，或者换了键
  Future<void> _open(Widget page) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
    if (mounted && _robotReady) _load();
  }

  bool get _robotReady => RobotScope.read(context).studioReady;

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final lib = _Lib(_v);
    final acts = lib.actions(r);
    final libError = _text(_v?['error']);
    final blk = studioBlocker(context);
    return SubPage(
      relax: true,
      title: '全部动作',
      lead: acts.any((a) => a.buttons.isNotEmpty) ? '点开试一下，右边是手柄上的键' : null,
      children: [
        if (blk != null)
          blk
        else if (_err != null || libError != null)
          fixBar(libError == null ? '没读到动作' : refusalText(libError), '再读一次', _load)
        else if (_v == null)
          footNote('正在读…'),
        if (acts.isNotEmpty) ...[
          const SizedBox(height: 10),
          QGroup([
            for (final a in acts)
              QRow(
                title: a.name,
                sub: _sub(a),
                subColor: a.blockedWhy == null ? null : Q.warnInk,
                trailing: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const SizedBox(width: 8),
                    // 绑了好几个键时换行，不把左边的名字挤没
                    if (a.buttons.isNotEmpty)
                      ConstrainedBox(
                        constraints: const BoxConstraints(maxWidth: 170),
                        child: _Tag(a.buttons.map(lib.keyLabel).join('、')),
                      ),
                    const SizedBox(width: 4),
                    const Icon(Icons.chevron_right, color: Q.ink3),
                  ],
                ),
                onTap: () => _open(a.stunt ? const StuntsPage() : _ActionOnePage(a)),
              ),
          ]),
        ],
        if (blk == null) ...[
          const SizedBox(height: 12),
          QGroup([
            QRow(title: '改手柄按键', onTap: () => _open(const PadKeysPage())),
            desktopRow(context, '装新动作'),
          ]),
          details([?_err, ?libError]),
        ],
      ],
    );
  }

  String? _sub(_Act a) {
    final code = a.vague ? a.code : null;
    final s = a.blockedWhy != null
        ? [?code, a.blockedWhy!].join(' · ')
        : [
          ?(code ?? a.from),
          if (a.skill == 'roulade' && a.buttons.any((b) => b == 'x' || b == 'west')) '按住连着滚',
          ?a.durationText,
        ].join(' · ');
    return s.isEmpty ? null : s;
  }
}

/// 单个动作（原型 F4a）：图、「试一下」、参数。
class _ActionOnePage extends StatelessWidget {
  final _Act act;
  const _ActionOnePage(this.act);

  /// 用户点了「试一下」才发；坐下 / 站起在躺着时先问一次（和遥控页一样）。
  Future<void> _play(BuildContext context) async {
    final r = RobotScope.read(context);
    if (act.toggle) {
      if (mayRise(r) && !await okToStand(context)) return;
      r.sit();
      return;
    }
    final skill = act.skill!;
    // 连上以后才装的，App 一开始记下的那份里没有：直接让它做，做不了它自己会说
    if (r.hasSkill(skill) == false) {
      r.run(act.runLabel, () => r.studioPad({'op': 'skill', 'name': skill}, log: true));
    } else {
      r.skill(skill, act.runLabel);
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final a = act;
    // 坐着、卸了力时也能点「坐下 / 站起」
    final blk = a.toggle ? studioBlocker(context) : moveBlocker(context);
    var why = a.blockedWhy;
    if (why == null && a.state == null && r.hasSkill(a.skill!) == false) why = const {'crouch', 'idle_chest'}.contains(a.skill) ? '还没装上。软件更新到最新，再扶住它卸力，等 1 分钟' : '它还没有这个动作，更新软件试试';
    // 按现在的姿势判的「现在做不了，因为…」：写出来，按钮照样能点（最多晚 1 秒）
    String? hint;
    if (why == null && blk == null) {
      for (final s in _maps(playMotion(r)?['skills'])) {
        if (s['name'] == a.skill && s['ok'] == false && _text(s['why']) != null) hint = refusalText(s['why'] as String);
      }
    }
    return SubPage(
      relax: true,
      title: a.name,
      children: [
        ?blk,
        const SizedBox(height: 10),
        QCard(
          padding: const EdgeInsets.all(18),
          child: Center(
            child: Column(
              children: [
                if (a.pic != null)
                  RobotPic(size: 150, img: a.pic!)
                else
                  Container(
                    width: 150,
                    height: 150,
                    decoration: const BoxDecoration(shape: BoxShape.circle, color: Q.accentSoft),
                    child: const Icon(Icons.directions_walk_rounded, size: 64, color: Q.accentInk),
                  ),
                if (a.fresh) const Padding(padding: EdgeInsets.only(top: 10), child: _Tag('新动作，先架起来、脚离地试', warn: true)),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        QButton(
          '试一下',
          icon: Icons.play_arrow_rounded,
          height: 52,
          busy: r.busy.contains(a.runLabel),
          onTap: why != null ? null : () => _play(context),
        ),
        if (why ?? hint case final String t) footNote(t, color: Q.warnInk),
        const SizedBox(height: 14),
        QGroup([
          QRow(title: '改手柄按键', onTap: () => push(context, const PadKeysPage())),
          if (a.durationText != null)
            QRow(title: '做多久', trailing: Text(a.durationText!, style: const TextStyle(fontSize: 14, color: Q.ink2))),
          if (a.kind == _Kind.builtin && a.blockedWhy != null)
            QRow(
              title: a.state == 'none' ? '装它的模型' : '换它的模型',
              // 装好回来：退回名单，名单会重新读
              onTap: () async {
                await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const ModelsPage()));
                if (context.mounted) Navigator.of(context).pop();
              },
            ),
          if (a.kind == _Kind.bundled || a.kind == _Kind.imported)
            desktopRow(context, switch (a.state) {
              'none' => '装上它',
              'failed' => '重装，或者移除',
              _ => '改时长、力度，或者移除',
            }),
        ]),
        details([
          if (a.code != null && a.code != a.skill) '原来的名字：${a.code}',
          if (a.skill != null) '动作名：${a.skill}',
          ?a.error,
        ]),
      ],
    );
  }
}
