"""Offline inputs for the A7Z system GStreamer and the preview6 HAT."""
import hashlib
from pathlib import Path

from prepare_audio import SOURCE, write

TOOLS = {
    'gst-launch-1.0': 'c960c55f9c280f74551c3af286b339169cea76867307248261be44bd121d8c9b',
    'gst-inspect-1.0': 'cd79ae903dd3e20b78b307029bcabbd399118344728d4993a997e3ff2c28eeb5',
}
ECHO_INSTALL = 'opt/duck-echo/install.py'
PREVIEW6_ECHO_SHA = '7ecfcfe16c24c5ce8f48192fa232ca60d307f3715983fb828ddbad44b998aae9'
HAT_PROFILES = ('auto', 'kissqy', 'pollen-d1')


def stage_profile(root, profile):
    if profile not in HAT_PROFILES:
        raise ValueError('unknown A7Z HAT profile')
    write(root, 'etc/default/a7z-hat-audio', f'A7Z_HAT_PROFILE={profile}\n'.encode())


def stage_tools(root):
    assets = SOURCE.parent / 'media-tools'
    for name, expected in TOOLS.items():
        content = (assets / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError('unexpected ARM64 GStreamer tool: ' + name)
        write(root, 'usr/bin/' + name, content, 0o755)
    write(root, 'usr/share/doc/a7z-media-tools/copyright', (assets / 'copyright').read_bytes())
    write(root, 'etc/systemd/system/duck-echo.service.d/20-gstreamer.conf',
          (SOURCE / 'duck-echo-gstreamer.conf').read_bytes())


def synced_entries(image, entries, work, profile):
    root = work / 'media-inputs'
    stage_profile(root, profile)
    stage_tools(root)
    write(root, 'usr/local/sbin/a7z-hat-mic-init.py',
          (SOURCE / 'a7z-hat-mic-init.py').read_text(encoding='utf-8').encode(), 0o755)
    write(root, ECHO_INSTALL, (SOURCE.parents[1] / 'software/duck-echo/install.py')
          .read_text(encoding='utf-8').encode())
    merged = {item['path']: item for item in entries}
    for item in image.overlay_entries(root):
        path = item['path']
        previous = merged.get(path)
        if previous is not None:
            if previous['kind'] == item['kind'] == 'directory':
                continue
            if (previous['kind'] != 'file' or
                    (previous.get('sha256') != item.get('sha256') and
                     (path != '/' + ECHO_INSTALL or previous.get('sha256') != PREVIEW6_ECHO_SHA))):
                raise ValueError('conflicting media overlay entry: ' + path)
        merged[path] = item
    return sorted(merged.values(), key=lambda item: (item['path'].count('/'), item['path']))
