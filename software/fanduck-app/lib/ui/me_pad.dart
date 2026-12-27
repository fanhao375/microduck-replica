import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/pad_keys.dart';
import '../robot/robot.dart';
import 'me_hw_common.dart';
import 'me_hw_pad.dart';
import 'me_pad_keys.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

/// 手柄：现在这个手柄、急停管不管用（me_hw_pad.dart），下面是测急停、改按键、每个键做什么、配过的手柄。
/// 配新手柄 App 里做不了，去电脑版
class PadPage extends StatelessWidget {
  const PadPage({super.key});

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    final pads = blk == null ? PadNow.of(r).pads : const <Map>[];
    // 这一页开着时每 2 秒告诉 Studio「有人在看手柄」（和电脑版手柄页一样），它才去读记着哪些手柄、有没有输入
    return StudioView(
      route: '/pad',
      watchPad: true,
      child: SubPage(
        relax: true,
        title: '手柄',
        lead: '手柄和手机一起用时，它听手柄的',
        children: [
          if (blk != null) ...[blk, const SizedBox(height: 10)],
          const PadStatusCard(),
          const SizedBox(height: 12),
          QGroup([
            QRow(
              icon: Icons.pan_tool_outlined,
              title: '测急停',
              sub: '短按 Select，看它会不会马上卸力',
              onTap: () => push(context, const PadEstopPage()),
            ),
            QRow(icon: Icons.tune_rounded, title: '改按键', onTap: () => push(context, const PadKeysPage())),
            QRow(icon: Icons.list_alt_rounded, title: '每个键做什么', onTap: () => push(context, const PadKeyTablePage())),
            if (pads.isNotEmpty)
              QRow(
                icon: Icons.sports_esports_outlined,
                title: '配过的手柄',
                trailing: rowValue('${pads.length} 个'),
                onTap: () => push(context, const PadKnownPage()),
              ),
            if (!PadNow.of(r).never)
              QRow(
                icon: Icons.add_rounded,
                title: '配新手柄',
                trailing: QButton.soft(
                  '打开电脑版',
                  height: 40,
                  expand: false,
                  onTap: openDesktopBlockedWhy(r) != null ? null : () => openDesktopStudio(context),
                ),
              ),
          ]),
        ],
      ),
    );
  }
}

/// 每个键做什么：不能改的三个键，和现在真正生效的那张表（改过的写着出厂是什么）
class PadKeyTablePage extends StatefulWidget {
  const PadKeyTablePage({super.key});
  @override
  State<PadKeyTablePage> createState() => _PadKeyTablePageState();
}

class _PadKeyTablePageState extends State<PadKeyTablePage> {
  /// 能改按键的，照「改按键」里那份；老软件的，照 /api/models 的绑定
  List<PadKeyLine>? _keys;
  bool _old = false, _loading = false, _failed = false, _wasReady = false;

  /// 光看名字说不清的
  static const _notes = {
    'sys:body_mode': '倾斜、下蹲',
    'sys:reboot': '舵机锁住不动时用。先扶住它，它会软下来，再按 Start 站起来。',
    'sys:walk_roller': '装了轮子才用',
  };

  /// 老软件的绑定里没有这几个，手柄出厂就是这样
  static const _fixed = {
    'north': 'sys:head_mode',
    'east': 'sys:body_mode',
    'dr': 'sys:reboot',
    'du': 'sys:walk_roller',
  };

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // 连上（或登录好）的那一下读一次
    final ready = robotOf(context).studioReady;
    if (ready && !_wasReady) _load();
    _wasReady = ready;
  }

  Future<void> _load() async {
    if (_loading) return;
    _loading = true;
    try {
      final r = RobotScope.read(context);
      final b = await r.studio.api('/api/models');
      final d = (b is Map && b['data'] is Map ? b['data'] : b) as Map;
      final now = await padKeyTable(r, d);
      final keys =
          now ??
          [
            for (final b in (d['bindings'] as List? ?? const []).whereType<Map>())
              (
                key: '${b['label'] ?? b['button'] ?? ''}',
                does: '${b['action_name'] ?? skillNames[b['skill']] ?? b['skill'] ?? '不用'}',
                was: null,
                function: null,
                error: b['error']?.toString(),
              ),
            for (final e in _fixed.entries)
              (key: padKeyNames[e.key]!, does: padFunctionLabel(e.value), was: null, function: e.value, error: null),
          ];
      if (!mounted) return;
      setState(() {
        _keys = keys;
        _old = now == null;
        _failed = false;
      });
    } catch (e) {
      describe(e); // 原话记进指令记录
      if (mounted) setState(() => _failed = true);
    } finally {
      _loading = false;
    }
  }

  Widget _row(String key, String does, {List<String> notes = const [], bool broken = false}) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(width: 96, child: Text(key, style: tItem.copyWith(fontSize: 15))),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(does, style: const TextStyle(fontSize: 15, height: 1.35)),
              for (final n in notes) Text(n, style: tSmall),
              if (broken) Text('没装好，按了没反应', style: tSmall.copyWith(color: Q.dangerInk)),
            ],
          ),
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    final keys = _keys;
    return SubPage(
      relax: true,
      title: '每个键做什么',
      children: [
        ?studioBlocker(context),
        const SizedBox(height: 10),
        QGroup([
          _row('Start', '站起来、开始走路、停下'),
          _row('Select', '短按卸力，按住 2 秒坐下并关机'),
          if (keys != null && !_old) _row('R3', '开 / 关听你说话'),
        ]),
        if (_failed && keys == null) fixBar('没读到别的键', '再读一次', _load),
        // 还没连上、没登录、没读到：先写出厂的
        if (keys == null && (_failed || studioBlocker(context) != null)) ...[
          const SectionTitle('出厂是这样，改过的以改的为准'),
          QGroup([
            for (final e in _fixed.entries)
              _row(padKeyNames[e.key]!, padFunctionLabel(e.value), notes: [?_notes[e.value]]),
          ]),
        ],
        if (keys != null) ...[
          const SizedBox(height: 12),
          QGroup([
            for (final k in keys)
              _row(
                k.key,
                k.does,
                notes: [?_notes[k.function], if (k.was != null) '改过，出厂是「${k.was}」'],
                broken: k.error != null,
              ),
          ]),
          MoreInfo([
            for (final k in keys)
              if (k.error != null) kv(k.key, k.error!),
          ]),
        ],
      ],
    );
  }
}
