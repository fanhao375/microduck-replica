// 倒立、跳跃：装上、做、停、移除。
// 「做」只走 Studio（pad.op skill）：跳之前要站正、倒立之前要先倒过来，这道检查只有那条路上有。
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'func_play.dart';
import 'home_power.dart' show askSheet3;
import 'me_hw_common.dart';
import 'me_pad_keys.dart' show PadKeysPage;
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

class StuntsPage extends StatefulWidget {
  const StuntsPage({super.key});
  @override
  State<StuntsPage> createState() => _StuntsPageState();
}

class _StuntsPageState extends State<StuntsPage> {
  late final Robot _robot;
  Map<String, dynamic>? _more, _models;
  String? _err;
  bool _loading = false, _busy = false, _missing = false;
  Timer? _poll;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _load();
    _poll = Timer.periodic(const Duration(seconds: 2), (_) => _load());
  }

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    if (_loading || _missing || !_robot.studioReady || !_robot.studio.visible) return;
    _loading = true;
    try {
      final a = await _robot.studioApi('/api/more-motions');
      final b = await _robot.studioApi('/api/models');
      if (!mounted) return;
      setState(() {
        _more = mapOf((a as Map)['data']);
        _models = mapOf((b as Map)['data']);
        _err = null;
      });
    } catch (e) {
      await _robot.studio.has('/api/more-motions');
      if (!mounted) return;
      setState(() {
        _missing = _robot.studio.known('/api/more-motions') == false;
        _err = describe(e);
      });
    } finally {
      _loading = false;
    }
  }

  Future<void> _op(String op, Map item, String title) async {
    if (_busy) return;
    final install = op == 'action_install', verb = install ? '装上' : '移除', name = _robot.duckName;
    final ask = install ? '给 $name 装「$title」？' : '移除 $name 的「$title」？';
    if (_robot.posture != 'limp') {
      // 要先卸力：这张卡上就能卸，等它软下来再点一次「装上」「移除」
      final relax = await askSheet3(
        context,
        title: ask,
        lines: ['要先卸力。先扶住它，或者放平在桌上，站着会直接倒。'],
        ok: '卸力',
        no: '已卸力，$verb',
      );
      if (relax == true) await _robot.relax();
      if (relax != false) return;
    } else if (!install && !await confirmSheet(context, title: ask, body: '以后还能再装', ok: '移除')) {
      return;
    }
    if (!mounted) return;
    setState(() => _busy = true);
    await _robot.run(
      '$verb$title',
      () => _send('/api/models/op', {'op': op, 'id': item['id']}, 60, (raw) => switch (raw) {
        _ when raw.contains('运动模式') => '标定还没做完，先不能$verb',
        _ when raw.contains('卸力') => '它还没软下来，先卸力再$verb',
        _ when raw.contains('到上限') => '它的动作装满了，先移除几个',
        _ => '没$verb，再试一次',
      }),
    );
    if (!mounted) return;
    setState(() => _busy = false);
    _load();
  }

  Future<void> _play(String skill, String title) async {
    final hand = skill == 'handstand';
    final yes = await confirmSheet(
      context,
      title: '让 ${_robot.duckName} ${hand ? '倒立' : '跳一下'}？',
      body: hand
          ? '${_robot.driving == true ? '' : '先点「开始走路」，再'}抱起来头朝下拿稳，头贴着地。\n手一直护着，30 秒内把它翻回来。'
          : '它会往前跳。放在地上，前面留半米，别在桌上。\n铺好软垫，手在旁边护着。',
      ok: hand ? '拿稳了，开始' : '准备好了，跳',
    );
    if (!yes || !mounted) return;
    await _robot.skill(skill, title);
    _load();
  }

  /// 停：和手柄 Start 一样，先停下再退出模型接管。不排队，随时能按。
  Future<void> _stop() => _robot.run(
    '停止动作',
    () => _send('/api/more-motions', {'op': 'stop'}, 8, (_) => '扶住它，再点一次'),
    no: '没停下来',
  );

  /// 发给它；没做成的原话不好懂，换成 [say] 那句（原话在指令记录里）
  Future<dynamic> _send(String path, Map<String, dynamic> json, int seconds, String Function(String raw) say) async {
    try {
      return await _robot.studioApi(path, json: json, timeout: Duration(seconds: seconds), log: true);
    } on QError catch (e) {
      throw e.code == 'studio' ? QError('studio', say(e.detail ?? '')) : e;
    }
  }

  /// 它说现在不能做的原因，换成一句人话。和卡片上的说明一样的（先倒过来拿稳）不再说一遍
  static String? _whyNot(String? raw) => switch (raw) {
    null => null,
    _ when raw.contains('倒过来') => null,
    _ when raw.contains('松开摇杆') => '先松开摇杆，站稳了再跳',
    _ when raw.contains('没站正') => '没站正，扶正了再跳',
    _ when raw.contains('Start') => '先点「开始走路」',
    _ when raw.contains('走路模型') => '等它站稳了再跳',
    _ => refusalText(raw),
  };

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final more = _more;
    final can = more?['available'] == true;
    final cannot = more?['reason']?.toString();
    final running = more?['running']?.toString();
    final acts = (_models?['actions'] as List?)?.whereType<Map>().toList() ?? const <Map>[];
    final gates = (playMotion(r)?['skills'] as List?)?.whereType<Map>() ?? const <Map>[];
    Map? itemOf(String skill) => acts.where((a) => mapOf(a['pack'])?['key'] == skill).firstOrNull;
    final any = stuntSkills.keys.any((k) => itemOf(k)?['state'] == 'loaded');
    // 装上、移除要先卸力：都没装、已经卸力的时候，不叫它站起来
    final blk = any && r.posture != 'limp' ? moveBlocker(context) : studioBlocker(context);

    Widget card(String skill, String what) {
      final title = stuntSkills[skill]!, item = itemOf(skill);
      final loaded = item?['state'] == 'loaded';
      final gate = gates.where((g) => g['name'] == skill && g['ok'] == false).firstOrNull;
      // 装不了、站不起来的原因最上面已经说了
      final gone = can && _models != null && item == null;
      final why = !can
          ? null
          : gone
          ? '这个动作被删掉了，去电脑版装回来'
          : loaded
          ? (blk == null ? _whyNot(gate?['why']?.toString()) : null)
          : item?['state'] == 'failed'
          ? '没装好，再装一次'
          : null;
      return Padding(
        padding: const EdgeInsets.only(top: 12),
        child: QCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(child: Text(title, style: tItem)),
                  if (running == skill)
                    Text('正在做', style: tSmall.copyWith(color: Q.okInk, fontWeight: FontWeight.w600)),
                ],
              ),
              const SizedBox(height: 4),
              Text(what, style: tBody),
              if (why != null)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(why, style: tSmall.copyWith(color: Q.warnInk)),
                ),
              const SizedBox(height: 12),
              if (gone)
                QButton.soft(
                  '打开电脑版',
                  height: 46,
                  onTap: openDesktopBlockedWhy(r) != null ? null : () => openDesktopStudio(context),
                )
              else if (!loaded)
                QButton(
                  '装上',
                  height: 46,
                  busy: _busy,
                  onTap: !can || item == null || _busy ? null : () => _op('action_install', item, title),
                )
              else
                Row(
                  children: [
                    Expanded(
                      child: QButton(
                        skill == 'handstand' ? '开始倒立' : '跳一下',
                        height: 46,
                        busy: r.busy.contains(title),
                        onTap: !can || _busy || running != null ? null : () => _play(skill, title),
                      ),
                    ),
                    const SizedBox(width: 8),
                    QButton.soft(
                      '移除',
                      height: 46,
                      expand: false,
                      onTap: _busy || running != null ? null : () => _op('action_uninstall', item!, title),
                    ),
                  ],
                ),
            ],
          ),
        ),
      );
    }

    return StudioView(
      route: '/pad',
      padVisible: true,
      child: SubPage(
        relax: true,
        title: '倒立和跳跃',
        lead: '容易摔，要有人护着。第一次先铺软垫。',
        children: [
          if (_missing && studioBlocker(context) == null)
            fixBar(lackUpdate, '去更新', () => openLack(context, lackUpdate))
          else ...[
            ?blk,
            if (r.studioReady && more == null) _err == null ? footNote('正在读…') : noteCard('没读到，正在重试', warn: true),
            if (r.studioReady && more != null) ...[
              if (!can && cannot != null)
                RegExp('驱动|部署合同').hasMatch(cannot)
                    ? fixBar('先装「玩法组件」，才能装这两个动作', '去装', () => openLack(context, lackKit))
                    : noteCard(refusalText(cannot), warn: true),
              if (any || running != null) ...[
                const SizedBox(height: 10),
                QButton.danger('停止', height: 56, icon: Icons.stop_rounded, onTap: _stop),
                footNote('倒着的时候，先用手拿稳再按停止', color: Q.warnInk),
              ],
              card('hop_stable', '往前跳一下，落地站好'),
              card('handstand', '你把它倒过来拿稳，它自己找平衡，最长 30 秒'),
              if (any) ...[
                const SizedBox(height: 12),
                QGroup([
                  QRow(
                    title: '改手柄按键',
                    sub: '默认按十字左就倒立、按 L3 就跳，别误按',
                    onTap: () => push(context, const PadKeysPage()),
                  ),
                  desktopRow(context, '调舵机力度'),
                ]),
              ],
              details([
                if (!can) ?cannot,
                for (final k in stuntSkills.keys)
                  if (itemOf(k)?['error'] case final Object e) '${stuntSkills[k]}：$e',
              ]),
            ],
          ],
        ],
      ),
    );
  }
}
