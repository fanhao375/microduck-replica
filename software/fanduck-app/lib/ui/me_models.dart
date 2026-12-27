import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'me_hw2_models.dart';
import 'me_hw_common.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

class ModelsPage extends StatefulWidget {
  const ModelsPage({super.key});
  @override
  State<ModelsPage> createState() => _ModelsPageState();
}

/// 走路和站立模型：Studio /api/models（回 {ok, data:{items, slots, bindings, capabilities, …}}），
/// 换模型 /api/models/op {op:"select", slot, id}，恢复内置 {op:"restore", slot}。
/// 能选的动作一个一组，在用的打勾；只有内置的收在一组里。导入、改名的卡片在 me_hw2_models.dart
class _ModelsPageState extends State<ModelsPage> {
  Map<String, dynamic>? _v;
  bool _loading = false, _failed = false;

  /// 正在做的那一个：'op:编号'；没在做是 null
  String? _doing;
  bool get _swapping => _doing?.startsWith(RegExp('select:|restore:')) ?? false;
  bool _importing = false;

  /// 刚换好、恢复好：页面底下提醒它已卸力，要重新站起来
  String? _done;

  /// 上次没做成的原话
  String? _said;
  late final Robot _robot;
  late (String?, bool) _seen;
  Timer? _reload, _retry;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _seen = (_robot.posture, _robot.studioReady);
    _robot.addListener(_onRobot);
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
    // 没读到、或者它说现在换不了：隔几秒再看一眼。都好就不读，免得白占着它
    _retry = Timer.periodic(const Duration(seconds: 4), (_) {
      if (_v == null || _failed || modelSelectWhy(_v) != null) _load();
    });
  }

  @override
  void dispose() {
    _reload?.cancel();
    _retry?.cancel();
    _robot.removeListener(_onRobot);
    super.dispose();
  }

  /// 刚连上、或者姿势变了（比如刚卸力，「现在换不了」那句话可能过时了）：过一秒重读一次（只读；连着变只读最后一次）
  void _onRobot() {
    final now = (_robot.posture, _robot.studioReady);
    if (now == _seen) return;
    _seen = now;
    if (_done != null && now.$1 != null && now.$1 != 'limp') setState(() => _done = null); // 站起来了
    _reload?.cancel();
    _reload = Timer(const Duration(seconds: 1), _load);
  }

  Future<void> _load() async {
    if (_loading || _doing != null || _importing || !mounted || !_robot.studioReady || !_robot.studio.visible) return;
    _loading = true;
    try {
      final b = await _robot.studio.api('/api/models');
      final d = b is Map && b['data'] is Map ? b['data'] : b;
      if (!mounted) return;
      setState(() {
        _v = Map<String, dynamic>.from(d as Map);
        _failed = false;
      });
    } catch (e) {
      describe(e); // 原话记进指令记录
      if (mounted) setState(() => _failed = true);
    } finally {
      _loading = false;
    }
  }

  Future<void> _op(Map<String, dynamic> body, [String? done]) async {
    if (_doing != null) return;
    final r = _robot, duck = r.duckNo;
    final t0 = DateTime.now();
    int ms() => DateTime.now().difference(t0).inMilliseconds;
    setState(() {
      _doing = '${body['op']}:${body['id'] ?? body['slot']}';
      _done = null;
    });
    Map<String, dynamic>? view;
    try {
      // 换模型、恢复内置要先试跑一遍再装上，慢的时候要一分多钟
      final b = await r.studio.api('/api/models/op', json: body, timeout: const Duration(seconds: 100));
      r.logCmd('models.op ${body['op']}', body, 'Studio', 'ok', ms());
      view = b is Map ? mapOf(b['data']) : null;
      _said = null;
      _done = done;
    } catch (e) {
      r.logCmd('models.op ${body['op']}', body, 'Studio', '失败：${describe(e)}', ms());
      _said = describe(e);
      if (duck == r.duckNo) r.toast(modelFail(e), bad: true);
    } finally {
      if (mounted) {
        setState(() {
          _doing = null;
          if (view?['slots'] is List) _v = view;
        });
        // 没成、或者没把新的列表带回来：重读一次，以它现在报的为准
        if (_v != view) await _load();
      }
    }
  }

  /// 哪个动作用的模型。它的叫法里「走路 / 保持」「站立（独立）」不好懂，换一个
  static String _slotName(Map s) => switch (s['slot']) {
    'walk' => '走路',
    'stand' => '站着不动',
    _ => '${s['label'] ?? s['slot'] ?? ''}',
  };

  /// 「用这个」：先问一次再换
  Future<void> _select(Map s, Map it) async {
    if (!await confirmSheet(
      context,
      title: '给 ${_robot.duckName} 换模型？',
      body: '「${_slotName(s)}」换成「${it['name']}」。\n先扶住它、卸力。换完要按「站立锁定」重新站起来，走不稳就点「恢复内置」。',
      ok: '换上',
    )) {
      return;
    }
    await _op({'op': 'select', 'slot': s['slot'], 'id': it['id']}, '换好了，它已卸力');
  }

  Future<void> _restore(Map s) async {
    if (!await confirmSheet(
      context,
      title: '给 ${_robot.duckName} 恢复内置？',
      body: s['default_disabled'] == true
          ? '「${_slotName(s)}」出厂没装，恢复后就不用它了。\n先扶住它、卸力。换完要按「站立锁定」重新站起来。'
          : '「${_slotName(s)}」换回内置的。\n先扶住它、卸力。换完要按「站立锁定」重新站起来。',
      ok: '恢复',
    )) {
      return;
    }
    await _op({'op': 'restore', 'slot': s['slot']}, '恢复好了，它已卸力');
  }

  /// 「⋯」：改名、删除在一张卡片里；删除再问一次
  Future<void> _edit(Map it, String? keepWhy) async {
    final got = await askModelEdit(context, '${it['name'] ?? ''}', keepWhy: keepWhy);
    if (got == null || !mounted) return;
    if (!got.delete) return _op({'op': 'rename', 'id': it['id'], 'name': got.name});
    if (await confirmSheet(context, title: '删除「${it['name']}」？', body: '删了找不回来，要用得重新导入', ok: '删除', danger: true)) {
      await _op({'op': 'delete', 'id': it['id']});
    }
  }

  /// 「导入模型」：选文件、检查、问一次、传给它（都在 importModelPackage 里）
  Future<void> _import() async {
    final (view, said) = await importModelPackage(
      context,
      onSending: (on) {
        if (mounted) setState(() => _importing = on);
      },
    );
    if (!mounted) return;
    setState(() {
      _said = said;
      if (view != null) _v = view;
    });
    if (view == null) await _load();
  }

  /// 换不了、导入不了：一句话，能去解决的给一个键
  Widget? _blocked(String? selectWhy, String? importWhy) {
    final raw = importWhy ?? selectWhy;
    if (raw == null) return null;
    final say = modelWhy(raw) ?? '现在换不了，等一会儿再试';
    if (raw.contains('运动模式')) return fixBar(say, '去标定', () => openCalib(context));
    return noteCard(say, warn: true);
  }

  /// 一行：名字、怎么了；右边是「在用」或者一个键，导入的再加「⋯」
  Widget _row(String name, {String? bad, bool on = false, Widget? act, Widget? more}) => Container(
    color: on && bad == null ? Q.okSoft : null,
    constraints: const BoxConstraints(minHeight: 60),
    padding: EdgeInsets.fromLTRB(16, 8, more == null ? 16 : 4, 8),
    child: Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(name, style: tItem.copyWith(height: 1.35)),
              if (bad != null) Text(bad, style: tSmall.copyWith(color: Q.dangerInk)),
            ],
          ),
        ),
        const SizedBox(width: 10),
        if (on && bad == null) ...[
          const Icon(Icons.check_circle_rounded, size: 20, color: Q.ok),
          const SizedBox(width: 5),
          const Text(
            '在用',
            style: TextStyle(fontWeight: FontWeight.w700, color: Q.okInk),
          ),
        ],
        ?act,
        ?more,
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    robotOf(context);
    final blk = studioBlocker(context);
    final v = blk == null ? _v : null;
    final caps = mapOf(v?['capabilities']);
    final selectWhy = modelSelectWhy(v), importWhy = modelImportWhy(v);
    final working = _doing != null || _importing;
    final canSwap = !working && selectWhy == null;
    final slots = [...?(v?['slots'] as List?)?.whereType<Map>()];
    final items = [...?(v?['items'] as List?)?.whereType<Map>()];

    Widget btn(String text, String key, VoidCallback onTap) =>
        QButton.soft(text, height: 40, expand: false, busy: _doing == key, onTap: canSwap ? onTap : null);

    /// 导入的那几个才有：改名、删除
    Widget more(Map it) {
      final mayDelete = caps?['delete'] != false && it['can_delete'] != false;
      return IconButton(
        tooltip: '改名、删除',
        icon: const Icon(Icons.more_vert_rounded, color: Q.ink2),
        onPressed: working || caps?['rename'] == false
            ? null
            : () => _edit(it, mayDelete ? null : modelKeepWhy('${it['reason'] ?? caps?['reason'] ?? ''}')),
      );
    }

    String nameOf(Map s, Map it) => it['source'] != 'builtin'
        ? '${it['name']}'
        : (it['name'] == null || it['name'] == s['label'] ? '内置' : '${it['name']}（内置）');

    /// 没得选、也没出错的动作：只写现在用的是哪个
    final plain = <Widget>[];
    final groups = <Widget>[];
    var mayRestore = false;
    // 它没回话、或者存模型的地方坏了：不知道现在用的是哪个，就不列
    final unknown =
        v?['error'] != null && (items.isEmpty || slots.every((s) => s['path'] == null && s['error'] == null));
    for (final s in unknown ? const <Map>[] : slots) {
      final mine = items.where((it) => ((it['allowed_slots'] as List?) ?? const []).contains(s['slot'])).toList();
      final now = mine.where((it) => it['id'] == s['model_id']).firstOrNull;
      final broken = s['error'] != null;
      final canRestore = s['default_id'] != null && (broken || s['is_default'] != true);
      mayRestore |= canRestore;
      final other = now != null
          ? null
          : s['path'] != null
          ? '别的模型'
          : (s['default_disabled'] == true ? '出厂没装' : '没装');
      if (!broken && !canRestore && mine.every((it) => it == now)) {
        plain.add(
          QRow(
            title: _slotName(s),
            trailing: Text(other ?? nameOf(s, now!), style: tBody),
          ),
        );
        continue;
      }
      final restore = btn('恢复内置', 'restore:${s['slot']}', () => _restore(s));
      final hasBuiltin = mine.any((it) => it['source'] == 'builtin');
      groups.addAll([
        SectionTitle(_slotName(s)),
        QGroup([
          if (other != null) _row(other, bad: broken ? '用不了' : null, on: s['path'] != null),
          for (final it in mine)
            () {
              final on = it == now, builtin = it['source'] == 'builtin';
              final gone = it['installed'] == false;
              return _row(
                nameOf(s, it),
                on: on,
                bad: gone ? (builtin ? '文件坏了，用不了' : '文件坏了，要重新导入') : (on && broken ? '用不了' : null),
                act: gone || (on && !broken)
                    ? null
                    : builtin && canRestore
                    ? restore
                    : (on ? null : btn('用这个', 'select:${it['id']}', () => _select(s, it))),
                more: builtin ? null : more(it),
              );
            }(),
          if (canRestore && !hasBuiltin) _row('出厂没装', act: restore),
        ]),
      ]);
    }

    // 它说的原话，给懂行的人看
    final said = [
      ?selectWhy,
      if (importWhy != selectWhy) ?importWhy,
      for (final s in slots)
        if (s['error'] != null)
          '${_slotName(s)}：${s['error']}'
        else if (s['path'] != null && !items.any((it) => it['id'] == s['model_id']))
          '${_slotName(s)}：${s['path']}',
      ?_said,
    ];
    return PageWithBar(
      text: _swapping ? '正在换，可能要一分钟' : (_done == null ? null : '$_done。扶住它，再点「站立锁定」站起来。'),
      button: _swapping ? null : '去遥控',
      onTap: () => goTab(context, HomeTab.remote),
      page: SubPage(
        relax: true,
        title: '走路和站立模型',
        lead: mayRestore ? '一般不用动。走不稳就点「恢复内置」。' : '一般不用动',
        children: [
          ?blk,
          if (blk == null && _failed)
            noteCard('没读到，正在重试', warn: true)
          else if (blk == null && v == null)
            footNote('正在读…'),
          ?_blocked(selectWhy, importWhy),
          ...groups,
          if (plain.isNotEmpty) ...[
            if (groups.isEmpty) const SizedBox(height: 10) else const SectionTitle('其他'),
            QGroup(plain),
          ],
          if (v != null) ...[
            const SizedBox(height: 16),
            QButton.light('导入模型', busy: _importing, onTap: working || importWhy != null ? null : _import),
            footNote(_importing ? '正在导入，要一两分钟，先别离开这一页' : '选 .zip 或 .tar.gz 的模型包'),
            MoreInfo([for (final x in said) saidRow(x)]),
          ],
        ],
      ),
    );
  }
}
