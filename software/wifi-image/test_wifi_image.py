import contextlib
import hashlib
import io
import json
import lzma
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import layout
import receiver


class UpdateTests(unittest.TestCase):
    def test_xz_limits(self):
        raw = bytes(4 * layout.MIB)
        packed = lzma.compress(raw)
        self.assertEqual(raw, b"".join(layout.unpack(io.BytesIO(packed))))
        for bad in (packed[:-1], packed + b"bad", packed + packed, lzma.compress(raw, check=lzma.CHECK_NONE)):
            with self.assertRaises((ValueError, lzma.LZMAError)):
                list(layout.unpack(io.BytesIO(bad)))

    def test_reject_broken_upload(self):
        req = {"size": 6, "sha256": hashlib.sha256(b"abcdef").hexdigest()}
        with tempfile.TemporaryFile() as tmp:
            for data in (b"abc", b"ABCDEF"):
                with self.assertRaises(ValueError):
                    receiver.receive(io.BytesIO(data), req, tmp)
            with self.assertRaises(ValueError):
                receiver.receive(io.BytesIO(b""), dict(req, size=layout.MAX_UPLOAD + 1), tmp)

    def test_reject_foreign_disk(self):
        with self.assertRaises(ValueError):
            layout.source_layout(bytes(32768))

    def test_partition_extraction_validates_gpt_and_loader(self):
        prefix = bytearray(layout.FIRST * 512)
        prefix[450] = 0xee
        prefix[510:512] = b"\x55\xaa"
        root = b"duck" * 2048
        last_data = layout.FIRST + len(root)//512 - 1
        last = last_data + 2047
        entries = bytearray(16384)
        layout.ENTRY.pack_into(entries, 0, layout.TYPE, bytes(16), layout.FIRST,
                               last_data, 0, bytes(72))

        def header(here, other, start):
            buf = bytearray(512)
            layout.HEADER.pack_into(buf, 0, b"EFI PART", 65536, 92, 0, 0, here,
                                    other, 2048, last_data, bytes(16), start, 128, 128, layout.crc(entries))
            struct.pack_into("<I", buf, 16, layout.crc(buf[:92]))
            return buf

        prefix[512:1024] = header(1, last, 2)
        prefix[1024:17408] = entries
        digest = hashlib.sha256(prefix[64*512:]).hexdigest()
        disk = prefix + root + entries + bytes((2047-33)*512) + header(last, 1, last_data+1)
        packed = lzma.compress(disk, preset=0)
        with tempfile.TemporaryFile() as tmp:
            with self.assertRaisesRegex(ValueError, "bootloader"):
                layout.write_root(io.BytesIO(packed), tmp, "0"*64, len(root))
            with self.assertRaisesRegex(ValueError, "exceeds"):
                layout.write_root(io.BytesIO(packed), tmp, digest, len(root) - 1)
            self.assertEqual(tmp.tell(), 0)
            self.assertEqual(layout.write_root(io.BytesIO(packed), tmp, digest, len(root)),
                             hashlib.sha256(root).hexdigest())
            tmp.seek(0)
            self.assertEqual(tmp.read(), root)
            disk[-512] ^= 1
            tmp.seek(0)
            with self.assertRaisesRegex(ValueError, "GPT"):
                layout.write_root(io.BytesIO(lzma.compress(disk, preset=0)), tmp, digest, len(root))

    def test_activation_requires_matching_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            menu = root / "boot/extlinux/extlinux.conf"
            menu.parent.mkdir(parents=True)
            menu.write_text("default A\n")
            (root / "entry-A").write_text("label A\n")
            (root / "entry-B").write_text("label B\n  append root=UUID=test\n")
            req = {"op": "activate", "digest": "1"*64}
            with patch.object(receiver, "devices", return_value=("A", "B", {"boot": root})), \
                 patch.object(receiver, "mounted", return_value=contextlib.nullcontext(root)):
                with self.assertRaises(ValueError):
                    receiver.command(req, None)
                (root / "pending.json").write_text(json.dumps({"slot": "B", "uuid": "test", "digest": "2"*64}))
                with self.assertRaises(ValueError):
                    receiver.command(req, None)
                self.assertEqual(menu.read_text(), "default A\n")
                self.assertEqual(receiver.command(dict(req, digest="2"*64), None)["default"], "B")
                self.assertTrue(menu.read_text().startswith("default B\n"))
                with self.assertRaises(ValueError):
                    receiver.command(dict(req, digest="2"*64), None)
