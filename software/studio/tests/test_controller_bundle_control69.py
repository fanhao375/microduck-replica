"""配套驱动 control.69（公版 2026.12.9）：前一版是 2026.12.9 候选版的 control.68（没有正式发布，但有卡装过）。

control.69 的 robotd / padd / mediad 都从源码提交 79e1cb80 重新编（mediad 的代码跟 .68 一样，仍和 robotd 成对装）；
记录布局还是第 6 种（.68 起：情绪文件 26 份 + 许可说明），情绪文件和 .68 装的逐字节相同。.68 卡都要能在网页上直接装 .69，
恢复回到 .68：
  (a) 小助手认得 .68 那一套：robotd 是可以替换 / 恢复回去的旧程序（接口 73）、认得的配套驱动目标（第 6 种布局、可以直接升级）；
      它的 padd 只在和 .68 的 robotd 配成一套时才算旧 padd；2026.12.9 候选版的更新器打的恢复标记也认。
  (b) 候选版网页装 .68 留下的已完成记录（这里用候选版的代码原样，tests/fixtures/controller_bundle_20261209.py，
      在公版 1104 出厂 .48 卡上真的装一遍）：直接升级，之后恢复回 .68；用户文件、按键设置文件一个字节不动；
      情绪文件是 .68 装的，本版接手时记成原来就有，恢复回 .68 时原样留着（.68 本来就要它们）。
  (c) 没有记录、磁盘上就是 .68 那一套（有出厂标记，或者没有）：同样直接装、恢复回 .68。
  (d) 装失败、带不起走路模型、写任何一个文件时断电：整套退回 .68，之后还能再装。
"""
import contextlib
import hashlib
import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

from tests import test_controller_bundle as tcb

legacy, C = tcb.legacy, tcb.C
SHA = lambda data: hashlib.sha256(data).hexdigest()
REAL68 = {'robotd': '8a789d597678766f71bb2aa2ee9674b56e16a1e2a2e1c21283299fc7646ef9d5',
          'padd': '1eebb7d3b35d2742e3329fa1eef3f06cadb296c9a40a1c9e5636e2518bc5c9b6',
          'mediad': '439245029ce625f89902db323b251394ceac92fedca214b37b2f218ec62099b8'}
SOURCE68 = Path(__file__).resolve().parent / 'fixtures/controller_bundle_20261209.py'
spec = importlib.util.spec_from_file_location('controller_bundle_20261209', SOURCE68)
OLD68_C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(OLD68_C)
C68, PAD68, MEDIA68 = tcb.C68, tcb.PAD68, tcb.MEDIA68
HOTFIX = b'\n[laser]\ncolor = "green"\n'
PAD_SETTINGS_AFTER = b'{"mouth_percent": 60, "head_rad": 2.5}\n'
PAD_KEYS = '/etc/robot/feetech-ft5/pad-keys.json'
PAD_KEYS_BODY = b'{"schema":"microduck-pad-keys/1"}'


class Pins(unittest.TestCase):
    """(a)"""

    def test_fixture_is_the_2026_12_9_candidate_module(self):
        # git 1cb4fc74（候选版 control.68 的冻结提交）的 software/studio/deploy/controller_bundle.py（按 LF 算）
        self.assertEqual(SHA(SOURCE68.read_bytes().replace(b'\r\n', b'\n')),
                         'cf3f93066dae1561ad033866b6d428d0e2b5eea5e11183f6df63cf371887d4f8')
        self.assertEqual({k: getattr(OLD68_C, k.upper() + '_SHA256') for k in REAL68}, REAL68)
        self.assertEqual(OLD68_C.ROBOTD_BUILD, 'replica-0232-feetech-control.68')

    def test_control68_is_a_direct_predecessor(self):
        N = legacy.N
        self.assertEqual(C.VECTOR_68, REAL68)
        self.assertEqual(N.LEGACY_CONTROL68_SHA256, REAL68['robotd'])
        self.assertIn(REAL68['robotd'], N.SUPPORTED_SHA256)
        self.assertEqual(N.PREDECESSOR_IPC_API[REAL68['robotd']], 73)
        row = C.vectors()[REAL68['robotd']]
        self.assertEqual((row['layout'], row['direct'], row['padd'], row['mediad']), (6, True, REAL68['padd'], REAL68['mediad']))
        self.assertEqual(row['services'], OLD68_C.vectors()[REAL68['robotd']]['services'])
        # .68 的 padd 只和 .68 的 robotd 一起才算旧 padd
        self.assertNotIn(REAL68['padd'], C.SUPPORTED_PADD_SHA256)
        self.assertTrue(C.old_padd(REAL68['padd'], REAL68['robotd']))
        self.assertFalse(C.old_padd(REAL68['padd'], C.VECTOR_66['robotd']))
        self.assertIn(REAL68['mediad'], C.SUPPORTED_MEDIAD_SHA256)
        self.assertIn(REAL68['padd'], C.RUNTIME_WRITING_PADD_SHA256)
        self.assertIn(REAL68['robotd'], C.BundleTransaction.restore_updaters())
        self.assertEqual(C.ROBOTD_BUILD, 'replica-0232-feetech-control.69')
        for name in REAL68:
            self.assertNotEqual(getattr(C, name.upper() + '_SHA256'), REAL68[name], name)
        # 记录布局没变：第 6 种和候选版写的逐项相同，支撑文件（含情绪许可说明）逐字节相同，情绪文件表相同
        self.assertEqual(C.LAYOUT, 6)
        self.assertEqual(OLD68_C.LAYOUT, 6)
        self.assertEqual(C.BundleTransaction.paths(None), OLD68_C.BundleTransaction.paths(None))
        self.assertEqual(C.BundleTransaction.support(), OLD68_C.BundleTransaction.support())
        self.assertEqual(C.EMOTION_FILES, OLD68_C.EMOTION_FILES)
        self.assertEqual(C.EMOTION_NOTICE, OLD68_C.EMOTION_NOTICE)
        # .66 还是直接升级的前一版（从 .66 直接装本版的测试在 tests/test_controller_bundle_control68.py）
        self.assertTrue(C.vectors()[C.VECTOR_66['robotd']]['direct'])


class Control69(tcb.BundleTransaction):
    """(b)(c)(d)"""

    def setUp(self):
        super().setUp()
        N = legacy.N
        patch = mock.patch.multiple(N, SUPPORTED_SHA256=(*N.SUPPORTED_SHA256, SHA(C68)),
                                    PREDECESSOR_IPC_API={**N.PREDECESSOR_IPC_API, SHA(C68): 73})
        patch.start()
        self.addCleanup(patch.stop)
        vector = mock.patch.multiple(C, VECTOR_68={'robotd': SHA(C68), 'padd': SHA(PAD68), 'mediad': SHA(MEDIA68)},
                                     PAIRED_PADD_SHA256={SHA(C68): SHA(PAD68)},
                                     SUPPORTED_MEDIAD_SHA256=(*C.SUPPORTED_MEDIAD_SHA256, SHA(MEDIA68)),
                                     RUNTIME_WRITING_PADD_SHA256=(*C.RUNTIME_WRITING_PADD_SHA256, SHA(PAD68)))
        vector.start()
        self.addCleanup(vector.stop)
        self.w.hello_apis[C68] = 73
        original = self.w.run

        def run(argv):
            if argv == [legacy.TARGET, 'deployment-info'] and self.w.path(legacy.TARGET).read_bytes() == C68:
                return 0, json.dumps(tcb.DEPLOYMENT68_FIXTURE), ''
            return original(argv)
        self.w.run = run

    # ---- 起点 ----

    def old_code(self):
        """候选版的代码原样跑的时候：它自己冻结的目标换成 .68 那一套的替身。"""
        pins = {k: v for k, v in tcb.frozen_pins().items() if hasattr(OLD68_C, k)}
        pins.update(ROBOTD_SHA256=SHA(C68), ROBOTD_SIZE=len(C68), ROBOTD_SOURCE='8' * 40,
                    PADD_SHA256=SHA(PAD68), PADD_SIZE=len(PAD68), PADD_SOURCE='8' * 40,
                    MEDIAD_SHA256=SHA(MEDIA68), MEDIAD_SIZE=len(MEDIA68), MEDIAD_SOURCE='8' * 40,
                    LEGACY_ROBOTD_SHA256=SHA(legacy.PUBLISHED))
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.multiple(legacy.N, REVIEWED_SHA256=SHA(C68), REVIEWED_SIZE=len(C68),
                                                BUILD='replica-0232-feetech-control.68', IPC_API=73,
                                                DEPLOYMENT_INFO=tcb.DEPLOYMENT68_FIXTURE))
        stack.enter_context(mock.patch.multiple(
            OLD68_C, **pins,
            mapping_status=mock.Mock(return_value={'ok': True, 'version': 1, 'status': {'output_blocked': False}}),
            media_hello=mock.Mock(return_value=3), media_signaling=mock.Mock(return_value=True)))
        return stack

    def install68(self):
        """候选版的网页安装：公版 1104 出厂 .48 卡上装 .68，留下它真实写出的第 6 种布局记录（情绪文件是它装的）。"""
        support = self.factory48()
        directory = self.release + '/studio/deploy/native/'
        with self.old_code():
            self.w.path(directory + 'robotd').write_bytes(C68)
            self.w.path(directory + 'padd').write_bytes(PAD68)
            self.w.path(directory + 'mediad').write_bytes(MEDIA68)
            self.w.path(directory + 'manifest.json').write_text(json.dumps(legacy.N.native_manifest('2026.10.28', C68)))
            self.w.path(directory + 'controller-manifest.json').write_text(
                json.dumps(OLD68_C.bundle_manifest('2026.10.28', C68, PAD68, MEDIA68)))
            self.assertEqual(self.update(module=OLD68_C), 0, self.ctx.stdout.lines()[-1:])
        record = self.journal()
        self.assertEqual((record['phase'], record['layout'], record['target_robotd']), ('completed', 6, SHA(C68)))
        self.assertEqual([r['sha256'] for r in record['records'][:3]], [SHA(tcb.C48), SHA(tcb.PAD48), SHA(tcb.MEDIA)])
        rows = {r['path']: r for r in record['records']}
        self.assertFalse(any(rows[row['path']]['existed'] for row in C.EMOTION_FILES.values()))
        self.publish_new_payload()
        return support, record

    def disk68(self, marker=True):
        """没有记录、磁盘上就是 .68 那一套（跟随模型、四个服务、情绪文件都在、在跑）；marker：带出厂标记。"""
        self.factory_vector(C68, PAD68, MEDIA68, follow=True, services=True, emotions=True)
        for path in C.NEW_STATE_DIRS:
            state = self.w.path(path)
            state.mkdir(parents=True, exist_ok=True)
            (state / 'started').write_text('boot')
        if marker:
            with self.old_code():
                transaction = OLD68_C.BundleTransaction(legacy.H, legacy.H.Op(self.ctx, 'robotd-update'), self.release, legacy.N)
                body = OLD68_C.factory_marker('2026.12.9', transaction.targets())
            path = self.w.path(C.FACTORY)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            path.chmod(0o644)
        self.publish_new_payload()

    def reboot_like_the_duck(self):
        gamesir = self.w.units.get('gamesir-xboxd')
        self.w.reboot()
        if gamesir is None:
            self.w.units.pop('gamesir-xboxd', None)
        else:
            self.w.units['gamesir-xboxd'] = gamesir
        transaction = C.BundleTransaction(legacy.H, legacy.H.Op(self.ctx, 'robotd-update'), self.release, legacy.N)
        path = self.w.path(legacy.N.PROTECTED)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({unit: transaction.unit(unit) for unit in ('robotd', 'padd')}))

    def user_files(self):
        return {p: (self.w.path(p).read_bytes() if self.w.path(p).exists() else None)
                for p in (*legacy.FILES, C.PAD_SETTINGS, PAD_KEYS)}

    def owner_edits(self):
        """用 .68 时改过的：主程序配置、手柄设置、按键设置文件。"""
        config = self.w.path(legacy.FILES[0])
        config.write_bytes(config.read_bytes() + HOTFIX)
        for path, body in ((C.PAD_SETTINGS, PAD_SETTINGS_AFTER), (PAD_KEYS, PAD_KEYS_BODY)):
            target = self.w.path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
        return self.user_files()

    def status(self):
        self.assertEqual(self.update('status'), 0, self.ctx.stdout.lines()[-1:])
        return self.ctx.stdout.lines()[-1]['detail']

    def assert_emotions_present(self):
        for name, data in tcb.EMOTION_DATA.items():
            self.assertEqual(self.w.path(C.EMOTION_FILES[name]['path']).read_bytes(), data, name)
        self.assertEqual(self.w.path(C.EMOTION_NOTICE_PATH).read_bytes(), C.EMOTION_NOTICE)

    def assert_68_set_running(self):
        for path, data in ((C.ROBOTD, C68), (C.PADD, PAD68), (C.MEDIAD, MEDIA68)):
            self.assertEqual(self.w.path(path).read_bytes(), data, path)
        self.assert_services_installed()
        for path in C.NEW_STATE_DIRS:
            self.assertTrue(self.w.path(path).is_dir(), path)
        for name, data in tcb.MODELS.items():
            self.assertEqual(self.w.path(C.DETECTOR_FILES[name]['path']).read_bytes(), data)
        self.assert_emotions_present()                     # .68 那一套本来就带情绪文件
        self.assertTrue(all(self.w.units[u] == 'active' for u in ('padd', 'duck-echo', 'microduck-studio', 'mediad')))
        self.assertEqual(self.w.live_mode, 'motion')
        self.assertEqual(json.loads(self.w.path(C.RUNTIME).read_text())['pid'], self.w.generations['padd'])

    def assert_69_installed(self):
        for path, data in ((C.ROBOTD, legacy.NEW), (C.PADD, tcb.NEW_PAD), (C.MEDIAD, tcb.NEW_MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(), data, path)
        self.assert_services_installed()
        self.assert_emotions_present()

    # ---- (b) 候选版装 .68 留下的已完成记录 ----

    def test_completed68_record_upgrades_directly_and_restores_to_68(self):
        support, record = self.install68()
        self.reboot_like_the_duck()
        files = self.owner_edits()
        detail = self.status()
        self.assertIs(detail['direct_upgrade'], True)
        self.assertTrue(detail['restorable'])
        self.assertTrue(detail['running_verified'])
        self.assertFalse(detail['bundle_current'])
        self.assertNotIn('reason', detail)
        raw = self.w.path(C.JOURNAL).read_bytes()
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        new = self.journal()
        self.assertEqual((new['phase'], new['layout'], new['target_robotd']), ('completed', 6, SHA(legacy.NEW)))
        self.assertNotEqual(new['transaction_id'], record['transaction_id'])
        self.assertEqual([r['sha256'] for r in new['records'][:3]], [SHA(C68), SHA(PAD68), SHA(MEDIA68)])
        self.assertEqual(json.loads(self.w.path(C.STATE + '/' + record['transaction_id'] + '/journal.json').read_bytes()),
                         json.loads(raw))
        rows = {r['path']: r for r in new['records']}
        for component in C.SERVICE_COMPONENTS:
            self.assertTrue(rows[component['path']]['existed'])
        for row in C.EMOTION_FILES.values():
            self.assertTrue(rows[row['path']]['existed'])          # .68 装的：本版接手时原来就有
        self.assertTrue(rows[C.EMOTION_NOTICE_PATH]['existed'])
        self.assertTrue(all(new['accounts'].values()) and all(new['state_dirs'].values()))
        self.assert_69_installed()
        self.assertEqual([seen[:2] for seen in self.w.hello_seen[-2:]], [(legacy.NEW, 'commissioning'), (legacy.NEW, 'motion')])
        self.assertEqual(self.user_files(), files)
        detail = self.status()
        self.assertTrue(detail['bundle_current'])
        self.assertTrue(detail['restorable'])
        # 恢复：回到 .68 那一套（不是 .48），情绪文件留着，四个服务、账户、状态目录照常
        self.assertEqual(self.update('restore'), 0, self.ctx.stdout.lines()[-1:])
        self.assert_68_set_running()
        self.assertEqual(self.w.hello_seen[-2:], [(C68, 'commissioning', 73), (C68, 'motion', 73)])
        self.assertEqual(self.user_files(), files)
        self.assert_restored_and_retired(new['transaction_id'])
        detail = self.status()
        self.assertEqual((detail['phase'], detail['bundle_current'], detail['restorable']), ('idle', False, False))
        self.assertTrue(detail['running_verified'])
        # 还能再装
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        self.assert_69_installed()

    def test_restore_refuses_when_the_owner_edits_the_config_after_install(self):
        """装好 .69 以后又改了主程序配置：恢复在动手之前就拒、什么都不停（规则不变）。"""
        self.install68()
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        raw = self.w.path(C.JOURNAL).read_bytes()
        config = self.w.path(legacy.FILES[0])
        config.write_bytes(config.read_bytes() + b'\n[camera_ae]\nmax_exposure_lines = 1600\n')
        calls = list(self.lifecycle())
        with self.assertRaises(legacy.H.Stop) as error:
            self.update('restore')
        self.assertEqual(error.exception.result, 'native_user_files_changed')
        self.assertEqual(self.lifecycle(), calls)
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(), raw)
        self.assert_69_installed()

    def test_restore68_interrupted_under_the_candidate_is_finished_by_this_version(self):
        """候选版的代码开始「恢复旧配套驱动」、刚写下恢复起点就断电（恢复标记写的是 .68 的 robotd）：本版接着恢复完。"""
        support, record = self.install68()

        class PowerLoss(BaseException):
            pass
        with self.old_code(), mock.patch.object(OLD68_C.BundleTransaction, 'restore', side_effect=PowerLoss), \
                self.assertRaises(PowerLoss):
            self.update('restore', module=OLD68_C)
        self.publish_new_payload()
        record = self.journal()
        self.assertEqual((record['phase'], record['active'], record['restore_updater_sha256']), ('restoring', True, SHA(C68)))
        self.assertTrue(self.status()['active'])
        with self.assertRaises(legacy.H.Stop):
            self.update()
        self.assertEqual(self.update('recover'), 0, self.ctx.stdout.lines()[-1:])
        self.assert_original48(support)
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        self.assertEqual(self.journal()['records'][0]['sha256'], SHA(tcb.C48))

    # ---- (c) 没有记录、磁盘上就是 .68 ----

    def test_disk68_with_or_without_marker_installs_69_and_restores_to_68(self):
        for marker in (True, False):
            fixture = Control69()
            fixture.setUp()
            try:
                with self.subTest(marker=marker):
                    fixture.disk68(marker)
                    files = fixture.owner_edits()
                    detail = fixture.status()
                    self.assertTrue(detail['running_verified'])
                    self.assertTrue(detail['available'])
                    self.assertFalse(detail['bundle_current'])
                    self.assertFalse(detail['restorable'])
                    self.assertEqual(fixture.update(), 0, fixture.ctx.stdout.lines()[-1:])
                    new = fixture.journal()
                    self.assertEqual((new['phase'], new['layout']), ('completed', 6))
                    self.assertEqual([r['sha256'] for r in new['records'][:3]], [SHA(C68), SHA(PAD68), SHA(MEDIA68)])
                    self.assertEqual('factory_origin' in new, marker)
                    fixture.assert_69_installed()
                    self.assertEqual(fixture.user_files(), files)
                    self.assertEqual(fixture.update('restore'), 0, fixture.ctx.stdout.lines()[-1:])
                    fixture.assert_68_set_running()
                    self.assertEqual(fixture.user_files(), files)
                    self.assertEqual(fixture.update(), 0, fixture.ctx.stdout.lines()[-1:])
                    fixture.assert_69_installed()
            finally:
                fixture.doCleanups()

    def test_padd68_next_to_another_robotd_is_refused(self):
        """.68 的 padd 只和 .68 的 robotd 一起才算旧 padd：没有记录、磁盘上 robotd 是 .62 的照旧在动手之前拒绝。"""
        self.accept62()
        self.publish_new_payload()
        self.factory_vector(tcb.C62, PAD68, tcb.MEDIA62, follow=True, services=True)
        before = {p: self.w.path(p).read_bytes() for p in (C.ROBOTD, C.PADD, C.MEDIAD)}
        calls = list(self.lifecycle())
        with self.assertRaises(legacy.H.Stop):
            self.update()
        self.assertEqual({p: self.w.path(p).read_bytes() for p in before}, before)
        self.assertEqual(self.lifecycle(), calls)
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    # ---- (d) 装失败 ----

    def test_failed_install_rolls_back_to_68(self):
        self.disk68()
        files = self.owner_edits()
        self.w.hello_apis[legacy.NEW] = 44
        self.assertEqual(self.update(), 5, self.ctx.stdout.lines()[-1:])
        self.assertEqual(self.ctx.stdout.lines()[-1]['detail']['phase'], 'restored')
        self.assert_68_set_running()
        self.assertEqual(self.user_files(), files)
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.w.hello_apis[legacy.NEW] = 62
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        self.assert_69_installed()

    def test_new_driver_without_walk_policy_rolls_back_to_68(self):
        self.install68()
        self.w.health_answer = {'healthy': False, 'reason': 'policy unavailable; holding the pose'}
        self.assertEqual(self.update(), 5, self.ctx.stdout.lines()[-1:])
        self.assertEqual(self.ctx.stdout.lines()[-1]['detail']['phase'], 'restored')
        self.assert_68_set_running()


# 只跑上面写的这几项：基类（tests/test_controller_bundle.py）的用例在那边跑
for _name in dir(tcb.BundleTransaction):
    if _name.startswith('test_') and _name not in vars(Control69):
        setattr(Control69, _name, None)


class PowerLossFrom68(unittest.TestCase):
    """从 .68 直接装 .69 时写到任何一个文件断电：「恢复未完成的配套驱动更新」把 .68 那一套整套写回来；之后还能再装。"""

    def test_power_loss_at_every_install_write_recovers_the_68_set(self):
        class PowerLoss(BaseException):
            pass
        for path in C.BundleTransaction.paths(None):
            fixture = Control69()
            fixture.setUp()
            original = C.BundleTransaction.install_bytes

            def die(transaction, target, *args, **kwargs):
                original(transaction, target, *args, **kwargs)
                if target == path:
                    raise PowerLoss()
            try:
                with self.subTest(path=path):
                    fixture.disk68()
                    files = fixture.owner_edits()
                    with mock.patch.object(C.BundleTransaction, 'install_bytes', die), self.assertRaises(PowerLoss):
                        fixture.update()
                    self.assertEqual(fixture.update('recover'), 0, fixture.ctx.stdout.lines()[-1:])
                    self.assertEqual(fixture.ctx.stdout.lines()[-1]['detail']['phase'], 'restored')
                    fixture.assert_68_set_running()
                    self.assertEqual(fixture.user_files(), files)
                    self.assertEqual(fixture.update(), 0, fixture.ctx.stdout.lines()[-1:])
                    fixture.assert_69_installed()
            finally:
                fixture.doCleanups()


if __name__ == '__main__':
    unittest.main()
