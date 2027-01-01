"""Offline fixtures for the 1104 image build and delivery checks."""
from contextlib import contextmanager
import hashlib
import json
import os
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if os.name != "posix":
    raise unittest.SkipTest("offline image checks require POSIX directory descriptors")

import build
import journald_config


BROKEN = b"\xff" * 1431
SETTINGS = b"[Journal]\n"


class BuildJournaldTest(unittest.TestCase):
    def exercise_build(self, original, *, corrupt_readback=False, corrupt_sdio=False, corrupt_health=False):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp)
            base, work, out = top / "base.xz", top / "work", top / "out"
            base.write_bytes(b"fixture image")
            version = "2026.12.9"
            package = top / (version + ".software-update.tar")
            package.write_bytes(b"offline fixture package")
            config = work / "root/etc/systemd/journald.conf"
            overlay = config.parent / "journald.conf.d/10-robot.conf"
            stock_overlay = b"[Journal]\nStorage=persistent\n"
            modules = Path("usr/lib/modules/6.1.115-vendor-rk35xx/updates/dkms")
            firmware = Path("usr/lib/firmware/aic8800_fw/SDIO/aic8800D80/fmacfw_8800d80_u02.bin")
            files = [modules / f"aic8800_{m}_sdio.ko" for m in ("bsp", "btlpm", "fdrv")] + [firmware]
            health = work / "root/health.py"
            fixed = hashlib.sha256(b"approved").hexdigest()

            def online_health(root, prepare, *, upgrade=False):
                if upgrade:
                    self.assertFalse(health.exists())
                    health.write_bytes(b"approved")
                return build.sha(health)

            @contextmanager
            def mounted(_raw, root, *, readonly):
                if readonly and corrupt_readback:
                    config.write_bytes(BROKEN)
                if readonly and corrupt_sdio:
                    (root / firmware).write_bytes(b"changed")
                if readonly and corrupt_health:
                    health.write_bytes(b"stale")
                self.assertEqual(root, work / "root")
                yield

            def install(root, *_args):
                overlay.parent.mkdir(parents=True)
                overlay.write_bytes(stock_overlay)
                config.write_bytes(original)
                config.chmod(0o640)
                (root / "usr/share/doc/microduck").mkdir(parents=True)
                return {"source_revision": "fixture"}

            def run(command, *args, **kwargs):
                if command == "xz":
                    with Path(args[-1]).open("rb") as stream:
                        shutil.copyfileobj(stream, kwargs["stdout"])
                elif command == "bash":
                    hook = Path(__file__).resolve().parents[1] / "radxa-zero3w/sdio.sh"
                    self.assertEqual(args, (hook, work / "root", "--require-zero3w"))
                    for path in files:
                        target = work / "root" / path
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(path.name.encode())
                else:
                    self.assertEqual(command, "unshare")

            with patch.object(build.factory_control.Preload, "provision", return_value={}), \
                 patch.object(build.factory_policies, "install", return_value={}), \
                 patch.object(build.factory_policies, "verify", return_value={}), \
                 patch.object(build, "online_health", online_health), \
                 patch.multiple(build, BASE=hashlib.sha256(base.read_bytes()).hexdigest(),
                                mounted=mounted, install=install, run=run, grow=lambda _: None,
                                verify_tree=lambda _: {"source_revision": "fixture"}, verify=lambda *_: 0), \
                 patch.object(build.os, "geteuid", return_value=0):
                if corrupt_readback or corrupt_sdio or corrupt_health:
                    expected = "journald.conf" if corrupt_readback else "Radxa SDIO readback mismatch"
                    if corrupt_health:
                        expected = "health.py"
                    with self.assertRaisesRegex(ValueError, expected):
                        build.build(base, package, top / "prepare.pyz", version, out, work)
                    self.assertEqual(list(out.iterdir()), [])
                    return
                build.build(base, package, top / "prepare.pyz", version, out, work)
            self.assertTrue((out / build.IMAGE).is_file())
            record = json.loads((out / "1104-build.json").read_text())
            self.assertEqual(record["updater_health_sha256"], fixed)
            self.assertEqual(record["radxa_sdio_sha256"], {
                str(p): hashlib.sha256(p.name.encode()).hexdigest() for p in files
            })
            self.assertEqual(config.stat().st_mode & 0o777, 0o640)
            self.assertEqual(overlay.read_bytes(), stock_overlay)
            return config.read_bytes()

    def test_repairs_known_corrupt_primary(self):
        self.assertEqual(self.exercise_build(BROKEN), SETTINGS)

    def test_keeps_valid_primary_byte_for_byte(self):
        valid = b"# custom\r\n[Journal]\r\nStorage=volatile\r\n"
        self.assertEqual(self.exercise_build(valid), valid)

    def test_rejects_corrupt_compressed_image_readback(self):
        self.exercise_build(BROKEN, corrupt_readback=True)

    def test_rejects_changed_sdio_firmware_on_delivery(self):
        self.exercise_build(BROKEN, corrupt_sdio=True)

    def test_rejects_old_health_on_delivery_without_repairing_readback(self):
        self.exercise_build(BROKEN, corrupt_health=True)

    def test_idempotent_and_rejects_other_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / 'etc/systemd/journald.conf'
            config.parent.mkdir(parents=True)
            self.assertIsNone(journald_config.repair(root))
            config.write_bytes(BROKEN)
            self.assertEqual(journald_config.repair(root), SETTINGS)
            inode = config.stat().st_ino
            self.assertEqual(journald_config.repair(root), SETTINGS)
            self.assertEqual(config.stat().st_ino, inode)
            config.write_bytes(BROKEN[:-1])
            with self.assertRaisesRegex(ValueError, 'UTF-8'):
                journald_config.repair(root)
            self.assertEqual(config.read_bytes(), BROKEN[:-1])

    def test_readback_rejects_valid_but_changed_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / 'etc/systemd/journald.conf'
            config.parent.mkdir(parents=True)
            config.write_bytes(b'[Journal]\nStorage=volatile\n')
            with self.assertRaisesRegex(ValueError, 'final image readback'):
                journald_config.verify(root, SETTINGS)

    def test_config_and_parent_symlinks_do_not_escape_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            config = root / 'etc/systemd/journald.conf'
            config.parent.mkdir(parents=True)
            outside = Path(tmp) / 'outside'
            outside.mkdir()
            target = outside / 'journald.conf'
            target.write_bytes(BROKEN)
            config.symlink_to(target)
            with self.assertRaises(OSError):
                journald_config.repair(root)
            config.unlink()
            config.parent.rmdir()
            config.parent.symlink_to(outside, target_is_directory=True)
            with self.assertRaises(OSError):
                journald_config.repair(root)
            self.assertEqual(target.read_bytes(), BROKEN)
