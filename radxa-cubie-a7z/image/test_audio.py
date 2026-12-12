"""Audio image contracts and initialization failures, with no hardware actions."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import prepare_audio as audio
import prepare_image

spec = importlib.util.spec_from_file_location('audio_setup', audio.SOURCE / 'audio_setup.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


def package_status(exclude=()):
    return '\n\n'.join('Package: %s\nStatus: install ok installed\nVersion: test' % name
                        for name in audio.PACKAGES if name not in exclude)


class AudioDefaults(unittest.TestCase):
    def test_missing_or_unconfigured_dependencies_fail_before_staging(self):
        for missing in ('dkms', 'linux-headers-' + audio.KERNEL, 'libasound2-plugins'):
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, missing):
                audio.validate_status(package_status([missing]))
        bad = package_status().replace('Package: dkms\nStatus: install ok installed',
                                       'Package: dkms\nStatus: install ok unpacked')
        with self.assertRaisesRegex(ValueError, 'dkms'):
            audio.validate_status(bad)

    def test_base_kernel_and_boot_conflict_are_rejected(self):
        def read(tool, rootfs, command):
            if command == 'cat /var/lib/dpkg/status':
                return package_status()
            if command == 'ls -p /lib/modules':
                return '/1/040755/0/0/' + kernel + '/4096/\n'
            if command.endswith('/build'):
                return 'Type: symlink\nFast link dest: "/usr/src/linux-headers-' + audio.KERNEL + '"'
            if command.startswith('stat '):
                return 'Type: regular'
            return boot
        kernel, boot = audio.KERNEL, 'append root=UUID=unchanged\n'
        with patch.object(audio, 'debugfs', side_effect=read):
            self.assertIn('dkms', audio.validate_base('debugfs', 'base'))
            kernel = '6.1-unreviewed'
            with self.assertRaisesRegex(ValueError, 'expected only kernel'):
                audio.validate_base('debugfs', 'base')
            kernel = audio.KERNEL
            boot += 'fdtoverlays /boot/dtbo/sun60iw2p1-i2s0-2ch.dtbo\n'
            with self.assertRaisesRegex(ValueError, 'already enables I2S0'):
                audio.validate_base('debugfs', 'base')

    def test_debugfs_error_is_not_success_even_with_zero_exit(self):
        result = subprocess.CompletedProcess([], 0, '', 'debugfs 1.46\nFile not found by ext2_lookup\n')
        with patch.object(audio.subprocess, 'run', return_value=result):
            with self.assertRaisesRegex(ValueError, 'inspection failed'):
                audio.debugfs('debugfs', 'base', 'stat /missing')

    def test_new_uid_route_is_idempotent_and_no_cookie_or_root_default_is_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'etc').mkdir()
            (root / 'etc/asound.conf').write_text('pcm.!default { type hw card 2 }\n')
            account = SimpleNamespace(pw_uid=1234, pw_dir='/home/radxa')
            setup.configure(account, root)
            first = (root / 'etc/asound.conf').read_text()
            setup.configure(account, root)
            self.assertEqual(first, (root / 'etc/asound.conf').read_text())
            self.assertIn('pcm.!default { type hw card 2 }', first)
            self.assertIn('/run/user/1234/pulse/native', first)
            self.assertIn(setup.SINK, first)
            self.assertFalse((root / 'root/.asoundrc').exists())
            self.assertFalse(list(root.rglob('cookie')))
            self.assertIn('/home/radxa/.config/pulse/cookie',
                          (root / 'root/.config/pulse/client.conf').read_text())

    def test_conflicting_pcm_is_preserved_and_rejected(self):
        for content in ('pcm.robot_i2s { type hw card 0 }', setup.BEGIN + '\n'):
            with self.subTest(content=content), self.assertRaises(ValueError):
                setup.alsa_config(content, 1000)

    def test_staged_payload_has_sources_and_no_private_or_built_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(Path, 'symlink_to'):
                report = audio.stage(root, audio.validate_status(package_status()))
            self.assertEqual(report['device'], 'robot_i2s')
            self.assertFalse(report['speaker_verified'])
            self.assertFalse(report['microphone_verified'])
            names = [p.name for p in root.rglob('*')]
            self.assertNotIn('cookie', names)
            self.assertFalse(any(name.endswith(('.ko', '.dtbo')) for name in names))
            self.assertEqual(len(report['source_sha256']), len(audio.MODULE_FILES))
            for service in ('robotd', 'microduck-studio'):
                dropin = (root / ('etc/systemd/system/' + service + '.service.d/95-i2s0-audio.conf')).read_text()
                self.assertNotIn('1000', dropin)
                self.assertIn('Wants=a7z-audio-session.service', dropin)
            self.assertEqual(json.loads((root / 'usr/share/cubie-duck/audio-manifest.json').read_text()), report)

    def test_dkms_install_failure_never_records_success_or_loads_module(self):
        commands = []
        def run(*args, **kwargs):
            commands.append(args)
            if 'install' in args:
                raise subprocess.CalledProcessError(1, args)
            return ''
        with patch.object(setup.os, 'uname', create=True, return_value=SimpleNamespace(release=audio.KERNEL)), \
                patch.object(Path, 'is_file', return_value=True), \
                patch.object(setup, 'radxa_account', return_value=SimpleNamespace(pw_uid=1234, pw_dir='/home/radxa')), \
                patch.object(setup, 'configure'), patch.object(setup, 'write') as write, \
                patch.object(setup, 'run', side_effect=run):
            with self.assertRaises(subprocess.CalledProcessError):
                setup.install()
            write.assert_not_called()
        self.assertFalse(any('modprobe' in arg for command in commands for arg in command))

    def test_registered_dkms_retry_does_not_add_duplicate(self):
        commands = []
        def run(*args, **kwargs):
            commands.append(args)
            return 'a7z-i2s0-runtime, 1.1: added' if 'status' in args else ''
        with patch.object(setup.os, 'uname', create=True, return_value=SimpleNamespace(release=audio.KERNEL)), \
                patch.object(Path, 'is_file', return_value=True), \
                patch.object(setup, 'radxa_account', return_value=SimpleNamespace(pw_uid=1234, pw_dir='/home/radxa')), \
                patch.object(setup, 'configure'), patch.object(setup, 'write'), \
                patch.object(setup, 'run', side_effect=run):
            setup.install()
        self.assertFalse(any('add' in command for command in commands))
        self.assertTrue(any('install' in command for command in commands))


if __name__ == '__main__':
    unittest.main()
