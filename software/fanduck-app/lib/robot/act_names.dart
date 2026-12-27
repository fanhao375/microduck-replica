// 动作的英文代号 → 中文名。认得的才翻，不认得的不猜：返回 null，由界面写「导入的动作」并把代号带在下面。
import 'robot.dart';

/// 代号里没有意思的词：去掉再认（my_wave_v2_policy → wave）
const _noise = {'my', 'the', 'a', 'new', 'custom', 'action', 'skill', 'motion', 'policy', 'onnx', 'model', 'final', 'version', 'microduck', 'duck', 'hd1910', 'flat', 'backlash'};

/// 常见的动作代号。写法统一成小写、下划线
const _common = {
  'sit': '坐下', 'sitstand': '坐下 / 站起', 'sit_stand': '坐下 / 站起', 'stand': '站立', 'stand_up': '站起来', 'standup': '站起来', //
  'walk': '走路', 'walking': '走路', 'run': '跑', 'turn': '转身', 'spin': '转圈', 'balance': '单脚站', 'single_leg': '单脚站', 'one_leg': '单脚站',
  'squat': '深蹲', 'crouch': '深蹲', 'jump': '跳跃', 'hop': '跳跃', 'handstand': '倒立', 'backflip': '后空翻', 'front_flip': '前空翻', 'frontflip': '前空翻', //
  'roll': '翻滚', 'forward_roll': '前滚翻', 'kick': '踢', 'ball_kick_left': '左脚踢球', 'ball_kick_right': '右脚踢球', 'ground_pick': '低头捡东西', 'pick': '捡东西',
  'wave': '挥手', 'wave_hello': '挥手打招呼', 'hello': '打招呼', 'hi': '打招呼', 'greet': '打招呼', 'greeting': '打招呼', 'bow': '鞠躬', 'nod': '点头', 'shake_head': '摇头', 'head_shake': '摇头',
  'dance': '跳舞', 'shuffle': '拖步舞', 'shuffle_dance': '拖步舞', 'moonwalk': '太空步', 'twist': '扭一扭', 'wiggle': '扭一扭', 'tail_wag': '摇尾巴', 'wag_tail': '摇尾巴', 'shake': '抖一抖', 'stretch': '伸懒腰', 'march': '踏步', 'stomp': '跺脚', 'swizzle': '轮滑扭步', 'roller_crouch': '轮滑下蹲', 'roller_stand_up': '轮滑起身', //
};

final _han = RegExp(r'[\u4e00-\u9fff]');

/// 名字里已经有中文
bool hasChinese(String s) => _han.hasMatch(s);

String _norm(String s) => s
    .replaceAllMapped(RegExp(r'([a-z0-9])([A-Z])'), (m) => '${m[1]}_${m[2]}')
    .toLowerCase()
    .replaceAll(RegExp(r'[^a-z0-9]+'), '_')
    .replaceAll(RegExp(r'^_+|_+$'), '');

/// 一个代号的中文名；不认得是 null
String? actChinese(String? code) {
  if (code == null) return null;
  final n = _norm(code);
  String? find(String k) => skillNames[k] ?? stuntSkills[k] ?? emotions.where((e) => e.$1 == k).firstOrNull?.$2 ?? _common[k];
  return find(n) ??
      find(n.split('_').where((w) => !_noise.contains(w) && !RegExp(r'^v?\d+$').hasMatch(w)).join('_'));
}

/// 给人看的名字：自己有中文名的不动，再认技能名，再认名字本身；都不认得是 null
String? actTitle(String? name, String? skill) =>
    name != null && hasChinese(name) ? name : actChinese(skill) ?? actChinese(name);
