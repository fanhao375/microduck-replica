import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

import snapshot_input as s


class SnapshotValidation(unittest.TestCase):
    def archive(self, root, name="runtime/a", content=b"a", link=None, duplicate=False):
        p = root / "test.tar.gz"
        record = {"path": name, "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
        if link is not None:
            record = {"path": name, "link": link}
        with tarfile.open(p, "w:gz") as t:
            m = tarfile.TarInfo(name)
            if link is None:
                m.size = len(content)
                t.addfile(m, io.BytesIO(content))
            else:
                m.type = tarfile.SYMTYPE
                m.linkname = link
                t.addfile(m)
            if duplicate:
                t.addfile(m, io.BytesIO(content))
            data = json.dumps({"files": [record]}).encode()
            m = tarfile.TarInfo("snapshot-manifest.json")
            m.size = len(data)
            t.addfile(m, io.BytesIO(data))
        return p, s.digest(p)

    def test_valid_file(self):
        with tempfile.TemporaryDirectory() as d:
            p, h = self.archive(Path(d))
            self.assertEqual(len(s.verify_snapshot(p, h)["files"]), 1)

    def test_bad_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p, h = self.archive(Path(d))
            with self.assertRaisesRegex(ValueError, "SHA256"):
                s.verify_snapshot(p, "0" * 64)

    def test_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            p, h = self.archive(Path(d), "runtime/../../escape")
            with self.assertRaisesRegex(ValueError, "unsafe"):
                s.verify_snapshot(p, h)

    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p, h = self.archive(Path(d), duplicate=True)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                s.verify_snapshot(p, h)

    def test_escape_link(self):
        with tempfile.TemporaryDirectory() as d:
            p, h = self.archive(Path(d), link="../../escape")
            with self.assertRaisesRegex(ValueError, "symlink"):
                s.verify_snapshot(p, h)


if __name__ == "__main__":
    unittest.main()
