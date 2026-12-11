"""Run explicitly in the isolated Linux build container; creates synthetic input devices."""
import fcntl
import os
from pathlib import Path
import select
import shutil
import stat
import struct
import subprocess
import sys
import time
import tempfile
import unittest
from unittest.mock import patch

from wiimote_gamepad import EVENT, WIIMOTE_KEYS, ioctl_code, B, UP, MINUS, NAME, VirtualPad


@unittest.skipUnless(os.environ.get('MICRODUCK_WII_UINPUT_TEST') == '1' and
                     sys.platform == 'linux' and os.access('/dev/uinput', os.W_OK),
                     'Set MICRODUCK_WII_UINPUT_TEST=1 in an isolated Linux test environment')
class LinuxInputTest(unittest.TestCase):
    def node(self, name):
        for _ in range(100):
            for entry in Path('/sys/class/input').glob('event*'):
                try:
                    if (entry / 'device/name').read_text().strip() != name:
                        continue
                    path = Path('/dev/input') / entry.name
                    if not path.exists():
                        major, minor = map(int, (entry / 'dev').read_text().split(':'))
                        os.mknod(path, stat.S_IFCHR | 0o600, os.makedev(major, minor))
                        self.nodes.append(path)
                    return path
                except FileNotFoundError:
                    continue
            time.sleep(.02)
        self.fail('Input device did not appear: ' + name)

    def setUp(self):
        self.nodes = []
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enabled = Path(temporary.name) / 'enabled'
        self.enabled.touch()
        self.source = os.open('/dev/uinput', os.O_WRONLY)
        self.addCleanup(os.close, self.source)
        fcntl.ioctl(self.source, ioctl_code(1, 100, 4), 1)
        for key in WIIMOTE_KEYS:
            fcntl.ioctl(self.source, ioctl_code(1, 101, 4), key)
        header = struct.pack('@80sHHHHI', b'Nintendo Wii Remote', 5, 0x057e, 0x0306, 1, 0)
        os.write(self.source, header + bytes(64 * 4 * 4))
        fcntl.ioctl(self.source, ioctl_code(0, 1))
        self.source_path = self.node('Nintendo Wii Remote')
        self.child = subprocess.Popen([sys.executable, '-c',
            'from wiimote_gamepad import run_remote; from pathlib import Path; import sys; '
            'run_remote(sys.argv[1], enabled=Path(sys.argv[2]).is_file)',
            str(self.source_path), str(self.enabled)],
            cwd=Path(__file__).parent)
        self.addCleanup(self.cleanup)
        self.output = os.open(self.node(NAME), os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, self.output)
        time.sleep(.1)

    def cleanup(self):
        if self.child.poll() is None:
            self.child.terminate()
        self.child.wait(timeout=3)
        for path in self.nodes:
            path.unlink(missing_ok=True)

    def emit(self, *keys):
        os.write(self.source, b''.join(EVENT.pack(0, 0, 1, code, value) for code, value in keys)
                 + EVENT.pack(0, 0, 0, 0, 0))
        time.sleep(.06)

    def axis(self, code):
        data = bytearray(24)
        fcntl.ioctl(self.output, ioctl_code(2, 0x40 + code, 24, 'E'), data)
        return struct.unpack('@6i', data)[0]

    def button(self, code):
        data = bytearray(96)
        fcntl.ioctl(self.output, ioctl_code(2, 0x18, 96, 'E'), data)
        return bool(data[code // 8] & (1 << (code % 8)))

    def test_input_to_gamepad_and_disconnect(self):
        identity = bytearray(8)
        fcntl.ioctl(self.output, ioctl_code(2, 0x02, 8, 'E'), identity)
        self.assertEqual(struct.unpack('@4H', identity), (3, 0x045e, 0x028e, 0x0114))
        self.emit((UP, 1))
        self.assertEqual(self.axis(1), 0)
        self.emit((B, 1))
        self.assertEqual(self.axis(1), -8192)
        self.emit((B, 0))
        self.assertEqual(self.axis(1), 0)
        self.emit((B, 1), (MINUS, 1))
        self.assertTrue(self.button(314))
        self.assertEqual(self.axis(1), 0)
        time.sleep(.2)
        self.assertFalse(self.button(314))
        self.emit((MINUS, 0))
        self.assertEqual(self.axis(1), 0)
        self.emit((B, 0), (UP, 0))
        self.emit((B, 1), (UP, 1))
        self.assertEqual(self.axis(1), -8192)
        fcntl.ioctl(self.source, ioctl_code(0, 2))
        self.assertEqual(self.child.wait(timeout=3), 0)
        poll = select.poll()
        poll.register(self.output, select.POLLHUP | select.POLLERR)
        self.assertTrue(poll.poll(1000), 'Virtual pad must disappear when source disconnects')

    def test_removing_opt_in_removes_virtual_pad(self):
        self.emit((B, 1), (UP, 1))
        self.assertEqual(self.axis(1), -8192)
        self.enabled.unlink()
        self.assertEqual(self.child.wait(timeout=3), 0)
        poll = select.poll()
        poll.register(self.output, select.POLLHUP | select.POLLERR)
        self.assertTrue(poll.poll(1000), 'Virtual pad must disappear when Wii mode is disabled')

    @unittest.skipUnless(shutil.which('udevadm'), 'udevadm required')
    def test_udev_restores_source_and_leaves_other_gamepads_unchanged(self):
        # This test is intentionally opt-in: it temporarily installs real udev rules.
        flag = Path('/etc/microduck-controller/wii-enabled')
        rule = Path('/run/udev/rules.d/99-microduck-wiimote.rules')
        if flag.exists() or rule.exists() or Path('/etc/udev/rules.d/99-microduck-wiimote.rules').exists():
            self.skipTest('requires a clean isolated test system, not an installed robot')
        flag.parent.mkdir(parents=True, exist_ok=True)
        rule.parent.mkdir(parents=True, exist_ok=True)
        self.addCleanup(flag.unlink, missing_ok=True)
        self.addCleanup(rule.unlink, missing_ok=True)
        shutil.copyfile(Path(__file__).with_name(rule.name), rule)
        with patch('wiimote_gamepad.NAME', 'Original Gamepad Test'):
            original = VirtualPad()
        self.addCleanup(original.close)
        original_path = self.node('Original Gamepad Test')

        def properties(path):
            result = subprocess.run(['udevadm', 'test', '--action=change',
                                     '/sys/class/input/' + path.name],
                                    capture_output=True, text=True, check=True)
            return dict(line.split('=', 1) for line in result.stdout.splitlines()
                        if line.startswith('ID_INPUT') and '=' in line)

        source_before = properties(self.source_path)
        original_before = properties(original_path)
        self.assertEqual(source_before.get('ID_INPUT_JOYSTICK'), '1')
        self.assertEqual(original_before.get('ID_INPUT_JOYSTICK'), '1')
        flag.touch()
        self.assertNotEqual(properties(self.source_path).get('ID_INPUT_JOYSTICK'), '1')
        self.assertEqual(properties(original_path), original_before)
        flag.unlink()
        self.assertEqual(properties(self.source_path), source_before)
        self.assertEqual(properties(original_path), original_before)


if __name__ == '__main__':
    unittest.main()
