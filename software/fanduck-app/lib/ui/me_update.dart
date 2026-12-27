// 软件更新：现在的版本、有没有新版、改了什么、更新。「更多」里是玩法组件的安装和恢复、退回上一版。
// 都是让它自己从发布网站下载、验签、安装，手机只负责发话和看进度。
import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import '../robot/updates.dart';
import 'me_hw_common.dart';
import 'me_pages.dart' show PasswordPage, fixBar, kv, push, studioBlocker;
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

const _path = '/api/updates';

class UpdatePage extends StatefulWidget {
  /// 一打开就展开「更多」：要装玩法组件的地方跳过来时用
  final bool more;
  const UpdatePage({super.key, this.more = false});
  @override
  State<UpdatePage> createState() => _UpdatePageState();
}

class _UpdatePageState extends State<UpdatePage> {
  late final Robot _robot;
  UpdateView? _v;

  /// 点了没做成的原因留着给人看；读状态没读成的，下次读到就清掉
  String? _err, _readErr, _sending;

  /// 它还没设登录密码：不设不让更新
  bool _needPw = false;
  bool _loading = false, _missing = false, _lost = false, _autoChecked = false;
  late bool _more = widget.more;

  /// 「改了什么」点了「全部」
  bool _allNews = false;
  int _rev = 0;
  Timer? _poll;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _load();
    _poll = Timer.periodic(const Duration(seconds: 2), (_) => _load());
  }

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }

  /// 用 fetch 不用 api：连接断了会抛错，被拒绝会有回包，两种情况要分开说——
  /// 更新时 Studio 会重启，断线是正常的，不能说成「没更新成」。
  Future<Map<String, dynamic>> _call([Map<String, dynamic>? body]) async {
    final st = _robot.studio;
    if (st.csrf == null) await st.session();
    final r = await st.fetch(
      _path,
      method: body == null ? 'GET' : 'POST',
      json: body,
      timeout: Duration(seconds: body == null ? 8 : 20), // 更新时会重启：读状态别等太久
    );
    final m = mapOf(r.body) ?? <String, dynamic>{};
    if (r.status == 401 || m['code'] == 'csrf') await st.session(); // 登录过期会转到「去登录」
    _needPw = m['code'] == 'password_required';
    if (!r.ok || m['ok'] == false) throw _Refused(r.error ?? '没做成，再试一次');
    return m;
  }

  Future<void> _load() async {
    if (_loading || _sending != null || _missing || !_robot.studio.visible) return;
    if (_robot.ip == null || _robot.studio.status == 'login') return;
    _loading = true;
    final rev = _rev;
    try {
      if (_v == null && _robot.studio.known(_path) != true) {
        await _robot.studio.has(_path);
        if (_robot.studio.known(_path) == false) {
          if (mounted) setState(() => _missing = true);
          return;
        }
      }
      final m = await _call();
      if (!mounted || rev != _rev) return;
      setState(() {
        _take(UpdateView(m));
        _lost = false;
        _readErr = null;
      });
      if (!_autoChecked && _v!.available) {
        _autoChecked = true;
        if (_v!.canAutoCheck) unawaited(_send('check_auto'));
      }
    } on _Refused catch (e) {
      if (mounted && rev == _rev) setState(() => _readErr = e.text.contains('稍后重试') ? '它没回应，正在重试' : e.text);
    } catch (_) {
      if (mounted && rev == _rev) setState(() => _lost = true);
    } finally {
      _loading = false;
    }
  }

  /// 换成新读到的。玩法组件刚弄完就展开「更多」：要看见「装好了」才能松手
  void _take(UpdateView v) {
    final was = _v;
    if (was != null && _nativeOpen(was) && !_nativeOpen(v)) _more = true;
    _v = v;
  }

  Future<void> _send(String op, {String? version}) async {
    if (_sending != null) return;
    final native = op.startsWith('native_');
    final body = <String, dynamic>{'op': op, 'version': ?version, if (native) 'confirmed': true};
    _rev++;
    setState(() {
      _sending = op;
      _err = null;
    });
    final t0 = DateTime.now();
    String result;
    try {
      final m = await _call(body);
      result = 'ok';
      // 有的操作只回 native 那一块，别的留着原来的
      if (mounted) setState(() => _take(UpdateView({...?_v?.raw, ...m})));
    } on _Refused catch (e) {
      result = '失败：${e.text}';
      if (mounted) setState(() => _err = e.text);
    } catch (e) {
      // 没等到回话：可能已经开始了，不重发，接着读实际状态
      result = '没等到回话：${describe(e)}';
      if (mounted) setState(() => _lost = true);
    }
    _robot.logCmd('POST $_path', body, 'Studio', result, DateTime.now().difference(t0).inMilliseconds);
    if (mounted) setState(() => _sending = null);
    unawaited(_load());
  }

  Future<void> _ask(String title, String text, String ok, String op, {String? version, bool danger = false}) async {
    if (await confirmSheet(context, title: title, body: text, ok: ok, danger: danger) && mounted) {
      await _send(op, version: version);
    }
  }

  /// 开着「开始走路」时它不肯装，要等下载完才说：先问的时候就讲清楚
  String get _stopFirst => _robot.driving == true ? '先去「遥控」页点「站立锁定」。' : '先让它停下来。';

  /// [verb]：安装、恢复
  Future<void> _askNative(String title, String verb, String op) => _ask(
    title,
    '先扶住它、卸力。\n走路、语音、音乐、录动作、标定都要先停掉。\n'
        '开始以后一直托着，别断电，$verb好了再松手。',
    '已经托稳并卸力，$verb',
    op,
    danger: true,
  );

  Widget _btn(String text, String op, bool can, VoidCallback onTap, {bool main = false}) {
    final tap = can && _sending == null && !_lost ? onTap : null;
    final busy = _sending == op;
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: main
          ? QButton(text, height: 48, busy: busy, onTap: tap)
          : QButton.soft(text, height: 46, busy: busy, onTap: tap),
    );
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final v = _v;
    // 更新时 Studio 会重启：读到过状态以后，断线不换成「先连上它」的整页说明
    final blk = v == null || r.studio.status == 'login' ? studioBlocker(context) : null;
    final working = _sending != null || v != null && (v.busy || _nativeOpen(v));
    final err = _err ?? _readErr;
    return SubPage(
      relax: true,
      title: '软件更新',
      children: [
        ?blk,
        if (_missing) fixBar('它的软件太旧，要用电脑版更新', '打开电脑版', () => openDesktopStudio(context)),
        if (_needPw)
          fixBar('要先设登录密码，才能更新', '去设', () => push(context, const PasswordPage()))
        else if (err != null)
          noteCard(err, warn: true),
        if (_lost && blk == null) noteCard(working ? '连接断了，它可能在重启。别断电，等一下就好。' : '连不上它，正在重试', warn: true),
        if (v == null && blk == null && !_missing && !_lost && !_needPw && err == null) footNote('正在读…'),
        if (v != null && blk == null) ..._body(r, v),
      ],
    );
  }

  /// 玩法组件正在装、正在恢复，或者弄到一半停了：还没收尾
  static bool _nativeOpen(UpdateView v) => v.native['active'] == true || v.native['submitting'] == true;

  List<Widget> _body(Robot r, UpdateView v) {
    final nv = v.newVersion, pc = v.percent;
    // 第一句写大。失败时冒号后面是它说的原因，和别的第二句一样写小
    final (title, why) = _cut(v.message, v.failed ? '：' : '。');
    final color = v.failed ? Q.warnInk : null;
    final offer = title == '有新版';
    final news = _news(v);
    final nativeBad = !_nativeOpen(v) && (v.nativeWarn || v.nativeError != null);
    // 出了事、来装玩法组件的，先不列改了什么
    final few = widget.more || v.failed || _nativeOpen(v) ? 0 : 3;
    return [
      if (_nativeOpen(v)) _nativeNow(v),
      const SizedBox(height: 10),
      QCard(
        color: v.failed ? Q.warnSoft : Q.card,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '$title${offer ? ' $nv' : ''}${pc == null ? '' : ' ${pc.round()}%'}',
              style: tItem.copyWith(fontSize: 18, height: 1.4, color: color),
            ),
            if (why != null) Text(why, style: tBody.copyWith(color: color, height: 1.5)),
            if (v.installed != null && !title.contains(v.installed!))
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Text('现在的版本 ${v.installed}', style: tBody.copyWith(color: color)),
              ),
            if (v.busy) _bar(pc == null ? null : pc / 100),
            if (news.isNotEmpty) ...[
              if (few > 0 || _allNews) ...[
                const SizedBox(height: 14),
                Text(offer ? '改了什么' : '$nv 改了什么', style: tSection),
                for (final l in _allNews ? news : news.take(few))
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text(l, style: tBody),
                  ),
              ],
              if (news.length > few)
                tinyLink(
                  left: true,
                  _allNews
                      ? '收起'
                      : few > 0
                      ? '全部'
                      : '$nv 改了什么',
                  () => setState(() => _allNews = !_allNews),
                ),
            ],
            ..._steps(v),
            if (!v.available && !v.qiqimeng) _btn('打开电脑版', '', r.ip != null, () => openDesktopStudio(context)),
          ],
        ),
      ),
      // 奇奇萌软件：检查、退回、玩法组件都用电脑版弄
      if (!v.qiqimeng) ...[
        _checkLine(v),
        const SizedBox(height: 4),
        QGroup([
          QRow(
            title: '更多',
            sub: nativeBad && !_more ? '${v.nativeName}没弄好' : '${v.nativeName}、退回上一版',
            subColor: nativeBad && !_more ? Q.warnInk : null,
            trailing: foldIcon(_more),
            onTap: () => setState(() => _more = !_more),
          ),
        ]),
        if (_more) ..._moreBody(r, v),
      ],
    ];
  }

  /// 进度条；不知道做到哪了就一直走
  static Widget _bar(double? value) => Padding(
    padding: const EdgeInsets.only(top: 12),
    child: LinearProgressIndicator(
      value: value,
      minHeight: 6,
      borderRadius: BorderRadius.circular(3),
      color: Q.orange,
      backgroundColor: Q.field,
    ),
  );

  /// 第一个 [by] 前面一句、后面一截；没有 [by] 的只有一句
  static (String, String?) _cut(String t, [String by = '：']) {
    final i = t.indexOf(by);
    if (i < 0) return (t, null);
    final rest = t.substring(i + 1).trim();
    if (rest.isEmpty) return (t.substring(0, i), null);
    // 只剩一句的不写句号
    return (t.substring(0, i), rest.indexOf('。') == rest.length - 1 ? rest.substring(0, rest.length - 1) : rest);
  }

  /// 发布说明一行一条：去掉 Markdown 记号和只写着版本号的标题
  static List<String> _news(UpdateView v) => [
    for (final raw in (v.changelog ?? '').split('\n'))
      if (raw.replaceAll(RegExp(r'^\s*#+\s*|\*\*|`'), '').trim() case final l when l.isNotEmpty && l != v.newVersion)
        l.replaceFirst(RegExp(r'^[-*]\s+'), '· '),
  ];

  /// 现在能走的下一步，最该点的在前。平时只有「更新」；老的更新服务要自己下载、再检查一遍、再装
  List<Widget> _steps(UpdateView v) {
    final nv = v.newVersion, staged = v.stagedVersion;
    final steps = <(String, String, bool, VoidCallback)>[
      if (nv != null && v.online)
        ('更新', 'online', v.canOnline, () => _ask('更新 ${_robot.duckName}？', '更新到 $nv。$_stopFirst更新时会重启一下，别断电。', '更新', 'online', version: nv)),
      if (nv != null && !v.online) ('下载 $nv', 'download', v.canDownload, () => _send('download')),
    ];
    if (staged != null && (!v.online || v.phase == 'waiting_validation' || v.ready)) {
      final next = v.ready
          ? ('安装 $staged', 'install', v.canInstall, () => _ask('给 ${_robot.duckName} 装 $staged？', '$_stopFirst安装时会重启一下，别断电。', '安装', 'install'))
          : ('重新验证', 'validate', v.canValidate, () => _send('validate'));
      // 新版已经下载好了：接着装它，不用再从头来
      steps.insert(staged == nv || nv == null ? 0 : 1, next);
    }
    // 现在点不了的不摆：正在更新、玩法组件没弄完时，上面都写着
    steps.removeWhere((x) => !x.$3 && _sending != x.$2);
    return [
      if (steps.isNotEmpty) const SizedBox(height: 6),
      // 最上面有「继续恢复」时，先点那个
      for (final (i, (text, op, can, tap)) in steps.indexed) _btn(text, op, can, tap, main: i == 0 && !_nativeOpen(v)),
    ];
  }

  static String _two(int n) => n.toString().padLeft(2, '0');

  Widget _checkLine(UpdateView v) {
    final at = v.checkedAt, now = DateTime.now();
    final checking = _sending == 'check' || _sending == 'check_auto';
    if (at == null && !checking && !v.canCheck) return const SizedBox(height: 6);
    final day = at == null
        ? ''
        : at.year == now.year && at.month == now.month && at.day == now.day
        ? '今天'
        : '${at.month}月${at.day}日';
    return Container(
      constraints: const BoxConstraints(minHeight: 36),
      padding: const EdgeInsets.symmetric(horizontal: 4),
      child: Row(
        children: [
          Expanded(
            child: Text(at == null ? '' : '上次检查：$day ${_two(at.hour)}:${_two(at.minute)}', style: tSmall),
          ),
          if (checking)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 8),
              child: Text('正在查…', style: tSmall),
            )
          else if (v.canCheck && _sending == null && !_lost)
            LinkText('检查更新', onTap: () => _send('check')),
        ],
      ),
    );
  }

  /// 记录停在这几步，是在换回旧的
  static const _backSteps = {'restoring', 'restored', 'recovering', 'old_restored', 'rolled_back'};

  /// 玩法组件还没收尾：放在最上面，不用展开「更多」就看得到。
  /// submitting 才是正在弄。装的时候它的 Studio 会重启，回来以后就不报这个了，和半路断过电的一样，
  /// 只剩一条没收尾的记录（active）：分不出来，写的话两种都要说得通。
  Widget _nativeNow(UpdateView v) {
    final n = v.native, step = n['phase'], open = n['active'] == true;
    final going = n['submitting'] == true, stuck = !going && step == 'recovery_required';
    final verb = _backSteps.contains(step) || step == 'recovery_required' ? '恢复' : '安装';
    final say = stuck
        ? nativePhases['recovery_required']!
        : open
        ? '${going ? '正在$verb' : '还没$verb完'}，托稳它，别断电'
        : v.nativeMessage;
    final why = open ? n['reason']?.toString() : null;
    final err = _nativeErr(v, code: false);
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: QCard(
        color: Q.warnSoft,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(v.nativeName, style: tSmall.copyWith(color: Q.warnInk)),
            const SizedBox(height: 2),
            Text(say, style: tItem.copyWith(color: Q.warnInk, height: 1.4)),
            if (!going && !stuck)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text('等一会儿。一直这样，就点「继续恢复」。', style: tBody.copyWith(color: Q.warnInk)),
              ),
            // 原因只留前半句，全文在「更多」里
            if (why != null && _cn.hasMatch(why))
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(_cut(why).$1, style: tBody.copyWith(color: Q.warnInk)),
              ),
            if (err != null) _nativeErrText(err),
            if (going) _bar(null),
            if (!going)
              _btn('继续恢复', 'native_recover', v.canNativeRecover, main: stuck, () {
                _askNative('给 ${_robot.duckName} 继续恢复？', '恢复', 'native_recover');
              }),
          ],
        ),
      ),
    );
  }

  static final _cn = RegExp('[\u4e00-\u9fff]');

  /// 上次装、恢复玩法组件没做成的原因；没有、或者最上面那张卡已经说了的是 null。
  /// 冒号前面固定是「没拿到最终结果」那一句，不写。
  /// 冒号后面不是中文的是代号，[code] 时才要
  static String? _nativeErr(UpdateView v, {required bool code}) {
    final e = v.nativeError;
    if (e == null) return null;
    final why = _cut(e).$2;
    if (why == null) return _nativeOpen(v) ? null : '没收到结果，可能还没弄完，先别断电';
    if (!_cn.hasMatch(why)) return code ? '没收到结果（$why）' : null;
    return why.contains('关闭策略并卸力') ? '没做成：先做完标定、停下来、卸力' : '没做成：$why';
  }

  static Widget _nativeErrText(String t) => Padding(
    padding: const EdgeInsets.only(top: 4),
    child: Text(t, style: tBody.copyWith(color: Q.dangerInk)),
  );

  List<Widget> _moreBody(Robot r, UpdateView v) {
    final open = _nativeOpen(v);
    final why = v.native['reason']?.toString();
    // 最上面那张卡写过的不再写一遍
    final err = open && _nativeErr(v, code: false) != null ? null : _nativeErr(v, code: true);
    final canBack = v.canRollback && _sending == null && !_lost;
    // 玩法组件要新软件才有：装着它就不能直接退回去
    final locked = v.native['restorable'] == true;
    final rows = [
      if (v.raw['can_rollback'] == true)
        Opacity(
          opacity: canBack || locked ? 1 : 0.45,
          child: QRow(
            title: '退回上一版',
            sub: locked ? '要先恢复旧的${v.nativeName}' : null,
            onTap: !canBack
                ? null
                : () => _ask(
                    '让 ${r.duckName} 退回上一版？',
                    '$_stopFirst会重启一下，别断电。\n新版才有的功能就用不了了。',
                    '退回',
                    'rollback',
                    danger: true,
                  ),
          ),
        ),
      if (v.available) QRow(title: '打开电脑版', onTap: r.ip == null ? null : () => openDesktopStudio(context)),
      if (v.stagedVersion != null) kv('已经下载的', '${v.stagedVersion}，${v.ready ? '可以装' : '还没验证'}'),
    ];
    return [
      SectionTitle(v.nativeName),
      QCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // 没收尾的时候，最上面那张卡已经说了，这里只留它的原话
            if (!open)
              Text(
                v.nativeMessage,
                style: tItem.copyWith(color: v.nativeWarn ? Q.warnInk : null, height: 1.4),
              )
            else if (why != null && why.isNotEmpty)
              Text(why, style: tSmall),
            if (err != null) _nativeErrText(err),
            const SizedBox(height: 6),
            Text(
              '追激光、跟随、合唱、自由活动、情绪、改按键要用'
              '${v.canNativeInstall ? '。不装也能遥控。发布的人还没在整只鸭子上试过，不急就先别装。' : ''}'
              '${v.canNativeInstall && v.newVersion != null ? '先更新上面的软件，再来装。' : ''}',
              style: tBody,
            ),
            if (!v.canNativeInstall && !v.canNativeRestore) const Text('电脑版里叫「配套驱动」', style: tSmall),
            if (v.canNativeInstall && v.newVersion == null)
              _btn('安装', 'native_install', true, () {
                _askNative('给 ${r.duckName} 装${v.nativeName}？', '安装', 'native_install');
              }),
            if (v.canNativeRestore)
              _btn('恢复旧的', 'native_restore', true, () {
                _askNative('给 ${r.duckName} 恢复旧的${v.nativeName}？', '恢复', 'native_restore');
              }),
          ],
        ),
      ),
      if (rows.isNotEmpty) ...[const SizedBox(height: 10), QGroup(rows)],
    ];
  }
}

/// 它回话说不行（和「没等到回话」分开）
class _Refused implements Exception {
  final String text;
  _Refused(this.text);
}
