#!/usr/bin/env python3
"""Translate hid-wiimote keys to a standard evdev gamepad. Python stdlib only."""
import fcntl
import logging
import os
from pathlib import Path
import select
import signal
import struct
import time

EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
SYN_REPORT, SYN_DROPPED = 0, 3
UP, DOWN, LEFT, RIGHT = 103, 108, 105, 106
PLUS, MINUS, HOME, B = 407, 412, 316, 305
WIIMOTE_KEYS = {UP, DOWN, LEFT, RIGHT, PLUS, MINUS, HOME, B, 304, 257, 258}
PAD_KEYS = (304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318)
AXES = (0, 1, 2, 3, 4, 5, 16, 17)
EVENT = struct.Struct('@llHHi')
NAME = 'Microduck Wii Remote'
ENABLED = Path('/etc/microduck-controller/wii-enabled')


def ioctl_code(direction, number, size=0, kind='U'):
    return (direction << 30) | (size << 16) | (ord(kind) << 8) | number


def pressed_keys(fd):
    bits = bytearray(96)
    fcntl.ioctl(fd, ioctl_code(2, 0x18, len(bits), 'E'), bits)
    return {key for key in WIIMOTE_KEYS if bits[key // 8] & (1 << (key % 8))}


class Mapping:
    """Require neutral on connection; B gates motion and Start, minus always stops."""
    def __init__(self):
        self.ready = False
        self.previous = set()
        self.stop_until = 0.0
        self.start = False

    def frame(self, keys, now):
        keys = set(keys) & WIIMOTE_KEYS
        rising = keys - self.previous
        self.previous = keys
        if not keys:
            self.ready = True
        # A fixed pulse prevents a held minus from requesting the native 2s shutdown.
        if rising & {MINUS, HOME}:
            self.stop_until = now + .15
            self.ready = False
            self.start = False
        if PLUS not in keys or B not in keys:
            self.start = False
        elif self.ready and PLUS in rising:
            self.start = True
        stopping = now < self.stop_until
        drive = self.ready and B in keys and not stopping
        buttons = {key: 0 for key in PAD_KEYS}
        buttons[314] = int(stopping)
        buttons[315] = int(self.start and drive)
        axes = {axis: 0 for axis in AXES}
        if drive:
            # One quarter stick travel, no strafe. Conflicting directions cancel.
            axes[1] = 8192 * ((DOWN in keys) - (UP in keys))
            axes[3] = 8192 * ((RIGHT in keys) - (LEFT in keys))
        return buttons, axes


class VirtualPad:
    def __init__(self):
        self.fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
        try:
            for kind in (EV_KEY, EV_ABS):
                fcntl.ioctl(self.fd, ioctl_code(1, 100, 4), kind)
            for key in PAD_KEYS:
                fcntl.ioctl(self.fd, ioctl_code(1, 101, 4), key)
            for axis in AXES:
                fcntl.ioctl(self.fd, ioctl_code(1, 103, 4), axis)
            maximum, minimum = [0] * 64, [0] * 64
            for axis in AXES:
                minimum[axis], maximum[axis] = (-32768, 32767)
            for axis in (2, 5):
                minimum[axis], maximum[axis] = (0, 255)
            for axis in (16, 17):
                minimum[axis], maximum[axis] = (-1, 1)
            # Xbox 360 USB input identity supplies the standard gilrs mapping.
            descriptor = struct.pack('@80sHHHHI', NAME.encode(), 3, 0x045e, 0x028e, 0x0114, 0)
            descriptor += struct.pack('@256i', *(maximum + minimum + [0] * 128))
            os.write(self.fd, descriptor)
            fcntl.ioctl(self.fd, ioctl_code(0, 1))
            self.previous = None
            self.write(Mapping().frame(set(), 0))
        except BaseException:
            os.close(self.fd)
            raise

    def write(self, frame):
        if frame == self.previous:
            return
        buttons, axes = frame
        events = [(EV_KEY, key, value) for key, value in buttons.items()]
        events += [(EV_ABS, axis, value) for axis, value in axes.items()]
        events.append((EV_SYN, SYN_REPORT, 0))
        os.write(self.fd, b''.join(EVENT.pack(0, 0, *event) for event in events))
        self.previous = frame

    def close(self):
        try:
            self.write(Mapping().frame(set(), 0))
            fcntl.ioctl(self.fd, ioctl_code(0, 2))
        finally:
            os.close(self.fd)


def candidates():
    for entry in sorted(Path('/sys/class/input').glob('event*')):
        try:
            name = (entry / 'device/name').read_text().strip()
            vendor = (entry / 'device/id/vendor').read_text().strip()
            if name == 'Nintendo Wii Remote' and vendor == '057e':
                yield Path('/dev/input') / entry.name
        except OSError:
            continue


def run_remote(path, enabled=lambda: True):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    pad = None
    try:
        # Keep the physical keyboard-style device from also reaching other consumers.
        fcntl.ioctl(fd, ioctl_code(1, 0x90, 4, 'E'), 1)
        keys = pressed_keys(fd)
        mapper = Mapping()
        pad = VirtualPad()
        poll = select.poll()
        poll.register(fd, select.POLLIN | select.POLLHUP | select.POLLERR)
        dropping = False
        logging.info('Connected %s; release all buttons before driving', path)
        while enabled():
            for _, flags in poll.poll(20):
                if flags & (select.POLLHUP | select.POLLERR | select.POLLNVAL):
                    return
                data = os.read(fd, EVENT.size * 64)
                if not data or len(data) % EVENT.size:
                    return
                for _, _, kind, code, value in EVENT.iter_unpack(data):
                    if kind == EV_SYN and code == SYN_DROPPED:
                        # Lost events: immediately neutralize and require release/re-arm.
                        pad.write(Mapping().frame(set(), 0))
                        mapper = Mapping()
                        dropping = True
                    elif kind == EV_SYN and code == SYN_REPORT:
                        if dropping:
                            keys = pressed_keys(fd)
                            dropping = False
                        pad.write(mapper.frame(keys, time.monotonic()))
                    elif not dropping and kind == EV_KEY and code in WIIMOTE_KEYS:
                        if value:
                            keys.add(code)
                        else:
                            keys.discard(code)
            if not dropping:
                pad.write(mapper.frame(keys, time.monotonic()))
    finally:
        try:
            if pad is not None:
                pad.close()
        finally:
            os.close(fd)
        logging.info('Disconnected; virtual gamepad removed')


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    # Also guard direct invocation; installing files must never opt in to Wii.
    if not ENABLED.is_file():
        logging.info('Original controller selected; Wii adapter is disabled')
        return
    def stop(signum, frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    lockdir = Path('/run/microduck-wiimote')
    lockdir.mkdir(exist_ok=True)
    with (lockdir / 'lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while ENABLED.is_file():
            for path in candidates():
                try:
                    run_remote(path, enabled=ENABLED.is_file)
                except OSError:
                    logging.exception('Controller unavailable; retrying')
                break
            time.sleep(1)


if __name__ == '__main__':
    main()
