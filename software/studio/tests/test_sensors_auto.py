"""开机自动用上摄像头和 ToF（studio/sensors_auto.py）：按「认没认到摄像头 × 配置现在是什么」决定让小助手做什么。

用假的文件树（sysfs 里的 imx219 设备、robotd.toml、systemd 的单元文件）和假的小助手跑。
"""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "deps")]

from studio.log import Log  # noqa: E402
from studio.sensors_auto import OFF_NAME, SensorAuto, camera_present, media_source, tof_pending  # noqa: E402


class SensorAutoTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "root"
        self.state = Path(self.tmp.name) / "state"
        self.state.mkdir()
        self.log = Log(Path(self.tmp.name) / "logs", echo=False, background=False)
        self.calls = []
        self.reply = (True, "sensors_applied", {"exit": 0, "result": "sensors_applied"})
        self.helper_there = True
        self.updating = False

    def tearDown(self):
        self.tmp.cleanup()

    def duck(self, source="test", camera=False, tofd=True, tofd_enabled=False):
        (self.root / "etc/robot").mkdir(parents=True, exist_ok=True)
        text = "[bus]\nport = \"/dev/ttyS2\"\n" + (f"\n[media]\nsource = \"{source}\"\n" if source else "")
        (self.root / "etc/robot/robotd.toml").write_text(text, encoding="utf-8")
        driver = self.root / "sys/bus/i2c/drivers/imx219"
        driver.mkdir(parents=True, exist_ok=True)
        (driver / "bind").write_text("", encoding="utf-8")            # 驱动在、没接摄像头时目录里只有这些
        if camera:
            (driver / "4-0010").mkdir(exist_ok=True)
        elif (driver / "4-0010").exists():
            (driver / "4-0010").rmdir()
        units = self.root / "etc/systemd/system"
        (units / "multi-user.target.wants").mkdir(parents=True, exist_ok=True)
        if tofd:
            (units / "tofd.service").write_text("[Unit]\n", encoding="utf-8")
        if tofd_enabled:
            (units / "multi-user.target.wants/tofd.service").write_text("", encoding="utf-8")
            (self.root / "run/tofd").mkdir(parents=True, exist_ok=True)
            (self.root / "run/tofd/tof.sock").touch()

    def auto(self):
        def apply(by, camera, tof):
            self.calls.append((camera, tof))
            return self.reply
        def power(by, camera=None, tof=None):
            self.power_calls.append({k: v for k, v in (("camera", camera), ("tof", tof)) if v is not None})
            return self.power_reply
        if not hasattr(self, "power_calls"):
            self.power_calls, self.power_reply = [], (True, "sensors_powered", {"exit": 0})
        return SensorAuto(self.log, self.state, root=self.root, apply=apply, available=lambda: self.helper_there,
                          busy=lambda: self.updating, settle=0.2, power=power)

    # ---- 开关----
    async def test_turned_off_stays_off_on_boot_and_running_services_are_stopped_again(self):
        self.duck(source="test", camera=True, tofd=True, tofd_enabled=True)   # 认到了摄像头、ToF 也装了
        auto = self.auto()
        self.assertEqual(auto.power(), {"camera": True, "tof": True})
        result = await auto.set_power("camera", False, "测试")
        self.assertTrue(result["ok"], result)
        result = await auto.set_power("tof", False, "测试")
        self.assertEqual(result["power"], {"camera": False, "tof": False})
        self.power_calls.clear()
        fresh = self.auto()                                                  # Studio 重启（开机）
        self.assertEqual(fresh.power(), {"camera": False, "tof": False})     # 记住了
        await fresh.run("开机")
        self.assertEqual(self.calls, [])                                     # 不去切摄像头、不去开 ToF
        self.assertEqual(self.power_calls, [{"tof": False}])                 # ToF 服务又在跑：再关一次

    async def test_turning_on_again_starts_it_and_lets_the_boot_rules_run(self):
        self.duck(source="test", camera=True, tofd=True, tofd_enabled=True)
        auto = self.auto()
        await auto.set_power("camera", False, "测试")
        result = await auto.set_power("camera", True, "测试")
        self.assertEqual(result["power"], {"camera": True, "tof": True})
        self.assertEqual(self.power_calls, [{"camera": False}, {"camera": True}])
        self.assertEqual(self.calls, [("camera", False)])                    # 打开以后认到摄像头：切成真实画面

    async def test_a_failed_switch_is_not_remembered(self):
        self.duck()
        auto = self.auto()
        self.power_reply = (False, "tof_failed", {"exit": 5, "reason": "ToF 服务没关掉：xx"})
        result = await auto.set_power("tof", False, "测试")
        self.assertFalse(result["ok"])
        self.assertIn("没关掉", result["error"])
        self.assertEqual(auto.power(), {"camera": True, "tof": True})
        self.helper_there = False
        self.assertFalse((await auto.set_power("tof", False, "测试"))["ok"])
        self.helper_there, self.updating = True, True
        self.assertIn("更新", (await auto.set_power("tof", False, "测试"))["error"])
        self.assertFalse((await auto.set_power("lidar", False, "测试"))["ok"])

    async def test_camera_found_switches_test_picture_to_real(self):
        self.duck(source="test", camera=True, tofd_enabled=True)
        last = await self.auto().run("开机")
        self.assertEqual(self.calls, [("camera", False)])
        self.assertEqual((last["state"], last["source"], last["camera_present"]), ("ok", "camera", True))
        self.assertIn("已选择摄像头来源", last["note"])

    async def test_no_camera_puts_real_back_to_test_picture(self):
        self.duck(source="camera", camera=False, tofd_enabled=True)
        last = await self.auto().run("开机")
        self.assertEqual(self.calls, [("test", False)])
        self.assertEqual((last["state"], last["source"]), ("ok", "test"))
        self.assertIn("没认到摄像头", last["note"])

    async def test_matching_setup_touches_nothing(self):
        for source, camera in (("camera", True), ("test", False)):
            with self.subTest(source=source):
                self.calls.clear()
                self.duck(source=source, camera=camera, tofd_enabled=True)
                last = await self.auto().run("开机")
                self.assertEqual(self.calls, [])
                self.assertEqual((last["state"], last["note"]), ("ok", None))

    async def test_tof_is_enabled_once_even_without_a_camera(self):
        self.duck(source="test", camera=False, tofd_enabled=False)
        await self.auto().run("开机")
        self.assertEqual(self.calls, [(None, True)])

    async def test_installed_enabled_tofd_is_started_if_no_socket_appeared(self):
        self.duck(source="test", camera=False, tofd_enabled=True)
        (self.root / "run/tofd/tof.sock").unlink()
        await self.auto().run("开机")
        self.assertEqual(self.calls, [(None, True)])

    async def test_camera_and_tof_go_in_one_call(self):
        self.duck(source="test", camera=True, tofd_enabled=False)
        await self.auto().run("开机")
        self.assertEqual(self.calls, [("camera", True)])

    async def test_failed_tof_does_not_prevent_camera_startup(self):
        self.duck(source="test", camera=True)
        auto = self.auto()
        def apply(by, camera, tof):
            self.calls.append((camera, tof))
            return (False, "tof_failed", {}) if tof else self.reply
        auto.apply = apply
        last = await auto.run("开机")
        self.assertEqual(self.calls, [("camera", True), ("camera", False)])
        self.assertEqual((last["state"], last["source"]), ("ok", "camera"))

    async def test_boot_rechecks_for_a_late_camera_after_initial_fallback(self):
        self.duck(source="camera", camera=False, tofd_enabled=True)
        auto = self.auto()
        auto.settle = 0
        def apply(by, camera, tof):
            self.calls.append((camera, tof))
            self.duck(source=camera, camera=True, tofd_enabled=True)
            return self.reply
        auto.apply = apply
        last = await auto.run_on_boot("开机", late_settle=.1)
        self.assertEqual(self.calls, [("test", False), ("camera", False)])
        self.assertEqual(last["source"], "camera")

    async def test_ota_restart_waits_then_starts_installed_devices(self):
        self.duck(source="test", camera=True)
        auto = self.auto()
        self.updating = True
        work = asyncio.create_task(auto.run_on_boot("开机", retry_delay=.01))
        await asyncio.sleep(.025)
        self.assertEqual(auto.view()["state"], "busy")
        self.assertFalse(work.done())
        self.assertEqual(self.calls, [])
        self.updating = False
        self.assertEqual((await asyncio.wait_for(work, 1))["source"], "camera")
        self.assertEqual(self.calls, [("camera", True)])

    async def test_boot_retries_if_helper_claims_update_after_local_check(self):
        self.duck(source="test", camera=True)
        auto = self.auto()
        results = iter([(False, "busy", {}), (False, "native_update_active", {}), self.reply])
        def apply(by, camera, tof):
            self.calls.append((camera, tof))
            return next(results)
        auto.apply = apply
        self.assertEqual((await auto.run_on_boot("开机", retry_delay=.01))["source"], "camera")
        self.assertEqual(self.calls, [("camera", True)] * 3)

    async def test_shutdown_cancels_deferred_start_without_touching_hardware(self):
        self.duck(source="test", camera=True)
        self.updating = True
        auto = self.auto()
        work = asyncio.create_task(auto.run_on_boot("开机"))
        await asyncio.sleep(.01)
        self.assertEqual(auto.view()["state"], "busy")
        work.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await work
        self.assertEqual(self.calls, [])

    async def test_absent_optional_devices_finish_even_during_update(self):
        self.duck(source="test", camera=False, tofd=False)
        self.updating = True
        auto = self.auto()
        auto.settle = 0
        result = await asyncio.wait_for(auto.run_on_boot("开机", late_settle=.02), 1)
        self.assertFalse(result["camera_present"])
        self.assertEqual(self.calls, [])

    async def test_duck_without_tofd_installed_is_not_asked_to_enable_it(self):
        self.duck(source="test", camera=False, tofd=False)
        await self.auto().run("开机")
        self.assertEqual(self.calls, [])

    async def test_camera_that_is_slow_to_appear_is_still_found(self):
        self.duck(source="test", camera=False, tofd_enabled=True)
        auto = self.auto()
        auto.settle = 3.0
        task = asyncio.create_task(auto.run("开机"))
        await asyncio.sleep(0.7)
        (self.root / "sys/bus/i2c/drivers/imx219/4-0010").mkdir()
        await asyncio.wait_for(task, 5)
        self.assertEqual(self.calls, [("camera", False)])

    async def test_video_that_cannot_start_says_so_and_keeps_the_test_picture(self):
        self.duck(source="test", camera=True, tofd_enabled=True)
        self.reply = (False, "camera_unstable", {"exit": 5, "result": "camera_unstable", "camera": "reverted"})
        last = await self.auto().run("开机")
        self.assertEqual((last["state"], last["source"]), ("failed", "test"))
        self.assertIn("已退回测试画面", last["note"])

    async def test_unreadable_media_config_leaves_the_camera_alone(self):
        self.duck(source=None, camera=True, tofd_enabled=True)
        last = await self.auto().run("开机")
        self.assertEqual(self.calls, [])
        self.assertEqual(last["state"], "ok")

    async def test_off_file_disables_everything(self):
        self.duck(source="test", camera=True)
        (self.state / OFF_NAME).write_text("", encoding="utf-8")
        last = await self.auto().run("开机")
        self.assertEqual((self.calls, last["state"]), ([], "off"))

    async def test_without_the_helper_or_during_an_update_nothing_is_changed(self):
        self.duck(source="test", camera=True)
        self.helper_there = False
        self.assertEqual((await self.auto().run("开机"))["state"], "unavailable")
        self.helper_there, self.updating = True, True
        self.assertEqual((await self.auto().run("开机"))["state"], "busy")
        self.assertEqual(self.calls, [])

    def test_readers(self):
        self.duck(source="camera", camera=True, tofd_enabled=False)
        self.assertTrue(camera_present(self.root))
        self.assertEqual(media_source(self.root), "camera")
        self.assertTrue(tof_pending(self.root))
        self.assertFalse(camera_present(Path(self.tmp.name) / "nowhere"))
        self.assertIsNone(media_source(Path(self.tmp.name) / "nowhere"))
        self.assertFalse(tof_pending(Path(self.tmp.name) / "nowhere"))


if __name__ == "__main__":
    unittest.main()
