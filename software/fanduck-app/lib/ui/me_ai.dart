import 'package:material_ui/material_ui.dart';

import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'me_update.dart';
import 'theme.dart';
import 'voice_brain.dart';
import 'widgets.dart';

/// AI 设置，从「语音」页文字对话最上面那一条进来：
/// 用哪个 AI、加一个、填 Key、保存、测试、删除（Studio /api/ai，最多 10 个），和聊天时的四个开关。
/// Key 存在它自己的 Studio 里，App 不保存。
class MeAiPage extends StatefulWidget {
  const MeAiPage({super.key});

  @override
  State<MeAiPage> createState() => _MeAiPageState();
}

class _MeAiPageState extends State<MeAiPage> {
  // 加一个时先填上的：(名字, 网址, 模型名)
  static const _deepseek = ('DeepSeek', 'https://api.deepseek.com', 'deepseek-chat');
  static const _ark = ('豆包', 'https://ark.cn-beijing.volces.com/api/v3', '');

  final _name = TextEditingController();
  final _url = TextEditingController();
  final _model = TextEditingController();
  final _key = TextEditingController();
  late final VoiceBrain _brain;

  String _provider = 'openai_compatible';
  String _auth = 'bearer';

  /// 表单里是哪个 AI；null = 新加的，还没保存
  String? _id;
  bool _picked = false;

  /// 表单展开着；里面的「更多设置」展开着
  bool _open = false, _more = false;

  /// 正在做的事：save / select / test / delete / tools
  String? _busy;
  String? _msg;
  bool _bad = false;

  @override
  void initState() {
    super.initState();
    _brain = brainOf(RobotScope.read(context));
    _fill(null);
    _pickFirst();
    _brain.addListener(_onBrain);
    for (final c in [_name, _url, _model, _key]) {
      c.addListener(_changed);
    }
  }

  @override
  void dispose() {
    _brain.removeListener(_onBrain);
    for (final c in [_name, _url, _model, _key]) {
      c.dispose();
    }
    super.dispose();
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  void _onBrain() {
    if (!mounted) return;
    setState(_pickFirst);
  }

  /// 第一次读到存了哪些：表单里先放正在用的（没有就放第一个，一个都没有就是新加）。
  /// 正在用的什么都不缺时收着，页面上先看到的是用哪个、几个开关
  void _pickFirst() {
    if (_picked || _brain.robot.aiView == null) return;
    _picked = true;
    _showFirst();
  }

  void _showFirst() {
    final first = _brain.robot.aiCurrent ?? _brain.connections.firstOrNull;
    _fill(first);
    _open = first == null || first['ready'] != true;
  }

  /// 把一个 AI 放进表单；null = 新加一个，先填上 DeepSeek 的
  void _fill(Map<String, dynamic>? c) {
    _id = c?['id']?.toString();
    _provider = c?['provider'] == 'doubao_ark' ? 'doubao_ark' : 'openai_compatible';
    _auth = c?['auth_mode'] == 'none' ? 'none' : 'bearer';
    _name.text = c?['name']?.toString() ?? '';
    _url.text = c == null ? _deepseek.$2 : c['base_url']?.toString() ?? '';
    _model.text = c == null ? _deepseek.$3 : c['model']?.toString() ?? '';
    _key.clear();
    _more = _hidden;
  }

  /// 网址、模型名还空着：存了也用不了
  bool get _blank => _url.text.trim().isEmpty || _model.text.trim().isEmpty;

  /// 空着的那样收在「更多设置」里：要展开，不然不知道缺什么。豆包的模型名一直摆在外面
  bool get _hidden => _url.text.trim().isEmpty || (_model.text.trim().isEmpty && _provider != 'doubao_ark');

  void _setProvider(String p) {
    if (p == _provider) return;
    final from = _provider == 'doubao_ark' ? _ark : _deepseek;
    final to = p == 'doubao_ark' ? _ark : _deepseek;
    setState(() {
      _provider = p;
      // 还是默认值（或空着）的才跟着换，自己填过的不动
      if (_url.text.trim().isEmpty || _url.text == from.$2) _url.text = to.$2;
      if (_model.text.trim().isEmpty || _model.text == from.$3) _model.text = to.$3;
      if (_hidden) _more = true;
    });
  }

  /// 名字空着时用的：豆包、豆包 2……不和存着的重名，不然挑的时候分不清
  String get _autoName {
    final base = _provider == 'doubao_ark' ? _ark.$1 : _deepseek.$1;
    final used = {for (final c in _brain.connections) if (c['id'] != _id) c['name']};
    var name = base;
    for (var i = 2; used.contains(name); i++) {
      name = '$base $i';
    }
    return name;
  }

  static String _noSlash(String s) => s.replaceFirst(RegExp(r'/+$'), '');

  /// 有没有东西要存：新加的要填全了，存着的要和表单里不一样
  bool _dirty(Map<String, dynamic>? c) {
    final key = _key.text.trim().isNotEmpty;
    if (c == null) return key && !_blank;
    return key ||
        _name.text.trim() != (c['name'] ?? '') ||
        _noSlash(_url.text.trim()) != (c['base_url'] ?? '') ||
        _model.text.trim() != (c['model'] ?? '') ||
        _provider != c['provider'];
  }

  Future<void> _run(String what, Future<String?> Function() f) async {
    if (_busy != null) return;
    setState(() {
      _busy = what;
      _msg = null;
    });
    try {
      final m = await f();
      if (mounted) {
        setState(() {
          _msg = m;
          _bad = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _msg = aiWhy(e);
          _bad = true;
        });
      }
    } finally {
      if (mounted) setState(() => _busy = null);
    }
  }

  // 只带 Studio 认的键（id、name、provider、base_url、model、auth_mode、api_key）。
  // Key 留空 = 不改：同一家、同一个网址时 Studio 沿用原来存的
  Future<void> _save() => _run('save', () async {
    final name = _name.text.trim();
    final saved = await _brain.aiSave({
      if (_brain.connection(_id) != null) 'id': _id,
      'name': name.isEmpty ? _autoName : name,
      'provider': _provider,
      'base_url': _url.text.trim(),
      'model': _model.text.trim(),
      'auth_mode': _auth,
      'api_key': _auth == 'none' ? '' : _key.text.trim(),
    });
    final c = _brain.connection(saved);
    if (c == null) {
      if (mounted) _key.clear();
      return '存好了';
    }
    if (mounted) _fill(c);
    if (c['ready'] != true) return '存好了。${missingText(c['missing'])}，补上才能用。';
    // 还没选用哪个：直接用刚存好的
    if (_brain.robot.aiCurrent == null) await _brain.aiSelect(c['id'].toString());
    return _brain.robot.aiView?['current_id'] == c['id'] ? '好了，聊天就用它' : '存好了';
  });

  /// 换成用这个
  Future<void> _use(String id) => _run('select', () async {
    await _brain.aiSelect(id);
    _fill(_brain.connection(id));
    _open = false;
    return null;
  });

  Future<void> _test() => _run('test', () async {
    final c = _brain.connection(_id);
    if (c == null) return null;
    await _brain.aiTest(c['id'].toString(), c['revision']);
    return '试过了，能用';
  });

  Future<void> _delete() async {
    final c = _brain.connection(_id);
    if (c == null) return;
    const gone = '删了找不回来，要用得重新填 Key';
    final yes = await confirmSheet(
      context,
      title: '删除「${c['name']}」？',
      body: _brain.robot.aiCurrent?['id'] == c['id'] ? '$gone。聊天正在用它，删掉以后只会简单聊几句。' : gone,
      ok: '删除',
      danger: true,
    );
    if (!yes || !mounted) return;
    await _run('delete', () async {
      await _brain.aiDelete(c['id'].toString());
      _showFirst();
      return null;
    });
  }

  Future<void> _setTools(bool on) async {
    if (on) {
      final yes = await confirmSheet(
        context,
        title: '让 AI 自己决定动作？',
        body: '打开后，聊天时 ${_brain.robot.duckName} 可能自己走动、做动作，不会再问你。先放在空地上。',
        ok: '打开',
      );
      if (!yes || !mounted) return;
    }
    await _run('tools', () async {
      await _brain.aiToolsSave(on);
      return null;
    });
  }

  /// 「用哪个 AI」：点一个就用它；还缺东西的、点「编辑」的放进表单；也从这里加一个
  Future<void> _pick() async {
    final conns = _brain.connections;
    final curId = _brain.robot.aiView?['current_id'];
    final full = conns.length >= 10;
    // (哪个, 是不是只改设置)；哪个是 null = 加一个
    final got = await showModalBottomSheet<(String?, bool)>(
      context: context,
      // 横屏屏幕矮：卡片可以一直高到顶，不然只露得出一个
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: Colors.transparent,
      builder: (c) => Container(
        margin: const EdgeInsets.all(12),
        padding: const EdgeInsets.fromLTRB(4, 22, 4, 16),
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
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Text('用哪个 AI', style: tH2.copyWith(fontSize: 20)),
              ),
              const SizedBox(height: 6),
              Flexible(
                child: ListView(
                  shrinkWrap: true,
                  children: [
                    for (final x in conns)
                      QRow(
                        title: '${x['name']}',
                        sub: x['id'] == curId ? '正在用' : (x['ready'] == true ? null : missingText(x['missing'])),
                        subColor: x['id'] == curId ? Q.okInk : Q.warnInk,
                        trailing: TextButton(
                          onPressed: () => Navigator.pop(c, (x['id'].toString(), true)),
                          child: const Text('编辑', style: tLink),
                        ),
                        onTap: () => Navigator.pop(c, (x['id'].toString(), x['ready'] != true)),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Column(
                  children: [
                    QButton(
                      full ? '最多存 10 个，先删掉一个' : '＋ 加一个',
                      height: 48,
                      onTap: full ? null : () => Navigator.pop(c, (null, true)),
                    ),
                    const SizedBox(height: 8),
                    QButton.soft('取消', onTap: () => Navigator.pop(c)),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
    if (got == null || !mounted) return;
    final (id, edit) = got;
    if (id != null && !edit) {
      if (id != curId) await _use(id);
      return;
    }
    setState(() {
      _fill(_brain.connection(id));
      _open = true;
      _msg = null;
    });
  }

  Widget _field(String label, Widget field) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: tSmall),
        const SizedBox(height: 4),
        field,
      ],
    ),
  );

  /// 填 Key 的表单
  Widget _form(Map<String, dynamic>? c, {required bool canCancel}) {
    final busy = _busy != null;
    final ark = _provider == 'doubao_ark';
    final dirty = _dirty(c);
    final hasKey = c?['key_configured'] == true;
    // 换了哪家或者网址，Studio 不沿用原来的 Key
    final keyDrop =
        hasKey &&
        _auth == 'bearer' &&
        _key.text.trim().isEmpty &&
        (_provider != c?['provider'] || _noSlash(_url.text.trim()) != (c?['base_url'] ?? ''));
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SegBar(
            labels: const ['DeepSeek/其他', '豆包'],
            selected: ark ? 1 : 0,
            height: 36,
            onTap: busy ? null : (i) => _setProvider(i == 1 ? 'doubao_ark' : 'openai_compatible'),
          ),
          const SizedBox(height: 12),
          _field(
            'Key',
            TextField(
              controller: _key,
              obscureText: true,
              autocorrect: false,
              enableSuggestions: false,
              enabled: _auth != 'none',
              decoration: InputDecoration(
                hintText: _auth == 'none'
                    ? '不用 Key'
                    : (hasKey && !keyDrop ? '存好了，不改就留空' : (ark ? '粘贴 Key' : '粘贴 Key（sk- 开头）')),
              ),
            ),
          ),
          if (keyDrop) ...[
            Text('换了 AI 或者网址，Key 要重新填', style: tSmall.copyWith(color: Q.warnInk)),
            const SizedBox(height: 8),
          ],
          if (ark || _more)
            _field(
              '模型名',
              TextField(
                controller: _model,
                autocorrect: false,
                maxLength: 200,
                decoration: InputDecoration(hintText: ark ? '从火山方舟复制' : null, counterText: ''),
              ),
            ),
          if (_more) ...[
            _field(
              ark ? '网址' : '网址（OpenAI 兼容的都行）',
              TextField(
                controller: _url,
                keyboardType: TextInputType.url,
                autocorrect: false,
                maxLength: 500,
                decoration: const InputDecoration(counterText: ''),
              ),
            ),
            _field(
              '名字',
              TextField(
                controller: _name,
                maxLength: 80,
                decoration: InputDecoration(hintText: _autoName, counterText: ''),
              ),
            ),
          ] else
            LinkText('更多设置', onTap: () => setState(() => _more = true)),
          const SizedBox(height: 4),
          Row(
            children: [
              Expanded(
                child: QButton('保存', height: 48, busy: _busy == 'save', onTap: busy || !dirty ? null : _save),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: QButton.light('测试', busy: _busy == 'test', onTap: busy || dirty || c?['ready'] != true ? null : _test),
              ),
              if (c != null)
                TextButton(
                  onPressed: busy ? null : _delete,
                  child: const Text('删除', style: TextStyle(color: Q.dangerInk, fontWeight: FontWeight.w500)),
                )
              else if (canCancel)
                TextButton(
                  onPressed: busy
                      ? null
                      : () => setState(() {
                          _showFirst();
                          _msg = null;
                        }),
                  child: const Text('取消', style: TextStyle(color: Q.ink2, fontWeight: FontWeight.w500)),
                ),
            ],
          ),
          const SizedBox(height: 10),
          const Text('聊天和测试花的是你自己账号里的钱。Key 只存在它身上。', style: tSmall),
        ],
      ),
    );
  }

  /// 刚才那一下的结果。能用了就给下一步的键
  Widget _result(Map<String, dynamic>? c, bool isCur) {
    final next = !_bad && c?['ready'] == true && _busy == null;
    // 存上了但还差一样，也算提醒
    final warn = _bad || c != null && c['ready'] != true;
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: QCard(
        color: warn ? Q.warnSoft : Q.okSoft,
        padding: EdgeInsets.fromLTRB(16, next ? 10 : 14, next ? 10 : 16, next ? 10 : 14),
        child: Row(
          children: [
            Expanded(
              child: Text(_msg!, style: TextStyle(color: warn ? Q.warnInk : Q.okInk, height: 1.5)),
            ),
            if (next) ...[
              const SizedBox(width: 10),
              QButton.dark(
                isCur ? '去聊两句' : '改用它',
                height: 42,
                expand: false,
                onTap: isCur ? () => Navigator.of(context).maybePop() : () => _use(c!['id'].toString()),
              ),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final b = _brain;
    b.ensureAi();
    final blocker = studioBlocker(context);
    final view = blocker == null ? r.aiView : null;
    final conns = b.connections;
    final cur = r.aiCurrent;
    final c = b.connection(_id);
    final isCur = c != null && c['id'] == cur?['id'];
    final busy = _busy != null;
    final tools = view == null ? null : b.aiToolsOn;

    return SubPage(
      title: 'AI 设置',
      children: [
        ?blocker,
        if (view != null && conns.isEmpty)
          Align(
            alignment: Alignment.centerLeft,
            child: _provider == 'doubao_ark'
                ? LinkText('去火山方舟申请 Key ›', onTap: () => openUrl(r, 'https://console.volcengine.com/ark'))
                : LinkText('去 DeepSeek 开放平台申请 Key ›', onTap: () => openUrl(r, 'https://platform.deepseek.com/api_keys')),
          ),
        if (blocker == null && view == null)
          webPasswordSet(r) == false
              ? fixBar('要先设登录密码，才能用 AI', '去设', () async {
                  await push(context, const PasswordPage());
                  b.ensureAi(force: true);
                })
              : b.aiLoadErr != null && !b.aiLoading
              ? fixBar(b.aiLoadErr!, '再读一次', () => b.ensureAi(force: true))
              : const Padding(
                  padding: EdgeInsets.symmetric(vertical: 24),
                  child: Center(child: CircularProgressIndicator(strokeWidth: 2.4)),
                ),
        if (view != null) ...[
          QGroup([
            if (conns.isNotEmpty) ...[
              QRow(
                title: '用哪个 AI',
                sub: cur == null
                    ? '还没选'
                    : '${cur['name']}${cur['ready'] == true ? '' : '，${missingText(cur['missing'])}'}',
                subColor: cur?['ready'] == true ? null : Q.warnInk,
                trailing: _busy == 'select'
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Q.ink2),
                      )
                    : const Icon(Icons.chevron_right, color: Q.ink3),
                onTap: busy ? null : _pick,
              ),
              QRow(
                title: c == null ? '加一个 AI' : (isCur ? '改 Key、测试、删除' : '编辑「${c['name']}」'),
                trailing: Icon(_open ? Icons.expand_less : Icons.expand_more, color: Q.ink3),
                onTap: () => setState(() => _open = !_open),
              ),
            ],
            if (_open) _form(c, canCancel: conns.isNotEmpty),
          ]),
        ],
        if (_msg != null) _result(c, isCur),
        const SectionTitle('聊天的时候'),
        QGroup([
          QRow(
            title: '对话和聊天',
            sub: 'AI 陪你聊天、回答问题${b.aiSpeaks == true ? '，还会念出来' : ''}',
            trailing: Switch(value: b.chatOn, onChanged: (v) => b.setPref('ai.chat', v)),
          ),
          QRow(
            title: '聊天时叫它做动作',
            sub: '聊天里打「站起来」「点头」，它就照做',
            trailing: Switch(value: b.ctrlOn, onChanged: (v) => b.setPref('ai.ctrl', v)),
          ),
          QRow(
            title: '危险动作先问一句',
            sub: '翻滚、踢腿前先问你${tools == true ? '。AI 自己决定的不会问。' : ''}',
            trailing: Switch(value: b.askOn, onChanged: (v) => b.setPref('ai.ask', v)),
          ),
          // 新版 Studio 才有（回包里有 tools），存在它身上
          if (tools != null)
            QRow(
              title: 'AI 自己决定动作',
              sub: '它会自己走动、做动作，放在空地上再开',
              trailing: Switch(value: tools, onChanged: busy ? null : _setTools),
            )
          else if (view != null)
            QRow(
              title: 'AI 自己决定动作',
              sub: '更新软件后才有',
              onTap: () => push(context, const UpdatePage()),
            ),
        ]),
      ],
    );
  }
}
