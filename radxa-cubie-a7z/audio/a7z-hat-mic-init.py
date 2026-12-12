#!/usr/bin/env python3
"""A7Z Pollen D1-compatible audio discovery and initialization.

No servo packets, GPIO direction toggles, IMU configuration or playback.
The D1 EEPROM is DNP: a component signature is NOT a board serial/revision ID.
"""
import argparse
import ctypes
import datetime
import json
import os
from pathlib import Path
import time

BASELINE = '6de86283297e4c49a9da8312cd3395ab83c437e3'
PROFILES = ('auto', 'pollen-d1', 'kissqy')
STATE = Path('/var/lib/cubie-duck/hat-status.json')
CONFIG = [
    (43, 0x98), (44, 0x98),  # mute before changing the clock/routing
    (3, 0x11), (102, 0x22), (101, 0), (4, 128), (5, 0), (6, 0), (11, 1),
    (2, 0), (7, 0x0a), (8, 0), (9, 0), (10, 0), (17, 255), (18, 240),
    (19, 120), (22, 124), (15, 128), (16, 40), (26, 0), (29, 0), (3, 0x91),
    (41, 0), (82, 0x80), (92, 0x80), (37, 0xc0),
    (86, 0x09), (93, 0x09), (43, 24), (44, 24),
]
# TI SLAS510G page 0 plus captured cold-start/managed clock values. Do not
# use register 107 reserved ones as an ID: existing hardware reads them zero.
# These reject floating/zero-filled buses but do not uniquely identify a chip.
CHECKS = {0: (0xff, 0), 4: (3, 0), 6: (3, 0), 7: (1, 0),
          8: (0x0b, 0), 11: (0x0f, 1), 110: (0xff, 0), 127: (0xff, 0)}


class I2C:
    def __init__(self, device='/dev/i2c-7'):
        import fcntl
        self.ioctl = fcntl.ioctl
        self.fd = os.open(device, os.O_RDWR)

    def close(self):
        os.close(self.fd)

    def transfer(self, address, data, receive=False):
        class Msg(ctypes.Structure):
            _fields_ = [('addr', ctypes.c_ushort), ('flags', ctypes.c_ushort),
                        ('len', ctypes.c_ushort), ('buf', ctypes.c_void_p)]
        class Data(ctypes.Structure):
            _fields_ = [('msgs', ctypes.POINTER(Msg)), ('nmsgs', ctypes.c_uint)]
        outgoing = ctypes.create_string_buffer(data)
        incoming = ctypes.create_string_buffer(1)
        count = 2 if receive else 1
        messages = (Msg * count)()
        messages[0] = Msg(address, 0, len(data), ctypes.addressof(outgoing))
        if receive:
            messages[1] = Msg(address, 1, 1, ctypes.addressof(incoming))
        self.ioctl(self.fd, 0x0707, Data(messages, count))
        return incoming.raw[0] if receive else None

    def read(self, address, register):
        # Register-pointer write + repeated-start read, no register data write.
        return self.transfer(address, bytes([register]), True)

    def write(self, address, register, value):
        self.transfer(address, bytes([register, value]))


def discover(bus, profile='auto'):
    if profile not in PROFILES:
        raise ValueError('unsupported HAT profile: ' + profile)
    registers = {r: bus.read(0x18, r) for r in CHECKS}
    if any(registers[r] & mask != value for r, (mask, value) in CHECKS.items()):
        raise ValueError('0x18 does not match the page-0 AIC3104 register constraints; no configuration written')
    clocks = {r: bus.read(0x18, r) for r in (3, 4, 102)}
    if not (clocks[3] in (0x10, 0x11, 0x91) and clocks[4] in (4, 128)
            and clocks[102] in (2, 0x22)):
        raise ValueError('unknown codec clock state; no configuration written')
    registers.update(clocks)
    who = None
    if profile != 'kissqy':
        # The explicitly selected kissqy RevA has no D1 IMU on TWI7.
        try:
            who = bus.read(0x6a, 0x0f)  # D1 R30 straps SA0 low.
        except OSError as error:
            import errno
            if error.errno not in (errno.ENXIO, getattr(errno, 'EREMOTEIO', 121)):
                raise  # transport/permission errors must not look like absent IMU
    if profile == 'auto' and who != 0x70:
        raise ValueError('D1-compatible signature not found; inspect hardware and explicitly select pollen-d1 or kissqy if verified')
    return {
        'requested_profile': profile,
        'selected_profile': 'pollen-d1' if profile == 'auto' else profile,
        'identification': 'component-signature' if profile == 'auto' else 'explicit-configuration',
        'board_identity_verified': False, 'baseline_commit': BASELINE,
        'codec_bus': '/dev/i2c-7', 'codec_address': '0x18',
        'codec_constraints': registers, 'imu_who_am_i': who,
        'audio': {'input': 'MIC2R', 'channel': 1, 'pga_db': 20,
                  'output': 'LOP/PAM8406D', 'dac_db': -12,
                  'clock': 'BCLK 64fs PLL', 'sample_rate': 48000},
        'initialized': False, 'speaker_verified': False, 'microphone_verified': False,
    }


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def initialize(bus, evidence, backup_dir):
    # Save the current snapshot on EVERY attempt, not just the first board ever
    # attached to this image. Never overwrite a previous recovery snapshot.
    snapshot = {r: bus.read(0x18, r) for r in range(110)}
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup = backup_dir / ('codec-' + stamp + '.json')
    with backup.open('x', encoding='utf-8') as stream:
        json.dump({'evidence': evidence, 'registers': snapshot}, stream, indent=2)
    evidence['backup'] = str(backup)
    try:
        for reg, value in CONFIG:
            bus.write(0x18, reg, value)
        actual = {r: bus.read(0x18, r) for r in dict(CONFIG)}
        for reg, value in dict(CONFIG).items():
            mask = 15 if reg == 11 else 0xfd if reg in (86, 93) else 255
            if actual[reg] & mask != value:
                raise RuntimeError('codec readback failed at register %d' % reg)
    except Exception:
        # A partially configured clock/route must not leave the DAC unmuted.
        for reg in (43, 44):
            try:
                bus.write(0x18, reg, 0x98)
            except OSError:
                pass
        raise
    evidence['initialized'] = True
    evidence['registers'] = actual
    return evidence


def verify_host(root=Path('/')):
    compatible = (root / 'sys/firmware/devicetree/base/compatible').read_bytes().split(b'\0')
    if b'radxa,cubie-a7z' not in compatible:
        raise ValueError('expected Cubie A7Z; no HAT configuration performed')
    # Never race a kernel codec driver (I2C_RDWR bypasses I2C_SLAVE ownership).
    if (root / 'sys/bus/i2c/devices/7-0018/driver').exists():
        raise ValueError('codec is owned by a kernel driver; refusing raw register access')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PROFILES, default=os.environ.get('A7Z_HAT_PROFILE', 'auto'))
    parser.add_argument('--probe', action='store_true', help='read component signatures only; do not initialize')
    args = parser.parse_args()
    verify_host()
    import fcntl
    lock_path = Path('/run/lock/a7z-hat-audio.lock')
    with lock_path.open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        evidence = {'initialized': False, 'speaker_verified': False, 'microphone_verified': False}
        if not args.probe:
            atomic_json(STATE, evidence)  # invalidate stale success before discovery
        bus = None
        try:
            for _ in range(50):
                if Path('/dev/i2c-7').exists():
                    break
                time.sleep(0.1)
            bus = I2C()
            evidence = discover(bus, args.profile)
            if not args.probe:
                initialize(bus, evidence, Path('/var/lib/a7z-hat-mic'))
                atomic_json(STATE, evidence)
            print(json.dumps(evidence))
        except Exception as error:
            evidence['initialized'] = False
            evidence['error'] = str(error)
            if not args.probe:
                atomic_json(STATE, evidence)
            raise
        finally:
            if bus is not None:
                bus.close()


if __name__ == '__main__':
    main()
