// 功能页和它里面的几页：全部动作、玩法设置、倒立和跳跃、录动作
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/func_manage.dart';
import 'package:fanduck/ui/func_play.dart';
import 'package:fanduck/ui/func_record.dart';
import 'package:fanduck/ui/func_stunts.dart';
import 'package:fanduck/ui/voice_brain.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'case.dart';
import 'data_play.dart';

List<Case> playCases() => [..._tab, ..._sheets, ..._manage, ..._plays, ..._stunts, ..._records];

/// 功能页换到「玩法 / 动作 / 表情」里的一块
Future<void> _part(WidgetTester t, String name) async {
  await tapOn(t, find.descendant(of: find.byType(SegBar), matching: tx(name)));
  await settle(t);
}

/// 在全部动作里点开一个
Future<void> _openAct(WidgetTester t, String name) async {
  await tapOn(t, tx(name), last: false);
  await settle(t);
}

void _stunt(FakeRobot r, {String hand = 'loaded'}) {
  r.studio.replies['/api/more-motions'] = {
    'ok': true,
    'data': {'available': true, 'reason': null, 'running': null},
  };
  r.studio.replies['/api/models'] = {'ok': true, 'data': models(handstand: hand)};
}

/// 正在走路：什么都能做
void _walking(FakeRobot r) => r.studio.state!['posture'] = 'policy';

/// 摄像头好着，画面也通
void _camera(FakeRobot r) => r.media
  ..state = 'live'
  ..control = true;

void _clips(FakeRobot r) {
  _walking(r);
  setPad(r, pad(m: motion(), ms: studioMotion(clips: 4)));
}

/// 录动作：点第二段（名字最长的）右边的「⋯」
Future<void> _more(WidgetTester t, FakeRobot r) => tapOn(t, find.byTooltip('改名、删除').at(1));

/// 功能页「玩法」里跟随、合唱两行的开关
final _modes = find.descendant(of: find.byType(PlayModeRow), matching: find.byType(Switch));
const _pins = {'pins2': <String>['crouch', 'ground_pick']};

final _sheets = <Case>[
  Case('功能-打开跟随的确认', tab: HomeTab.play, modal: 'sheet', tweak: (r) {
    full(r);
    setPad(r, pad(m: motion(), ms: studioMotion()));
  }, act: (t, r) => tapOn(t, _modes, last: false)),
  Case('功能-走着打开跟随的确认', tab: HomeTab.play, modal: 'sheet', tweak: (r) {
    full(r);
    _walking(r);
    setPad(r, pad(m: motion(), ms: studioMotion()));
  }, act: (t, r) => tapOn(t, _modes, last: false)),
  Case('功能-一起唱的确认', tab: HomeTab.play, modal: 'sheet', tweak: (r) {
    full(r);
    setPad(r, pad(m: motion(), ms: studioMotion()));
  }, act: (t, r) => tapOn(t, _modes)),
  Case('功能-一起唱的确认-要关机再开', tab: HomeTab.play, modal: 'sheet', tweak: (r) {
    full(r);
    setPad(r, pad(m: motion()..['control_features'] = {'follow': true, 'chorale': true, 'live_play': false}, ms: studioMotion()));
  }, act: (t, r) => tapOn(t, _modes)),
  Case('倒立-装的确认', page: () => const StuntsPage(), modal: 'sheet', tweak: (r) => _stunt(r, hand: 'none'), act: (t, r) => tapOn(t, tx('装上'))),
  Case('倒立-移除的确认', page: () => const StuntsPage(), modal: 'sheet', tweak: _stunt, act: (t, r) => tapOn(t, tx('移除'), last: false)),
  Case('倒立-卸力后移除的确认', page: () => const StuntsPage(), modal: 'sheet', tweak: (r) {
    _stunt(r);
    r.studio.state!['posture'] = 'limp';
  }, act: (t, r) => tapOn(t, tx('移除'), last: false)),
  Case('倒立-开始的确认', page: () => const StuntsPage(), modal: 'sheet', tweak: _stunt, act: (t, r) => tapOn(t, tx('开始倒立'))),
  Case('跳跃-开始的确认', page: () => const StuntsPage(), modal: 'sheet', tweak: _stunt, act: (t, r) => tapOn(t, tx('跳一下'))),
  Case('录动作-改名', page: () => const FuncRecordPage(), modal: 'sheet', tweak: _clips, act: _more),
  Case('录动作-删除的确认', page: () => const FuncRecordPage(), modal: 'sheet', tweak: _clips, act: (t, r) async {
    await _more(t, r);
    await tapOn(t, tx('删除'));
  }),
  Case('录动作-不要了的确认', page: () => const FuncRecordPage(), modal: 'sheet', tweak: (r) {
    setPad(r, pad(m: motion(), ms: studioMotion(state: 'draft', mine: true, draft: {'duration_s': 12.4, 'events': 90, 'reason': '录制结束，尚未保存'})));
  }, act: (t, r) => tapOn(t, tx('不要了'))),
];

final _tab = <Case>[
  // 还没走起来
  Case('功能-全有', tab: HomeTab.play, scene: 'standing', prefs: _pins, tweak: (r) {
    full(r);
    _camera(r);
    r.gameOn = {'laser': false, 'soccer': false, 'autonomous': false};
    setPad(r, pad(m: motion(accept: true), ms: studioMotion()));
  }),
  Case('功能-走起来了', tab: HomeTab.play, scene: 'standing', prefs: _pins, tweak: (r) {
    full(r);
    _walking(r);
    _camera(r);
    r.busy.addAll({'深蹲', '点头', '打招呼'});
    setPad(r, pad(
      m: motion(userCombos: 20, accept: true, follow: true, chorale: true, choraleInfo: {'listening': true, 'joining': false, 'part': 'soprano', 'voices': 4}),
      ms: studioMotion(state: 'idle_motion', mine: true),
    ));
  }),
  Case('功能-组合动作都展开', tab: HomeTab.play, scene: 'standing', tweak: (r) {
    full(r);
    _walking(r);
    _camera(r);
    setPad(r, pad(
      m: motion(userCombos: 20, accept: true, follow: true, chorale: true, followInfo: {'camera': '摄像头被别的程序占着', 'target': null}, choraleInfo: {'listening': true}),
      ms: studioMotion(state: 'idle_motion', mine: true, idleKind: 'music'),
    ));
  }, act: (t, r) async {
    await _part(t, '动作');
    await tapOn(t, tx('全部 24 个'));
  }),
  Case('功能-坐着', tab: HomeTab.play, scene: 'sitting', tweak: (r) {
    full(r);
    setPad(r, pad(m: motion(), ms: studioMotion(idleWhy: driveWhy)));
  }),
  Case('功能-已卸力', tab: HomeTab.play, tweak: (r) {
    full(r);
    r.studio.state!['posture'] = 'limp';
    setPad(r, pad(m: motion(), ms: studioMotion(idleWhy: driveWhy)));
  }),
  Case('功能-舵机没反应', tab: HomeTab.play, tweak: (r) {
    full(r);
    r.studio.state!['servos'] = {'online': 13, 'total': 15, 'stale': ['右膝', '左踝']};
    setPad(r, pad(m: motion(), ms: studioMotion()));
  }),
  Case('功能-标定没做完', tab: HomeTab.play, tweak: (r) {
    full(r);
    r.studio.state!['posture'] = 'commissioning';
    setPad(r, pad(m: motion(block: '调试模式：主程序这时只读，动作都不接受'), ms: studioMotion()));
  }),
  Case('功能-正在调舵机', tab: HomeTab.play, tweak: (r) {
    full(r);
    r.studio.state!['posture'] = 'servo_session';
    setPad(r, pad(m: motion(), ms: studioMotion()));
  }),
  Case('功能-别人在遥控', tab: HomeTab.play, tweak: (r) {
    full(r);
    _walking(r);
    setPad(r, pad(m: motion(block: '电脑 192.168.1.105 正在遥控，先接管'), ms: studioMotion(state: 'idle_motion', mine: false)));
  }),
  Case('功能-不知道开没开', tab: HomeTab.play, scene: 'video', prefs: _pins, tweak: (r) {
    r.apiVersion = 62;
    setPad(r, pad(m: motion()..remove('mode_states'), ms: studioMotion(idleWhy: '上个模型技能没有可验证的完成状态：先手动停下策略、再重新开始走，等新鲜回读确认准备好')));
  }),
  Case('功能-没装玩法组件', tab: HomeTab.play, scene: 'standing', prefs: _pins, tweak: (r) {
    r.apiVersion = 43;
    r.laserSupported = false;
    r.gameOn = {'laser': false, 'soccer': false, 'autonomous': false};
    r.robotSkills = {'sit_toggle'};
    r.robotEmotions = [];
    _walking(r);
    setPad(r, pad(m: motion(features: false), ms: studioMotion(state: 'recording', mine: false, elapsed: 12)));
  }),
  Case('功能-软件太旧', tab: HomeTab.play, scene: 'video', tweak: (r) {
    r.apiVersion = 50;
    r.gameOn = {'laser': false, 'soccer': false, 'autonomous': false};
    _walking(r);
    setPad(r, pad(m: motion()..remove('control_features')..remove('mode_states')));
  }),
  for (final p in ['动作', '表情']) ...[
    Case('功能-$p-走起来了', tab: HomeTab.play, scene: 'standing', prefs: _pins, tweak: (r) {
      full(r);
      _walking(r);
      _camera(r);
      r.busy.addAll({'深蹲', '点头', '打招呼'});
      setPad(r, pad(m: motion(userCombos: 20, accept: true), ms: studioMotion()));
    }, act: (t, r) => _part(t, p)),
    Case('功能-$p-没装玩法组件', tab: HomeTab.play, scene: 'standing', tweak: (r) {
      r.apiVersion = 43;
      r.robotSkills = {'sit_toggle'};
      r.robotEmotions = [];
      _walking(r);
      setPad(r, pad(m: motion(features: false), ms: studioMotion()));
    }, act: (t, r) => _part(t, p)),
    Case('功能-$p-没连上', tab: HomeTab.play, scene: 'offline', act: (t, r) => _part(t, p)),
  ],
  Case('功能-要登录', tab: HomeTab.play, scene: 'login', prefs: _pins),
  Case('功能-没连上', tab: HomeTab.play, scene: 'offline', prefs: _pins),
  Case('功能-只连了蓝牙', tab: HomeTab.play, scene: 'wifi'),
];

final _manage = <Case>[
  Case('全部动作-没读到主程序', scene: 'standing', page: () => const FuncManagePage(), tweak: (r) {
    full(r);
    r.studio.knowns['/api/pad-keys'] = false;
    r.studio.replies['/api/models'] = {'ok': true, 'data': models(error: '主程序连接或回读失败，暂时无法确认运行配置')};
  }),
  Case('全部动作-都有', scene: 'standing', page: () => const FuncManagePage(), tweak: (r) {
    full(r);
    r.studio.replies['/api/models'] = {'ok': true, 'data': models()};
    r.studio.replies['/api/pad-keys'] = padKeysReply();
  }),
  Case('全部动作-报错', scene: 'standing', page: () => const FuncManagePage(), tweak: (r) {
    full(r);
    r.studio.replies['/api/models'] = StudioResponse(500, {'ok': false, 'error': '模型库无法读取：[Errno 13] Permission denied: /var/lib/microduck-studio/models/catalog.json'});
  }),
  Case('全部动作-没连上', scene: 'offline', page: () => const FuncManagePage()),
  Case('全部动作-登录', scene: 'login', page: () => const FuncManagePage()),
  for (final a in ['低头捡东西', '前滚翻', '右脚踢', '坐下 / 站起', '挥挥手跟大家打个招呼再转一圈', '导入的动作', '扭屁股', '电脑上加的动作'])
    Case('单个动作-$a', scene: 'standing', page: () => const FuncManagePage(), tweak: (r) {
      full(r);
      _walking(r);
      r.studio.replies['/api/models'] = {'ok': true, 'data': models()};
      r.studio.replies['/api/pad-keys'] = padKeysReply();
      setPad(r, pad(m: motion(skills: [
        {'name': 'ground_pick', 'ok': false, 'why': '正在做「前滚翻」，等它做完'},
      ])));
      r.busy.add('坐下 / 站起');
    }, act: (t, r) => _openAct(t, a)),
  Case('单个动作-还没走起来', scene: 'standing', page: () => const FuncManagePage(), tweak: (r) {
    full(r);
    r.studio.replies['/api/models'] = {'ok': true, 'data': models()};
    r.studio.replies['/api/pad-keys'] = padKeysReply();
    setPad(r, pad(m: motion(skills: [
      {'name': 'ground_pick', 'ok': false, 'why': driveWhy},
    ])));
  }, act: (t, r) => _openAct(t, '低头捡东西')),
];

final _plays = <Case>[
  Case('玩法-全开', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = {'ok': true, 'data': play(on: true)};
    setPad(r, pad(m: motion(follow: true, chorale: true, accept: true, followInfo: {'camera': '摄像头被别的程序占着，等它放开：v4l2 /dev/video0 busy (mediad)', 'target': 'person'}, choraleInfo: {'listening': true, 'joining': false, 'part': 'soprano', 'voices': 4})));
  }),
  Case('玩法-全关', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = {'ok': true, 'data': play()};
    setPad(r, pad(m: motion()));
  }),
  Case('玩法-改了还没存', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = {'ok': true, 'data': play(live: false)};
    setPad(r, pad(m: motion()));
  }, act: (t, r) async {
    await tapOn(t, tx('都追'));
    await tapOn(t, tx('只跟人'));
  }),
  Case('玩法-详细信息', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = {'ok': true, 'data': play(on: true)};
    setPad(r, pad(m: motion(follow: true, followInfo: {'camera': 'looking at 2 Hz', 'target': 'person'})));
  }, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('玩法-没装玩法组件', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = {'ok': true, 'data': play(features: false, live: false)};
    setPad(r, pad(m: motion(features: false)));
  }),
  Case('玩法-手写设置', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = {'ok': true, 'data': play(custom: {'follow', 'laser'}, unread: true)};
  }),
  Case('玩法-配置读不了', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = {'ok': true, 'data': play(configError: '读不了主程序配置（TOMLDecodeError: Expected "=" after a key in a key/value pair (at line 42, column 11)）')};
  }),
  Case('玩法-没读到', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = StudioResponse(500, {'ok': false, 'error': 'timed out'});
  }),
  Case('玩法-太旧', scene: 'standing', page: () => const PlayPage(), tweak: (r) {
    r.studio.replies['/api/play'] = StudioResponse(500, {'ok': false, 'error': 'Not Found'});
    r.studio.knowns['/api/play'] = false;
  }),
  Case('玩法-没连上', scene: 'offline', page: () => const PlayPage(), tweak: (r) => r.ip = null),
  Case('玩法-登录', scene: 'login', page: () => const PlayPage()),
];

final _stunts = <Case>[
  Case('倒立-能做', scene: 'standing', page: () => const StuntsPage(), tweak: (r) {
    _stunt(r);
    _walking(r);
    setPad(r, pad(m: motion()));
  }),
  Case('倒立-现在不能跳', scene: 'standing', page: () => const StuntsPage(), tweak: (r) {
    r.studio.replies['/api/more-motions'] = {'ok': true, 'data': {'available': true, 'reason': null, 'running': null}};
    r.studio.replies['/api/models'] = {'ok': true, 'data': models()};
    _walking(r);
    setPad(r, pad(m: motion(skills: [
      {'name': 'hop_stable', 'ok': false, 'why': '要在走路模型上原地站着才能跳（现在是 ground_pick:phase2）'},
      {'name': 'handstand', 'ok': false, 'why': '先把鸭子抱起来倒过来拿稳（头朝下），再开始倒立'},
    ])));
    r.busy.add('跳跃');
  }),
  Case('倒立-都没装', scene: 'standing', page: () => const StuntsPage(), tweak: (r) {
    _stunt(r, hand: 'none');
    (r.studio.replies['/api/models'] as Map)['data'] = models(handstand: 'none', hop: 'none');
    r.studio.state!['posture'] = 'limp';
  }),
  Case('倒立-一个没装好', scene: 'standing', page: () => const StuntsPage(), tweak: (r) {
    r.studio.replies['/api/more-motions'] = {'ok': true, 'data': {'available': true, 'reason': null, 'running': 'handstand'}};
    r.studio.replies['/api/models'] = {'ok': true, 'data': models(handstand: 'none', hop: 'failed')};
  }),
  Case('倒立-没装玩法组件', scene: 'standing', page: () => const StuntsPage(), tweak: (r) {
    r.studio.replies['/api/more-motions'] = {'ok': true, 'data': {'available': false, 'reason': strictWhy, 'running': null}};
    r.studio.replies['/api/models'] = {'ok': true, 'data': models(dropStunts: true)};
  }),
  Case('倒立-动作被删了', scene: 'standing', page: () => const StuntsPage(), tweak: (r) {
    _stunt(r);
    (r.studio.replies['/api/models'] as Map)['data'] = models(dropStunts: true);
  }),
  Case('倒立-太旧', scene: 'standing', page: () => const StuntsPage(), tweak: (r) {
    r.studio.replies['/api/more-motions'] = StudioResponse(500, {'ok': false, 'error': 'Not Found'});
    r.studio.knowns['/api/more-motions'] = false;
  }),
  Case('倒立-没连上', scene: 'offline', page: () => const StuntsPage()),
  Case('倒立-登录', scene: 'login', page: () => const StuntsPage()),
];

Case _rec(String n, Map<String, dynamic> ms, {bool walk = true}) => Case(
  '录动作-$n',
  scene: 'standing',
  page: () => const FuncRecordPage(),
  tweak: (r) {
    if (walk) _walking(r);
    setPad(r, pad(m: motion(), ms: ms));
  },
);

final _records = <Case>[
  _rec('能录', studioMotion(clips: 4)),
  _rec('还没走起来', studioMotion(clips: 2, recordWhy: driveWhy), walk: false),
  _rec('20段', studioMotion(clips: 20, last: '已达到 60 秒上限，尚未保存；当前坐站仍会完成，后续动作已取消', warn: '有 3 段动作记录损坏或格式不合法，已略过；其他记录可用', posture: '坐站执行结果未知（主程序没有确认）：已取消后续动作，不会重试切换')),
  _rec('手柄连着', studioMotion(clips: 0, recordWhy: '实体手柄连着或状态读不出：先关闭实体手柄（Xbox Wireless Controller）', error: '保存失败：[Errno 28] No space left on device: /var/lib/microduck-studio/motion-recordings/')),
  _rec('刚踢过腿', studioMotion(clips: 1, recordWhy: '上个模型技能没有可验证的完成状态：先手动停下策略、再重新开始走，等新鲜回读确认准备好')),
  _rec('正在录', studioMotion(state: 'recording', mine: true, elapsed: 42.3, clips: 3)),
  _rec('录制暂停', studioMotion(state: 'record_paused', mine: true, elapsed: 59.9, clips: 3)),
  _rec('别人在录', studioMotion(state: 'recording', mine: false, elapsed: 42.3, clips: 3, by: '电脑 Chrome 192.168.1.105（书房那台）')),
  _rec('草稿', studioMotion(state: 'draft', mine: true, clips: 4, draft: {'duration_s': 60.0, 'events': 512, 'reason': '已达到 60 秒上限；当前坐站仍会完成，后续动作已取消'})),
  _rec('录到一半停了', studioMotion(state: 'draft', mine: true, clips: 1, draft: {'duration_s': 12.4, 'events': 90, 'reason': '页面超过 500 毫秒没有动作心跳'})),
  _rec('别人的草稿', studioMotion(state: 'draft', mine: false, clips: 4, draft: {'duration_s': 8.4, 'events': 12, 'reason': '录制结束，尚未保存'})),
  _rec('播放', studioMotion(state: 'playing', mine: true, elapsed: 12.4, duration: 58.5, loop: 3, loops: 5, clips: 4)),
  _rec('播放暂停', studioMotion(state: 'play_paused', mine: true, elapsed: 12.4, duration: 58.5, loop: 1, loops: 1, clips: 4)),
  _rec('灵动开着', studioMotion(state: 'idle_motion', mine: true, clips: 1)),
  _rec('随乐律动开着', studioMotion(state: 'idle_motion', mine: true, idleKind: 'music', clips: 1)),
  Case('录动作-太旧', scene: 'standing', page: () => const FuncRecordPage(), tweak: (r) => setPad(r, pad(m: motion()))),
  Case('录动作-没连上', scene: 'offline', page: () => const FuncRecordPage()),
  Case('录动作-登录', scene: 'login', page: () => const FuncRecordPage()),
];
