// 反馈问题：把它的运行记录打成一个诊断包，发给别人或者存到手机；日志、指令记录也从这里看。
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

import '../robot/errors.dart';
import '../robot/studio_link.dart' show StudioFile;
import 'me_about.dart';
import 'me_pages.dart';
import 'me_sys_logs.dart';
import 'me_update.dart';
import 'theme.dart';
import 'widgets.dart';

class FeedbackPage extends StatefulWidget {
  const FeedbackPage({super.key});
  @override
  State<FeedbackPage> createState() => _FeedbackPageState();
}

/// 打好的诊断包：只在手机内存里，离开这一页就没了
typedef _Pack = ({Uint8List bytes, String name, DateTime at});

class _FeedbackPageState extends State<FeedbackPage> {
  _Pack? _pack;
  bool _saved = false;

  /// 正在做哪一样：share / save / again（重新打包）
  String? _doing;
  String? _err;

  /// 它的软件里没有打包这个功能。点了才知道，不先探：没设登录密码的 Studio 上探一次就会真的打一个包
  bool _missing = false;

  /// 「发给别人」「存到手机」：还没打包就先打，打好接着做
  Future<void> _go(String what) async {
    if (_doing != null) return;
    setState(() {
      _doing = what;
      _err = null;
    });
    if (_pack == null || what == 'again') await _make();
    final p = _pack;
    if (mounted && p != null && _err == null) {
      if (what == 'share') await _share(p);
      if (what == 'save') await _save(p);
    }
    if (mounted) setState(() => _doing = null);
  }

  /// GET /api/diag：只读，Studio 会在自己的日志里记一行「导出诊断包」
  Future<void> _make() async {
    final r = RobotScope.read(context);
    final t0 = DateTime.now();
    int ms() => DateTime.now().difference(t0).inMilliseconds;
    try {
      final StudioFile f = await r.studio.downloadFile('/api/diag');
      final b = f.bytes;
      // zip 文件开头两个字节是 PK
      if (b.length < 4 || b[0] != 0x50 || b[1] != 0x4B) throw QError('studio', '没打成，再试一次');
      r.logCmd('GET /api/diag', null, 'Studio', 'ok ${_size(b.length)}', ms());
      if (!mounted) return;
      setState(() {
        _pack = (bytes: b, name: _safeName(f.filename, t0), at: DateTime.now());
        _saved = false;
      });
    } catch (e) {
      final why = describe(e);
      r.logCmd('GET /api/diag', null, 'Studio', '失败：$why', ms());
      if (!mounted) return;
      setState(() {
        _missing = e is QError && e.code == 'missing';
        _err = why;
      });
    }
  }

  static String _two(int v) => v.toString().padLeft(2, '0');

  /// Studio 给的文件名（studio-diag-YYYYmmdd-HHMMSS.zip）；没给就用手机的时间起一个
  static String _safeName(String? given, DateTime t) {
    var n = (given ?? '').replaceAll(RegExp(r'[\\/:*?"<>|\x00-\x1f]'), '').trim();
    if (n.isEmpty || n.startsWith('.')) {
      n =
          'studio-diag-${t.year}${_two(t.month)}${_two(t.day)}-'
          '${_two(t.hour)}${_two(t.minute)}${_two(t.second)}.zip';
    }
    if (!n.toLowerCase().endsWith('.zip')) n = '$n.zip';
    return n;
  }

  static String _size(int bytes) => bytes >= 1024 * 1024
      ? '${(bytes / 1024 / 1024).toStringAsFixed(1)} MB'
      : '${(bytes / 1024).ceil()} KB';

  Future<void> _share(_Pack p) async {
    final r = RobotScope.read(context);
    try {
      final dir = await getTemporaryDirectory();
      final f = File('${dir.path}/${p.name}');
      await f.writeAsBytes(p.bytes, flush: true);
      final res = await SharePlus.instance.share(
        ShareParams(
          files: [XFile(f.path, mimeType: 'application/zip', name: p.name)],
          subject: p.name,
        ),
      );
      if (res.status == ShareResultStatus.unavailable) {
        r.toast('这部手机发不了，先点「存到手机」', bad: true);
      }
    } catch (e) {
      r.toast(describe(e), bad: true);
    }
  }

  Future<void> _save(_Pack p) async {
    final r = RobotScope.read(context);
    try {
      final uri = await FilePicker.saveFile(
        fileName: p.name,
        bytes: p.bytes,
        mimeType: 'application/zip',
      );
      if (uri == null) return;
      if (mounted) setState(() => _saved = true);
      r.toast('存好了');
    } catch (e) {
      r.toast(describe(e), bad: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final blk = studioBlocker(context);
    final p = _pack, doing = _doing;
    // 打好的包在手机里，断开了照样能发、能存
    final can = doing == null && (p != null || blk == null && !_missing);
    return SubPage(
      title: '反馈问题',
      who: false,
      lead: '打包 ${robotOf(context).duckName} 的运行记录，找人帮你看',
      children: [
        ?blk,
        if (_missing)
          fixBar('更新软件后才能打包', '去更新', () {
            push(context, const UpdatePage());
            setState(() => _missing = false); // 更新完回来可以再点
          })
        else if (_err != null)
          noteCard(_err!, warn: true),
        const SizedBox(height: 10),
        QButton('发给别人', busy: doing == 'share', onTap: can ? () => _go('share') : null),
        if (p != null || blk == null) footNote('里面有序列号和网络地址，只发给信得过的人'),
        const SizedBox(height: 12),
        QButton.light('存到手机', busy: doing == 'save', onTap: can ? () => _go('save') : null),
        if (doing != null && p == null)
          footNote('正在打包…')
        else if (p != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 8, 4, 0),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    '${_two(p.at.hour)}:${_two(p.at.minute)} 打好的，${_size(p.bytes.length)}'
                    '${_saved ? '' : '。离开这一页就没了，要留着先存到手机。'}',
                    style: tSmall.copyWith(height: 1.5),
                  ),
                ),
                const SizedBox(width: 12),
                if (doing == 'again')
                  const Text('正在打包…', style: tSmall)
                else if (doing == null && blk == null)
                  LinkText('重新打包', onTap: () => _go('again')),
              ],
            ),
          ),
        const SizedBox(height: 20),
        QGroup([
          QRow(
            title: '日志',
            sub: '它那边出了什么事',
            onTap: () => push(context, const MeSysLogsPage()),
          ),
          QRow(
            title: '指令记录',
            sub: 'App 给它发过什么',
            onTap: () => push(context, const CmdLogPage()),
          ),
        ]),
      ],
    );
  }
}
