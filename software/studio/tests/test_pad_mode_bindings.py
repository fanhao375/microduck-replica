"""Tests for gamepad mode-toggle bindings (laser_track / autonomous) and updated LB/RB defaults."""
import unittest

from studio.log import Log
from studio.pad import PadOps, Refused
from studio.pad_drive import DEFAULT_BIND


class FakeRobot:
    def __init__(self):
        self.calls = []
        self.bindings = [
            {"button": "a", "skill": "sit_toggle", "overridden": False},
            {"button": "b", "skill": "ground_pick", "overridden": False},
            {"button": "x", "skill": "", "overridden": False},
            {"button": "y", "skill": "excited", "overridden": False},
            {"button": "lb", "skill": "yes", "overridden": False},
            {"button": "rb", "skill": "no", "overridden": False},
        ]

    def call(self, method, params=None, timeout=3.0):
        params = params or {}
        self.calls.append((method, params))
        if method == "pad.bindings":
            return {"bindings": list(self.bindings)}
        if method == "pad.bind":
            btn = params["button"]
            skill = params.get("skill")
            for row in self.bindings:
                if row["button"] == btn:
                    if skill is None:
                        row["skill"] = {"lb": "yes", "rb": "no"}.get(btn, "")
                        row["overridden"] = False
                    else:
                        row["skill"] = skill
                        row["overridden"] = True
            return {"accepted": True}
        if method == "robot.chorale" and getattr(self, "chorale_refusal", None):
            return {"accepted": False, "reason": self.chorale_refusal}
        if method in ("robot.laserTrack", "robot.autonomous", "robot.do"):
            return {"accepted": True}
        return {"accepted": True}

    def notify(self, method, params):
        self.calls.append((method, params))


def _robot_view(now, *, laser=None, autonomous=False):
    return {
        "present": True,
        "state_at": now,
        "control_features": {"laser_track": True, "autonomous": True},
        "paused": False,
        "posture": "policy",
        "bus_at": now,
        "bus": {
            "mode": "motion",
            "phase": "control",
            "policy_enabled": True,
            "homed": True,
            "native": {"torque_state_confirmed": True},
        },
        "policies": {
            "mode": "walk",
            "sitting": False,
            "homed": True,
            "slots": [
                {"slot": "ground_pick", "path": "/opt/p/gp.onnx"},
                {"slot": "sitstand", "path": "/opt/p/ss.onnx"},
            ],
            "skills": ["roulade", "kick_left", "kick_right"],
        },
        "state": {
            "laser": laser,
            "autonomous": autonomous,
        },
        "estop_active": False,
        "estop_presses": 0,
    }


class TestPadModeBindings(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.now = 100.0
        self.robot = FakeRobot()
        self.ops = PadOps(Log(self._tmp.name), robot=self.robot, clock=lambda: self.now)
        self.ops.feed_robot(_robot_view(self.now))

    def tearDown(self):
        self.ops.close()
        self.ops.log.flush()
        self._tmp.cleanup()

    def test_default_bind_preserves_existing_controls(self):
        self.assertEqual(
            DEFAULT_BIND,
            {"a": "ground_pick", "x": "roulade", "lb": "kick_left", "rb": "kick_right", "dpad_down": "sit_toggle"},
        )

    def test_skill_binding_and_direct_web_switches(self):
        self.ops._fetch_bindings()
        self.ops.handle({"op": "bind", "button": "lb", "skill": "yes"}, by="test", conn="c1")
        self.assertIn(("pad.bind", {"button": "lb", "skill": "yes"}), self.robot.calls)
        self.ops.handle({"op": "laser_track"}, by="test", conn="c1")
        self.assertIn(("robot.laserTrack", {"active": True}), self.robot.calls)
        self.ops.feed_robot(_robot_view(self.now, laser={"phase": "tracking"}))
        self.ops.handle({"op": "laser_track"}, by="test", conn="c1")
        self.assertIn(("robot.laserTrack", {"active": False}), self.robot.calls)
        self.ops.handle({"op": "autonomous"}, by="test", conn="c1")
        self.assertIn(("robot.autonomous", {"active": True}), self.robot.calls)
        self.ops.feed_robot(_robot_view(self.now, autonomous=True))
        self.ops.handle({"op": "autonomous"}, by="test", conn="c1")
        self.assertIn(("robot.autonomous", {"active": False}), self.robot.calls)
        self.ops.handle({"op": "bind", "button": "lb"}, by="test", conn="c1")
        self.assertIn(("pad.bind", {"button": "lb"}), self.robot.calls)

    def test_modes_cannot_be_bound_as_native_skills(self):
        self.ops._fetch_bindings()
        for skill in ("laser_track", "autonomous"):
            with self.assertRaisesRegex(Refused, "实体手柄"):
                self.ops.handle({"op": "bind", "button": "lb", "skill": skill}, conn="c1")
        self.assertFalse(any(method == "pad.bind" for method, _ in self.robot.calls))

    def test_unsupported_and_stale_controls_never_send(self):
        for override in ({"control_features": {}}, {"state_at": self.now - 10}):
            self.ops.feed_robot({**_robot_view(self.now), **override})
            for mode in ("laser_track", "autonomous"):
                with self.assertRaises(Refused):
                    self.ops.handle({"op": mode}, conn="c1")
        self.assertFalse(any(method in ("robot.laserTrack", "robot.autonomous") for method, _ in self.robot.calls))

    def test_laser_on_autonomous_off_sends_only_laser(self):
        # 复刻 control.60 上报的能力：追激光有、自主模式没有
        self.ops.feed_robot({**_robot_view(self.now), "control_features": {"laser_track": True, "autonomous": False}})
        self.ops.handle({"op": "laser_track"}, by="test", conn="c1")
        self.assertIn(("robot.laserTrack", {"active": True}), self.robot.calls)
        with self.assertRaises(Refused):
            self.ops.handle({"op": "autonomous"}, conn="c1")
        self.assertFalse(any(method == "robot.autonomous" for method, _ in self.robot.calls))

    def test_recording_session_blocks_mode_switches(self):
        self.ops._tick_stop.set()
        self.ops._tick_evt.set()
        self.ops._tick_thread.join(timeout=2)
        self.ops.motion_studio.session = {"id": "recording"}
        try:
            for mode in ("laser_track", "autonomous"):
                with self.assertRaises(Refused):
                    self.ops.handle({"op": mode}, conn="c1")
        finally:
            self.ops.motion_studio.session = None
        self.assertFalse(any(method in ("robot.laserTrack", "robot.autonomous") for method, _ in self.robot.calls))

    def _follow_helper(self, ok=True, result="ok", reason=None):
        calls = []

        class FakeHelper:
            @staticmethod
            def follow_set(by, on, timeout=20):
                calls.append((by, on))
                return ok, result, {"exit": 0 if ok else 3, "result": result, **({"reason": reason} if reason else {})}
        self.ops.helper = FakeHelper
        return calls

    def test_follow_switch_goes_through_helper_and_reads_back(self):
        # 复刻 control.61 上报的能力：追激光、跟随有，自主模式没有
        features = {"laser_track": True, "follow": True, "autonomous": False}
        self.ops.feed_robot({**_robot_view(self.now), "control_features": features})
        calls = self._follow_helper()
        self.assertFalse(self.ops._motion_view(self.now)["mode_states"]["follow"])
        r = self.ops.handle({"op": "follow"}, by="test", conn="c1")
        self.assertEqual(calls, [("test", True)])
        self.assertTrue(r["active"])
        self.assertTrue(self.ops._motion_view(self.now)["mode_states"]["follow"])
        # 主程序报的跟随现场带给页面
        view = _robot_view(self.now)
        view["state"] = {**view["state"], "follow": {"camera": "looking at 2 Hz", "target": "person"}}
        self.ops.feed_robot({**view, "control_features": features})
        self.assertEqual(self.ops._motion_view(self.now)["follow_info"], {"camera": "looking at 2 Hz", "target": "person"})
        self.ops.handle({"op": "follow"}, by="test", conn="c1")
        self.assertEqual(calls, [("test", True), ("test", False)])
        self.assertFalse(self.ops._motion_view(self.now)["mode_states"]["follow"])
        # 不走主程序指令（官方 0.23 的跟随没有开关指令）
        self.assertFalse(any("follow" in method for method, _ in self.robot.calls))

    def test_follow_on_needs_the_feature_but_off_never_blocks(self):
        calls = self._follow_helper()
        for override in ({"control_features": {"laser_track": True, "autonomous": True}}, {"bus_at": self.now - 10}):
            self.ops.feed_robot({**_robot_view(self.now), **override})
            with self.assertRaises(Refused):
                self.ops.handle({"op": "follow", "on": True}, conn="c1")
        self.assertEqual(calls, [])
        # 配置里开着（比如换回了老驱动）：关掉照样能做
        self.ops._follow_cfg = True
        self.ops.handle({"op": "follow"}, by="test", conn="c1")
        self.assertEqual(calls, [("test", False)])

    def test_follow_helper_refusal_is_reported_and_state_kept(self):
        self.ops.feed_robot({**_robot_view(self.now), "control_features": {"laser_track": True, "follow": True}})
        self._follow_helper(ok=False, result="follow_unsupported", reason="现在的主程序不支持跟随")
        with self.assertRaisesRegex(Refused, "不支持跟随"):
            self.ops.handle({"op": "follow"}, by="test", conn="c1")
        self.assertFalse(self.ops._motion_view(self.now)["mode_states"]["follow"])
        self._follow_helper(ok=False, result="bad_verb")
        with self.assertRaisesRegex(Refused, "小助手版本太旧"):
            self.ops.handle({"op": "follow"}, by="test", conn="c1")
        with self.assertRaises(Refused):
            self.ops.handle({"op": "follow", "on": "yes"}, by="test", conn="c1")

    # ---------------- 合唱 ----------------

    def _chorale_helper(self, ok=True, result="ok", reason=None):
        calls = []

        class FakeHelper:
            @staticmethod
            def chorale_set(by, on, timeout=20):
                calls.append((by, on))
                return ok, result, {"exit": 0 if ok else 3, "result": result, **({"reason": reason} if reason else {})}
        self.ops.helper = FakeHelper
        return calls

    def test_chorale_start_stop_goes_to_robotd_and_reports_what_it_hears(self):
        # control.62：报自主模式；Studio 按它判断能合唱
        features = {"laser_track": True, "follow": True, "autonomous": True, "chorale": True}
        self.ops.feed_robot({**_robot_view(self.now), "control_features": features})
        self.assertFalse(self.ops._motion_view(self.now)["mode_states"]["chorale"])
        r = self.ops.handle({"op": "chorale"}, by="test", conn="c1")
        self.assertIn(("robot.chorale", {"active": True}), self.robot.calls)
        self.assertTrue(r["active"])
        view = _robot_view(self.now)
        view["state"] = {**view["state"], "chorale": {"listening": True, "part": "bass", "voices": 3}}
        self.ops.feed_robot({**view, "control_features": features})
        mv = self.ops._motion_view(self.now)
        self.assertTrue(mv["mode_states"]["chorale"])
        self.assertEqual(mv["chorale_info"], {"listening": True, "joining": False, "part": "bass", "voices": 3})
        self.ops.handle({"op": "chorale"}, by="test", conn="c1")
        self.assertIn(("robot.chorale", {"active": False}), self.robot.calls)

    def test_chorale_needs_the_feature_and_explains_the_accept_switch(self):
        with self.assertRaisesRegex(Refused, "不支持合唱"):
            self.ops.handle({"op": "chorale", "on": True}, conn="c1")
        self.assertFalse(any(method == "robot.chorale" for method, _ in self.robot.calls))
        features = {"laser_track": True, "autonomous": True, "chorale": True}
        self.ops.feed_robot({**_robot_view(self.now), "control_features": features})
        self.robot.chorale_refusal = ("this robot has not opted in to singing with others (`[chorale] accept` "
                                      "in robotd.toml)")
        with self.assertRaisesRegex(Refused, "允许合唱.*重启鸭子"):
            self.ops.handle({"op": "chorale", "on": True}, by="test", conn="c1")
        self.robot.chorale_refusal = "this robot has no voice to sing with"
        with self.assertRaisesRegex(Refused, "没有声音"):
            self.ops.handle({"op": "chorale", "on": True}, by="test", conn="c1")
        # 停止不挡：状态过期、功能没报也照样发
        self.ops.feed_robot({**_robot_view(self.now), "control_features": {}})
        self.robot.chorale_refusal = None
        self.ops.handle({"op": "chorale", "on": False}, by="test", conn="c1")
        self.assertIn(("robot.chorale", {"active": False}), self.robot.calls)

    def test_chorale_accept_goes_through_helper_and_needs_restart(self):
        features = {"laser_track": True, "autonomous": True, "chorale": True}
        self.ops.feed_robot({**_robot_view(self.now), "control_features": features})
        calls = self._chorale_helper()
        self.assertFalse(self.ops._motion_view(self.now)["mode_states"]["chorale_accept"])
        r = self.ops.handle({"op": "chorale_accept"}, by="test", conn="c1")
        self.assertEqual(calls, [("test", True)]);self.assertTrue(r["active"])
        mv = self.ops._motion_view(self.now)
        self.assertTrue(mv["mode_states"]["chorale_accept"])
        self.assertIn("重启鸭子", mv["last"]["reason"])
        self.ops.handle({"op": "chorale_accept"}, by="test", conn="c1")
        self.assertEqual(calls, [("test", True), ("test", False)])
        # 不走主程序指令：只改配置文件
        self.assertFalse(any("chorale" in method for method, _ in self.robot.calls))
        # 打开要配套驱动支持；关掉不挡（换回老驱动以后也能关）
        self.ops.feed_robot({**_robot_view(self.now), "control_features": {}})
        with self.assertRaisesRegex(Refused, "不支持合唱"):
            self.ops.handle({"op": "chorale_accept", "on": True}, by="test", conn="c1")
        self.ops.handle({"op": "chorale_accept", "on": False}, by="test", conn="c1")
        self.assertEqual(calls[-1], ("test", False))
        self._chorale_helper(ok=False, result="bad_verb")
        with self.assertRaisesRegex(Refused, "小助手版本太旧"):
            self.ops.handle({"op": "chorale_accept", "on": False}, by="test", conn="c1")

    def test_chorale_accept_is_read_from_the_robotd_config(self):
        texts = {"on": '["bus"]\n"protocol" = "feetech"\n\n[chorale]\naccept = true\n',
                 "off": '["bus"]\n"protocol" = "feetech"\n', "other": '[chorale]\naccept = false\n'}
        self.ops._read_padd_texts = lambda: []
        for name, expect in (("on", True), ("off", False), ("other", False)):
            self.ops.read_text = lambda path, name=name: texts[name]
            self.ops._refresh_files()
            self.assertIs(self.ops._motion_view(self.now)["mode_states"]["chorale_accept"], expect, name)

    def test_default_lb_yes_works_on_virtual_pad(self):
        self.ops._fetch_bindings()
        self.ops.handle({"op": "key", "key": "lb", "src": "svg"}, by="test", conn="c1")
        self.assertIn(("robot.do", {"skill": "yes"}), self.robot.calls)


if __name__ == "__main__":
    unittest.main()
