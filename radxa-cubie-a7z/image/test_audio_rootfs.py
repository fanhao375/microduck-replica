"""Check the real debugfs reader against a disposable base root filesystem."""
from pathlib import Path
import tempfile
import unittest

import build_image
import prepare_audio
from test_build_image import make_disk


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
            kernel = prepare_audio.KERNEL
            status = '\n\n'.join('Package: %s\nStatus: install ok installed\nVersion: test' % p
                                   for p in prepare_audio.PACKAGES)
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
            versions = prepare_audio.validate_base(build_image.tool('debugfs'), rootfs)
            self.assertEqual(set(versions), set(prepare_audio.PACKAGES))
            build_image.debugfs(rootfs, ['rm /opt/duck-echo/asr-deps/vosk/libvosk.so'],
                                directory, write=True)
            with self.assertRaisesRegex(ValueError, 'libvosk.so'):
                prepare_audio.validate_base(build_image.tool('debugfs'), rootfs)
            # Snapshot builds supply their own validated ASR bundle.
            prepare_audio.validate_base(build_image.tool('debugfs'), rootfs, check_voice=False)
            build_image.debugfs(rootfs, ['rm /usr/src/linux-headers-' + kernel + '/Module.symvers'],
                                directory, write=True)
            with self.assertRaisesRegex(ValueError, 'inspection failed'):
                prepare_audio.validate_base(build_image.tool('debugfs'), rootfs, check_voice=False)


if __name__ == '__main__':
    unittest.main()
