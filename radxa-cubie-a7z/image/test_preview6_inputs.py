"""Preview6 image metadata must describe the staged files, not the pinned base."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build_image
import preview6_inputs as sync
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
            path = next(iter(next(iter(sync.PATCHES.values()))))
            entries = {"/" + sync.APP + path: {"kind": "symlink"}}
            with self.assertRaisesRegex(ValueError, "regular Studio file"):
                sync.apply_fixes(build_image, entries, Path(tmp))
