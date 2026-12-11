"""Exercise opt-in, recovery and image installation without changing host services."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from controller import Controller, FILES, UNIT
import wiimote_gamepad


class System:
    def __init__(self):
        self.calls = []
        self.states = {}
        self.fail = None
        self.properties = ''

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        if args == self.fail:
            raise subprocess.CalledProcessError(1, args)
        if args[:2] == ['udevadm', 'info']:
            return subprocess.CompletedProcess(args, 0, stdout=self.properties)
        return subprocess.CompletedProcess(args, 0, stdout=self.states.get(args[-1], 'inactive'))


class ControllerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.system = System()
        self.control = Controller(self.root, self.system)

    def test_default_does_not_open_any_input_or_create_runtime_files(self):
        self.assertEqual(self.control.mode(), 'original')
        with patch.object(wiimote_gamepad, 'ENABLED', self.control.flag), \
             patch.object(wiimote_gamepad, 'candidates') as candidates, \
             patch.object(wiimote_gamepad.os, 'open') as open_device, \
             patch.object(Path, 'mkdir') as mkdir:
            wiimote_gamepad.main()
        candidates.assert_not_called()
        open_device.assert_not_called()
        mkdir.assert_not_called()
        self.assertFalse(self.system.calls)

    def test_explicit_wii_selection_persists_then_original_removes_opt_in(self):
        self.control.select('wii')
        self.assertEqual(Controller(self.root).mode(), 'wii')
        self.assertIn(['systemctl', 'enable', '--now', UNIT], self.system.calls)
        self.control.select('original')
        self.assertEqual(Controller(self.root).mode(), 'original')
        self.assertIn(['systemctl', 'disable', '--now', UNIT], self.system.calls)
        self.assertFalse(self.control.flag.exists())
        # Neither path starts or reconfigures the native robot/controller daemons.
        for args in self.system.calls:
            if args[0] == 'systemctl' and args[1] != 'is-active':
                self.assertEqual(args[-1], UNIT)

    def test_failed_activation_returns_to_original(self):
        for failure in (['systemctl', 'enable', '--now', UNIT],
                        ['systemctl', 'is-active', '--quiet', UNIT]):
            with self.subTest(failure=failure):
                self.system.fail = failure
                with self.assertRaises(subprocess.CalledProcessError):
                    self.control.select('wii')
                self.assertEqual(self.control.mode(), 'original')
                self.assertIn(['systemctl', 'disable', '--now', UNIT], self.system.calls)

    def test_running_daemons_block_changes_before_any_mutation(self):
        for unit in ('robotd.service', 'padd.service'):
            for state in ('active', 'activating', 'deactivating', ''):
                for mode in ('wii', 'original'):
                    with self.subTest(unit=unit, state=state, mode=mode):
                        self.system.calls.clear()
                        self.system.states = {unit: state}
                        with self.assertRaises(RuntimeError):
                            self.control.select(mode)
                        self.assertFalse(self.control.flag.exists())
                        self.assertTrue(all(call[:2] == ['systemctl', 'is-active']
                                            for call in self.system.calls))

    def test_install_and_upgrade_leave_original_selected_and_preserve_stock_files(self):
        stock = self.root / 'etc/systemd/system/padd.service'
        stock.parent.mkdir(parents=True)
        stock.write_text('stock service unchanged\n')
        wants = stock.parent / 'multi-user.target.wants' / UNIT
        wants.parent.mkdir()
        wants.symlink_to('../' + UNIT)
        modules = self.root / 'etc/modules-load.d/microduck-wiimote.conf'
        modules.parent.mkdir()
        modules.write_text('hid-wiimote\n')
        self.control.flag.parent.mkdir(parents=True)
        self.control.flag.touch()
        for _ in range(2):
            self.control.install(Path(__file__).parent, offline=True)
            self.assertEqual(self.control.mode(), 'original')
            self.assertFalse(wants.is_symlink())
            self.assertFalse(modules.exists())
            self.assertEqual(stock.read_text(), 'stock service unchanged\n')
            for destination in FILES.values():
                self.assertTrue((self.root / destination).is_file())
            self.assertEqual((self.root / 'usr/local/bin/microduck-controller').stat().st_mode & 0o777, 0o755)
        self.assertFalse(self.system.calls, 'offline installation must not call host services')

    def test_live_install_does_not_enable_wii(self):
        self.control.install(Path(__file__).parent)
        self.assertEqual(self.control.mode(), 'original')
        self.assertIn(['systemctl', 'daemon-reload'], self.system.calls)
        self.assertIn(['systemctl', 'disable', '--now', UNIT], self.system.calls)
        self.assertFalse(any('enable' in args for args in self.system.calls))

    def test_refresh_only_triggers_wii_source(self):
        for index, name in enumerate(('Nintendo Wii Remote', 'Original Gamepad', 'Keyboard')):
            path = self.root / f'sys/class/input/event{index}/device/name'
            path.parent.mkdir(parents=True)
            path.write_text(name)
        self.control.refresh_input()
        triggers = [args for args in self.system.calls if args[:2] == ['udevadm', 'trigger']]
        self.assertEqual(triggers, [['udevadm', 'trigger', '--action=change',
                                    str(self.root / 'sys/class/input/event0')]])

    def test_wii_selection_rejects_another_connected_gamepad(self):
        name = self.root / 'sys/class/input/event0/device/name'
        name.parent.mkdir(parents=True)
        name.write_text('Original Gamepad')
        self.system.properties = 'ID_INPUT=1\nID_INPUT_JOYSTICK=1\n'
        with self.assertRaisesRegex(RuntimeError, 'Disconnect other gamepads'):
            self.control.select('wii')
        self.assertEqual(self.control.mode(), 'original')
        self.assertNotIn(['systemctl', 'enable', '--now', UNIT], self.system.calls)

    def test_wii_selection_rejects_multiple_remotes(self):
        for index in range(2):
            name = self.root / f'sys/class/input/event{index}/device/name'
            name.parent.mkdir(parents=True)
            name.write_text('Nintendo Wii Remote')
        with self.assertRaisesRegex(RuntimeError, 'only one Wii Remote'):
            self.control.select('wii')
        self.assertEqual(self.control.mode(), 'original')


if __name__ == '__main__':
    unittest.main()
