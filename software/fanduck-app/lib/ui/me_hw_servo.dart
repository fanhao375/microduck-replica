import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../robot/robot.dart';
import 'me_hw_common.dart';
import 'theme.dart';
import 'widgets.dart';

/// 舵机页的只读读数。心跳里的 route 是 '/servos' 时 Studio 推 t:'servo'：没人接管总线时是用主程序的数据拼的
/// 只读表（source:'robotd'），有人在调舵机时是总线上读到的（source:'bus'）。
///   {state, source, online, total, avg_volts, rows[{id, cn, en, group(L|R|H), raw, deg, volt, temp, temp_limit,
///     load, current_ma, status, torque, fresh, age_ms, comm{asked, ok, missed, …}}]}
/// 这里只看：不开舵机会话（servo.open）、不上力、不卸力。字段照 microduck-replica studio/servo.py 写的，真机上还没对过。

/// 新收到的舵机帧（3 秒内的）；没有就是 null
Map<String, dynamic>? servoFrame(Robot r) => freshFrame(r, 'servo');

/// 是不是有人（这台手机，或者电脑版）正在调舵机：主程序停着，总线被接管了。
/// 这时这一页不能再占着舵机页的 route：Studio 靠「还有没有页面在看舵机页」决定要不要自动交还主程序。
bool servoSessionOpen(Robot r) {
  if (r.posture == 'servo_session') return true;
  final f = servoFrame(r);
  if (f == null) return false;
  return f['state'] == 'open' || f['state'] == 'opening' || f['source'] == 'bus';
}

/// 和遥控页、「要处理的事」同一套叫法；帧里的 cn 是另一套，只在不认识时用
String servoName(Map row) =>
    jointCn(row['en']) ?? row['cn']?.toString() ?? '舵机 ${row['id'] ?? ''}';

List<Map> _frameRows(Robot r) {
  final rows = servoFrame(r)?['rows'];
  return rows is List ? rows.whereType<Map>().toList() : const [];
}

/// 关节角（[Robot.joints]）的顺序
const _joints = [
  ('left hip yaw', 'L'),
  ('left hip roll', 'L'),
  ('left hip pitch', 'L'),
  ('left knee', 'L'),
  ('left ankle', 'L'),
  ('neck pitch', 'H'),
  ('head pitch', 'H'),
  ('head yaw', 'H'),
  ('head roll', 'H'),
  ('mouth', 'H'),
  ('right hip yaw', 'R'),
  ('right hip roll', 'R'),
  ('right hip pitch', 'R'),
  ('right knee', 'R'),
  ('right ankle', 'R'),
];

/// 一颗舵机一行。逐颗的读数还没推过来（或者这只不推）时，用关节角度凑，只有名字和角度
List<Map> servoRows(Robot r) {
  final rows = _frameRows(r);
  final j = r.joints;
  if (rows.isNotEmpty || j == null) return rows;
  return [
    for (final (i, (en, group)) in _joints.indexed)
      if (i < j.length) {'en': en, 'group': group, 'deg': j[i] * 180 / math.pi},
  ];
}

/// 几颗有反应、哪几颗没反应；不知道是 null。
/// 平时用它自己报的总数，和遥控页、「要处理的事」说的一样；电脑上在调时主程序停着，只有总线上读到的才算数
({int online, int total, List<String> silent})? servoHealth(Robot r) {
  final session = servoSessionOpen(r);
  final sv = r.servos;
  if (sv != null && !session) return (online: sv.$1, total: sv.$2, silent: r.staleServos);
  final rows = _frameRows(r);
  if (rows.isEmpty || (session && servoFrame(r)?['source'] != 'bus')) return null;
  final silent = [
    for (final row in rows)
      if (row['fresh'] != true) servoName(row),
  ];
  return (online: rows.length - silent.length, total: rows.length, silent: silent);
}

/// 有舵机没反应时说哪几颗；都好、或者不知道是 null
String? silentText(Robot r) {
  final h = servoHealth(r);
  if (h == null || h.online >= h.total && h.silent.isEmpty) return null;
  if (h.online == 0) return '舵机都没反应';
  return h.silent.isEmpty ? '${h.total - h.online} 个舵机没反应' : '${h.silent.join('、')}没反应';
}

/// 舵机自己报的毛病。原话是几个词连着写的（「温度负载」），认不出来的照原样
String? _alarm(Map row) {
  final raw = row['status'];
  if (raw is! String || raw.isEmpty) return null;
  final out = [
    for (final (re, say) in const [('温度|过热', '太热'), ('负载|过载', '过载'), ('电流', '电流太大'), ('电压', '电压不对'), ('编码', '角度读不准')])
      if (RegExp(re).hasMatch(raw)) say,
  ];
  return out.isEmpty ? raw : out.join('、');
}

/// 离上限 10 度以内就算烫。上限只有电脑上在调时才报，平时按出厂的 80
bool _hot(num? temp, Map? row) {
  final limit = numOf(row?['temp_limit']) ?? 0;
  return temp != null && temp >= (limit > 0 ? limit : 80) - 10;
}

/// 最上面两个数：几颗有反应、最热的多少度。不知道的那个不画
class ServoTiles extends StatelessWidget {
  const ServoTiles({super.key});

  static Widget _tile(String big, List<String> small, {Color? color}) => Expanded(
    child: QCard(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 12),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Text(big, style: tH2.copyWith(fontSize: 21, color: color)),
          const SizedBox(height: 2),
          // 名字长、字又大时整个换到下一行，不从中间断开
          Wrap(
            alignment: WrapAlignment.center,
            spacing: 4,
            children: [for (final s in small) Text(s, style: tSmall)],
          ),
        ],
      ),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final h = servoHealth(r);
    num? hot = r.motorMaxTemp;
    String? name = r.motorHottest;
    Map? hotRow;
    for (final row in _frameRows(r)) {
      final t = numOf(row['temp']);
      if (t != null && (hotRow == null || t > numOf(hotRow['temp'])!)) hotRow = row;
    }
    if (hotRow != null) {
      hot = numOf(hotRow['temp']);
      name = servoName(hotRow);
    }
    if (h == null && hot == null) return const SizedBox.shrink();
    final all = h != null && h.online >= h.total;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: IntrinsicHeight(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (h != null)
              _tile('${h.online}/${h.total}', [all ? '都有反应' : '有反应'], color: all ? null : Q.accentInk),
            if (h != null && hot != null) const SizedBox(width: 8),
            if (hot != null)
              _tile('${hot.round()}°C', ['最热', ?name], color: _hot(hot, hotRow) ? Q.accentInk : null),
          ],
        ),
      ),
    );
  }
}

/// 逐颗：左腿 / 右腿 / 头颈三组，一颗一行。有温度就列温度，只有角度时列角度；点一行看这一颗的全部读数
class ServoReadings extends StatefulWidget {
  const ServoReadings({super.key});
  @override
  State<ServoReadings> createState() => _ServoReadingsState();
}

class _ServoReadingsState extends State<ServoReadings> {
  static const _groups = [('L', '左腿'), ('R', '右腿'), ('H', '头颈')];
  String? _group;

  Widget _seg(String key, String label, {required bool on, required bool bad}) => Expanded(
    child: GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: () => setState(() => _group = key),
      child: Container(
        height: 40,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: on ? Q.card : Colors.transparent,
          borderRadius: BorderRadius.circular(20),
        ),
        child: Text(
          bad ? '$label !' : label,
          style: TextStyle(
            fontSize: 14,
            fontWeight: on ? FontWeight.w700 : FontWeight.w500,
            color: bad ? Q.dangerInk : (on ? Q.ink : Q.ink2),
          ),
        ),
      ),
    ),
  );

  Widget _row(Map row, {required bool temps, required bool silent}) {
    final temp = numOf(row['temp']), deg = numOf(row['deg']);
    final value = silent
        ? '没反应'
        : temps
        ? (temp == null ? '' : '${temp.round()}°C')
        : (deg == null ? '没读到' : '${deg.toStringAsFixed(1)}°');
    final hot = temps && _hot(temp, row);
    return QRow(
      title: servoName(row),
      sub: _alarm(row),
      subColor: Q.dangerInk,
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const SizedBox(width: 8),
          Text(
            value,
            style: TextStyle(
              fontSize: 14.5,
              fontWeight: silent || hot ? FontWeight.w700 : FontWeight.w500,
              color: silent ? Q.dangerInk : (hot ? Q.accentInk : Q.ink2),
            ),
          ),
          if (row['id'] != null) const Icon(Icons.chevron_right, color: Q.ink3, size: 20),
        ],
      ),
      onTap: row['id'] == null ? null : () => showServoDetail(context, row),
    );
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final rows = servoRows(r);
    final h = servoHealth(r);
    if (rows.isEmpty) {
      // 都没反应时上面已经说了
      return h?.online == 0 ? const SizedBox.shrink() : _block(const StatusCard('还没读到舵机', color: Q.ink2));
    }
    final silent = h?.silent ?? const [];
    final temps = rows.any((x) => numOf(x['temp']) != null);
    bool quiet(Map x) => silent.contains(servoName(x));
    bool bad(Map x) => quiet(x) || _alarm(x) != null;
    Widget one(Map x) => _row(x, temps: temps, silent: quiet(x));
    if (!rows.every((x) => _groups.any((g) => g.$1 == x['group']))) {
      return _block(QGroup([for (final x in rows) one(x)]));
    }
    // 没点过时停在有毛病的那一组
    final now = _group ??= '${rows.where(bad).firstOrNull?['group'] ?? 'L'}';
    return _block(
      Column(
        children: [
          Container(
            padding: const EdgeInsets.all(4),
            decoration: BoxDecoration(
              color: Q.field,
              borderRadius: BorderRadius.circular(24),
            ),
            child: Row(
              children: [
                for (final (key, label) in _groups)
                  _seg(key, label, on: key == now, bad: rows.any((x) => x['group'] == key && bad(x))),
              ],
            ),
          ),
          const SizedBox(height: 8),
          QGroup([
            for (final x in rows)
              if (x['group'] == now) one(x),
          ]),
        ],
      ),
    );
  }

  static Widget _block(Widget child) => Padding(padding: const EdgeInsets.only(bottom: 10), child: child);
}

/// 一颗舵机的只读详情（底部卡片）。开着的时候跟着新帧更新。
Future<void> showServoDetail(BuildContext context, Map row) =>
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.transparent,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (_) => _ServoDetail(row['id'], servoName(row)),
    );

class _ServoDetail extends StatelessWidget {
  final dynamic id;
  final String name;
  const _ServoDetail(this.id, this.name);

  List<Widget> _rows(Robot r, Map row) {
    final deg = numOf(row['deg']), raw = numOf(row['raw']);
    final temp = numOf(row['temp']), limit = numOf(row['temp_limit']);
    final volt = numOf(row['volt']), avg = numOf(servoFrame(r)?['avg_volts']);
    final load = numOf(row['load']), ma = numOf(row['current_ma']), age = numOf(row['age_ms']);
    final comm = mapOf(row['comm']);
    final asked = numOf(comm?['asked']), missed = numOf(comm?['missed']), streak = numOf(comm?['streak']);
    final alarm = _alarm(row), torque = row['torque'];
    return [
      if (row['fresh'] != true)
        infoRow('读数', age == null ? '读不到' : '${(age / 1000).toStringAsFixed(1)} 秒前的'),
      if (alarm != null) infoRow('报警', alarm),
      if (temp != null)
        infoRow('温度', '${temp.round()}°C${limit == null || limit == 0 ? '' : '（上限 ${limit.round()}°C）'}'),
      if (deg != null)
        infoRow('角度', '${deg.toStringAsFixed(1)}°${raw == null ? '' : '（读数 ${raw.round()}）'}'),
      if (volt != null)
        infoRow('电压', '${volt.toStringAsFixed(1)} V${avg == null ? '' : '（平均 ${avg.toStringAsFixed(1)} V）'}'),
      if (load != null) infoRow('负载', numText(load)),
      if (ma != null) infoRow('电流', '${ma.round()} mA'),
      if (torque != null) infoRow('出力', torque == 1 ? '撑着' : (torque == 0 ? '已卸力' : '$torque')),
      if (missed != null) infoRow('丢包', '${missed.round()} 次${asked == null ? '' : '（共 ${asked.round()} 次）'}'),
      if (streak != null && streak > 0) infoRow('连着丢', '${streak.round()} 次'),
      infoRow('编号', '$id'),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final row = _frameRows(r).where((e) => e['id'] == id).firstOrNull;
    return Container(
      margin: const EdgeInsets.all(12),
      padding: const EdgeInsets.fromLTRB(4, 20, 4, 16),
      decoration: BoxDecoration(
        color: Q.card,
        borderRadius: BorderRadius.circular(26),
      ),
      child: SafeArea(
        top: false,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 6),
              child: Text(name, style: tH2.copyWith(fontSize: 20)),
            ),
            // 横屏矮：读数在里面滑，「关上」一直露着
            Flexible(
              child: Scrollbar(
                thumbVisibility: true,
                child: ListView(
                  primary: true,
                  shrinkWrap: true,
                  padding: EdgeInsets.zero,
                  children: row == null ? [infoRow('读数', '读不到')] : _rows(r, row),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 10, 16, 0),
              child: QButton.soft('关上', onTap: () => Navigator.pop(context)),
            ),
          ],
        ),
      ),
    );
  }
}
