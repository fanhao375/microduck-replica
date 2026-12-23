"""Exercise the factory #74 overlay on a disposable Linux filesystem."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if os.name != 'posix':
    raise unittest.SkipTest('1104 service links require Linux')

import build
import publish
from repair1104 import repair
from stock1104 import install as stock


class FactoryHealthTest(unittest.TestCase):
    def test_pinned_health_matches_repair_and_publication(self):
        data = build.approved_health()
        self.assertEqual(hashlib.sha256(data).hexdigest(), repair.FIXED)
        self.assertEqual(repair.FIXED, publish.HEALTH_HASH)
        self.assertIn(repair.OLD, stock.PREVIOUS_HEALTH)
        with patch.object(Path, 'read_bytes', return_value=b'unreviewed'):
            with self.assertRaisesRegex(ValueError, 'health.py'):
                build.approved_health()


@unittest.skipUnless(os.geteuid() == 0, 'root-owned staging fixture (run under fakeroot)')
class OnlineOverlayTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        (self.root / 'usr/local/lib').mkdir(parents=True)
        (self.root / 'etc/systemd/system').mkdir(parents=True)
        self.assets = self.root / stock.ASSETS.lstrip('/')
        self.script = self.assets / 'health.py'
        self.old = b'old health fixture'
        old_hash = hashlib.sha256(self.old).hexdigest()
        self.files = {'health.py': self.old, 'control.py': b'control fixture',
                      'manifest.json': json.dumps({'payload': {'health.py': old_hash}}).encode()}
        stock.stage(self.root, self.files, mode='prepare')
        stack.enter_context(patch.object(stock, 'PREVIOUS_HEALTH', {old_hash}))
        stack.enter_context(patch.object(repair, 'OLD', old_hash))
        stack.enter_context(patch.object(build, 'checked_prep', return_value=({'stage': stock.stage}, self.files)))

    def test_only_health_changes_and_signed_input_is_preserved(self):
        with self.assertRaises(ValueError):
            build.online_health(self.root, None)
        self.assertEqual(self.script.read_bytes(), self.old)
        self.assertEqual(build.online_health(self.root, None, upgrade=True), repair.FIXED)
        self.assertEqual(build.online_health(self.root, None), repair.FIXED)
        self.assertEqual(self.script.read_bytes(), build.approved_health())
        self.assertEqual(self.script.stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.files['health.py'], self.old)
        for name in ('manifest.json', 'control.py'):
            self.assertEqual((self.assets / name).read_bytes(), self.files[name])

    def test_refuses_unexpected_manifest_or_unknown_installed_file(self):
        original = self.files['manifest.json']
        self.files['manifest.json'] = b'{"payload":{"health.py":"other"}}'
        with self.assertRaisesRegex(ValueError, 'health.py'):
            build.online_health(self.root, None, upgrade=True)
        self.assertEqual(self.script.read_bytes(), self.old)
        self.files['manifest.json'] = original
        self.script.write_bytes(b'foreign')
        with self.assertRaises(ValueError):
            build.online_health(self.root, None, upgrade=True)
        self.assertEqual(self.script.read_bytes(), b'foreign')

    def test_rejects_link_in_place_of_regular_script(self):
        outside = self.root / 'outside'
        self.script.rename(outside)
        self.script.symlink_to(outside)
        with self.assertRaises(ValueError):
            build.online_health(self.root, None, upgrade=True)
        self.assertEqual(outside.read_bytes(), self.old)

    def test_readback_requires_online_selector_and_original_service_bindings(self):
        build.online_health(self.root, None, upgrade=True)
        stock.switch_link(self.assets / 'active', 'stock')
        with self.assertRaises(ValueError):
            build.online_health(self.root, None)
        stock.switch_link(self.assets / 'active', 'online')
        for unit in (stock.ENGINE, stock.CONTROL):
            directory = self.root / 'etc/systemd/system' / (unit + '.service.d')
            override = directory / 'zz-reset.conf'
            override.write_text('[Service]\nBindReadOnlyPaths=\n')
            with self.assertRaises(ValueError):
                build.online_health(self.root, None)
            override.unlink()
            config = self.assets / 'online' / (unit + '.conf')
            content = config.read_bytes()
            config.write_bytes(b'[Service]\n')
            with self.assertRaises(ValueError):
                build.online_health(self.root, None)
            config.write_bytes(content)

    def test_readback_rejects_old_script_even_with_correct_manifest(self):
        build.online_health(self.root, None, upgrade=True)
        self.script.write_bytes(self.old)
        with self.assertRaises(ValueError):
            build.online_health(self.root, None)
        self.assertEqual(self.script.read_bytes(), self.old)
