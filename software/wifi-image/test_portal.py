"""Loopback HTTP and real signatures. Never open a block device."""
import hashlib
from http.client import HTTPConnection
import json
import lzma
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import bundle
import portal
import receiver


class PortalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.keys = root / "keys"
        subprocess.run([sys.executable, Path(__file__).with_name("keys.py"), cls.keys], check=True)
        cls.archive = lzma.compress(b"test archive")
        (root / "test.xz").write_bytes(cls.archive)
        bundle.pack(root / "test.xz", root / "test.duck", cls.keys)
        cls.package = (root / "test.duck").read_bytes()
        cls.server = portal.Server(("127.0.0.1", 0), portal.Portal)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    def call(self, path, body=b"", method="POST", **headers):
        conn = HTTPConnection(*self.server.server_address, timeout=4)
        self.addCleanup(conn.close)
        conn.request(method, path, body, {"Origin": "http://127.0.0.1:8000", **headers})
        res = conn.getresponse()
        return res.status, res.read()

    def test_origin_host_open_session_and_csrf(self):
        with patch.object(receiver, "command") as command:
            self.assertEqual(self.call("/capability", method="GET")[0], 200)
            self.assertEqual(self.call("/status", Origin="https://example.org")[0], 403)
            self.assertEqual(self.call("/status", Host="example.org")[0], 403)
            self.assertEqual(self.call("/status", Cookie="x=y", **{"X-CSRF": "open"})[0], 403)
            self.assertEqual(self.call("/activate", b"0"*64)[0], 403)
            self.assertEqual(self.call("/stage", self.package)[0], 403)
            with patch.object(portal, "HTTPConnection") as web:
                response = web.return_value.getresponse.return_value
                response.status = 200
                response.read.return_value = json.dumps(dict(ok=True, csrf="a"*32)).encode()
                self.assertFalse(portal.authenticated("studio_session=fake", "b"*32))
                self.assertTrue(portal.authenticated("studio_session=fake", "a"*32))
                response.status = 401
                self.assertFalse(portal.authenticated("studio_session=fake", "a"*32))
            command.assert_not_called()

    @patch.object(portal, "authenticated", return_value=True)
    def test_stage_uses_verified_manifest_and_original_receiver(self, auth):
        with patch.object(receiver, "CONFIG", self.keys), patch.object(receiver, "command") as command:
            for index in (0, bundle.MANIFEST.size - 1, bundle.MANIFEST.size + 1):
                damaged = bytearray(self.package)
                damaged[index] ^= 1
                self.assertEqual(self.call("/stage", damaged)[0], 400)
            self.assertEqual(self.call("/stage", self.package[:-1])[0], 400)
            command.assert_not_called()

            def receive(request, stream):
                self.assertEqual(request, dict(op="stage", size=len(self.archive),
                                               sha256=hashlib.sha256(self.archive).hexdigest()))
                with tempfile.TemporaryFile() as tmp:
                    receiver.receive(stream, request, tmp)
                    self.assertEqual(tmp.read(), self.archive)
                return {"slot": "B"}

            command.side_effect = receive
            self.assertEqual(self.call("/stage", self.package)[0], 200)
            with patch.object(portal.traceback, "print_exc"):
                status, body = self.call("/stage", self.package[:-1] + b"!")
                self.assertEqual((status, json.loads(body)["error"]), (502, "checksum"))

    @patch.object(portal, "authenticated", return_value=True)
    def test_exclusion_and_separate_activation(self, auth):
        with patch.object(receiver, "command", return_value={"default": "B"}) as command:
            with portal.writer:
                self.assertEqual(self.call("/activate", b"a"*64)[0], 409)
            self.assertEqual(self.call("/activate", b"z"*64)[0], 400)
            self.assertEqual(self.call("/reboot")[0], 400)
            command.assert_not_called()
            self.assertEqual(self.call("/activate", b"a"*64)[0], 200)
            self.assertEqual(command.call_args.args[0], {"op": "activate", "digest": "a"*64})

    def test_clean_install_requires_login_and_verified_package(self):
        with patch.object(receiver, "CONFIG", self.keys), patch.object(receiver, "command", return_value={"slot": "B"}) as command:
            self.assertEqual(self.call("/stage-clean", self.package)[0], 403)
            with patch.object(portal, "authenticated", return_value=True):
                self.assertEqual(self.call("/stage-clean", self.package[:-1])[0], 400)
                command.assert_not_called()
                self.assertEqual(self.call("/stage-clean", self.package)[0], 200)
                self.assertEqual(command.call_args.args[0]["op"], "stage-clean")
                self.assertEqual(self.call("/activate-clean", b"a"*64)[0], 200)
                self.assertEqual(command.call_args.args[0]["op"], "activate-clean")
