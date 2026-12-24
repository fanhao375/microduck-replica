import 'package:fanduck/robot/updates.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> snap([Map<String, dynamic> more = const {}]) => {
  'ok': true, 'available': true, 'busy': false, 'ready': false, 'online_update': true,
  'installed': '2026.12.9', 'source_state': 'available',
  'candidate': {'version': '2026.12.20', 'changelog': '修了 IMU 校准'},
  'can_rollback': true, 'job': null,
  'native': {'service_available': true, 'active': false, 'submitting': false},
  ...more,
};

Map<String, dynamic> bundle(Map<String, dynamic> more) => {
  'native': {
    'service_available': true, 'available': true, 'supported': true, 'current': false, 'active': false,
    'submitting': false, 'restorable': false, 'bundle_schema': controllerBundle, 'phase': null, ...more,
  },
};

void main() {
  test('有新版：能一键更新', () {
    final v = UpdateView(snap());
    expect(v.newVersion, '2026.12.20');
    expect(v.canOnline && v.canCheck && v.canRollback, isTrue);
    expect(v.canDownload, isFalse);
  });
  test('正在装：什么都不能再点', () {
    final v = UpdateView(snap({'busy': true, 'job': {'phase': 'downloading', 'percent': 40}}));
    expect([v.canOnline, v.canCheck, v.canRollback, v.canInstall, v.canAutoCheck], everyElement(isFalse));
    expect(v.percent, 40);
    expect(v.message, contains('下载'));
  });
  test('已经是最新、查不到网：不给更新按钮，说法不一样', () {
    final same = UpdateView(snap({'source_state': 'up_to_date'}));
    final net = UpdateView(snap({'source_state': 'network_error', 'candidate': null}));
    expect(same.canOnline || net.canOnline, isFalse);
    expect(same.message, contains('最新'));
    expect(net.message, contains('还不知道'));
  });
  test('失败、退回旧版：把原因说出来', () {
    final v = UpdateView(snap({'job': {'phase': 'rolled_back', 'error': '网页没起来'}}));
    expect(v.failed, isTrue);
    expect(v.message, contains('网页没起来'));
  });
  test('老的更新服务：先下载，验证过才能装', () {
    final v = UpdateView(snap({'online_update': false}));
    expect(v.canOnline || v.canAutoCheck || v.canInstall, isFalse);
    expect(v.canDownload, isTrue);
    expect(UpdateView(snap({'online_update': false, 'ready': true})).canInstall, isTrue);
  });
  test('玩法组件：有旧备份要先恢复，允许直接升级的除外', () {
    expect(UpdateView(snap(bundle({}))).canNativeInstall, isTrue);
    expect(UpdateView(snap(bundle({'restorable': true}))).canNativeInstall, isFalse);
    expect(UpdateView(snap(bundle({'restorable': true, 'direct_upgrade': true}))).canNativeInstall, isTrue);
    expect(UpdateView(snap(bundle({'supported': false}))).canNativeInstall, isFalse);
  });
  test('玩法组件没装完：只能恢复，软件更新也先锁着', () {
    final v = UpdateView(snap(bundle({'active': true, 'phase': 'recovery_required'})));
    expect(v.canNativeRecover, isTrue);
    expect(v.canNativeInstall || v.canOnline || v.canRollback, isFalse);
  });
  test('装着新驱动：先恢复旧驱动才能退回上一版', () {
    final v = UpdateView(snap(bundle({'current': true, 'restorable': true, 'phase': 'completed'})));
    expect(v.canNativeRestore, isTrue);
    expect(v.canRollback, isFalse);
  });
  test('回包缺东西也不崩', () {
    for (final x in [null, 'x', <String, dynamic>{}, {'available': true, 'job': 3, 'native': []}]) {
      final v = UpdateView(x);
      expect(v.message, isNotEmpty);
      expect(v.nativeMessage, isNotEmpty);
      expect(v.canOnline || v.canNativeInstall, isFalse);
    }
  });
  // 一进页面它会自己查一次。这时 busy 是真的，job 却还是上一次的
  test('只是在查新版：不说正在安装，也不拿上次的事说', () {
    for (final job in <Map<String, dynamic>?>[
      null,
      {'operation': 'online', 'phase': 'completed', 'percent': 100, 'result': {'outcome': 'applied', 'to': '2026.12.9'}},
      {'operation': 'online', 'phase': 'rolled_back', 'error': '网页没起来'},
    ]) {
      final v = UpdateView(snap({'busy': true, 'catalog_checking': true, 'job': job}));
      expect(v.message, '正在检查…', reason: '$job');
      expect(v.percent, isNull);
      expect(v.failed, isFalse);
    }
  });
  test('没查成不是没更新成', () {
    final job = {'operation': 'check', 'phase': 'failed', 'error': '更新服务未完成操作；请检查服务和网络后重试'};
    final v = UpdateView(snap({'source_state': 'network_error', 'candidate': null, 'job': job}));
    expect(v.failed, isFalse);
    expect(v.message, contains('没查成'));
    // 过几天自己查到了
    expect(UpdateView(snap({'job': job})).message, '有新版');
  });
  test('更新过以后又出新版：说有新版，不说已经更新到旧的那一版', () {
    for (final op in ['online', 'install', 'rollback']) {
      final job = {'operation': op, 'phase': 'completed', 'result': {'outcome': 'applied', 'to': '2026.12.9'}};
      expect(UpdateView(snap({'job': job})).message, '有新版', reason: op);
      expect(UpdateView(snap({'job': job, 'source_state': 'up_to_date'})).message, contains('2026.12.9'), reason: op);
    }
  });
  test('开着「开始走路」不让装：说在 App 里点哪里', () {
    final v = UpdateView(snap({'job': {'operation': 'online', 'phase': 'waiting_validation', 'error': '运动模型正在接管，请退出模型后重新验证'}}));
    expect(v.message, contains('站立锁定'));
    expect(v.message, isNot(contains('模型')));
  });
  test('装不了玩法组件：不照搬原话；有新版先更新，没有就说现在装不了', () {
    const why = '当前小助手未提供受信任的主程序更新服务，请先安装匹配的网页 / 语音软件包';
    final n = {'native': {'service_available': false, 'reason': why}};
    expect(UpdateView(snap(n)).nativeMessage, '先更新上面的软件');
    expect(UpdateView(snap({...n, 'source_state': 'up_to_date'})).nativeMessage, '现在装不了');
  });
  test('奇奇萌软件：不提示新版、什么都不让装，只说用电脑版', () {
    for (final x in [
      {'installed': '2026.12.903', 'candidate': {'version': '2026.12.905', 'changelog': '奇奇萌版'}},
      {'installed': '2026.12.905', 'candidate': null, 'source_state': 'up_to_date'},
      {'installed': '2026.12.903', 'candidate': null, 'source_state': 'network_error'},
      // 装的是上游版，但更新来源是奇奇萌
      {'installed': '2026.12.3', 'candidate': {'version': '2026.12.905'}},
      {'installed': '2026.12.903', 'staged': {'version': '2026.12.905'}, 'ready': true},
      {'installed': '2026.12.903', 'online_update': false},
      {'installed': '2026.12.903', 'job': {'operation': 'online', 'phase': 'failed', 'error': '没下载成'}},
    ]) {
      final v = UpdateView(snap({...bundle({}), ...x}));
      expect(v.qiqimeng, isTrue, reason: '$x');
      expect([v.newVersion, v.changelog], everyElement(isNull), reason: '$x');
      expect(
        [v.canAutoCheck, v.canCheck, v.canOnline, v.canDownload, v.canValidate, v.canInstall, v.canRollback, v.canNativeInstall, v.canNativeRestore, v.failed],
        everyElement(isFalse),
        reason: '$x',
      );
      expect(v.message, contains('要更新请用电脑版'), reason: '$x');
    }
  });
  test('奇奇萌软件：正在装的进度照常说，玩法组件装到一半还能恢复', () {
    final busy = UpdateView(snap({'installed': '2026.12.903', 'busy': true, 'job': {'phase': 'swapping', 'percent': 60}}));
    expect(busy.message, contains('别断电'));
    expect(busy.percent, 60);
    final stuck = UpdateView(snap({'installed': '2026.12.903', ...bundle({'active': true, 'phase': 'recovery_required'})}));
    expect(stuck.canNativeRecover && stuck.nativeStuck, isTrue);
  });
  test('上游的版本号不会认成奇奇萌', () {
    for (final x in ['2026.12.9', '2026.12.20', '2026.12.90', '2026.12.900', '2026.10.3101', '2026.12.9050', '2026.12.905-rc1']) {
      expect(UpdateView(snap({'installed': x, 'candidate': null})).qiqimeng, isFalse, reason: x);
    }
  });
}
