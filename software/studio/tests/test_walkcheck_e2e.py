"""走路体检页的端到端：假 robotd（模型接管站着）+ 真 Studio + 无头 Edge。
tests/walkcheck_e2e.mjs 真点「左移」录一段、结束、看报告、填落点，再录「右移」和第二次「左移」；这里核对。

要电脑上有 Node（≥ 22）和 Edge；没有就跳过。设 STUDIO_E2E=0 也跳过。
WALKCHECK_E2E_DIR=目录：日志、Edge 的 profile 放这里（默认临时目录，跑完删）；WALKCHECK_SHOTS=目录：顺手截图。
单独跑：
    py -3.13 -I -c "import sys;sys.path[:0]=['deps','.','dev'];import unittest;unittest.main(module=None,argv=['x','-v','tests.test_walkcheck_e2e'])"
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
                     "没有 Node ≥ 22 或者 Edge（或者设了 STUDIO_E2E=0）：跳过走路体检的端到端测试")
class WalkCheckE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        keep = os.environ.get("WALKCHECK_E2E_DIR")
        cls.dir = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="walkcheck-e2e-"))
        cls.dir.mkdir(parents=True, exist_ok=True)
        state = cls.dir / "state"
        if state.exists():
            shutil.rmtree(state)
        p_rd, p_cfg, p_web, p_cdp = _port(17091), _port(17092), _port(18141), _port(9391)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        out = lambda name: open(cls.dir / name, "w", encoding="utf-8")   # noqa: E731
        procs = {}
        try:
            procs["fake"] = subprocess.Popen(
                [sys.executable, "-I", str(ROOT / "dev" / "fake_robotd.py"), "--fixture", str(FIXTURE),
                 "--robotd-port", str(p_rd), "--configd-port", str(p_cfg), "--posture", "policy"],
                cwd=ROOT, env=env, stdout=out("fake_robotd.out"), stderr=subprocess.STDOUT)
            procs["studio"] = subprocess.Popen(
                [sys.executable, "-I", str(ROOT / "run.py"), "--listen", f"127.0.0.1:{p_web}", "--robotd", f"tcp:127.0.0.1:{p_rd}",
                 "--configd", f"tcp:127.0.0.1:{p_cfg}", "--duck-label", "duck-test", "--dev-autologin",
                 "--state-dir", str(state), "--log-dir", str(cls.dir / "logs")],
                cwd=ROOT, env=env, stdout=out("studio.out"), stderr=subprocess.STDOUT)
            _wait_http(f"http://127.0.0.1:{p_web}/healthz", "Studio")
            procs["edge"] = subprocess.Popen(
                [EDGE, "--headless=new", "--disable-gpu", f"--remote-debugging-port={p_cdp}", f"--user-data-dir={cls.dir / 'edge'}",
                 "--no-first-run", "--no-default-browser-check", "about:blank"],
                stdout=out("edge.out"), stderr=subprocess.STDOUT)
            _wait_http(f"http://127.0.0.1:{p_cdp}/json/version", "无头 Edge 的调试口")
            args = [NODE, str(HERE / "walkcheck_e2e.mjs"), "--url", f"http://127.0.0.1:{p_web}/", "--cdp", str(p_cdp)]
            if os.environ.get("WALKCHECK_SHOTS"):
                args += ["--shots", os.environ["WALKCHECK_SHOTS"]]
            r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=300, cwd=ROOT)
            (cls.dir / "walkcheck_e2e.err").write_text(r.stderr or "", encoding="utf-8")
            if r.returncode != 0:
                raise AssertionError(f"Node 脚本出错（日志在 {cls.dir}）：{(r.stderr or '')[-3000:]}")
            cls.out = json.loads(r.stdout)
            files = sorted(p.name for p in (state / "walk-check").iterdir())
            cls.files = files
            cls.metas = [json.loads((state / "walk-check" / f).read_text(encoding="utf-8")) for f in files
                         if f.endswith(".meta.json")]
        finally:
            for p in reversed(list(procs.values())):
                _kill(p)
        if not keep:
            shutil.rmtree(cls.dir, ignore_errors=True)

    def step(self, name):
        return self.out["steps"][name]

    def test_no_page_errors(self):
        self.assertEqual(self.out["errors"], [])

    def test_page_and_nav(self):
        o = self.step("open")
        self.assertEqual(o["actions"][:7], ["平躺（背板贴桌）", "立着（背板贴竖直面）", "站着不动", "前进", "后退", "左移", "右移"])
        self.assertIn("#/check", o["nav"])
        self.assertLess(o["nav"].index("#/imu"), o["nav"].index("#/check"))
        self.assertIn("模型接管，站着", o["head"])
        self.assertIn("还没有", o["empty"])

    def test_record_and_report(self):
        s = self.step("left")
        self.assertRegex(s["live"], r"正在录「左移」 \d\.\d 秒 · \d+ 帧")
        for word in ("左移", "身体前后", "身体左右", "转了多少", "摇杆指令", "量的落点", "先查哪", "左右对比", "15 颗全部"):
            self.assertIn(word, s["report"])
        self.assertIn("没看到摇杆指令", s["report"])            # 假主程序不发摇杆指令：要明说是按整段算的
        self.assertGreaterEqual(s["tables"], 2)
        self.assertEqual(s["rows"], 15)
        self.assertRegex(s["list"], r"左移 \d+-\d+ \d\d:\d\d:\d\d · \d\.\d 秒")

    def test_landing_saved(self):
        s = self.step("land")
        self.assertIn("落点 往前 -8.5 cm 往左 +41.0 cm", s["list"])
        self.assertIn("平躺校完第一次", s["list"])
        self.assertEqual(s["fwd"], "-8.5")
        first = min(self.metas, key=lambda m: m["id"])
        self.assertEqual((first["action"], first["landing"], first["note"]),
                         ("left", {"fwd_cm": -8.5, "left_cm": 41.0}, "平躺校完第一次"))

    def test_compare_views(self):
        self.assertEqual(len(self.step("right")["cmp"]), 1)
        self.assertIn("跟反方向的动作比 左移", self.step("right")["cmp"][0])
        two = self.step("left2")
        self.assertEqual(len(two["cmp"]), 2)
        self.assertIn("跟上一次同一个动作比 左移", two["cmp"][0])
        self.assertIn("跟反方向的动作比 右移", two["cmp"][1])
        self.assertEqual(two["cmpRows"], [5, 3])                # 两边都没数的行不出（假主程序的腿没动）
        self.assertEqual(two["count"], 3)

    def test_back_plate_reference(self):
        """假主程序放的是站着的帧：当「立着贴竖直面」录两次出平均（只给数，公版不在这里改 IMU）；当「平躺」录要报不能用。"""
        one = self.step("wall1")
        self.assertIn("对背板基准", one["report"])
        self.assertRegex(one["report"], r"这一次：要 往前靠 \d\.\d°、往左靠 \d\.\d° 才对得上背板")
        self.assertIn("连盒子一起在桌上转 180°", one["report"])
        self.assertFalse(one["apply"])
        self.assertNotIn("左右对比", one["report"])
        two = self.step("wall2")
        self.assertIn("两次平均，是 IMU 自己的偏差", two["report"])
        self.assertFalse(two["apply"])
        self.assertIn("只当参考", two["report"])
        self.assertRegex(two["list"], r"立着（背板贴竖直面） .* 对背板：往前靠")
        lie = self.step("lie")
        self.assertIn("不像是背朝下平躺", lie["report"])
        self.assertFalse(lie["apply"])

    def test_drop_and_files(self):
        self.assertEqual(self.step("drop")["count"], 3)
        self.assertIn("丢掉了", self.step("drop")["msg"])
        self.assertEqual(len(self.metas), 6)
        self.assertEqual(len([f for f in self.files if f.endswith(".json.gz")]), 6)
        self.assertEqual(sorted(m["action"] for m in self.metas), ["left", "left", "lie", "right", "wall", "wall"])
        for m in self.metas:
            self.assertTrue(m["report"]["ok"])
            self.assertGreater(m["frames"], 25)

    def test_mobile_no_horizontal_scroll(self):
        m = self.step("mobile")
        self.assertLessEqual(m["sw"], m["cw"])


if __name__ == "__main__":
    unittest.main()
