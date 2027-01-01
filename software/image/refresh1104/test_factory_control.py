"""Regression tests for the isolated 1104 preload. No real card or loop device."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build
import factory_control as fc


class FactoryControl(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def test_grow_refuses_nonfactory_or_linked_file_before_resize(self):
        disk = self.root / 'disk.img'
        disk.write_bytes(b'invalid')
        with patch.object(build, 'run') as run:
            with self.assertRaises(ValueError):
                build.grow(disk)
            if os.name == 'posix':
                link = self.root / 'linked'
                link.symlink_to(disk)
                with self.assertRaises(ValueError):
                    build.grow(link)
            run.assert_not_called()

    def test_signed_actions_must_match_the_policy_build(self):
        prefix = '/opt/microduck/software/releases/2027.1.1/studio/'
        files = {prefix + f: (fc.DEPLOY.parent / f).read_bytes()
                 for f in ('studio/models.py', 'web/actions.js', 'web/i18n/en.js', 'web/i18n/ru.js')}
        preload = fc.Preload(self.root, '2027.1.1')
        with patch.object(preload, 'read', side_effect=files.__getitem__):
            preload.check_action_sources()
            for path in files:
                with self.subTest(path=path), patch.dict(files, {path: b'older version'}):
                    with self.assertRaisesRegex(ValueError, 'signed action'):
                        preload.check_action_sources()

    def test_controller_contract_contains_all_seven_and_assets(self):
        targets = fc.Preload(self.root, '2026.12.28').targets()
        self.assertEqual(len(targets), 58)
        programs = {Path(p).name for p, row in targets.items() if row['mode'] == 0o755}
        self.assertEqual(programs, {'robotd', 'padd', 'mediad', 'autod', 'mapd', 'tofd', 'btd'})
        self.assertEqual(targets[fc.bundle.ROBOTD]['sha256'], fc.bundle.ROBOTD_SHA256)
        self.assertNotEqual(fc.bundle.VECTOR_48['robotd'], fc.bundle.ROBOTD_SHA256)

    def test_reject_non_factory_and_unexpected_target(self):
        with self.assertRaises(ValueError):
            fc.Preload(Path('/'), '2026.12.28')
        with self.assertRaises(ValueError):
            fc.Preload(self.root, '../../foo')
        with self.assertRaises(ValueError):
            fc.local(self.root, '/../etc/passwd')
        with self.assertRaises(ValueError):
            fc.local(self.root, 'relative')

    @unittest.skipUnless(os.name == 'posix', 'needs symlinks')
    def test_reject_symlink_in_parent_or_at_destination(self):
        (self.root / 'alias').symlink_to(self.root)
        for name in ('/alias', '/alias/child'):
            with self.assertRaises(ValueError):
                fc.local(self.root, name)

    def test_missing_or_conflicting_file_is_not_a_valid_preload(self):
        path = self.root / 'item'
        with self.assertRaises(ValueError):
            fc.check_file(path, 'a' * 64, 0o644, 0)
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            fc.check_file(path, 'a' * 64, 0o644, 0)

    def test_unexpected_account_change_is_rejected(self):
        fc.check_accounts(['robot:x'], ['robot:x', 'autod:x', 'mapd:x'])
        for after in (['robot:x'], ['autod:x', 'mapd:x'], ['robot:x', 'autod:x', 'mapd:x', 'extra:x']):
            with self.assertRaises(ValueError):
                fc.check_accounts(['robot:x'], after)
