#!/usr/bin/env python3
"""Stage I2S0 sources and boot services after checking the base image offline."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

SOURCE = Path(__file__).resolve().parent.parent / 'audio'
KERNEL = '5.15.147-21-a733'
VERSION = '1.1'
OFFICIAL_DTBO = '/boot/dtbo/sun60iw2p1-i2s0-2ch.dtbo'
PACKAGES = ('dkms', 'gcc', 'make', 'binutils', 'device-tree-compiler', 'python3',
            'alsa-utils', 'libasound2-plugins', 'pulseaudio', 'pulseaudio-utils',
            'linux-headers-' + KERNEL, 'python3-dbus', 'bluez')
MODULE_FILES = ('i2s0_runtime.c', 'i2s0-runtime-minimal.dts', 'Makefile',
                'embed_overlay.py', 'dkms.conf')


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
                         + '; see audio/README.md; first boot never downloads packages')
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


def stage(root, versions, profile='auto'):
    hashes = {}
    for name in MODULE_FILES:
        content = (SOURCE / 'module' / name).read_bytes()
        hashes[name] = hashlib.sha256(content).hexdigest()
        write(root, 'usr/src/a7z-i2s0-runtime-' + VERSION + '/' + name, content)
    write(root, 'usr/local/lib/cubie-duck/audio_setup.py',
          (SOURCE / 'audio_setup.py').read_bytes(), 0o755)
    for name in ('a7z-i2s0-audio', 'a7z-audio-session'):
        write(root, 'etc/systemd/system/' + name + '.service',
              (SOURCE / (name + '.service')).read_bytes())
        path = root / ('etc/systemd/system/multi-user.target.wants/' + name + '.service')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to('../' + name + '.service')
    for name in ('robotd', 'microduck-studio'):
        write(root, 'etc/systemd/system/' + name + '.service.d/95-i2s0-audio.conf',
              (SOURCE / '95-i2s0-audio.conf').read_bytes())
    from prepare_hat_services import stage as stage_hat
    stage_hat(root, profile)
    report = {'profile': 'auto-pollen-d1' if profile == 'auto' else profile, 'hardware_baseline': '6de86283297e4c49a9da8312cd3395ab83c437e3', 'device': 'robot_i2s',
              'kernel': KERNEL, 'dkms_version': VERSION, 'source_sha256': hashes,
              'base_packages': versions, 'build': 'offline DKMS install at first boot',
              'speaker_verified': False, 'microphone_verified': False,
              'pending_validation': ['fresh-image boot', 'audible robot.sound', 'Pollen D1 audio and capture on fresh image', 'music rhythm on hardware']}
    write(root, 'usr/share/cubie-duck/audio-manifest.json',
          (json.dumps(report, indent=2) + '\n').encode())
    return report
