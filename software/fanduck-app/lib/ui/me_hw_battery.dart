import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'me_hw_common.dart';
import 'me_pages.dart';
import 'me_update.dart';
import 'theme.dart';
import 'widgets.dart';

/// 电池页用的几句话和颜色、手机上的电量低提醒、「电池设置」那一页。
/// 设置走 Studio /ws 的 battery.op（照 microduck-replica studio/battery_svc.py、battery.py 写的，真机上还没对过）：
///   {op:'get'} → {settings{preset, warn_pct, red_pct, load_floor_v, cal_offset_v}, defaults, ranges{k:[lo,hi]}, presets{k:名字}}
///   {op:'set', values:{…只带改了的}} → 同上（存在它身上，马上生效）
///   {op:'calibrate', measured_v} → {ok, offset, confirm, reason, servo_v}（只算不存；确认后再 set {cal_offset_v}）
/// 这些数只管提醒（Studio 的电量估算），不会让它自己做什么。范围、默认值都用它报的，App 里不写死。

/// Studio 的电量估算（state.battery）；没连 Studio 是 null
Map<String, dynamic>? batteryInfo(Robot r) => mapOf(r.studioState?['battery']);

/// 电量条的颜色：电量低红、该充电橙，都按它自己报的数；没报就不变色
Color batteryBarColor(Map<String, dynamic>? b, double? pct) {
  final red = numOf(b?['red_pct']), warn = numOf(b?['warn_pct']);
  if (b?['red'] == true || (pct != null && red != null && pct <= red)) return Q.danger;
  if (b?['warn'] == true || (pct != null && warn != null && pct <= warn)) return Q.orange;
  return Q.ok;
}

/// 该充电时的那句话，和要不要紧；电量够是 null。说法和「要处理的事」一样（todo.dart）
(String, bool)? batteryLow(Map<String, dynamic>? b) {
  if (b?['low_volt'] == true && b?['preset'] == 'bench') return ('供电电压太低，看看电源和线', true);
  if (b?['red'] == true || b?['low_volt'] == true) return ('电量低，先让它坐下充电', true);
  if (b?['warn'] == true) return ('电量不多了，准备充电', false);
  return null;
}

/// 现在这个数不太准，或者没有数，为什么；平时是 null
String? batteryModeNote(Map<String, dynamic>? b) => switch (b?['mode']) {
  'load_rough' => '走着的时候偏低，停下来看更准',
  'estimating' => '刚开始读，过半分钟更准',
  'bench' => '接的是台架电源，不算电量',
  _ => null,
};

/// 没电了会怎样：多数不会自己停下。它的设置里开了「没电自动坐下关机」的才会，调舵机时也不管
String batteryEmptyNote(Map<String, dynamic>? b) =>
    b?['shutdown'] == true && b?['source'] != 'servo' ? '快没电时它会自己坐下、关机' : '没电了它不会自己停下';

/// 主板不对劲时的一句话（hot、throttled、limited 都是它自己判的）；正常是 null
String? boardTrouble(Robot r) {
  final c = mapOf(r.studioState?['cpu']);
  if (c?['hot'] == true || c?['throttled'] == true) return '太烫，歇一会儿';
  if (c?['limited'] == true) return '变慢了，动作可能会卡';
  return null;
}

/// 主板的细项（state.cpu），放在「详细信息」里：报了哪项写哪项，读不到的不写
List<Widget> cpuDetailRows(Robot r) {
  final c = mapOf(r.studioState?['cpu']);
  if (c == null) return const [];
  final khz = numOf(c['khz']), maxKhz = numOf(c['max_khz']);
  final lv = numOf(c['level']), maxLv = numOf(c['max_level']);
  final src = c['src']?.toString();
  final why = c['why']?.toString();
  final slow = c['throttled'] == true
      ? '降频了，因为太热'
      : c['limited'] == true
      ? '降频了，不是因为热'
      : c['throttled'] == false
      ? '没有'
      : null;
  return [
    if (slow != null) kv('主板降频', slow),
    if (khz != null && maxKhz != null)
      kv('允许的主频', '${(khz / 1000).round()} / ${(maxKhz / 1000).round()} MHz'),
    if (lv != null && maxLv != null) kv('温控档位', '${numText(lv)} / ${numText(maxLv)}'),
    if (src != null)
      kv(
        '温度来源',
        switch (src) {
          'robotd' => '控制程序',
          'studio' => '电脑版',
          _ => src,
        },
      ),
    if (numOf(c['c']) == null && why != null && why.isNotEmpty) kv('主板温度读不到', why),
  ];
}

// ----------------------------------------------------------------------------
/// 「电量低时手机震一下」：只在手机上的开关。电量刚变低时，手机震一下、弹一条提示。
/// 不给它发任何东西。这个 App 里没有放提示音的组件，所以不是「响一声」。
class BatteryRedAlert extends ChangeNotifier {
  static const _key = 'battery.redAlert';
  final Robot robot;
  bool on = true;
  bool? _wasRed;
  int _duck = -1; // [_wasRed] 说的是哪一只
  bool _gone = false;

  static BatteryRedAlert of(Robot r) =>
      r.ext<BatteryRedAlert>((r) => BatteryRedAlert(r));

  BatteryRedAlert(this.robot) {
    robot.addListener(_check);
    _load();
  }

  Future<void> _load() async {
    try {
      final p = await SharedPreferences.getInstance();
      on = p.getBool(_key) ?? true;
      if (!_gone) notifyListeners();
    } catch (_) {}
  }

  Future<void> set(bool v) async {
    on = v;
    if (!_gone) notifyListeners();
    try {
      final p = await SharedPreferences.getInstance();
      await p.setBool(_key, v);
    } catch (_) {}
  }

  void _check() {
    // 换了一只：上一只的电量不算数
    if (_duck != robot.duckNo) {
      _duck = robot.duckNo;
      _wasRed = null;
    }
    final b = batteryInfo(robot);
    final red = b?['red'];
    if (red is! bool) return;
    // 只在「刚才还够、现在低了」时提醒一次；一连上就已经低了的不算（「要处理的事」里本来就有）
    if (_wasRed == false && red && on) {
      HapticFeedback.heavyImpact();
      final pct = numOf(b?['pct']);
      robot.toast('${pct == null ? '电量低' : '电量只剩 ${pct.round()}%'}，先停下来充电', bad: true);
    }
    _wasRed = red;
  }

  @override
  void dispose() {
    _gone = true;
    robot.removeListener(_check);
    super.dispose();
  }
}

// ----------------------------------------------------------------------------
const _labels = <String, String>{
  'preset': '电池型号',
  'warn_pct': '低于多少提醒充电',
  'red_pct': '低于多少算电量低',
  'load_floor_v': '电压低于多少提醒',
  'cal_offset_v': '电压修正',
};

String _signed(num v) => '${v >= 0 ? '+' : ''}${v.toStringAsFixed(2)}';

/// 电压：两位小数，末尾的 0 去掉一个（6.90 → 6.9，7.42 → 7.42）
String _volts(num v) {
  final s = v.toStringAsFixed(2);
  return s.endsWith('0') ? s.substring(0, s.length - 1) : s;
}

/// 电池设置：型号、低于多少提醒、电压校准。存在它自己身上，换手机也一样。
/// 进来先发一次只读的 get；回来的东西里有 settings 和 ranges 才出编辑器，否则写一句怎么办。
class BatterySettingsPage extends StatefulWidget {
  const BatterySettingsPage({super.key});
  @override
  State<BatterySettingsPage> createState() => _BatterySettingsPageState();
}

class _BatterySettingsPageState extends State<BatterySettingsPage> {
  late final Robot _robot;
  Map<String, dynamic>? _data;
  Map<String, dynamic> _form = {};

  /// 它的软件太旧，没有这几项设置
  bool _old = false;
  bool _loading = false, _saving = false, _calBusy = false, _tried = false;
  bool get _busy => _saving || _calBusy;
  double? _meter;
  String? _calErr;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _robot.addListener(_onRobot);
    WidgetsBinding.instance.addPostFrameCallback((_) => _onRobot());
  }

  @override
  void dispose() {
    _robot.removeListener(_onRobot);
    super.dispose();
  }

  /// Studio 连上以后读一次设置（只读）。读不到不自己重试，等用户点「再读一次」
  void _onRobot() {
    if (!mounted || _tried || _loading || !_robot.studioReady) return;
    _load();
  }

  Map<String, dynamic> get _settings =>
      mapOf(_data?['settings']) ?? const <String, dynamic>{};
  Map<String, dynamic>? get _defaults => mapOf(_data?['defaults']);

  (num, num)? _range(String k) {
    final v = mapOf(_data?['ranges'])?[k];
    if (v is List && v.length == 2) {
      final lo = numOf(v[0]), hi = numOf(v[1]);
      if (lo != null && hi != null && lo <= hi) return (lo, hi);
    }
    return null;
  }

  static bool _same(dynamic a, dynamic b) =>
      a is num && b is num ? (a - b).abs() < 0.005 : a == b;

  Map<String, dynamic> _changes() => {
    for (final k in _labels.keys)
      if (_settings.containsKey(k) && !_same(_settings[k], _form[k])) k: _form[k],
  };

  void _apply(Map<String, dynamic> d) {
    _data = d;
    _form = Map<String, dynamic>.from(mapOf(d['settings']) ?? const {});
  }

  Future<void> _load() async {
    _tried = true;
    setState(() => _loading = true);
    var old = false;
    Map<String, dynamic>? got;
    try {
      final d = mapOf(
        await _robot.studioCmd('battery.op', {
          'op': 'get',
        }, const Duration(seconds: 8)),
      );
      if (d == null || mapOf(d['settings']) == null || mapOf(d['ranges']) == null) {
        old = true;
      } else {
        got = d;
      }
    } catch (e) {
      // 只是读，不肯给就是没有这个功能；别的（断了、没回应）可以再读一次
      old = e is QError && e.code == 'refused';
    }
    if (!mounted) return;
    setState(() {
      _loading = false;
      _old = old;
      if (got != null) _apply(got);
    });
  }

  String _show(String k, dynamic v) {
    if (k == 'preset') {
      return mapOf(_data?['presets'])?[v]?.toString() ?? v?.toString() ?? '没设';
    }
    final n = numOf(v);
    if (n == null) return '没设';
    return switch (k) {
      'warn_pct' || 'red_pct' => '${n.round()}%',
      'cal_offset_v' => '${_signed(n)} V',
      _ => '${_volts(n)} V',
    };
  }

  /// 存设置。values 只带改了的；百分比发整数，电压最多两位小数（它那边就是这么收的）
  Future<void> _save(Map<String, dynamic> values) async {
    final send = <String, dynamic>{
      for (final e in values.entries)
        e.key: switch (e.key) {
          'warn_pct' || 'red_pct' => (e.value as num).round(),
          'preset' => e.value,
          _ => ((e.value as num) * 100).round() / 100,
        },
    };
    // 只存其中一项（比如电压修正）时，表单里别的还没存的改动留着
    final pending = {
      for (final e in _changes().entries)
        if (!values.containsKey(e.key)) e.key: e.value,
    };
    setState(() => _saving = true);
    try {
      final d = mapOf(
        await _robot.studioCmd('battery.op', {
          'op': 'set',
          'values': send,
        }, const Duration(seconds: 8)),
      );
      _robot.toast('存好了');
      if (mounted) {
        setState(() {
          if (d != null && mapOf(d['settings']) != null) {
            _apply(d);
            _form.addAll(pending);
          } else {
            // 没回新的设置：重新读一次，不拿自己发的当结果
            _tried = false;
          }
        });
        _onRobot();
      }
    } catch (e) {
      _robot.toast('没存成：${describe(e)}', bad: true);
    }
    if (mounted) setState(() => _saving = false);
  }

  Future<void> _askSave() async {
    final ch = _changes();
    if (ch.isEmpty) return;
    final yes = await confirmSheet(
      context,
      title: '改 ${_robot.duckName} 的电池设置？',
      body: [
        for (final e in ch.entries)
          '${_labels[e.key]}：${_show(e.key, _settings[e.key])} → ${_show(e.key, e.value)}',
      ].join('\n'),
      ok: '保存',
    );
    if (yes && mounted) await _save(ch);
  }

  /// 每一项填回默认值（电压修正也回到 0），点「保存」才生效
  Map<String, dynamic> get _toDefault => {
    for (final k in _labels.keys)
      if (_settings.containsKey(k) && _defaults?.containsKey(k) == true && !_same(_form[k], _defaults![k]))
        k: _defaults![k],
  };

  void _step(String k, num delta, num lo, num hi) {
    final cur = numOf(_form[k]);
    if (cur == null) return;
    var v = cur + delta;
    if (v < lo) v = lo;
    if (v > hi) v = hi;
    setState(() => _form[k] = k.endsWith('_pct') ? v.round() : (v * 100).round() / 100);
  }

  /// 一行步进：标签、−、值、＋。lo / hi 是这一项现在能到的范围（已经算上两个百分比至少差 5%）
  Widget _stepper(String k, num step, num lo, num hi, {String? sub}) {
    final cur = numOf(_form[k]);
    return _StepRow(
      label: _labels[k]!,
      sub: sub,
      value: _show(k, _form[k]),
      onMinus: cur == null || cur <= lo + 1e-9 || _busy ? null : () => _step(k, -step, lo, hi),
      onPlus: cur == null || cur >= hi - 1e-9 || _busy ? null : () => _step(k, step, lo, hi),
    );
  }

  void _setMeter(double v) => setState(() {
    _meter = (v * 100).round() / 100;
    _calErr = null;
  });

  Future<void> _typeMeter() async {
    final c = TextEditingController(text: _meter?.toStringAsFixed(2) ?? '');
    final v = await showDialog<double>(
      context: context,
      builder: (d) => TypeDialog(
        title: '量到的电压（V）',
        field: TextField(
          controller: c,
          autofocus: true,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(hintText: '万用表上的读数'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d), child: const Text('取消')),
          FilledButton(
            onPressed: () => Navigator.pop(d, double.tryParse(c.text.trim())),
            child: const Text('好'),
          ),
        ],
      ),
    );
    if (v != null && v.isFinite && mounted) _setMeter(v);
  }

  void _stepMeter(double delta) {
    // 第一次点从它现在报的电压开始，省得从头按
    final base = _meter ?? _robot.batteryVolts;
    if (base == null) {
      _typeMeter();
      return;
    }
    _setMeter((_meter == null ? base : base + delta).clamp(6.0, 9.0).toDouble());
  }

  /// 让它算差多少，问过再存
  Future<void> _calibrate() async {
    final v = _meter;
    if (v == null) return;
    setState(() {
      _calBusy = true;
      _calErr = null;
    });
    Map<String, dynamic>? got;
    String? err;
    try {
      got = mapOf(
        await _robot.studioCmd('battery.op', {
          'op': 'calibrate',
          'measured_v': v,
        }, const Duration(seconds: 8)),
      );
    } catch (e) {
      err = describe(e);
    }
    if (!mounted) return;
    final off = got?['ok'] == true ? numOf(got!['offset']) : null;
    setState(() {
      _calBusy = false;
      if (off == null) {
        final why = got?['reason']?.toString();
        _calErr = why != null && why.contains('多半是量错') ? '和它读到的差太多，多半量错了。量电池接口，再填一次。' : why ?? err ?? '没算出来，再试一次';
      }
    });
    if (off == null) return;
    final read = numOf(got!['servo_v']);
    final yes = await confirmSheet(
      context,
      title: '把 ${_robot.duckName} 的电压修正 ${_signed(off)}\u00a0V？',
      body: [
        if (read == null)
          '现在修正了 ${_show('cal_offset_v', _settings['cal_offset_v'])}。'
        else
          '它读到 ${read.toStringAsFixed(2)} V，你量到 ${v.toStringAsFixed(2)} V。',
        if (got['confirm'] == true) '差得有点多，确认量的是电池接口。',
      ].join('\n'),
      ok: '修正',
    );
    if (yes && mounted) await _save({'cal_offset_v': off});
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final blk = studioBlocker(context);
    return UnsavedGuard(
      dirty: _data != null && _changes().isNotEmpty,
      drop: () => setState(() => _apply(_data!)),
      child: SubPage(
        title: '电池设置',
        children: [
          ?blk,
          if (_data != null)
            ..._editor(r)
          else if (blk == null)
            _loading || !_tried
                ? footNote('正在读…')
                : _old
                ? fixBar('更新软件后才能改', '去更新', () => push(context, const UpdatePage()))
                : fixBar('没读到电池设置', '再读一次', _load),
        ],
      ),
    );
  }

  List<Widget> _editor(Robot r) {
    final presets = mapOf(_data?['presets']);
    final bench = _form['preset'] == 'bench';
    final warnR = _range('warn_pct'), redR = _range('red_pct');
    final floorR = _range('load_floor_v');
    final warn = numOf(_form['warn_pct']), red = numOf(_form['red_pct']);
    final off = numOf(_settings['cal_offset_v']);
    final reset = _toDefault;
    final limp = r.posture == 'limp';
    // 两个百分比至少差 5%：到头了才写为什么点不动
    final close = warn != null && red != null && warn - red <= 5;
    return [
      if (_settings.containsKey('preset') && presets != null && presets.isNotEmpty) ...[
        const SectionTitle('电池型号'),
        QGroup([
          for (final e in presets.entries)
            _RadioRow(
              label: e.value?.toString() ?? e.key,
              on: _form['preset'] == e.key,
              onTap: _busy ? null : () => setState(() => _form['preset'] = e.key),
            ),
        ]),
        if (bench) footNote('用台架电源时不显示电量，只在电压太低时提醒'),
      ],
      const SectionTitle('提醒'),
      QGroup([
        if (!bench && warnR != null && warn != null)
          _stepper(
            'warn_pct',
            1,
            red == null || red + 5 < warnR.$1 ? warnR.$1 : red + 5,
            warnR.$2,
          ),
        if (!bench && redR != null && red != null)
          _stepper(
            'red_pct',
            1,
            redR.$1,
            warn == null || warn - 5 > redR.$2 ? redR.$2 : warn - 5,
            sub: close ? '要比上面低 5%' : null,
          ),
        if (floorR != null && numOf(_form['load_floor_v']) != null)
          _stepper('load_floor_v', 0.1, floorR.$1, floorR.$2),
      ]),
      const SizedBox(height: 12),
      Row(
        children: [
          Expanded(
            child: QButton(
              '保存',
              height: 48,
              busy: _saving,
              onTap: _changes().isNotEmpty && !_calBusy ? _askSave : null,
            ),
          ),
          if (_defaults != null) ...[
            const SizedBox(width: 8),
            QButton.light(
              '恢复默认',
              expand: false,
              onTap: reset.isEmpty || _busy ? null : () => setState(() => _form.addAll(reset)),
            ),
          ],
        ],
      ),
      if (off != null) ...[
        SectionTitle(
          '电压校准',
          trailing: Text(off == 0 ? '还没校准过' : '已修正 ${_signed(off)} V', style: tSmall),
        ),
        QGroup([
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    '${limp ? '已卸力' : '先扶住它再卸力'}，放 30 秒。\n用万用表量电池电压，填在下面。',
                    style: const TextStyle(fontSize: 14, height: 1.5),
                  ),
                ),
                if (!limp) ...[
                  const SizedBox(width: 10),
                  const RelaxButton(height: 40),
                ],
              ],
            ),
          ),
          _StepRow(
            label: '量到的电压',
            value: _meter == null ? '点这里填' : '${_meter!.toStringAsFixed(2)} V',
            onMinus: _busy ? null : () => _stepMeter(-0.01),
            onPlus: _busy ? null : () => _stepMeter(0.01),
            onValue: _busy ? null : _typeMeter,
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                QButton.dark(
                  '校准',
                  height: 44,
                  busy: _calBusy,
                  onTap: _meter == null || _saving ? null : _calibrate,
                ),
                if (_calErr != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Text(_calErr!, style: tSmall.copyWith(color: Q.dangerInk)),
                  ),
              ],
            ),
          ),
        ]),
      ],
    ];
  }
}

class _RadioRow extends StatelessWidget {
  final String label;
  final bool on;
  final VoidCallback? onTap;
  const _RadioRow({required this.label, required this.on, this.onTap});
  @override
  Widget build(BuildContext context) => InkWell(
    onTap: onTap,
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      child: Row(
        children: [
          Container(
            width: 22,
            height: 22,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              border: Border.all(color: on ? Q.accent : Q.border, width: 2),
            ),
            child: on
                ? Container(
                    width: 10,
                    height: 10,
                    decoration: const BoxDecoration(
                      color: Q.accent,
                      shape: BoxShape.circle,
                    ),
                  )
                : null,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              label,
              style: TextStyle(
                fontSize: 15,
                fontWeight: on ? FontWeight.w600 : FontWeight.w400,
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

class _StepRow extends StatelessWidget {
  final String label, value;
  final String? sub;
  final VoidCallback? onMinus, onPlus, onValue;
  const _StepRow({
    required this.label,
    required this.value,
    this.sub,
    this.onMinus,
    this.onPlus,
    this.onValue,
  });

  static Widget _btn(String t, String say, VoidCallback? onTap) => Semantics(
    button: true,
    label: say,
    child: Opacity(
      opacity: onTap == null ? 0.4 : 1,
      child: Material(
        color: Q.field,
        shape: const CircleBorder(),
        child: InkWell(
          customBorder: const CircleBorder(),
          onTap: onTap,
          child: SizedBox(
            width: 44,
            height: 44,
            child: Center(child: Text(t, style: const TextStyle(fontSize: 18))),
          ),
        ),
      ),
    ),
  );

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
    child: Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: const TextStyle(fontSize: 15)),
              if (sub != null && sub!.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 2),
                  child: Text(sub!, style: tSmall),
                ),
            ],
          ),
        ),
        const SizedBox(width: 8),
        _btn('−', '$label 减', onMinus),
        GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTap: onValue,
          child: Container(
            constraints: const BoxConstraints(minWidth: 68),
            height: 44,
            alignment: Alignment.center,
            child: Text(
              value,
              style: TextStyle(
                fontSize: 15,
                fontWeight: FontWeight.w600,
                color: onValue != null ? Q.accentInk : Q.ink,
              ),
            ),
          ),
        ),
        _btn('＋', '$label 加', onPlus),
      ],
    ),
  );
}
