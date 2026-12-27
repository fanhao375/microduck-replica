// 手柄改按键：每个功能放在哪个键上、试按键、组合键、摇杆、恢复出厂。
// 走 Studio GET / POST /api/pad-keys {op: save|default|test}。存好后手柄服务 1 秒内按新的来，App 关了也一样。
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/act_names.dart';
import '../robot/errors.dart';
import '../robot/pad_keys.dart';
import '../robot/robot.dart';
import 'func_play.dart' show PickChip, StepPicker;
import 'me_hw_common.dart';
import 'me_pages.dart' show fixBar, push, studioBlocker;
import 'me_sys_misc.dart';
import 'me_update.dart';
import 'theme.dart';
import 'widgets.dart';

/// 选键和「试按键」时每秒续一次：这期间按手柄，它不动（Select 照样卸力）。停了 3 秒手柄自己恢复。
class _TestLease {
  final Robot robot;
  Timer? _t;

  /// 续上了没有；没续上就不能说「它不会动」
  final ok = ValueNotifier<bool>(false);
  _TestLease(this.robot);

  void start() {
    if (_t != null) return;
    _renew();
    _t = Timer.periodic(const Duration(seconds: 1), (_) => _renew());
  }

  Future<void> _renew() async {
    var good = false;
    if (robot.studioReady && robot.studio.visible) {
      try {
        final r = await robot.studioApi('/api/pad-keys', json: {'op': 'test', 'on': true}, timeout: const Duration(seconds: 3));
        good = r is Map && mapOf(r['data'])?['key_test'] == true;
      } catch (_) {}
    }
    if (_t != null) ok.value = good;
  }

  void stop() {
    if (_t == null) return;
    _t!.cancel();
    _t = null;
    ok.value = false;
    robot
        .studioApi('/api/pad-keys', json: {'op': 'test', 'on': false}, timeout: const Duration(seconds: 3))
        .then((_) {}, onError: (_) {});
  }
}

/// 现在真正生效的按键、出厂的按键、动作名；这只还不能改按键就返回 null
Future<(PadKeysConfig, PadKeysConfig?, Map<String, String>)?> _effective(Robot r, Map models) async {
  if (!await r.studio.has('/api/pad-keys')) return null;
  final d = mapOf((await r.studioApi('/api/pad-keys', timeout: const Duration(seconds: 6)) as Map)['data']);
  final cfg = d?['supported'] == true ? PadKeysConfig.parse(mapOf(d?['effective'])?['config']) : null;
  return cfg == null ? null : (cfg, PadKeysConfig.parse(d?['factory']), _actionNames(models));
}

/// 动作管理用的表：现在哪些键上放了功能。这只还不能改按键就返回 null
Future<List<Map>?> padKeyRows(Robot r, Map models) async {
  final now = await _effective(r, models);
  if (now == null) return null;
  final (cfg, _, names) = now;
  final order = [...padBindKeys];
  int at(String spec) => (order.indexOf(spec) + order.length + 1) % (order.length + 1);
  final keys = cfg.keys.keys.toList()..sort((a, b) => at(a) != at(b) ? at(a) - at(b) : a.compareTo(b));
  return [
    for (final k in keys)
      {
        'button': k,
        'label': padSpecName(k),
        'action_name': padFunctionLabel(cfg.keys[k]!, names),
        // 没绑动作的键（摇杆管头、张嘴叫…）也要有个名字，不然会显示成「没绑动作」
        'skill': cfg.keys[k]!.startsWith('do:') ? cfg.keys[k]!.substring(3) : cfg.keys[k],
      },
  ];
}

/// 「每个键做什么」里的一行。was：改过的，出厂时做什么；function：功能编号；error：按了没反应，它说的原话
typedef PadKeyLine = ({String key, String does, String? was, String? function, String? error});

/// 「每个键做什么」的表：能改的键一个不落，空着的也写；组合键排在后面。这只还不能改按键就返回 null
Future<List<PadKeyLine>?> padKeyTable(Robot r, Map models) async {
  final now = await _effective(r, models);
  if (now == null) return null;
  final (cfg, factory, names) = now;
  String does(PadKeysConfig c, String k) => c.keys[k] != null
      ? padFunctionLabel(c.keys[k]!, names)
      : (c.modifiersInUse.contains(k) ? '按住再按别的键' : '不用');
  return [
    for (final k in [...padBindKeys, ...cfg.keys.keys.where((k) => k.contains('+')).toList()..sort()])
      (
        key: padSpecName(k),
        does: does(cfg, k),
        was: factory == null || k.contains('+') || factory.keys[k] == cfg.keys[k] ? null : does(factory, k),
        function: cfg.keys[k],
        error: null,
      ),
  ];
}

/// 动作名：情绪、内置的，加上它装着的
Map<String, String> _actionNames(Map models) {
  final names = {for (final e in emotions) e.$1: e.$2};
  for (final k in ['actions', 'manual_actions']) {
    for (final a in (models[k] as List? ?? const []).whereType<Map>()) {
      final s = a['skill'];
      if (s is String && s.isNotEmpty) names[s] = skillNames[s] ?? actTitle(a['name']?.toString(), s) ?? a['name']?.toString() ?? s;
    }
  }
  return names;
}

Map<String, dynamic>? _live(Robot r) {
  final l = mapOf(freshPad(r, maxAgeMs: 1500)?['live']);
  return l?['state'] == 'attached' ? l : null;
}

class PadKeysPage extends StatefulWidget {
  const PadKeysPage({super.key});
  @override
  State<PadKeysPage> createState() => _PadKeysPageState();
}

class _PadKeysPageState extends State<PadKeysPage> {
  late final Robot _robot;
  late final _lease = _TestLease(_robot);
  Map<String, dynamic>? _v;
  bool _loading = false, _busy = false, _failed = false, _missing = false, _testing = false, _namesRead = false;
  Map<String, String> _names = {for (final e in emotions) e.$1: e.$2};
  Timer? _poll;

  /// 刚改完的一句话、能撤销回去的那份；[_late]：存好了，手柄还没读到
  String? _msg;
  PadKeysConfig? _undo;
  bool _late = false;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _load();
    _poll = Timer.periodic(const Duration(seconds: 3), (_) => _load());
  }

  @override
  void dispose() {
    _poll?.cancel();
    _lease.stop();
    super.dispose();
  }

  Future<void> _load() async {
    if (_loading || _busy || _missing || !_robot.studioReady || !_robot.studio.visible) return;
    _loading = true;
    try {
      final b = await _robot.studioApi('/api/pad-keys', timeout: const Duration(seconds: 6));
      if (mounted && !_busy) {
        setState(() {
          _v = mapOf((b as Map)['data']);
          _failed = false;
        });
      }
      if (!_namesRead) await _loadNames();
    } catch (e) {
      describe(e); // 原话记进指令记录
      await _robot.studio.has('/api/pad-keys');
      if (!mounted) return;
      setState(() {
        _missing = _robot.studio.known('/api/pad-keys') == false;
        _failed = true;
      });
    } finally {
      _loading = false;
    }
  }

  /// 它装着的动作的名字；读不到就用内置的
  Future<void> _loadNames() async {
    try {
      final d = mapOf((await _robot.studioApi('/api/models') as Map)['data']);
      final names = _actionNames(d ?? const {});
      _namesRead = true;
      if (mounted) setState(() => _names = names);
    } catch (_) {}
  }

  bool get _multi => _v?['multi_key'] == true;
  PadKeysConfig? get _factory => PadKeysConfig.parse(_v?['factory']);

  /// 现在的设置：卡上存的；没存过就是手柄服务自带的那份
  PadKeysConfig? get _raw =>
      PadKeysConfig.parse(mapOf(_v?['file'])?['config']) ?? PadKeysConfig.parse(mapOf(_v?['effective'])?['config']);

  /// 发出去。做成了记下 [msg] 和能撤销回去的那份，写在页面底下那一条里
  Future<void> _send(Map<String, dynamic> body, String label, String msg, PadKeysConfig? undo) async {
    if (_busy) return;
    setState(() => _busy = true);
    var late = false;
    final ok = await _robot.run(label, () async {
      final b = await _robot.studioApi('/api/pad-keys', json: body, timeout: const Duration(seconds: 15), log: true);
      final d = b is Map ? mapOf(b['data']) : null;
      if (d != null && mounted) setState(() => _v = d);
      late = b is Map && b['applied'] == false;
    });
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (!ok) return;
      _msg = msg;
      _undo = undo;
      _late = late;
    });
  }

  Future<void> _save(PadKeysConfig next, String msg, PadKeysConfig? undo) async {
    try {
      next.validate(_names, multiKey: _multi);
    } on PadKeysError catch (e) {
      _robot.toast(e.message, bad: true);
      return;
    }
    await _send({'op': 'save', 'config': next.toJson()}, '保存按键', msg, undo);
  }

  Future<void> _edit(PadKeysConfig cfg, PadFunction f) async {
    _lease.start();
    final got = await showModalBottomSheet<(String?,)>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _KeySheet(robot: _robot, lease: _lease, cfg: cfg, f: f, names: _names),
    );
    // 「试按键」开着就接着续，中间不能断：断开那一下按手柄它会动
    if (!_testing) _lease.stop();
    if (got == null || !mounted) return;
    final spec = got.$1;
    final other = spec == null ? null : cfg.keys[spec];
    if (other == f.id && cfg.specsOf(f.id).length == 1) return; // 选的就是现在这个键
    final next = cfg.assign(f.id, spec);
    var msg = spec == null ? '「${f.label}」拿掉了' : '「${f.label}」放到 ${padSpecName(spec)} 了';
    if (other != null && other != f.id) {
      final left = next.specsOf(other).map(padSpecName).join('、');
      msg += '，「${padFunctionLabel(other, _names)}」${left.isEmpty ? '没有键了' : '只剩 $left'}';
    }
    await _save(next, msg, cfg);
  }

  Future<void> _modifier(PadKeysConfig cfg, String m) async {
    final on = cfg.modifiers.contains(m);
    final used = cfg.combosOf(m);
    if (on && used.isNotEmpty) {
      _robot.toast('${padKeyNames[m]} 正用在 ${used.map(padSpecName).join('、')} 上，先把那个改掉', bad: true);
      return;
    }
    await _save(
      cfg.copy(modifiers: on ? [for (final x in cfg.modifiers) if (x != m) x] : [...cfg.modifiers, m]),
      on ? '${padKeyNames[m]} 不当组合键了' : '${padKeyNames[m]} 能当组合键了',
      cfg,
    );
  }

  Future<void> _stick(PadKeysConfig cfg, String a) async {
    final next = await showModalBottomSheet<PadKeysConfig>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _StickSheet(cfg: cfg, axis: a),
    );
    if (next == null || !mounted || next.same(cfg)) return;
    await _save(next, '${padAxisNames[a]} 改好了', cfg);
  }

  Future<void> _reset(PadKeysConfig? cfg) async {
    final yes = await confirmSheet(
      context,
      title: '把 ${RobotScope.read(context).duckName} 恢复成出厂按键？',
      body: '改过的按键、组合键、摇杆都会没了',
      ok: '恢复',
    );
    if (yes && mounted) await _send({'op': 'default'}, '恢复出厂按键', '已恢复出厂按键', cfg);
  }

  void _setTesting(bool on) {
    on ? _lease.start() : _lease.stop();
    setState(() => _testing = on);
  }

  /// 还不能改、没读到、存的设置坏了：怎么了、点哪里；都好是 null
  Widget? _trouble(Map<String, dynamic>? v, bool supported) {
    if (_missing) return fixBar('更新软件后才能改按键', '去更新', () => push(context, const UpdatePage()));
    if (_failed) return noteCard('没读到，正在重试', warn: true);
    if (v == null) return footNote('正在读…');
    if (!supported) {
      return '${v['why']}'.contains('配套驱动')
          ? fixBar('要先装「玩法组件」，才能改按键', '去装', () => push(context, const UpdatePage(more: true)))
          : noteCard('没读到，正在重试', warn: true);
    }
    if (mapOf(v['effective'])?['source'] == 'fallback') {
      return noteCard('按键设置坏了，现在用出厂的。重新改一次就好。', warn: true);
    }
    return mapOf(v['file'])?['error'] == null ? null : noteCard('存的按键设置坏了，重新改一次就好', warn: true);
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    final v = _v, factory = _factory, raw = _raw;
    final supported = v?['supported'] == true && raw != null && factory != null;
    // 它报的原话，给懂行的人看
    final said = [?v?['why'], ?mapOf(v?['effective'])?['error'], ?mapOf(v?['file'])?['error']];
    return StudioView(
      route: '/pad',
      padVisible: true,
      watchPad: true,
      child: PageWithBar(
        text: _msg == null ? null : '$_msg${_late ? '，等一两秒生效' : ''}',
        button: _undo == null ? null : '撤销',
        onTap: _busy ? null : () => _save(_undo!, '已撤销', null),
        page: SubPage(
          relax: true,
          title: '改按键',
          lead: '点一个功能，再选一个键',
          children: [
            if (blk != null) blk else ?_trouble(v, supported),
            if (blk == null && supported) ..._body(r, raw, factory),
            if (blk == null) MoreInfo([for (final x in said) saidRow('$x')]),
          ],
        ),
      ),
    );
  }

  List<Widget> _body(Robot r, PadKeysConfig raw, PadKeysConfig factory) {
    final (cfg, notes) = raw.normalize(factory, _multi, _names);
    final emo = {for (final e in emotions) e.$1};
    final fs = padFunctions(cfg, _names, emo);
    final live = _live(r);
    return [
      if (notes.isNotEmpty) noteCard(['下次改按键时会顺便改掉：', ...notes].join('\n'), warn: true),
      const SizedBox(height: 10),
      QGroup([
        QRow(
          title: '试按键',
          sub: '按手柄只显示名字，它不动。Select 照样会卸力，先扶住它。',
          trailing: Switch(value: _testing, onChanged: _setTesting),
        ),
      ]),
      if (_testing)
        ValueListenableBuilder(
          valueListenable: _lease.ok,
          builder: (context, ok, _) {
            final lines = padWouldDo(cfg, padPressed(live), _names);
            return noteCard(
              !ok
                  ? '等一下，先别按手柄'
                  : live == null
                  ? '先打开手柄'
                  : lines.isEmpty
                  ? '按手柄试试'
                  : lines.join('\n'),
              warn: !ok || live == null,
            );
          },
        ),
      for (final g in padGroups) ...[
        SectionTitle(g),
        QGroup([
          for (final f in fs.where((f) => f.group == g))
            () {
              final at = cfg.specsOf(f.id), was = factory.specsOf(f.id);
              final changed = at.toSet().difference(was.toSet()).isNotEmpty || at.length != was.length;
              return QRow(
                title: f.label,
                sub: changed ? '出厂${was.isEmpty ? '不用' : '是 ${was.map(padSpecName).join('、')}'}' : null,
                trailing: Padding(
                  padding: const EdgeInsets.only(left: 10),
                  child: Text(
                    at.isEmpty ? '不用' : at.map(padSpecName).join('、'),
                    style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: at.isEmpty ? Q.ink3 : Q.accentInk),
                  ),
                ),
                onTap: _busy ? null : () => _edit(cfg, f),
              );
            }(),
        ]),
      ],
      const SectionTitle('组合键'),
      QCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('按住选中的键，再按别的键', style: tBody),
            const SizedBox(height: 10),
            Row(
              children: [
                for (final (i, m) in padModifierKeys.indexed) ...[
                  if (i > 0) const SizedBox(width: 8),
                  Expanded(
                    child: PickChip(
                      padKeyNames[m]!,
                      on: cfg.modifiers.contains(m),
                      onTap: _busy ? null : () => _modifier(cfg, m),
                    ),
                  ),
                ],
              ],
            ),
          ],
        ),
      ),
      const SectionTitle('摇杆'),
      QGroup([
        for (final a in padAxes)
          QRow(
            title: padAxisNames[a]!,
            sub: _stickSub(cfg.sticks[a]!),
            trailing: Text(
              padStickNames[cfg.sticks[a]!['use']] ?? '不用',
              style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: Q.accentInk),
            ),
            onTap: _busy ? null : () => _stick(cfg, a),
          ),
      ]),
      const SectionTitle('不能改的键'),
      const QGroup([QRow(title: 'Start、Select、R3', sub: 'Select 短按卸力，按住 2 秒坐下并关机')]),
      const SizedBox(height: 16),
      QButton.light('恢复出厂按键', busy: _busy, onTap: _busy ? null : () => _reset(cfg)),
    ];
  }

  /// 摇杆那一行的小字：只写改过的
  static String? _stickSub(Map<String, dynamic> s) {
    if (s['use'] == 'none') return null;
    final top = ((numOf(s['scale']) ?? 1) * 100).round();
    final t = [if (s['invert'] == true) '反向', if (top != 100) '推到底 $top%'].join(' · ');
    return t.isEmpty ? null : t;
  }
}

/// 从下面弹出来的卡片。[keys] 一直露在最下面，上面的长了自己滚：横屏时也看得到「保存」
Widget _sheet(BuildContext context, List<Widget> children, {required List<Widget> keys}) => Container(
  margin: const EdgeInsets.all(12),
  constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.85),
  decoration: BoxDecoration(color: Q.card, borderRadius: BorderRadius.circular(26)),
  clipBehavior: Clip.antiAlias,
  child: SafeArea(
    top: false,
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Flexible(child: ListView(shrinkWrap: true, padding: const EdgeInsets.fromLTRB(20, 22, 20, 8), children: children)),
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 6, 20, 16),
          child: Row(
            children: [
              for (final (i, k) in keys.indexed) ...[if (i > 0) const SizedBox(width: 8), Expanded(child: k)],
            ],
          ),
        ),
      ],
    ),
  ),
);

/// 选键：按一下手柄上的键，或者在下面点。返回 (键,)；(null,) = 拿掉；直接关掉 = 不改。
class _KeySheet extends StatefulWidget {
  final Robot robot;
  final _TestLease lease;
  final PadKeysConfig cfg;
  final PadFunction f;
  final Map<String, String> names;
  const _KeySheet({required this.robot, required this.lease, required this.cfg, required this.f, required this.names});
  @override
  State<_KeySheet> createState() => _KeySheetState();
}

class _KeySheetState extends State<_KeySheet> {
  late final _lease = widget.lease;
  final _capture = PadCapture();
  bool _done = false;

  /// 按住哪个键（在屏幕上选组合键时用）
  String? _mod;

  @override
  void initState() {
    super.initState();
    _lease.ok.addListener(_changed);
    widget.robot.addListener(_changed);
  }

  @override
  void dispose() {
    widget.robot.removeListener(_changed);
    _lease.ok.removeListener(_changed);
    super.dispose();
  }

  void _changed() {
    if (!mounted || _done) return;
    final live = _live(widget.robot);
    if (live != null && _lease.ok.value) {
      final spec = _capture.feed(padPressed(live), widget.cfg.modifiers);
      if (spec != null && spec.split('+').every(padBindKeys.contains)) {
        _pick(spec);
        return;
      }
    }
    setState(() {});
  }

  void _pick(String? spec) {
    if (_done) return;
    _done = true;
    Navigator.pop(context, (spec,));
  }

  @override
  Widget build(BuildContext context) {
    final cfg = widget.cfg, f = widget.f;
    final hasPad = _live(widget.robot) != null;
    final mods = f.kind == 'press' ? cfg.modifiers : const <String>[];
    Widget key(String k) {
      final spec = _mod == null ? k : '$_mod+$k';
      final now = cfg.keys[spec];
      return Padding(
        padding: const EdgeInsets.only(top: 8),
        child: Material(
          color: now == f.id ? Q.accentSoft : Q.field,
          borderRadius: BorderRadius.circular(14),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: () => _pick(spec),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
              child: Row(
                children: [
                  Text(padSpecName(spec), style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      now == null ? '空着' : padFunctionLabel(now, widget.names),
                      textAlign: TextAlign.right,
                      overflow: TextOverflow.ellipsis,
                      style: tSmall,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    }

    return _sheet(context, [
      Text('「${f.label}」放到哪个键？', style: tH2.copyWith(fontSize: 20)),
      if (hasPad) ...[
        const SizedBox(height: 8),
        Text(_lease.ok.value ? '直接按手柄上的键，它不会动。或者在下面点。' : '先别按手柄，在下面点', style: tBody),
      ],
      if (mods.isNotEmpty) ...[
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(child: PickChip('单个键', on: _mod == null, onTap: () => setState(() => _mod = null))),
            for (final m in mods) ...[
              const SizedBox(width: 8),
              Expanded(child: PickChip('${padKeyNames[m]} ＋', on: _mod == m, onTap: () => setState(() => _mod = m))),
            ],
          ],
        ),
      ],
      const SizedBox(height: 4),
      for (final k in padBindKeys)
        if (k != _mod) key(k),
    ], keys: [
      if (cfg.specsOf(f.id).isNotEmpty) QButton.soft('拿掉', onTap: () => _pick(null)),
      QButton.soft('取消', onTap: () => Navigator.pop(context)),
    ]);
  }
}

/// 一个摇杆方向：管什么、反向、推到底的幅度、轻碰不算
class _StickSheet extends StatefulWidget {
  final PadKeysConfig cfg;
  final String axis;
  const _StickSheet({required this.cfg, required this.axis});
  @override
  State<_StickSheet> createState() => _StickSheetState();
}

class _StickSheetState extends State<_StickSheet> {
  late PadKeysConfig _cfg = widget.cfg;

  void _set(String k, Object v) => setState(() => _cfg = _cfg.setStick(widget.axis, k, v));

  /// 选了别的方向正管着的：两边对换，不会有两个方向管同一件事
  void _use(String u) => setState(() {
    final mine = _cfg.sticks[widget.axis]!['use'] as String;
    if (u == mine) return;
    final other = u == 'none' ? null : padAxes.where((a) => a != widget.axis && _cfg.sticks[a]!['use'] == u).firstOrNull;
    if (other != null) _cfg = _cfg.setStick(other, 'use', mine);
    _cfg = _cfg.setStick(widget.axis, 'use', u);
  });

  Widget _num(String k, String label, double lo, double hi, double step) {
    final v = (numOf(_cfg.sticks[widget.axis]![k]) ?? lo).toDouble();
    double to(int d) => ((v + step * d).clamp(lo, hi) * 100).round() / 100;
    return Row(
      children: [
        Expanded(child: Text(label, style: tBody)),
        StepPicker(
          '${(v * 100).round()}%',
          label: label,
          onMinus: v <= lo ? null : () => _set(k, to(-1)),
          onPlus: v >= hi ? null : () => _set(k, to(1)),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final s = _cfg.sticks[widget.axis]!;
    return _sheet(context, [
      Text(padAxisNames[widget.axis]!, style: tH2.copyWith(fontSize: 20)),
      const SizedBox(height: 8),
      for (final u in padStickUses)
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: PickChip(
            () {
              final at = padAxes.where((a) => a != widget.axis && u != 'none' && widget.cfg.sticks[a]!['use'] == u).firstOrNull;
              return '${padStickNames[u]}${at == null ? '' : '（和「${padAxisNames[at]}」对换）'}';
            }(),
            on: s['use'] == u,
            onTap: () => _use(u),
          ),
        ),
      const SizedBox(height: 12),
      Row(
        children: [
          const Expanded(child: Text('反向', style: tBody)),
          Switch(value: s['invert'] == true, onChanged: (v) => _set('invert', v)),
        ],
      ),
      _num('scale', '推到底的幅度', 0.1, 1, 0.1),
      _num('deadzone', '轻碰不算', 0, 0.5, 0.05),
    ], keys: [
      QButton('保存', height: 48, onTap: () => Navigator.pop(context, _cfg)),
      QButton.soft('取消', height: 48, onTap: () => Navigator.pop(context)),
    ]);
  }
}
