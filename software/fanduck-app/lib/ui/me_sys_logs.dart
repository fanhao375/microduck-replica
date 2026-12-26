import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/robot.dart';
import 'me_pages.dart';
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

bool logIsWarn(Map<String, dynamic> e) => e['level'] == 'warn' || e['level'] == 'error';

/// 它的日志（GET /api/logs，只读）。一只 Robot 一份：再进日志页时，先看到上次读的。
class LogWatch extends ChangeNotifier {
  final Robot r;
  LogWatch(this.r);

  /// 新的在前；null = 还没读到
  List<Map<String, dynamic>>? items;
  String? error;
  bool loading = false;
  DateTime? _triedAt;
  String? _ip;
  bool _dead = false;

  @override
  void dispose() {
    _dead = true;
    super.dispose();
  }

  /// Studio 一次最多给 500 条（旧的在前）
  Future<void> load() async {
    if (loading) return;
    final ip = r.ip;
    if (ip != _ip) {
      items = null;
      _ip = ip;
    }
    loading = true;
    _triedAt = DateTime.now();
    try {
      final b = await r.studioApi('/api/logs?limit=500');
      if (r.ip != ip) return;
      final list = b is Map && b['items'] is List ? b['items'] as List : null;
      if (list == null) {
        error = '没读到，再试一次';
      } else {
        items = list.reversed
            .whereType<Map>()
            .map((e) => Map<String, dynamic>.from(e))
            .toList();
        error = null;
      }
    } catch (e) {
      if (r.ip == ip) error = describe(e);
    } finally {
      loading = false;
      if (!_dead) notifyListeners();
    }
  }

  /// 界面重画时顺手调：连着、还没读到（或换了一只）才去读，一分钟最多一次。
  /// 读到以后不自动重读，列表不会自己往下跳；要新的点「刷新」
  void ensureFresh() {
    if (!r.studioReady || loading) return;
    if (r.ip != _ip) {
      items = null;
      error = null;
      _triedAt = null;
    }
    if (items != null) return;
    final t = _triedAt;
    if (t != null && DateTime.now().difference(t).inSeconds < 60) return;
    load();
  }
}

/// 日志分类：它那边是英文的，换成 App 里的叫法
String _catName(String c) => const {'models': '模型', 'robotd': '控制程序'}[c] ?? c;

LogWatch logWatchOf(Robot r) => r.ext<LogWatch>(LogWatch.new);

/// 日志：分类、只看警告、复制、刷新。筛选在手机上做（Studio 的接口不分类）。
class MeSysLogsPage extends StatefulWidget {
  /// 从「要处理的事」进来时先只看警告
  final bool warnOnly;
  const MeSysLogsPage({super.key, this.warnOnly = false});
  @override
  State<MeSysLogsPage> createState() => _MeSysLogsPageState();
}

class _MeSysLogsPageState extends State<MeSysLogsPage> {
  /// 常用的三类 → Studio 日志里实际的分类名
  static const _fixed = <String, Set<String>>{
    '舵机': {'舵机', '总线'},
    '网络': {'网络', '连接'},
    '电池': {'电池'},
  };
  static const _shown = 200;

  late final LogWatch _w;
  late String _f; // all / warn / 分类按钮上的字
  bool _reloading = false;

  @override
  void initState() {
    super.initState();
    _f = widget.warnOnly ? 'warn' : 'all';
    final r = RobotScope.read(context);
    _w = logWatchOf(r);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && r.studioReady) _w.load();
    });
  }

  Future<void> _reload() async {
    setState(() => _reloading = true);
    await _w.load();
    if (mounted) setState(() => _reloading = false);
  }

  String _cat(Map<String, dynamic> e) => e['cat']?.toString() ?? '';

  bool _match(Map<String, dynamic> e) {
    if (_f == 'all') return true;
    if (_f == 'warn') return logIsWarn(e);
    final set = _fixed[_f];
    return set != null ? set.contains(_cat(e)) : _cat(e) == _f;
  }

  /// 那三类以外，日志里出现过的分类（按出现的先后）
  List<String> _otherCats(List<Map<String, dynamic>> items) {
    final covered = _fixed.values.expand((s) => s).toSet();
    final out = <String>[];
    for (final e in items) {
      final c = _cat(e);
      if (c.isEmpty || covered.contains(c) || out.contains(c)) continue;
      out.add(c);
    }
    return out;
  }

  String _filterName() => _f == 'all' ? '全部' : (_f == 'warn' ? '只看警告' : _catName(_f));

  String _line(Map<String, dynamic> e) {
    final lv = e['level'] == 'error' ? '错误 ' : (e['level'] == 'warn' ? '警告 ' : '');
    final hint = e['hint']?.toString() ?? '';
    return '${e['t'] ?? ''} [${_cat(e)}] $lv${e['msg'] ?? ''}'
        '${hint.isNotEmpty ? '（建议：$hint）' : ''}';
  }

  /// 复制的是这一类的全部，不只是列出来的那些
  Future<void> _copy(List<Map<String, dynamic>> list) async {
    final r = RobotScope.read(context);
    final head =
        '${r.duckName} 日志 · 软件 ${r.softwareBuild ?? '—'} · App ${r.appVersion} · '
        '筛选：${_filterName()} · ${list.length} 条（新的在前）';
    await Clipboard.setData(
      ClipboardData(text: [head, ...list.map(_line)].join('\n')),
    );
    r.toast('复制好了，${list.length} 条');
  }

  @override
  Widget build(BuildContext context) {
    final blk = studioBlocker(context);
    if (blk == null) _w.ensureFresh();
    return ListenableBuilder(
      listenable: _w,
      builder: (context, _) {
        final items = blk == null ? _w.items : null;
        final err = blk == null && !_reloading ? _w.error : null;
        final list = items?.where(_match).toList();
        return SubPage(
          title: '日志',
          children: [
            ?blk,
            if (err != null) fixBar(err, '再读一次', _reload),
            if (items == null && err == null && blk == null)
              const Padding(
                padding: EdgeInsets.all(20),
                child: Center(child: CircularProgressIndicator()),
              ),
            if (items != null && list != null) ...[
              const SizedBox(height: 10),
              SizedBox(
                height: 36,
                child: ListView(
                  scrollDirection: Axis.horizontal,
                  children: [
                    for (final c in [
                      ('all', '全部'),
                      ('warn', '只看警告'),
                      for (final k in _fixed.keys) (k, k),
                      for (final k in _otherCats(items)) (k, _catName(k)),
                    ])
                      Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: _Chip(
                          c.$2,
                          on: _f == c.$1,
                          onTap: () => setState(() => _f = c.$1),
                        ),
                      ),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(4, 4, 0, 4),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        list.isEmpty
                            ? ''
                            : list.length > _shown
                            ? '${list.length} 条，列出最新的 $_shown 条'
                            : '${list.length} 条',
                        style: tSmall,
                      ),
                    ),
                    if (list.isNotEmpty) tinyLink('复制', () => _copy(list)),
                    if (_reloading)
                      const Padding(
                        padding: EdgeInsets.fromLTRB(16, 8, 4, 8),
                        child: Text('正在读…', style: tSmall),
                      )
                    else
                      tinyLink('刷新', _reload),
                  ],
                ),
              ),
              if (list.isEmpty)
                QCard(child: Text(_f == 'warn' ? '没有警告' : '没有日志', style: tBody))
              else
                QGroup([for (final e in list.take(_shown)) _LogRow(e)]),
            ],
          ],
        );
      },
    );
  }
}

class _Chip extends StatelessWidget {
  final String text;
  final bool on;
  final VoidCallback onTap;
  const _Chip(this.text, {required this.on, required this.onTap});
  @override
  Widget build(BuildContext context) => Material(
    color: on ? Q.solid : Q.card,
    borderRadius: BorderRadius.circular(18),
    child: InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: onTap,
      child: Container(
        height: 36,
        padding: const EdgeInsets.symmetric(horizontal: 14),
        alignment: Alignment.center,
        decoration: on
            ? null
            : BoxDecoration(
                borderRadius: BorderRadius.circular(18),
                border: Border.all(color: Q.line),
              ),
        child: Text(
          text,
          style: TextStyle(fontSize: 13, color: on ? Colors.white : Q.ink),
        ),
      ),
    ),
  );
}

/// 一条日志：时间 + [分类] + 徽标；正文；建议。
class _LogRow extends StatelessWidget {
  final Map<String, dynamic> e;
  const _LogRow(this.e);
  @override
  Widget build(BuildContext context) {
    final level = e['level'];
    final hint = e['hint']?.toString() ?? '';
    final cat = e['cat']?.toString() ?? '';
    const meta = TextStyle(fontSize: 12, color: Q.ink2);
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              if (e['t'] != null) ...[
                Text(e['t'].toString(), style: meta),
                const SizedBox(width: 8),
              ],
              if (cat.isNotEmpty)
                Flexible(
                  child: Text(
                    '[${_catName(cat)}]',
                    style: meta,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              if (level == 'warn' || level == 'error') ...[
                const SizedBox(width: 8),
                Container(
                  height: 24,
                  padding: const EdgeInsets.symmetric(horizontal: 10),
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: level == 'error'
                        ? const Color(0xFFFDE7E6)
                        : Q.warnSoft,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Text(
                    level == 'error' ? '错误' : '警告',
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w500,
                      color: level == 'error' ? Q.dangerInk : Q.warnInk,
                    ),
                  ),
                ),
              ],
            ],
          ),
          const SizedBox(height: 4),
          Text(
            e['msg']?.toString() ?? '',
            style: const TextStyle(fontSize: 14, color: Q.ink, height: 1.4),
          ),
          if (hint.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Text('建议：$hint', style: meta.copyWith(height: 1.4)),
            ),
        ],
      ),
    );
  }
}
