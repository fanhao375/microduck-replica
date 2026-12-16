"""配套驱动 control.68（2026.12.9）：手柄按键设置要的新 padd + 官方情绪文件；前一版是 2026.12.8 的 control.66。

control.68 的 robotd / mediad 是 .66 的代码换了身份（仍成对装），padd 是新的（按键设置）；第 6 种布局在第 5 种后面接上
13 个官方情绪的 26 个文件和许可说明（/var/lib/robot/emotions/）。两种 .66 卡都要能在网页上直接装 .68，恢复回到 .66：
  (a) 小助手认得 .66 那一套：robotd 是可以替换 / 恢复回去的旧程序（接口 73）、认得的配套驱动目标（第 5 种布局、可以直接升级）；
      它的 padd（真卡上是 .62 那份 78b8）只在和 .66 的 robotd 配成一套时才算旧 padd；2026.12.8 的更新器打的恢复标记也认。
  (b) 2026.12.8 网页装 .66 留下的已完成记录（这里用 2026.12.8 的代码原样，tests/fixtures/controller_bundle_20261208.py，
      在公版 1104 出厂 .48 卡上真的装一遍）：直接升级，之后恢复回 .66；用户文件、按键设置文件一个字节不动；
      装好以后又改了主程序配置，恢复在动手之前就拒（规则不变），按键设置文件不算。
  (c) 2026.12.8 镜像出厂就预装好 .66（没有安装记录；有出厂标记，或者标记丢了）：同样直接装、恢复回 .66。
  (d) 情绪文件：装上、恢复时删掉（目录空了也删）；卡上已经有一模一样的（自己拷过的）就记成原来就有、恢复时原样留着；
      同名但内容不同的：不覆盖，安装在动手之前拒绝；别的文件不碰。
  (e) 装失败、带不起走路模型、写任何一个文件时断电：整套退回 .66，之后还能再装。
"""
import contextlib
import hashlib
import importlib.util
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from tests import test_controller_bundle as tcb

legacy, C = tcb.legacy, tcb.C
SHA = lambda data: hashlib.sha256(data).hexdigest()
REAL66 = {'robotd': '2bd923060b588fc8c9e0bdb9e7fedbc704b89aa9c6ac108e4f960ec86ba5e75c',
          'padd': '78b8e4ae63420e76a63c39e99955cffbe5350526a4e0c741f41997f4b0128e71',
          'mediad': '6e33b3fe1072a7bc694990c708b918593fb5ba8c987a448850b5f54c4cb7276b'}
SOURCE66 = Path(__file__).resolve().parent / 'fixtures/controller_bundle_20261208.py'
spec = importlib.util.spec_from_file_location('controller_bundle_20261208', SOURCE66)
OLD66_C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(OLD66_C)
C66, PAD66, MEDIA66 = tcb.C66, tcb.PAD66, tcb.MEDIA66
HOTFIX = b'\n[laser]\ncolor = "green"\n'
PAD_SETTINGS_AFTER = b'{"mouth_percent": 60, "head_rad": 2.5}\n'
PAD_KEYS = '/etc/robot/feetech-ft5/pad-keys.json'
PAD_KEYS_BODY = b'{"schema":"microduck-pad-keys/1"}'


class Pins(unittest.TestCase):
    """(a)"""

    def test_fixture_is_the_released_2026_12_8_module(self):
        # git 8c2c7717 的 software/studio/deploy/controller_bundle.py（按 LF 算）
        self.assertEqual(SHA(SOURCE66.read_bytes().replace(b'\r\n', b'\n')),
                         'ae4304146db40de96518037644909d49f949ab2e8fa27f50ecf9084f93a0e507')
        self.assertEqual({k: getattr(OLD66_C, k.upper() + '_SHA256') for k in REAL66}, REAL66)

    def test_control66_is_a_direct_predecessor(self):
        N = legacy.N
        self.assertEqual(C.VECTOR_66, REAL66)
        self.assertEqual(N.LEGACY_CONTROL66_SHA256, REAL66['robotd'])
        self.assertIn(REAL66['robotd'], N.SUPPORTED_SHA256)
        self.assertEqual(N.PREDECESSOR_IPC_API[REAL66['robotd']], 73)
        row = C.vectors()[REAL66['robotd']]
        self.assertEqual((row['layout'], row['direct'], row['padd'], row['mediad']), (5, True, REAL66['padd'], REAL66['mediad']))
        self.assertEqual(row['services'], OLD66_C.vectors()[REAL66['robotd']]['services'])
        # .66 的 padd 就是 .62 那份：只和 .66 的 robotd 一起才算旧 padd，没有记录的 .62 卡照旧拒
        self.assertEqual(C.VECTOR_62['padd'], REAL66['padd'])
        self.assertNotIn(REAL66['padd'], C.SUPPORTED_PADD_SHA256)
        self.assertTrue(C.old_padd(REAL66['padd'], REAL66['robotd']))
        self.assertFalse(C.old_padd(REAL66['padd'], C.VECTOR_62['robotd']))
        self.assertIn(REAL66['mediad'], C.SUPPORTED_MEDIAD_SHA256)
        self.assertIn(REAL66['padd'], C.RUNTIME_WRITING_PADD_SHA256)
        self.assertIn(REAL66['robotd'], C.BundleTransaction.restore_updaters())
        self.assertEqual(C.ROBOTD_BUILD, 'replica-0232-feetech-control.69')      # 本版已经是 .69；从 .66 直接装的规矩不变
        self.assertNotEqual(C.PADD_SHA256, REAL66['padd'])
        self.assertNotEqual(C.MEDIAD_SHA256, REAL66['mediad'])
        # 记录布局：第 5 种和 2026.12.8 写的逐项相同；第 6 种只在最后接情绪文件和许可说明
        self.assertEqual(C.LAYOUT, 6)
        self.assertEqual(C.BundleTransaction.paths(None, 5), OLD66_C.BundleTransaction.paths(None))
        self.assertEqual(C.BundleTransaction.support(5), OLD66_C.BundleTransaction.support())
        self.assertEqual(C.BundleTransaction.paths(None),
                         (*C.BundleTransaction.paths(None, 5), *(row['path'] for row in C.EMOTION_FILES.values()), C.EMOTION_NOTICE_PATH))
        self.assertEqual(C.BundleTransaction.support(), {**C.BundleTransaction.support(5), C.EMOTION_NOTICE_PATH: C.EMOTION_NOTICE})

    def test_emotion_files_are_the_official_set_with_a_notice(self):
        self.assertEqual(C.EMOTIONS_DIR, '/var/lib/robot/emotions')
        names = [row[0] for row in C.EMOTIONS]
        self.assertEqual(sorted(names), sorted(['sad', 'devastated', 'curious', 'mmh', 'yes', 'yes_fast', 'no', 'defiant',
                                                'angry', 'mock', 'excited', 'impatient', 'laugh']))
        self.assertNotIn('play_dead', names)
        from studio import emotions as E
        self.assertEqual(sorted(names), sorted(E.NAMES))
        self.assertEqual(E.EMOTION_DIR, C.EMOTIONS_DIR)
        self.assertEqual(len(C.EMOTION_FILES), 26)
        folder = Path(__file__).resolve().parents[1] / 'deploy/emotions'
        files = {name: (folder / name.split('/', 1)[1]).read_bytes() for name in C.EMOTION_FILES}
        C.validate_emotions(files)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted([*(n.split('/', 1)[1] for n in C.EMOTION_FILES), 'NOTICE.txt']))
        with self.assertRaises(ValueError):
            C.validate_emotions({**files, 'emotion/sad.wav': files['emotion/no.wav']})
        with self.assertRaises(ValueError):
            C.validate_emotions({k: v for k, v in files.items() if k != 'emotion/laugh.json'})
        # 许可说明：卡上那份和软件包里那份逐字节相同；写明许可、来源、每个文件的摘要
        self.assertEqual((folder / 'NOTICE.txt').read_bytes().replace(b'\r\n', b'\n'), C.EMOTION_NOTICE)
        body = C.EMOTION_NOTICE.decode('utf-8')
        self.assertIn('Apache-2.0', body)
        self.assertIn('https://github.com/pollen-robotics/microduck_emotions', body)
        for name, row in C.EMOTION_FILES.items():
            self.assertIn(name.split('/', 1)[1] + '  ' + row['sha256'], body)
        # 和官方 0.23.2 源码树里的那一份逐字节相同（源码在旁边时核对）
        source = Path(os.environ.get("MICRODUCK_CONTROL_SOURCE", Path(__file__).resolve().parents[3] / "microduck")) / 'robotd/emotions'
        if source.is_dir():
            for name in C.EMOTION_FILES:
                self.assertEqual((source / name.split('/', 1)[1]).read_bytes(), files[name], name)
        manifest = C.bundle_manifest('2026.12.9', b'', b'', b'')
        self.assertEqual(manifest['emotions'], {name: {'path': row['path'], 'sha256': row['sha256'], 'size': row['size']}
                                                for name, row in C.EMOTION_FILES.items()})


class Control68(tcb.BundleTransaction):
    """(b)(c)(d)(e)"""

    def setUp(self):
        super().setUp()
        N = legacy.N
        patch = mock.patch.multiple(N, SUPPORTED_SHA256=(*N.SUPPORTED_SHA256, SHA(C66)),
                                    PREDECESSOR_IPC_API={**N.PREDECESSOR_IPC_API, SHA(C66): 73})
        patch.start()
        self.addCleanup(patch.stop)
        vector = mock.patch.multiple(C, VECTOR_66={'robotd': SHA(C66), 'padd': SHA(PAD66), 'mediad': SHA(MEDIA66)},
                                     PAIRED_PADD_SHA256={SHA(C66): SHA(PAD66)},
                                     SUPPORTED_MEDIAD_SHA256=(*C.SUPPORTED_MEDIAD_SHA256, SHA(MEDIA66)),
                                     RUNTIME_WRITING_PADD_SHA256=(*C.RUNTIME_WRITING_PADD_SHA256, SHA(PAD66)))
        vector.start()
        self.addCleanup(vector.stop)
        self.w.hello_apis[C66] = 73
        original = self.w.run

        def run(argv):
            if argv == [legacy.TARGET, 'deployment-info'] and self.w.path(legacy.TARGET).read_bytes() == C66:
                return 0, json.dumps(tcb.DEPLOYMENT66_FIXTURE), ''
            return original(argv)
        self.w.run = run

    # ---- 起点 ----

    def old_code(self):
        """2026.12.8 的代码原样跑的时候：它自己冻结的目标换成 .66 那一套的替身。"""
        pins = {k: v for k, v in tcb.frozen_pins().items() if hasattr(OLD66_C, k)}
        pins.update(ROBOTD_SHA256=SHA(C66), ROBOTD_SIZE=len(C66), ROBOTD_SOURCE='6' * 40,
                    PADD_SHA256=SHA(PAD66), PADD_SIZE=len(PAD66), PADD_SOURCE='7' * 40,
                    MEDIAD_SHA256=SHA(MEDIA66), MEDIAD_SIZE=len(MEDIA66), MEDIAD_SOURCE='6' * 40,
                    LEGACY_ROBOTD_SHA256=SHA(legacy.PUBLISHED))
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.multiple(legacy.N, REVIEWED_SHA256=SHA(C66), REVIEWED_SIZE=len(C66),
                                                BUILD='replica-0232-feetech-control.66', IPC_API=73,
                                                DEPLOYMENT_INFO=tcb.DEPLOYMENT66_FIXTURE))
        stack.enter_context(mock.patch.multiple(
            OLD66_C, **pins,
            mapping_status=mock.Mock(return_value={'ok': True, 'version': 1, 'status': {'output_blocked': False}}),
            media_hello=mock.Mock(return_value=3), media_signaling=mock.Mock(return_value=True)))
        return stack

    def install66(self):
        """2026.12.8 的网页安装：公版 1104 出厂 .48 卡上装 .66，留下它真实写出的第 5 种布局记录。"""
        support = self.factory48()
        directory = self.release + '/studio/deploy/native/'
        with self.old_code():
            self.w.path(directory + 'robotd').write_bytes(C66)
            self.w.path(directory + 'padd').write_bytes(PAD66)
            self.w.path(directory + 'mediad').write_bytes(MEDIA66)
            self.w.path(directory + 'manifest.json').write_text(json.dumps(legacy.N.native_manifest('2026.10.28', C66)))
            self.w.path(directory + 'controller-manifest.json').write_text(
                json.dumps(OLD66_C.bundle_manifest('2026.10.28', C66, PAD66, MEDIA66)))
            self.assertEqual(self.update(module=OLD66_C), 0, self.ctx.stdout.lines()[-1:])
        record = self.journal()
        self.assertEqual((record['phase'], record['layout'], record['target_robotd']), ('completed', 5, SHA(C66)))
        self.assertEqual([r['sha256'] for r in record['records'][:3]], [SHA(tcb.C48), SHA(tcb.PAD48), SHA(tcb.MEDIA)])
        self.publish_new_payload()
        return support, record

    def image66(self, marker=True):
        """2026.12.8 镜像：出厂就是 .66 那一套（跟随模型、四个服务都在跑），没有安装记录；marker：带出厂标记。"""
        self.factory_vector(C66, PAD66, MEDIA66, follow=True, services=True, emotions=False)
        for path in C.NEW_STATE_DIRS:
            state = self.w.path(path)
            state.mkdir(parents=True, exist_ok=True)
            (state / 'started').write_text('boot')
        if marker:
            with self.old_code():
                transaction = OLD66_C.BundleTransaction(legacy.H, legacy.H.Op(self.ctx, 'robotd-update'), self.release, legacy.N)
                body = OLD66_C.factory_marker('2026.12.8', transaction.targets())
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
        """用 .66 时改过的：主程序配置、手柄设置；还有按键设置文件（不在配套驱动的用户文件核对里）。"""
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

    def assert_66_set_running(self):
        for path, data in ((C.ROBOTD, C66), (C.PADD, PAD66), (C.MEDIAD, MEDIA66)):
            self.assertEqual(self.w.path(path).read_bytes(), data, path)
        self.assert_services_installed()
        for path in C.NEW_STATE_DIRS:
            self.assertTrue(self.w.path(path).is_dir(), path)
        for name, data in tcb.MODELS.items():
            self.assertEqual(self.w.path(C.DETECTOR_FILES[name]['path']).read_bytes(), data)
        self.assertTrue(all(self.w.units[u] == 'active' for u in ('padd', 'duck-echo', 'microduck-studio', 'mediad')))
        self.assertEqual(self.w.live_mode, 'motion')
        self.assertEqual(json.loads(self.w.path(C.RUNTIME).read_text())['pid'], self.w.generations['padd'])

    def assert_no_emotions(self):
        for row in C.EMOTION_FILES.values():
            self.assertFalse(self.w.path(row['path']).exists(), row['path'])
        self.assertFalse(self.w.path(C.EMOTION_NOTICE_PATH).exists())
        self.assertFalse(self.w.path(C.EMOTIONS_DIR).exists())

    def assert_68_installed(self):
        for path, data in ((C.ROBOTD, legacy.NEW), (C.PADD, tcb.NEW_PAD), (C.MEDIAD, tcb.NEW_MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(), data, path)
        self.assert_services_installed()
        for name, data in tcb.EMOTION_DATA.items():
            self.assertEqual(self.w.path(C.EMOTION_FILES[name]['path']).read_bytes(), data, name)
        self.assertEqual(self.w.path(C.EMOTION_NOTICE_PATH).read_bytes(), C.EMOTION_NOTICE)

    # ---- (b) 2026.12.8 装 .66 留下的已完成记录 ----

    def test_completed66_record_upgrades_directly_and_restores_to_66(self):
        support, record = self.install66()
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
        self.assertEqual([r['sha256'] for r in new['records'][:3]], [SHA(C66), SHA(PAD66), SHA(MEDIA66)])
        self.assertEqual(json.loads(self.w.path(C.STATE + '/' + record['transaction_id'] + '/journal.json').read_bytes()),
                         json.loads(raw))
        rows = {r['path']: r for r in new['records']}
        for component in C.SERVICE_COMPONENTS:
            self.assertTrue(rows[component['path']]['existed'])
        for row in C.EMOTION_FILES.values():
            self.assertFalse(rows[row['path']]['existed'])
        self.assertTrue(all(new['accounts'].values()) and all(new['state_dirs'].values()))
        self.assert_68_installed()
        self.assertEqual([seen[:2] for seen in self.w.hello_seen[-2:]], [(legacy.NEW, 'commissioning'), (legacy.NEW, 'motion')])
        self.assertEqual(self.user_files(), files)
        detail = self.status()
        self.assertTrue(detail['bundle_current'])
        self.assertTrue(detail['restorable'])
        # 恢复：回到 .66 那一套（不是 .48），情绪文件和目录拿走，四个服务、账户、状态目录照常
        self.assertEqual(self.update('restore'), 0, self.ctx.stdout.lines()[-1:])
        self.assert_66_set_running()
        self.assert_no_emotions()
        self.assertEqual(self.w.hello_seen[-2:], [(C66, 'commissioning', 73), (C66, 'motion', 73)])
        self.assertEqual(self.user_files(), files)
        self.assert_restored_and_retired(new['transaction_id'])
        detail = self.status()
        self.assertEqual((detail['phase'], detail['bundle_current'], detail['restorable']), ('idle', False, False))
        self.assertTrue(detail['running_verified'])
        # 还能再装
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        self.assert_68_installed()

    def test_restore_refuses_when_the_owner_edits_the_config_after_install(self):
        """装好 .68 以后又改了主程序配置：恢复在动手之前就拒、什么都不停；按键设置文件改了不算。"""
        self.install66()
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        raw = self.w.path(C.JOURNAL).read_bytes()
        keys = self.w.path(PAD_KEYS)
        keys.parent.mkdir(parents=True, exist_ok=True)
        keys.write_bytes(PAD_KEYS_BODY)
        config = self.w.path(legacy.FILES[0])
        config.write_bytes(config.read_bytes() + b'\n[camera_ae]\nmax_exposure_lines = 1600\n')
        calls = list(self.lifecycle())
        with self.assertRaises(legacy.H.Stop) as error:
            self.update('restore')
        self.assertEqual(error.exception.result, 'native_user_files_changed')
        self.assertEqual(self.lifecycle(), calls)
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(), raw)
        self.assert_68_installed()

    def test_pad_keys_file_alone_does_not_block_restore(self):
        self.install66()
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        keys = self.w.path(PAD_KEYS)
        keys.parent.mkdir(parents=True, exist_ok=True)
        keys.write_bytes(PAD_KEYS_BODY)
        self.assertEqual(self.update('restore'), 0, self.ctx.stdout.lines()[-1:])
        self.assert_66_set_running()
        self.assertEqual(keys.read_bytes(), PAD_KEYS_BODY)

    def test_restore66_interrupted_under_2026_12_8_is_finished_by_this_version(self):
        """2026.12.8 的代码开始「恢复旧配套驱动」、刚写下恢复起点就断电（恢复标记写的是 .66 的 robotd）：本版接着恢复完。"""
        support, record = self.install66()

        class PowerLoss(BaseException):
            pass
        with self.old_code(), mock.patch.object(OLD66_C.BundleTransaction, 'restore', side_effect=PowerLoss),                 self.assertRaises(PowerLoss):
            self.update('restore', module=OLD66_C)
        self.publish_new_payload()
        record = self.journal()
        self.assertEqual((record['phase'], record['active'], record['restore_updater_sha256']), ('restoring', True, SHA(C66)))
        self.assertTrue(self.status()['active'])
        with self.assertRaises(legacy.H.Stop):
            self.update()
        self.assertEqual(self.update('recover'), 0, self.ctx.stdout.lines()[-1:])
        self.assert_original48(support)
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        self.assertEqual(self.journal()['records'][0]['sha256'], SHA(tcb.C48))

    # ---- (c) 2026.12.8 镜像出厂预装 .66 ----

    def test_image66_with_or_without_marker_installs_68_and_restores_to_66(self):
        for marker in (True, False):
            fixture = Control68()
            fixture.setUp()
            try:
                with self.subTest(marker=marker):
                    fixture.image66(marker)
                    files = fixture.owner_edits()
                    detail = fixture.status()
                    self.assertTrue(detail['running_verified'])
                    self.assertTrue(detail['available'])
                    self.assertFalse(detail['bundle_current'])
                    self.assertFalse(detail['restorable'])
                    self.assertEqual(fixture.update(), 0, fixture.ctx.stdout.lines()[-1:])
                    new = fixture.journal()
                    self.assertEqual((new['phase'], new['layout']), ('completed', 6))
                    self.assertEqual([r['sha256'] for r in new['records'][:3]], [SHA(C66), SHA(PAD66), SHA(MEDIA66)])
                    self.assertEqual('factory_origin' in new, marker)
                    fixture.assert_68_installed()
                    self.assertEqual(fixture.user_files(), files)
                    self.assertEqual(fixture.update('restore'), 0, fixture.ctx.stdout.lines()[-1:])
                    fixture.assert_66_set_running()
                    fixture.assert_no_emotions()
                    self.assertEqual(fixture.user_files(), files)
                    self.assertEqual(fixture.update(), 0, fixture.ctx.stdout.lines()[-1:])
                    fixture.assert_68_installed()
            finally:
                fixture.doCleanups()

    def test_disk62_without_record_is_still_refused(self):
        """.66 的 padd 就是 .62 那份：没有记录、磁盘上是 .62（robotd 是 .62 的）照旧在动手之前拒绝。"""
        self.accept62()
        self.publish_new_payload()
        self.factory_vector(tcb.C62, PAD66, tcb.MEDIA62, follow=True, services=True)
        before = {p: self.w.path(p).read_bytes() for p in (C.ROBOTD, C.PADD, C.MEDIAD)}
        calls = list(self.lifecycle())
        with self.assertRaises(legacy.H.Stop):
            self.update()
        self.assertEqual({p: self.w.path(p).read_bytes() for p in before}, before)
        self.assertEqual(self.lifecycle(), calls)
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    # ---- (d) 情绪文件 ----

    def test_identical_emotions_already_on_the_card_are_kept_on_restore(self):
        """自己拷过同样的 26 个文件（目录里还有别的文件）：安装接受、记成原来就有；恢复后原样留着，别的文件不碰。"""
        self.image66()
        own = self.w.path(C.EMOTIONS_DIR + '/my_own.json')
        own.parent.mkdir(parents=True, exist_ok=True)
        own.write_bytes(b'{"keyframes":[]}')
        for name, data in tcb.EMOTION_DATA.items():
            self.w.path(C.EMOTION_FILES[name]['path']).write_bytes(data)
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        rows = {r['path']: r for r in self.journal()['records']}
        for row in C.EMOTION_FILES.values():
            self.assertTrue(rows[row['path']]['existed'])
        self.assertFalse(rows[C.EMOTION_NOTICE_PATH]['existed'])
        self.assert_68_installed()
        self.assertEqual(self.update('restore'), 0, self.ctx.stdout.lines()[-1:])
        self.assert_66_set_running()
        for name, data in tcb.EMOTION_DATA.items():
            self.assertEqual(self.w.path(C.EMOTION_FILES[name]['path']).read_bytes(), data)
        self.assertFalse(self.w.path(C.EMOTION_NOTICE_PATH).exists())
        self.assertEqual(own.read_bytes(), b'{"keyframes":[]}')

    def test_a_different_emotion_file_of_the_same_name_is_refused_untouched(self):
        self.image66()
        path = self.w.path(C.EMOTION_FILES['emotion/sad.json']['path'])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'{"keyframes":[{"t":0}]}')
        before = {p: self.w.path(p).read_bytes() for p in (C.ROBOTD, C.PADD, C.MEDIAD)}
        calls = list(self.lifecycle())
        with self.assertRaises(legacy.H.Stop) as error:
            self.update()
        self.assertIn('受控配置路径已被占用', str(error.exception))
        self.assertEqual({p: self.w.path(p).read_bytes() for p in before}, before)
        self.assertEqual(self.lifecycle(), calls)
        self.assertEqual(path.read_bytes(), b'{"keyframes":[{"t":0}]}')
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    def test_missing_or_altered_emotion_in_the_software_package_refuses_before_any_change(self):
        self.image66()
        package = self.w.path(self.release + '/' + C.EMOTION_RELEASE + 'laugh.wav')
        for change in ('alter', 'remove'):
            with self.subTest(change=change):
                if change == 'alter':
                    package.write_bytes(b'not the reviewed laugh')
                else:
                    package.unlink()
                calls = list(self.lifecycle())
                with self.assertRaises(legacy.H.Stop) as error:
                    self.update()
                self.assertEqual(error.exception.result, 'controller_payload_invalid')
                self.assertEqual(self.lifecycle(), calls)
                self.assertFalse(self.w.path(C.JOURNAL).exists())
                self.assertEqual(self.w.path(C.ROBOTD).read_bytes(), C66)
        self.publish_new_payload()
        self.assertTrue(self.status()['available'])

    # ---- (e) 装失败 ----

    def test_failed_install_rolls_back_to_66(self):
        self.image66()
        files = self.owner_edits()
        self.w.hello_apis[legacy.NEW] = 44
        self.assertEqual(self.update(), 5, self.ctx.stdout.lines()[-1:])
        self.assertEqual(self.ctx.stdout.lines()[-1]['detail']['phase'], 'restored')
        self.assert_66_set_running()
        self.assert_no_emotions()
        self.assertEqual(self.user_files(), files)
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.w.hello_apis[legacy.NEW] = 62
        self.assertEqual(self.update(), 0, self.ctx.stdout.lines()[-1:])
        self.assert_68_installed()

    def test_new_driver_without_walk_policy_rolls_back_to_66(self):
        self.install66()
        self.w.health_answer = {'healthy': False, 'reason': 'policy unavailable; holding the pose'}
        self.assertEqual(self.update(), 5, self.ctx.stdout.lines()[-1:])
        self.assertEqual(self.ctx.stdout.lines()[-1]['detail']['phase'], 'restored')
        self.assert_66_set_running()
        self.assert_no_emotions()


# 只跑上面写的这几项：基类（tests/test_controller_bundle.py）的用例在那边跑
for _name in dir(tcb.BundleTransaction):
    if _name.startswith('test_') and _name not in vars(Control68):
        setattr(Control68, _name, None)


class PowerLossFrom66(unittest.TestCase):
    """从 .66 直接装 .68 时写到任何一个文件断电：「恢复未完成的配套驱动更新」把 .66 那一套整套写回来；之后还能再装。"""

    def test_power_loss_at_every_install_write_recovers_the_66_set(self):
        class PowerLoss(BaseException):
            pass
        for path in C.BundleTransaction.paths(None):
            fixture = Control68()
            fixture.setUp()
            original = C.BundleTransaction.install_bytes

            def die(transaction, target, *args, **kwargs):
                original(transaction, target, *args, **kwargs)
                if target == path:
                    raise PowerLoss()
            try:
                with self.subTest(path=path):
                    fixture.image66()
                    files = fixture.owner_edits()
                    with mock.patch.object(C.BundleTransaction, 'install_bytes', die), self.assertRaises(PowerLoss):
                        fixture.update()
                    self.assertEqual(fixture.update('recover'), 0, fixture.ctx.stdout.lines()[-1:])
                    self.assertEqual(fixture.ctx.stdout.lines()[-1]['detail']['phase'], 'restored')
                    fixture.assert_66_set_running()
                    fixture.assert_no_emotions()
                    self.assertEqual(fixture.user_files(), files)
                    self.assertEqual(fixture.update(), 0, fixture.ctx.stdout.lines()[-1:])
                    fixture.assert_68_installed()
            finally:
                fixture.doCleanups()


if __name__ == '__main__':
    unittest.main()
