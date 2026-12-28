"""Public J6 enablement is opt-in, limited to a verified install and never turns on LEDs."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import test_ai_http as http
from tests.test_helper_bus import H, FakeCtx, World


class EnableHttp(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = http.AiHttp.asyncSetUp
    asyncTearDown = http.AiHttp.asyncTearDown
    call = http.AiHttp.call

    async def test_unsupported_board_stays_preview_only(self):
        with mock.patch("studio.light.supported", return_value=False), mock.patch("studio.helper._call") as run, \
                mock.patch("studio.light.exchange", side_effect=FileNotFoundError):
            code, _, result = await self.call("GET", "/api/light", headers=self.headers)
            self.assertEqual((code, result["can_enable"]), (503, False))
            code, _, _ = await self.call("POST", "/api/light", {"action":"enable","confirmed":True}, self.headers)
            self.assertEqual(code, 409)
            run.assert_not_called()

    async def test_enable_requires_confirmation_and_auth(self):
        cmd = {"action": "enable", "confirmed": True}
        with mock.patch("studio.helper._call") as run:
            for hdr, expected in [({}, 401), (dict(self.headers, Origin="http://foreign.invalid"), 403),
                                  ({**self.headers, "X-CSRF": ""}, 403)]:
                code, _, _ = await self.call("POST", "/api/light", cmd, hdr)
                self.assertEqual(code, expected)
            for data in ({"action":"enable"}, dict(cmd, confirmed=1), dict(cmd, pin=1), dict(cmd, order="RGB")):
                code, _, _ = await self.call("POST", "/api/light", data, self.headers)
                self.assertEqual(code, 400)
            with mock.patch("studio.app.Updates.installing", return_value=True):
                code, _, _ = await self.call("POST", "/api/light", cmd, self.headers)
                self.assertEqual(code, 409)
            self.auth.clear_password()
            code, _, _ = await self.call("POST", "/api/light", cmd, self.headers)
            self.assertEqual(code, 403)
            run.assert_not_called()

    async def test_enable_verifies_socket_and_never_illuminates(self):
        cmd = {"action": "enable", "confirmed": True}
        with mock.patch("studio.light.supported", return_value=True), \
                mock.patch("studio.helper._call", return_value=(True, "j6_enabled", {})) as run, \
                mock.patch("studio.light.exchange", return_value={"ok": True, "active": False}) as peer:
            code, _, result = await self.call("POST", "/api/light", cmd, self.headers)
            self.assertEqual((code, result), (200, {"ok": True, "active": False}))
            run.assert_called_once_with("j6-enable", {"confirmed": True}, timeout=mock.ANY)
            peer.assert_awaited_once_with({"action": "status"})
            run.return_value = False, "busy", {}
            code, _, result = await self.call("POST", "/api/light", cmd, self.headers)
            self.assertEqual((code, result["ok"]), (409, False))
            self.assertEqual(peer.await_count, 1)
            run.return_value = True, "j6_enabled", {}
            peer.side_effect = FileNotFoundError
            code, _, result = await self.call("POST", "/api/light", cmd, self.headers)
            self.assertEqual((code, result["ok"]), (503, False))


@unittest.skipUnless(sys.platform == "linux", "needs POSIX locks and symlinks")
class EnableHelper(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.w = World(folder.name)
        self.base = self.w.path("/opt/microduck/software")
        self.release = self.base / "releases/2026.12.28"
        self.release.mkdir(parents=True)
        (self.base / "current").symlink_to(self.release)
        self.gate = self.w.path("/run/microduck-updater/motion.lock")
        self.gate.parent.mkdir(exist_ok=True, parents=True)
        self.gate.touch(mode=0o600)
        self.files = {}
        for name in ("microduck-helper", "j6/install.py", "j6/protocol.py", "j6/rgb.py", "j6/controller.py",
                     "j6/pwm.c", "j6/microduck-j6.service", "j6/microduck-j6.socket"):
            path = self.release / "studio/deploy" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            data = (Path(__file__).resolve().parents[1] / "deploy" / name).read_bytes()
            path.write_bytes(data)
            self.files["studio/deploy/" + name] = hashlib.sha256(data).hexdigest()
        (self.release / "suite-version.json").write_text(json.dumps({"files":self.files, "version":self.release.name}))
        patch = mock.patch.object(H, "__file__", str(self.release / "studio/deploy/microduck-helper"))
        patch.start()
        self.addCleanup(patch.stop)
        self.child = mock.Mock(return_value=(0,"",""))

    def enable(self, **data):
        ctx = FakeCtx(self.w, json.dumps(data).encode())
        ctx.run = lambda argv, **kw: (0, "", "") if argv[0] == "logger" else self.child(argv, **kw)
        return H.run(["helper", "j6-enable"], ctx)

    def test_only_fixed_install_with_verified_sources(self):
        self.assertEqual(self.enable(confirmed=True), 0)
        self.assertEqual(self.child.call_args.args[0], ["/usr/bin/python3", "-ISB",
                         str(self.release/"studio/deploy/j6/install.py"), "install"])
        self.child.return_value = (1, "", "failure")
        self.assertNotEqual(self.enable(confirmed=True), 0)
        self.child.reset_mock()
        (self.release / "studio/deploy/j6/pwm.c").write_bytes(b"changed")
        self.assertNotEqual(self.enable(confirmed=True), 0)
        self.child.assert_not_called()

    def test_no_override_or_install_during_update(self):
        import fcntl
        for cmd in [{}, {"confirmed":1}, {"confirmed":True,"path":"other"}]:
            self.assertEqual(self.enable(**cmd), H.EXIT_ARGS)
        with self.gate.open("r+") as gate:
            fcntl.flock(gate, fcntl.LOCK_EX)
            self.assertNotEqual(self.enable(confirmed=True), 0)
        self.w.path(H.SOFTWARE_MARKER).touch()
        self.assertNotEqual(self.enable(confirmed=True), 0)
        self.child.assert_not_called()
