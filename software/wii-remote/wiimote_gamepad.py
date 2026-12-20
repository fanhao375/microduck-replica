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
A, ONE, TWO = 304, 257, 258
DIRECTIONS = {UP, DOWN, LEFT, RIGHT}
WIIMOTE_KEYS = DIRECTIONS | {PLUS, MINUS, HOME, B, A, ONE, TWO}

# Linux input codes of the generic virtual pad (not Xbox vendor-specific X/Y).
SOUTH, EAST, NORTH, WEST = 304, 305, 307, 308
LB, RB, SELECT, START, L3 = 310, 311, 314, 315, 317
LX, LY, LT, RX, RY, RT, HAT_X, HAT_Y = 0, 1, 2, 3, 4, 5, 16, 17
PLAIN = {A: SOUTH, ONE: LB, TWO: RB, MINUS: LT, PLUS: RT}
SHIFT = {A: WEST, ONE: NORTH, TWO: EAST, PLUS: START}
# Hat values run clockwise from up. Zero is the HID null state.
HAT = {(0, -1): 1, (1, 0): 3, (0, 1): 5, (-1, 0): 7}
# Each step is 10% of signed 16-bit stick travel.
MIN_STEP, MAX_STEP = 1, 10
DEFAULT_STEP = MIN_STEP
STRAFE_TRAVEL = round(32767 * DEFAULT_STEP / MAX_STEP)
TILT_TRAVEL = 8192
CHORD_WINDOW = .3  # Time to add a service key before B + Minus commits.
EVENT = struct.Struct('@llHHi')
# V1 also sent Select on Minus. Let Studio choose the right emergency instructions.
NAME = 'Microduck Wii Remote v2'
UHID_CREATE2, UHID_INPUT2 = 11, 12
# HID Game Pad: 15 buttons + padding, X/Y/Rx/Ry, unsigned Z/Rz triggers and hat.
DESCRIPTOR = bytes.fromhex(
    '05 01 09 05 a1 01'
    '05 09 19 01 29 0f 15 00 25 01 75 01 95 0f 81 02'
    '95 01 81 03'
    '05 01 09 30 09 31 09 33 09 34'
    '16 00 80 26 ff 7f 75 10 95 04 81 02'
    '09 32 09 35 15 00 26 ff 00 75 08 95 02 81 02'
    '09 39 15 01 25 08 35 00 46 3b 01 65 14 75 08 95 01 81 42 c0'
)


def evdev_ioctl(direction, number, size):
    return (direction << 30) | (size << 16) | (ord('E') << 8) | number


def pressed_keys(fd):
    bits = bytearray(96)
    fcntl.ioctl(fd, evdev_ioctl(2, 0x18, len(bits)), bits)
    return {key for key in WIIMOTE_KEYS if bits[key // 8] & (1 << (key % 8))}


class Mapping:
    """Choose a binding on press. Changing layers never replays held keys."""
    def __init__(self):
        self.ready = False
        self.previous = set()
        self.stop_until = 0.0
        self.sit_until = 0.0
        self.active = set()
        self.drive_step = DEFAULT_STEP
        self.chord_until = 0.0
        self.command = None

    def frame(self, keys, now):
        keys = set(keys) & WIIMOTE_KEYS
        rising = keys - self.previous
        previous, self.previous = self.previous, keys
        buttons = dict.fromkeys((SOUTH, EAST, NORTH, WEST, LB, RB, SELECT, START, L3), 0)
        axes = dict.fromkeys((LX, LY, RX, RY, LT, RT, HAT_X, HAT_Y), 0)
        # An expired pulse still needs a release report before a new one can start.
        was_stopping = bool(self.stop_until)
        if now >= self.stop_until:
            self.stop_until = 0
        if now >= self.sit_until:
            self.sit_until = 0
        # A tap commits immediately on release. A held chord commits once
        # without waiting for release. A third key consumes the chord instead.
        if self.chord_until and now >= self.chord_until and keys - {B, MINUS}:
            # A delayed poll must not turn a late third key into a service command.
            self.ready = False
        elif self.chord_until and keys <= {B, MINUS} and (
                now >= self.chord_until or keys != {B, MINUS}):
            self.sit_until = now + .15
            self.ready = False
        if not keys and not (self.stop_until or self.sit_until):
            self.ready = True
        # Home always wins. Release Select promptly, even if Home stays held.
        if HOME in rising:
            self.sit_until = 0
            # Select fires on release. Never extend a power chord or a stop pulse.
            if self.command != TWO and not was_stopping:
                self.stop_until = now + .15
            self.ready = False
        if not self.ready or not keys:
            self.active.clear()
            self.drive_step = DEFAULT_STEP
            self.chord_until = 0
            self.command = None
            buttons[SELECT] = int(bool(self.stop_until))
            axes[HAT_Y] = int(bool(self.sit_until))
            return buttons, axes

        # B + Minus must be held on their own before a service command.
        # Allow one command per chord. Releasing any part returns to neutral
        # until all keys are up, including after a long Select (power off).
        if keys == {B, MINUS} and MINUS in rising and previous <= {B}:
            self.chord_until = now + CHORD_WINDOW
            self.active.clear()
        if self.chord_until or self.command is not None:
            extra = keys - {B, MINUS}
            if extra:
                self.chord_until = 0
            if not {B, MINUS} <= keys or len(extra) > 1 or (
                    self.command is not None and extra != {self.command}):
                self.ready = False
                self.command = None
                return buttons, axes
            if extra:
                self.command = next(iter(extra))
                if self.command in (UP, LEFT, RIGHT):
                    axes[HAT_X] = int(RIGHT in keys) - int(LEFT in keys)
                    axes[HAT_Y] = -int(UP in keys)
                elif self.command == ONE:
                    buttons[L3] = 1
                elif self.command == TWO:
                    buttons[SELECT] = 1
            return buttons, axes

        shifted = B in keys
        if shifted != (B in previous):
            self.active.clear()
        self.active.intersection_update(keys)
        # Consume +/- on press. Never replay a held speed key as a beak
        # trigger when the direction is released first.
        if shifted or not (self.active & DIRECTIONS):
            self.drive_step = DEFAULT_STEP
        if not shifted and keys & DIRECTIONS:
            if self.active & DIRECTIONS and not {PLUS, MINUS} <= keys:
                delta = (PLUS in rising) - (MINUS in rising)
                self.drive_step = max(MIN_STEP, min(MAX_STEP, self.drive_step + delta))
            rising -= {PLUS, MINUS}
        self.active.update(rising - {B})
        if shifted and MINUS in keys:
            # An incomplete or out-of-order chord must not issue Start or a skill.
            self.active.clear()
            return buttons, axes
        x = (RIGHT in self.active) - (LEFT in self.active)
        y = (DOWN in self.active) - (UP in self.active)
        if shifted:
            axes[LX], axes[RY] = x * STRAFE_TRAVEL, y * TILT_TRAVEL
        else:
            travel = round(32767 * self.drive_step / MAX_STEP)
            axes[RX], axes[LY] = x * travel, y * travel
        for key, code in (SHIFT if shifted else PLAIN).items():
            if key in self.active:
                if code in (LT, RT):
                    axes[code] = 255
                else:
                    buttons[code] = 1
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
    # Generic gamepad HID usages 1..15 map to BTN_GAMEPAD + 0..14.
    mask = sum(value << (code - SOUTH) for code, value in buttons.items())
    hat = HAT.get((axes[HAT_X], axes[HAT_Y]), 0)
    payload = struct.pack('=H4h3B', mask, axes[LX], axes[LY], axes[RX], axes[RY],
                          axes[LT], axes[RT], hat)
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
        # Resolve held chords and end pulses even without new input events.
        timeout = None
        deadline = mapper.stop_until or mapper.sit_until or mapper.chord_until
        if deadline:
            timeout = max(0, int((deadline - time.monotonic()) * 1000) + 1)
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
