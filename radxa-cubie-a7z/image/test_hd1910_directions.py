import json
from pathlib import Path
import tempfile
import unittest

import build_image
import hd1910_directions as directions


class FactoryDirectionsTests(unittest.TestCase):
    def test_full_and_sync_images_get_the_same_studio_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            overlay = work / "overlay"
            overlay.mkdir()
            synced = directions.synced_entries(build_image, overlay, work)
            self.assertFalse((overlay / directions.STATE_FILE).exists())
            directions.stage(overlay)
            file = overlay / directions.STATE_FILE
            ids = {str(base + offset) for base in (10, 20, 30) for offset in range(5)}
            self.assertEqual(json.loads(file.read_text()), dict.fromkeys(ids, -1))
            entry = next(item for item in synced if item["kind"] == "file")
            self.assertEqual(entry["path"], "/" + directions.STATE_FILE.as_posix())
            self.assertEqual(file.read_bytes(), entry["source"].read_bytes())

    def test_sync_refuses_a_conflicting_direction_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            overlay = work / "overlay"
            directions.stage(overlay)
            (overlay / directions.STATE_FILE).write_text("{}")
            with self.assertRaisesRegex(ValueError, "conflicting Studio factory"):
                directions.synced_entries(build_image, overlay, work)
