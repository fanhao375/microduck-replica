"""走路体检的步态拆解（studio/walk_gait.py，纯 Python）：不依赖 MuJoCo。

两份夹具都是 dev/extract_walk_legs.py 在电脑上用 MuJoCo 生成的：
- fixtures/walk-legs-fk.json：40 组关节角 → 两只脚底的位置（相对 IMU、按重力投影后），核正运动学；
- fixtures/walkcheck-real-forward.json.gz：duck-3c0b 11-28 的真实「前进」第 1 段（裁到推摇杆那一段前后各 10 帧），
  带着手算脚本（gait_split.py / leg_height.py）同一套算法用 MuJoCo 算出来的参考数。
"""
import gzip
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "deps")]

from studio import walk_gait as G  # noqa: E402
from studio import walkcheck as W  # noqa: E402
from studio.commit import JOINT_ORDER  # noqa: E402

FK = json.loads((HERE / "fixtures" / "walk-legs-fk.json").read_text(encoding="utf-8"))
REAL = json.loads(gzip.decompress((HERE / "fixtures" / "walkcheck-real-forward.json.gz").read_bytes()))


def side(steps, stance_ms, push, lift, roll, side_mm=0.0):
    return {"steps": steps, "stance_ms": stance_ms, "push_mm": push, "side_mm": side_mm, "lift_mm": lift,
            "lift_target_mm": None, "roll_deg": roll, "height_mm": 106.0}


class KinematicsTest(unittest.TestCase):
    def test_matches_mujoco(self):
        """跟 MuJoCo 算的脚底位置差不到 0.01 mm（关节随便摆 ±0.6 rad，重力也歪着）。"""
        self.assertEqual(FK["order"], list(JOINT_ORDER))
        worst = 0.0
        for c in FK["cases"]:
            for s in ("left", "right"):
                raw = [v * 1000 for v in G.foot_raw(c["q"], s)]
                for a, b in zip(raw, c["raw_mm"][s]):
                    worst = max(worst, abs(a - b))
            got = G.feet(c["q"], c["g"])
            for s in ("left", "right"):
                for a, b in zip(got[s], c["feet_mm"][s]):
                    worst = max(worst, abs(a - b))
        self.assertLess(worst, 0.01)

    def test_stand_pose_feet_level_and_mirrored(self):
        st = FK["cases"][0]                                 # 第 0 组是官方站姿
        f = G.feet(st["q"], [0.0, 0.0, -1.0])
        self.assertAlmostEqual(f["left"][2], f["right"][2], delta=0.5)        # 两只脚一样高
        self.assertAlmostEqual(f["left"][1], -f["right"][1], delta=0.5)       # 左右对称
        self.assertGreater(f["left"][1], 10)                                  # 左脚在左边
        self.assertLess(f["left"][2], -80)                                    # 在 IMU 下面
        self.assertIsNone(G.feet(st["q"], [0.0, 0.0, 0.0]))                   # 重力读数不对：不算


class RealRecordTest(unittest.TestCase):
    """真实记录：跟手算脚本（MuJoCo）对。验收线：每步时长差 ≤ 20 ms、蹬地距离差 ≤ 2 mm、左右倾差 ≤ 0.2°。"""

    def test_same_numbers_as_reference(self):
        a, b = REAL["window"]
        got = G.gait(REAL["cols"], a, b)
        ref = REAL["reference"]
        for s in ("left", "right"):
            self.assertEqual(got[s]["steps"], ref[s]["steps"])
            self.assertAlmostEqual(got[s]["stance_ms"], ref[s]["stance_ms"], delta=1.0)
            self.assertAlmostEqual(got[s]["push_mm"], ref[s]["push_mm"], delta=0.05)
            self.assertAlmostEqual(got[s]["lift_mm"], ref[s]["lift_mm"], delta=0.05)
            self.assertAlmostEqual(got[s]["roll_deg"], ref[s]["roll_deg"], delta=0.01)
            self.assertAlmostEqual(got[s]["height_mm"], ref[s]["height_mm"], delta=0.05)

    def test_report_has_gait_and_verdict(self):
        rep = W.analyze(REAL["cols"], "forward")
        g = rep["gait"]
        self.assertEqual((g["left"]["steps"], g["right"]["steps"]), (7, 8))
        self.assertEqual((g["left"]["stance_ms"], g["right"]["stance_ms"]), (240, 200))
        self.assertEqual((g["left"]["push_mm"], g["right"]["push_mm"]), (72.2, 55.7))
        self.assertAlmostEqual(g["roll_mid_deg"], 2.02, delta=0.01)
        self.assertEqual(sum(1 for s in g["steps"] if s["foot"] == "left"), 7)
        v = g["verdict"]
        self.assertTrue(v[0].startswith("右脚蹬得短：每步往后蹬 56 mm，另一只 72 mm"), v)
        self.assertIn("右脚撑地的时间也短（200 ms 对 240 ms）", v[0])
        self.assertIn("右脚撑地时身体没压到右边（反而往左 0.3°）", v[-1])
        self.assertIsNone(W.analyze(REAL["cols"], "stand")["gait"])            # 站着不拆步


class VerdictTest(unittest.TestCase):
    def test_no_verdict_when_too_few_steps_or_turning(self):
        g = {"left": side(2, 240, 70, 18, 3.0), "right": side(8, 200, 50, 15, -3.0)}
        self.assertIn("步数太少", G.verdict(g, "forward")[0])
        g["left"]["steps"] = 6
        self.assertIn("只给数", G.verdict(g, "turn_left")[0])

    def test_small_gaps_say_same(self):
        g = {"left": side(6, 300, 60, 18, 2.5), "right": side(6, 230, 54, 16, -2.4)}   # 差 6 mm：不到门槛
        v = G.verdict(g, "forward")
        self.assertEqual(v, ["两只脚往后蹬差不多（左 60 mm、右 54 mm）",            # 撑地时间差 70 ms 也不单独说
                             "撑地时身体两边都压过去了（左撑 往左 2.5°、右撑 往右 2.4°）"])

    def test_back_and_left_only_two_kinds(self):
        g = {"left": side(6, 240, -36, 22, 3.0, side_mm=10), "right": side(6, 240, -20, 12, -2.5, side_mm=22)}
        back = G.verdict(g, "back")
        self.assertTrue(back[0].startswith("右脚蹬得短：每步往前蹬 20 mm"))
        self.assertEqual(len(back), 2)
        self.assertFalse(any("抬" in x for x in back))                       # 抬脚只存数、不下结论
        self.assertEqual(G.verdict(g, "left"), ["左脚蹬得短：每步横着蹬 10 mm，另一只 22 mm"])   # 横着走不看压没压过去

    def test_neither_side_leans(self):
        g = {"left": side(6, 240, 60, 18, 0.3), "right": side(6, 240, 60, 18, 0.02)}
        self.assertIn("两只脚撑地时身体都没怎么往撑地那边压（左撑 往左 0.3°、右撑 左右没倾）", G.verdict(g, "forward"))


class StickTest(unittest.TestCase):
    """摇杆直不直。11-28 duck-3c0b 四段「前进」：只有第 1 段是直的；第 2 段转向 −0.63 rad/s，第 3 段左移 +0.07 m/s，
    第 4 段左移 +0.13 m/s（数是那四段推摇杆那一段的平均指令）。"""

    def test_real_first_segment_is_straight(self):
        s = W.analyze(REAL["cols"], "forward")["stick"]
        self.assertEqual((s["ok"], s["text"]), (True, "摇杆直"))
        self.assertEqual(W.summary(W.analyze(REAL["cols"], "forward"))["stick"]["text"], "摇杆直")

    def test_the_three_crooked_ones(self):
        two = W.stick_check([[0.286, 0.0, -0.633]], "forward")
        self.assertEqual((two["ok"], two["text"]), (False, "不直：带了右转 0.63 rad/s"))
        three = W.stick_check([[0.278, 0.072, 0.0]], "forward")
        self.assertEqual(three["text"], "不直：带了 26% 左移")
        four = W.stick_check([[0.256, 0.134, 0.0]], "forward")
        self.assertEqual(four["text"], "不直：带了 52% 左移")
        self.assertEqual(four["extra"], [{"axis": 1, "value": 0.134, "pct": 52}])

    def test_thresholds_and_direction(self):
        self.assertTrue(W.stick_check([[0.3, 0.029, 0.09]], "forward")["ok"])           # 不到一成、转向不到 0.1
        self.assertFalse(W.stick_check([[0.3, -0.031, 0.0]], "forward")["ok"])
        self.assertEqual(W.stick_check([[-0.288, -0.072, 0.0]], "forward")["text"],
                         "方向对不上：指令是「后退」，标的是「前进」")                  # 11-28 那段后退标成了前进
        self.assertEqual(W.stick_check([[-0.288, -0.072, 0.0]], "back")["text"], "不直：带了 25% 右移")
        self.assertEqual(W.stick_check([[0.0, 0.0, 0.0]], "left")["text"], "方向对不上：指令是「没往这个方向推」，标的是「左移」")
        self.assertEqual(W.stick_check([[0.05, 0.0, -1.0]], "turn_right")["text"], "不直：带了前进 0.05 m/s")
        self.assertTrue(W.stick_check([[0.02, 0.0, 1.0]], "turn_left")["ok"])
        self.assertIsNone(W.stick_check([[0.3, 0, 0]], "stand"))
        self.assertIsNone(W.stick_check([], "forward"))

    def test_no_stick_line_without_command(self):
        cols = {k: list(v) for k, v in REAL["cols"].items()}
        cols["app"] = [[0.0, 0.0, 0.0]] * len(cols["t"])
        self.assertIsNone(W.analyze(cols, "forward")["stick"])


class OldRecordTest(unittest.TestCase):
    def test_missing_gravity_or_targets(self):
        """旧记录、没 IMU 读数的：照样出报告，步态那一块要么没有、要么说步数太少。"""
        cols = {k: list(v) for k, v in REAL["cols"].items()}
        cols["tq"] = [None] * len(cols["t"])
        rep = W.analyze(cols, "forward")
        self.assertEqual(rep["gait"]["left"]["steps"], 7)
        self.assertIsNone(rep["gait"]["left"]["lift_target_mm"])
        cols["g"] = [None] * len(cols["t"])
        rep = W.analyze(cols, "forward")
        self.assertTrue(rep["ok"])
        self.assertIn("步数太少", rep["gait"]["verdict"][0])


if __name__ == "__main__":
    unittest.main()
