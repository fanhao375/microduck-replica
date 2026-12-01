"""手柄断开 / 连不上时留现场（studio/pad_diaglog.py）。

假时钟、假小助手、同步执行（不开后台线程），在电脑上跑：
连上 → 满 10 秒 → 断开 抓一次并存文件；不满 10 秒不抓；点忘掉不抓；60 秒限流；最多 30 份；events.jsonl 最多 500 行；
小助手不可用时照样存 Studio 知道的；配对失败（连不上那一类）抓，停下 / 没进配对状态不抓；接进 PadOps 以后的几处钩子。

    py -3.13 -I -m unittest tests.test_pad_diaglog
"""
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "deps"), str(HERE.parent)]

from studio import pad_diaglog as D  # noqa: E402
from studio.app import _diag_zip  # noqa: E402
from studio.log import Log  # noqa: E402
from tests.test_pad import PRO, XBOX, PadTestBase, bus  # noqa: E402

DIAG = {"exit": 0, "result": "pad_diag", "mac": XBOX, "units": {"padd.service": {"exists": True, "active": "active"}},
        "commands": [{"argv": ["journalctl", "-u", "padd.service"], "ok": True, "out": ["padd: pad gone"]}]}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeHelper:
    def __init__(self, available=True, reply=None, exc=None):
        self.is_available, self.reply, self.exc = available, reply, exc
        self.calls = []

    def available(self):
        return self.is_available

    def pad_diag(self, by="Studio", mac=None, timeout=90):
        self.calls.append((by, mac, timeout))
        if self.exc:
            raise self.exc
        return self.reply if self.reply is not None else (True, "pad_diag", dict(DIAG))


def status(*pads, driver="active"):
    return {"driver": driver, "pads": [{"mac": m, "name": n, "paired": True, "trusted": True, "connected": c}
                                       for m, n, c in pads]}


def sync(fn, name=None):
    fn()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state"
        self.log = Log(Path(self.tmp.name) / "logs", echo=False, background=False)
        self.clock = Clock()
        self.helper = FakeHelper()
        self.quiet_reason = None
        self.robot_reason = None
        self.rec = self.make()

    def tearDown(self):
        self.rec.close()
        self.tmp.cleanup()

    def make(self, **kw):
        args = dict(helper=self.helper, clock=self.clock, wall=lambda: 1764400000.0 + self.clock.t,
                    quiet=lambda: self.quiet_reason, context=lambda: {"robot": {"posture": "holding"}},
                    robot_away=lambda: self.robot_reason, spawn=sync, events_async=lambda fn: fn())
        args.update(kw)
        return D.PadDiagLog(self.log, str(self.state), **args)

    @property
    def dir(self):
        return self.state / D.DIR_NAME

    def captures(self):
        return sorted(p.name for p in self.dir.glob("*.json")) if self.dir.is_dir() else []

    def events(self):
        p = self.dir / D.EVENTS
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.is_file() else []

    def logs(self):
        return [e["msg"] for e in self.log.recent(limit=200) if e.get("cat") == "手柄"]

    def connect_for(self, seconds, mac=XBOX, name="Xbox Wireless Controller"):
        self.rec.observe(status((mac, name, True)))
        self.clock.t += seconds
        self.rec.observe(status((mac, name, True)))
        self.rec.observe(status((mac, name, False)))


class DisconnectTest(Base):
    def test_connected_10s_then_gone_saves_one_capture_with_everything(self):
        self.connect_for(47 * 60)
        files = self.captures()
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].endswith("-disconnect.json"))
        rec = json.loads((self.dir / files[0]).read_text(encoding="utf-8"))
        self.assertEqual(rec["kind"], "disconnect")
        self.assertEqual((rec["mac"], rec["name"]), (XBOX, "Xbox Wireless Controller"))
        self.assertEqual(rec["connected_s"], 2820.0)
        self.assertEqual(rec["connected_text"], "47 分钟")
        self.assertEqual(rec["pad_last_status"]["connected"], True)
        self.assertEqual(rec["studio"], {"robot": {"posture": "holding"}})
        self.assertEqual(rec["pad_diag"]["units"]["padd.service"]["active"], "active")
        self.assertIsNone(rec["pad_diag_error"])
        self.assertEqual(self.helper.calls, [("Studio", XBOX, D.HELPER_TIMEOUT_S)])
        self.assertIn(f"手柄断开了（连了 47 分钟），蓝牙和手柄日志已存：{files[0]}", self.logs())
        ev = self.events()
        self.assertEqual([(e["event"], e["mac"]) for e in ev], [("connected", XBOX), ("disconnected", XBOX)])
        self.assertEqual(ev[1]["connected_s"], 2820.0)
        self.assertEqual(ev[1]["capture"], "saved")
        self.assertIn("time", ev[0])

    def test_pad_missing_from_the_list_counts_as_gone(self):
        self.rec.observe(status((XBOX, "x", True)))
        self.clock.t += 30
        self.rec.observe(status())
        self.assertEqual(len(self.captures()), 1)

    def test_under_10s_is_not_captured_but_is_logged_as_event(self):
        self.connect_for(9.5)
        self.assertEqual(self.captures(), [])
        self.assertEqual(self.helper.calls, [])
        self.assertEqual(self.events()[-1]["capture"], "连了不到 10 秒")

    def test_forget_in_studio_is_not_captured(self):
        self.rec.observe(status((XBOX, "x", True)))
        self.clock.t += 600
        self.rec.forgetting(XBOX.lower())
        self.clock.t += 2
        self.rec.observe(status())
        self.assertEqual(self.captures(), [])
        self.assertEqual(self.events()[-1]["capture"], "Studio 里点了忘掉")

    def test_forgetting_one_pad_does_not_hide_another(self):
        self.rec.observe(status((XBOX, "x", True), (PRO, "p", True)))
        self.clock.t += 600
        self.rec.forgetting(XBOX)
        self.rec.observe(status())
        self.assertEqual(len(self.captures()), 1)
        rec = json.loads((self.dir / self.captures()[0]).read_text(encoding="utf-8"))
        self.assertEqual(rec["mac"], PRO)

    def test_pairing_and_shortly_after_is_not_captured(self):
        self.rec.observe(status((XBOX, "x", True)))
        self.clock.t += 600
        self.quiet_reason = "正在搜索 / 配对手柄"
        self.rec.observe(status((XBOX, "x", True)))
        self.rec.observe(status())
        self.assertEqual(self.events()[-1]["capture"], "正在搜索 / 配对手柄")
        # 配完了，但 robotctl 重开了蓝牙：15 秒内的断开也不算
        self.quiet_reason = None
        self.rec.observe(status((XBOX, "x", True)))
        self.clock.t += 12
        self.rec.observe(status())
        self.assertEqual(self.events()[-1]["capture"], "刚搜索 / 配对完")
        self.assertEqual(self.captures(), [])

    def test_rate_limit_one_per_60s(self):
        self.connect_for(20)
        self.clock.t += 5
        self.connect_for(20)                     # 第一份之后 25 秒
        self.assertEqual(len(self.captures()), 1)
        self.assertEqual(self.events()[-1]["capture"], "60 秒内已经存过一份")
        self.clock.t += 40                        # 第一份之后 65 秒
        self.connect_for(20)
        self.assertEqual(len(self.captures()), 2)

    def test_keeps_at_most_30_files_oldest_go(self):
        for _ in range(33):
            self.connect_for(61)
        files = self.captures()
        self.assertEqual(len(files), D.KEEP_FILES)
        names = sorted(files)
        self.assertEqual(names, files)
        # 最早的三份没了：时间戳最小的那份不在
        first = time.strftime("%Y%m%d-%H%M%S", time.localtime(1764400000.0 + 1000.0 + 61))
        self.assertFalse(any(n.startswith(first) for n in files))

    def test_events_file_keeps_last_500_lines(self):
        for i in range(260):
            self.rec.observe(status((XBOX, "x", True)))
            self.clock.t += 1
            self.rec.observe(status())
        ev = self.events()
        self.assertEqual(len(ev), D.KEEP_EVENTS)
        self.assertEqual(ev[-1]["event"], "disconnected")

    def test_helper_unavailable_still_saves_studio_side(self):
        self.helper.is_available = False
        self.connect_for(120)
        files = self.captures()
        self.assertEqual(len(files), 1)
        rec = json.loads((self.dir / files[0]).read_text(encoding="utf-8"))
        self.assertIsNone(rec["pad_diag"])
        self.assertIn("小助手不可用", rec["pad_diag_error"])
        self.assertEqual(rec["studio"], {"robot": {"posture": "holding"}})
        msg = [m for m in self.logs() if m.startswith("手柄断开了")]
        self.assertEqual(len(msg), 1)
        self.assertIn("没抓到蓝牙和手柄日志（小助手不可用", msg[0])
        self.assertIn(f"Studio 这边知道的已存：{files[0]}", msg[0])

    def test_old_helper_bad_verb_and_exceptions_degrade(self):
        self.helper.reply = (False, "bad_verb", {"exit": 2, "result": "bad_verb"})
        self.connect_for(30)
        rec = json.loads((self.dir / self.captures()[-1]).read_text(encoding="utf-8"))
        self.assertIn("小助手太旧", rec["pad_diag_error"])
        self.clock.t += 61
        self.helper.reply, self.helper.exc = None, OSError("sudo gone")
        self.connect_for(30)
        rec = json.loads((self.dir / self.captures()[-1]).read_text(encoding="utf-8"))
        self.assertIn("OSError", rec["pad_diag_error"])
        self.clock.t += 61
        self.helper.exc, self.helper.reply = None, (False, "TimeoutExpired", None)
        self.connect_for(30)
        rec = json.loads((self.dir / self.captures()[-1]).read_text(encoding="utf-8"))
        self.assertIn("TimeoutExpired", rec["pad_diag_error"])

    def test_no_state_dir_does_nothing(self):
        rec = D.PadDiagLog(self.log, None, helper=self.helper, clock=self.clock, spawn=sync, events_async=lambda fn: fn())
        rec.observe(status((XBOX, "x", True)))
        self.clock.t += 100
        rec.observe(status())
        rec.job_failed("no_input", mac=XBOX)
        self.assertEqual(self.helper.calls, [])

    def test_closed_does_nothing(self):
        self.rec.observe(status((XBOX, "x", True)))
        self.clock.t += 100
        self.rec.close()
        self.rec.observe(status())
        self.assertEqual(self.captures(), [])

    def test_observe_does_no_io_and_does_not_wait_for_the_helper(self):
        """默认（不注入 spawn）：抓现场在后台线程里，小助手卡住 observe 也立刻返回。"""
        gate = threading.Event()

        class Slow(FakeHelper):
            def pad_diag(self, *a, **kw):
                gate.wait(5)
                return super().pad_diag(*a, **kw)

        slow = Slow()
        rec = self.make(helper=slow, spawn=None, events_async=None)
        rec.observe(status((XBOX, "x", True)))
        self.clock.t += 100
        t = time.monotonic()
        rec.observe(status())
        self.assertLess(time.monotonic() - t, 0.5)
        gate.set()
        rec.close(wait_s=3)
        self.assertEqual(len(self.captures()), 1)
        self.assertEqual(len(self.events()), 2)


class NeverRaisesTest(Base):
    """三个入口在手柄后端的路径里直接调：喂什么都不能往外抛，出错只记一条日志（同一种只记一次）。"""

    BAD = [None, "connected", 5, [], {"pads": {"a": 1}}, {"pads": "abc"}, {"pads": 5}, {"pads": [None, 5, "x"]},
           {"pads": [{"name": "no mac", "connected": True}]}, {"pads": [{"mac": XBOX, "connected": "yes"}]},
           {"pads": [{"mac": 123, "connected": 1}]}, {"pads": [{"mac": ["x"], "connected": True, "name": 7}]},
           {"pads": [{"mac": XBOX, "connected": None}]}, {"driver": None, "pads": None}]

    def errors(self):
        return [e for e in self.log.recent(limit=200, min_level="warn") if e["msg"].startswith("手柄现场记录出错")]

    def test_malformed_status_never_raises(self):
        for st in self.BAD:
            self.rec.observe(st)
            self.clock.t += 20
        self.rec.observe(status())          # 之后还能正常工作
        self.connect_for(30)
        self.assertTrue(any(n.endswith("-disconnect.json") for n in self.captures()))

    def test_odd_arguments_never_raise(self):
        class Nasty:
            def __str__(self):
                raise RuntimeError("no str")
        for mac in (None, 5, Nasty(), ["x"]):
            self.rec.forgetting(mac)
        for code in (None, ["unhashable"], {"a": 1}, 5):
            self.rec.job_failed(code, mac=Nasty())
        self.rec.job_failed("no_input", mac=Nasty(), raw=Nasty())

    def test_internal_errors_are_logged_once(self):
        def boom():
            raise ValueError("clock broke")
        self.rec.clock = boom
        for _ in range(3):
            self.rec.observe(status((XBOX, "x", True)))
            self.rec.forgetting(XBOX)
            self.rec.job_failed("no_input", mac=XBOX)
        errs = self.errors()
        self.assertEqual(len(errs), 3)          # observe / forgetting / job_failed 各一条
        self.assertTrue(all(e["cat"] == "手柄" for e in errs))


class PairFailTest(Base):
    def test_connect_failures_are_captured(self):
        self.rec.job_failed("no_input", mac=XBOX.lower(), name="Xbox", step="padd", msg="连上了，但 padd 没认到", raw="r")
        files = self.captures()
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].endswith("-no_input.json"))
        rec = json.loads((self.dir / files[0]).read_text(encoding="utf-8"))
        self.assertEqual(rec["failure"], {"code": "no_input", "step": "padd", "msg": "连上了，但 padd 没认到", "raw": "r"})
        self.assertEqual(rec["mac"], XBOX)
        self.assertEqual(self.helper.calls[0][1], XBOX)
        self.assertIn(f"手柄配对没成功（连上了，但 padd 没认到），蓝牙和手柄日志已存：{files[0]}", self.logs())

    def test_cancel_and_other_not_connection_failures_are_not_captured(self):
        for code in ("cancelled", "not_found_pad", "driving", "ambiguous", "permission", "wrong_input"):
            self.rec.job_failed(code, mac=XBOX)
        self.assertEqual(self.captures(), [])

    def test_not_found_is_captured_and_rate_limited(self):
        """「再连连不上」可能表现为搜不到手柄：抓；60 秒限流照样管着。"""
        self.rec.job_failed("not_found", mac=None, step="pair", msg="没找到在配对状态的手柄")
        self.clock.t += 10
        self.rec.job_failed("not_found", mac=None)
        files = self.captures()
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].endswith("-not_found.json"))

    def test_shares_the_60s_limit_with_disconnects(self):
        self.rec.job_failed("not_connected", mac=XBOX)
        self.clock.t += 30
        self.connect_for(20)
        self.assertEqual(len(self.captures()), 1)
        self.clock.t += 15
        self.rec.job_failed("timeout", mac=None)
        self.assertEqual(len(self.captures()), 2)


class PaddDownTest(Base):
    """手柄还连着、手柄服务 padd 却掉了：连续 12 秒以上不是 active 才抓，每一轮一次。"""
    PAD = (XBOX, "Xbox Wireless Controller", True)

    def see(self, driver, dt=0.0):
        self.clock.t += dt
        self.rec.observe(status(self.PAD, driver=driver))

    def held_then_down(self):
        self.see("active")
        self.see("active", 60)
        self.see("restarting", 1)

    def padd_rows(self):
        return [e for e in self.events() if e["event"] in ("padd", "padd_down")]

    def test_down_12s_while_pad_connected_saves_one_capture(self):
        self.held_then_down()
        self.see("restarting", 5)
        self.see("failed", 5)
        self.assertEqual(self.captures(), [])              # 10 秒：还不算
        self.see("restarting", 5)                           # 15 秒
        files = self.captures()
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].endswith("-padd-down.json"))
        rec = json.loads((self.dir / files[0]).read_text(encoding="utf-8"))
        self.assertEqual(rec["kind"], "padd-down")
        self.assertEqual((rec["mac"], rec["name"]), (XBOX, "Xbox Wireless Controller"))
        self.assertEqual(rec["padd_down_s"], 15.0)
        self.assertEqual(rec["padd_down_text"], "15 秒")
        self.assertEqual(rec["padd_states"], ["restarting", "failed"])
        self.assertEqual(rec["connected_s"], 76.0)
        self.assertEqual(rec["pad_last_status"]["connected"], True)
        self.assertEqual(rec["studio"], {"robot": {"posture": "holding"}})
        self.assertEqual(rec["pad_diag"]["units"]["padd.service"]["active"], "active")
        self.assertEqual(self.helper.calls, [("Studio", XBOX, D.HELPER_TIMEOUT_S)])
        self.assertIn(f"手柄还连着，但手柄服务 padd 掉了 15 秒（restarting、failed），蓝牙和手柄日志已存：{files[0]}",
                      self.logs())
        rows = self.padd_rows()
        self.assertEqual([(r["event"], r.get("from"), r.get("to")) for r in rows],
                         [("padd", "active", "restarting"), ("padd", "restarting", "failed"),
                          ("padd", "failed", "restarting"), ("padd_down", None, None)])
        self.assertEqual(rows[-1]["capture"], "saved")
        self.assertEqual(rows[-1]["down_s"], 15.0)
        self.assertTrue(all("time" in r for r in rows))

    def test_normal_5s_restart_is_not_captured_but_logged(self):
        self.held_then_down()
        self.see("restarting", 4)
        self.see("active", 1)
        self.see("active", 30)
        self.assertEqual(self.captures(), [])
        self.assertEqual(self.helper.calls, [])
        self.assertEqual([(r.get("from"), r.get("to")) for r in self.padd_rows()],
                         [("active", "restarting"), ("restarting", "active")])

    def test_robot_away_is_not_captured_and_says_why(self):
        self.held_then_down()
        self.robot_reason = "在调舵机：主程序按计划停着"
        for _ in range(6):
            self.see("restarting", 5)
        self.assertEqual(self.captures(), [])
        rows = [r for r in self.padd_rows() if r["event"] == "padd_down"]
        self.assertEqual(len(rows), 1)                      # 原因只记一行
        self.assertEqual(rows[0]["capture"], "主程序不在（在调舵机：主程序按计划停着）")
        # 主程序回来了，padd 还是没起来：从主程序回来那一刻重新计 12 秒
        self.robot_reason = None
        self.see("restarting", 5)
        self.assertEqual(self.captures(), [])
        self.see("restarting", 5)
        self.see("restarting", 5)                           # 主程序回来 15 秒
        files = self.captures()
        self.assertEqual(len(files), 1)
        rec = json.loads((self.dir / files[0]).read_text(encoding="utf-8"))
        self.assertEqual(rec["padd_down_s"], 45.0)

    def test_one_capture_per_round_and_again_after_recovery(self):
        self.held_then_down()
        for _ in range(20):
            self.see("restarting", 5)                       # 掉了 100 秒：只抓一次
        self.assertEqual(len(self.captures()), 1)
        self.assertEqual(len([r for r in self.padd_rows() if r["event"] == "padd_down"]), 1)
        self.see("active", 5)
        self.see("inactive", 5)
        self.see("inactive", 13)
        self.assertEqual(len(self.captures()), 2)
        rec = json.loads((self.dir / sorted(self.captures())[-1]).read_text(encoding="utf-8"))
        self.assertEqual(rec["padd_states"], ["inactive"])

    def test_rate_limit_shared_with_disconnects(self):
        self.held_then_down()
        self.rec.job_failed("not_connected", mac=PRO)        # 刚存过一份
        self.see("restarting", 13)
        self.assertEqual(len(self.captures()), 1)
        self.assertEqual(self.padd_rows()[-1]["capture"], "60 秒内已经存过一份")
        self.see("restarting", 60)                          # 同一轮不再补抓
        self.assertEqual(len(self.captures()), 1)

    def test_pairing_and_closing_are_quiet(self):
        self.held_then_down()
        self.quiet_reason = "正在搜索 / 配对手柄"
        self.see("restarting", 13)
        self.assertEqual(self.captures(), [])
        self.assertEqual(self.padd_rows()[-1]["capture"], "正在搜索 / 配对手柄")
        self.rec.close()
        self.quiet_reason = None
        self.see("active", 5)
        self.see("restarting", 1)
        self.see("restarting", 13)
        self.assertEqual(self.captures(), [])

    def test_needs_a_pad_connected_10s(self):
        self.rec.observe(status(driver="active"))
        self.clock.t += 1
        self.rec.observe(status(driver="restarting"))
        self.clock.t += 13
        self.rec.observe(status(driver="restarting"))      # 没手柄连着：不抓
        self.assertEqual(self.captures(), [])
        self.rec.observe(status(self.PAD, driver="restarting"))
        self.clock.t += 5
        self.rec.observe(status(self.PAD, driver="restarting"))
        self.assertEqual(self.captures(), [])               # 连了 5 秒：还不够
        self.see("restarting", 6)
        self.assertEqual(len(self.captures()), 1)

    def test_padd_down_from_studio_start_is_not_a_round(self):
        """Studio 刚起来时 padd 就不是 active：没看到它从 active 掉下来，不抓。"""
        self.see("restarting")
        self.see("restarting", 60)
        self.assertEqual(self.captures(), [])

    def test_events_file_cap_applies_to_padd_rows(self):
        for i in range(600):
            self.see("active" if i % 2 else "restarting", 1)
        self.assertEqual(len(self.events()), D.KEEP_EVENTS)

    def test_malformed_driver_never_raises(self):
        self.held_then_down()
        for drv in (None, 5, [], {}, "", ["restarting"], {"a": 1}, 1.5, True):
            self.rec.observe({"driver": drv, "pads": [{"mac": XBOX, "name": "x", "connected": True}]})
            self.clock.t += 3
        self.assertEqual(self.log.recent(limit=200, min_level="warn"), [])
        self.see("restarting", 1)                           # 之后照常工作
        self.assertEqual(len(self.captures()), 1)

    def test_broken_callbacks_never_raise(self):
        def boom():
            raise RuntimeError("broke")
        rec = self.make(robot_away=boom, quiet=boom)
        rec.observe(status(self.PAD))
        self.clock.t += 60
        rec.observe(status(self.PAD))
        self.clock.t += 1
        rec.observe(status(self.PAD, driver="restarting"))
        self.clock.t += 13
        rec.observe(status(self.PAD, driver="restarting"))
        self.assertEqual(len(self.captures()), 1)           # 判断不了就当主程序在、不安静：多抓一份比漏抓好
        rec.close()


class TextTest(unittest.TestCase):
    def test_duration_text(self):
        self.assertEqual(D.duration_text(12.4), "12 秒")
        self.assertEqual(D.duration_text(47 * 60 + 5), "47 分钟")
        self.assertEqual(D.duration_text(3600), "1 小时")
        self.assertEqual(D.duration_text(2 * 3600 + 5 * 60), "2 小时 5 分钟")


class DiagZipTest(Base):
    def test_diag_zip_carries_recent_captures_and_events(self):
        import io
        import zipfile
        for _ in range(7):
            self.connect_for(61)
        data = _diag_zip(self.log, {}, {}, pad_diag=str(self.state))
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        got = [n for n in names if n.startswith("pad-diag/")]
        self.assertIn("pad-diag/events.jsonl", got)
        self.assertEqual(len([n for n in got if n.endswith(".json")]), 5)
        newest = sorted(self.captures())[-1]
        self.assertIn(f"pad-diag/{newest}", got)

    def test_diag_zip_without_state_dir_is_unchanged(self):
        import io
        import zipfile
        names = zipfile.ZipFile(io.BytesIO(_diag_zip(self.log, {}, {}))).namelist()
        self.assertFalse(any(n.startswith("pad-diag/") for n in names))

    def test_recent_files_respects_size_cap(self):
        for _ in range(3):
            self.connect_for(61)
        files = D.recent_files(str(self.state), count=5, max_bytes=1)
        self.assertEqual([p.name for p in files], [D.EVENTS])      # events.jsonl（最多 500 行）总是带上
        files = D.recent_files(str(self.state), count=5)
        self.assertEqual(len(files), 4)


class PadOpsHookTest(PadTestBase):
    """接进 PadOps 的几处：pad.status 换新的时候看一眼、点忘掉、配对失败、正在配对时不抓、关的时候收尾。"""

    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.dhelper = FakeHelper()
        self.state = Path(self.tmp.name) / "state"
        self.wired_robot_away = self.ops.padlog.robot_away
        self.ops.padlog.close()
        self.ops.padlog = D.PadDiagLog(self.log, str(self.state), helper=self.dhelper, clock=self.clock,
                                       quiet=self.ops._padlog_quiet, context=self.ops._padlog_context,
                                       robot_away=self.ops._padlog_robot_away,
                                       spawn=sync, events_async=lambda fn: fn())

    def feed(self, *pads):
        self.robot_ok(pad_status=status(*pads), pad_status_at=time.monotonic())

    def captures(self):
        d = self.state / D.DIR_NAME
        return sorted(p.name for p in d.glob("*.json")) if d.is_dir() else []

    def test_disconnect_seen_through_robotd_poll_is_captured_with_robot_summary(self):
        self.feed((XBOX, "Xbox", True))
        self.clock.t += 60
        self.feed((XBOX, "Xbox", False))
        files = self.captures()
        self.assertEqual(len(files), 1)
        rec = json.loads((self.state / D.DIR_NAME / files[0]).read_text(encoding="utf-8"))
        self.assertEqual(rec["studio"]["robot"]["mode"], "motion")
        self.assertEqual(rec["studio"]["robot"]["torque_state_confirmed"], True)
        self.assertEqual(rec["studio"]["padd_driver"], "active")
        self.assertEqual(self.dhelper.calls[0][1], XBOX)

    def test_disconnect_seen_through_own_poll(self):
        self.cfg.connect_pad(XBOX, "Xbox")
        self.ops._poll_status()
        self.clock.t += 60
        self.cfg.connect_pad(XBOX, "Xbox", connected=False)
        self.ops._poll_status()
        self.assertEqual(len(self.captures()), 1)

    def test_forget_from_the_page_is_not_captured(self):
        self.cfg.connect_pad(XBOX, "Xbox")
        self.ops._poll_status()
        self.clock.t += 60
        self.cfg.status["pads"] = []
        self.ops.handle({"op": "forget", "mac": XBOX})
        self.assertEqual(self.captures(), [])
        ev = (self.state / D.DIR_NAME / D.EVENTS).read_text(encoding="utf-8")
        self.assertIn("Studio 里点了忘掉", ev)

    def test_pair_job_running_is_quiet(self):
        stop = threading.Event()
        t = threading.Thread(target=stop.wait, daemon=True)
        t.start()
        self.feed((XBOX, "Xbox", True))
        self.clock.t += 60
        self.ops._job = (99, t)
        try:
            self.feed((XBOX, "Xbox", False))
        finally:
            stop.set()
            t.join()
            self.ops._job = None
        self.assertEqual(self.captures(), [])

    def test_pair_failure_hook(self):
        with self.ops._lk:
            self.ops.wiz.update(mac=XBOX, result_name="Xbox")
        self.ops._fail(self.ops._job_id, "padd", "no_input", "30 秒里 padd 旁路没出现 attached")
        files = self.captures()
        self.assertEqual(len(files), 1)
        rec = json.loads((self.state / D.DIR_NAME / files[0]).read_text(encoding="utf-8"))
        self.assertEqual((rec["kind"], rec["mac"], rec["name"]), ("no_input", XBOX, "Xbox"))
        self.assertEqual(rec["studio"]["wizard"]["state"], "failed")
        self.ops._fail(self.ops._job_id, None, "cancelled")
        self.assertEqual(len(self.captures()), 1)

    def test_recorder_blowing_up_does_not_touch_the_pad_backend(self):
        """记录器内部必抛异常：feed_robot / _poll_status / 忘掉 / 配对失败照常工作，状态照样更新。"""
        def boom(*a, **kw):
            raise RuntimeError("recorder broke")
        self.ops.padlog._observe = boom
        self.ops.padlog._job_failed = boom
        self.ops.padlog.clock = boom            # forgetting 里读时钟 → 抛
        self.feed((XBOX, "Xbox", True))
        self.assertEqual(self.ops.onboard_view()["active"]["mac"], XBOX)
        self.cfg.connect_pad(PRO, "Pro", connected=True)
        self.assertEqual(self.ops._poll_status()["pads"][0]["mac"], PRO)
        self.assertEqual(self.ops.onboard_view()["active"]["mac"], PRO)
        self.ops._fail(self.ops._job_id, "padd", "no_input", "x")
        self.assertEqual(self.ops.wiz["state"], "failed")
        self.cfg.status["pads"] = []
        self.assertEqual(self.ops.handle({"op": "forget", "mac": PRO}), {"removed": True})
        self.assertEqual(self.ops.onboard_view()["pads"], [])

    def feed_padd(self, driver, dt, **robot):
        self.clock.t += dt
        self.robot_ok(pad_status=status((XBOX, "Xbox", True), driver=driver), pad_status_at=time.monotonic(), **robot)

    def test_robot_away_reasons_follow_robot_ok(self):
        self.assertEqual(self.wired_robot_away, self.ops._padlog_robot_away)     # PadOps 自己接上了
        self.robot_ok()
        self.assertIsNone(self.ops._padlog_robot_away())
        self.robot_ok(paused=True)
        self.assertEqual(self.ops._padlog_robot_away(), "在调舵机：主程序按计划停着")
        self.robot_ok(present=False)
        self.assertEqual(self.ops._padlog_robot_away(), "主程序 robotd 没在跑")
        self.robot_ok(bus=bus(mode="commissioning", phase="configuring_bus"))
        self.assertEqual(self.ops._padlog_robot_away(), "主程序还在启动")
        self.robot_ok(bus=None)
        self.assertEqual(self.ops._padlog_robot_away(), "读不到主程序的状态")
        # 主程序在、只是不在运动模式：padd 照样够得着它，不算不在
        self.robot_ok(bus=bus(mode="commissioning"))
        self.assertIsNone(self.ops._padlog_robot_away())
        self.robot_ok(bus=bus(mode="other"))
        self.assertIsNone(self.ops._padlog_robot_away())
        self.robot_ok()
        with self.ops._lk:
            self.ops._robot_at -= 10
        self.assertEqual(self.ops._padlog_robot_away(), "Studio 没收到主程序的回读")

    def test_padd_down_while_robot_taken_over_is_not_captured_until_it_is_back(self):
        self.feed_padd("active", 0)
        self.feed_padd("active", 60)
        self.feed_padd("restarting", 1, paused=True)
        self.feed_padd("restarting", 13, paused=True)
        self.assertEqual(self.captures(), [])
        ev = (self.state / D.DIR_NAME / D.EVENTS).read_text(encoding="utf-8")
        self.assertIn("主程序不在（在调舵机：主程序按计划停着）", ev)
        self.feed_padd("restarting", 13)                    # 主程序回来 13 秒，padd 还没起来
        files = self.captures()
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].endswith("-padd-down.json"))
        rec = json.loads((self.state / D.DIR_NAME / files[0]).read_text(encoding="utf-8"))
        self.assertEqual(rec["studio"]["padd_driver"], "restarting")
        self.assertEqual(rec["studio"]["robot"]["mode"], "motion")
        self.assertEqual(rec["padd_down_s"], 26.0)

    def test_closing_is_quiet(self):
        self.feed((XBOX, "Xbox", True))
        self.clock.t += 60
        self.ops._closing = True
        self.assertEqual(self.ops._padlog_quiet(), "Studio 在关")


if __name__ == "__main__":
    unittest.main()
