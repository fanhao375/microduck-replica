#!/usr/bin/env python3
"""Stage I2S0 sources and boot services after checking the base image offline."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

SOURCE = Path(__file__).resolve().parent.parent / 'audio'
KERNEL = '5.15.147-21-a733'
VERSION = '1.1'
PACKAGES = ('dkms', 'gcc', 'make', 'binutils', 'device-tree-compiler', 'python3',
            'alsa-utils', 'libasound2-plugins', 'pulseaudio', 'pulseaudio-utils',
            'linux-headers-' + KERNEL, 'python3-dbus', 'bluez')
MODULES = (
    ('a7z-i2s0-runtime-' + VERSION, 'i2s0_runtime', 'i2s0-runtime-minimal.dts', 'dkms.conf'),
    ('a7z-hat-twi7-1.0', 'hat_twi7_runtime', 'hat_twi7.dts', 'twi7-dkms.conf'),
)
HAT_PROFILES = ('auto', 'kissqy', 'pollen-d1')
GSTREAMER_DEB = SOURCE.parent / 'image/artifacts/gstreamer1.0-tools_1.18.4-2.1_arm64.deb'
GSTREAMER_SHA256 = 'fa89287bf3acc6953ee7e8e21d9fbe5d0777a4c743333977a913bb5c2cd7d4e6'


def installed_packages(status):
    result = {}
    for paragraph in re.split(r'\n\s*\n', status):
        fields = dict(line.split(': ', 1) for line in paragraph.splitlines()
                      if ': ' in line and not line.startswith((' ', '\t')))
        if fields.get('Status') == 'install ok installed':
            result[fields['Package']] = fields.get('Version', '')
    return result


def validate_status(status):
    packages = installed_packages(status)
    missing = sorted(set(PACKAGES) - set(packages))
    if missing:
        raise ValueError('base image lacks audio build/runtime packages: ' + ', '.join(missing)
                         + '; see image/README.md; first boot never downloads packages')
    return {name: packages[name] for name in PACKAGES}


def debugfs(tool, rootfs, command):
    result = subprocess.run([str(tool), '-R', command, str(rootfs)],
                            check=True, capture_output=True, text=True)
    errors = [line for line in result.stderr.splitlines()
              if line and not line.startswith('debugfs ')]
    if errors:
        raise ValueError('base audio inspection failed: ' + '\n'.join(errors))
    return result.stdout


def validate_base(tool, rootfs, *, check_voice=True):
    versions = validate_status(debugfs(tool, rootfs, 'cat /var/lib/dpkg/status'))
    listing = debugfs(tool, rootfs, 'ls -p /lib/modules')
    kernels = {line.split('/')[5] for line in listing.splitlines()
               if len(line.split('/')) > 5 and line.split('/')[5] not in ('.', '..', '')}
    if kernels != {KERNEL}:
        raise ValueError('expected only kernel %s in base image, found %s' % (KERNEL, sorted(kernels)))
    # Package status alone is insufficient: ensure the headers and tools exist.
    headers = '/usr/src/linux-headers-' + KERNEL
    for path in (headers + '/Makefile', headers + '/Module.symvers',
                 headers + '/include/generated/autoconf.h',
                 '/usr/bin/dtc', '/usr/sbin/dkms', '/usr/bin/pulseaudio',
                 '/usr/lib/aarch64-linux-gnu/alsa-lib/libasound_module_pcm_pulse.so'):
        if 'Type: regular' not in debugfs(tool, rootfs, 'stat ' + path):
            raise ValueError('required base audio file is not regular: ' + path)
    link = debugfs(tool, rootfs, 'stat /lib/modules/' + KERNEL + '/build')
    if 'Type: symlink' not in link or headers not in link:
        raise ValueError('kernel build link must point to ' + headers)
    if check_voice:
        for path in ('/opt/duck-echo/asr-deps/vosk/__init__.py',
                     '/opt/duck-echo/asr-deps/vosk/libvosk.so',
                     '/opt/duck-echo/models/vosk-model-small-cn-0.22/am/final.mdl'):
            if 'Type: regular' not in debugfs(tool, rootfs, 'stat ' + path):
                raise ValueError('base lacks prepared Mandarin speech assets: ' + path)
    boot = debugfs(tool, rootfs, 'cat /boot/extlinux/extlinux.conf')
    # Refuse an already conflicting boot configuration; do not guess how to repair it.
    if any('i2s0' in line.lower() for line in boot.splitlines()
           if line.strip() and not line.lstrip().startswith('#')):
        raise ValueError('base boot configuration already enables I2S0; use the clean base')
    return versions


def write(root, name, content, mode=0o644):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    path.chmod(mode)


def stage_media(root, profile):
    """Use the reviewed Debian package offline, including its copyright notice."""
    if profile not in HAT_PROFILES:
        raise ValueError('unknown A7Z HAT profile')
    package = Path(os.environ.get('A7Z_GSTREAMER_DEB', GSTREAMER_DEB))
    if not package.is_file() or hashlib.sha256(package.read_bytes()).hexdigest() != GSTREAMER_SHA256:
        raise ValueError(f'missing or unexpected ARM64 GStreamer package: {package}; see image/README.md')
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['dpkg-deb', '-x', str(package), tmp], check=True)
        for name in ('usr/bin/gst-launch-1.0', 'usr/bin/gst-inspect-1.0'):
            write(root, name, (Path(tmp) / name).read_bytes(), 0o755)
        write(root, 'usr/share/doc/a7z-media-tools/copyright',
              (Path(tmp) / 'usr/share/doc/gstreamer1.0-tools/copyright').read_bytes())
    write(root, 'etc/systemd/system/duck-echo.service.d/20-gstreamer.conf',
          b'[Service]\nEnvironment=GST_REGISTRY_1_0=/run/duck-echo/gstreamer-registry.bin\n')
    write(root, 'etc/default/a7z-hat-audio', f'A7Z_HAT_PROFILE={profile}\n'.encode())
    write(root, 'usr/local/sbin/a7z-hat-mic-init.py',
          (SOURCE / 'a7z-hat-mic-init.py').read_bytes(), 0o755)


def stage_modules(root):
    hashes = {}
    for package, module, tree, config in MODULES:
        sources = {'Makefile': 'Makefile', 'embed_overlay.py': 'embed_overlay.py',
                   module + '.c': 'overlay.c', 'overlay.dts': tree, 'dkms.conf': config}
        for name, source in sources.items():
            content = (SOURCE / 'module' / source).read_bytes()
            path = package + '/' + name
            hashes[path] = hashlib.sha256(content).hexdigest()
            write(root, 'usr/src/' + path, content)
    return hashes


def stage(root, versions, profile='auto'):
    stage_media(root, profile)
    hashes = stage_modules(root)
    write(root, 'usr/local/lib/cubie-duck/audio_setup.py',
          (SOURCE / 'audio_setup.py').read_bytes(), 0o755)
    write(root, 'usr/local/lib/a7z-pad-status/pad_status.py',
          (SOURCE.parent / 'control/pad_status.py').read_bytes())
    for name in ('a7z-i2s0-audio', 'a7z-audio-session', 'a7z-hat-mic', 'duck-echo', 'a7z-pad-status'):
        folder = SOURCE.parent / 'control' if name == 'a7z-pad-status' else SOURCE
        unit = name + '.service'
        write(root, 'etc/systemd/system/' + unit, (folder / unit).read_bytes())
        link = root / 'etc/systemd/system/multi-user.target.wants' / unit
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to('../' + unit)
    for name in ('robotd', 'microduck-studio'):
        write(root, 'etc/systemd/system/' + name + '.service.d/95-i2s0-audio.conf',
              (SOURCE / '95-i2s0-audio.conf').read_bytes())
    write(root, 'etc/pulse/daemon.conf.d/90-a7z-rate.conf',
          b'default-sample-rate = 48000\nalternate-sample-rate = 48000\n')
    echo = SOURCE.parents[1] / 'software/duck-echo'
    for path in sorted(echo.glob('*.py')):
        if not path.name.startswith('test_'):
            content = path.read_text(encoding='utf-8').encode('utf-8')
            # Pinned A7Z Studio predates the optional last-command field. Keep
            # mainline duck-echo unchanged; customize only this image export.
            if path.name == 'audio_control.py':
                old = b",\n                'last': last"
                if content.count(old) != 1:
                    raise ValueError('review duck-echo compatibility baseline')
                content = content.replace(old, b'')
            write(root, 'opt/duck-echo/' + path.name, content)
    report = {'profile': 'auto-pollen-d1' if profile == 'auto' else profile, 'hardware_baseline': '6de86283297e4c49a9da8312cd3395ab83c437e3', 'device': 'robot_i2s',
              'kernel': KERNEL, 'dkms_version': VERSION, 'source_sha256': hashes,
              'base_packages': versions, 'build': 'offline DKMS install at first boot',
              'speaker_verified': False, 'microphone_verified': False,
              'pending_validation': ['fresh-image boot', 'audible robot.sound', 'Pollen D1 audio and capture on fresh image', 'music rhythm on hardware']}
    write(root, 'usr/share/cubie-duck/audio-manifest.json',
          (json.dumps(report, indent=2) + '\n').encode())
    return report
