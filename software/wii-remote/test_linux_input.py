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
        return dict(line.split('=', 1) for line in output.splitlines() if '=' in line)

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

        send(8, 0)  # Up alone
        self.assertEqual(axis(1), -8192)
        send(8, 4)  # B + Up
        self.assertEqual(axis(1), -8192)
        send(2, 0)  # Right alone
        self.assertEqual(axis(1), 0)
        self.assertEqual(axis(3), 8192)
        send(0, 0)
        self.assertEqual(axis(3), 0)
        send(16, 0)  # Plus alone
        self.assertFalse(button(315))
        send(0, 4)
        send(16, 4)  # B + Plus
        self.assertTrue(button(315))
        send(0, 128)  # Home
        self.assertTrue(button(314))
        self.assertFalse(button(315))
        time.sleep(.2)
        self.assertFalse(button(314))
        remote.close()
        self.assertEqual(child.wait(timeout=4), 0)
        self.assertFalse(pad.exists())
