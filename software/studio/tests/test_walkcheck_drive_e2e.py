"""走路体检「按固定指令走」的端到端：假 robotd（模型接管站着、把收到的都记下来）+ 真 Studio（真的手柄后端）+ 无头 Edge。
tests/walkcheck_drive_e2e.mjs 在页面上点「开始」走一次、再走一次中途点「停」；这里拿假 robotd 收到的 robot.move 核对：
走的是遥控页同一条路（robot.move 通知），慢慢升到设定速度、保持、降下来，最后一定是 0。

要电脑上有 Node（≥ 22）和 Edge；没有就跳过。设 STUDIO_E2E=0 也跳过。
WALKCHECK_E2E_DIR=目录：日志、Edge 的 profile 放这里（默认临时目录，跑完删）；WALKCHECK_SHOTS=目录：顺手截图。
单独跑：
    py -3.13 -I -c "import sys;sys.path[:0]=['deps','.','dev'];import unittest;unittest.main(module=None,argv=['x','-v','tests.test_walkcheck_drive_e2e'])"
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT), str(ROOT / "deps"), str(ROOT / "dev")]

from tests.test_vpad_e2e import EDGE, NODE, _kill, _node_ok, _port, _wait_http  # noqa: E402

FIXTURE = HERE / "fixtures" / "now-20261018.jsonl"


@unittest.skipUnless(_node_ok() and EDGE and os.environ.get("STUDIO_E2E", "1") != "0",
                     "没有 Node ≥ 22 或者 Edge（或者设了 STUDIO_E2E=0）：跳过按固定指令走的端到端测试")
class WalkCheckDriveE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        keep = os.environ.get("WALKCHECK_E2E_DIR")
        cls.dir = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="walkcheck-drive-e2e-"))
        cls.dir.mkdir(parents=True, exist_ok=True)
        state = cls.dir / "state-drive"
        if state.exists():
            shutil.rmtree(state)
        rec = cls.dir / "robotd-recv.jsonl"
        rec.unlink(missing_ok=True)
        p_rd, p_cfg, p_web, p_cdp = _port(17093), _port(17094), _port(18143), _port(9393)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        out = lambda name: open(cls.dir / name, "w", encoding="utf-8")   # noqa: E731
        procs = {}
        try:
            procs["fake"] = subprocess.Popen(
                [sys.executable, "-I", str(ROOT / "dev" / "fake_robotd.py"), "--fixture", str(FIXTURE),
                 "--robotd-port", str(p_rd), "--configd-port", str(p_cfg), "--posture", "policy", "--record", str(rec)],
                cwd=ROOT, env=env, stdout=out("fake_robotd.out"), stderr=subprocess.STDOUT)
            procs["studio"] = subprocess.Popen(
                [sys.executable, "-I", str(ROOT / "run.py"), "--listen", f"127.0.0.1:{p_web}", "--robotd", f"tcp:127.0.0.1:{p_rd}",
                 "--configd", f"tcp:127.0.0.1:{p_cfg}", "--duck-label", "duck-test", "--dev-autologin",
                 "--state-dir", str(state), "--log-dir", str(cls.dir / "logs")],
                cwd=ROOT, env=env, stdout=out("studio.out"), stderr=subprocess.STDOUT)
            _wait_http(f"http://127.0.0.1:{p_web}/healthz", "Studio")
            procs["edge"] = subprocess.Popen(
                [EDGE, "--headless=new", "--disable-gpu", f"--remote-debugging-port={p_cdp}", f"--user-data-dir={cls.dir / 'edge-drive'}",
                 "--no-first-run", "--no-default-browser-check", "about:blank"],
                stdout=out("edge.out"), stderr=subprocess.STDOUT)
            _wait_http(f"http://127.0.0.1:{p_cdp}/json/version", "无头 Edge 的调试口")
            args = [NODE, str(HERE / "walkcheck_drive_e2e.mjs"), "--url", f"http://127.0.0.1:{p_web}/", "--cdp", str(p_cdp),
                    "--fake", str(p_cfg)]
            if os.environ.get("WALKCHECK_SHOTS"):
                args += ["--shots", os.environ["WALKCHECK_SHOTS"]]
            r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=300, cwd=ROOT)
            (cls.dir / "walkcheck_drive_e2e.err").write_text(r.stderr or "", encoding="utf-8")
            if r.returncode != 0:
                raise AssertionError(f"Node 脚本出错（日志在 {cls.dir}）：{(r.stderr or '')[-3000:]}")
            cls.out = json.loads(r.stdout)
            cls.recs = [json.loads(x) for x in rec.read_text(encoding="utf-8").splitlines() if x.strip()]
            cls.metas = sorted((json.loads(p.read_text(encoding="utf-8")) for p in (state / "walk-check").glob("*.meta.json")),
                               key=lambda m: m["id"])
        finally:
            for p in reversed(list(procs.values())):
                _kill(p)
        if not keep:
            shutil.rmtree(cls.dir, ignore_errors=True)

    def step(self, name):
        return self.out["steps"][name]

    def moves(self, after=None, before=None):
        return [(r["t"], r["params"]) for r in self.recs if r["method"] == "robot.move"
                and (after is None or r["t"] >= after) and (before is None or r["t"] < before)]

    def test_no_page_errors(self):
        self.assertEqual(self.out["errors"], [])

    def test_form(self):
        f = self.step("form")
        self.assertEqual(f["options"], ["前进", "后退", "左移", "右移", "左转", "右转"])
        self.assertEqual((f["pct"], f["secs"]), ("70", "4"))
        self.assertIn("满杆是 0.3 m/s、转向 1.5 rad/s", f["tip"])
        self.assertGreaterEqual(f["startButtons"], 13)                 # 原来的动作按钮一个不少

    def test_full_run_goes_through_robot_move(self):
        d = self.step("done")
        self.assertEqual(len(d["asked"]), 1)
        self.assertIn("鸭子会自己「前进」2.2 秒（满杆的 50%", d["asked"][0])
        self.assertIn("周围留出地方", d["asked"][0])
        first = self.metas[0]
        self.assertEqual((first["action"], first["drive"]["src"], first["drive"]["aborted"]), ("forward", "fixed", None))
        mv = self.moves(before=self.out["steps"]["haltAt"] - 1.5)
        vx = [p["vx"] for _, p in mv]
        self.assertTrue(all(p["vy"] == 0 and p["vyaw"] == 0 for _, p in mv))
        self.assertAlmostEqual(max(vx), 0.15, places=4)                 # 满杆 0.3 的 50%
        self.assertGreaterEqual(sum(1 for v in vx if v == 0.15), 8)
        self.assertLess(min(v for v in vx if v > 0), 0.05)               # 慢慢升上去
        self.assertEqual(mv[-1][1], {"vx": 0.0, "vy": 0.0, "vyaw": 0.0})  # 最后一定是 0
        self.assertIn("指令来自 页面固定指令（满杆的 50%，保持 1 秒）", d["report"])
        self.assertNotIn("固定指令", d["list"])                          # 列表一行跟原来一样：只在报告里写
        self.assertIn("舵机漏读", d["report"])

    def test_pad_connected_greys_out_start(self):
        p = self.step("pad")
        self.assertTrue(p["disabled"])
        self.assertIn("手柄连着时用不了：先把手柄关掉（它连着就每 0.1 秒给主程序发一次「停」，会盖掉页面的指令）", p["tip"])
        self.assertIn("满杆是 0.3 m/s", self.step("padOff")["tip"])

    def test_running_shows_stop(self):
        r = self.step("running")
        self.assertRegex(r["head"], r"按固定指令走「前进」 (加速|保持|减速) · 还剩 \d\.\d 秒")
        self.assertIn("停", r["row"])

    def test_halt_zeroes_and_saves(self):
        at = self.out["steps"]["haltAt"]
        after = self.moves(after=at)
        zero = {"vx": 0.0, "vy": 0.0, "vyaw": 0.0}
        # haltAt 是点下去之前记的：点击到后端收到之间（几十毫秒）还会有一两帧正常指令在路上，这不算错。
        # 要查的是：点了停以后 0.5 秒内归零，归零以后再没有非零指令
        first = next((k for k, (_, p) in enumerate(after) if p == zero), None)
        self.assertIsNotNone(first, "点了停以后应该发 0")
        self.assertLess(after[first][0] - at, 0.5)
        self.assertTrue(all(p == zero for _, p in after[first:]), "归零以后不该再有非零指令")
        self.assertEqual(len(self.metas), 2)
        self.assertEqual(self.metas[1]["drive"]["aborted"], "页面上点了停")
        self.assertIn("固定指令中途停了：页面上点了停", self.step("halted")["report"])

    def test_mobile_no_horizontal_scroll(self):
        m = self.step("mobile")
        self.assertLessEqual(m["sw"], m["cw"])


if __name__ == "__main__":
    unittest.main()
