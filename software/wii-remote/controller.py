#!/usr/bin/env python3
"""Install the optional Wii adapter and explicitly select original or Wii input."""
import argparse
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys

FLAG = Path('etc/microduck-controller/wii-enabled')
UNIT = 'microduck-wiimote.service'
FILES = {
    'wiimote_gamepad.py': 'usr/local/lib/microduck-wiimote/wiimote_gamepad.py',
    'controller.py': 'usr/local/lib/microduck-wiimote/controller.py',
    UNIT: 'etc/systemd/system/' + UNIT,
    '99-microduck-wiimote.rules': 'etc/udev/rules.d/99-microduck-wiimote.rules',
}
LAUNCHER = '''#!/bin/sh
exec /usr/bin/python3 -I /usr/local/lib/microduck-wiimote/controller.py "$@"
'''


class Controller:
    def __init__(self, root=Path('/'), run=subprocess.run):
        self.root = Path(root)
        self.flag = self.root / FLAG
        self.run = run

    def command(self, *args):
        return self.run(list(args), check=True)

    def mode(self):
        return 'wii' if self.flag.is_file() else 'original'

    def require_stopped(self):
        # Never change input devices beneath a running control loop.
        for unit in ('robotd.service', 'padd.service'):
            state = self.run(['systemctl', 'is-active', unit], check=False,
                             capture_output=True, text=True).stdout.strip()
            if state not in ('inactive', 'failed', 'unknown'):
                raise RuntimeError(f'{unit} must be stopped before changing controller mode')

    def refresh_input(self):
        self.command('udevadm', 'control', '--reload-rules')
        # Target only the Wii source, never unrelated keyboards or gamepads.
        for entry in (self.root / 'sys/class/input').glob('event*'):
            try:
                if (entry / 'device/name').read_text().strip() == 'Nintendo Wii Remote':
                    self.command('udevadm', 'trigger', '--action=change', str(entry))
            except FileNotFoundError:
                pass  # The controller disconnected while we enumerated it.
        self.command('udevadm', 'settle')

    def require_single_controller(self):
        # padd selects a connected gamepad itself; do not promise to override it.
        remotes = 0
        for entry in (self.root / 'sys/class/input').glob('event*'):
            try:
                name = (entry / 'device/name').read_text().strip()
            except FileNotFoundError:
                continue
            if name == 'Nintendo Wii Remote':
                remotes += 1
                continue
            if name == 'Microduck Wii Remote':
                continue
            result = self.run(['udevadm', 'info', '--query=property', '--path=' + str(entry)],
                              check=True, capture_output=True, text=True)
            if 'ID_INPUT_JOYSTICK=1' in result.stdout.splitlines():
                raise RuntimeError(f'Disconnect other gamepads before selecting Wii: {name}')
        if remotes > 1:
            raise RuntimeError('Connect only one Wii Remote at a time')

    def original(self):
        # Stop first: release the grab, neutralize, and remove the virtual device.
        self.command('systemctl', 'disable', '--now', UNIT)
        self.flag.unlink(missing_ok=True)
        self.refresh_input()

    def select(self, mode):
        if mode not in ('original', 'wii'):
            raise ValueError('unknown controller mode')
        self.require_stopped()
        self.original()
        if mode == 'wii':
            try:
                self.require_single_controller()
                self.flag.parent.mkdir(parents=True, exist_ok=True)
                self.flag.touch(mode=0o644)
                self.refresh_input()
                self.command('systemctl', 'enable', '--now', UNIT)
                self.command('systemctl', 'is-active', '--quiet', UNIT)
            except BaseException:
                # Failed activation must not leave a persistent Wii opt-in behind.
                self.flag.unlink(missing_ok=True)
                self.original()
                raise

    def install(self, source, *, offline=False):
        for name in FILES:
            if not (source / name).is_file():
                raise RuntimeError('install must be run from the complete software/wii-remote directory')
        if not offline:
            self.require_stopped()
            # An earlier installation may still be running, including custom images.
            if (self.root / FILES[UNIT]).exists():
                self.command('systemctl', 'disable', '--now', UNIT)
        for name, destination in FILES.items():
            target = self.root / destination
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, target)
            target.chmod(0o644)
        launcher = self.root / 'usr/local/bin/microduck-controller'
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text(LAUNCHER)
        launcher.chmod(0o755)
        self.flag.unlink(missing_ok=True)
        # Remove the old custom-image autostart and module-load configuration too.
        (self.root / ('etc/systemd/system/multi-user.target.wants/' + UNIT)).unlink(missing_ok=True)
        (self.root / 'etc/modules-load.d/microduck-wiimote.conf').unlink(missing_ok=True)
        if not offline:
            self.command('systemctl', 'daemon-reload')
            self.original()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('status', 'original', 'wii', 'install'))
    parser.add_argument('--root', type=Path, help='install into an offline image root; install only')
    args = parser.parse_args()
    if args.root is not None and (args.action != 'install' or args.root.resolve() == Path('/')):
        parser.error('--root is only for installation into an offline image directory')
    control = Controller(args.root.resolve() if args.root is not None else Path('/'))
    if args.action == 'status':
        print(control.mode())
        return
    if args.root is None and os.geteuid() != 0:
        parser.error('run with sudo')
    # Serialise live changes. Offline installation does not touch the host system.
    lockpath = control.root / 'run/lock/microduck-controller.lock'
    lockpath.parent.mkdir(parents=True, exist_ok=True)
    try:
        with lockpath.open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.action == 'install':
                control.install(Path(__file__).resolve().parent, offline=args.root is not None)
            else:
                control.select(args.action)
        print(f'Selected controller: {control.mode()}')
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
