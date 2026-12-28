"""J6 checks never request a physical GPIO or talk to a system service."""
import contextlib
import json
import tempfile
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from deploy.j6 import controller, install, protocol, rgb
from tests import test_ai_http as http


SOLID = {"action": "solid", "rgb": [255, 255, 255], "level": 20}


class Lamp(unittest.TestCase):
    def test_mapping_and_all_effects(self):
        self.assertEqual(len(set(protocol.EFFECTS)), 16)
        self.assertEqual(set(rgb.SCENES), set(protocol.SCENES))
        self.assertEqual(rgb.waveform({"action": "test", "level": 10})[0],
                         bytes([255,0,0, 0,255,0, 0,0,255, 255,255,255]))
        for color, mask in [([255,0,0], 1), ([0,255,0], 2), ([0,0,255], 4), ([255,255,255], 7)]:
            self.assertEqual(rgb.phases(color, 100), [(mask, 1)])
        for mode in protocol.EFFECTS:
            with self.subTest(mode=mode):
                cmd = dict(SOLID, action=mode)
                if mode != "solid":
                    cmd["hz"] = .2
                if mode in protocol.DUAL:
                    cmd["secondary"] = [0, 0, 255]
                protocol.validate(cmd)
                frame, hz = rgb.waveform(cmd)
                self.assertEqual(hz, cmd.get("hz", 0))
                self.assertGreater(len(frame), 0)
                self.assertEqual(len(frame) % 3, 0)

    def test_prism_interpolates_all_seven_stops_and_wraps(self):
        palette = rgb.SCENES["prism"]
        self.assertEqual(len(palette), 7)
        for k, start in enumerate(palette):
            end = palette[(k + 1) % 7]
            def sample(t):
                return rgb.color_at("prism", None, None, (k + t) / 7)
            self.assertEqual(sample(0), start)
            self.assertEqual(sample(.999), end)
            for v, a, b in zip(sample(.5), start, end):
                self.assertLessEqual(abs(v - (a + b) / 2), 1)
            self.assertGreaterEqual(max(sample(.5)), 127)
        self.assertEqual(rgb.color_at("alternate", (1,2,3), (4,5,6), .6), (4,5,6))

    def test_switch_reuses_session_until_off(self):
        masks, sessions = [], []
        @contextlib.contextmanager
        def lamp():
            sessions.append(True)
            with rgb.session(masks.append) as send:
                yield send

        device = controller.Controller()
        with mock.patch.object(rgb, "light", lamp), mock.patch.object(rgb, "PWM", None):
            try:
                for color, mask in (([255,0,0], 1), ([0,255,0], 2), ([0,0,255], 4)):
                    command = dict(SOLID, rgb=color, level=100)
                    self.assertEqual(device.handle(command), dict(command, active=True, ok=True))
                    self.assertEqual(masks[-1], mask)
                self.assertEqual(masks, [0, 1, 2, 4])
                device.handle(dict(SOLID, action="prism", hz=.3, level=100))
                device.handle(dict(SOLID, action="fade", hz=.5, secondary=[0,255,0]))
                self.assertEqual(len(sessions), 1)
                self.assertFalse(device.handle({"action":"off"})["active"])
                self.assertEqual(masks[-1], 0)
                self.assertIsNone(device.output)
            finally:
                device.stop()

    def test_native_switch_retains_pwm_state_and_error_clears(self):
        calls, masks = [], []
        def send(mask):
            masks.append(mask)
        send.pwm_fd = 9

        def step(fd, samples, count, hz, level, change, state):
            calls.append((fd, level, change, id(state)))
            return -5 if level == 13 else 1

        device = controller.Controller()
        with mock.patch.object(rgb, "light", lambda: rgb.session(send)), mock.patch.object(rgb, "PWM", step):
            try:
                for cmd in (SOLID, dict(SOLID, level=7), dict(SOLID, rgb=[0,255,0], level=100)):
                    self.assertEqual(device.handle(cmd), dict(cmd, active=True, ok=True))
                    device.handle(cmd)
                self.assertEqual([c[:3] for c in calls], [(9,20,1),(9,7,2),(9,100,1)])
                self.assertEqual(len({c[3] for c in calls}), 1)
                self.assertEqual(masks, [0])
                with self.assertRaises(RuntimeError):
                    device.handle(dict(SOLID, level=13))
                self.assertEqual(masks, [0,0])
                self.assertIsNone(device.output)
            finally:
                device.stop()

    def test_brightness_reuses_prepared_waveform(self):
        def send(mask):
            pass
        send.pwm_fd = 9
        cmd = dict(SOLID, action="prism", hz=.3)
        with mock.patch.object(rgb, "light", lambda: rgb.session(send)), \
                mock.patch.object(rgb, "waveform", wraps=rgb.waveform) as waveform, \
                mock.patch.object(rgb, "PWM", lambda *args: 1):
            device = controller.Controller()
            try:
                device.handle(cmd)
                device.handle(dict(cmd, level=5))
                waveform.assert_called_once_with(cmd)
                device.handle(dict(cmd, hz=.1))
                self.assertEqual(waveform.call_count, 2)
            finally:
                device.stop()

    def test_failed_final_clear_is_not_reported_as_off(self):
        @contextlib.contextmanager
        def failing():
            try:
                yield lambda mask: None
            finally:
                raise RuntimeError("J6 could not clear")

        with mock.patch.object(rgb, "light", failing):
            device = controller.Controller()
            device.handle(dict(SOLID, level=100))
            with self.assertRaisesRegex(RuntimeError, "could not clear"):
                device.handle({"action":"off"})
            self.assertIsNone(device.output)

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("cc"), "needs Linux and cc")
    def test_native_pwm_timing(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "check"
            subprocess.run(["cc", "-std=c11", "-O3", "-Wall", "-Wextra", "-Werror",
                            str(Path(__file__).with_name("j6_pwm_test.c")), "-o", str(out)],
                           timeout=30, check=True)
            subprocess.run([str(out)], timeout=5, check=True)

    def test_platform_and_pins(self):
        rgb.check_board("Radxa ZERO 3W", "radxa,zero-3w\0rockchip,rk3566\0")
        for model, ids in [("ZERO 3W", "allwinner,a733"), ("A7Z", "radxa,cubie-a7z"),
                           ("Other", "rockchip,rk3566"), ("Other", "radxa,zero-3w")]:
            with self.assertRaises(RuntimeError):
                rgb.check_board(model, ids)
        self.assertEqual((rgb.BANK, rgb.OFFSETS), (3, (20, 11)))
        with mock.patch.object(rgb, "ORDER", "RBG"):
            self.assertEqual(rgb.board_channels((1,2,3)), (1,3,2))
        with mock.patch.object(rgb, "ORDER", "invalid"):
            with self.assertRaises(RuntimeError):
                rgb.board_channels((1,2,3))
        with self.assertRaises(RuntimeError):
            rgb.bank_path([("a", "gpio3", 32), ("b", "fe760000.gpio", 32)], 3)
        for args in [(1, "", ""), (0, "busy", ""), (0, "", "UART")]:
            with self.assertRaises(RuntimeError):
                rgb.check_line(*args)

    def test_status_does_not_write_and_manual_stop_clears(self):
        calls, masks = [], []

        @contextlib.contextmanager
        def lamp(check=False):
            calls.append(check)
            if check:
                yield None
            else:
                with rgb.session(masks.append) as send:
                    yield send

        with mock.patch.object(rgb, "light", lamp):
            device = controller.Controller()
            try:
                self.assertFalse(device.handle({"action": "status"})["active"])
                self.assertEqual((calls, masks), ([True], []))
                green = dict(SOLID, level=100, rgb=[0,255,0])
                self.assertTrue(device.handle(green)["active"])
                self.assertEqual(masks[-1], 2)
                self.assertTrue(device.handle({"action": "status"})["active"])
                self.assertEqual(calls, [True, False])
                with self.assertRaises(ValueError):
                    device.handle(dict(green, seconds=30))
                self.assertEqual(masks[-1], 2)
                self.assertFalse(device.handle({"action": "off"})["active"])
                self.assertEqual(masks[-1], 0)
            finally:
                device.stop()


class LightHttp(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = http.AiHttp.asyncSetUp
    asyncTearDown = http.AiHttp.asyncTearDown
    call = http.AiHttp.call

    async def test_reject_before_socket(self):
        with mock.patch("studio.light.exchange") as exchange:
            for method in ("GET", "POST"):
                body = None if method == "GET" else SOLID
                for headers, expected in [({}, 401), (dict(self.headers, Origin="http://foreign.invalid"), 403),
                                          ({**self.headers, "X-CSRF": ""}, 403)]:
                    code, h, _ = await self.call(method, "/api/light", body, headers)
                    self.assertEqual((code, h["cache-control"]), (expected, "no-store"))
            for changes in [{"level": True}, {"level": 0}, {"level": 101}, {"rgb": [0,0,0]},
                            {"rgb": [4,-1,0]}, {"action": "status"}, {"action": "pin"},
                            {"action":"alternate","hz":1}, {"action":"blink","hz":3},
                            {"seconds": 10}, {"pin": 20}]:
                code, _, _ = await self.call("POST", "/api/light", dict(SOLID, **changes), self.headers)
                self.assertEqual(code, 400, changes)
            code, _, _ = await self.call("POST", "/api/light", {"action": "x"*520}, self.headers)
            self.assertEqual(code, 413)
            self.auth.clear_password()
            code, _, _ = await self.call("GET", "/api/light", headers=self.headers)
            self.assertEqual(code, 403)
            exchange.assert_not_called()

    async def test_status_and_off_during_update(self):
        with mock.patch("studio.light.exchange", return_value={"ok": True, "active": False}) as exchange:
            code, _, _ = await self.call("GET", "/api/light", headers=self.headers)
            self.assertEqual(code, 200)
            exchange.assert_awaited_once_with({"action": "status"})
            with mock.patch("studio.app.Updates.installing", return_value=True):
                code, _, _ = await self.call("POST", "/api/light", SOLID, self.headers)
                self.assertEqual(code, 409)
                code, _, _ = await self.call("POST", "/api/light", {"action":"off"}, self.headers)
                self.assertEqual(code, 200)
            self.assertEqual(exchange.await_count, 2)
            exchange.assert_awaited_with({"action":"off"})

    async def test_socket_unavailable_and_bad_responses(self):
        with mock.patch("studio.light.exchange", side_effect=FileNotFoundError):
            code, _, result = await self.call("GET", "/api/light", headers=self.headers)
            self.assertEqual((code, result["installed"]), (503, False))
        for payload in [[], None, {"ok":True,"active":True,"action":"solid"}, {"ok":True}]:
            with mock.patch("studio.light.exchange", return_value=payload):
                code, _, _ = await self.call("GET", "/api/light", headers=self.headers)
                self.assertEqual(code, 503)

    async def test_socket_round_trip(self):
        reader, writer = mock.AsyncMock(), mock.MagicMock()
        writer.drain, writer.wait_closed = mock.AsyncMock(), mock.AsyncMock()
        reader.readline.return_value = json.dumps(dict(SOLID, active=True, ok=True)).encode() + b"\n"
        with mock.patch("asyncio.open_unix_connection", new_callable=mock.AsyncMock,
                        return_value=(reader, writer), create=True) as connect:
            code, _, result = await self.call("POST", "/api/light", SOLID, self.headers)
            self.assertEqual((code, result["active"]), (200, True))
            connect.assert_awaited_once_with("/run/microduck-j6.sock", limit=2048)
            self.assertEqual(json.loads(writer.write.call_args.args[0]), SOLID)
            writer.wait_closed.assert_awaited_once()


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        system = root / "system"
        system.mkdir()
        self.calls = []

        def ctl(*args):
            self.calls.append(args)
            return {"show":"not-found", "is-active":"active", "is-enabled":"enabled"}.get(args[0], "")

        patches = [
            mock.patch.multiple(install, LIB=root/"lib", SYSTEM=system, SOCKET=root/"fake.sock",
                                CURRENT=Path(__file__).resolve().parents[1], ctl=ctl,
                                compile_pwm=lambda path: path.write_bytes(b"fake lib")),
            mock.patch.object(install, "status", return_value={"ok": True, "active": False}),
            mock.patch.object(rgb, "light", return_value=contextlib.nullcontext()),
            mock.patch.object(install, "CC", root/"cc"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        install.CC.touch()

    def test_default_order_matches_rgb_board(self):
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(install.os, "geteuid", create=True, return_value=0), \
                mock.patch.object(sys, "argv", ["install.py", "install"]), mock.patch.object(install.os, "umask"), \
                mock.patch.object(install, "install") as run:
            install.main()
            run.assert_called_once_with("RGB")

    def test_install_and_remove_only_the_owned_files(self):
        install.install("RGB")
        rgb.light.assert_called_with(check=True)
        self.assertTrue(all(c == mock.call(check=True) for c in rgb.light.call_args_list))
        unit = (install.SYSTEM/install.SERVICE).read_text()
        for setting in ("Environment=MICRODUCK_J6_ORDER=RGB", "CPUQuota=25%", "CPUQuotaPeriodSec=500ms"):
            self.assertIn(setting, unit)
        self.assertEqual((install.LIB/"rgb.py").read_bytes(), (install.HERE/"rgb.py").read_bytes())
        install.SOCKET.touch()
        install.status.return_value = {"ok": True, "active": True}
        with self.assertRaises(RuntimeError):
            install.remove()
        install.status.return_value = {"ok": True, "active": False}
        install.remove()
        self.assertFalse(install.LIB.exists())
        self.assertEqual(list(install.SYSTEM.iterdir()), [])

    def test_failed_readback_rolls_back_without_studio_restart(self):
        install.status.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            install.install("RBG")
        self.assertFalse(install.LIB.exists())
        self.assertEqual(list(install.SYSTEM.iterdir()), [])
        self.assertIn(("disable", "--now", install.UNIT), self.calls)
        self.assertNotIn("microduck-studio", repr(self.calls))

    def test_prior_and_modified_files_preserved(self):
        with self.assertRaises(RuntimeError):
            install.install("xxx")
        existing = install.SYSTEM / install.SERVICE
        existing.write_bytes(b"old")
        with self.assertRaises(RuntimeError):
            install.install("RBG")
        with self.assertRaises(RuntimeError):
            install.remove()
        self.assertEqual(existing.read_bytes(), b"old")
        self.assertFalse(self.calls)
        existing.unlink()
        install.install("RBG")
        existing.write_bytes(b"changed")
        with self.assertRaises(RuntimeError):
            install.remove()
        self.assertEqual(existing.read_bytes(), b"changed")
        self.assertTrue(install.LIB.exists())

    def test_occupied_pins_no_install(self):
        rgb.light.side_effect = RuntimeError("busy")
        with self.assertRaisesRegex(RuntimeError, "busy"):
            install.install("RBG")
        self.assertFalse(install.LIB.exists())
        self.assertEqual(list(install.SYSTEM.iterdir()), [])
