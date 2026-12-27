// 照 rep.git software/studio/studio 里各个 .py 的回包写的假数据，尽量把长名字、每个分支都摆出来。
import 'package:fanduck/robot/motion.dart';

import '../support/harness.dart';

void setPad(FakeRobot r, Map<String, dynamic>? pad) {
  if (pad == null) return;
  r.studio.padSnapshot = pad;
  r.studio.lastFrame['pad'] = pad;
  r.studio.lastFrameAt['pad'] = DateTime.now().add(const Duration(hours: 1)); // 总算新鲜的
}

// ---------------------------------------------------------------- 语音（audio_interaction.py snapshot）
Map<String, dynamic> audio({
  bool available = true,
  String? why,
  bool listening = false,
  bool music = false,
  bool? echo = true,
  String? denoise = 'very-high',
  String? error,
  bool? voiceReady = true,
  Map<String, dynamic>? last,
}) => available
    ? {
        'available': true,
        'listening': listening,
        'music': music,
        'rhythm': {'bpm': null, 'confidence': 0, 'feel': 'unknown', 'last_beat': null, 'age': null, 'level': null},
        'error': error,
        'echo': ?echo,
        'denoise': ?denoise,
        'voice_ready': ?voiceReady,
        'last': ?last,
        'microphone_source': 'onboard',
        'microphone_level_dbfs': null,
        'capture_state': listening ? 'active' : 'off',
      }
    : {'available': false, 'why': why};

const driveWhy = '要「准备好走」（策略在跑）才能做：先点「开始走」';

// ---------------------------------------------------------------- pad.motion（pad_drive.py _motion_view）
Map<String, dynamic> motion({
  bool features = true,
  bool follow = false,
  bool chorale = false,
  bool accept = false,
  int userCombos = 0,
  String? block,
  List<Map<String, dynamic>>? skills,
  Map<String, dynamic>? followInfo,
  Map<String, dynamic>? choraleInfo,
}) => {
  'posture': 'policy',
  'block': block,
  'control_features': {
    for (final k in ['laser_track', 'follow', 'autonomous', 'quiet_defaults', 'chorale', 'live_play', 'laser_color']) k: features,
  },
  'mode_states': {'laser_track': false, 'autonomous': false, 'follow': follow, 'chorale': chorale, 'chorale_accept': accept},
  'follow_info': followInfo,
  'chorale_info': choraleInfo,
  'skills': skills ??
      [
        for (final s in ['ground_pick', 'roulade', 'kick_left', 'kick_right', 'crouch', 'idle_chest', 'sit_toggle'])
          {'name': s, 'label': s, 'ok': true, 'why': null},
      ],
  'combos': [
    for (final c in [('hello', '打招呼'), ('happy', '开心'), ('ask', '疑问'), ('no', '不要'), ('kicks', '左右各踢一脚')])
      {'id': c.$1, 'name': c.$2, 'builtin': true, 'ok': true, 'why': null, 'seconds': 2.3},
    // pad_combo.py：自己编的最多 20 个，名字最长 16 个字
    for (var i = 0; i < userCombos; i++)
      {'id': 'u$i', 'name': i.isEven ? '先点头再左右各踢一脚最后叫一声' : '跳舞$i', 'builtin': false, 'ok': true, 'why': null},
  ],
};

// ---------------------------------------------------------------- motion_studio（motion_studio.py snapshot）
Map<String, dynamic> studioMotion({
  String state = 'idle',
  bool? mine,
  String by = '电脑 192.168.1.105',
  double elapsed = 0,
  double duration = 0,
  int loop = 0,
  int loops = 1,
  int clips = 0,
  Map<String, dynamic>? draft,
  String? warn,
  String? recordWhy,
  String? idleWhy,
  String? last,
  String? error,
  String? idleKind,
  String? posture,
}) => {
  'state': state,
  'session_id': const {'recording', 'record_paused', 'playing', 'play_paused', 'idle_motion'}.contains(state) ? 'a' * 32 : null,
  'owner': mine == null ? null : {'mine': mine, 'by': mine ? '手机 192.168.1.23' : by},
  'elapsed_s': elapsed,
  'duration_s': duration,
  'loop': loop,
  'loops': loops,
  'recordings': [
    for (var i = 0; i < clips; i++)
      {
        'id': i.toRadixString(16).padLeft(32, '0'),
        // motion_store.py：名字 1–32 个字
        'name': switch (i % 4) {
          0 => '打招呼',
          1 => '早上起来伸个懒腰然后左看看右看看再叫两声打招呼最后慢慢坐下来歇一会',
          2 => 'Good morning dance, version 12 ok',
          _ => '转圈 $i',
        },
        'duration_s': 3.4 + i * 2.9,
        'created': '2026-12-20T10:00:00',
      },
  ],
  'draft': draft,
  'library_warning': warn,
  'record_available': {'ok': recordWhy == null, 'why': recordWhy},
  'idle_available': {'ok': (idleWhy ?? recordWhy) == null, 'why': idleWhy ?? recordWhy},
  'last_result': last,
  'error': error,
  'idle_running': state == 'idle_motion',
  'idle_kind': state == 'idle_motion' ? (idleKind ?? 'lively') : null,
  'idle_phase': null,
  'posture_step': posture == null ? null : {'label': posture},
};

Map<String, dynamic> pad({Map<String, dynamic>? a, Map<String, dynamic>? m, Map<String, dynamic>? ms}) => {
  't': 'pad',
  'audio': ?a,
  'motion': ?m,
  'motion_studio': ?ms,
};

// ---------------------------------------------------------------- /api/ai（ai_connections.py view + ai_service 的 tools / tts）
Map<String, dynamic> conn(String id, String name, {bool ready = true, List<String> missing = const []}) => {
  'id': id,
  'revision': 3,
  'name': name,
  'provider': 'openai_compatible',
  'base_url': 'https://api.deepseek.com',
  'model': 'deepseek-chat',
  'auth_mode': 'bearer',
  'key_configured': ready,
  'missing': missing,
  'ready': ready,
};

Map<String, dynamic> aiView({
  String? current = 'c1',
  List<Map<String, dynamic>>? conns,
  bool? tools,
  bool? tts,
}) => {
  'connections': conns ?? [conn('c1', '豆包 · 火山方舟 Doubao-1.5-pro-32k（家里那个账号）'), conn('c2', 'DeepSeek')],
  'current_id': current,
  if (tools != null) 'tools': {'enabled': tools},
  if (tts != null) 'tts': {'enabled': tts},
};

// ---------------------------------------------------------------- /api/models（models.py view + _actions_view）
Map<String, dynamic> action(
  String name,
  String? skill, {
  String state = 'loaded',
  double duration = 1.6,
  String? error,
  String? pack,
  String? suggest,
}) => {
  'id': name.hashCode.toRadixString(16).padLeft(32, '0'),
  'name': name,
  'kind': 'action',
  'skill': skill,
  'state': state,
  'params': skill == null ? null : {'duration': duration, 'command': [0, 0, 0]},
  'suggest': {'name': ?suggest ?? skill, 'duration': duration},
  'error': error,
  'buttons': <String>[],
  'installed': true,
  'can_delete': false,
  'reason': null,
  if (pack != null) 'pack': {'key': pack, 'title': name, 'available': true},
};

Map<String, dynamic> models({String? error, bool rich = true, String handstand = 'loaded', String hop = 'loaded', bool dropStunts = false}) => {
  'items': <Map>[],
  'slots': [
    for (final (s, l) in [
      ('walk', '走路 / 保持'),
      ('sitstand', '坐下 / 站起'),
      ('ground_pick', '低头捡东西'),
      ('kick_left', '左脚踢'),
      ('kick_right', '右脚踢'),
      ('roulade', '前滚翻'),
      ('stand', '站立（独立）'),
    ])
      {
        'slot': s,
        'label': l,
        'path': rich && s == 'kick_right' ? null : '/opt/robot/feetech-ft5-r5/$s/policy.onnx',
        'error': rich && s == 'roulade' ? '模型运行器预检未通过：观测接口必须是已归一化的 61 维输入 / 14 维动作' : null,
      },
  ],
  'bindings': [
    {'button': 'a', 'label': 'A', 'slot': 'ground_pick', 'skill': 'ground_pick', 'default_skill': 'ground_pick', 'overridden': false, 'error': null},
    {'button': 'x', 'label': 'X', 'slot': 'roulade', 'skill': 'roulade', 'default_skill': 'roulade', 'overridden': false, 'error': '主程序加载不了绑在这个键上的动作：roulade policy.onnx missing'},
    {'button': 'lb', 'label': 'LB', 'slot': null, 'skill': 'wave_hello_everyone', 'action_name': '挥挥手跟大家打个招呼再转一圈', 'default_skill': 'kick_left', 'overridden': true, 'error': null},
    {'button': 'rb', 'label': 'RB', 'slot': 'kick_right', 'skill': 'kick_right', 'default_skill': 'kick_right', 'overridden': false, 'error': null},
    {'button': 'dpad_down', 'label': '十字下', 'slot': 'sitstand', 'skill': 'sit_toggle', 'default_skill': 'sit_toggle', 'overridden': false, 'error': null},
  ],
  'actions': [
    action('深蹲', 'crouch', duration: 2.4),
    action('抖一抖', 'idle_chest', duration: 3.0),
    if (!dropStunts) action('倒立', handstand == 'none' ? null : 'handstand', state: handstand, duration: 30, pack: 'handstand', error: handstand == 'failed' ? '主程序还没加载这个动作' : null, suggest: 'handstand'),
    if (!dropStunts) action('跳跃', hop == 'none' ? null : 'hop_stable', state: hop, duration: 1, pack: 'hop_stable', error: hop == 'failed' ? 'selected ONNX has 1 graph output(s), expected 2: actions, value（policy.onnx）' : null, suggest: 'hop_stable'),
    if (rich) ...[
      action('挥挥手跟大家打个招呼再转一圈', 'wave_hello_everyone', duration: 4.25),
      action('Shuffle dance long version by Duck Studio', null, state: 'none', suggest: 'shuffle_dance_long_version_2'),
      action('扭屁股', 'twist', state: 'failed', error: '主程序上一次加载动作有错误：selected ONNX has 1 graph output(s), expected 2'),
    ],
  ],
  'manual_actions': [
    if (rich) {'name': 'my_custom_action_from_ssh_config', 'skill': 'my_custom_action_from_ssh_config', 'state': 'loaded', 'params': {'duration': 12.0}, 'path': '/home/u/a.onnx', 'buttons': <String>[]},
  ],
  'skill_durations': {'roulade': 1.0, 'kick_left': 0.5, 'kick_right': 0.5, 'crouch': 2.4},
  'buttons': [
    for (final (b, l) in [('a', 'A'), ('x', 'X'), ('lb', 'LB'), ('rb', 'RB'), ('dpad_down', '十字下')]) {'button': b, 'label': l},
  ],
  'error': error,
};

/// /api/pad-keys：出厂设置 + 几个组合键
Map<String, dynamic> padKeysReply() => {
  'ok': true,
  'data': {
    'supported': true,
    'effective': {
      'config': {
        'schema': 'microduck-pad-keys/1',
        'modifiers': ['lb', 'lt'],
        'keys': {
          'south': 'do:ground_pick', 'west': 'do:roulade', 'rb': 'do:kick_right', 'dd': 'do:sit_toggle', //
          'north': 'sys:head_mode', 'east': 'sys:body_mode', 'du': 'sys:walk_roller', 'dr': 'sys:reboot', //
          'rt': 'sys:mouth_chirp', 'dl': 'do:handstand', 'l3': 'do:hop_stable', //
          'lb+south': 'do:yes', 'lb+north': 'do:wave_hello_everyone', 'lb+west': 'toggle:chorale', 'lt+south': 'do:crouch', //
          'lt+west': 'do:crouch', 'lb+l3': 'do:crouch', 'lt+dr': 'do:crouch',
        },
        'sticks': {
          for (final (a, u) in [('lx', 'walk_y'), ('ly', 'walk_x'), ('rx', 'walk_yaw'), ('ry', 'none')])
            a: {'use': u, 'invert': false, 'scale': 1.0, 'deadzone': 0.1},
        },
      },
    },
  },
};

// ---------------------------------------------------------------- /api/play（play.py snapshot）
Map<String, dynamic> _sec(Map<String, dynamic> def, Map<String, dynamic> ranges, {Map<String, dynamic> written = const {}, String? customized, bool live = true}) => {
  'values': {...def, ...written},
  'written': written,
  'customized': customized,
  'defaults': def,
  'ranges': ranges,
  'live': live,
};

Map<String, dynamic> play({
  bool features = true,
  bool live = true,
  bool on = false,
  bool? accept,
  Set<String> custom = const {},
  String? configError,
  bool unread = false,
}) => {
  'build': 'replica-0232-feetech-control.69',
  'features': {
    for (final k in ['laser_track', 'follow', 'autonomous', 'quiet_defaults', 'skill_feetech_p', 'live_play', 'laser_color', 'camera_ae', 'chorale'])
      k: features,
  },
  'config_error': configError,
  'sections': configError != null
      ? null
      : {
          'follow': _sec(
            {'enabled': false, 'target': 'any', 'walk': true, 'duck_stop_m': 0.20, 'person_stop_m': 0.30, 'vx_max': 0.2},
            {'target': ['any', 'duck', 'person'], 'duck_stop_m': [0.15, 0.60], 'person_stop_m': [0.20, 1.00], 'vx_max': [0.05, 0.3]},
            written: on ? {'enabled': true, 'person_stop_m': 0.45} : {},
            customized: custom.contains('follow') ? '[follow] 里有手写的设置（gain_yaw, lost_after_s），这一段请手动改' : null,
          ),
          'laser': _sec(
            {'walk': true, 'stop_m': 0.12, 'vx_max': 0.25, 'color': 'red'},
            {'stop_m': [0.10, 0.60], 'vx_max': [0.05, 0.3], 'color': ['red', 'green', 'any']},
            written: on ? {'color': 'any', 'stop_m': 0.35} : {},
            customized: custom.contains('laser') ? "[laser] color 的值认不出来（'blue'）" : null,
          ),
          'autonomous': _sec({'pad_idle_s': 30.0}, {'pad_idle_s': [5.0, 300.0]}, written: on ? {'pad_idle_s': 300.0} : {}),
          'chorale': _sec({'accept': false}, {}, written: accept == true ? {'accept': true} : {}, live: live),
          'idle': _sec({'enabled': false, 'after_s': 2.0}, {'after_s': [1.0, 30.0]}, written: on ? {'enabled': true, 'after_s': 12.5} : {}, live: live),
          'audio': _sec({'greet': true}, {}, live: false),
        },
  'switches': {
    'laser_track': false,
    'autonomous': false,
    'follow': unread ? null : on,
    'chorale_accept': unread ? null : (accept ?? on),
    'idle': unread ? null : on,
    'chorale': unread ? null : on,
  },
};

const strictWhy =
    '这个主程序（replica-0232-feetech-control.62）要求每个动作模型旁边都有部署合同；装上 Studio 的动作，下次启动时连走路都会起不来。'
    '先在「设置 → 配套驱动」装新版配套驱动（control.69）再装动作';

/// 按键、玩法都读得到、动作全装着的一台
void full(FakeRobot r) {
  r.apiVersion = 62;
  r.laserSupported = true;
  r.gameOn = {'laser': true, 'soccer': false, 'autonomous': false};
  r.robotSkills = {'sit_toggle', 'kick_left', 'kick_right', 'roulade', 'ground_pick', 'crouch', 'idle_chest', 'handstand', 'hop_stable'};
  r.robotEmotions = [
    'yes', 'no', 'excited', 'laugh', 'curious', 'mmh', 'sad', 'angry', 'impatient', 'defiant', 'mock', 'devastated', 'yes_fast', //
  ];
}

MotionService motionOf(FakeRobot r) => MotionService.of(r);
