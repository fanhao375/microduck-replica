"""「玩法」页后端（studio/play.py）。

要核对的：键 / 默认 / 范围跟小助手 PLAY_SECTIONS 一模一样；读配置（文件不在、坏了、手写设置）；能力按主程序报的来；
写交给小助手（参数校验、失败原因带回来、bad_verb 说小助手太旧）；/api/play 要登录和 CSRF。

    py -3.13 -m unittest tests.test_play
"""
import asyncio
import shutil
import tempfile
import types
import unittest
from pathlib import Path

from studio import play as P
from tests.test_helper_bus import H


class Sample:
    def __init__(self, value):
        self.value = value


def rd(bus):
    return types.SimpleNamespace(bus=Sample(bus))


FEATURES64 = {"laser_track": True, "follow": True, "autonomous": True, "quiet_defaults": True, "skill_feetech_p": True}


class PlayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-play-"))
        self.cfg = self.tmp / P.ROBOTD_TOML.lstrip("/")
        self.cfg.parent.mkdir(parents=True)
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make(self, bus=None, answer=(True, "ok", {"exit": 0, "changed": True})):
        calls = self.calls

        class Helper:
            @staticmethod
            def play_set(by, section, values):
                calls.append((by, section, values))
                return answer
        return P.Play(rd(bus or {"build": "replica-0232-feetech-control.66", "control_features": FEATURES64}),
                      None, helper=Helper, root=str(self.tmp))

    def test_sections_match_the_helper_exactly(self):
        self.assertEqual(set(P.SECTIONS), set(H.PLAY_SECTIONS))
        for name, spec in P.SECTIONS.items():
            helper = H.PLAY_SECTIONS[name]
            self.assertEqual(spec["keys"], helper["keys"], name)
            self.assertEqual(spec.get("inline", False), helper.get("inline", False), name)
            # 一段里单独要更新能力的项，Studio 这边在 set() 里拦（[laser] color 要 laser_color）
            self.assertEqual(helper.get("key_features"), {"color": "laser_color"} if name == "laser" else None, name)
            # 合唱在 Studio 这边按 state.control_features 的「chorale」（= 报了自主模式），小助手直接看 autonomous
            self.assertEqual(spec["feature"], "chorale" if name == "chorale" else helper["feature"], name)

    def test_view_reads_defaults_written_values_and_hand_edits(self):
        self.cfg.write_text('["bus"]\n"protocol" = "feetech"\n\n["audio"]\n"enabled" = true\n\n'
                            '[follow]\nenabled = true\ntarget = "duck"\n\n[laser]\nk_yaw = 2.0\n', encoding="utf-8")
        v = self.make().view()
        self.assertEqual(v["build"], "replica-0232-feetech-control.66")
        self.assertTrue(v["features"]["quiet_defaults"] and v["features"]["chorale"])
        s = v["sections"]
        self.assertEqual(s["follow"]["values"]["target"], "duck")
        self.assertEqual(s["follow"]["written"], {"enabled": True, "target": "duck"})
        self.assertIsNone(s["follow"]["customized"])
        self.assertIn("k_yaw", s["laser"]["customized"])
        self.assertEqual(s["idle"]["values"], {"enabled": False, "after_s": 2.0})
        self.assertFalse(s["idle"]["live"])
        self.assertTrue(s["follow"]["live"])
        self.assertEqual(s["audio"]["values"], {"greet": True})
        self.assertIsNone(s["audio"]["customized"], "the card's own [audio] keys are not hand edits of greet")
        self.assertEqual(s["autonomous"]["ranges"], {"pad_idle_s": [5.0, 300.0]})

    def test_missing_and_broken_config(self):
        v = self.make().view()
        self.assertIsNone(v["config_error"])
        self.assertEqual(v["sections"]["follow"]["values"]["enabled"], False)
        self.cfg.write_text("[follow\n", encoding="utf-8")
        v = self.make().view()
        self.assertIn("读不了", v["config_error"])
        self.assertIsNone(v["sections"])

    def test_features_follow_what_robotd_reports(self):
        f = P.features_of({"control_features": {"laser_track": True, "follow": True, "autonomous": True}})
        self.assertEqual((f["quiet_defaults"], f["chorale"], f["skill_feetech_p"]), (False, True, False))
        self.assertFalse(any(P.features_of(None).values()))

    def test_set_validates_then_hands_over_to_the_helper(self):
        p = self.make()
        out = asyncio.run(p.set("idle", {"enabled": True, "after_s": 5.0}, "测试"))
        self.assertTrue(out["changed"])
        self.assertEqual(self.calls, [("测试", "idle", {"enabled": True, "after_s": 5.0})])
        for section, values in (("nope", {}), ("idle", {"after_s": 99}), ("idle", {"glance_yaw": 1}),
                                ("follow", {"target": "cat"}), ("idle", None), ("laser", {"enabled": True})):
            with self.subTest(section=section, values=values), self.assertRaises(P.PlayError):
                asyncio.run(p.set(section, values, "x"))
        self.assertEqual(len(self.calls), 1)

    # ---- 马上生效 / 激光颜色 / 摄像头曝光上限（control.66 报的能力） ----
    FEATURES65 = {**FEATURES64, "live_play": True, "laser_color": True, "camera_ae": True}

    def test_live_badges_follow_the_driver(self):
        self.assertFalse(self.make().view()["sections"]["chorale"]["live"])
        v = self.make({"build": "replica-0232-feetech-control.66", "control_features": self.FEATURES65}).view()
        self.assertTrue(v["sections"]["chorale"]["live"] and v["sections"]["idle"]["live"])
        self.assertTrue(v["sections"]["camera_ae"]["live"])
        self.assertFalse(v["sections"]["audio"]["live"], "greet is boot-time by nature")
        self.assertEqual(v["sections"]["laser"]["defaults"]["stop_m"], 0.12)
        self.assertEqual(v["sections"]["camera_ae"]["values"], {"max_exposure_lines": 1700, "max_digital_gain": 16.0})

    def test_switches_come_from_robot_mode_and_the_config(self):
        """真机上追激光开了、页面还是「关着」：开关以 robot.mode 为准，不靠实时状态里的 laser 那一块。"""
        self.cfg.write_text('[follow]\nenabled = true\n\n[chorale]\naccept = true\n\n[laser]\nv_min = 0\n', encoding="utf-8")
        p = self.make({"control_features": self.FEATURES65})

        async def mode():
            return {"mode": "walk", "laser": True, "autonomous": False}
        p._mode = mode
        sw = asyncio.run(p.snapshot())["switches"]
        self.assertEqual((sw["laser_track"], sw["autonomous"], sw["follow"], sw["chorale_accept"], sw["idle"]),
                         (True, False, True, True, False))
        self.assertIsNone(sw["chorale"], "no fresh state: unknown, not off")
        # A hand-written [laser] block locks the settings only; the switch state is still known.
        self.assertIn("v_min", asyncio.run(p.snapshot())["sections"]["laser"]["customized"])

        async def gone():
            return None
        p._mode = gone
        sw = asyncio.run(p.snapshot())["switches"]
        self.assertIsNone(sw["laser_track"])

    def test_laser_colour_needs_the_driver_that_reads_it(self):
        with self.assertRaises(P.PlayError) as e:
            asyncio.run(self.make().set("laser", {"color": "green"}, "x"))
        self.assertIn("control.69", str(e.exception))
        self.assertEqual(self.calls, [])
        asyncio.run(self.make({"control_features": self.FEATURES65}).set("laser", {"color": "green"}, "x"))
        self.assertEqual(self.calls, [("x", "laser", {"color": "green"})])
        # Red (the default) is fine on any driver.
        asyncio.run(self.make().set("laser", {"color": "red", "stop_m": 0.2}, "x"))

    def test_camera_lines_are_integers(self):
        p = self.make({"control_features": self.FEATURES65})
        asyncio.run(p.set("camera_ae", {"max_exposure_lines": 1760, "max_digital_gain": 8.0}, "x"))
        for bad in (1760.0, 1700.5, 2000, True):
            with self.subTest(bad=bad), self.assertRaises(P.PlayError):
                asyncio.run(p.set("camera_ae", {"max_exposure_lines": bad}, "x"))

    def test_helper_refusals_are_reported(self):
        p = self.make(answer=(False, "play_unsupported", {"exit": 3, "reason": "现在的配套驱动不支持这一项"}))
        with self.assertRaises(P.PlayError) as e:
            asyncio.run(p.set("idle", {"enabled": True}, "x"))
        self.assertIn("配套驱动", str(e.exception))
        p = self.make(answer=(False, "bad_verb", {"exit": 2}))
        with self.assertRaises(P.PlayError) as e:
            asyncio.run(p.set("idle", {"enabled": True}, "x"))
        self.assertIn("小助手太旧", str(e.exception))


if __name__ == "__main__":
    unittest.main()
