"""Model migration tests. Set MICRODUCK_1104_TEST_ROOT to a read-only
2026.12.28 root filesystem for integration tests. Only temporary copies are touched."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch, AsyncMock

SOFT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SOFT/'studio/deploy'))
sys.path.insert(0, str(SOFT/'studio'))
import v12_format as fmt
import v12_update as update
from studio import models, helper

ASSETS = SOFT/'image/refresh1104/policies-v12'
CARD = os.getenv('MICRODUCK_1104_TEST_ROOT')


def signed(name):
    return ((ASSETS/name.rsplit('/', 1)[1]) if '/policies-v12/' in name else SOFT/name).read_bytes()


class ConfigTests(unittest.TestCase):
    def test_config(self):
        raw = (f'[policy]\nsitstand="{fmt.BASE}/{fmt.OLD}/policy.onnx"\n# keep me\n'
               f'[[policy.skill]]\nname="roller_stand"\npath="{fmt.BASE}/roller/standup/policy.onnx"\n').encode()
        out, _ = update.updated_config(raw, fmt, False)
        self.assertIn(fmt.NEW.encode(), out)
        self.assertEqual(update.updated_config(out, fmt, True), (raw, True))
        with self.assertRaises(update.Refuse):
            update.updated_config(raw.replace(fmt.OLD.encode(), b'user'), fmt, False)
        with self.assertRaises(update.Refuse):
            update.updated_config(raw.replace(b'/roller/standup/', b'/user/'), fmt, False)

    def test_signed_reference(self):
        expected = json.loads(signed('studio/deploy/v12-files.json'))
        self.assertEqual(set(expected), set(fmt.SHA))
        for key, row in expected.items():
            self.assertEqual(row['original']['policy.onnx'], fmt.ORIGINAL[key])
            self.assertEqual(row['target']['policy.onnx'], fmt.SHA[key])


class StudioTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_idle_walk_supported_driver(self):
        service = models.Models(None, None, '/tmp')
        service.auto_helper = lambda: True
        bus = dict(mode='motion', build='replica-0232-feetech-control.69', policy_enabled=False,
                   native=dict(torque_enabled=False, torque_state_confirmed=False))
        policies = dict(mode='roller', enabled=True)
        service._snapshot = AsyncMock(return_value=dict(bus=bus, policies=policies))
        with patch.object(helper, 'policy_v12', return_value=(True, 'v12_applied', {})) as call:
            self.assertTrue(await service._update_v12())
            policies['mode'] = 'walk'
            bus['native']['torque_enabled'] = True
            self.assertTrue(await service._update_v12())
            bus['native']['torque_enabled'] = False
            service.auto_busy = lambda: True
            self.assertTrue(await service._update_v12())
            service.auto_busy = lambda: False
            bus['build'] = 'other'
            self.assertFalse(await service._update_v12())
            call.assert_not_called()
            bus['build'] = 'replica-0232-feetech-control.69'
            self.assertFalse(await service._update_v12())
            self.assertEqual(service.v12_status, 'v12_applied')
            call.assert_called_once_with(restore=False)


@unittest.skipUnless(CARD and os.name == 'posix' and os.geteuid() == 0, 'requires stock card fixture on Linux')
class MigrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir='/root')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in (fmt.BASE, '/etc/robot/feetech-ft5', '/etc/armbian-release',
                     '/usr/share/doc/microduck/factory-preload.json'):
            src, dst = Path(CARD)/name[1:], self.root/name[1:]
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, symlinks=True)
            else:
                shutil.copyfile(src, dst)
        self.base = self.root/fmt.BASE[1:]
        self.config = self.root/fmt.CONFIGS[0][1:]
        self.config.write_bytes(self.config.read_bytes()+b'\n# keep my calibration\n')
        self.prior = self.snapshot()

    def snapshot(self):
        paths = [p for p in self.root.rglob('*') if p.is_file()
                 and '.v12-1104' not in p.parts and fmt.NEW not in str(p)]
        return {str(p.relative_to(self.root)): fmt.digest(p.read_bytes()) for p in paths}

    def apply(self, action='apply', guard=lambda: None, loader=signed):
        return update.run(self.root, fmt, loader, action, guard)

    def assert_updated(self):
        for key, files in json.loads(signed('studio/deploy/v12-files.json')).items():
            directory = self.base/(fmt.NEW if key == 'sitstand' else 'roller/'+key)
            self.assertEqual({p.name: fmt.digest(p.read_bytes()) for p in directory.iterdir()}, files['target'])
        self.assertIn(b'# keep my calibration', self.config.read_bytes())
        for k, v in self.snapshot().items():
            if not k.startswith(fmt.BASE[1:]+'/roller/') or '/spin/' in k:
                if '/'+k not in fmt.CONFIGS:
                    self.assertEqual(v, self.prior[k])

    def test_update_repeat_restore_hold(self):
        self.assertEqual(self.apply(), 'applied')
        self.assert_updated()
        self.assertEqual(self.apply(), 'applied')
        self.assertEqual(self.apply('restore'), 'restored')
        self.assertEqual(self.snapshot(), self.prior)
        self.assertEqual(self.apply(), 'restored')
        self.assertEqual(self.snapshot(), self.prior)

    def test_new_card(self):
        self.apply()
        shutil.rmtree(self.base/'.v12-1104')
        shutil.rmtree(self.base/fmt.OLD)
        self.assertEqual(self.apply(), 'preloaded')
        self.assertFalse((self.base/'.v12-1104').exists())

    def test_unknown_files_or_board_rejected(self):
        for path in (self.base/'roller/swizzle/policy.onnx', self.base/'roller/standup/deployment-profile.toml',
                     self.base/'robotd', self.root/'etc/armbian-release', self.base/fmt.OLD/'manifest.json'):
            original = path.read_bytes()
            path.write_bytes(b'custom')
            with self.assertRaises(update.Refuse):
                self.apply()
            self.assertEqual(path.read_bytes(), b'custom')
            path.write_bytes(original)
            self.assertEqual(self.snapshot(), self.prior)
        path = self.base/'roller/crouch/policy.onnx'
        path.unlink()
        path.symlink_to(self.base/'roller/swizzle/policy.onnx')
        with self.assertRaises(update.Refuse):
            self.apply()

    def test_bad_payload(self):
        with self.assertRaises(update.Refuse):
            self.apply(loader=lambda n: b'bad' if n.endswith('roller.onnx') else signed(n))
        self.assertEqual(self.snapshot(), self.prior)

    def test_fail_then_retry(self):
        real = update.exchange
        def failing(a, b):
            if a.name == 'crouch':
                raise OSError('write failed')
            real(a, b)
        with patch.object(update, 'exchange', failing), self.assertRaises(OSError):
            self.apply()
        self.assertEqual(self.snapshot(), self.prior)
        self.apply()
        self.assert_updated()

    def test_power_loss_on_apply_and_restore(self):
        real = update.exchange
        def interrupted(a, b):
            real(a, b)
            raise SystemExit
        for action in ('apply', 'restore'):
            with patch.object(update, 'exchange', interrupted), self.assertRaises(SystemExit):
                self.apply(action)
            self.apply()
            if action == 'apply':
                self.assert_updated()
        self.assertEqual(self.snapshot(), self.prior)

    def test_guard_changed_during_staging(self):
        count = []
        def guard():
            if count:
                raise RuntimeError('motion')
            count.append(1)
        with self.assertRaises(RuntimeError):
            self.apply(guard=guard)
        self.assertEqual(self.snapshot(), self.prior)
        self.apply()
        self.assert_updated()

    def test_restore_refuses_custom(self):
        self.apply()
        path = self.base/'roller/swizzle/manifest.json'
        path.write_bytes(b'custom')
        before = self.snapshot()
        with self.assertRaises(update.Refuse):
            self.apply('restore')
        self.assertEqual(before, self.snapshot())
