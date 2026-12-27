import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import 'me_hw_common.dart';
import 'theme.dart';
import 'widgets.dart';

/// 「走路和站立模型」页用的：导入模型包、改名和删除的卡片、它说不行的原因换成一句能照着做的。
/// 接口（都要登录，照 microduck-replica studio/app.py、models.py 写的，真机上还没试过）：
///   POST /api/models/import?filename=<文件名>&name=<显示名，可空，最多 80 字>，正文是文件原始字节。
///     文件名只认 .zip / .tar.gz / .tgz 结尾，最大 64 MiB。包里要有 policy.onnx、manifest.json、
///     deployment-contract.json，它会先检查能不能用。成功回 {ok, data:<整份模型视图>}。
///     只是放进它的模型库，不换模型、它不动；要用是另一步（「用这个」）。
///   POST /api/models/op {op:'rename', id, name}（只改显示名）、{op:'delete', id}（内置的、正在用的删不了）。
/// 视图里：items[]{id, name, source(builtin|imported), allowed_slots, slots, installed, can_delete, reason}，
///   slots[]{slot, label, model_id, path, error, default_id, default_disabled, is_default}，
///   capabilities{import, select, rename, delete, reason, import_reason}。
/// 往它身上写文件、删文件都是点了并确认以后才做。

const _maxBytes = 64 * 1024 * 1024;
const _suffixes = ['.tar.gz', '.tgz', '.zip'];

String? _suffixOf(String name) {
  final low = name.toLowerCase();
  for (final s in _suffixes) {
    if (low.endsWith(s) && low.length > s.length) return s;
  }
  return null;
}

/// 传过去的文件名：它只用来认格式，不能带 / \ : ，最多 200 个字符；后缀统一成小写
String _sendName(String name, String suffix) {
  var stem = name.substring(0, name.length - suffix.length).replaceAll(RegExp(r'[/\\:\x00-\x1f]'), '_').trim();
  if (stem.isEmpty) stem = 'model';
  if (stem.length > 150) stem = stem.substring(0, 150);
  return '$stem$suffix';
}

/// 现在换不了模型的原因（原话，比如要先卸力）；能换是 null。
/// 老一些的软件没有 capabilities：当成能换，让它自己说行不行
String? modelSelectWhy(Map<String, dynamic>? view) {
  final c = mapOf(view?['capabilities']);
  if (c == null || c['select'] != false) return view?['reason']?.toString();
  return c['reason']?.toString() ?? view?['error']?.toString() ?? '没说原因';
}

/// 现在导入不了的原因（原话）；能导入是 null
String? modelImportWhy(Map<String, dynamic>? view) {
  final c = mapOf(view?['capabilities']);
  if (c == null || c['import'] != false) return null;
  return c['import_reason']?.toString() ?? c['reason']?.toString() ?? view?['error']?.toString() ?? '没说原因';
}

/// 原话里有左边这几个字，就说右边那句。从上往下，先对上的算
const _whys = <(String, String)>[
  ('回退也未确认', '没换成，原来的也没换回去。先别让它走，关机再开。'),
  ('已回退', '没换成，还是原来的模型'),
  ('没有可信', '它的软件不支持换模型'),
  ('运动模式', '标定没做完，还不能换模型'),
  ('回读失败', '它没回应，等一会儿再试'),
  ('卸力', '先扶住它，点右上角「卸力」，才能换'),
  ('引用', '正在用，先换成别的才能删'),
  ('重新导入', '这个模型的文件坏了，要重新导入'),
  ('模型库', '存模型的地方坏了，换不了也导入不了'),
  ('记录', '存模型的地方坏了，换不了也导入不了'),
  ('可见字符', '名字要 1 到 80 个字'),
  ('多个模型', '包里有好几个模型，一次只能导入一个'),
  ('不支持的', '包里有多余的文件，去掉再打包'),
  ('动作用途', '看不出这个模型管哪个动作，导入不了'),
  ('合同', '这个模型和它配不上，用不了'),
  ('HOME', '这个模型和它配不上，用不了'),
  ('舵机 P', '这个模型和它配不上，用不了'),
  ('预检', '这个模型和它配不上，用不了'),
  ('动作技能', '它还不会这个动作，用不了这个模型'),
  ('缺少', '包里少了文件，要重新打包'),
  ('上限', '这个包太大了'),
  ('导入失败', '这个包用不了，换一个试试'),
];

/// 它说不行的原因换成一句能照着做的；认不出来是 null
String? modelWhy(String raw) => _whys.where((w) => raw.contains(w.$1)).firstOrNull?.$2;

/// 删不了的原因
String modelKeepWhy(String raw) => raw.contains('引用') ? '正在用，先换成别的才能删' : '现在删不了，等一会儿再试';

/// 没做成，给人看的一句：它自己说的照 [modelWhy]，别的照 [describe]
String modelFail(Object e) {
  final raw = e is QError && e.code == 'studio' ? e.detail : null;
  return raw == null ? describe(e) : modelWhy(raw) ?? '没做成，再试一次';
}

/// 选一个模型包 → 检查后缀和大小 → 问一次 → 传给它。[onSending]：开始传了、传完了。
/// 返回 (view, said)：view = 传成功时它回的整份视图；said = 没成时的原话。没传就都是 null
Future<(Map<String, dynamic>?, String?)> importModelPackage(
  BuildContext context, {
  required void Function(bool on) onSending,
}) async {
  final r = RobotScope.read(context);
  final duck = r.duckNo;
  (Map<String, dynamic>?, String?) no(String why) {
    r.toast(why, bad: true);
    return (null, null);
  }

  PlatformFile? f;
  try {
    // 不按后缀过滤：安卓的选文件界面认不准 .tar.gz / .tgz，过滤了反而选不中。选完自己查后缀
    f = await FilePicker.pickFile();
  } catch (e) {
    describe(e); // 原话记进指令记录
    return no('选不了文件，再试一次');
  }
  if (f == null) return (null, null);
  final suffix = _suffixOf(f.name);
  if (suffix == null) return no('只能选 .zip 或 .tar.gz 的模型包');
  int? size;
  try {
    size = f.lengthSync() ?? await f.length();
  } catch (_) {
    size = null;
  }
  if (size == null) return no('读不了这个文件，换一个试试');
  if (size == 0) return no('这个文件是空的');
  if (size > _maxBytes) return no(_tooBig(size));
  if (!context.mounted) return (null, null);
  final got = await showModalBottomSheet<ModelEdit>(
    context: context,
    backgroundColor: Colors.transparent,
    isScrollControlled: true,
    builder: (_) => ModelNameSheet(
      title: '导入到 ${r.duckName}？',
      body: '${f!.name}\n要一两分钟，导入后不会自动换上',
      label: '名字（可以不填）',
      ok: '导入',
      allowEmpty: true,
    ),
  );
  if (got == null || duck != r.duckNo) return (null, null);
  final name = got.name;
  onSending(true);
  try {
    final Uint8List bytes;
    try {
      bytes = await f.readAsBytes();
    } catch (e) {
      describe(e);
      return no('读不了这个文件，换一个试试');
    }
    if (bytes.isEmpty) return no('这个文件是空的');
    if (bytes.length > _maxBytes) return no(_tooBig(bytes.length));
    final sendName = _sendName(f.name, suffix);
    final shown = <String, dynamic>{'filename': sendName, if (name.isNotEmpty) 'name': name, 'bytes': bytes.length};
    final t0 = DateTime.now();
    int ms() => DateTime.now().difference(t0).inMilliseconds;
    try {
      final b = await r.studio.upload(
        '/api/models/import?filename=${Uri.encodeQueryComponent(sendName)}'
        '${name.isEmpty ? '' : '&name=${Uri.encodeQueryComponent(name)}'}',
        bytes,
        timeout: const Duration(seconds: 180),
      );
      r.logCmd('POST /api/models/import', shown, 'Studio', 'ok', ms());
      if (duck == r.duckNo) r.toast('导入好了，要用就点「用这个」');
      return (b is Map ? mapOf(b['data']) : null, null);
    } catch (e) {
      r.logCmd('POST /api/models/import', shown, 'Studio', '失败：${describe(e)}', ms());
      if (duck == r.duckNo) r.toast(modelFail(e), bad: true);
      return (null, describe(e));
    }
  } finally {
    onSending(false);
  }
}

String _tooBig(int bytes) => '模型包不能超过 64 MB，这个有 ${(bytes / 1024 / 1024).toStringAsFixed(1)} MB';

typedef ModelEdit = ({String name, bool delete});

/// 改名或删除：弹一张卡片（就是「先问一次」）。取消、名字没变是 null。[keepWhy]：现在删不了的原因
Future<ModelEdit?> askModelEdit(BuildContext context, String current, {String? keepWhy}) async {
  final got = await showModalBottomSheet<ModelEdit>(
    context: context,
    backgroundColor: Colors.transparent,
    isScrollControlled: true,
    builder: (_) =>
        ModelNameSheet(title: '改名或删除', label: '名字', initial: current, ok: '保存', withDelete: true, keepWhy: keepWhy),
  );
  return got != null && !got.delete && got.name == current ? null : got;
}

/// 带一个输入框的确认卡片（样子照 confirmSheet）。点了确认返回输入的字（去掉两头空格），取消返回 null
class ModelNameSheet extends StatefulWidget {
  final String title, label, initial, ok;
  final String? body;

  /// [allowEmpty]：名字可以不填；[withDelete]：多一个「删除」键，[keepWhy] 是现在删不了的原因
  final bool allowEmpty, withDelete;
  final String? keepWhy;
  const ModelNameSheet({
    super.key,
    required this.title,
    this.body,
    required this.label,
    this.initial = '',
    required this.ok,
    this.allowEmpty = false,
    this.withDelete = false,
    this.keepWhy,
  });
  @override
  State<ModelNameSheet> createState() => _ModelNameSheetState();
}

class _ModelNameSheetState extends State<ModelNameSheet> {
  late final TextEditingController _c = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final can = widget.allowEmpty || _c.text.trim().isNotEmpty;
    return Padding(
      // 键盘出来时卡片整个往上让
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: Container(
        margin: const EdgeInsets.all(12),
        padding: const EdgeInsets.fromLTRB(20, 22, 20, 16),
        decoration: BoxDecoration(color: Q.card, borderRadius: BorderRadius.circular(26)),
        child: SafeArea(
          top: false,
          left: false, // 卡片居中，碰不到挖孔：左右不用再让，不然内容会偏到一边
          right: false,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(widget.title, style: tH2.copyWith(fontSize: 20)),
                if (widget.body != null) ...[const SizedBox(height: 8), Text(widget.body!, style: tBody)],
                const SizedBox(height: 12),
                TextField(
                  controller: _c,
                  maxLength: 80,
                  textInputAction: TextInputAction.done,
                  onChanged: (_) => setState(() {}),
                  decoration: InputDecoration(labelText: widget.label),
                ),
                const SizedBox(height: 8),
                QButton(
                  widget.ok,
                  height: 48,
                  onTap: can ? () => Navigator.pop<ModelEdit>(context, (name: _c.text.trim(), delete: false)) : null,
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    if (widget.withDelete) ...[
                      Expanded(
                        child: QButton(
                          '删除',
                          height: 48,
                          bg: Q.field,
                          fg: Q.dangerInk,
                          onTap: widget.keepWhy == null
                              ? () => Navigator.pop<ModelEdit>(context, (name: '', delete: true))
                              : null,
                        ),
                      ),
                      const SizedBox(width: 8),
                    ],
                    Expanded(child: QButton.soft('取消', onTap: () => Navigator.pop(context))),
                  ],
                ),
                if (widget.keepWhy != null) footNote(widget.keepWhy!),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
