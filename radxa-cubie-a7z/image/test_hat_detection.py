"""Discovery and failed initialization contracts; no physical bus is opened."""
import errno
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / 'audio/a7z-hat-mic-init.py'
spec = importlib.util.spec_from_file_location('hat_init', SOURCE)
hat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hat)


class Bus:
    def __init__(self, who=0x70):
        self.regs = dict.fromkeys(range(128), 0)
        # Recorded 2026-11-30 kissqy cold registers: 107 reads 0, not the
        # reserved-ones value printed in the datasheet. Do not reject it.
        self.regs.update({3: 0x10, 4: 4, 11: 1, 15: 128, 16: 128,
                          43: 128, 44: 128, 102: 2, 107: 0})
        self.who = who
        self.writes = []
        self.fail = None
        self.bad_readback = False

    def read(self, address, register):
        if address == 0x6a:
            if isinstance(self.who, Exception):
                raise self.who
            return self.who
        if address != 0x18:
            raise AssertionError('unexpected probe address')
        if self.bad_readback and self.writes and register == 16:
            return 0
        value = self.regs[register]
        return value | (2 if register in (86, 93) and self.writes else 0)

    def write(self, address, register, value):
        if address != 0x18:
            raise AssertionError('must not configure IMU or other devices')
        self.writes.append((register, value))
        if register == self.fail:
            raise OSError(errno.EIO, 'injected bus fault')
        self.regs[register] = value


class Discovery(unittest.TestCase):
    def test_d1_signature_selects_profile_without_writes_or_identity_claim(self):
        bus = Bus()
        result = hat.discover(bus)
        self.assertEqual(result['selected_profile'], 'pollen-d1')
        self.assertEqual(result['audio']['channel'], 1)
        self.assertFalse(result['board_identity_verified'])
        self.assertFalse(result['initialized'])
        self.assertEqual(bus.writes, [])

    def test_wrong_or_missing_imu_is_not_auto_detected(self):
        for who in (0, 0xff, 0x6c, OSError(errno.ENXIO, 'absent')):
            bus = Bus(who)
            with self.subTest(who=who), self.assertRaisesRegex(ValueError, 'signature'):
                hat.discover(bus)
            self.assertEqual(bus.writes, [])

    def test_verified_legacy_board_can_be_selected_explicitly(self):
        bus = Bus(AssertionError('kissqy has no D1 IMU to probe'))
        result = hat.discover(bus, 'kissqy')
        self.assertEqual(result['identification'], 'explicit-configuration')
        self.assertIsNone(result['imu_who_am_i'])
        self.assertEqual(bus.writes, [])

    def test_bus_errors_are_not_treated_as_absence_even_with_override(self):
        for profile in ('auto', 'pollen-d1'):
            for error in (errno.EIO, errno.EACCES, errno.ETIMEDOUT, errno.EINVAL):
                with self.subTest(profile=profile, error=error), self.assertRaises(OSError):
                    hat.discover(Bus(OSError(error, 'fault')), profile)
        with patch.object(Bus, 'read', side_effect=OSError(errno.EIO, 'codec bus fault')):
            with self.assertRaises(OSError):
                hat.discover(Bus(), 'kissqy')

    def test_unknown_codec_rejected_even_with_explicit_profile(self):
        for register, value in ((0, 1), (4, 0), (102, 0), (110, 255), (8, 0xff)):
            bus = Bus()
            bus.regs[register] = value
            with self.subTest(register=register), self.assertRaises(ValueError):
                hat.discover(bus, 'pollen-d1')
            self.assertEqual(bus.writes, [])

    def test_unknown_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            hat.discover(Bus(), 'guess')

    def test_register_107_is_not_a_chip_identity(self):
        for value in (0, 0x30):
            bus = Bus()
            bus.regs[107] = value
            self.assertEqual(hat.discover(bus)['selected_profile'], 'pollen-d1')

    def test_non_a7z_host_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            node = root / 'sys/firmware/devicetree/base/compatible'
            node.parent.mkdir(parents=True)
            node.write_bytes(b'raspberrypi,5-model-b\0')
            with self.assertRaisesRegex(ValueError, 'Cubie A7Z'):
                hat.verify_host(root)

    def test_kernel_codec_owner_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            node = root / 'sys/firmware/devicetree/base/compatible'
            node.parent.mkdir(parents=True)
            node.write_bytes(b'radxa,cubie-a7z\0')
            (root / 'sys/bus/i2c/devices/7-0018/driver').mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, 'kernel driver'):
                hat.verify_host(root)


class Initialization(unittest.TestCase):
    def test_backup_readback_and_repeat_do_not_claim_physical_audio(self):
        bus = Bus()
        with tempfile.TemporaryDirectory() as temp:
            for _ in range(2):
                result = hat.initialize(bus, hat.discover(bus), Path(temp))
                self.assertTrue(result['initialized'])
                self.assertFalse(result['speaker_verified'])
                self.assertFalse(result['microphone_verified'])
                self.assertTrue(Path(result['backup']).is_file())
            backups = sorted(Path(temp).glob('codec-*.json'))
            self.assertEqual(len(backups), 2)
            self.assertEqual(json.loads(backups[0].read_text())['registers']['3'], 0x10)
        self.assertEqual(bus.regs[16], 40)
        self.assertEqual(bus.regs[43], 24)

    def test_failed_backup_prevents_all_configuration_writes(self):
        bus = Bus()
        with patch.object(Path, 'mkdir', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                hat.initialize(bus, hat.discover(bus), Path('/unused'))
        self.assertEqual(bus.writes, [])

    def test_partial_write_failure_mutes_and_preserves_snapshot(self):
        bus = Bus()
        bus.fail = 16
        with tempfile.TemporaryDirectory() as temp:
            evidence = hat.discover(bus)
            with self.assertRaises(OSError):
                hat.initialize(bus, evidence, Path(temp))
            self.assertFalse(evidence['initialized'])
            self.assertEqual(bus.writes[-2:], [(43, 0x98), (44, 0x98)])
            self.assertTrue(Path(evidence['backup']).exists())

    def test_readback_mismatch_is_failure_and_mutes(self):
        bus = Bus()
        bus.bad_readback = True
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(RuntimeError, 'register 16'):
                hat.initialize(bus, hat.discover(bus), Path(temp))
        self.assertEqual(bus.writes[-2:], [(43, 0x98), (44, 0x98)])


if __name__ == '__main__':
    unittest.main()
