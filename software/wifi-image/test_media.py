"""Sparse media and fake devices only. Run without sudo."""
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import tempfile
import unittest
from unittest.mock import patch
import uuid

import device
import firstboot
import install
import layout
import receiver


def seed(file, sectors):
    length = 4200 * layout.MIB
    parts = layout.seed_parts(length)
    count = layout.FIRST + sum(n for _, n in parts.values()) + layout.ALIGN
    prefix = bytearray(layout.FIRST * 512)
    prefix[450] = 0xee
    prefix[510:512] = b"\x55\xaa"
    prefix[32768:32772] = b"BOOT"
    ident = uuid.uuid4()
    front, backup = layout.gpt(prefix, count, parts, ident)
    prefix[:len(front)] = front
    file.truncate(sectors * 512)
    file.write(prefix)
    file.seek(count * 512 - len(backup))
    file.write(backup)
    file.flush()
    return dict(id=str(ident), length=length, seed_sectors=count, seed_hash=hashlib.sha256(prefix).hexdigest(),
                loader=hashlib.sha256(prefix[32768:]).hexdigest())


class MediaTests(unittest.TestCase):
    def test_real_sizes_and_idempotent_expansion(self):
        for sectors in (30_535_680, 61_194_240, 62_521_344, 124_735_488):
            with self.subTest(sectors=sectors), tempfile.TemporaryFile() as disk:
                media = seed(disk, sectors)
                self.assertTrue(firstboot.expand(disk, sectors, media))
                self.assertFalse(firstboot.expand(disk, sectors, media))
                device.verify_disk(disk, sectors, media)
                parts = layout.parts(sectors)
                self.assertEqual(parts["A"][0], layout.seed_parts(media["length"])["A"][0])
                self.assertEqual(parts["A"][1], parts["B"][1])
                self.assertGreaterEqual(parts["data"][1], layout.MIN_DATA)
                disk.seek(32768)
                self.assertEqual(disk.read(4), b"BOOT")
                disk.seek(-512, 2)
                disk.write(bytes(512))
                with self.assertRaisesRegex(ValueError, "secondary"):
                    firstboot.expand(disk, sectors, media)

    def test_reject_modified_seed_before_writing(self):
        for offset in (1024, 32768, -1):
            with tempfile.TemporaryFile() as disk:
                size = 30_535_680
                media = seed(disk, size)
                disk.seek(offset if offset >= 0 else media["seed_sectors"] * 512 + offset - 512)
                disk.write(b"BAD!")
                with self.assertRaises(ValueError):
                    firstboot.expand(disk, size, media)
                disk.seek(-512, 2)
                self.assertEqual(disk.read(512), bytes(512))

    def test_reject_short_media_and_oversized_seed(self):
        with self.assertRaises(ValueError):
            layout.parts(15_000_000)
        with tempfile.TemporaryFile() as disk:
            media = seed(disk, 30_535_680)
            media["length"] = 9 * 1024 * layout.MIB
            with self.assertRaisesRegex(ValueError, "small"):
                firstboot.expand(disk, 30_535_680, media)

    def test_boot_device(self):
        board = b"radxa,zero-3w\0rockchip,rk3566\0"
        for kind in ("MMC", "SD"):
            for name, slot in (("mmcblk1p2", "A"), ("mmcblk0p3", "B")):
                self.assertEqual(device.identity(board, kind, 512, name, "duck.slot=" + slot), slot)
        for args in [(b"other", "MMC", 512, "mmcblk0p2", "duck.slot=A"),
                     (board, "USB", 512, "mmcblk0p2", "duck.slot=A"),
                     (board, "SD", 4096, "mmcblk0p2", "duck.slot=A"),
                     (board, "SD", 512, "mmcblk0p4", "duck.slot=B"),
                     (board, "SD", 512, "mmcblk0p3", "duck.slot=A")]:
            with self.assertRaises(ValueError):
                device.identity(*args)

    def test_shared_directories_initialized_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data = root / "data"
            firstboot.prepare_data(root / "A", data, True)
            for name in firstboot.SHARED:
                (data / name / "example").write_bytes(b"persist")
            firstboot.prepare_data(root / "B", data, False)
            for name in firstboot.SHARED:
                self.assertEqual((data / name / "example").read_bytes(), b"persist")
            with self.assertRaisesRegex(ValueError, "missing"):
                firstboot.prepare_data(root / "B", root / "missing", False)

    def test_calibration_defaults_must_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "etc/robot/feetech-ft5"
            base.mkdir(parents=True)
            (root / "etc/passwd").write_text("radxa:x:1000:1000:::")
            for name in ("robotd.toml", "robotd.saved.toml", "hd1910-calibration.toml", "pad-settings.json"):
                (base / name).write_bytes(b"defaults")
            previous = install.compatibility(root)
            (base / "hd1910-calibration.toml").write_bytes(b"different schema")
            self.assertNotEqual(install.compatibility(root), previous)

    def test_studio_restart_guard(self):
        path = Path(__file__).resolve().parents[1] / "studio/deploy/microduck-maintenance"
        loader = SourceFileLoader("maintenance", str(path))
        helper = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(helper)
        with patch.dict(sys.modules, maintenance=helper), patch.object(helper, "rpc") as rpc:
            rpc.return_value = {"mode": "commissioning", "phase": "ready", "torque_state": "off"}
            self.assertTrue(receiver.idle())
            rpc.return_value["phase"] = "read_error"
            self.assertFalse(receiver.idle())
            rpc.return_value = {"mode": "motion", "phase": "control", "policy_enabled": False,
                                "native": {"torque_state_confirmed": False}}
            self.assertTrue(receiver.idle())
            rpc.return_value["policy_enabled"] = True
            self.assertFalse(receiver.idle())
            rpc.return_value = {"policy_enabled": False, "native": {"torque_enabled": False}}
            self.assertFalse(receiver.idle())
            rpc.side_effect = TimeoutError()
            self.assertFalse(receiver.idle())

    def test_restart_requires_pending_activation_and_idle(self):
        with tempfile.TemporaryDirectory() as tmp:
            boot = Path(tmp)
            entry = "label B\n  append root=UUID=new\n"
            (boot / "entry-B").write_text(entry)
            (boot / "pending.json").write_text(json.dumps(dict(slot="B", digest="a"*64, uuid="new")))
            menu = boot / "boot/extlinux/extlinux.conf"
            menu.parent.mkdir(parents=True)
            menu.write_text("default A\n")
            request = dict(op="restart", digest="a"*64)
            with patch.object(receiver, "devices", return_value=("A", "B", {"boot": boot})), \
                 patch.object(receiver, "mounted", return_value=nullcontext(boot)), \
                 patch.object(receiver, "idle", return_value=False) as idle, \
                 patch.object(receiver.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    receiver.command(request, None)
                menu.write_text("default B\n" + entry)
                with self.assertRaisesRegex(ValueError, "Not idle"):
                    receiver.command(request, None)
                run.assert_not_called()
                idle.return_value = True
                self.assertEqual(receiver.command(request, None), {"rebooting": True})
                run.assert_called_once()

    def test_padded_installer_and_first_boot(self):
        import full_reset
        sectors = 61_194_240
        with tempfile.TemporaryFile() as disk:
            media = seed(disk, sectors)
            disk.truncate(media["seed_sectors"] * 512)
            full_reset.validate_seed(disk, sectors)
            disk.truncate(sectors * 512)
            with self.assertRaises(ValueError):
                full_reset.validate_seed(disk, sectors)
            self.assertTrue(firstboot.expand(disk, sectors, media))
            device.verify_disk(disk, sectors, media)

    def test_reset_output_is_new_and_zero_padded(self):
        import full_reset
        with tempfile.TemporaryDirectory() as tmp, patch.object(full_reset, "validate_seed"):
            image = Path(tmp) / "seed"
            out = image.with_name("full")
            image.write_bytes(b"seed")
            digest = hashlib.sha256(b"seed").hexdigest()
            with self.assertRaises(ValueError):
                full_reset.export(image, out, "bad", 10)
            self.assertFalse(out.exists())
            full_reset.export(image, out, digest, 10)
            self.assertEqual(out.read_bytes(), b"seed" + bytes(5120 - 4))
            with self.assertRaises(ValueError):
                full_reset.export(image, out, digest, 10)

    @patch.object(firstboot.os, "sync")
    def test_clean_and_normal_profiles(self, sync):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            data, a, b, c = (base / name for name in ("data", "A", "B", "C"))
            media = {"id": str(uuid.uuid4())}
            firstboot.prepare_profile(a, data, media, True)
            state = Path("var/lib/microduck-studio")
            for rel in firstboot.SHARED:
                (data / rel / "example").write_bytes(b"previous")
            install.atomic(a / "var/lib/microduck/firstboot.done", b"1")
            install.atomic(b / "etc/duck-image/media.json", json.dumps(media).encode())
            install.configure_state(b, a, True, str(uuid.uuid4()))
            self.assertFalse((b / "var/lib/microduck/firstboot.done").exists())
            fresh = json.loads((b / "etc/duck-image/media.json").read_text())
            profile = firstboot.prepare_profile(b, data, fresh, False)
            for rel in firstboot.SHARED:
                self.assertFalse((profile / rel / "example").exists())
                self.assertEqual((data / rel / "example").read_bytes(), b"previous")
            install.atomic(profile / state / "password.json", b"new password record")
            install.atomic(profile / state / "sessions.json", b"before")
            install.atomic(b / "var/lib/microduck/firstboot.done", b"1")
            install.configure_state(c, b, False, str(uuid.uuid4()))
            self.assertTrue((c / "var/lib/microduck/firstboot.done").exists())
            self.assertEqual(firstboot.prepare_profile(c, data, fresh, False), profile)
            self.assertEqual((profile / state / "password.json").read_bytes(), b"new password record")
            self.assertFalse((profile / state / "sessions.json").exists())
            install.atomic(profile / state / "sessions.json", b"remembered")
            firstboot.prepare_profile(c, data, fresh, False)
            self.assertTrue((profile / state / "sessions.json").exists())
            self.assertEqual(firstboot.prepare_profile(a, data, media, False), data)

    def test_no_profile_escape_or_unrequested_initialization(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data = root / "data"
            for value in ("../escape", str(uuid.uuid4())):
                with self.assertRaises(ValueError):
                    firstboot.prepare_profile(root, data, {"profile": value}, False)
            self.assertFalse((root / "escape").exists())
            install.atomic(root / "var/lib/microduck-studio/password.json", b"unexpected")
            with self.assertRaises(ValueError):
                install.configure_state(root, root, True, str(uuid.uuid4()))

    def test_clean_activation_requires_explicit_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            boot = Path(tmp)
            menu = boot / "boot/extlinux/extlinux.conf"
            menu.parent.mkdir(parents=True)
            menu.write_text("default A\n")
            (boot / "entry-A").write_text("label A\n")
            (boot / "entry-B").write_text("label B\n  append root=UUID=new\n")
            digest = "c" * 64
            (boot / "pending.json").write_text(json.dumps(dict(slot="B", digest=digest, uuid="new", clean=True)))
            with patch.object(receiver, "devices", return_value=("A", "B", {"boot": boot})), \
                 patch.object(receiver, "mounted", return_value=nullcontext(boot)):
                with self.assertRaises(ValueError):
                    receiver.command(dict(op="activate", digest=digest), None)
                self.assertEqual(menu.read_text(), "default A\n")
                self.assertEqual(receiver.command(dict(op="activate-clean", digest=digest), None)["default"], "B")
