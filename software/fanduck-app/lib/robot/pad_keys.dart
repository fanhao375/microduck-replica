import 'dart:convert';

/// 手柄按键设置的纯计算（不碰界面、不发指令），照 Studio 网页 web/pad-keys-logic.js 写的。
/// 最后由 microduck 的 Studio 和手柄服务再各校验一遍，这里先拦住存不了的、给出中文原因。
const padKeysSchema = 'microduck-pad-keys/1';
const padKeys = ['south', 'east', 'west', 'north', 'lb', 'rb', 'du', 'dd', 'dl', 'dr', 'l3', 'r3', 'lt', 'rt'];

/// R3 是语音键，不能放别的功能
const padVoiceKey = 'r3';
final padBindKeys = [for (final k in padKeys) if (k != padVoiceKey) k];
const padModifierKeys = ['lb', 'rb', 'lt', 'rt'];
const padAxes = ['lx', 'ly', 'rx', 'ry'];
const padStickUses = ['walk_x', 'walk_y', 'walk_yaw', 'head_pitch', 'head_yaw', 'none'];

const padKeyNames = {
  'south': 'A', 'east': 'B', 'west': 'X', 'north': 'Y', 'lb': 'LB', 'rb': 'RB', //
  'du': '十字上', 'dd': '十字下', 'dl': '十字左', 'dr': '十字右', 'l3': 'L3', 'r3': 'R3', //
  'lt': 'LT', 'rt': 'RT', 'start': 'Start', 'select': 'Select',
};
const padStickNames = {
  'walk_x': '走路前后', 'walk_y': '横移（左右平移）', 'walk_yaw': '转向', //
  'head_pitch': '头：抬头 / 低头', 'head_yaw': '头：左右转', 'none': '不用',
};
const padAxisNames = {'lx': '左摇杆 左右', 'ly': '左摇杆 上下', 'rx': '右摇杆 左右', 'ry': '右摇杆 上下'};

/// 功能：(编号, 名字, 分组, 怎么按)。press 按一下；hold 按住到时间；level 按着才有用
typedef PadFunction = ({String id, String label, String group, String kind});

const _system = <PadFunction>[
  (id: 'sys:slow', label: '慢走', group: '走路', kind: 'level'),
  (id: 'sys:head_mode', label: '摇杆管头', group: '走路', kind: 'press'),
  (id: 'sys:body_mode', label: '摇杆管身体', group: '走路', kind: 'press'),
  (id: 'sys:mouth_chirp', label: '张嘴叫一声', group: '动作', kind: 'level'),
  (id: 'sys:mouth_wheee', label: '张嘴长叫', group: '动作', kind: 'level'),
  (id: 'do:sit_toggle', label: '坐下 / 站起', group: '系统', kind: 'press'),
  (id: 'sys:reboot', label: '重启舵机', group: '系统', kind: 'press'),
  (id: 'sys:walk_roller', label: '换轮滑（按住 3 秒）', group: '系统', kind: 'hold'),
  (id: 'sys:roller_action', label: '轮滑：蹲 / 转圈（按住 2 秒）', group: '系统', kind: 'hold'),
  (id: 'sys:roller_stand', label: '轮滑起身', group: '系统', kind: 'press'),
];
const _toggles = {
  'laser_track': '追激光', 'autonomous': '自由活动', 'chorale': '合唱', 'follow': '跟随', //
  'chorale_accept': '允许合唱', 'idle': '东张西望', 'greet': '开机打招呼',
};
const _skills = {
  'ground_pick': '低头捡东西', 'roulade': '前滚翻', 'kick_left': '左脚踢', 'kick_right': '右脚踢', //
  'crouch': '深蹲', 'idle_chest': '抖一抖', 'handstand': '倒立', 'hop_stable': '跳跃',
};
const padGroups = ['走路', '动作', '情绪', '开关', '系统'];

class PadKeysError implements Exception {
  final String message;
  PadKeysError(this.message);
  @override
  String toString() => message;
}

String padSpecName(String spec) => spec.split('+').map((p) => padKeyNames[p] ?? p).join(' + ');

/// 一份按键设置。改的都返回新的一份，原来的不动。
class PadKeysConfig {
  final List<String> modifiers;
  final Map<String, String> keys;
  final Map<String, Map<String, dynamic>> sticks;
  const PadKeysConfig(this.modifiers, this.keys, this.sticks);

  static PadKeysConfig? parse(dynamic v) {
    if (v is! Map || v['schema'] != padKeysSchema || v['keys'] is! Map || v['sticks'] is! Map) return null;
    final sticks = v['sticks'] as Map;
    if (padAxes.any((a) => sticks[a] is! Map)) return null;
    return PadKeysConfig(
      [for (final m in v['modifiers'] is List ? v['modifiers'] as List : const []) '$m'],
      {for (final e in (v['keys'] as Map).entries) '${e.key}': '${e.value}'},
      {for (final a in padAxes) a: Map<String, dynamic>.from(sticks[a] as Map)},
    );
  }

  Map<String, dynamic> toJson() => {'schema': padKeysSchema, 'modifiers': modifiers, 'keys': keys, 'sticks': sticks};

  PadKeysConfig copy({List<String>? modifiers, Map<String, String>? keys}) => PadKeysConfig(
    List.of(modifiers ?? this.modifiers),
    Map.of(keys ?? this.keys),
    {for (final e in sticks.entries) e.key: Map.of(e.value)},
  );

  bool same(PadKeysConfig o) => jsonEncode(toJson()) == jsonEncode(o.toJson());

  /// 功能放在哪些键上（新手柄服务允许放几个）
  List<String> specsOf(String f) => [for (final e in keys.entries) if (e.value == f) e.key];

  List<String> combosOf(String m) => [for (final s in keys.keys) if (s.startsWith('$m+')) s];
  List<String> get modifiersInUse => [for (final m in modifiers) if (combosOf(m).isNotEmpty) m];

  /// 把 [f] 放到 [spec] 上（null = 不用）：这个功能原来的键空出来，那个键原来的功能改成不用。
  PadKeysConfig assign(String f, String? spec) {
    final next = copy();
    next.keys.removeWhere((_, v) => v == f);
    if (spec != null) next.keys[spec] = f;
    return next;
  }

  PadKeysConfig setStick(String axis, String key, Object value) {
    final next = copy();
    next.sticks[axis]![key] = value;
    return next;
  }

  /// 拿掉 R3 上的；手柄服务不认一个功能放几个键时，重复的只留一个（优先留不是出厂位置的，那是主人自己放的）。
  (PadKeysConfig, List<String>) normalize(PadKeysConfig factory, bool multiKey, Map<String, String> names) {
    final next = copy();
    final notes = <String>[];
    for (final s in keys.keys) {
      if (s.split('+').contains(padVoiceKey)) {
        notes.add('R3 只管听你说话，「${padFunctionLabel(keys[s]!, names)}」拿掉了');
        next.keys.remove(s);
      }
    }
    if (!multiKey) {
      int order(String s) => padKeys.indexOf(s.split('+').last) + (s.contains('+') ? 100 : 0);
      for (final f in next.keys.values.toSet()) {
        final specs = next.specsOf(f);
        if (specs.length < 2) continue;
        specs.sort((a, b) {
          final fa = factory.keys[a] == f ? 1 : 0, fb = factory.keys[b] == f ? 1 : 0;
          return fa != fb ? fa - fb : order(a) - order(b);
        });
        for (final s in specs.skip(1)) {
          next.keys.remove(s);
        }
        notes.add('「${padFunctionLabel(f, names)}」现在有 ${specs.length} 个键，只留 ${padSpecName(specs.first)}');
      }
    }
    return (next, notes);
  }

  /// 存之前的检查：不对抛 [PadKeysError]（给人看的原因）
  void validate(Map<String, String> names, {required bool multiKey}) {
    for (final m in modifiers) {
      if (!padModifierKeys.contains(m)) throw PadKeysError('只有 LB / RB / LT / RT 能当组合键');
    }
    final seen = <String, String>{};
    for (final e in keys.entries) {
      final parts = e.key.split('+');
      final label = padFunctionLabel(e.value, names), kind = padFunctionKind(e.value);
      if (parts.any((p) => !padBindKeys.contains(p)) || parts.length > 2) {
        throw PadKeysError('${padSpecName(e.key)} 不能设置');
      }
      if (parts.length == 2) {
        if (!modifiers.contains(parts[0])) throw PadKeysError('先在「组合键」里选中 ${padKeyNames[parts[0]]}');
        if (parts[0] == parts[1]) throw PadKeysError('组合键要用两个不同的键');
        if (kind != 'press') throw PadKeysError('组合键放不了「$label」，它要一直按住');
      }
      if (seen.containsKey(e.value) && !multiKey) {
        throw PadKeysError('「$label」放了两个键：${padSpecName(seen[e.value]!)} 和 ${padSpecName(e.key)}，留一个');
      }
      seen[e.value] = e.key;
    }
    for (final m in modifiersInUse) {
      final own = keys[m];
      if (own != null && padFunctionKind(own) != 'press') {
        throw PadKeysError('${padKeyNames[m]} 有组合键在用，放不了「${padFunctionLabel(own, names)}」，它要一直按住');
      }
    }
    final uses = <String>{};
    for (final a in padAxes) {
      final s = sticks[a]!, use = '${s['use']}';
      if (!padStickUses.contains(use)) throw PadKeysError('${padAxisNames[a]} 的用途不对');
      if (use != 'none' && !uses.add(use)) throw PadKeysError('「${padStickNames[use]}」选了两次，改掉一个');
    }
    if (!uses.contains('walk_x')) throw PadKeysError('要有一个摇杆管「走路前后」，不然它走不了');
  }
}

String padFunctionLabel(String f, [Map<String, String> names = const {}]) {
  if (f == 'do:sit_toggle') return '坐下 / 站起';
  if (f.startsWith('do:')) return names[f.substring(3)] ?? _skills[f.substring(3)] ?? f.substring(3);
  if (f.startsWith('toggle:')) return _toggles[f.substring(7)] ?? f;
  return _system.where((s) => s.id == f).firstOrNull?.label ?? f;
}

String padFunctionKind(String f) => _system.where((s) => s.id == f).firstOrNull?.kind ?? 'press';

/// 能放到键上的全部功能。[names] 是 microduck 上的动作（技能名 → 显示名），[emotions] 是 13 个情绪的技能名。
List<PadFunction> padFunctions(PadKeysConfig cfg, Map<String, String> names, Set<String> emotions) {
  final out = <PadFunction>[];
  void add(PadFunction f) {
    if (!out.any((x) => x.id == f.id)) out.add(f);
  }

  for (final f in _system) {
    if (f.group == '走路') add(f);
  }
  final skills = {
    ..._skills.keys,
    ...names.keys.where((s) => s != 'stand_test'), // 苏醒：这个 App 去掉了，装了也不列
    for (final f in cfg.keys.values) if (f.startsWith('do:')) f.substring(3),
  }..remove('sit_toggle');
  for (final s in skills.where((s) => !emotions.contains(s))) {
    add((id: 'do:$s', label: padFunctionLabel('do:$s', names), group: '动作', kind: 'press'));
  }
  for (final f in _system) {
    if (f.group == '动作') add(f);
  }
  for (final s in emotions) {
    add((id: 'do:$s', label: padFunctionLabel('do:$s', names), group: '情绪', kind: 'press'));
  }
  for (final e in _toggles.entries) {
    add((id: 'toggle:${e.key}', label: e.value, group: '开关', kind: 'press'));
  }
  for (final f in _system) {
    if (f.group == '系统') add(f);
  }
  return out;
}

/// 实体手柄现在按着的键（手柄快照的 live）；扳机按过一半算按下
Set<String> padPressed(Map<String, dynamic>? live) {
  final b = live?['buttons'], a = live?['axes'];
  bool on(String k) => b is Map && b[k] == true;
  return {
    for (final k in [...padKeys, 'start', 'select'])
      if (on(k) || ((k == 'lt' || k == 'rt') && a is Map && a[k] is num && (a[k] as num) >= 0.5)) k,
  };
}

/// 「按一下手柄上的键」：一帧一帧喂按着的键，定下来就返回键或组合键。
/// 开始时已经按着的不算，要先松开；组合键单独按下又松开才算它自己。
class PadCapture {
  Set<String>? _prev;
  String? _solo;

  String? feed(Set<String> pressed, List<String> modifiers) {
    final prev = _prev;
    _prev = Set.of(pressed);
    if (prev == null) return null;
    for (final k in pressed.difference(prev)) {
      final held = prev.where((m) => modifiers.contains(m) && m != k).firstOrNull;
      if (held != null) {
        _solo = null;
        return '$held+$k';
      }
      if (!modifiers.contains(k)) return k;
      _solo = k;
    }
    if (_solo != null && prev.contains(_solo) && !pressed.contains(_solo)) {
      final k = _solo;
      _solo = null;
      return k;
    }
    return null;
  }
}

/// 按键测试：现在按着的键会做什么，一行一句
List<String> padWouldDo(PadKeysConfig cfg, Set<String> pressed, Map<String, String> names) {
  final out = <String>[];
  for (final k in pressed) {
    if (k == 'start') {
      out.add('Start：开始 / 停止走路');
      continue;
    }
    if (k == 'select') {
      out.add('Select：卸力，按住 2 秒会坐下关机');
      continue;
    }
    if (k == padVoiceKey) {
      out.add('R3：开 / 关听你说话');
      continue;
    }
    final m = pressed.where((x) => x != k && cfg.keys.containsKey('$x+$k')).firstOrNull;
    if (m != null) {
      out.add('${padSpecName('$m+$k')}：${padFunctionLabel(cfg.keys['$m+$k']!, names)}');
      continue;
    }
    if (pressed.any((x) => cfg.keys.containsKey('$k+$x'))) continue;
    final f = cfg.keys[k];
    final what = f == null ? null : padFunctionLabel(f, names);
    out.add(
      '${padKeyNames[k]}：${cfg.modifiersInUse.contains(k) ? (what == null ? '按住再按别的键' : '松开时做「$what」') : what ?? '不用'}',
    );
  }
  return out;
}
