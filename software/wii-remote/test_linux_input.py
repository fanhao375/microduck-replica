"""Exercise the Linux Wii driver with a simulated Bluetooth remote in a test VM."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
import unittest

if sys.platform == "linux":
    import fcntl

import wiimote_gamepad as wii


@unittest.skipUnless(sys.platform == "linux" and os.environ.get('MICRODUCK_WII_UHID_TEST') == '1',
                     'Requires an isolated Linux VM with hid-wiimote and uhid')
class LinuxInputTest(unittest.TestCase):
    def node(self, name):
        for _ in range(500):
            for path in Path('/sys/class/input').glob('event*'):
                if (path / 'device/name').read_text().strip() == name:
                    return path
            time.sleep(.025)
        self.fail(f'No input node for {name}')

    def properties(self, path):
        output = subprocess.check_output(['udevadm', 'test', '--action=add', path],
                                         stderr=subprocess.PIPE, text=True)
        return dict(line.strip().split('=', 1) for line in output.splitlines() if '=' in line)

    def test_pairing_identity_input_and_disconnect(self):
        mac = '01:23:45:67:89:AB'
        remote = open('/dev/uhid', 'r+b', buffering=0)
        self.addCleanup(remote.close)
        # hid-wiimote reads raw 0x30 button reports from this Bluetooth HID device.
        descriptor = bytes.fromhex('05 01 09 05 a1 01 85 30 75 08 95 02 81 03 c0')
        header = struct.pack('=I128s64s64sHHIIII', wii.UHID_CREATE2, b'Nintendo RVL-CNT-01',
                             b'', mac.encode(), len(descriptor), 5, 0x057e, 0x0306, 1, 0)
        remote.write(header + descriptor)
        source = self.node('Nintendo Wii Remote')
        props = self.properties(source)
        self.assertEqual(props['SYSTEMD_WANTS'], f'microduck-wiimote@{source.name}.service')
        self.assertNotEqual(props.get('ID_INPUT_JOYSTICK'), '1')

        # Stand in for systemd in the isolated VM.
        child = subprocess.Popen([sys.executable, '-I', wii.__file__, '/dev/input/' + source.name])
        self.addCleanup(child.wait, timeout=3)
        self.addCleanup(child.terminate)
        pad = self.node(wii.NAME)
        self.assertEqual((pad / 'device/uniq').read_text().strip(), mac)
        props = self.properties(pad)
        self.assertEqual(props['ID_INPUT_JOYSTICK'], '1')
        self.assertNotIn('SYSTEMD_WANTS', props)
        output = open('/dev/input/' + pad.name, 'rb', buffering=0)
        self.addCleanup(output.close)

        def send(first, second):
            remote.write(struct.pack('=IHBBB', wii.UHID_INPUT2, 3, 0x30, first, second))
            time.sleep(.06)

        def axis(code):
            data = bytearray(24)
            fcntl.ioctl(output, wii.evdev_ioctl(2, 0x40 + code, 24), data)
            return struct.unpack('=6i', data)[0]

        def button(code):
            bits = bytearray(96)
            fcntl.ioctl(output, wii.evdev_ioctl(2, 0x18, len(bits)), bits)
            return bool(bits[code // 8] & (1 << (code % 8)))

        def check(first, second, *, pressed=(), axes=None):
            send(first, second)
            self.assertEqual({code for code in range(304, 319) if button(code)}, set(pressed))
            self.assertEqual({code: axis(code) for code in (0, 1, 2, 3, 4, 5, 16, 17)
                              if axis(code)}, axes or {})

        for mask, code, sign in ((8, 1, -1), (4, 1, 1), (1, 3, -1), (2, 3, 1)):
            check(mask, 0, axes={code: sign * 3277})
            check(0, 0)
        check(8, 0, axes={1: -3277})
        check(24, 0, axes={1: -6553})  # Up + Plus
        check(8, 0, axes={1: -6553})
        check(24, 0, axes={1: -9830})
        check(8, 0, axes={1: -9830})
        check(8, 16, axes={1: -6553})  # Up + Minus
        check(0, 16)  # releasing Up first must not open the beak
        check(0, 0)
        check(8, 0, axes={1: -3277})
        check(0, 0)
        check(0, 4)
        check(10, 4, axes={0: 3277, 4: -8192})  # B + Right + Up
        check(0, 0)
        for mask, plain, shifted in ((8, 304, 308), (2, 310, 307), (1, 311, 305)):
            check(0, mask, pressed=[plain])
            check(0, 4)
            check(0, mask | 4, pressed=[shifted])
            check(0, mask)  # releasing B cannot replay the plain binding
            check(0, 0)
        check(0, 16, axes={2: 255})  # Minus
        check(16, 0, axes={5: 255})  # Plus
        check(0, 0)
        check(0, 4)
        check(0, 20)
        check(0, 4, axes={17: 1})  # B + Minus, release Minus
        time.sleep(.2)
        self.assertEqual(axis(17), 0)  # timer must release even with no new input
        check(0, 0)
        check(0, 20)
        time.sleep(wii.CHORD_WINDOW)
        self.assertEqual(axis(17), 1)  # held B + Minus, no release event
        time.sleep(.2)
        self.assertEqual(axis(17), 0)
        check(0, 0)
        check(0, 20)
        check(4, 20)  # old three-button sit is disabled
        check(0, 0)
        for mask, code, sign in ((8, 17, -1), (1, 16, -1), (2, 16, 1)):
            check(0, 20)
            check(mask, 20, axes={code: sign})
            check(0, 0)
        check(0, 20)
        check(0, 22, pressed=[317])  # L3
        check(0, 0)
        check(0, 20)
        check(0, 21, pressed=[314])  # held Select
        check(0, 0)
        check(0, 4)
        check(16, 4, pressed=[315])  # B + Plus
        check(16, 132, pressed=[314])  # Home overrides Start
        time.sleep(.2)
        self.assertFalse(button(314))
        remote.close()
        self.assertEqual(child.wait(timeout=4), 0)
        self.assertFalse(pad.exists())
