"""Audio image contracts and initialization failures, with no hardware actions."""
import errno
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import prepare_audio as audio
import build_image
from test_build_image import make_disk

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


setup = load_module('audio_setup', audio.SOURCE / 'audio_setup.py')
hat = load_module('hat_init', audio.SOURCE / 'a7z-hat-mic-init.py')
pad = load_module('pad_status', audio.SOURCE.parent / 'control/pad_status.py')


def fake_extract(command, check):
    assert command[:2] == ['dpkg-deb', '-x'] and check
    for name in ('usr/bin/gst-launch-1.0', 'usr/bin/gst-inspect-1.0',
                 'usr/share/doc/gstreamer1.0-tools/copyright'):
        audio.write(Path(command[-1]), name, b'fixture')


def stage_audio(root):
    package = root / 'fixture.deb'
    package.write_bytes(b'fixture')
    try:
        with patch.dict(audio.os.environ, A7Z_GSTREAMER_DEB=str(package)), \
                patch.object(audio, 'GSTREAMER_SHA256', hashlib.sha256(b'fixture').hexdigest()), \
                patch.object(subprocess, 'run', side_effect=fake_extract), patch.object(Path, 'symlink_to'):
            return audio.stage(root, audio.validate_status(package_status()))
    finally:
        package.unlink()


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

    def test_untrusted_gstreamer_package_is_not_extracted(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / 'unknown.deb'
            package.write_bytes(b'wrong package')
            with patch.dict(audio.os.environ, A7Z_GSTREAMER_DEB=str(package)), \
                    patch.object(subprocess, 'run') as run, self.assertRaisesRegex(ValueError, 'GStreamer'):
                audio.stage_media(Path(tmp), 'auto')
            run.assert_not_called()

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
            report = stage_audio(root)
            self.assertEqual(report['device'], 'robot_i2s')
            self.assertFalse(report['speaker_verified'])
            self.assertFalse(report['microphone_verified'])
            names = [p.name for p in root.rglob('*')]
            self.assertNotIn('cookie', names)
            self.assertFalse(any(name.endswith(('.ko', '.dtbo')) for name in names))
            for package, module, _, _ in audio.MODULES:
                folder = root / 'usr/src' / package
                self.assertTrue((folder / (module + '.c')).is_file())
                self.assertIn(module, (folder / 'dkms.conf').read_text())
                self.assertTrue((folder / 'overlay.dts').is_file())
            for path, digest in report['source_sha256'].items():
                self.assertEqual(build_image.digest(root / 'usr/src' / path), digest)
            for tool in ('gst-launch-1.0', 'gst-inspect-1.0'):
                self.assertEqual((root / 'usr/bin' / tool).read_bytes(), b'fixture')
            self.assertTrue((root / 'usr/share/doc/a7z-media-tools/copyright').is_file())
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


class AudioRootfs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            for name in ('debugfs', 'mke2fs'):
                build_image.tool(name)
        except ValueError as exc:
            raise unittest.SkipTest(str(exc))

    def test_actual_rootfs_inspection_and_missing_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            _, rootfs, _ = make_disk(directory)
            base = directory / 'fixture'
            kernel = audio.KERNEL
            status = '\n\n'.join('Package: %s\nStatus: install ok installed\nVersion: test' % p
                                   for p in audio.PACKAGES)
            files = {
                'var/lib/dpkg/status': status,
                'usr/src/linux-headers-' + kernel + '/Makefile': 'fixture',
                'usr/src/linux-headers-' + kernel + '/Module.symvers': 'fixture',
                'usr/src/linux-headers-' + kernel + '/include/generated/autoconf.h': 'fixture',
                'usr/bin/dtc': 'fixture', 'usr/sbin/dkms': 'fixture',
                'usr/bin/pulseaudio': 'fixture',
                'opt/duck-echo/asr-deps/vosk/__init__.py': 'fixture',
                'opt/duck-echo/asr-deps/vosk/libvosk.so': 'fixture',
                'opt/duck-echo/models/vosk-model-small-cn-0.22/am/final.mdl': 'fixture',
                'usr/lib/aarch64-linux-gnu/alsa-lib/libasound_module_pcm_pulse.so': 'fixture',
                'boot/extlinux/extlinux.conf': 'append root=UUID=unchanged console=ttyAS0 earlycon\n',
            }
            for name, text in files.items():
                path = base / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            link = base / ('lib/modules/' + kernel + '/build')
            link.parent.mkdir(parents=True)
            link.symlink_to('/usr/src/linux-headers-' + kernel)
            # Fixture is data only; no compiler, kernel or audio executable is run.
            work = directory / 'apply'
            work.mkdir()
            entries = build_image.overlay_entries(base)
            build_image.apply_overlay(rootfs, entries, [], work)
            versions = audio.validate_base(build_image.tool('debugfs'), rootfs)
            self.assertEqual(set(versions), set(audio.PACKAGES))
            build_image.debugfs(rootfs, ['rm /opt/duck-echo/asr-deps/vosk/libvosk.so'],
                                directory, write=True)
            with self.assertRaisesRegex(ValueError, 'libvosk.so'):
                audio.validate_base(build_image.tool('debugfs'), rootfs)
            # Snapshot builds supply their own validated ASR bundle.
            audio.validate_base(build_image.tool('debugfs'), rootfs, check_voice=False)
            build_image.debugfs(rootfs, ['rm /usr/src/linux-headers-' + kernel + '/Module.symvers'],
                                directory, write=True)
            with self.assertRaisesRegex(ValueError, 'inspection failed'):
                audio.validate_base(build_image.tool('debugfs'), rootfs, check_voice=False)


class Bus:
    def __init__(self, who=0x70):
        self.regs = dict.fromkeys(range(128), 0)
        # Recorded 2026-11-30 kissqy cold registers: 107 reads 0, not the
        # reserved-ones value printed in the datasheet. Do not reject it.
        self.regs.update({3: 0x10, 4: 4, 11: 1, 15: 128, 16: 128,
                          43: 128, 44: 128, 102: 2, 107: 0})
        self.who = who
        self.writes = []
        self.fail = None
        self.bad_readback = False

    def read(self, address, register):
        if address == 0x6a:
            if isinstance(self.who, Exception):
                raise self.who
            return self.who
        if address != 0x18:
            raise AssertionError('unexpected probe address')
        if self.bad_readback and self.writes and register == 16:
            return 0
        value = self.regs[register]
        return value | (2 if register in (86, 93) and self.writes else 0)

    def write(self, address, register, value):
        if address != 0x18:
            raise AssertionError('must not configure IMU or other devices')
        self.writes.append((register, value))
        if register == self.fail:
            raise OSError(errno.EIO, 'injected bus fault')
        self.regs[register] = value


class Discovery(unittest.TestCase):
    def test_d1_signature_selects_profile_without_writes_or_identity_claim(self):
        bus = Bus()
        result = hat.discover(bus)
        self.assertEqual(result['selected_profile'], 'pollen-d1')
        self.assertEqual(result['audio']['channel'], 1)
        self.assertFalse(result['board_identity_verified'])
        self.assertFalse(result['initialized'])
        self.assertEqual(bus.writes, [])

    def test_wrong_or_missing_imu_is_not_auto_detected(self):
        for who in (0, 0xff, 0x6c, OSError(errno.ENXIO, 'absent')):
            bus = Bus(who)
            with self.subTest(who=who), self.assertRaisesRegex(ValueError, 'signature'):
                hat.discover(bus)
            self.assertEqual(bus.writes, [])

    def test_verified_legacy_board_can_be_selected_explicitly(self):
        bus = Bus(AssertionError('kissqy has no D1 IMU to probe'))
        result = hat.discover(bus, 'kissqy')
        self.assertEqual(result['identification'], 'explicit-configuration')
        self.assertIsNone(result['imu_who_am_i'])
        self.assertEqual(bus.writes, [])

    def test_bus_errors_are_not_treated_as_absence_even_with_override(self):
        for profile in ('auto', 'pollen-d1'):
            for error in (errno.EIO, errno.EACCES, errno.ETIMEDOUT, errno.EINVAL):
                with self.subTest(profile=profile, error=error), self.assertRaises(OSError):
                    hat.discover(Bus(OSError(error, 'fault')), profile)
        with patch.object(Bus, 'read', side_effect=OSError(errno.EIO, 'codec bus fault')):
            with self.assertRaises(OSError):
                hat.discover(Bus(), 'kissqy')

    def test_unknown_codec_rejected_even_with_explicit_profile(self):
        for register, value in ((0, 1), (4, 0), (102, 0), (110, 255), (8, 0xff)):
            bus = Bus()
            bus.regs[register] = value
            with self.subTest(register=register), self.assertRaises(ValueError):
                hat.discover(bus, 'pollen-d1')
            self.assertEqual(bus.writes, [])

    def test_unknown_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            hat.discover(Bus(), 'guess')

    def test_register_107_is_not_a_chip_identity(self):
        for value in (0, 0x30):
            bus = Bus()
            bus.regs[107] = value
            self.assertEqual(hat.discover(bus)['selected_profile'], 'pollen-d1')

    def test_non_a7z_host_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            node = root / 'sys/firmware/devicetree/base/compatible'
            node.parent.mkdir(parents=True)
            node.write_bytes(b'raspberrypi,5-model-b\0')
            with self.assertRaisesRegex(ValueError, 'Cubie A7Z'):
                hat.verify_host(root)

    def test_kernel_codec_owner_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            node = root / 'sys/firmware/devicetree/base/compatible'
            node.parent.mkdir(parents=True)
            node.write_bytes(b'radxa,cubie-a7z\0')
            (root / 'sys/bus/i2c/devices/7-0018/driver').mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, 'kernel driver'):
                hat.verify_host(root)


class Initialization(unittest.TestCase):
    def test_backup_readback_and_repeat_do_not_claim_physical_audio(self):
        bus = Bus()
        with tempfile.TemporaryDirectory() as temp:
            for _ in range(2):
                result = hat.initialize(bus, hat.discover(bus), Path(temp))
                self.assertTrue(result['initialized'])
                self.assertFalse(result['speaker_verified'])
                self.assertFalse(result['microphone_verified'])
                self.assertTrue(Path(result['backup']).is_file())
            backups = sorted(Path(temp).glob('codec-*.json'))
            self.assertEqual(len(backups), 2)
            self.assertEqual(json.loads(backups[0].read_text())['registers']['3'], 0x10)
        self.assertEqual(bus.regs[16], 40)
        self.assertEqual(bus.regs[43], 24)

    def test_failed_backup_prevents_all_configuration_writes(self):
        bus = Bus()
        with patch.object(Path, 'mkdir', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                hat.initialize(bus, hat.discover(bus), Path('/unused'))
        self.assertEqual(bus.writes, [])

    def test_partial_write_failure_mutes_and_preserves_snapshot(self):
        bus = Bus()
        bus.fail = 16
        with tempfile.TemporaryDirectory() as temp:
            evidence = hat.discover(bus)
            with self.assertRaises(OSError):
                hat.initialize(bus, evidence, Path(temp))
            self.assertFalse(evidence['initialized'])
            self.assertEqual(bus.writes[-2:], [(43, 0x98), (44, 0x98)])
            self.assertTrue(Path(evidence['backup']).exists())

    def test_readback_mismatch_is_failure_and_mutes(self):
        bus = Bus()
        bus.bad_readback = True
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(RuntimeError, 'register 16'):
                hat.initialize(bus, hat.discover(bus), Path(temp))
        self.assertEqual(bus.writes[-2:], [(43, 0x98), (44, 0x98)])


class HatServices(unittest.TestCase):
    def test_unknown_and_connected_inputs_are_not_reported_as_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); adapter={'a':{'org.bluez.Adapter1':{}}}
            self.assertEqual(pad.collect(adapter,root),[])
            with self.assertRaises(RuntimeError): pad.collect({},root)
            bt=dict(adapter,b={'org.bluez.Device1':{'Name':'Gamepad','Connected':True}})
            self.assertTrue(pad.collect(bt,root)[0]['connected'])
            d=root/'event0/device'; (d/'capabilities').mkdir(parents=True)
            (d/'name').write_text('USB controller')
            (d/'capabilities/key').write_text('10000 0 0 0 0')
            self.assertTrue(pad.collect(adapter,root)[0]['connected'])
            (d/'capabilities/key').write_text('broken')
            with self.assertRaises(ValueError): pad.collect(adapter,root)

    def test_image_has_boot_services_and_pinned_schema_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            stage_audio(root)
            for name in ('a7z-hat-mic','duck-echo','a7z-pad-status'):
                self.assertTrue((root/f'etc/systemd/system/{name}.service').is_file())
            echo=(root/'etc/systemd/system/duck-echo.service').read_text(encoding='utf-8')
            self.assertNotIn('1000',echo)
            self.assertIn('ECHO_VOICE_MODE=off',echo)
            self.assertIn('ProtectHome=read-only',echo)
            source=(root/'opt/duck-echo/audio_control.py').read_text(encoding='utf-8')
            self.assertNotIn("'last': last",source)
            compile(source,'audio_control.py','exec')
            self.assertEqual((root/'etc/default/a7z-hat-audio').read_text().strip(), 'A7Z_HAT_PROFILE=auto')
            self.assertIn('EnvironmentFile=-/etc/default/a7z-hat-audio', (root/'etc/systemd/system/a7z-hat-mic.service').read_text())
            self.assertIn('alternate-sample-rate = 48000',(root/'etc/pulse/daemon.conf.d/90-a7z-rate.conf').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
