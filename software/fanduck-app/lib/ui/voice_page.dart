import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'ducks.dart';
import 'me_ai.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'me_update.dart';
import 'theme.dart';
import 'voice_brain.dart';
import 'widgets.dart';

/// C4 语音：
/// 「对它说」= 点一下开它自己的麦克风（Studio pad.op audio）、手机按住说话（/api/asr）、点口令、打字；
/// 「文字对话」= 接了 AI 走 Studio /api/ai，没接就按关键词回几句。
class VoicePage extends StatefulWidget {
  const VoicePage({super.key});
  @override
  State<VoicePage> createState() => _VoicePageState();
}

class _VoicePageState extends State<VoicePage> {
  int _mode = 0;
  bool _asrBusy = false;

  /// 「语音设置」展开着
  bool _more = false;
  final _moreKey = GlobalKey();
  final _cmdText = TextEditingController();
  final _chatText = TextEditingController();
  final _scroll = ScrollController();
  late final VoiceBrain _brain;
  int _chatLen = 0;
  /// 聊天那一块有多高：键盘出来、横过来都会变
  double _chatH = 0;

  static const _quick = ['你好呀', '站起来', '点点头', '叫一声'];
  static const _denoise = ['off', 'low', 'moderate', 'high', 'very-high'];

  @override
  void initState() {
    super.initState();
    _brain = brainOf(RobotScope.read(context));
    _brain.audioErr = null; // 上次在这一页没改成的，不再提
    _brain.addListener(_onBrain);
    _chatLen = _brain.chat.length;
  }

  @override
  void dispose() {
    _brain.removeListener(_onBrain);
    // 按着「按住说话」时离开这一页：麦克风也关掉
    _brain.robot.cancelRecording();
    _cmdText.dispose();
    _chatText.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _onBrain() {
    if (!mounted) return;
    setState(() {});
    if (_brain.chatBusy) _toEnd();
  }

  /// 滚到对话最下面
  void _toEnd() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_scroll.hasClients) return;
      _scroll.animateTo(
        _scroll.position.maxScrollExtent,
        duration: const Duration(milliseconds: 200),
        curve: Curves.easeOut,
      );
    });
  }

  /// 展开「语音设置」，把里面的几行滚到看得见的地方
  void _toggleMore() {
    setState(() => _more = !_more);
    if (!_more) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final c = _moreKey.currentContext;
      if (c != null) Scrollable.ensureVisible(c, alignment: 0.1, duration: const Duration(milliseconds: 200));
    });
  }

  /// 手机按住说话松手：录音发给它识别，认出来的字当口令发
  Future<void> _release() async {
    final r = RobotScope.read(context), no = r.duckNo;
    final pcm = await r.stopRecording();
    if (pcm == null || !mounted) return;
    setState(() => _asrBusy = true);
    try {
      final t = await r.asr(pcm);
      if (!mounted || no != r.duckNo) return; // 认的时候换了一只：这句不是说给新的这只的
      if (t.isEmpty) {
        _brain.heardNote('', '没听清，再说一次');
      } else {
        await _brain.hear(context, t);
      }
    } catch (e) {
      if (no == r.duckNo) _brain.heardNote('', describe(e));
    } finally {
      if (mounted) setState(() => _asrBusy = false);
    }
  }

  void _sendCmd() {
    final t = _cmdText.text;
    if (t.trim().isEmpty || _brain.cmdBusy) return;
    _cmdText.clear();
    FocusScope.of(context).unfocus(); // 收起键盘，结果在上面的「刚刚听到」里
    _brain.hear(context, t);
  }

  void _say(String t) {
    if (t.trim().isEmpty || _brain.chatBusy) return;
    _chatText.clear();
    _brain.say(context, t);
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    _brain.ensureAi();
    return Container(
      decoration: const BoxDecoration(gradient: Q.pageGradient),
      child: SafeArea(
        bottom: false,
        child: LayoutBuilder(
          builder: (context, box) {
            // 横着打字时键盘占了一多半：标题和快捷短句先收起来，把输入框让出来
            final tight = box.maxHeight < 300;
            final seg = SegBar(
              labels: const ['对它说', '文字对话'],
              selected: _mode,
              expand: false,
              height: 38,
              onTap: (i) {
                setState(() => _mode = i);
                if (i == 1) _toEnd();
              },
            );
            return Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                  child: tight
                      ? Row(
                          children: [
                            Expanded(
                              child: FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: seg),
                            ),
                            const SizedBox(width: 8),
                            const DuckTag(),
                            const SizedBox(width: 8),
                            const RelaxButton(),
                          ],
                        )
                      : Column(
                          children: [const TabHead('语音'), const SizedBox(height: 12), Center(child: seg)],
                        ),
                ),
                Expanded(child: _mode == 0 ? _voiceTab(r) : _chatTab(r, box.maxHeight)),
              ],
            );
          },
        ),
      ),
    );
  }

  // ==========================================================================
  // 对它说

  Widget _voiceTab(Robot r) {
    final b = _brain;
    final a = b.audio;
    final blocker = studioBlocker(context);
    // 软件旧、还没有的：最上面合起来说一次，下面的键只变灰
    final old = switch ((r.studioReady && a == null && r.padSnapshot != null, r.studioReady && r.studio.hasAsr == false)) {
      (true, true) => '更新软件后，才能跟它说话',
      (true, false) => '更新软件后，它才听得见你说话',
      (false, true) => '「按住说话」更新软件后才有',
      _ => null,
    };

    return ListView(
      padding: EdgeInsets.fromLTRB(16, 4, 16, MediaQuery.paddingOf(context).bottom + 20), // 底栏的真实高度（带系统导航条）在 bottom padding 里
      children: [
        ?blocker,
        if (blocker == null && old != null) fixBar(old, '去更新', () => push(context, const UpdatePage())),
        const SizedBox(height: 10),
        _mics(r, a),
        ?_heard(r, a),
        const SectionTitle('它听得懂这些，点一下也行'),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final c in heardCommands)
              ActionChip(
                label: Text(c, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w500)),
                onPressed: b.cmdBusy || !r.anyLink ? null : () => b.hear(context, c),
                backgroundColor: Q.card,
                shape: const StadiumBorder(side: BorderSide(color: Q.line)),
              ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: Semantics(
                label: '打字发口令',
                child: TextField(
                  controller: _cmdText,
                  textInputAction: TextInputAction.send,
                  onSubmitted: (_) => _sendCmd(),
                  // 打字认得的比它自己的麦克风多几句（深蹲、抖一抖、踢腿、张嘴、卸力）：举一个上面没有的
                  decoration: const InputDecoration(hintText: '打字也行，比如深蹲'),
                ),
              ),
            ),
            const SizedBox(width: 8),
            QButton.dark('发送', height: 48, expand: false, busy: b.cmdBusy, onTap: r.anyLink ? _sendCmd : null),
          ],
        ),
        const SizedBox(height: 18),
        QGroup([
          QRow(
            title: '语音设置',
            trailing: Icon(_more ? Icons.expand_less : Icons.expand_more, color: Q.ink3),
            onTap: _toggleMore,
          ),
          if (_more) ..._settings(a),
        ], key: _moreKey),
      ],
    );
  }

  /// 两个麦克风放在一张卡里：大的是它的，点一下就听；小的是手机的，按住说
  Widget _mics(Robot r, Map<String, dynamic>? a) {
    final b = _brain;
    final avail = a?['available'] == true;
    final listening = avail && a?['listening'] == true;
    final music = avail && a?['music'] == true;

    // 它的麦克风出了什么事，只说一条
    String? warn;
    if (r.studioReady && a == null && r.padSnapshot == null) {
      // 连上几秒了还没收到手柄快照：多半是软件旧、不推
      final since = r.lastFrameAt['hello'];
      if (since != null && DateTime.now().difference(since) > const Duration(seconds: 5)) {
        warn = '还没读到它的麦克风。一直这样就更新软件。';
      }
    } else if (a != null && !avail) {
      warn = '它还没准备好，等几秒。一直这样就关机再开。';
    } else if (avail) {
      warn = _audioBad('listening') ?? (a?['error'] != null ? _micWhy('${a?['error']}') : null);
      if (warn == null && !music && a?['voice_ready'] == false) warn = '它还没准备好，等十几秒再说';
    }

    final asrCan = r.studioReady && r.studio.hasAsr == true;
    // 横过来高度不够：大话筒小一号，两个话筒一屏就看全
    final land = MediaQuery.orientationOf(context) == Orientation.landscape;
    final d = land ? 88.0 : 144.0;
    final big = Column(
        children: [
          Semantics(
            button: true,
            toggled: listening,
            label: '它的麦克风',
            child: GestureDetector(
              onTap: avail && !b.audioBusy ? () => b.setAudio('listening', !listening) : null,
              child: Opacity(
                opacity: avail ? 1 : 0.45,
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 150),
                  width: d,
                  height: d,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: listening ? Q.solid : Q.accent,
                    boxShadow: listening
                        ? [
                            BoxShadow(color: Q.bg, spreadRadius: d / 5),
                            BoxShadow(color: Q.accentSoft, spreadRadius: d / 10),
                          ]
                        : [
                            BoxShadow(
                              color: Q.accent.withValues(alpha: 0.35),
                              blurRadius: 24,
                              offset: const Offset(0, 10),
                            ),
                          ],
                  ),
                  child: b.audioBusy
                      ? const Center(child: CircularProgressIndicator(color: Colors.white))
                      : Icon(Icons.mic_none, color: Colors.white, size: d * 0.39),
                ),
              ),
            ),
          ),
          SizedBox(height: d / 4),
          Text(
            listening ? (music ? '它在听音乐' : '它在听') : '点一下，它开始听',
            style: tItem.copyWith(fontSize: 18),
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 4),
          Text(
            listening
                ? (music ? '这时不听口令。再点一下关掉。' : '说「站起来」试试。再点一下关掉。')
                : '对着它说，不用对着手机',
            style: tSmall.copyWith(fontSize: 13),
            textAlign: TextAlign.center,
          ),
          if (warn != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(warn, style: tSmall.copyWith(fontSize: 13, color: Q.warnInk), textAlign: TextAlign.center),
            ),
        ],
      );
    final small = Row(
            children: [
              Semantics(
                button: true,
                label: '按住对手机说话',
                child: GestureDetector(
                  onTapDown: asrCan && !_asrBusy ? (_) => r.startRecording() : null,
                  onTapUp: asrCan ? (_) => _release() : null,
                  // 手指滑开（列表抢走了这次按压）：丢掉这段录音，不当口令发
                  onTapCancel: asrCan
                      ? () {
                          final was = r.recording;
                          r.cancelRecording();
                          if (was) _brain.heardNote('', '手指滑开了，按住再说一次');
                        }
                      : null,
                  child: Opacity(
                    opacity: asrCan ? 1 : 0.45,
                    child: AnimatedContainer(
                      duration: const Duration(milliseconds: 150),
                      width: 72,
                      height: 72,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: r.recording ? Q.danger : Q.accent,
                      ),
                      child: _asrBusy
                          ? const Center(
                              child: SizedBox(
                                width: 24,
                                height: 24,
                                child: CircularProgressIndicator(strokeWidth: 2.4, color: Colors.white),
                              ),
                            )
                          : const Icon(Icons.mic_none, color: Colors.white, size: 32),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(r.recording ? '现在说' : '按住说话', style: tItem),
                    const SizedBox(height: 2),
                    Text(r.recording ? '说完松手' : '对着手机说，变红了再开口', style: tSmall.copyWith(fontSize: 13)),
                  ],
                ),
              ),
            ],
          );
    // 横过来：两个话筒并排，省下的高度给「刚刚听到」
    return QCard(
      padding: EdgeInsets.fromLTRB(16, land ? 20 : d / 4, 16, land ? 12 : 14),
      child: land
          ? Row(children: [Expanded(child: big), const SizedBox(width: 24), Expanded(child: small)])
          : Column(children: [big, const Divider(height: 28, thickness: 1, color: Q.line), small]),
    );
  }

  /// 刚才拨的是 [key]、没改成：为什么。写在那个开关旁边；后来又看到改成了，就不写
  String? _audioBad(String key) {
    final e = _brain.audioErr, a = _brain.audio;
    return e == null || a == null || e.$1 != key || a[key] == e.$2 ? null : e.$3;
  }

  /// 它的麦克风报的毛病 → 一句话。原话来自 duck-echo（audio_control.py、microphone_inputs.py、
  /// continuous_audio.py），标定页的「麦克风」里看得到
  static String? _micWhy(String raw) {
    if (raw.startsWith('music speech')) return null; // 听歌时答不了话，不影响跟着叫
    if (raw.contains('录音已中断')) return '录音断了${raw.contains('蓝牙') ? '。看看蓝牙耳机，再点一下。' : '，再点一下试试'}';
    if (raw.contains('正在重试')) return '蓝牙耳机断开了，正在重连';
    if (raw.contains('尚未配置')) return '蓝牙耳机还没配对';
    if (raw.contains('蓝牙')) return '蓝牙耳机没连上';
    return '它的麦克风没反应，关机再开试试';
  }

  /// 刚刚听到的一句：它自己的麦克风听到的（新版 Studio 的快照里才有 audio.last）和这一页发的，谁新显示谁
  Widget? _heard(Robot r, Map<String, dynamic>? a) {
    final b = _brain, mine = b.heardAt;
    // 「刚刚」= 半分钟以内。它自己听到的也是过 30 秒就不报了（duck-echo 的 audio_control.py）
    final now = mine != null && DateTime.now().difference(mine) < const Duration(seconds: 30);
    var heard = now ? b.heard : '', why = now ? b.did : '';
    var ok = b.heardOk, busy = b.cmdBusy;
    final last = a != null && a['available'] == true ? a['last'] : null;
    final padAt = r.lastFrameAt['pad'];
    if (last is Map && last['command'] is String && last['age'] is num && padAt != null) {
      final at = padAt.subtract(Duration(milliseconds: ((last['age'] as num) * 1000).round()));
      if (mine == null || at.isAfter(mine)) {
        heard = robotCmdName(last['command'] as String);
        ok = last['accepted'] is bool ? last['accepted'] as bool : null;
        why = ok == false ? robotCmdWhy(last['command'] as String, last['reason']) : '';
        busy = false;
      }
    }
    if (heard.isEmpty && why.isEmpty) return null;
    return Container(
      margin: const EdgeInsets.only(top: 12),
      constraints: const BoxConstraints(minHeight: 52),
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
      decoration: BoxDecoration(
        color: Q.card,
        borderRadius: BorderRadius.circular(26),
        border: Border.all(color: Q.line),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (heard.isNotEmpty)
            Row(
              children: [
                Expanded(
                  child: Text.rich(
                    TextSpan(
                      children: [
                        const TextSpan(text: '刚刚听到：', style: TextStyle(fontSize: 14, color: Q.inkm)),
                        TextSpan(text: heard, style: tItem.copyWith(fontSize: 15)),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                if (busy)
                  const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Q.ink2))
                else if (ok == true)
                  const Icon(Icons.check, size: 20, color: Q.ok, semanticLabel: '做了'),
              ],
            ),
          if (why.isNotEmpty)
            Padding(
              padding: EdgeInsets.only(top: heard.isEmpty ? 0 : 2),
              child: Text(why, style: tSmall.copyWith(fontSize: 13, color: ok == false ? Q.warnInk : null)),
            ),
        ],
      ),
    );
  }

  /// 「语音设置」展开以后的几行
  List<Widget> _settings(Map<String, dynamic>? a) {
    final b = _brain;
    final avail = a?['available'] == true;
    final can = avail && !b.audioBusy;
    final music = avail && a?['music'] == true;
    final echo = a?.containsKey('echo') == true, denoise = a?.containsKey('denoise') == true;
    // 软件旧、没有的几样合成一行
    final old = [if (avail && !echo) '复读', if (avail && !denoise) '降噪'];
    return [
      QRow(
        title: '听音乐',
        sub:
            _audioBad('music') ??
            (music && a?['listening'] != true ? '它没在听，先点上面的麦克风' : '放歌时它跟着叫，这时不听口令'),
        subColor: _audioBad('music') == null ? null : Q.warnInk,
        trailing: Switch(value: music, onChanged: can ? (v) => b.setAudio('music', v) : null),
      ),
      if (!avail || echo)
        QRow(
          title: '复读',
          sub: _audioBad('echo') ?? '听不懂的话，学你说一遍',
          subColor: _audioBad('echo') == null ? null : Q.warnInk,
          trailing: Switch(value: avail && a?['echo'] == true, onChanged: can ? (v) => b.setAudio('echo', v) : null),
        ),
      if (!avail || denoise)
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 14),
          child: Column(
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.baseline,
                textBaseline: TextBaseline.alphabetic,
                children: [
                  const Text('降噪', style: tItem),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      _audioBad('denoise') ?? '吵的地方调高一点',
                      style: tSmall.copyWith(color: _audioBad('denoise') == null ? null : Q.warnInk),
                      textAlign: TextAlign.end,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              SegBar(
                labels: const ['关', '低', '中', '高', '最高'],
                selected: _denoise.contains(a?['denoise']) ? _denoise.indexOf(a?['denoise'] as String) : null,
                onTap: can ? (i) => b.setAudio('denoise', _denoise[i]) : null,
              ),
            ],
          ),
        ),
      if (old.isNotEmpty)
        QRow(title: old.join('、'), sub: '更新软件后才有', onTap: () => push(context, const UpdatePage())),
      QRow(title: '麦克风', onTap: () => openCalib(context, CalibTab.mic)),
      const Padding(
        padding: EdgeInsets.fromLTRB(16, 12, 16, 14),
        child: Align(alignment: Alignment.centerLeft, child: Text('说的话只由它自己识别，不上传', style: tSmall)),
      ),
    ];
  }

  // ==========================================================================
  // 文字对话

  Future<void> _toAi() => push(context, const MeAiPage());

  /// 聊天最上面一条：现在用哪个 AI。只有这一个地方能进 AI 设置
  /// [off]：现在用不了 AI，原因写在它上面那一条
  Widget _aiBar(Robot r, {required bool off}) {
    final b = _brain;
    final cur = r.aiCurrent;
    final loading = !off && b.chatOn && r.aiView == null && b.aiLoadErr == null;
    final String text;
    var go = '';
    if (!b.chatOn) {
      text = '「对话和聊天」关着，只会简单聊几句';
      go = '去打开';
    } else if (off) {
      text = '现在只会简单聊几句';
      go = 'AI 设置';
    } else if (loading) {
      text = 'AI';
    } else if (r.aiView == null) {
      text = 'AI 设置没读出来';
      go = '去看看';
    } else if (cur == null && b.connections.isEmpty) {
      text = '没接 AI，只会简单聊几句';
      go = '去设置';
    } else if (cur == null) {
      text = '还没选用哪个 AI';
      go = '去选';
    } else if (cur['ready'] != true) {
      text = 'AI ${missingText(cur['missing'])}，先用不了';
      go = '去补上';
    } else {
      text = 'AI：${cur['name']}';
    }
    return QCard(
      padding: const EdgeInsets.fromLTRB(16, 12, 10, 12),
      onTap: _toAi,
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(text, style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600, color: Q.ink)),
                if (b.aiUsable && b.aiToolsOn == true)
                  Padding(
                    padding: const EdgeInsets.only(top: 3),
                    child: Text('AI 会自己让它动，先放在空地上', style: tSmall.copyWith(color: Q.accentInk)),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          if (loading)
            const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Q.ink2))
          else if (go.isNotEmpty)
            Text(go, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: Q.accentInk)),
          const Icon(Icons.chevron_right, color: Q.ink3),
        ],
      ),
    );
  }

  Widget _chatTab(Robot r, double height) {
    final b = _brain;
    final bottom = MediaQuery.paddingOf(context).bottom;
    final tight = height < 300;
    // 固定在最上面，聊多了也看得见「AI 会自己让它动」。横屏矮，跟着聊天一起滚
    final pinned = height >= 420;
    // 用不了 AI 的原因单独一条；「AI 设置」一直进得去：里面有三个开关存在手机上，没连上也能改
    final blk =
        studioBlocker(context) ??
        (webPasswordSet(r) == false
            ? fixBar('要先设登录密码，才能用 AI', '去设', () async {
                await push(context, const PasswordPage());
                _brain.ensureAi(force: true);
              })
            : null);
    final head = Column(
      children: [?blk, Padding(padding: const EdgeInsets.only(top: 10), child: _aiBar(r, off: blk != null))],
    );
    // 多了一条，换了一只，或者高矮变了：都滚到最后一句
    if (b.chat.length != _chatLen || height != _chatH) {
      _chatLen = b.chat.length;
      _chatH = height;
      _toEnd();
    }

    return Column(
      children: [
        if (pinned) Container(width: double.infinity, padding: const EdgeInsets.fromLTRB(16, 4, 16, 0), child: head),
        Expanded(
          child: ListView(
            controller: _scroll,
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
            children: [
              if (!pinned) head,
              // 在最前面，聊几句以后就滚上去了，不会误点
              if (b.chat.isNotEmpty)
                Center(
                  child: TextButton(
                    onPressed: b.chatBusy ? null : b.clearChat,
                    child: const Text('清空聊天', style: tLink),
                  ),
                ),
              // 开场白是 App 自己的一句，不发给 AI
              const ChatBubble(user: false, text: '你好呀！今天玩什么？'),
              for (final m in b.chat)
                ChatBubble(
                  user: m.user,
                  text: m.text,
                  note: m.note,
                  warn: !m.user && m.src == 'err',
                  button: m.button,
                  onButton: _toAi,
                ),
              if (b.chatBusy) const ChatBubble(user: false, text: '…'),
            ],
          ),
        ),
        Padding(
          padding: EdgeInsets.fromLTRB(16, 6, 16, bottom + 8),
          child: Column(
            children: [
              if (!tight)
                Container(
                  height: 36,
                  margin: const EdgeInsets.only(bottom: 10),
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    itemCount: _quick.length,
                    separatorBuilder: (_, _) => const SizedBox(width: 8),
                    itemBuilder: (_, i) => GestureDetector(
                      onTap: b.chatBusy ? null : () => _say(_quick[i]),
                      child: Container(
                        height: 36,
                        padding: const EdgeInsets.symmetric(horizontal: 14),
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          color: Q.card,
                          borderRadius: BorderRadius.circular(18),
                          border: Border.all(color: Q.line),
                        ),
                        child: Text(_quick[i], style: const TextStyle(fontSize: 13.5, color: Q.ink)),
                      ),
                    ),
                  ),
                ),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _chatText,
                      maxLength: 60,
                      textInputAction: TextInputAction.send,
                      onSubmitted: _say,
                      decoration: const InputDecoration(hintText: '打字和它聊', counterText: ''),
                    ),
                  ),
                  const SizedBox(width: 8),
                  QButton(
                    '发送',
                    height: 48,
                    expand: false,
                    busy: b.chatBusy,
                    onTap: () => _say(_chatText.text),
                  ),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }
}
