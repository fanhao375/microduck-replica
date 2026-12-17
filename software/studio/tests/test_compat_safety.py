"""Compatibility must preserve native safety evidence and reject stale telemetry."""
import tempfile
import time
import unittest
from unittest.mock import patch

from studio.log import Log
from studio.robotd import Robotd
from studio.servo import readonly_view, view_from_state
from studio.state import autonomy_of, control_features, project_bus


class CompatibilitySafetyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rd = Robotd("none", "none", Log(self.tmp.name))

    async def test_legacy_model_api_keeps_native_bus_status(self):
        async def call(addr, method, params, **kwargs):
            if method == "robot.busStatus":
                return {"mode": "commissioning", "phase": "ready"}
            if method == "robot.modelApi":
                return {"model_api": 2}
            return {"mode": "walk"}
        with patch("studio.robotd.call_once", side_effect=call):
            await self.rd._probe_daemon()
        self.assertIs(self.rd.legacy_bus, True)

    def test_fall_limp_is_not_torque_confirmation(self):
        self.rd.legacy_bus = False
        for limp in (True, False):
            state = {"loop": {"hz": 50}, "policy": "held", "safety": {"limp": limp, "fallen": False}}
            self.assertIsNone(project_bus(None, state)["native"]["torque_state_confirmed"])
            self.assertIsNone(self.rd._estop_bus(state))

    def test_servo_telemetry_must_be_live_current_connection(self):
        self.rd.legacy_bus = False
        self.rd.present = True
        self.rd.state.set({"loop": {"hz": 50}, "joints": [0.0] * 15,
                           "safety": {"limp": False, "torqued": True}})
        self.assertEqual(readonly_view(self.rd, {})["online"], 15)
        self.rd.state.at = time.monotonic() - 60
        self.assertEqual(readonly_view(self.rd, {})["online"], 0)
        self.rd.state.at = time.monotonic()
        self.rd.present = False
        self.assertEqual(readonly_view(self.rd, {})["online"], 0)
        self.rd.present = True
        self.rd.hello.set({"api_version": 68})
        self.assertEqual(readonly_view(self.rd, {})["online"], 0)

    def test_zero_frequency_is_not_live_servo_feedback(self):
        state = {"loop": {"hz": 0}, "joints": [0.0] * 15,
                 "safety": {"limp": False, "torqued": True}}
        self.assertEqual(view_from_state(state, {})["online"], 0)

    def test_absent_autonomous_field_in_legacy_is_unknown(self):
        self.assertIsNone(autonomy_of(True, {"move": {"source": "padd"}})[0])

    def test_protocol_capabilities_distinguish_old_and_new(self):
        # 官方 v0.23 主程序：照旧按接口版本判断
        self.rd.present = True
        self.rd.legacy_bus = False
        for version, autonomous, laser in ((43, False, False), (52, False, True), (68, True, True)):
            self.rd.hello.set({"api_version": version})
            self.assertEqual(control_features(self.rd), {"autonomous": autonomous, "laser_track": laser, "follow": False,
                                                         "chorale": False, "live_play": False})
        self.assertIs(autonomy_of(True, {}, supported=True)[0], False)
        self.rd.present = False
        self.assertFalse(any(control_features(self.rd).values()))

    def test_replica_daemon_capabilities_come_from_bus_status(self):
        self.rd.present = True
        self.rd.legacy_bus = True
        # control.60：接口 62，busStatus 上报追激光开、自主关
        self.rd.hello.set({"api_version": 62})
        self.rd.bus.set({"mode": "motion", "control_features": {"laser_track": True, "autonomous": False}})
        self.assertEqual(control_features(self.rd), {"autonomous": False, "laser_track": True, "follow": False, "chorale": False, "live_play": False})
        # control.61：接口 73，busStatus 还上报跟随
        self.rd.hello.set({"api_version": 73})
        self.rd.bus.set({"mode": "motion", "control_features": {"laser_track": True, "follow": True, "autonomous": False}})
        self.assertEqual(control_features(self.rd), {"autonomous": False, "laser_track": True, "follow": True, "chorale": False, "live_play": False})
        # control.62：还上报自主模式；合唱（btd 0.23.2 和它一起装）按自主模式判断
        self.rd.bus.set({"mode": "motion", "control_features": {"laser_track": True, "follow": True, "autonomous": True}})
        self.assertEqual(control_features(self.rd), {"autonomous": True, "laser_track": True, "follow": True, "chorale": True, "live_play": False})
        # 官方主程序就算接口版本够高，跟随、合唱也不算（Studio 改不了官方的配置）
        self.rd.legacy_bus = False
        self.assertIs(control_features(self.rd)["follow"], False)
        self.assertIs(control_features(self.rd)["chorale"], False)
        self.rd.legacy_bus = True
        # control.48 及以前：接口 43，没有这个字段，两项都没有（和原来一样）
        self.rd.hello.set({"api_version": 43})
        self.rd.bus.set({"mode": "motion"})
        none = {"autonomous": False, "laser_track": False, "follow": False, "chorale": False, "live_play": False}
        self.assertEqual(control_features(self.rd), none)
        # 接口版本再高也不按版本号猜
        self.rd.hello.set({"api_version": 68})
        self.assertEqual(control_features(self.rd), none)
        # 字段不是 True 就不算
        self.rd.bus.set({"mode": "motion", "control_features": {"laser_track": 1, "autonomous": "yes"}})
        self.assertEqual(control_features(self.rd), none)
        # control.66：上报 live_play（允许合唱 / 东张西望马上生效）；不是 True 不算
        self.rd.hello.set({"api_version": 73})
        self.rd.bus.set({"mode": "motion", "control_features": {"laser_track": True, "follow": True, "autonomous": True,
                                                                "live_play": True}})
        self.assertIs(control_features(self.rd)["live_play"], True)
        self.rd.bus.set({"mode": "motion", "control_features": {"laser_track": True, "autonomous": True, "live_play": 1}})
        self.assertIs(control_features(self.rd)["live_play"], False)
        self.rd.present = False
        self.assertFalse(any(control_features(self.rd).values()))

    def test_unprobed_daemon_has_no_control_features(self):
        self.rd.present = True
        self.rd.legacy_bus = None
        self.rd.hello.set({"api_version": 68})
        self.rd.bus.set({"mode": "motion", "control_features": {"laser_track": True, "autonomous": True}})
        self.assertEqual(control_features(self.rd), {"autonomous": False, "laser_track": False, "follow": False, "chorale": False, "live_play": False})

    def test_buffered_pre_command_state_cannot_confirm_relax(self):
        self.rd.legacy_bus = False
        now = time.monotonic()
        self.rd.estop.press("test", now)
        self.rd.estop.sent(now)
        state = {"t_ns": 1, "safety": {"torqued": False, "limp": False}}
        self.assertFalse(self.rd._estop_on_state(state))
        self.assertTrue(self.rd.estop.active)
