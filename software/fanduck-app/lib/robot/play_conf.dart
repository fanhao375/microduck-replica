/// 「玩法」设置的纯计算（不碰界面、不发指令），照 Studio 网页 web/play.js 写的。
/// 键、范围、默认值以 microduck 回的 GET /api/play 为准；这里只有名字、步长和选项。
class PlayField {
  final String key, label;

  /// 数字项的步长；null = 选项
  final double? step;
  final String unit;
  final List<(Object, String)> options;

  /// 主程序要报了这项能力才显示、才发（比如激光颜色）
  final String? needs;
  const PlayField.number(this.key, this.label, double this.step, {this.unit = ''}) : options = const [], needs = null;
  const PlayField.choice(this.key, this.label, this.options, {this.needs}) : step = null, unit = '';
  bool get isNumber => step != null;
}

const playFields = <String, List<PlayField>>{
  'laser': [
    PlayField.choice('color', '激光颜色', [('red', '红'), ('green', '绿'), ('any', '都追')], needs: 'laser_color'),
    PlayField.choice('walk', '看到光点', [(true, '走过去'), (false, '只转头看')]),
    PlayField.number('stop_m', '停在离光点多远', 0.05, unit: '米'),
    PlayField.number('vx_max', '最快走多快', 0.01, unit: '米/秒'),
  ],
  'follow': [
    PlayField.choice('target', '跟谁', [('any', '人和鸭子'), ('person', '只跟人'), ('duck', '只跟鸭子')]),
    PlayField.choice('walk', '看到了', [(true, '走过去'), (false, '只转头看')]),
    PlayField.number('person_stop_m', '离人保持多远', 0.05, unit: '米'),
    PlayField.number('duck_stop_m', '离鸭子保持多远', 0.05, unit: '米'),
    PlayField.number('vx_max', '最快走多快', 0.01, unit: '米/秒'),
  ],
  'autonomous': [PlayField.number('pad_idle_s', '松手多久后接着逛', 5, unit: '秒')],
  'idle': [PlayField.number('after_s', '站多久开始东张西望', 0.5, unit: '秒')],
};

/// 设置里同时管着开关的那一项：存设置、恢复默认都不动它
const playSwitchKey = {'follow': 'enabled', 'idle': 'enabled'};

Map<String, dynamic> _map(dynamic v) => v is Map ? Map<String, dynamic>.from(v) : <String, dynamic>{};

/// GET /api/play 的 data
class PlayView {
  final Map<String, dynamic> raw;
  const PlayView(this.raw);

  Map<String, dynamic> get features => _map(raw['features']);
  bool feature(String k) => features[k] == true;
  String? get configError => raw['config_error'] as String?;

  /// 一段的现状；读不到主程序配置时是空的
  Map<String, dynamic> section(String s) => _map(_map(raw['sections'])[s]);
  Map<String, dynamic> values(String s) => _map(section(s)['values']);
  Map<String, dynamic> defaults(String s) => _map(section(s)['defaults']);
  String? customized(String s) => section(s)['customized'] as String?;
  bool live(String s) => section(s)['live'] == true;

  /// 开关现在开没开；null = 读不到
  bool? sw(String k) {
    if (k == 'greet') return values('audio')['greet'] as bool?;
    final v = _map(raw['switches'])[k];
    return v is bool ? v : null;
  }

  List<PlayField> fields(String s) => [
    for (final f in playFields[s] ?? const <PlayField>[])
      if (f.needs == null || feature(f.needs!)) f,
  ];

  /// 表单初值：只有这台能改的那几项
  Map<String, dynamic> form(String s) => {for (final f in fields(s)) f.key: values(s)[f.key]};

  (double, double)? range(String s, String key) {
    final r = _map(section(s)['ranges'])[key];
    if (r is! List || r.length != 2 || r[0] is! num || r[1] is! num) return null;
    return ((r[0] as num).toDouble(), (r[1] as num).toDouble());
  }

  /// 加 / 减一步：夹在范围里，去掉小数误差
  double bump(String s, PlayField f, num now, int dir) {
    var v = now + f.step! * dir;
    final r = range(s, f.key);
    if (r != null) v = v.clamp(r.$1, r.$2).toDouble();
    return (v * 1000).round() / 1000;
  }

  /// 存设置要发的整段：页面上的几项 + 开关照现在的
  Map<String, dynamic> saveValues(String s, Map<String, dynamic> form) {
    final out = <String, dynamic>{for (final f in fields(s)) if (form[f.key] != null) f.key: form[f.key]};
    final k = playSwitchKey[s];
    if (k != null && values(s)[k] is bool) out[k] = values(s)[k];
    return out;
  }

  /// 「恢复默认」要发的：开关照现在的，别的不写就是默认
  Map<String, dynamic> resetValues(String s) {
    final k = playSwitchKey[s];
    if (k == null || values(s)[k] is! bool || values(s)[k] == defaults(s)[k]) return {};
    return {k: values(s)[k]};
  }

  /// 有没有改过（「恢复默认」亮不亮）
  bool differs(String s) => _map(section(s)['written']).keys.any((k) => k != playSwitchKey[s]);

  /// 东张西望开 / 关：要把已经写过的设置一起带上，不然会被清掉
  Map<String, dynamic> idleSwitch(bool on) => {..._map(section('idle')['written']), 'enabled': on};
}
