import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'me_hw_common.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

/// 标定 › 麦克风：用的是哪个、有没有在听、听到多大声。换收音来源、连蓝牙耳机、复读自测要在电脑版做。
/// 读 Studio GET /api/microphone（要登录，只读；这一页开着、在前台时每 2 秒读一次，和电脑版一样）。
/// 字段照 microduck-replica 的 Studio 写的：microphone_source、microphone_fallback、listening、
/// capture_state(off|starting|active|recovering|failed)、microphone_level_dbfs、voice_ready、self_test、notice、error …
class MicPage extends StatefulWidget {
  const MicPage({super.key});
  @override
  State<MicPage> createState() => _MicPageState();
}

class _MicPageState extends State<MicPage> with WidgetsBindingObserver {
  static const _path = '/api/microphone';
  late final Robot _robot;
  Timer? _timer;
  Map<String, dynamic>? _v;
  String? _err;
  int _missed = 0;
  bool _loading = false, _wasReady = false, _front = true;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    WidgetsBinding.instance.addObserver(this);
    _timer = Timer.periodic(const Duration(seconds: 2), (_) => _load());
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // 连上（或登录好）的那一下马上读一次，不等下一个 2 秒。断开了，上次读的不算
    final ready = robotOf(context).studioReady;
    if (ready && !_wasReady) _load();
    if (!ready) {
      _v = null;
      _err = null;
      _missed = 0;
    }
    _wasReady = ready;
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _front = state == AppLifecycleState.resumed;
  }

  @override
  void dispose() {
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<void> _load() async {
    final top = ModalRoute.of(context)?.isCurrent ?? true;
    if (_loading || !_front || !top || !_robot.studioReady) return;
    _loading = true;
    final st = _robot.studio, duck = _robot.duckNo;
    try {
      // 老软件没有这个接口：先探一下，没有就不去读
      if (st.known(_path) != true) await st.has(_path);
      if (!mounted || duck != _robot.duckNo || st.known(_path) == false) return;
      final b = await st.api(_path, timeout: const Duration(seconds: 6));
      if (!mounted) return;
      _missed = 0;
      setState(() {
        _v = mapOf(b is Map && b['data'] is Map ? b['data'] : b);
        _err = null;
      });
    } catch (e) {
      // 偶尔一次没读到不算，连着两次才说没反应。读到一半换了一只的也不算
      if (mounted && duck == _robot.duckNo && (_v == null || ++_missed > 1)) {
        setState(() {
          _v = null;
          _err = describe(e);
        });
      }
    } finally {
      _loading = false;
    }
  }

  static const _sources = {
    'onboard': '机身麦克风',
    'bluetooth': '蓝牙耳机',
    'external_j2': '外接麦克风（J2）',
    'external_j9': '外接麦克风（J9）',
    'external': '外接麦克风（J2、J9）',
    'both': '机身和外接麦克风',
  };

  Widget _now(Map<String, dynamic> v) {
    final source = _sources[v['microphone_source']];
    final level = numOf(v['microphone_level_dbfs']);
    final (text, color) = switch ((v['capture_state'], v['listening'])) {
      ('failed', _) => ('录音断了', Q.dangerInk),
      // 只有蓝牙耳机断开时才有
      ('recovering', _) => ('断开了，正在重连…', Q.accentInk),
      (_, true) => ('在听', Q.okInk),
      (_, false) => ('没在听', Q.ink),
      _ => ('还没读到', Q.ink2),
    };
    return StatusCard(
      text,
      label: source == null ? '它的麦克风' : '用的是$source',
      color: color,
      below: [
        if (v['microphone_fallback'] == true)
          Text('蓝牙耳机断开了，先用这个', style: tBody.copyWith(color: Q.accentInk)),
        if (level != null && text == '在听') ...[
          const SizedBox(height: 10),
          Row(
            children: [
              const Text('音量', style: tSmall),
              const SizedBox(width: 10),
              Expanded(
                child: LinearProgressIndicator(
                  // 安静的屋子大约 -60，贴着说话接近 0
                  value: clamp01((level + 60) / 60),
                  minHeight: 8,
                  borderRadius: BorderRadius.circular(4),
                  color: Q.ok,
                  backgroundColor: Q.field,
                ),
              ),
            ],
          ),
        ],
      ],
    );
  }

  List<Widget> _details(Map<String, dynamic> v) {
    final level = numOf(v['microphone_level_dbfs']);
    final said = [
      for (final k in ['notice', 'error'])
        if ('${v[k] ?? ''}'.trim().isNotEmpty) '${v[k]}'.trim(),
    ];
    return [
      if (v['voice_ready'] is bool) infoRow('听懂说话', v['voice_ready'] == true ? '准备好了' : '还没准备好'),
      if (v['self_test'] is bool) infoRow('复读自测', v['self_test'] == true ? '开着' : '没开'),
      if (level != null) infoRow('音量', '${level.toStringAsFixed(1)} dBFS'),
      if (said.isNotEmpty) infoRow('它的原话', said.join('\n')),
      ..._raw(v),
    ];
  }

  /// 已经写成中文的几项，下面不再列
  static const _told = {
    'ok', 'voice_ready', 'self_test', 'listening', 'microphone_fallback', 'microphone_level_dbfs', 'notice', 'error',
  };

  /// 别的照它报的原样列（给排查用）
  static List<Widget> _raw(Map v, [String prefix = '']) => [
    for (final e in v.entries)
      if (e.value != null && !(prefix.isEmpty && _told.contains(e.key)))
        if (e.value is Map && (e.value as Map).length <= 12)
          ..._raw(e.value as Map, '$prefix${e.key}.')
        else
          infoRow('$prefix${e.key}', e.value is List ? '${(e.value as List).length} 项' : '${e.value}'),
  ];

  @override
  Widget build(BuildContext context) {
    final blk = studioBlocker(context);
    final v = _v, err = _err;
    return SubPage(
      title: '麦克风',
      children: [
        if (blk != null)
          blk
        else if (_robot.studio.known(_path) == false)
          needUpdate(context)
        else ...[
          if (v != null)
            _now(v)
          else if (err != null)
            const StatusCard('没反应', label: '它的麦克风', color: Q.dangerInk)
          else
            loadingCard,
          if (v?['listening'] == false) ...[
            const SizedBox(height: 10),
            QButton.light('去语音页打开', onTap: () => goTab(context, HomeTab.voice)),
          ],
          MoreInfo(
            v != null ? _details(v) : [if (err != null) infoRow('没读到的原因', err)],
            key: const ValueKey('detail'),
          ),
          const DesktopOnly('换麦克风、连蓝牙耳机、试音要在电脑版做'),
        ],
      ],
    );
  }
}
