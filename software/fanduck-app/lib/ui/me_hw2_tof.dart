import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'me_hw2_power.dart';
import 'me_hw_common.dart';
import 'me_pages.dart' show studioBlocker;
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

/// 标定 › 测距：最近的东西多远、前面 8 × 8 格各多远、开关距离传感器。
/// 读 Studio GET /api/tof（要登录，只读；这一页开着、在前台时每半秒读一次，和电脑版一样，离开就不读了）：
///   {ok, data:{state(ready|waiting|unavailable|error), connected, sensor, reason, rows:8, cols:8, hz, seq, age_ms,
///              distance_mm[64], status[64], simulated, 新一些的软件还有 power(on|off|absent)}}
/// 一格算不算有效照电脑版的规矩：status 255 = 没目标；status 5 或 9 且距离 > 0 = 有效；别的 = 读数不可用。
/// 最近、最远、有效格数是按这一帧自己算的。字段照 microduck-replica studio/sensors.py、web/sensors.js 写的，真机上还没对过。
class MeHw2TofPage extends StatefulWidget {
  const MeHw2TofPage({super.key});
  @override
  State<MeHw2TofPage> createState() => _MeHw2TofPageState();
}

/// 一格：kind 是 range（有效）/ none（没目标）/ bad（读数不可用）
class _Zone {
  final String kind;
  final int raw, status;
  const _Zone(this.kind, this.raw, this.status);
}

class _MeHw2TofPageState extends State<MeHw2TofPage>
    with WidgetsBindingObserver {
  static const _path = '/api/tof';

  /// 一帧读数多久以后不算「现在的」（和电脑版一样 3 秒）
  static const _freshMs = 3000;

  late final Robot _robot;
  Timer? _timer;
  bool _reading = false, _front = true, _stopped = false, _wasReady = false;

  /// 不用再读了（关着、没找到、没有这个接口）；点「再试」或开关以后再读
  bool _paused = false;

  /// loading / ready / waiting / unavailable / error / stale / off / absent / missing
  String _state = 'loading';

  /// 它给的原因（原话），或者读不到时的报错；只放进「详细信息」
  String? _reason;
  List<_Zone>? _zones;
  DateTime? _at;
  String? _sensor, _power;
  num? _hz;
  bool _simulated = false;
  int? _sel;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    WidgetsBinding.instance.addObserver(this);
    _schedule(0);
  }

  @override
  void dispose() {
    _stopped = true;
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // 刚连上、或者更新完软件才有了这一项：从头读
    final st = robotOf(context).studio;
    final ready = st.ready && st.known(_path) != false;
    if (ready && !_wasReady) {
      _power = _sensor = null; // 可能换了一只
      _restart();
    }
    _wasReady = ready;
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _front = state == AppLifecycleState.resumed;
  }

  void _schedule(int ms) {
    _timer?.cancel();
    if (_stopped) return;
    _timer = Timer(Duration(milliseconds: ms), _tick);
  }

  void _restart() {
    if (!mounted) return;
    setState(() {
      _paused = false;
      _state = 'loading';
      _reason = null;
      _zones = null;
      _sel = null;
    });
    if (!_reading) _schedule(0);
  }

  Future<void> _tick() async {
    if (_stopped || !mounted || _reading) return;
    if (_paused) return;
    // 这一页不在最上面、App 在后台、没连着：先不读，过一会儿再看
    final top = ModalRoute.of(context)?.isCurrent ?? true;
    if (!_front || !top || !_robot.studioReady) {
      _dropStale();
      _schedule(700);
      return;
    }
    _reading = true;
    final duck = _robot.duckNo;
    var next = 500;
    try {
      final st = _robot.studio;
      if (st.known(_path) != true) await st.has(_path);
      if (duck != _robot.duckNo) return;
      if (st.known(_path) == false) {
        _set('missing', null, paused: true);
        return;
      }
      final t0 = DateTime.now();
      final b = await st.api(_path, timeout: const Duration(seconds: 4));
      final d = mapOf(b is Map && b['data'] is Map ? b['data'] : b);
      _apply(d, DateTime.now().difference(t0).inMilliseconds);
    } catch (e) {
      // 偶尔一次没读到：上一帧还新，先留着。读到一半换了一只的不算
      if (!_fresh && duck == _robot.duckNo) {
        _set('error', describe(e));
        next = 2000;
      }
    } finally {
      _reading = false;
      if (!_paused) _schedule(next);
    }
  }

  /// 上一帧还能不能当成现在的读数
  bool get _fresh {
    final at = _at;
    return _state == 'ready' && at != null && DateTime.now().difference(at).inMilliseconds <= _freshMs;
  }

  void _dropStale() {
    if (_state == 'ready' && !_fresh) _set('stale', null);
  }

  void _set(String state, String? reason, {bool paused = false}) {
    if (!mounted) return;
    setState(() {
      _state = state;
      _reason = reason;
      _paused = paused;
      _zones = null;
      _sel = null;
    });
  }

  void _apply(Map<String, dynamic>? d, int elapsedMs) {
    if (!mounted) return;
    final power = d?['power']?.toString();
    _power = power;
    if (power == 'off') return _set('off', null, paused: true);
    if (power == 'absent') return _set('absent', null, paused: true);
    final s = d?['state'];
    if (d == null ||
        !const ['ready', 'waiting', 'unavailable', 'error'].contains(s)) {
      return _set('error', '数据的格式不对');
    }
    _sensor = d['sensor'] is String ? d['sensor'] as String : null;
    _simulated = d['simulated'] == true;
    _hz = numOf(d['hz']);
    if (s != 'ready') {
      final why = d['reason']?.toString();
      return _set(s as String, why == null || why.isEmpty ? null : why);
    }
    final dist = d['distance_mm'], stat = d['status'];
    final age = numOf(d['age_ms']);
    if (d['rows'] != 8 ||
        d['cols'] != 8 ||
        dist is! List ||
        dist.length != 64 ||
        stat is! List ||
        stat.length != 64 ||
        !dist.every((v) => v is num && v.isFinite) ||
        !stat.every((v) => v is int && v >= 0 && v <= 255) ||
        age == null ||
        age < 0) {
      return _set('error', '不是完整的 8 × 8 读数');
    }
    if (age + elapsedMs >= _freshMs) return _set('stale', null);
    final zones = <_Zone>[];
    for (var i = 0; i < 64; i++) {
      final mm = (dist[i] as num).round(), st = stat[i] as int;
      final kind = st == 255
          ? 'none'
          : ((st == 5 || st == 9) && mm > 0 ? 'range' : 'bad');
      zones.add(_Zone(kind, mm, st));
    }
    setState(() {
      _state = 'ready';
      _reason = null;
      _zones = zones;
      _at = DateTime.now();
    });
  }

  @override
  Widget build(BuildContext context) {
    final blk = studioBlocker(context);
    return SubPage(
      title: '距离传感器',
      children: [
        if (blk != null)
          blk
        else if (_state == 'missing')
          needUpdate(context)
        else ...[
          ..._now(),
          SensorSwitch(
            key: const ValueKey('switch'),
            kind: 'tof',
            power: _power,
            onDone: _restart,
            top: _state == 'off' ? 0 : 10, // 关着时上面没东西
          ),
          MoreInfo(_details(), key: const ValueKey('detail')),
        ],
      ],
    );
  }

  /// 有效的那几格，近的在前
  List<int> get _valid => [
    for (final z in _zones ?? const <_Zone>[])
      if (z.kind == 'range') z.raw,
  ]..sort();

  /// 开关上面那一块：现在怎么样。关着时没有，开关自己看得出来
  List<Widget> _now() {
    const name = '距离传感器';
    switch (_state) {
      case 'off':
        return const [];
      case 'absent':
        return const [
          StatusCard('没找到', label: name, color: Q.accentInk, below: [Text('插好线，再打开试试', style: tBody)]),
        ];
      case 'unavailable' || 'error':
        return [
          const StatusCard('没反应', label: name, color: Q.dangerInk),
          const SizedBox(height: 10),
          QButton.light('再试', onTap: _restart),
        ];
      case 'ready':
        final near = _valid.firstOrNull;
        return [
          StatusCard(
            near == null ? '前面没测到东西' : '前面 ${_far(near)}有东西',
            label: name,
            below: [
              if (_simulated) Text('这是模拟的数，不是真测的', style: tSmall.copyWith(color: Q.accentInk)),
            ],
          ),
          const SizedBox(height: 10),
          _grid(),
        ];
      default:
        return const [loadingCard];
    }
  }

  Widget _grid() {
    final zones = _zones!, valid = _valid, sel = _sel;
    final near = valid.firstOrNull ?? 0, span = (valid.lastOrNull ?? 0) - near;
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 340), // 横屏、平板上不铺满，一屏看得全
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // 写在格子上面：横屏时格子下半截在屏幕外，写下面看不到
            if (sel != null || valid.isNotEmpty)
              Padding(
                padding: const EdgeInsets.fromLTRB(4, 0, 4, 6),
                child: sel == null
                    ? const Text('数字是厘米，颜色越深越近', style: tSmall)
                    : Text(
                        _zoneText(sel, zones[sel]),
                        style: tSmall.copyWith(color: Q.ink, fontWeight: FontWeight.w600),
                      ),
              ),
            for (var row = 0; row < 8; row++)
              Row(
                children: [
                  for (var i = row * 8; i < row * 8 + 8; i++)
                    Expanded(
                      child: _Cell(
                        zone: zones[i],
                        // 颜色越深越近：最近的一格最深
                        depth: span == 0 ? 0 : (zones[i].raw - near) / span,
                        selected: sel == i,
                        onTap: () => setState(() => _sel = i),
                      ),
                    ),
                ],
              ),
          ],
        ),
      ),
    );
  }

  /// 点了一格：第几行第几列、多远
  static String _zoneText(int i, _Zone z) {
    final far = switch (z.kind) {
      'range' => '${numText(z.raw / 10)} 厘米',
      'none' => '没东西',
      _ => '没测准',
    };
    return '第 ${i ~/ 8 + 1} 行第 ${i % 8 + 1} 列：$far';
  }

  static String _far(int mm) => mm < 1000 ? '${(mm / 10).round()} 厘米' : '${(mm / 1000).toStringAsFixed(1)} 米';

  List<Widget> _details() {
    final zones = _state == 'ready' ? _zones : null, valid = _valid, sel = _sel;
    return [
      if (zones != null && valid.isNotEmpty) infoRow('最远', _far(valid.last)),
      if (zones != null) infoRow('测到的格子', '${valid.length} / 64'),
      if (zones != null && sel != null)
        infoRow('点的那一格', '${zones[sel].raw} 毫米，状态 ${zones[sel].status}'),
      if (zones != null && _hz != null) infoRow('每秒测', '${numText(_hz!)} 次'),
      if (_sensor != null) infoRow('型号', _sensor!),
      if (zones != null) infoRow('格子的方向', '和摄像头画面对不上'),
      if (_reason != null) infoRow('原因', _reason!),
    ];
  }
}

/// 8 × 8 里的一格，写的是厘米；没东西、没测准的空着。格子之间的缝也算在能点的地方里，小屏上才点得到
class _Cell extends StatelessWidget {
  final _Zone zone;

  /// 0 = 这一帧里最近，1 = 最远
  final double depth;
  final bool selected;
  final VoidCallback onTap;
  const _Cell({
    required this.zone,
    required this.depth,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final range = zone.kind == 'range';
    final alpha = 1.0 - 0.6 * clamp01(depth);
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.all(1.5),
        child: AspectRatio(
          aspectRatio: 1,
          child: Container(
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: range ? Q.accent.withValues(alpha: alpha) : Q.field,
              borderRadius: BorderRadius.circular(6),
              border: selected ? Border.all(color: Q.orange, width: 2.5) : null,
            ),
            child: range
                ? FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      '${(zone.raw / 10).round()}',
                      maxLines: 1,
                      style: TextStyle(
                        fontSize: 11.5,
                        // 浅色的格子上白字看不清，换深色
                        color: alpha >= 0.62 ? Colors.white : Q.ink,
                      ),
                    ),
                  )
                : null,
          ),
        ),
      ),
    );
  }
}
