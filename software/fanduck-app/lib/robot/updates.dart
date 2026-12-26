/// 软件更新：Studio 的 /api/updates 快照 → 界面上说什么、哪些按钮能点。
/// 规则照 fanhao375/microduck-replica（2026.12.20）的 web/updates-ui-state.js；真正能不能装由 microduck 自己再查一遍。
library;

Map<String, dynamic> _map(dynamic v) => v is Map ? Map<String, dynamic>.from(v) : const {};

final _cn = RegExp('[\u4e00-\u9fff]');

String? _str(dynamic v) {
  final s = v?.toString().trim() ?? '';
  return s.isEmpty ? null : s;
}

const _installing = '正在安装，别断电', _holding = '正在安装，托稳它，别断电', _restoring = '正在恢复，托稳它，别断电';

const updatePhases = <String, String>{
  'queued': '正在检查',
  'uploading': '正在下载',
  'checking': '正在检查',
  'downloading': '正在下载',
  'downloaded': '下载好了',
  'preflight': '正在检查',
  'verifying': '正在检查',
  'extracting': '正在检查',
  'swapping': _installing,
  'applying': _installing,
  'health_gate': _installing,
  'committing': _installing,
  'rolling_back': '正在退回上一版，别断电',
  'recovering': _installing, // 已经交给它自己装了，这边在等结果
  'completed': '做完了',
  'failed': '没更新成',
  'interrupted': '没更新完，点「检查更新」看看',
  'waiting_validation': '下载好了，点「重新验证」',
  'rolled_back': '没装成，已经退回旧版',
};

const nativePhases = <String, String>{
  'prepared': _holding,
  'guarding': _holding,
  'guarded': _holding,
  'replacing': _holding,
  'replaced': _holding,
  'verifying': _holding,
  'verified_commissioning': _holding,
  'restoring_normal': _holding,
  'verified_motion': _holding,
  'factory_handoff_pending': _holding,
  'completed': '做完了',
  'rolled_back': '没装成，已经恢复旧的',
  'recovering': _restoring,
  'restoring': _restoring,
  'old_restored': '旧的恢复了，等它启动',
  'recovery_required': '没更新完，托稳、卸力后点「继续恢复」',
};

/// 装玩法组件的包才有的标记：有它才有「恢复旧的」
const controllerBundle = 'microduck-controller-payload/1';

/// 奇奇萌自己发的软件，版本号最后一段固定用 901–999（如 2026.12.905），上游不用这一段
final _qiqimeng = RegExp(r'^\d+\.\d+\.9(0[1-9]|[1-9]\d)$');

class UpdateView {
  final Map<String, dynamic> raw;
  UpdateView(dynamic v) : raw = _map(v);

  Map<String, dynamic> get job => _map(raw['job']);
  Map<String, dynamic> get native => _map(raw['native']);
  Map<String, dynamic> get staged => _map(raw['staged']);

  bool get available => raw['available'] == true;
  bool get busy => raw['busy'] == true;

  /// 只是在查有没有新版，没在装。这时 job 还是上一次的，不能照它说
  bool get _checking => raw['catalog_checking'] == true;

  /// 能一键在线更新（老的更新服务只能先下载、再验证、再装）
  bool get online => raw['online_update'] == true;
  String? get installed => _str(raw['installed']);
  String? get stagedVersion => _str(staged['version']);
  bool get ready => raw['ready'] == true;
  String? get phase => _str(job['phase']);
  num? get percent {
    final p = job['percent'];
    return busy && !_checking && p is num && p.isFinite ? p.clamp(0, 100) : null;
  }

  /// 这只装的是奇奇萌软件，或者它的更新来源是奇奇萌：更新用电脑版（奇奇萌 App 里也只能看），这边不提示也不让装。
  /// 正在装的进度、装到一半的恢复照常给，不然会卡在半路
  bool get qiqimeng => [
    installed,
    stagedVersion,
    _str(_map(raw['candidate'])['version']),
  ].any((v) => v != null && _qiqimeng.hasMatch(v));

  /// 有没有可以升的新版本
  String? get newVersion {
    if (qiqimeng) return null;
    final v = _str(_map(raw['candidate'])['version']);
    return raw['source_state'] == 'available' && v != installed ? v : null;
  }

  String? get changelog => newVersion == null ? null : _str(_map(raw['candidate'])['changelog']);

  DateTime? get checkedAt {
    final at = raw['catalog_checked_at'];
    return at is num && at > 0 ? DateTime.fromMillisecondsSinceEpoch((at * 1000).round()) : null;
  }

  /// 上次没更新成：界面用提醒色。没查成不算
  bool get failed => !busy && !qiqimeng && job['operation'] != 'check' && const {'failed', 'interrupted', 'rolled_back', 'waiting_validation'}.contains(phase);

  String get message {
    if (qiqimeng && !busy) return '这只装的是奇奇萌软件。要更新请用电脑版';
    if (!available) return '现在更新不了。过会儿再试，或者用电脑版。';
    final err = _plain(_str(job['error']));
    if (busy) {
      if (_checking) return '正在检查…';
      final t = updatePhases[phase] ?? _installing;
      return t.contains('别断电') ? t : '$t…';
    }
    if (failed) return '${updatePhases[phase]}${err == null ? '' : '：$err'}';
    final result = _map(job['result']);
    // 又有新版了，上次更新到哪一版就不说了
    if (newVersion == null && phase == 'completed' && const {'applied', 'already_current'}.contains(result['outcome'])) {
      final v = _str(result['to']) ?? installed ?? '';
      if (job['operation'] == 'rollback') return '已经退回 $v';
      if (const {'install', 'online'}.contains(job['operation'])) return '已经更新到 $v';
    }
    if (raw['source_state'] == 'installed_unknown') return '现在的版本读不到，过会儿再检查';
    if (newVersion != null) return '有新版';
    if (ready) return '下载好了，可以安装';
    return switch (raw['source_state']) {
      'up_to_date' => '已经是最新的',
      'no_release' => '还没有新版',
      'network_error' => '没查成，它连不上外网。还不知道有没有新版。',
      _ => '点「检查更新」看看有没有新版',
    };
  }

  /// 它说的原因里 App 上没有的叫法，换成在 App 里能照着做的
  static String? _plain(String? err) {
    if (err == null || !_cn.hasMatch(err)) return null;
    if (err.contains('运动模型正在接管')) return '先去「遥控」页点「站立锁定」，再来一次';
    if (err.contains('无法确认运动模型')) return '它还没准备好，等一会儿再试';
    return err;
  }

  /// 玩法组件装到一半停了，没收尾。半路断电时它的记录停在当时那一步，不一定会写成 recovery_required
  bool get nativeStuck => native['active'] == true && native['submitting'] != true;

  bool get _nativeBusy => native['active'] == true || native['submitting'] == true;
  bool get _idle => available && !busy && !qiqimeng;

  /// 刚进页面时自动查一次新版（只读，不下载不安装）
  bool get canAutoCheck => _idle && online && !_nativeBusy;
  bool get canCheck => _idle;
  bool get canOnline => _idle && !_nativeBusy && online && installed != null && newVersion != null;
  bool get canDownload => _idle && !online && newVersion != null;
  bool get canValidate => _idle && stagedVersion != null;
  bool get canInstall => _idle && !_nativeBusy && ready;
  bool get canRollback => _idle && !_nativeBusy && native['restorable'] != true && raw['can_rollback'] == true;

  // ---------- 玩法组件（电脑版里叫「配套驱动」）
  bool get isBundle => native['bundle_schema'] != null;
  String get nativeName => '玩法组件';
  bool get nativeWarn =>
      native['active'] == true && native['phase'] == 'recovery_required' || native['phase'] == 'rolled_back';
  String? get nativeError => _str(native['request_error']);

  String get nativeMessage {
    final n = native;
    final why = _str(n['reason']);
    final p = n['phase'];
    // 装不了的原因是它的原话，看不懂；有新版就先更新，没有就是现在装不了
    final cant = newVersion != null ? '先更新上面的软件' : '现在装不了';
    if (n.isEmpty) return cant;
    if (n['active'] == true) {
      return '${nativePhases[p] ?? nativePhases['recovery_required']}${why == null || !_cn.hasMatch(why) ? '' : '。$why'}';
    }
    if (n['submitting'] == true) return '稍等…';
    if (n['service_available'] != true) return cant;
    if (n['current'] == true) return '装好了';
    if (isBundle && p == 'restored') return '已经恢复成旧的';
    if (n['available'] != true) return '现在的软件里没有可以装的';
    if (n['supported'] != true) return why ?? '现在的版本对不上，装不了';
    if (p == 'rolled_back') return '没装成，已经恢复旧的${why == null ? '' : '。$why'}';
    return '有新的可以装';
  }

  bool get _nativeIdle => native['service_available'] == true && !busy && native['submitting'] != true;
  bool get canNativeInstall =>
      _nativeIdle &&
      !qiqimeng &&
      native['available'] == true &&
      native['supported'] == true &&
      native['current'] != true &&
      native['active'] != true &&
      (native['restorable'] != true || native['direct_upgrade'] == true);
  bool get canNativeRecover => _nativeIdle && native['active'] == true;
  bool get canNativeRestore =>
      _nativeIdle &&
      !qiqimeng &&
      native['supported'] == true &&
      native['bundle_schema'] == controllerBundle &&
      native['restorable'] == true &&
      (native['current'] == true || native['phase'] == 'completed') &&
      native['active'] != true;
}
