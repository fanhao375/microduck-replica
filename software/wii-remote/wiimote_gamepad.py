#!/usr/bin/env python3
"""Expose one Bluetooth Wii Remote as a standard gamepad for padd."""
import os
import re
import select
import struct
import sys
import time
from pathlib import Path

if sys.platform == "linux":
    import fcntl

EV_SYN, EV_KEY = 0, 1
SYN_REPORT, SYN_DROPPED = 0, 3
UP, DOWN, LEFT, RIGHT = 103, 108, 105, 106
PLUS, MINUS, HOME, B = 407, 412, 316, 305
WIIMOTE_KEYS = {UP, DOWN, LEFT, RIGHT, PLUS, MINUS, HOME, B, 304, 257, 258}
EVENT = struct.Struct('@llHHi')
NAME = 'Microduck Wii Remote'
UHID_CREATE2, UHID_INPUT2 = 11, 12
# HID Game Pad: 15 buttons and one padding bit, then signed X, Y, Rx, Ry.
DESCRIPTOR = bytes.fromhex(
    '05 01 09 05 a1 01'
    '05 09 19 01 29 0f 15 00 25 01 75 01 95 0f 81 02'
    '95 01 81 03'
    '05 01 09 30 09 31 09 33 09 34'
    '16 00 80 26 ff 7f 75 10 95 04 81 02 c0'
)


def evdev_ioctl(direction, number, size):
    return (direction << 30) | (size << 16) | (ord('E') << 8) | number


def pressed_keys(fd):
    bits = bytearray(96)
    fcntl.ioctl(fd, evdev_ioctl(2, 0x18, len(bits)), bits)
    return {key for key in WIIMOTE_KEYS if bits[key // 8] & (1 << (key % 8))}


class Mapping:
    """Map the D-pad directly after neutral. Only Start requires B."""
    def __init__(self):
        self.ready = False
        self.previous = set()
        self.stop_until = 0.0
        self.start = False

    def frame(self, keys, now):
        keys = set(keys) & WIIMOTE_KEYS
        rising = keys - self.previous
        self.previous = keys
        # Always send a release frame between Select pulses, even when a
        # second stop key rises on the exact frame that ends the first pulse.
        was_stopping = bool(self.stop_until)
        if now >= self.stop_until:
            self.stop_until = 0
            if not keys:
                self.ready = True
        # A fixed pulse prevents a held minus from requesting the native 2s shutdown.
        if not was_stopping and rising & {MINUS, HOME}:
            self.stop_until = now + .15
            self.ready = False
            self.start = False
        if PLUS not in keys or B not in keys:
            self.start = False
        elif self.ready and PLUS in rising:
            self.start = True
        stopping = bool(self.stop_until)
        buttons = {314: int(stopping), 315: int(self.start)}
        axes = {1: 0, 3: 0}
        if self.ready:
            # One quarter stick travel, no strafe. Conflicting directions cancel.
            axes[1] = 8192 * ((DOWN in keys) - (UP in keys))
            axes[3] = 8192 * ((RIGHT in keys) - (LEFT in keys))
        return buttons, axes


def remote_address(fd):
    # Check the open descriptor as well as the udev match before grabbing input.
    dev = os.fstat(fd).st_rdev
    source = Path(f'/sys/dev/char/{os.major(dev)}:{os.minor(dev)}/device')
    if (source / 'name').read_text().strip() != 'Nintendo Wii Remote':
        raise ValueError('Expected the main Wii Remote input device')
    identity = bytearray(8)
    fcntl.ioctl(fd, evdev_ioctl(2, 0x02, 8), identity)
    bus, vendor, product, _ = struct.unpack('=4H', identity)
    if (bus, vendor) != (5, 0x057e) or product not in (0x0306, 0x0330):
        raise ValueError('Unexpected Wii Remote identity')
    # hid-wiimote stores the Bluetooth address on its parent HID device.
    uevent = (source / 'device/uevent').read_text()
    match = re.search(r'^HID_UNIQ=((?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2})$', uevent, re.M)
    if not match:
        raise ValueError('No Wii Remote Bluetooth address')
    return match[1]


def create_gamepad(fd, address):
    # UHID preserves the physical MAC for Studio's stock pairing check.
    header = struct.pack('=I128s64s64sHHIIII', UHID_CREATE2, NAME.encode(), b'',
                         address.encode(), len(DESCRIPTOR), 6, 0, 0, 1, 0)
    os.write(fd, header + DESCRIPTOR)


def report(frame):
    buttons, axes = frame
    # HID buttons 11 and 12 are Linux BTN_SELECT and BTN_START.
    mask = (buttons[314] << 10) | (buttons[315] << 11)
    payload = struct.pack('=H4h', mask, 0, axes[1], axes[3], 0)
    return struct.pack('=IH', UHID_INPUT2, len(payload)) + payload


def forward(source, gamepad):
    mapper = Mapping()
    keys = pressed_keys(source)
    neutral = report(Mapping().frame(set(), 0))
    os.write(gamepad, report(mapper.frame(keys, time.monotonic())))
    poll = select.poll()
    poll.register(source, select.POLLIN)
    dropping = False
    while True:
        # Wake to release Select even if no button changes arrive.
        timeout = None
        if mapper.stop_until:
            timeout = max(0, int((mapper.stop_until - time.monotonic()) * 1000) + 1)
        events = poll.poll(timeout)
        if not events:
            os.write(gamepad, report(mapper.frame(keys, time.monotonic())))
            continue
        if events[0][1] & (select.POLLHUP | select.POLLERR | select.POLLNVAL):
            return
        data = os.read(source, EVENT.size * 64)
        if not data:
            return
        for _, _, kind, code, value in EVENT.iter_unpack(data):
            if kind == EV_SYN and code == SYN_DROPPED:
                os.write(gamepad, neutral)
                mapper = Mapping()
                dropping = True
            elif kind == EV_SYN and code == SYN_REPORT:
                if dropping:
                    keys = pressed_keys(source)
                    dropping = False
                os.write(gamepad, report(mapper.frame(keys, time.monotonic())))
            elif not dropping and kind == EV_KEY and code in WIIMOTE_KEYS:
                if value:
                    keys.add(code)
                else:
                    keys.discard(code)


def main():
    if sys.platform != "linux":
        raise SystemExit("The Wii Remote adapter requires Linux with UHID.")
    with open(sys.argv[1], 'rb', buffering=0) as remote, open('/dev/uhid', 'r+b', buffering=0) as gamepad:
        address = remote_address(remote.fileno())
        fcntl.ioctl(remote, evdev_ioctl(1, 0x90, 4), 1)  # EVIOCGRAB
        create_gamepad(gamepad.fileno(), address)
        forward(remote.fileno(), gamepad.fileno())


if __name__ == '__main__':
    main()
