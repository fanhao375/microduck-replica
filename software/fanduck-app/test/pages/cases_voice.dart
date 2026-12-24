// 语音、AI 设置
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/me_ai.dart';
import 'package:fanduck/ui/voice_brain.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'case.dart';
import 'data.dart' hide aiView;
import 'data.dart' as d show aiView;
import 'data_play.dart' hide play, models;

List<Case> voiceCases() => [..._voice, ..._chat, ..._ai];

// ---------------------------------------------------------------- 对它说

const _long = '你好呀，今天我想让你先站起来，再往前走两步，然后点点头跟客人打个招呼，最后跳一段开心的舞好不好？';

Future<void> _type(WidgetTester t, String s) async {
  await t.enterText(find.byType(TextField).last, s);
  await t.pump();
  await tapOn(t, tx('发送'), waits: 8);
  // 等口令做完：里面有一步（StreamSubscription.cancel）在测试的假时间里走不动
  await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
  FocusManager.instance.primaryFocus?.unfocus();
  await t.pump();
}

final _voice = <Case>[
  Case('语音-正常', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
  }),
  Case('语音-在听', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(listening: true, last: {'command': 'nod', 'accepted': true, 'age': 1.0, 'seq': 3}), m: motion(), ms: studioMotion()));
  }),
  Case('语音-它没做', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(listening: true, last: {'command': 'ground_pick', 'accepted': false, 'age': 2.0, 'seq': 4, 'reason': 'robot must be upright and homed with torque confirmed'}), m: motion(), ms: studioMotion()));
  }),
  Case('语音-叫它走', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(listening: true, last: {'command': 'walk', 'accepted': false, 'age': 2.0, 'seq': 5, 'reason': '板载语音不能控制步进，请用手机麦克风或手柄。'}), m: motion(), ms: studioMotion()));
  }),
  Case('语音-录音断了', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(error: '录音已中断，请重试自测或重新开启监听；蓝牙耳机需保持佩戴和连接'), m: motion(), ms: studioMotion()));
  }),
  Case('语音-在听音乐+报错', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(listening: true, music: true, denoise: 'moderate', error: '蓝牙收音中断，正在重试（1/3）'), m: motion(), ms: studioMotion()));
  }, act: (t, r) => tapOn(t, tx('语音设置'))),
  Case('语音-设置展开', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
  }, act: (t, r) => tapOn(t, tx('语音设置'))),
  Case('语音-没改成', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
    r.studio.onCmd = (n, a) async => throw QError('timeout');
  }, act: (t, r) async {
    await tapOn(t, tx('语音设置'));
    await tapOn(t, find.byType(Switch).first, waits: 8);
  }),
  Case('语音-麦克风点不开', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
    r.studio.onCmd = (n, a) async => throw QError('timeout');
  }, act: (t, r) => tapOn(t, find.byIcon(Icons.mic_none), last: false, waits: 8)),
  Case('语音-没准备好', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(available: false, why: '连接不到语音服务，请检查 duck-echo'), m: motion(), ms: studioMotion()));
  }),
  Case('语音-刚开机', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(voiceReady: false), m: motion(), ms: studioMotion()));
  }),
  Case('语音-老软件', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = false;
    setPad(r, pad(a: audio(echo: null, denoise: null), m: motion(), ms: studioMotion()));
  }, act: (t, r) => tapOn(t, tx('语音设置'))),
  Case('语音-更老的软件', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = false;
    setPad(r, pad(m: motion(), ms: studioMotion())..remove('audio'));
  }),
  Case('语音-没收到快照', tab: HomeTab.voice, tweak: (r) {
    r.studio.lastFrameAt['hello'] = DateTime.now().subtract(const Duration(seconds: 20));
  }),
  Case('语音-要登录', tab: HomeTab.voice, scene: 'login'),
  Case('语音-没连上', tab: HomeTab.voice, scene: 'offline'),
  Case('语音-只连了蓝牙', tab: HomeTab.voice, tweak: mismatch),
  Case('语音-按住说', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    r.recording = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
  }),
  Case('语音-没听清', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
  }, act: (t, r) async {
    brainOf(r).heardNote('', '没听清，再说一次');
    await settle(t);
  }),
  Case('语音-听不懂的长话', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
  }, act: (t, r) => _type(t, _long)),
  Case('语音-站起来走两步', tab: HomeTab.voice, scene: 'sitting', tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
  }, act: (t, r) => _type(t, '站起来走两步')),
  Case('语音-正在做', tab: HomeTab.voice, tweak: (r) {
    r.studio.knowns['/api/asr'] = true;
    setPad(r, pad(a: audio(), m: motion(), ms: studioMotion()));
  }, act: (t, r) async {
    final b = brainOf(r);
    b.heardNote('坐下', '');
    b.audioBusy = true;
    b.cmdBusy = true;
    r.changed();
    await settle(t);
  }),
  Case('语音-前滚翻先问', tab: HomeTab.voice, modal: 'sheet', act: (t, r) => tapOn(t, tx('前滚翻'))),
  Case('语音-卸力先问', tab: HomeTab.voice, modal: 'sheet', act: (t, r) => _type(t, '卸力')),
];

// ---------------------------------------------------------------- 文字对话

const _said = [
  ChatMsg(true, '你好呀'),
  ChatMsg(false, '你好呀！见到你真开心～', src: 'offline'),
  ChatMsg(true, _long),
  ChatMsg(false, '好的！我先站起来，再往前走两步，然后点点头跟客人打个招呼。\n\n1. 站起来\n2. 走两步\n3. 点头\n\n说明书：https://github.com/apirrone/Open_Duck_Mini/blob/v2/docs/assembly_guide.md?plain=1#L120-L180',
      src: 'ai', note: '没动：上一个动作还没做完\n没念出来，去电脑版看看朗读的 Key'),
  ChatMsg(true, 'Supercalifragilisticexpialidocious_and_a_very_long_word_without_spaces_0123456789'),
  ChatMsg(false, 'AI 没回应，等一会儿再试', src: 'err'),
  ChatMsg(true, '跳一段开心的舞'),
  ChatMsg(false, '这句没发，AI 可能会让它动。要聊天，先关掉「AI 自己决定动作」。', src: 'err', button: '去关'),
];

Future<void> _toChat(WidgetTester t, FakeRobot r, {bool busy = false, List<ChatMsg> history = _said}) async {
  final b = brainOf(r);
  b.chat.addAll(history);
  b.chatBusy = busy;
  await t.tap(find.text('文字对话'));
  await settle(t);
  await settle(t);
}

/// 真的说几句
Future<void> _chatting(WidgetTester t, FakeRobot r, List<String> say) async {
  await _toChat(t, r, history: const []);
  for (final s in say) {
    await _type(t, s);
  }
  await settle(t);
}

final _chat = <Case>[
  Case('聊天刚打开', tab: HomeTab.voice, tweak: (r) => r.aiView = aiView(current: null, conns: []), act: (t, r) => _toChat(t, r, history: const [])),
  Case('聊天没接AI', tab: HomeTab.voice, tweak: (r) {
    r.aiView = aiView(current: null, conns: []);
    r.studio.onCmd = (n, a) async => a?['op'] == 'action_hold' ? {'running': null} : <String, dynamic>{};
  }, act: (t, r) => _chatting(t, r, ['你好呀', '站起来', '点点头', '叫一声', '你会跳舞吗', '你看见什么了', '你叫什么名字', '今天天气好吗', '你站一站再走一走'])),
  Case('聊天没做成', tab: HomeTab.voice, tweak: (r) {
    r.aiView = aiView(current: null, conns: []);
    r.studio.onCmd = (n, a) async => throw QError('refused', '坐站尚未稳定或姿态不明确，不能切换');
  }, act: (t, r) => _chatting(t, r, ['点头'])),
  Case('聊天接了AI', tab: HomeTab.voice, tweak: (r) {
    r.aiView = aiView(conns: [conn('c1', '豆包')]);
    r.studio.replies['/api/ai'] = (dynamic j) => {'ok': true, ...r.aiView!, if (j != null) 'text': '我是一只会走路的小鸭子，今天想玩什么？'};
  }, act: (t, r) => _chatting(t, r, ['你是谁'])),
  Case('聊天AI全开', tab: HomeTab.voice, tweak: (r) => r.aiView = aiView(tools: true, tts: true), act: (t, r) => _toChat(t, r, busy: true)),
  Case('聊天没选用', tab: HomeTab.voice, tweak: (r) => r.aiView = aiView(current: null), act: (t, r) => _toChat(t, r)),
  Case('聊天没填完整', tab: HomeTab.voice, tweak: (r) => r.aiView = aiView(conns: [conn('c1', '豆包', ready: false, missing: ['model', 'api_key'])]), act: (t, r) => _toChat(t, r)),
  Case('聊天关了AI', tab: HomeTab.voice, prefs: const {'ai.chat': false}, tweak: (r) => r.aiView = aiView(), act: (t, r) => _toChat(t, r, history: const [])),
  Case('聊天只聊不动', tab: HomeTab.voice, prefs: const {'ai.ctrl': false}, tweak: (r) {
    r.aiView = aiView(tools: true);
    r.studio.replies['/api/ai'] = (dynamic j) => {'ok': true, ...r.aiView!};
  }, act: (t, r) => _chatting(t, r, ['站起来'])),
  Case('聊天读不出', tab: HomeTab.voice, tweak: (r) => r.studio.replies['/api/ai'] = StudioResponse(500, {'ok': false, 'error': 'AI 配置无法读取，原文件已保留；请检查私有配置文件'}), act: (t, r) => _toChat(t, r)),
  // 用不了 AI 也要进得去 AI 设置：里面有三个开关存在手机上
  for (final (n, chat) in [('聊天没设密码', true), ('聊天没设密码又关了AI', false)])
    Case(n, tab: HomeTab.voice, prefs: {'ai.chat': chat}, tweak: (r) {
      r.studio.state!['auth'] = {'has_password': false};
    }, act: (t, r) => _toChat(t, r, history: const [])),
  Case('聊天要登录', tab: HomeTab.voice, scene: 'login', act: (t, r) => _toChat(t, r)),
  Case('聊天没连上', tab: HomeTab.voice, scene: 'offline', act: (t, r) => _toChat(t, r, history: const [])),
];

// ---------------------------------------------------------------- AI 设置

Widget _aiPage() => const MeAiPage();

/// 在第 at 个框里打字。打完收起键盘，不然光标下面的小把手也被当成键量进去
Future<void> _fillIn(WidgetTester t, int at, String s) async {
  await t.enterText(find.byType(TextField).at(at), s);
  FocusManager.instance.primaryFocus?.unfocus();
  await t.pump();
}

/// 存着这几个；保存、选用、测试、删除照 ai_connections.py 回
void Function(FakeRobot) _saved(List<Map<String, dynamic>> conns, {String? current, bool? tools = false, bool? tts, String? testError}) => (r) {
  fullRobot(r);
  var list = conns, cur = current;
  Map<String, dynamic> view() => {'ok': true, ...aiView(current: cur, conns: list, tools: tools, tts: tts)};
  r.studio.replies['/api/ai'] = (dynamic j) {
    if (j is! Map) return view();
    switch (j['op']) {
      case 'save':
        final c = j['connection'] as Map;
        final id = c['id'] ?? 'new';
        final was = list.where((x) => x['id'] == id).firstOrNull;
        final key = c['api_key'] != '' || was?['key_configured'] == true;
        final miss = [if (c['model'] == '') 'model', if (!key) 'api_key'];
        list = [
          for (final x in list) if (x['id'] != id) x,
          {...c.cast<String, dynamic>()..remove('api_key'), 'id': id, 'revision': 1, 'key_configured': key, 'missing': miss, 'ready': miss.isEmpty},
        ];
        return {...view(), 'saved_id': id};
      case 'select':
        cur = j['id'] as String?;
      case 'delete':
        list = [for (final x in list) if (x['id'] != j['id']) x];
        if (cur == j['id']) cur = null;
      case 'test':
        return testError == null
            ? {'ok': true, 'text': '连接成功'}
            : StudioResponse(502, {'ok': false, 'code': 'auth', 'error': testError});
    }
    return view();
  };
};

final _ark = {...conn('c1', '豆包', ready: false, missing: ['model', 'api_key']), 'provider': 'doubao_ark', 'base_url': 'https://ark.cn-beijing.volces.com/api/v3', 'model': ''};

final _ai = <Case>[
  Case('AI-没有', page: _aiPage, tweak: _saved([])),
  Case('AI-没有-豆包', page: _aiPage, tweak: _saved([]), act: (t, r) => tapOn(t, tx('豆包'))),
  Case('AI-存好了', page: _aiPage, tweak: _saved([]), act: (t, r) async {
    await _fillIn(t, 0, 'sk-0123456789');
    await tapOn(t, tx('保存'), waits: 8);
  }),
  Case('AI-一个', page: _aiPage, tweak: _saved([conn('c1', '豆包')], current: 'c1', tts: true)),
  Case('AI-改', page: _aiPage, tweak: _saved([conn('c1', 'DeepSeek')], current: 'c1'), act: (t, r) => tapOn(t, tx('改 Key、测试、删除'))),
  Case('AI-更多设置', page: _aiPage, tweak: _saved([conn('c1', 'DeepSeek')], current: 'c1'), act: (t, r) async {
    await tapOn(t, tx('改 Key、测试、删除'));
    await tapOn(t, tx('更多设置'));
    await _fillIn(t, 2, 'https://openrouter.ai/api/v1');
  }),
  Case('AI-测试没过', page: _aiPage, tweak: _saved([conn('c1', 'DeepSeek')], current: 'c1', testError: 'API Key 无效或尚未开通'), act: (t, r) async {
    await tapOn(t, tx('改 Key、测试、删除'));
    await tapOn(t, tx('测试'), waits: 8);
  }),
  Case('AI-测试过了', page: _aiPage, tweak: _saved([conn('c1', 'DeepSeek')], current: 'c1'), act: (t, r) async {
    await tapOn(t, tx('改 Key、测试、删除'));
    await tapOn(t, tx('测试'), waits: 8);
  }),
  Case('AI-缺东西', page: _aiPage, tweak: _saved([_ark], current: 'c1')),
  Case('AI-还差一样', page: _aiPage, tweak: _saved([_ark], current: 'c1'), act: (t, r) async {
    await _fillIn(t, 0, '0123456789');
    await tapOn(t, tx('保存'), waits: 8);
  }),
  Case('AI-加一个', page: _aiPage, tweak: _saved([conn('c1', 'DeepSeek')], current: 'c1'), act: (t, r) async {
    await tapOn(t, tx('用哪个 AI'), waits: 6);
    await tapOn(t, tx('＋ 加一个'), waits: 6);
  }),
  Case('AI-又存一个', page: _aiPage, tweak: _saved([conn('c1', 'DeepSeek')], current: 'c1'), act: (t, r) async {
    await tapOn(t, tx('用哪个 AI'), waits: 6);
    await tapOn(t, tx('＋ 加一个'), waits: 6);
    await _fillIn(t, 0, 'sk-0123456789');
    await tapOn(t, tx('保存'), waits: 8);
  }),
  Case('AI-没选用', page: _aiPage, tweak: _saved([conn('c1', '豆包'), conn('c2', 'DeepSeek')])),
  Case('AI-十个', page: _aiPage, tweak: fullRobot),
  Case('AI-软件旧', page: _aiPage, tweak: _saved([conn('c1', 'DeepSeek')], current: 'c1', tools: null)),
  Case('AI-读不到', page: _aiPage, tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/ai'] = StudioResponse(503, {'ok': false, 'error': 'AI 配置无法读取，原文件已保留；请检查私有配置文件'});
  }),
  Case('AI-要登录', page: _aiPage, tweak: login),
  Case('AI-挑一个', page: _aiPage, tweak: _saved([conn('c1', '豆包'), conn('c2', 'DeepSeek'), conn('c3', '公司的', ready: false, missing: ['api_key'])], current: 'c1'),
      modal: 'sheet', act: (t, r) => tapOn(t, tx('用哪个 AI'))),
  Case('AI-挑一个-满了', page: _aiPage, tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, tx('用哪个 AI'))),
  Case('AI-删除先问', page: _aiPage, tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/ai'] = d.aiView(n: 2);
  }, modal: 'sheet', act: (t, r) async {
    await tapOn(t, tx('改 Key、测试、删除'));
    await tapOn(t, tx('删除'));
  }),
  Case('AI-自己动先问', page: _aiPage, tweak: _saved([conn('c1', '豆包')], current: 'c1'), modal: 'sheet', act: (t, r) async {
    final f = find.descendant(of: find.ancestor(of: tx('AI 自己决定动作'), matching: find.byType(InkWell)), matching: find.byType(Switch));
    await tapOn(t, tx('AI 自己决定动作'));
    await tapOn(t, f);
  }),
];
