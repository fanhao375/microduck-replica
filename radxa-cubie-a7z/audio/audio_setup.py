#!/usr/bin/env python3
"""New-image audio initialization. Never sends robot/servo or playback commands."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

KERNEL = '5.15.147-21-a733'
MODULE = 'a7z-i2s0-runtime'
VERSION = '1.1'
SINK = 'alsa_output.platform-i2s0_audio_test.stereo-fallback'
STATE = Path('/var/lib/cubie-duck')
BEGIN = '# BEGIN managed A7Z I2S0 audio'
END = '# END managed A7Z I2S0 audio'


def radxa_account():
    import pwd
    return pwd.getpwnam('radxa')


def run(*command, **kwargs):
    return subprocess.run(command, check=True, capture_output=True, text=True,
                          timeout=kwargs.pop('timeout', 60), **kwargs).stdout.strip()


def write(path, content, mode=0o644):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.a7z-tmp')
    temporary.write_text(content, encoding='utf-8')
    temporary.chmod(mode)
    temporary.replace(path)


def alsa_config(existing, uid):
    """Preserve unrelated defaults and refuse an ambiguous existing PCM name."""
    pattern = re.escape(BEGIN) + r'.*?' + re.escape(END) + r'\n?'
    previous = re.findall(pattern, existing, flags=re.S)
    if len(previous) > 1 or existing.count(BEGIN) != len(previous) or existing.count(END) != len(previous):
        raise ValueError('invalid managed ALSA block')
    other = re.sub(pattern, '', existing, flags=re.S)
    if re.search(r'\bpcm\.!?robot_i2s\b', other):
        raise ValueError('unmanaged robot_i2s PCM exists; review /etc/asound.conf')
    return (other.rstrip() + '\n' + BEGIN + '\n'
            'pcm.robot_i2s {\n    type pulse\n'
            '    server "unix:/run/user/%d/pulse/native"\n' % uid
            + '    device "%s"\n}\n' % SINK + END + '\n')


def configure(account, root=Path('/')):
    """Generate host-specific paths, never authentication cookie contents."""
    uid = account.pw_uid
    home = account.pw_dir
    # Paths enter PulseAudio and systemd configuration; reject ambiguous syntax.
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+', home) or uid <= 0:
        raise ValueError('unsupported radxa home or UID')
    server = 'unix:/run/user/%d/pulse/native' % uid
    cookie = home + '/.config/pulse/cookie'
    alsa = root / 'etc/asound.conf'
    content = alsa_config(alsa.read_text() if alsa.exists() else '', uid)
    write(alsa, content)
    write(root / 'etc/cubie-duck/audio.env',
          'PULSE_SERVER=%s\nPULSE_COOKIE=%s\n' % (server, cookie))
    write(root / 'root/.config/pulse/client.conf',
          'default-server = %s\ncookie-file = %s\nautospawn = no\n' % (server, cookie), 0o600)


def install():
    if os.uname().release != KERNEL:
        raise RuntimeError('first-boot audio build supports only ' + KERNEL)
    if not Path('/lib/modules', KERNEL, 'build/Makefile').is_file():
        raise RuntimeError('matching kernel headers are missing')
    account = radxa_account()
    configure(account)
    status = run('/usr/sbin/dkms', 'status', '-m', MODULE, '-v', VERSION)
    if not status:
        run('/usr/sbin/dkms', 'add', '-m', MODULE, '-v', VERSION)
    # DKMS install also builds if necessary; no network and no modprobe here.
    # Re-running after an interrupted first boot is supported by DKMS.
    run('/usr/sbin/dkms', 'install', '-m', MODULE, '-v', VERSION, '-k', KERNEL, timeout=240)
    hat = run('/usr/sbin/dkms', 'status', '-m', 'a7z-hat-twi7', '-v', '1.0')
    if not hat:
        run('/usr/sbin/dkms', 'add', '-m', 'a7z-hat-twi7', '-v', '1.0')
    run('/usr/sbin/dkms', 'install', '-m', 'a7z-hat-twi7', '-v', '1.0', '-k', KERNEL, timeout=240)
    run('/sbin/depmod', '-a', KERNEL)
    write(STATE / 'audio-install.json', json.dumps({
        'kernel': KERNEL, 'module': MODULE, 'version': VERSION,
        'uid': account.pw_uid, 'speaker_verified': False, 'microphone_verified': False,
    }, indent=2) + '\n')


def wait_card():
    for _ in range(100):
        if any(p.read_text().strip() == 'sndi2s0' for p in Path('/proc/asound').glob('card*/id')):
            return
        time.sleep(0.1)
    raise RuntimeError('I2S0 module loaded but ALSA card sndi2s0 did not appear')


def session():
    boot_id = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    write(STATE / 'audio-ready.json', json.dumps({
        'boot_id': boot_id, 'route_ready': False,
        'speaker_verified': False, 'microphone_verified': False,
    }, indent=2) + '\n')
    account = radxa_account()
    configure(account)
    run('loginctl', 'enable-linger', 'radxa')
    run('systemctl', 'start', 'user@%d.service' % account.pw_uid)
    env = dict(os.environ, XDG_RUNTIME_DIR='/run/user/%d' % account.pw_uid,
               DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/%d/bus' % account.pw_uid,
               PULSE_SERVER='unix:/run/user/%d/pulse/native' % account.pw_uid,
               PULSE_COOKIE=account.pw_dir + '/.config/pulse/cookie')
    # Existing env from a caller must not point this user manager at root's home.
    def user(*args):
        return run('runuser', '-u', 'radxa', '--', *args, env=env, timeout=15)
    user('systemctl', '--user', 'enable', '--now', 'pulseaudio.socket')
    user('systemctl', '--user', 'start', 'pulseaudio.service')
    for _ in range(30):
        try:
            sinks = user('pactl', 'list', 'short', 'sinks')
            if any(len(row.split()) > 1 and row.split()[1] == SINK for row in sinks.splitlines()):
                # Check root authentication too, without reading or copying the cookie.
                run('pactl', 'info', env=env, timeout=10)
                write(STATE / 'audio-ready.json', json.dumps({
                    'sink': SINK, 'uid': account.pw_uid, 'route_ready': True, 'boot_id': boot_id,
                    'speaker_verified': False, 'microphone_verified': False,
                }, indent=2) + '\n')
                return
        except subprocess.CalledProcessError:
            pass
        time.sleep(0.5)
    raise RuntimeError('I2S0 PulseAudio sink or root authentication not ready')


if __name__ == '__main__':
    if os.geteuid() != 0:
        raise SystemExit('audio setup requires root on the A7Z')
    compatible = Path('/sys/firmware/devicetree/base/compatible').read_bytes().split(b'\0')
    if b'radxa,cubie-a7z' not in compatible:
        raise SystemExit('expected Cubie A7Z')
    actions = {'install': install, 'card': wait_card, 'session': session}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        raise SystemExit('usage: audio_setup.py install|card|session')
    actions[sys.argv[1]]()
