// 照 Studio 源码（rep.git latest）写的真实样子的数据
import 'dart:math' as math;

import 'package:fanduck/robot/robot.dart';

import '../support/harness.dart';

Map<String, dynamic> rich() => {
  't': 'state',
  'robotd_ok': true,
  'present': true,
  'mode': 'motion',
  'phase': 'control',
  'build': 'microduck-0.23.1+control.71.g3f2a91c',
  'auth': {'has_password': true},
  'posture': 'holding',
  'battery': {
    'pct': 86,
    'mode': 'load_rough',
    'why': '走路中，按负载电压粗估，偏低',
    'volts': 7.92,
    'warn_pct': 30,
    'red_pct': 15,
    'load_floor_v': 6.9,
    'cal_offset_v': 0.12,
    'preset': '2s_liion',
    'warn': false,
    'red': false,
  },
  'cpu': {
    'c': 81.4,
    'hot': true,
    'throttled': true,
    'limited': false,
    'khz': 1008000,
    'max_khz': 1800000,
    'level': 3,
    'max_level': 5,
    'src': 'robotd',
  },
  'servos': {
    'online': 15,
    'total': 15,
    'stale': <String>[],
    'hottest': {'name': 'Right Hip Pitch', 'c': 56.0},
  },
  'imu': {'status': 'ok', 'source': 'lsm6dsv16x'},
  'tilt_deg': 1.2,
  'guard': {'max_joint_error_deg': 3.4, 'tilt_tolerance_deg': 20},
  'pad': {'known': true, 'connected': true, 'name': 'DualSense Wireless Controller', 'driver': 'active', 'estop_ok': true},
  'net': netWifi(),
  'todo': todoItems,
  'onboarding': onboarding(false),
  'joints': [for (var i = 0; i < 15; i++) math.sin(i * 1.0) * 1.2],
};

Map<String, dynamic> netWifi() => {
  'known': true,
  'mode': 'wifi',
  'ssid': 'TP-LINK_5G_LivingRoom_Extender01',
  'signal': 72,
  'ip4': '192.168.100.123/24',
  'ip_now': '192.168.100.123',
  'hostname': 'duck-98d6',
  'url_local': 'http://duck-98d6.local:8000/',
  'url_host': 'http://duck-98d6:8000/',
  'urls': [
    {'kind': 'ip', 'url': 'http://192.168.100.123:8000/'},
    {'kind': 'host', 'url': 'http://duck-98d6:8000/'},
    {'kind': 'local', 'url': 'http://duck-98d6.local:8000/'},
  ],
  'hotspot': {'ssid': 'Microduck-98d6', 'ip': '10.42.0.1', 'psk': 'x'},
  'last_try': null,
};

Map<String, dynamic> netHotspot() => {
  ...netWifi(),
  'mode': 'hotspot',
  'ssid': null,
  'ip_now': '10.42.0.1',
};

final todoItems = <Map<String, dynamic>>[
  {
    'key': 'battery_low_volt',
    'level': 'error',
    'msg': '电压很低：6.83 V',
    'hint': '连续 30 秒低于 6.9 V；先停下、坐下，准备充电。只警告：没电时鸭子不会自己停，用完关电源、拔电池（挂着卸力也在耗电）',
  },
  {'key': 'imu_unverified', 'level': 'warn', 'msg': 'IMU 的安装方向还没确认', 'hint': '装歪了走路会往前冲；先去「IMU」页校准（fork 上没确认连站都不让）'},
  {'key': 'servo_stale', 'level': 'warn', 'msg': 'Left Hip Pitch、Right Hip Roll、Head Pitch 读数没更新', 'hint': '多半是线松了或者没电'},
  {'key': 'cpu', 'level': 'warn', 'msg': '主板过热降频了：1008 / 1800 MHz', 'hint': '控制会变慢；加散热片或小风扇'},
  {'key': 'loop', 'level': 'warn', 'msg': '控制频率只有 43.2 Hz', 'hint': '目标 50 Hz；看主板温度和负载'},
];

Map<String, dynamic> onboarding(bool done) => done
    ? {
        'header': {'ok': true, 'kind': 'ok', 'text': '连上了'},
        'rows': [
          for (final (i, k) in ['servo', 'imu', 'commit', 'pad', 'estop', 'walk'].indexed)
            {'key': k, 'n': i + 1, 'title': k, 'state': k == 'estop' ? 'skip' : 'ok', 'text': k == 'estop' ? '跳过了（先不做）' : '舵机页标过；主程序文件里 15 颗都是 2048', 'marked': k == 'servo' ? 'done' : null},
        ],
        'next': null,
        'all_done': true,
      }
    : {
        'header': {'ok': false, 'kind': 'starting', 'text': '主程序一直报「启动中」，超过 30 秒了：旧版主程序的标定模式会一直这么报，能用就不用管'},
        'rows': [
          {
            'key': 'servo',
            'n': 1,
            'title': '舵机零位',
            'state': 'ok',
            'text': '舵机页标过；主程序文件里 15 颗都是 2048',
            'marked': 'done',
          },
          {
            'key': 'imu',
            'n': 2,
            'title': 'IMU 方向',
            'state': 'todo',
            'text': '上次站着核对：主程序用的方向跟算出来的差 8.5°、站姿倾斜 6.2°（要差 < 2°、倾斜 ≤ 5°）',
            'note': '之前标了已完成；测出了问题以后标的不算了',
          },
          {
            'key': 'commit',
            'n': 3,
            'title': '写进主程序',
            'state': 'todo',
            'text': '还差舵机零位、IMU 方向、主程序版本…：左髋俯仰 还没标，先去舵机页标一遍',
          },
          {'key': 'pad', 'n': 4, 'title': '配手柄', 'state': 'ok', 'text': '配过 DualSense Wireless Controller、Xbox Wireless Controller · 没连（打开手柄就会自己连上）'},
          {
            'key': 'estop',
            'n': 5,
            'title': '测急停',
            'state': 'skip',
            'text': '跳过了（先不做）',
            'note': '还没真按一次 Select 测过（配过 2 只手柄、现在都没连：先连上一只手柄再测）。只用网页的话：空格就是急停，跟顶上红按钮同一条路，不用测；可以跳过这步',
          },
          {'key': 'walk', 'n': 6, 'title': '站起来、走几步', 'state': 'unk', 'text': '站起来过、走过；标定读不到，没法核对改没改过'},
        ],
        'next': 'imu',
        'all_done': false,
      };

// ---------------------------------------------------------------- 手柄
Map<String, dynamic> padSnap({
  String estop = 'ok',
  Map<String, dynamic> test = const {'state': 'idle'},
  bool connected = true,
  bool known = true,
}) => {
  't': 'pad',
  'status': {
    'known': known,
    'error': known ? null : '连不上 configd：[Errno 2] No such file or directory: /run/configd.sock',
    'driver': 'active',
    'pads': known
        ? [
            {'mac': 'A0:B1:C2:D3:E4:F5', 'name': 'DualSense Wireless Controller', 'paired': true, 'trusted': true, 'connected': connected},
            {'mac': '98:B6:EA:11:22:33', 'name': '8BitDo Ultimate 2C Wireless Controller', 'paired': false, 'trusted': false, 'connected': false},
            {'mac': '40:1B:5F:77:88:99', 'name': '', 'paired': true, 'trusted': false, 'connected': false},
          ]
        : [],
    'active': connected && known ? {'mac': 'A0:B1:C2:D3:E4:F5', 'name': 'DualSense Wireless Controller', 'connected': true} : null,
  },
  'estop': {
    'ok': estop == 'ok',
    'state': estop,
    'checks': [
      {'key': 'pad', 'label': '手柄连着', 'ok': true, 'why': 'DualSense Wireless Controller'},
      {'key': 'padd', 'label': 'padd 在跑（它把手柄的键转给主程序）', 'ok': estop != 'bad', 'why': estop == 'bad' ? 'padd 现在是 inactive' : null},
      {'key': 'robotd', 'label': '主程序在跑（运动模式）', 'ok': true, 'why': null},
      {
        'key': 'netpad',
        'label': '没开 UDP 手柄（netpad）',
        'ok': estop == 'ok' ? true : null,
        'why': estop == 'ok' ? '没有 /etc/robot/feetech-ft5/robotd.toml，按默认（关）' : 'Studio 没权限读 /etc/robot/feetech-ft5/robotd.toml（Permission denied）：netpad 没核对。开着的话蓝牙手柄和它的急停都不管用',
      },
      {'key': 'input', 'label': 'padd 打开了这个手柄（读得到按键）', 'ok': true, 'why': null},
    ],
  },
  'live': connected
      ? {
          'state': 'attached',
          'device': {'name': 'DualSense Wireless Controller'},
          'last_ms': 3200,
          'buttons': {'south': true, 'lb': true},
          'axes': {'lt': 0.8},
        }
      : {'state': 'off'},
  'estop_test': test,
  'motion': {},
};

void putFrame(FakeRobot r, String t, Map<String, dynamic> f) {
  r.studio.lastFrame[t] = f;
  // 往后写一小时：测试跑得慢也算新的
  r.studio.lastFrameAt[t] = DateTime.now().add(const Duration(hours: 1));
  if (t == 'pad') r.studio.padSnapshot = f;
}

Map<String, dynamic> servoFrameData({bool bad = false, String source = 'robotd'}) {
  const names = [
    (20, '左髋偏航', 'Left Hip Yaw', 'L'),
    (21, '左髋横滚', 'Left Hip Roll', 'L'),
    (22, '左髋俯仰', 'Left Hip Pitch', 'L'),
    (23, '左膝', 'Left Knee', 'L'),
    (24, '左踝', 'Left Ankle', 'L'),
    (30, '颈部俯仰', 'Neck Pitch', 'H'),
    (31, '头部俯仰', 'Head Pitch', 'H'),
    (32, '头部偏航', 'Head Yaw', 'H'),
    (33, '头部横滚', 'Head Roll', 'H'),
    (34, '嘴巴', 'Mouth', 'H'),
    (10, '右髋偏航', 'Right Hip Yaw', 'R'),
    (11, '右髋横滚', 'Right Hip Roll', 'R'),
    (12, '右髋俯仰', 'Right Hip Pitch', 'R'),
    (13, '右膝', 'Right Knee', 'R'),
    (14, '右踝', 'Right Ankle', 'R'),
  ];
  return {
    't': 'servo',
    'state': source == 'bus' ? 'open' : 'closed',
    'source': source,
    'online': bad ? 10 : 15,
    'total': 15,
    'avg_volts': 7.86,
    'rows': [
      for (final (i, (id, cn, en, g)) in names.indexed)
        {
          'id': id,
          'cn': cn,
          'en': en,
          'group': g,
          'raw': 2048 + i * 77,
          'deg': -123.4 + i,
          'volt': 7.8,
          'temp': 41 + i,
          'temp_limit': 70,
          'load': -312.5,
          'current_ma': 182,
          'status': bad && i.isEven ? '过载、过热、电压不对' : '',
          'torque': 1,
          'fresh': !(bad && i % 3 == 0),
          'age_ms': 12800,
          'comm': {'asked': 1204993, 'ok': 1204000, 'missed': 993, 'streak': 12, 'alarm': 0, 'max_streak': 14},
        },
    ],
  };
}

// ---------------------------------------------------------------- 日志
List<Map<String, dynamic>> logItems(int n) {
  const src = [
    ('手柄', 'warn', '读不到 configd 的手柄状态', '有的鸭子关着 configd（sudo systemctl start configd）；不影响站和走'),
    ('电池', 'error', '电压很低：最近 30 秒都在 6.9 V 以下（最低 6.71 V）', '先停下、坐下，准备充电；只警告：没电时鸭子不会自己停，用完关电源、拔电池（挂着卸力也在耗电）'),
    ('连接', 'info', '页面连上了 192.168.100.45（Mozilla/5.0 (Linux; Android 16; PZ261A) AppleWebKit/537.36）', ''),
    ('robotd', 'info', 'robotd 连上了：/run/robotd.sock mode=motion phase=control build=microduck-0.23.1+control.71.g3f2a91c', ''),
    ('安全', 'info', '急停测过了：松开 Select 到回读卸力 184 ms', ''),
    ('舵机', 'warn', '右髋俯仰（12 号）3 秒没回话', '多半是线松了或者没电'),
    ('models', 'info', '随软件带的动作「深蹲」已自动装上（动作名 crouch）', ''),
    ('网络', 'info', '连上 WiFi「TP-LINK_5G_LivingRoom_Extender01」，地址 192.168.100.123', ''),
    ('命令', 'info', 'robot.do {"skill":"ground_pick"} → {"accepted":true}（12 ms）', ''),
    ('系统', 'error', '（上一条「读不到 configd 的手柄状态」在 1 分钟内又出现了 59 次，已合并）', ''),
  ];
  return [
    for (var i = 0; i < n; i++)
      () {
        final (c, l, m, h) = src[i % src.length];
        return {'t': '14:${(i ~/ 60 % 60).toString().padLeft(2, '0')}:${(i % 60).toString().padLeft(2, '0')}', 'cat': c, 'level': l, 'msg': m, 'hint': h};
      }(),
  ];
}

// ---------------------------------------------------------------- 模型
Map<String, dynamic> modelsView({bool blocked = false}) {
  const slots = ['walk', 'sitstand', 'ground_pick', 'kick_left', 'kick_right', 'roulade', 'stand'];
  const labels = ['走路 / 保持', '坐下 / 站起', '低头捡东西', '左脚踢', '右脚踢', '前滚翻', '站立（独立）'];
  return {
    'ok': true,
    'data': {
      'items': [
        for (var i = 0; i < 7; i++)
          {'id': 'builtin-${slots[i]}', 'name': labels[i], 'source': 'builtin', 'allowed_slots': [slots[i]], 'slots': i == 0 ? [] : [slots[i]], 'installed': true, 'can_delete': false, 'reason': '内置默认模型不能删除'},
        {'id': 'm1', 'name': 'walk_flat_terrain_v23_feetech_hd1910_action_scale_0.25_low_kp', 'source': 'imported', 'allowed_slots': ['walk'], 'slots': ['walk'], 'installed': true, 'can_delete': false, 'reason': '模型仍被运行槽、技能或持久化配置引用，请先切换或恢复默认'},
        {'id': 'm2', 'name': '抗推走路 12000 轮（地毯上训练的，别在瓷砖上用）', 'source': 'imported', 'allowed_slots': ['walk'], 'slots': [], 'installed': true, 'can_delete': true, 'reason': null},
        {'id': 'm3', 'name': '新的踢球', 'source': 'imported', 'allowed_slots': ['kick_left'], 'slots': [], 'installed': false, 'can_delete': true, 'reason': '模型 policy.onnx 文件缺失或不安全，请重新导入'},
      ],
      'slots': [
        for (var i = 0; i < 7; i++)
          {
            'slot': slots[i],
            'label': labels[i],
            'model_id': i == 0 ? 'm1' : 'builtin-${slots[i]}',
            'path': '/opt/robot/feetech-ft5-r5/policies/${slots[i]}/policy.onnx',
            'error': i == 5 ? 'onnxruntime: input "obs" expects 51 values, got 48 (policy.onnx)' : null,
            'default_id': 'builtin-${slots[i]}',
            'is_default': i != 0 && i != 5,
          },
      ],
      'bindings': [
        {'button': 'a', 'label': 'A', 'skill': 'ground_pick', 'slot': 'ground_pick'},
        {'button': 'x', 'label': 'X', 'skill': 'roulade'},
        {'button': 'lb', 'label': 'LB', 'skill': 'kick_left', 'error': '主程序还没加载这个动作'},
        {'button': 'rb', 'label': 'RB', 'skill': 'crouch_and_look_around_slowly', 'action_name': '深蹲以后慢慢左右看一圈再站起来'},
        {'button': 'dpad_down', 'label': '十字下', 'skill': 'sit_toggle'},
      ],
      'actions': [
        {'id': 'a1', 'name': '深蹲', 'skill': 'crouch', 'state': 'loaded'},
        {'id': 'a2', 'name': '深蹲以后慢慢左右看一圈再站起来', 'skill': 'crouch_and_look_around_slowly', 'state': 'loaded'},
      ],
      'manual_actions': [],
      'capabilities': blocked
          ? {'import': false, 'select': false, 'rename': true, 'delete': false, 'reason': '请先卸力，等待主程序确认已卸力后再修改模型或按键', 'import_reason': '本机没有可信模型运行器，无法预检模型'}
          : {'import': true, 'select': true, 'rename': true, 'delete': true, 'reason': null, 'import_reason': null},
      'error': null,
    },
  };
}

// ---------------------------------------------------------------- 按键
Map<String, dynamic> _stick(String use, {bool inv = false, double scale = 1}) => {'use': use, 'invert': inv, 'scale': scale, 'deadzone': 0.1};
Map<String, dynamic> padFactory() => {
  'schema': 'microduck-pad-keys/1',
  'modifiers': [],
  'keys': {
    'south': 'do:ground_pick', 'west': 'do:roulade', 'lb': 'do:kick_left', 'rb': 'do:kick_right', 'dd': 'do:sit_toggle', //
    'north': 'sys:head_mode', 'east': 'sys:body_mode', 'du': 'sys:walk_roller', 'dr': 'sys:reboot', 'rt': 'sys:mouth_chirp', //
    'lt': 'sys:mouth_wheee', 'dl': 'do:handstand', 'l3': 'do:hop_stable',
  },
  'sticks': {'lx': _stick('walk_y'), 'ly': _stick('walk_x'), 'rx': _stick('walk_yaw'), 'ry': _stick('none')},
};
Map<String, dynamic> padMine() => {
  'schema': 'microduck-pad-keys/1',
  'modifiers': ['lb', 'rb', 'lt'],
  'keys': {
    'south': 'do:ground_pick', 'west': 'do:crouch_and_look_around_slowly', 'dd': 'do:sit_toggle', 'north': 'sys:head_mode', //
    'east': 'sys:body_mode', 'lb+south': 'do:kick_left', 'lb+east': 'do:kick_right', 'rb+dd': 'do:roulade', 'rb+du': 'toggle:laser_track', //
    'lt+dl': 'toggle:chorale', 'lt+dr': 'do:yes', 'dr': 'sys:reboot', 'rt': 'sys:mouth_chirp', 'l3': 'sys:walk_roller', 'dl': 'do:kick_left',
  },
  'sticks': {'lx': _stick('walk_yaw', inv: true, scale: 0.6), 'ly': _stick('walk_x'), 'rx': _stick('head_yaw'), 'ry': _stick('head_pitch', inv: true)},
};
Map<String, dynamic> padKeysView({bool mine = true, bool multi = true, bool testing = true}) => {
  'ok': true,
  'data': {
    'supported': true,
    'why': null,
    'multi_key': multi,
    'key_test': testing,
    'effective': {'source': mine ? 'file' : 'factory', 'config': mine ? padMine() : padFactory()},
    'file': mine ? {'config': padMine()} : null,
    'factory': padFactory(),
  },
};

// ---------------------------------------------------------------- 更新
const changelog =
    '## 2026.12.20\n'
    '- 手柄：一个功能可以放在几个键上；改按键时先停在「只看不做」\n'
    '- 遥控：网页上的摇杆松手以后 0.2 秒内停下，不再多走半步\n'
    '- 语音：蓝牙耳机掉线时临时用板载麦克风，接回来自动换回去\n'
    '- 站姿重新采 IMU 数据；ID200 独立方向核验与修正量；保留手柄映射、相机原地放大和音乐管理。热点恢复随配套新镜像提供。测试版，运动效果仍待现场验证。\n'
    '- 详细说明：https://github.com/fanhao375/microduck-replica/releases/tag/studio-2026.12.20\n'
    '\n更新后第一次打开网页要重新登录。';

Map<String, dynamic> updates(String kind) {
  final base = <String, dynamic>{
    'ok': true,
    'available': true,
    'online_update': true,
    'busy': false,
    'installed': '2026.11.28',
    'ready': false,
    'source_state': 'up_to_date',
    'catalog_checked_at': 1766300000.0,
    'can_rollback': true,
    'candidate': null,
    'staged': null,
    'job': null,
    'native': {
      'service_available': true, 'supported': true, 'available': true, 'current': true, 'active': false, 'submitting': false, //
      'bundle_schema': 'microduck-controller-payload/1', 'restorable': true, 'phase': 'completed',
    },
  };
  switch (kind) {
    case 'offer':
      base
        ..['source_state'] = 'available'
        ..['candidate'] = {'version': '2026.12.20', 'changelog': changelog, 'size': 88000000};
    case 'offline_offer':
      base
        ..['online_update'] = false
        ..['source_state'] = 'available'
        ..['candidate'] = {'version': '2026.12.20', 'changelog': changelog}
        ..['staged'] = {'version': '2026.12.18'}
        ..['ready'] = true;
    case 'downloading':
      base
        ..['busy'] = true
        ..['source_state'] = 'available'
        ..['candidate'] = {'version': '2026.12.20', 'changelog': changelog}
        ..['job'] = {'phase': 'downloading', 'percent': 37.4, 'operation': 'online'};
    case 'failed':
      base
        ..['source_state'] = 'available'
        ..['candidate'] = {'version': '2026.12.20', 'changelog': changelog}
        ..['staged'] = {'version': '2026.12.20'}
        ..['job'] = {
          'phase': 'waiting_validation',
          'operation': 'online',
          'error': '网页控制服务尚未就绪：正在录动作、手柄正拿着方向盘。先停下、退出录制和标定，再点「重新验证」（raw: preflight studio.motion_active=true lease=web-3f2a）',
        }
        ..['native'] = {
          'service_available': true, 'supported': true, 'available': true, 'current': false, 'active': true, 'phase': 'recovery_required', //
          'bundle_schema': 'microduck-controller-payload/1', 'reason': '安装到一半断电了：备份还在 /var/lib/microduck-updater/native/20261220-0312，扶稳卸力后恢复', 'restorable': false,
          'request_error': '请求未取得最终结果；请重新读取实际状态：helper timeout after 60s (transaction 20261220-0312-9f3c)',
        };
    case 'native_new':
      base['native'] = {
        'service_available': true, 'supported': true, 'available': true, 'current': false, 'active': false, 'submitting': false, //
        'bundle_schema': 'microduck-controller-payload/1', 'restorable': true, 'direct_upgrade': true, 'phase': 'completed',
      };
  }
  return base;
}

// ---------------------------------------------------------------- AI
Map<String, dynamic> aiView({int n = 10, bool tools = true, bool ready = true}) => {
  'ok': true,
  'connections': [
    for (var i = 0; i < n; i++)
      {
        'id': 'c$i',
        'name': i == 0
            ? '公司用的 DeepSeek（火山引擎代理，月底要换掉）'
            : (i == 3 ? 'OpenRouter-anthropic-claude-sonnet-4.5-long-context-beta' : '连接 $i'),
        'provider': i == 2 ? 'doubao_ark' : 'openai_compatible',
        'base_url': 'https://ark.cn-beijing.volces.com/api/v3/very/long/path/segment/that/keeps/going',
        'model': i == 1 ? 'ep-20261201123456-abcde-deepseek-v3-2-exp-thinking-250929' : 'deepseek-chat',
        'auth_mode': 'bearer',
        'key_configured': i != 4,
        'missing': i == 4 || !ready ? ['base_url', 'model', 'api_key'] : [],
        'ready': !(i == 4 || !ready),
        'revision': 3,
      },
  ],
  'current_id': n == 0 ? null : 'c0',
  if (tools) 'tools': {'enabled': true},
  'tts': {'enabled': false},
};

// ---------------------------------------------------------------- ToF
Map<String, dynamic> tof({String? power = 'on', String state = 'ready', String? reason}) => {
  'ok': true,
  'data': {
    'state': state,
    'connected': true,
    'sensor': 'VL53L8CX（I2C-1 0x29，固件 2.0.0）',
    'reason': reason,
    'rows': 8,
    'cols': 8,
    'hz': 15,
    'seq': 3,
    'age_ms': 30,
    'distance_mm': [for (var i = 0; i < 64; i++) 120 + i * 60],
    'status': [for (var i = 0; i < 64; i++) i % 9 == 0 ? 255 : (i % 11 == 0 ? 4 : 5)],
    'simulated': true,
    'power': ?power,
  },
};

Map<String, dynamic> camera({String? power = 'on', bool err = false}) => {
  'ok': true,
  'data': {
    'source': 'camera',
    'source_label': '摄像头（配置，尚未验证）',
    'error': err ? '配置仅含旧版 media.camera，当前运行端会忽略它；等待视频元数据确认' : null,
    'service_state': err ? 'offline' : 'online',
    'service_reason': err ? '摄像头服务回复无效：摄像头服务拒绝 hello：api version mismatch' : null,
    'power': ?power,
    'auto': {'note': err ? '开机时没找到摄像头，视频服务没开。接好以后重启，或者在这里打开' : null},
  },
};

Map<String, dynamic> ssh({bool? on = true, bool? active = true, int keys = 3}) => {
  'ok': true,
  'ssh': {
    'password_login': on,
    'ssh_active': active,
    'user': 'radxa',
    'keys': keys,
    'key_list': [
      for (var i = 0; i < keys; i++)
        {
          'type': i == 1 ? 'sk-ecdsa-sha2-nistp256@openssh.com' : 'ssh-ed25519',
          'comment': i == 0 ? 'zhangsan@DESKTOP-9F3KQ2L.corp.example-company.com.cn' : (i == 1 ? '' : 'mac@MacBook-Pro.local'),
          'fp': 'SHA256:q1w2e3r4t5y6u7i8o9p0asdfghjklzxcvbnm1234567',
        },
    ],
  },
};

Map<String, dynamic> mic() => {
  'ok': true,
  'data': {
    'microphone_source': 'both',
    'microphone_fallback': false,
    'microphone_level_dbfs': -42.37,
    'listening': true,
    'capture_state': 'active',
    'voice_ready': true,
    'self_test': false,
    'music': false,
    'echo': true,
    'denoise': 'strong',
    'runtime_root': '/opt/microduck-voice/runtimes/2026.12.18-aarch64-sherpa-onnx-1.10.30/bin',
    'rhythm': {'bpm': 118.2, 'confidence': 0.82, 'feel': 'four_on_the_floor', 'last_beat': 1766300000.123, 'age': 0.1, 'level': 0.3},
    'notice': null,
    'error': null,
  },
};

final manyNets = <WifiNet>[
  WifiNet('TP-LINK_5G_LivingRoom_Extender01', 92, 'wpa_psk', true),
  WifiNet('张三家的路由器_2.4G（别蹭）', 81, 'wpa_psk', false),
  WifiNet('CMCC-AbCd', 74, 'wpa_psk', false),
  WifiNet('HUAWEI-B311-5E2F', 69, 'sae', false),
  WifiNet('Guest', 61, 'open', false),
  WifiNet('Corp-Secure', 55, 'enterprise', false),
  WifiNet('ChinaNet-GuestNetwork-8F-Office', 44, 'wpa_psk', false),
  WifiNet('Xiaomi_1234', 31, 'wpa_psk', false),
  WifiNet('DIRECT-7f-HP M15w LaserJet', 22, 'wpa_psk', false),
  WifiNet('iPhone', 12, 'wpa_psk', false),
];

final knownThree = <KnownRobot>[
  KnownRobot('A8:42:E3:4D:98:D6', 'duck 192.168.100.123', '192.168.100.123', 'TP-LINK_5G_LivingRoom_Extender01', 'duck-98d6'),
  KnownRobot('ip:192.168.100.145', 'microduck', '192.168.100.145'),
  KnownRobot('A8:42:E3:4D:3F:2A', 'microduck', null),
];

final foundMany = <FoundRobot>[
  FoundRobot('A8:42:E3:4D:98:D6', 'duck 192.168.100.123', -48),
  FoundRobot('A8:42:E3:4D:3F:2A', 'microduck', -71),
  FoundRobot('A8:42:E3:4D:11:22', 'duck 192.168.100.201', -80, busy: true),
  FoundRobot('A8:42:E3:4D:33:44', 'microduck', -91),
];

void fullRobot(FakeRobot r) {
  r.ip = '192.168.100.123';
  r.studio.ip = '192.168.100.123';
  r.studio.state = rich();
  r.known = [...knownThree];
  r.currentId = knownThree.first.id;
  r.studio.knowns.addAll({
    '/api/microphone': true, '/api/maintenance': true, '/api/asr': true, '/api/camera/mount': true, //
    '/api/sensors/power': true, '/api/ssh': true, '/api/camera': true, '/api/tof': true, '/api/updates': true, '/api/pad-keys': true,
  });
  r.studio.replies.addAll({
    '/api/logs?limit=500': {'ok': true, 'items': logItems(60)},
    '/api/logs?limit=200': {'ok': true, 'items': logItems(60)},
    '/api/ai': aiView(),
    '/api/models': modelsView(),
    '/api/pad-keys': padKeysView(),
    '/api/tof': tof(),
    '/api/camera': camera(),
    '/api/microphone': mic(),
    '/api/updates': updates('offer'),
    '/api/ssh': ssh(),
  });
  r.studio.onCmd = cmdReply;
  putFrame(r, 'pad', padSnap());
  putFrame(r, 'servo', servoFrameData());
  putFrame(r, 'imu', {'t': 'imu', 'source': 'lsm6dsv16x', 'reader': {'state': 'streaming', 'errors': 3}, 'temperature_c': 41.25});
}

Map<String, dynamic> batteryPayload([Map<String, dynamic> over = const {}]) => {
  'settings': {'preset': '2s_liion', 'warn_pct': 30, 'red_pct': 15, 'load_floor_v': 6.9, 'cal_offset_v': 0.12, ...over},
  'defaults': {'preset': '2s_liion', 'warn_pct': 30, 'red_pct': 15, 'load_floor_v': 6.9, 'cal_offset_v': 0.0},
  'ranges': {'warn_pct': [15, 60], 'red_pct': [5, 40], 'load_floor_v': [6.6, 7.4], 'cal_offset_v': [-0.5, 0.5]},
  'presets': {'2s_liion': '2S 锂电（NP-F550 等）', 'bench': '台架电源（不算电量）'},
};

Future<dynamic> cmdReply(String name, Map<String, dynamic>? a) async {
  if (name == 'battery.op') {
    if (a?['op'] == 'calibrate') {
      return {'ok': true, 'offset': 0.42, 'confirm': true, 'reason': '舵机读数 7.50 V，你量的 7.92 V，差 +0.42 V；差得有点多，确认是在 HAT 的电池输入端量的吗？'};
    }
    return batteryPayload();
  }
  if (name == 'net.op') {
    return {
      'networks': [
        for (final n in manyNets) {'ssid': n.ssid, 'signal': n.signal, 'security': n.security, 'saved': n.saved || n.ssid == 'CMCC-AbCd'},
      ],
      'cached': true,
      'scan_at': DateTime.now().millisecondsSinceEpoch / 1000 - 700,
    };
  }
  return <String, dynamic>{};
}
