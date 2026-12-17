"""root 小助手的 pad-diag（只读）：手柄断开 / 连不上时抓蓝牙和手柄的现场。

假命令执行器（World.run）、临时根目录、假时钟：每条命令单独限时、一条失败 / 超时不影响别的、没有的命令和单元记下来跳过、
总时限、总输出上限、地址校验；不拿锁、不写 last-result，总线被占着、别的操作在跑也能调。

    py -3.13 -I -m unittest tests.test_helper_pad_diag
"""
import json
import shutil
import tempfile
import unittest
from unittest import mock

from tests.test_helper_bus import H, FakeCtx, World

MAC = "78:86:2E:BB:13:28"
KERNEL = """2026-11-29T12:00:00.000000+0800 duck kernel: usb 1-1: new device
2026-11-29T12:00:01.000000+0800 duck kernel: Bluetooth: hci0: command 0x0405 tx timeout
2026-11-29T12:00:02.000000+0800 duck kernel: aicbsp: sdio err
2026-11-29T12:00:03.000000+0800 duck kernel: EXT4-fs (mmcblk1p3): mounted
2026-11-29T12:00:04.000000+0800 duck kernel: audit: type=1400
"""


class DiagWorld(World):
    def __init__(self, root):
        super().__init__(root)
        self.units_present = {"bluetooth.service", "aic-bluetooth.service", "btd.service", "padd.service", "configd.service"}
        self.replies = {}          # argv 前几个词 → (rc, out, err) 或 一个可调用（拿 argv、回 (rc, out, err)）
        for exe in ("/usr/bin/bluetoothctl", "/usr/sbin/rfkill", "/usr/bin/hciconfig", "/usr/sbin/iw", "/usr/bin/dmesg"):
            self.path(exe).parent.mkdir(parents=True, exist_ok=True)
            self.path(exe).write_text("", encoding="utf-8")
        self.path("/proc").mkdir(parents=True, exist_ok=True)
        self.path("/proc/uptime").write_text("12345.67 2345.00\n", encoding="ascii")
        self.path("/proc/loadavg").write_text("0.52 0.40 0.31 1/123 4567\n", encoding="ascii")

    def reply(self, argv):
        for n in (4, 3, 2, 1):
            key = tuple(argv[:n])
            if key in self.replies:
                r = self.replies[key]
                return r(argv) if callable(r) else r
        return None

    def run(self, argv):
        name, args = argv[0], argv[1:]
        if name == "logger":
            return 0, "", ""
        self.calls.append(list(argv))
        r = self.reply(argv)
        if r is not None:
            return r
        if name == "systemctl" and args[0] == "show":
            unit = args[1]
            if unit not in self.units_present:
                return 0, "LoadState=not-found\nActiveState=inactive\nSubState=dead\nNRestarts=0\nMainPID=0\n", ""
            return 0, (f"LoadState=loaded\nActiveState=active\nSubState=running\n"
                       f"ActiveEnterTimestamp=Sat 2026-11-29 11:00:00 CST\nNRestarts=0\nMainPID=321\n"), ""
        if name == "journalctl" and "-k" in args:
            return 0, KERNEL, ""
        if name == "journalctl":
            return 0, f"2026-11-29T12:00:00+0800 duck {args[1]}: line 1\n2026-11-29T12:00:01+0800 duck {args[1]}: line 2\n", ""
        if name == "bluetoothctl" and args == ["show"]:
            return 0, "Controller 68:24:BB:00:00:01 (public)\n\tPowered: yes\n", ""
        if name == "bluetoothctl" and args[0] == "info":
            return 0, f"Device {args[1]} (public)\n\tConnected: no\n\tBattery Percentage: 0x37 (55)\n", ""
        if name == "rfkill":
            return 0, "0: hci0: Bluetooth\n\tSoft blocked: no\n\tHard blocked: no\n", ""
        if name == "hciconfig":
            return 0, "hci0:\tType: Primary  Bus: UART\n\tUP RUNNING\n", ""
        if name == "iw":
            return 0, "phy#0\n\tInterface wlan0\n\t\ttype managed\n", ""
        if name == "dmesg":
            rows = [f"[{i:5d}.000000] Bluetooth: hci0: event #{i}" for i in range(400)]
            return 0, "[    0.000000] Booting Linux\n" + "\n".join(rows) + "\n[  401.000000] audit: x\n", ""
        return super().run(argv)


class PadDiagTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="helper-pad-diag-")
        self.w = DiagWorld(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, args, raw=None):
        ctx = FakeCtx(self.w, raw if raw is not None else json.dumps(args).encode())
        code = H.run(["microduck-helper", "pad-diag"], ctx)
        out = ctx.stdout.buf.getvalue()
        lines = [json.loads(x) for x in out.decode("utf-8").splitlines() if x.strip()]
        return code, lines[-1]["detail"], out

    def cmd(self, detail, *prefix):
        return [c for c in detail["commands"] if c["argv"][:len(prefix)] == list(prefix)]

    def test_collects_everything_read_only(self):
        code, d, _ = self.call({"by": "Studio", "mac": MAC.lower()})
        self.assertEqual((code, d["result"], d["exit"]), (H.EXIT_OK, "pad_diag", 0))
        self.assertEqual(d["mac"], MAC)
        # 服务：在的记状态；gamesir 这块板没装：记「没有这个单元」，也不去翻它的 journal
        self.assertEqual(d["units"]["padd.service"]["active"], "active")
        self.assertEqual(d["units"]["padd.service"]["props"]["MainPID"], "321")
        self.assertEqual(d["units"]["gamesir-xboxd.service"]["exists"], False)
        self.assertEqual(d["units"]["gamesir-xboxd.service"]["note"], "没有这个单元")
        g = self.cmd(d, "journalctl", "-u", "gamesir-xboxd.service")[0]
        self.assertEqual(g["skipped"], "没有这个单元")
        j = self.cmd(d, "journalctl", "-u", "padd.service")[0]
        self.assertTrue(j["ok"])
        self.assertIn("--since=-15min", j["argv"])
        self.assertEqual(j["argv"][j["argv"].index("-n") + 1], "300")
        self.assertEqual(len(j["out"]), 2)
        # 内核：只留蓝牙 / WiFi 芯片相关的行
        k = self.cmd(d, "journalctl", "-k")[0]
        self.assertEqual(len(k["out"]), 3)
        self.assertTrue(all(("hci0" in x or "aicbsp" in x or "mmcblk" in x) for x in k["out"]))
        self.assertIn("Battery Percentage", "\n".join(self.cmd(d, "bluetoothctl", "info", MAC)[0]["out"]))
        for prefix in (("bluetoothctl", "show"), ("rfkill", "list"), ("hciconfig", "-a"), ("iw", "dev")):
            self.assertTrue(self.cmd(d, *prefix)[0]["ok"], prefix)
        self.assertTrue(d["uptime"].startswith("12345.67"))
        self.assertTrue(d["loadavg"].startswith("0.52"))
        # 只读：没写 last-result、没拿锁、没动任何服务
        self.assertFalse(self.w.path(H.LAST).exists())
        self.assertEqual(self.w.locks, set())
        verbs = {tuple(c[:2]) for c in self.w.calls if c[0] == "systemctl"}
        self.assertEqual(verbs, {("systemctl", "show")})

    def test_each_command_has_its_own_timeout(self):
        self.call({"mac": MAC})
        t = {}
        for argv, timeout in self.w.run_timeouts:
            if argv[0] != "logger":
                t.setdefault(argv[0], set()).add(timeout)
        self.assertEqual(t, {"systemctl": {5.0}, "journalctl": {8.0}, "bluetoothctl": {6.0}, "rfkill": {5.0},
                             "hciconfig": {5.0}, "iw": {5.0}})

    def test_one_failure_or_timeout_does_not_stop_the_rest(self):
        self.w.replies[("journalctl", "-u", "btd.service")] = (1, "", "Failed to open journal")
        self.w.replies[("bluetoothctl", "show")] = (127, "", "TimeoutExpired: Command timed out after 6 seconds")

        def boom(argv):
            raise OSError("no such file")
        self.w.replies[("rfkill", "list")] = boom
        code, d, _ = self.call({"mac": MAC})
        self.assertEqual(code, H.EXIT_OK)
        btd = self.cmd(d, "journalctl", "-u", "btd.service")[0]
        self.assertEqual((btd["ok"], btd["rc"], btd["err"]), (False, 1, ["Failed to open journal"]))
        show = self.cmd(d, "bluetoothctl", "show")[0]
        self.assertEqual((show["ok"], show["timed_out"], show["rc"]), (False, True, None))
        rf = self.cmd(d, "rfkill", "list")[0]
        self.assertEqual(rf["ok"], False)
        self.assertIn("OSError", rf["err"][0])
        for prefix in (("journalctl", "-u", "padd.service"), ("journalctl", "-k"), ("bluetoothctl", "info"),
                       ("hciconfig", "-a"), ("iw", "dev")):
            self.assertTrue(self.cmd(d, *prefix)[0]["ok"], prefix)

    def test_missing_commands_are_skipped(self):
        for exe in ("/usr/bin/bluetoothctl", "/usr/bin/hciconfig", "/usr/sbin/iw"):
            self.w.path(exe).unlink()
        code, d, _ = self.call({"mac": MAC})
        self.assertEqual(code, H.EXIT_OK)
        for prefix in (("bluetoothctl", "show"), ("bluetoothctl", "info"), ("hciconfig",), ("iw",)):
            row = self.cmd(d, *prefix)[0]
            self.assertFalse(row["ok"])
            self.assertTrue(row["skipped"].startswith("没有这个命令"), row)
        self.assertTrue(self.cmd(d, "rfkill")[0]["ok"])
        self.assertFalse(any(c[0] in ("bluetoothctl", "hciconfig", "iw") for c in self.w.calls))

    def test_without_mac_info_is_skipped(self):
        code, d, _ = self.call({})
        self.assertEqual(code, H.EXIT_OK)
        self.assertEqual(self.cmd(d, "bluetoothctl", "info")[0]["skipped"], "没给手柄地址")

    def test_bad_args(self):
        for args in ({"mac": "78:86:2E:BB:13"}, {"mac": "78:86:2E:BB:13:28; reboot"}, {"mac": 5},
                     {"mac": MAC, "unit": "sshd"}, {"by": ""}):
            self.w.calls.clear()
            code, d, _ = self.call(args)
            self.assertEqual((code, d["result"]), (H.EXIT_ARGS, "bad_args"), args)
            self.assertEqual(self.w.calls, [], args)

    def test_output_is_capped_keeping_the_newest_lines(self):
        big = "".join(f"2026-11-29T12:{i // 60:02d}:{i % 60:02d}+0800 duck bluetoothd[1]: {'x' * 200} #{i}\n"
                      for i in range(3000))
        self.w.replies[("journalctl", "-u", "bluetooth.service")] = (0, big, "")
        with mock.patch.object(H, "PAD_DIAG_UNIT_LINES", 5000):
            code, d, raw = self.call({"mac": MAC})
        self.assertEqual(code, H.EXIT_OK)
        self.assertLess(len(json.dumps(d, ensure_ascii=False).encode("utf-8")), H.PAD_DIAG_LIMIT + 4096)
        self.assertLess(len(raw), H.PAD_DIAG_LIMIT + 8192)
        self.assertTrue(d["trimmed"])
        bt = self.cmd(d, "journalctl", "-u", "bluetooth.service")[0]
        self.assertTrue(bt["out"][-1].endswith("#2999"))
        self.assertGreater(bt["dropped_lines"], 0)
        self.assertTrue(self.cmd(d, "iw", "dev")[0]["ok"])

    def test_overall_budget_skips_the_rest(self):
        def slow(argv):
            self.w.clock.t += 61
            return 0, "slow\n", ""
        self.w.replies[("journalctl", "-k")] = slow
        code, d, _ = self.call({"mac": MAC})
        self.assertEqual(code, H.EXIT_OK)
        for prefix in (("bluetoothctl", "show"), ("rfkill",), ("iw",)):
            self.assertIn("总时限", self.cmd(d, *prefix)[0]["skipped"])
        self.assertTrue(self.cmd(d, "journalctl", "-k")[0]["ok"])

    def test_kernel_journal_ok_does_not_run_dmesg(self):
        self.w.replies[("journalctl", "-k")] = (0, "2026-11-29T12:00:00+0800 duck kernel: audit: nothing\n", "")
        code, d, _ = self.call({"mac": MAC})
        self.assertEqual(self.cmd(d, "journalctl", "-k")[0]["out"], [])      # 有内容、只是没有相关的行：不兜底
        self.assertEqual(self.cmd(d, "dmesg"), [])
        self.assertFalse(any(c[0] == "dmesg" for c in self.w.calls))

    def test_dmesg_fallback_when_kernel_journal_fails(self):
        self.w.replies[("journalctl", "-k")] = (1, "", "No journal files were found.")
        code, d, _ = self.call({"mac": MAC})
        self.assertEqual(code, H.EXIT_OK)
        row = self.cmd(d, "dmesg")[0]
        self.assertTrue(row["ok"])
        self.assertEqual(row["fallback"], "dmesg 兜底：journalctl -k 失败了")
        self.assertEqual(len(row["out"]), H.PAD_DIAG_KERNEL_LINES)
        self.assertTrue(all("hci0" in x for x in row["out"]))
        self.assertTrue(row["out"][-1].endswith("event #399"))
        self.assertEqual(row["dropped_lines"], 100)
        self.assertIn((["dmesg"], 5.0), self.w.run_timeouts)
        self.assertTrue(self.cmd(d, "bluetoothctl", "show")[0]["ok"])        # 后面的照跑

    def test_dmesg_fallback_when_kernel_journal_is_empty(self):
        for out in ("", "-- No entries --\n"):          # journalctl 没有内容时自己印一行 -- No entries --
            self.w.replies[("journalctl", "-k")] = (0, out, "")
            code, d, _ = self.call({"mac": MAC})
            row = self.cmd(d, "dmesg")[0]
            self.assertEqual(row["fallback"], "dmesg 兜底：journalctl -k 过滤前就是空的", repr(out))
            self.assertTrue(row["ok"])

    def test_dmesg_missing_or_timing_out_is_recorded(self):
        self.w.replies[("journalctl", "-k")] = (1, "", "boom")
        self.w.path("/usr/bin/dmesg").unlink()
        code, d, _ = self.call({"mac": MAC})
        row = self.cmd(d, "dmesg")[0]
        self.assertTrue(row["skipped"].startswith("没有这个命令"))
        self.assertIn("兜底", row["fallback"])
        self.w.path("/usr/bin/dmesg").write_text("", encoding="utf-8")
        self.w.replies[("dmesg",)] = (127, "", "TimeoutExpired: Command timed out after 5 seconds")
        code, d, _ = self.call({"mac": MAC})
        row = self.cmd(d, "dmesg")[0]
        self.assertEqual((code, row["ok"], row["timed_out"]), (H.EXIT_OK, False, True))
        self.assertTrue(self.cmd(d, "iw", "dev")[0]["ok"])

    def test_runs_in_any_state(self):
        """总线被 Studio 占着、另一个小助手操作拿着锁、正在更新：只读，照样能调。"""
        self.w.open_session()
        self.w.locks.add(H.LOCK)
        self.w.path(H.SOFTWARE_MARKER).parent.mkdir(parents=True, exist_ok=True)
        self.w.path(H.SOFTWARE_MARKER).write_text("", encoding="utf-8")
        code, d, _ = self.call({"by": "Studio", "mac": MAC})
        self.assertEqual((code, d["result"]), (H.EXIT_OK, "pad_diag"))

    def test_bin_table_has_the_new_commands(self):
        for name in ("bluetoothctl", "rfkill", "hciconfig", "iw", "dmesg", "journalctl", "systemctl"):
            self.assertTrue(H.BIN[name].startswith("/usr/"), name)
        self.assertIn("pad-diag", H.VERBS)


class StudioWrapperTest(unittest.TestCase):
    def test_payload(self):
        from studio import helper
        with mock.patch.object(helper, "_call", return_value=(True, "pad_diag", {})) as call:
            helper.pad_diag(mac=MAC)
            helper.pad_diag()
        self.assertEqual(call.call_args_list[0].args, ("pad-diag", {"by": "Studio", "mac": MAC}, 90))
        self.assertEqual(call.call_args_list[1].args, ("pad-diag", {"by": "Studio"}, 90))


if __name__ == "__main__":
    unittest.main()
