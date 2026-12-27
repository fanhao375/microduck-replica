// 语音页（voice_page.dart）和「AI 设置」页（me_ai.dart）共用的东西：
// 口令匹配、没接 AI 时的几句回话、存在手机上的三个开关、对话记录、它自己麦克风的开关（pad.op audio）、
// /api/ai 的几个操作，以及分段选择和对话气泡。
import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../robot/calib_save.dart';
import '../robot/calib_zero.dart';
import '../robot/errors.dart';
import '../robot/robot.dart';
import 'home_power.dart' show okToRelax;
import 'home_states.dart' show homeDown, okToStand;
import 'theme.dart';
import 'widgets.dart';

/// 这只 Robot 上的语音 / AI 服务（一只一份）。
VoiceBrain brainOf(Robot r) => r.ext<VoiceBrain>(VoiceBrain.new);

// ============================================================================
// 口令：一句话 → 一个动作。规则照 Studio 手机页（web/m/actions.js）：整句对上才算，
// 所以「不要坐下」不会被当成「坐下」；明确的「别走」「不要走」只表示停。

/// 一句话认出来的口令。
class VoiceCmd {
  final String id;
  final String label;

  /// 幅度大的动作（翻滚、踢腿）：「危险动作先问一句」开着时先问
  final bool risky;

  /// 不为空 = 这句认得，但这里做不了，原因就是这句话；不发指令
  final String? cant;

  /// 这句话里顺带说了、但做不了的那一半（「站起来走两步」里的走两步）
  final String? extra;
  const VoiceCmd(this.id, this.label, {this.risky = false, this.cant, this.extra});
}

/// 口令的结果。
class CmdOutcome {
  /// 指令发出去了，它也没拒
  final bool ok;

  /// 为什么没做，或者还有哪一半做不了；空的 = 不用说（都做了，或者自己点了取消）
  final String text;

  /// 发了但没做成。「已经坐着了」这种不用发的不算
  final bool failed;
  const CmdOutcome(this.ok, this.text, {this.failed = false});
}

const _walkWhy = '走路要去「遥控」页推摇杆';
const _risky = {'roulade', 'kick_left', 'kick_right'};

final _rules = <(String, String, RegExp)>[
  ('relax', '卸力', RegExp(r'^(?:卸力|放松|松开)$')),
  ('stop', '停下', RegExp(r'^(?:停(?:下(?:来)?|住|步)?|别走|不要走|别动|站住|站好|不走了)$')),
  ('stand', '站起来', RegExp(r'^(?:站起(?:来)?|起立|起来|起身|站)$')),
  ('sit', '坐下', RegExp(r'^(?:坐下(?:来)?|坐一坐|坐|坐着)$')),
  ('roulade', '前滚翻', RegExp(r'^(?:前?滚翻|翻(?:个)?跟头|翻滚|打(?:个)?滚)$')),
  ('ground_pick', '低头捡东西', RegExp(r'^(?:低头(?:捡东西)?|捡(?:个|一下)?东西)$')),
  ('crouch', '深蹲', RegExp(r'^(?:深蹲|蹲(?:一)?下|蹲一蹲)$')),
  ('idle_chest', '抖一抖', RegExp(r'^(?:抖一抖|抖一下|抖抖)$')),
  ('kick_left', '左脚踢', RegExp(r'^(?:左脚踢|踢左脚|左脚)$')),
  ('kick_right', '右脚踢', RegExp(r'^(?:右脚踢|踢右脚|右脚|踢一脚|踢)$')),
  ('nod', '点头', RegExp(r'^(?:点头|点点头|点一下头|点个头)$')),
  ('shake', '摇头', RegExp(r'^(?:摇头|摇摇头|摇一下头|摇个头)$')),
  ('tilt', '歪头', RegExp(r'^(?:歪头|歪歪头|歪一下头|歪个头|歪脑袋|偏头)$')),
  ('mouth', '张嘴', RegExp(r'^(?:张嘴|开口)$')),
  ('chirp', '叫一声', RegExp(r'^(?:叫一声|叫一下|叫两声|嘎(?:一声|一下)?|叫唤)$')),
  ('greet', '打招呼', RegExp(r'^(?:打(?:个)?招呼|问好)$')),
];
final _hello = RegExp(r'^(?:你好|嗨)$');
final _standWalk = RegExp(r'^站起来?(?:然后|之后|再|并且?)?走(?:一|两|几)?(?:小)?步$');
final _walk = RegExp(r'^(?:走|前进|往前(?:走)?|开步|走一小步|走一步|走两步|走几步|迈一步|走一下)$');
final _punct = RegExp(r'[\s，。！、,.!？?～~…：:；;「」“”"]');
// 开头叫它名字的（识别结果里可能还带着 Studio 的老叫法）先剥掉
final _address = RegExp(r'^(?:microduck|萌萌|鸭鸭鸭|鸭鸭|呀呀|丫丫|小鸭鸭|小鸭子|鸭子)', caseSensitive: false);
final _lead = RegExp(r'^(?:请|麻烦)?(?:你)?(?:给我|帮我)?(?:快点?|赶快|再)?(?:来(?:一?个)?)?');
final _tail = RegExp(r'(?:吧|呀|啊|哦|嘛|好吗|好不好|可以吗)$');

VoiceCmd? _match(String p, bool chat) {
  if (_standWalk.hasMatch(p)) return const VoiceCmd('stand', '站起来', extra: _walkWhy);
  if (_walk.hasMatch(p)) return const VoiceCmd('walk', '走', cant: _walkWhy);
  for (final (id, label, re) in _rules) {
    if (re.hasMatch(p)) return VoiceCmd(id, label, risky: _risky.contains(id));
  }
  // 「你好」在「对它说」里是打招呼的口令；在文字对话里是聊天，不拦
  if (!chat && _hello.hasMatch(p)) return const VoiceCmd('greet', '打招呼');
  return null;
}

/// 认一句话是不是口令；不是返回 null。chat：文字对话里用（「你好」不算口令）。
VoiceCmd? parseCommand(String text, {bool chat = false}) {
  final raw = text.replaceAll(_punct, '');
  if (raw.isEmpty) return null;
  final body = raw.replaceFirst(_address, '');
  final plain = body.replaceFirst(_lead, '');
  final tries = <String>{
    raw,
    body,
    plain,
    plain.replaceFirst(_tail, ''),
    body.replaceFirst(_tail, ''),
  }..remove('');
  for (final p in tries) {
    final c = _match(p, chat);
    if (c != null) return c;
  }
  return null;
}

/// 它自己的麦克风认得的十句（Studio 说明里的那十句）。打字和用手机说还认 [_rules] 里别的几句。
const heardCommands = ['坐下', '站起来', '停', '点头', '摇头', '歪头', '前滚翻', '低头捡东西', '叫一声', '打招呼'];

/// 它自己听到的指令名（pad 快照 audio.last.command）→ 中文
const _robotCmdCn = {
  'sit': '坐下',
  'stand': '站起来',
  'walk': '走一小步',
  'stop': '停下',
  'roulade': '前滚翻',
  'ground_pick': '低头捡东西',
  'chirp': '叫一声',
  'greet': '打招呼',
  'nod': '点头',
  'shake': '摇头',
  'tilt': '歪头',
};
String robotCmdName(String id) => _robotCmdCn[id] ?? id;

/// 它自己听到、没做成的原因 → 一句「该怎么做」。原话来自 duck-echo 的 voice_commands.py，
/// 多半是英文；「不能进入保持…」是主程序的原话
String robotCmdWhy(String id, Object? reason) {
  if (id == 'walk') return _walkWhy;
  final raw = reason?.toString() ?? '';
  final down = raw.contains('must be upright'), sitting = raw.contains('is sitting');
  if (id == 'stop' && (down || sitting)) return '它没在走';
  // 坐着时卸了力，说「站起来」它也起不来；遥控页那个键会说该怎么摆
  if (id == 'stand' && down) return '没站起来。去「遥控」页点「站立锁定」。';
  if (sitting) return '它坐着，先说「站起来」';
  if (down) return '它还没站好。托稳它，再说「站起来」。';
  if (raw.contains('舵机反馈')) return '有舵机没反应，去「标定」页看看';
  if (raw.contains('不能进入保持')) return '它没站稳。扶正它，再说一次。';
  if (raw.contains('sitting with policy off')) return refusalText('坐着、但策略没在跑');
  if (raw.contains('walking policy')) return '去「遥控」页点「开始走路」';
  if (raw.contains('not installed')) return '它还没装坐下、站起的模型';
  if (raw.contains('update in progress')) return refusalText('正在更新');
  if (raw.contains('mapping in progress')) return '正在改手柄按键，改好再说';
  if (raw.contains('motion control mode')) return refusalText('标定');
  return raw.isEmpty || raw == 'cancelled' ? '没做成，再说一次' : refusalText(raw);
}

// ============================================================================
// 没接 AI 时按关键词回一句。只说真的：不说看见了什么、不说做了没做的动作。

String offlineReply(String text, {required String name, required bool ctrl}) {
  bool has(String re) => RegExp(re, caseSensitive: false).hasMatch(text);
  if (has(r'你好|嗨|哈喽|hello|\bhi\b')) return '你好呀！见到你真开心～';
  if (has(r'站|走|坐|stand|walk|step|sit')) {
    return ctrl
        ? '说短一点我才懂，比如「站起来」「坐下」。走路要去「遥控」页。'
        : '我现在只聊天，不会动。想让我动，去旁边的「对它说」。';
  }
  if (has(r'跳|舞|danc')) return '跳舞我还不会${ctrl ? '。说「抖一抖」试试！' : ''}';
  if (has(r'看见|看到|看|see')) return '我还看不懂眼前的东西。画面在「遥控」页能看到。';
  if (has(r'名字|叫什么|你是谁|name|who are')) return '我叫 $name！';
  return '这句我听不懂，换个简单点的说法？';
}

// ============================================================================

/// 对话里的一条。
class ChatMsg {
  final bool user;
  final String text;

  /// 它的这一条是哪来的：ai（AI 回的）/ cmd（口令）/ offline（没接 AI 时的几句）/ err（没发成、没做成）
  final String src;

  /// 气泡下面的小字：没念出来、动作没做这类
  final String? note;

  /// 气泡里的键：要去 AI 设置里改了才行的
  final String? button;
  const ChatMsg(this.user, this.text, {this.src = '', this.note, this.button});
}

/// 一个 AI 还没填完整：还缺哪几项，叫法和 AI 设置页上的一样
String missingText(dynamic missing) {
  const cn = {'name': '名字', 'base_url': '网址', 'model': '模型名', 'api_key': 'Key'};
  if (missing is! List || missing.isEmpty) return '没填完整';
  final t = missing.map((e) => cn[e] ?? e.toString()).join('、');
  return '还缺${t.startsWith('Key') ? ' ' : ''}$t';
}

/// AI 没成的原因 → 一句「该怎么做」。从上往下找，先对上的算数。
/// 原话来自 Studio 的 ai_client.py、ai_connections.py，写的是 Base URL、提供商这些。
final _aiWhy = <(RegExp, String)>[
  (RegExp('Key 无效'), 'Key 不对，或者还没开通'),
  (RegExp('Key 不能含'), 'Key 里不能有空格和中文'),
  (RegExp('检查模型权限'), '这个 Key 用不了这个模型'),
  (RegExp('余额不足'), '账号没钱了，或者问得太快'),
  (RegExp('路径不存在'), '网址或者模型名不对'),
  (RegExp('须为 HTTPS'), '网址要以 https:// 开头'),
  (RegExp('重定向|Base URL 格式'), '网址不对'),
  (RegExp('无法解析|无法连接|证书'), '它连不上这个 AI。看看网址对不对，它能不能上网。'),
  (RegExp('超时|未返回有效|提供商请求失败'), 'AI 没回应，等一会儿再试'),
  (RegExp('耗尽回复额度'), 'AI 想太久，没说出来。再试一次，或者换个模型。'),
  (RegExp('回复过大|文字过长'), 'AI 回得太长了，换个问法'),
  (RegExp('请求正在进行'), '上一句还没回完，等一下'),
  (RegExp('本轮'), '刚才被打断了，再说一次'),
  (RegExp('请清空后|消息格式|请求过大'), '聊得太长了，先点最上面的「清空聊天」'),
  (RegExp('连接已更改|连接不存在'), 'AI 设置刚改过，再试一次'),
  (RegExp('最多保存'), '最多存 10 个，先删掉一个'),
  (RegExp('请先补齐|请先保存完整'), '还没填完整，补上再试'),
  (RegExp('网页密码'), '先设好登录密码，才能用 AI'),
  (RegExp('更新进行中|会话进行中'), '它正在更新或标定，等它做完'),
  (RegExp('配置无法读取'), '它存的 AI 设置坏了，读不出来'),
  (RegExp('未能保存|尚未配置'), '没存上，再试一次'),
  (RegExp('不正确|不支持|不是有效|仅适用|未完成'), '没做成，再试一次'),
];

/// AI 没成的原因，换成给人看的一句；原话记进指令记录。认不出来的照原话说。
String aiWhy(Object e) {
  final raw = describe(e);
  for (final (re, say) in _aiWhy) {
    if (!re.hasMatch(raw)) continue;
    onRawError?.call(raw);
    return say;
  }
  return raw;
}

/// 语音页和 AI 设置页背后的状态。
class VoiceBrain extends ChangeNotifier {
  final Robot robot;
  bool _dead = false;

  VoiceBrain(this.robot) : _duck = robot.duckNo {
    robot.addListener(_look);
    _loadPrefs();
  }

  void _changed() {
    if (!_dead) notifyListeners();
  }

  /// 换了一只：上一只听到的、没改成的、还在等的都不算了（聊天各存各的，见 [chat]）
  int _duck;
  void _look() {
    if (_duck == robot.duckNo) return;
    _duck = robot.duckNo;
    heard = did = '';
    heardAt = null;
    heardOk = audioErr = _audioReply = aiLoadErr = null;
    cmdBusy = audioBusy = aiLoading = false;
    _changed();
  }

  @override
  void dispose() {
    _dead = true;
    robot.removeListener(_look);
    super.dispose();
  }

  // ---------- 存在手机上的三个开关（在 AI 设置页）
  bool chatOn = true, ctrlOn = true, askOn = true;

  Future<void> _loadPrefs() async {
    try {
      final p = await SharedPreferences.getInstance();
      chatOn = p.getBool('ai.chat') ?? true;
      ctrlOn = p.getBool('ai.ctrl') ?? true;
      askOn = p.getBool('ai.ask') ?? true;
      _changed();
    } catch (_) {}
  }

  /// key：ai.chat / ai.ctrl / ai.ask
  Future<void> setPref(String key, bool v) async {
    switch (key) {
      case 'ai.chat':
        chatOn = v;
      case 'ai.ctrl':
        ctrlOn = v;
      case 'ai.ask':
        askOn = v;
      default:
        return;
    }
    _changed();
    try {
      final p = await SharedPreferences.getInstance();
      await p.setBool(key, v);
    } catch (_) {}
  }

  // ---------- 口令
  /// 「对它说」里最近的一句，和没做成的原因
  String heard = '', did = '';
  DateTime? heardAt;

  /// 那一句做了没有：null = 不是口令，或者还在发
  bool? heardOk;
  bool cmdBusy = false;

  /// 做一个口令。会动的只在这里发；幅度大的先问一句（开关开着时）。
  Future<CmdOutcome> runCommand(BuildContext context, VoiceCmd c) async {
    if (c.cant != null) return CmdOutcome(false, c.cant!);
    final r = robot;
    final p = r.posture;
    // 坐下 / 站起在它那边是同一个「切换」，已经是那个姿势就不发，免得反着来
    switch (c.id) {
      case 'sit':
        if (p == 'sitting' || (p == null && r.seated == true)) return const CmdOutcome(false, '它已经坐着了');
        if (p == 'limp' || p == null && r.homed == false) return const CmdOutcome(false, '它已卸力，先说「站起来」');
      case 'stand':
        if (p == 'holding' || p == 'policy' || p == 'walking') return const CmdOutcome(false, '它已经站着了');
      case 'stop':
        if (r.isDown) return const CmdOutcome(false, '它没在走');
    }
    final no = r.duckNo;
    if (!await _askFirst(context, c) || no != r.duckNo) return const CmdOutcome(false, '');
    // 没做成的原因由 Robot.run 提示出来，这里接住，写进结果里（#quiet：不再弹一遍）
    String? bad;
    final sub = r.toasts.listen((t) {
      if (t.quiet) bad = t.text;
    });
    bool ok;
    var soft = false; // 以为它在走，发之前一问其实是软的：说「停」不能让它站起来
    try {
      ok = await runZoned(
        () => c.id != 'stop'
            ? _exec(c.id)
            : r.still(
                ask: () async {
                  soft = true;
                  return false;
                },
              ),
        zoneValues: const {#quiet: true},
      );
      await Future<void>.delayed(Duration.zero);
    } finally {
      await sub.cancel();
    }
    if (soft) return const CmdOutcome(false, '它没在走');
    if (!ok) return CmdOutcome(false, bad ?? '没做成，等它做完上一个再试', failed: true);
    return CmdOutcome(true, c.extra ?? '');
  }

  /// 做之前要不要先问一句，问了点「取消」是 false。发给它自己的 AI 之前也用这一套。
  /// 躺着站起来、卸力和遥控页一样每次都问；翻滚、踢腿看「危险动作先问一句」开没开。
  Future<bool> _askFirst(BuildContext context, VoiceCmd c) async {
    if (c.id == 'stand') return okToStand(context);
    if (c.id == 'relax') return okToRelax(context);
    if (!c.risky || !askOn) return true;
    return confirmSheet(
      context,
      title: '让 ${robot.duckName} ${c.label}？',
      body: '动作大，先看看周围是空的、地是平的',
      ok: c.label,
    );
  }

  /// 「AI 自己决定动作」可能刚在电脑版里改过（Studio 不推这个状态）：发给 AI 之前重读一次。
  /// 读不到就用手上的旧值。
  Future<void> refreshAiTools() async {
    if (!aiUsable) return;
    try {
      await robot.aiLoad().timeout(const Duration(seconds: 3));
    } catch (_) {}
  }

  Future<bool> _exec(String id) {
    final r = robot;
    switch (id) {
      case 'relax':
        return r.relax();
      case 'stand':
        return r.standUp();
      case 'sit':
        return r.sit();
      case 'nod':
      case 'shake':
      case 'tilt':
      case 'mouth':
        return r.headGesture(id);
      case 'chirp':
        return r.sound('chirp', '叫一声');
      case 'greet':
        return r.sound('greet', '打招呼');
      default:
        return r.skill(id);
    }
  }

  /// 「对它说」：打的字、点的口令、手机录音认出来的字，都走这里。
  Future<void> hear(BuildContext context, String text) async {
    final t = text.trim();
    if (t.isEmpty || cmdBusy) return;
    final c = parseCommand(t);
    heard = t;
    heardAt = DateTime.now();
    heardOk = null;
    if (c == null) {
      did = '这句它听不懂，试试下面这些';
      _changed();
      return;
    }
    final no = robot.duckNo;
    cmdBusy = true;
    did = '';
    _changed();
    CmdOutcome? o;
    try {
      o = await runCommand(context, c);
    } finally {
      // 等的时候换了一只：结果是原来那只的，不写到新的这只头上
      if (no == robot.duckNo) {
        did = o?.text ?? '';
        heardOk = o?.ok;
        cmdBusy = false;
        heardAt = DateTime.now();
        _changed();
      }
    }
  }

  /// 手机录音没认出来 / 出错时，直接写一句结果
  void heardNote(String heardText, String result) {
    heard = heardText;
    did = result;
    heardOk = null;
    heardAt = DateTime.now();
    _changed();
  }

  // ---------- 它自己的麦克风（Studio pad.op audio）
  bool audioBusy = false;

  /// 刚才没改成的那个开关（listening / music / echo / denoise）、想改成什么、为什么没成
  (String, Object, String)? audioErr;
  Map<String, dynamic>? _audioReply;
  DateTime? _audioReplyAt;
  static final _padAreaWhy = RegExp(r'回到手柄|不在手柄|已经断开');

  /// 语音状态：pad 快照里的 audio；刚点完开关、新快照还没到时先用回执里的。
  /// null = Studio 没连上，或者这台的快照里没有 audio。
  Map<String, dynamic>? get audio {
    final r = robot;
    if (!r.studioReady) return null;
    final rep = _audioReply, at = _audioReplyAt;
    if (rep != null && at != null) {
      // 回执前后脚到的那一帧可能还是旧状态，再等下一帧
      final frameAt = r.lastFrameAt['pad'];
      final fresh = frameAt != null && frameAt.isAfter(at.add(const Duration(milliseconds: 400)));
      if (!fresh && DateTime.now().difference(at) < const Duration(seconds: 3)) {
        return rep;
      }
    }
    final a = r.padSnapshot?['audio'];
    return a is Map ? Map<String, dynamic>.from(a) : null;
  }

  /// 改一个语音开关。一次只发一个键：2026.11.4 的 Studio 只认 listening 和 music，
  /// echo / denoise 要快照里有这两个键（新版）才发，由界面把关。
  Future<void> setAudio(String key, Object value) async {
    if (audioBusy) return;
    final no = robot.duckNo;
    audioBusy = true;
    audioErr = null;
    _changed();
    final args = <String, dynamic>{'op': 'audio', key: value};
    try {
      dynamic res;
      try {
        res = await robot.studioPad(args, timeout: const Duration(seconds: 12), log: true);
      } on QError catch (e) {
        // Studio 把这条连接记成「离开了手柄区」时会拒。照它手机页的做法：先报一次到
        // （drive open 只解开这个标记，不拿方向盘、不碰舵机），再发一次
        if (e.code != 'refused' || !_padAreaWhy.hasMatch(e.detail ?? '')) rethrow;
        await robot.studioPad({'op': 'drive', 'open': true}, timeout: const Duration(seconds: 8), log: true);
        if (no != robot.duckNo) return; // 等的时候换了一只，不能去拨新的这只的开关
        res = await robot.studioPad(args, timeout: const Duration(seconds: 12), log: true);
      }
      final a = res is Map ? res['audio'] : null;
      if (a is Map && no == robot.duckNo) {
        _audioReply = {...Map<String, dynamic>.from(a), 'available': true};
        _audioReplyAt = DateTime.now();
      }
    } catch (e) {
      if (no == robot.duckNo) audioErr = (key, value, describe(e));
    } finally {
      if (no == robot.duckNo) audioBusy = false;
      _changed();
    }
  }

  // ---------- AI（Studio /api/ai）
  bool aiLoading = false;
  String? aiLoadErr;
  String? _aiConn;
  DateTime? _aiTriedAt;

  /// 进页面时调：Studio 连上后把 AI 设置读一遍（每条连接读一次，没读成隔 15 秒再试）。
  void ensureAi({bool force = false}) {
    final r = robot;
    if (!r.studioReady || aiLoading) return;
    final same = _aiConn == r.studio.connId;
    if (!force) {
      if (same && r.aiView != null) return;
      final tried = _aiTriedAt;
      if (same && tried != null && DateTime.now().difference(tried) < const Duration(seconds: 15)) return;
    }
    aiLoading = true;
    _aiConn = r.studio.connId;
    _aiTriedAt = DateTime.now();
    final no = r.duckNo;
    String? err;
    r.aiLoad().then((_) {}).catchError((Object e) {
      err = aiWhy(e);
    }).whenComplete(() {
      if (no != r.duckNo) return;
      aiLoadErr = err;
      aiLoading = false;
      _changed();
    });
  }

  List<Map<String, dynamic>> get connections {
    final l = robot.aiView?['connections'];
    if (l is! List) return const [];
    return [for (final c in l) if (c is Map) Map<String, dynamic>.from(c)];
  }

  Map<String, dynamic>? connection(String? id) {
    if (id == null) return null;
    for (final c in connections) {
      if (c['id'] == id) return c;
    }
    return null;
  }

  /// 现在文字对话用不用 AI：开关开着、Studio 连着、选用的那个填完整了
  bool get aiUsable => chatOn && robot.studioReady && robot.aiCurrent?['ready'] == true;

  /// 它那边的「AI 自己决定动作」开没开（新版 Studio 的回包里才有 tools）：null = 软件旧，没有
  bool? get aiToolsOn {
    final t = robot.aiView?['tools'];
    return t is Map ? t['enabled'] == true : null;
  }

  /// 它会不会把 AI 的回复念出来（新版 Studio 的回包里才有 tts，在电脑版里开关）：null = 软件旧，不会念
  bool? get aiSpeaks {
    final t = robot.aiView?['tts'];
    return t is Map ? t['enabled'] == true : null;
  }

  /// 发一条会改设置 / 会花钱的 AI 操作（记进指令记录，Key 会被遮住）。
  /// 只带 Studio 认的键：2026.11.4 多带一个键就拒。
  Future<Map<String, dynamic>> _aiPost(Map<String, dynamic> body, {Duration timeout = const Duration(seconds: 20)}) async {
    final res = await robot.studioApi('/api/ai', json: body, timeout: timeout, log: true);
    final m = res is Map ? Map<String, dynamic>.from(res) : <String, dynamic>{};
    if (m['connections'] is List) {
      robot.aiView = Map<String, dynamic>.from(m)..remove('saved_id');
      _changed();
    }
    return m;
  }

  /// 存一个 AI（不自动选用）。返回它的 id。
  Future<String?> aiSave(Map<String, dynamic> connection) async {
    final m = await _aiPost({'op': 'save', 'connection': connection});
    return m['saved_id']?.toString();
  }

  Future<void> aiSelect(String? id) => _aiPost({'op': 'select', 'id': id});

  Future<void> aiDelete(String id) => _aiPost({'op': 'delete', 'id': id});

  /// 测一下通不通：Studio 会真的问一次模型（「请只回复：连接成功」），会产生一点费用。
  Future<String> aiTest(String id, dynamic revision) async {
    try {
      final m = await _aiPost(
        {'op': 'test', 'id': id, 'revision': revision},
        timeout: const Duration(seconds: 30),
      );
      return m['text']?.toString() ?? '';
    } catch (_) {
      ensureAi(force: true); // 多半是在别处改过（版本号对不上）：重读一遍
      rethrow;
    }
  }

  /// 开关「AI 自己决定动作」（只有新版 Studio 有，界面看到 tools 才给点）。
  Future<void> aiToolsSave(bool on) async {
    final res = await robot.studioApi('/api/ai', json: {'op': 'tools_save', 'enabled': on}, log: true);
    final t = res is Map ? res['tools'] : null;
    final v = robot.aiView;
    if (t is Map && v != null) {
      robot.aiView = {...v, 'tools': Map<String, dynamic>.from(t)};
    }
    _changed();
  }

  /// 发一轮对话给某个 AI。messages 只有 role / content，用户开头、交替、最后一条是用户。
  /// 指令记录里只记发了几条，不记内容。
  Future<Map<String, dynamic>> aiChatWith(String id, dynamic revision, List<Map<String, String>> messages) async {
    final t0 = DateTime.now();
    int ms() => DateTime.now().difference(t0).inMilliseconds;
    final shown = <String, dynamic>{'op': 'chat', 'id': id, 'messages': '${messages.length} 条（内容不记）'};
    try {
      final res = await robot.studio.api(
        '/api/ai',
        json: {'op': 'chat', 'id': id, 'revision': revision, 'messages': messages},
        timeout: const Duration(seconds: 60),
      );
      final m = res is Map ? Map<String, dynamic>.from(res) : <String, dynamic>{};
      robot.logCmd('POST /api/ai', shown, 'Studio', 'ok（回了 ${m['text']?.toString().length ?? 0} 个字）', ms());
      return m;
    } catch (e) {
      robot.logCmd('POST /api/ai', shown, 'Studio', '失败：${describe(e)}', ms());
      ensureAi(force: true);
      rethrow;
    }
  }

  /// AI 想让它动、没动成的原因（Studio 的 ai_tools.py）
  static String _actWhy(String raw) {
    onRawError?.call(raw);
    if (raw.contains('还未结束')) return '上一个动作还没做完';
    if (raw.contains('卸力')) return '你刚卸了力';
    return '它做不了这个动作';
  }

  /// AI 回了话，但是动作没做、话没念出来（新版 Studio 的回包里才有）
  static String? replyNote(Map<String, dynamic> res) {
    final act = res['action'], sp = res['speech'];
    final silent = sp is Map && sp['started'] == false ? sp['error']?.toString() : null;
    final notes = [
      if (act is Map && act['accepted'] == false && act['error'] != null) '没动：${_actWhy('${act['error']}')}',
      if (silent != null)
        silent.contains('正在播放')
            ? '上一句还没念完，这句没念'
            : (RegExp('Key|音色|额度|配置').hasMatch(silent) ? '没念出来，去电脑版看看朗读的 Key' : '没念出来'),
    ];
    return notes.isEmpty ? null : notes.join('\n');
  }

  // ---------- 文字对话（记在这里，切到别的页再回来还在。每只存各的，换一只再换回来也还在）
  final _chats = <String, List<ChatMsg>>{};
  List<ChatMsg> get chat => _chats.putIfAbsent(robot.current?.id ?? '', () => []);

  /// 哪一份聊天在等回话
  List<ChatMsg>? _waiting;
  bool get chatBusy => identical(_waiting, chat);
  set chatBusy(bool v) => _waiting = v ? chat : null;

  void clearChat() {
    chat.clear();
    _changed();
  }

  static void _add(List<ChatMsg> to, ChatMsg m) {
    to.add(m);
    if (to.length > 80) to.removeRange(0, to.length - 80);
  }

  /// 发给 Studio 的那几条：只带真的和 AI 来回过的（口令、没接 AI 时的几句、没发成的不带），最多 5 轮，
  /// 最后是这次要说的 text。Studio 的限制：最多 12 条、合计 12000 字。
  static List<Map<String, String>> historyFor(List<ChatMsg> chat, String text) {
    var pairs = <(String, String)>[];
    for (var i = 1; i < chat.length; i++) {
      final u = chat[i - 1], b = chat[i];
      if (u.user && !b.user && b.src == 'ai') pairs.add((u.text, b.text));
    }
    if (pairs.length > 5) pairs = pairs.sublist(pairs.length - 5);
    int total() => pairs.fold(text.length, (n, p) => n + p.$1.length + p.$2.length);
    while (pairs.isNotEmpty && total() > 11000) {
      pairs = pairs.sublist(1);
    }
    return [
      for (final p in pairs) ...[
        {'role': 'user', 'content': p.$1},
        {'role': 'assistant', 'content': p.$2},
      ],
      {'role': 'user', 'content': text},
    ];
  }

  /// 等回话的时候换了一只：做没做、回没回都不知道
  static const _moved = ChatMsg(false, '刚才换了一只，没等到回话', src: 'err');

  /// 文字对话里说一句。
  Future<void> say(BuildContext context, String raw) async {
    final text = raw.trim();
    if (text.isEmpty || chatBusy) return;
    final to = chat; // 回话到的时候可能已经换了一只：还是记在问的这只这里
    chatBusy = true;
    _add(to, ChatMsg(true, text));
    _changed();
    try {
      _add(to, await _answer(context, text));
    } finally {
      if (identical(_waiting, to)) _waiting = null;
      _changed();
    }
  }

  /// 怎么回这一句：先看是不是口令，再看接没接 AI，都不是就按关键词回一句。
  /// 气泡里是它自己在说话（「我」）；没发成、没做成是 App 在说（「它」），用 err。
  Future<ChatMsg> _answer(BuildContext context, String text) async {
    final r = robot, no = r.duckNo;
    final c = parseCommand(text, chat: true);
    // 「停」「卸力」App 自己马上做，不问 AI、不等 AI
    final urgent = ctrlOn && (c?.id == 'stop' || c?.id == 'relax');
    if (!urgent) await refreshAiTools();
    if (no != r.duckNo) return _moved; // 动作是说给原来那只的，不能发给新的这只
    if (!context.mounted) return const ChatMsg(false, '刚才离开了这一页，这句没发', src: 'err');
    // 开着「AI 自己决定动作」、又接着 AI 时，动作交给它的 AI，App 不再重复做一遍
    final aiActs = aiUsable && aiToolsOn == true;
    if (ctrlOn && c != null && (!aiActs || urgent)) {
      final o = await runCommand(context, c);
      if (no != r.duckNo) return _moved;
      if (o.failed) return ChatMsg(false, o.text, src: 'err');
      if (o.ok) return ChatMsg(false, '好，${c.label}${o.text.isEmpty ? '' : '。${o.text}。'}', src: 'cmd');
      return ChatMsg(false, o.text.isEmpty ? '好，不做了' : o.text.replaceFirst('它', '我'), src: 'cmd');
    }
    final cur = r.aiCurrent;
    if (!aiUsable || cur == null) {
      return ChatMsg(false, offlineReply(text, name: r.duckName, ctrl: ctrlOn), src: 'offline');
    }
    if (aiActs && !ctrlOn) {
      // 「用说的控制它」关着，但它那边的 AI 会自己动：不发，免得开关关了它还在动
      return const ChatMsg(false, '这句没发：AI 可能会自己让它动。只想聊天，就关掉「AI 自己决定动作」。', src: 'err', button: '去关');
    }
    // 它软着的时候叫 AI 做动作，AI 会自己先让它站起来，不会来问。零位没存好就不能站
    final save = CalibSaver.of(r);
    if (aiActs && c?.id != 'stand' && homeDown(r) && (ZeroDesk.of(r).unsaved || save.running || save.broken)) {
      return const ChatMsg(false, '这句没发：零位还没保存，AI 可能会让它站起来。先去保存。', src: 'err');
    }
    // 口令交给它的 AI 之前，照 App 自己的规矩先问一句
    if (aiActs && c != null && !await _askFirst(context, c)) return const ChatMsg(false, '好，不做了', src: 'cmd');
    if (no != r.duckNo) return _moved;
    try {
      final res = await aiChatWith(cur['id'].toString(), cur['revision'], historyFor(chat, text));
      final reply = res['text']?.toString().trim() ?? '';
      if (reply.isEmpty) return ChatMsg(false, '它没回话，再说一次试试', src: 'err', note: replyNote(res));
      return ChatMsg(false, reply, src: 'ai', note: replyNote(res));
    } catch (e) {
      return isMoot(e) ? _moved : ChatMsg(false, aiWhy(e), src: 'err');
    }
  }
}

// ============================================================================
// 小控件

/// 一排分段选择（原型的「关 / 低 / 中 / 高 / 最高」那种）。onTap 为空 = 变灰、点不了。
class SegBar extends StatelessWidget {
  final List<String> labels;
  final int? selected;
  final ValueChanged<int>? onTap;

  /// true：占满一行、每段一样宽；false：按文字宽度、居中用
  final bool expand;
  final double height;
  const SegBar({
    super.key,
    required this.labels,
    required this.selected,
    this.onTap,
    this.expand = true,
    this.height = 32,
  });

  @override
  Widget build(BuildContext context) {
    Widget seg(int i) {
      final on = selected == i;
      final box = AnimatedContainer(
        duration: const Duration(milliseconds: 120),
        height: height,
        padding: EdgeInsets.symmetric(horizontal: expand ? 4 : 20),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: on ? Q.card : Q.card.withValues(alpha: 0),
          borderRadius: BorderRadius.circular(height / 2),
          boxShadow: on
              ? [BoxShadow(color: Q.ink.withValues(alpha: 0.12), blurRadius: 6, offset: const Offset(0, 2))]
              : null,
        ),
        child: Text(
          labels[i],
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(
            fontSize: height >= 36 ? 14 : 13,
            fontWeight: on ? FontWeight.w700 : FontWeight.w500,
            color: Q.ink,
          ),
        ),
      );
      final tap = Semantics(
        button: true,
        selected: on,
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTap: onTap == null ? null : () => onTap!(i),
          child: box,
        ),
      );
      return expand ? Expanded(child: tap) : tap;
    }

    return Opacity(
      opacity: onTap == null ? 0.45 : 1,
      child: Container(
        padding: const EdgeInsets.all(3),
        decoration: BoxDecoration(
          color: Q.field,
          borderRadius: BorderRadius.circular(height / 2 + 3),
        ),
        child: Row(
          mainAxisSize: expand ? MainAxisSize.max : MainAxisSize.min,
          children: [for (var i = 0; i < labels.length; i++) seg(i)],
        ),
      ),
    );
  }
}

/// 一个对话气泡：用户在右（强调色），它在左（白底）。
class ChatBubble extends StatelessWidget {
  final bool user;
  final String text;
  final String? note;

  /// 这一条是出错的提示
  final bool warn;

  /// 气泡里的键（可以没有）
  final String? button;
  final VoidCallback? onButton;
  const ChatBubble({
    super.key,
    required this.user,
    required this.text,
    this.note,
    this.warn = false,
    this.button,
    this.onButton,
  });

  @override
  Widget build(BuildContext context) {
    const big = Radius.circular(20), small = Radius.circular(6);
    return Align(
      alignment: user ? Alignment.centerRight : Alignment.centerLeft,
      child: FractionallySizedBox(
        widthFactor: 0.82,
        alignment: user ? Alignment.centerRight : Alignment.centerLeft,
        child: Align(
          alignment: user ? Alignment.centerRight : Alignment.centerLeft,
          child: Container(
            margin: const EdgeInsets.only(top: 10),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            decoration: BoxDecoration(
              color: user ? Q.accent : (warn ? Q.warnSoft : Q.card),
              borderRadius: BorderRadius.only(
                topLeft: big,
                topRight: big,
                bottomLeft: user ? big : small,
                bottomRight: user ? small : big,
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  text,
                  style: TextStyle(
                    fontSize: 15,
                    height: 1.55,
                    color: user ? Colors.white : (warn ? Q.warnInk : Q.ink),
                  ),
                ),
                if (note != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text(note!, style: tSmall.copyWith(color: Q.warnInk)),
                  ),
                if (button != null)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(0, 8, 0, 4),
                    child: QButton.dark(button!, height: 42, expand: false, onTap: onButton),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
