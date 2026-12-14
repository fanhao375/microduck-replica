"""Preview6 image metadata must describe the staged files, not the pinned base."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build_image
import preview6_inputs as sync
import prepare_image
from prepare_audio import write


class Preview6Tests(unittest.TestCase):
    def test_release_inventory_and_profile_follow_output(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            work = Path(temp) / "build"
            meta = sync.META
            old = {
                "release": "old",
                "studio_release": "studio+old",
                "audio": {"profile": "auto-pollen-d1"},
            }
            write(source, meta + "image-release.json", json.dumps(old).encode())
            write(source, meta + "local-studio-merge.json", b"[]")
            write(source, meta + "image-files.json", b'{"old": "removed", "base": "kept"}')
            write(source, sync.FIRSTBOOT, b"result = {'audio_profile': 'auto-pollen-d1'}", 0o755)
            write(source, sync.APP + "studio/imu.py", b"original")
            entries = build_image.overlay_entries(source)

            def stage(image, files, root):
                write(root, sync.APP + "studio/imu.py", b"fixed")

            with patch.object(sync, "apply_fixes", side_effect=stage):
                result, info = sync.finalize(build_image, entries, ["/old"], work, "rc1", "kissqy")
            data = {item["path"][1:]: item for item in result if item["kind"] == "file"}

            def read(name):
                return json.loads(data[meta + name]["source"].read_bytes())

            self.assertEqual(info, read("image-release.json"))
            self.assertEqual(info["studio_release"], "studio+rc1")
            self.assertEqual(read("audio-manifest.json")["profile"], "kissqy")
            self.assertEqual(data[sync.FIRSTBOOT]["mode"], 0o755)
            self.assertIn("release['audio']['profile']", data[sync.FIRSTBOOT]["source"].read_text())
            inventory = read("origin-sync-files.json")
            self.assertEqual(read("image-files.json"), {"base": "kept", **inventory})
            self.assertEqual(
                inventory[sync.APP + "studio/imu.py"],
                read("local-studio-merge.json")[0]["merged_sha256"],
            )
            for name, sha in inventory.items():
                self.assertEqual(build_image.digest(data[name]["source"]), sha)
            self.assertEqual((source / sync.APP / "studio/imu.py").read_bytes(), b"original")

    def test_no_patch_may_replace_a_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = next(iter(sync.FIXES))
            entries = {"/" + sync.APP + path: {"kind": "symlink"}}
            with self.assertRaisesRegex(ValueError, "regular Studio file"):
                sync.apply_fixes(build_image, entries, Path(tmp))


class HardwareTests(unittest.TestCase):
    def stage(self, entries, work):
        def media(root, profile):
            write(root, 'etc/default/a7z-hat-audio', f'A7Z_HAT_PROFILE={profile}\n'.encode())
        with patch.object(sync, 'stage_media', side_effect=media):
            return sync.stage_hardware(build_image, entries, work, 'kissqy')

    def test_synced_and_full_builds_use_the_same_directions(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            old = [{'path': '/' + sync.ECHO_INSTALL, 'kind': 'file', 'sha256': sync.PREVIEW6_ECHO_SHA}]
            first = self.stage(old, work)
            full = work / 'full'
            prepare_image.stage_directions(full)
            expected = {str(base + offset): -1 for base in (10, 20, 30) for offset in range(5)}
            path = prepare_image.DIRECTIONS_FILE
            self.assertEqual(json.loads((full / path).read_bytes()), expected)
            for entries in (first, self.stage(first, work / 'repeat')):
                files = {item['path']: item['source'] for item in entries if item['kind'] == 'file'}
                self.assertEqual(files['/' + path.as_posix()].read_bytes(), (full / path).read_bytes())
                self.assertEqual(files['/etc/default/a7z-hat-audio'].read_text(), 'A7Z_HAT_PROFILE=kissqy\n')

    def test_unexpected_hardware_overlay_rejected(self):
        for name in (sync.ECHO_INSTALL, prepare_image.DIRECTIONS_FILE.as_posix()):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                old = [{'path': '/' + name, 'kind': 'file', 'sha256': 'changed'}]
                with self.assertRaisesRegex(ValueError, 'conflicting hardware overlay'):
                    self.stage(old, Path(tmp))
