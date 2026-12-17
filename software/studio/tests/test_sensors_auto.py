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
from studio.sensors_auto import (OFF_NAME, POWER_NAME, TOF_STARTING, SensorAuto, camera_present,  # noqa: E402
                                 media_source, tof_pending)

UNIT_LINKS = {"camera": ("mediad", "run/mediad/media.sock"), "tof": ("tofd", "run/tofd/tof.sock")}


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
        self.tof_fitted = True          # 假 tofd：True = 找到传感器；False = 一直没找到；"starting" = 一直在传固件
        self.probes = 0
        self.power_calls, self.power_reply = [], (True, "sensors_powered", {"exit": 0})

    def tearDown(self):
        self.tmp.cleanup()

    def running(self, kind, on):
        """和 systemctl enable|disable --now 一样：开机启动链接和服务端点一起有 / 一起没。"""
        unit, sock = UNIT_LINKS[kind]
        link = self.root / f"etc/systemd/system/multi-user.target.wants/{unit}.service"
        if on:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.write_text("", encoding="utf-8")
            (self.root / sock).parent.mkdir(parents=True, exist_ok=True)
            (self.root / sock).touch()
        else:
            for path in (link, self.root / sock):
                if path.exists():
                    path.unlink()

    def duck(self, source="test", camera=False, tofd=True, tofd_enabled=False, mediad=None):
        """mediad：None = 没装视频服务（只管视频来源，和以前一样）；True / False = 装了、在跑 / 停着。"""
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
            self.running("tof", True)
        if mediad is not None:
            (units / "mediad.service").write_text("[Unit]\n", encoding="utf-8")
            self.running("camera", mediad)

    def auto(self):
        def apply(by, camera, tof):
            self.calls.append((camera, tof))
            if tof and self.reply[0]:
                self.running("tof", True)
            return self.reply
        def power(by, camera=None, tof=None):
            asked = {k: v for k, v in (("camera", camera), ("tof", tof)) if v is not None}
            self.power_calls.append(asked)
            if self.power_reply[0]:
                for kind, on in asked.items():
                    self.running(kind, on)
            return self.power_reply
        async def probe():
            self.probes += 1
            if self.tof_fitted is True:
                return {"state": "ready", "connected": True, "sensor": "VL53L5CX"}
            return {"state": "unavailable", "connected": True, "sensor": None,
                    "reason": TOF_STARTING if self.tof_fitted == "starting" else "nothing answered at 0x52 on /dev/i2c-3"}
        return SensorAuto(self.log, self.state, root=self.root, apply=apply, available=lambda: self.helper_there,
                          busy=lambda: self.updating, settle=0.2, power=power, tof_probe=probe,
                          tof_scan=0.1, tof_scan_max=0.4, tof_poll=0.02)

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
        self.running("tof", True)                                            # 换过卡上的配置：ToF 服务又在跑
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

    async def test_no_camera_stops_the_video_service_without_remembering_it_as_off(self):
        # 升级上来的旧卡：没接摄像头、视频服务正跑着测试画面 → 开机这一次就停掉
        self.duck(source="test", camera=False, tofd=False, mediad=True)
        auto = self.auto()
        last = await auto.run("开机")
        self.assertEqual((self.calls, self.power_calls), ([], [{"camera": False}]))
        self.assertEqual((last["state"], last["camera_present"]), ("ok", False))
        self.assertIn("没扫到摄像头", last["note"])
        self.assertEqual(auto.missing(), {"camera": True, "tof": False})
        self.assertEqual(auto.power(), {"camera": True, "tof": True})
        self.assertFalse((self.state / POWER_NAME).exists())                # 不是你关的：不记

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

    async def test_boot_rechecks_for_a_late_camera_and_turns_it_back_on(self):
        self.duck(source="test", camera=False, tofd_enabled=True, mediad=True)
        auto = self.auto()
        auto.settle = 0
        async def plug_in():
            await asyncio.sleep(.1)
            (self.root / "sys/bus/i2c/drivers/imx219/4-0010").mkdir()
        late = asyncio.create_task(plug_in())
        last = await auto.run_on_boot("开机", late_settle=1)
        await late
        self.assertEqual(self.power_calls, [{"camera": False}, {"camera": True}])   # 先停，晚到认上了再开
        self.assertEqual(self.calls, [("camera", False)])                         # 再换成真实画面
        self.assertEqual((last["state"], last["source"], last["camera_present"]), ("ok", "camera", True))
        self.assertEqual(auto.missing(), {"camera": False, "tof": False})
        self.assertEqual(self.probes, 1)                                        # ToF 只在第一遍扫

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

    # ---- 开机先扫，扫得到就开，扫不到就关----
    async def test_camera_found_or_not_x_switched_on_or_off_x_service_running_or_not(self):
        cases = {
            # (认到, 你关的, 服务在跑): (开关服务的调用, 没扫到?)
            (True, False, True): ([], False),
            (True, False, False): ([{"camera": True}], False),
            (False, False, True): ([{"camera": False}], True),
            (False, False, False): ([], True),
            (True, True, True): ([{"camera": False}], False),     # 你关的又在跑：再关一次，不扫
            (True, True, False): ([], False),
            (False, True, True): ([{"camera": False}], False),
            (False, True, False): ([], False),
        }
        for (present, off, up), (power_calls, missing) in cases.items():
            with self.subTest(present=present, off=off, up=up):
                self.calls, self.power_calls = [], []
                (self.state / POWER_NAME).unlink(missing_ok=True)
                self.duck(source="camera", camera=present, tofd=False, mediad=up)
                if off:
                    (self.state / POWER_NAME).write_text('{"camera": false, "tof": true}', encoding="utf-8")
                auto = self.auto()
                last = await auto.run("开机")
                self.assertEqual(self.power_calls, power_calls)
                self.assertEqual(self.calls, [])
                self.assertEqual(auto.missing()["camera"], missing)
                self.assertEqual(last["camera_present"], None if off else present)
                saved = (self.state / POWER_NAME).read_text(encoding="utf-8") if off else None
                self.assertEqual((self.state / POWER_NAME).exists(), off)       # 没扫到不写开关文件
                if off:
                    self.assertIn('"camera": false', saved)

    async def test_tof_with_frames_stays_on(self):
        self.duck(source="test", camera=False, tofd_enabled=True)
        auto = self.auto()
        last = await auto.run("开机")
        self.assertEqual((self.calls, self.power_calls, last["state"]), ([], [], "ok"))
        self.assertGreaterEqual(self.probes, 1)
        self.assertEqual(auto.missing(), {"camera": False, "tof": False})

    async def test_tof_never_found_is_stopped_but_not_remembered_as_off(self):
        self.duck(source="test", camera=False, tofd_enabled=False)
        self.tof_fitted = False
        auto = self.auto()
        last = await auto.run("开机")
        self.assertEqual(self.calls, [(None, True)])                         # 先把 tofd 启动起来扫
        self.assertEqual(self.power_calls, [{"tof": False}])                 # 没扫到：停掉、开机不启动
        self.assertEqual(last["state"], "ok")
        self.assertEqual(auto.missing(), {"camera": False, "tof": True})
        self.assertFalse((self.state / POWER_NAME).exists())
        self.assertTrue(tof_pending(self.root))                    # 下次开机 tofd 还会被启动来扫
        self.calls, self.power_calls, self.tof_fitted = [], [], True         # 接上了，重启
        fresh = self.auto()
        await fresh.run("开机")
        self.assertEqual((self.calls, self.power_calls), ([(None, True)], []))
        self.assertEqual(fresh.missing()["tof"], False)

    async def test_tof_still_uploading_firmware_gets_the_longer_wait(self):
        self.duck(source="test", camera=False, tofd_enabled=True)
        self.tof_fitted = "starting"
        auto = self.auto()
        async def finish_upload():
            await asyncio.sleep(.2)                                           # 过了 tof_scan（0.1），没过 tof_scan_max（0.4）
            self.tof_fitted = True
        upload = asyncio.create_task(finish_upload())
        await auto.run("开机")
        await upload
        self.assertEqual((self.power_calls, auto.missing()["tof"]), ([], False))

    async def test_tof_switched_off_is_not_scanned(self):
        self.duck(source="test", camera=False, tofd_enabled=False)
        (self.state / POWER_NAME).write_text('{"camera": true, "tof": false}', encoding="utf-8")
        auto = self.auto()
        await auto.run("开机")
        self.assertEqual((self.calls, self.power_calls, self.probes), ([], [], 0))
        self.assertEqual(auto.missing()["tof"], False)

    async def test_open_after_not_found_scans_again(self):
        for fitted in (False, True):
            with self.subTest(fitted=fitted):
                self.calls, self.power_calls, self.tof_fitted = [], [], False
                self.duck(source="test", camera=False, tofd_enabled=False)
                auto = self.auto()
                await auto.run("开机")
                self.assertTrue(auto.missing()["tof"])
                self.power_calls, self.tof_fitted = [], fitted
                result = await auto.set_power("tof", True, "测试")
                if fitted:
                    self.assertEqual((result["ok"], self.power_calls), (True, [{"tof": True}]))
                    self.assertFalse(auto.missing()["tof"])
                else:
                    self.assertFalse(result["ok"])
                    self.assertIn("没扫到 ToF", result["error"])
                    self.assertEqual(self.power_calls, [{"tof": True}, {"tof": False}])
                    self.assertTrue(auto.missing()["tof"])
                    self.assertFalse((self.state / POWER_NAME).exists())
                (self.state / POWER_NAME).unlink(missing_ok=True)

    async def test_open_camera_after_not_found_scans_again(self):
        self.duck(source="test", camera=False, tofd=False, mediad=True)
        auto = self.auto()
        await auto.run("开机")
        self.assertTrue(auto.missing()["camera"])
        self.power_calls = []
        result = await auto.set_power("camera", True, "测试")
        self.assertFalse(result["ok"])
        self.assertIn("没扫到摄像头", result["error"])
        self.assertEqual((self.power_calls, self.calls), ([], []))           # 没扫到：服务本来就停着，不去开
        self.assertTrue(auto.missing()["camera"])
        self.duck(source="test", camera=True, tofd=False, mediad=False)      # 接好了（重启过驱动才认）
        result = await auto.set_power("camera", True, "测试")
        self.assertTrue(result["ok"])
        self.assertEqual((self.power_calls, self.calls), ([{"camera": True}], [("camera", False)]))
        self.assertFalse(auto.missing()["camera"])

    async def test_open_from_switched_off_without_the_device_becomes_not_found(self):
        self.duck(source="test", camera=False, tofd_enabled=False)
        self.tof_fitted = False
        (self.state / POWER_NAME).write_text('{"camera": true, "tof": false}', encoding="utf-8")
        auto = self.auto()
        result = await auto.set_power("tof", True, "测试")
        self.assertFalse(result["ok"])
        self.assertEqual(auto.power(), {"camera": True, "tof": True})        # 不再是你关的
        self.assertTrue(auto.missing()["tof"])                               # 是没扫到
        self.assertTrue(tof_pending(self.root))

    async def test_turning_off_a_not_found_device_makes_it_switched_off(self):
        self.duck(source="test", camera=False, tofd_enabled=True)
        self.tof_fitted = False
        auto = self.auto()
        await auto.run("开机")
        self.assertTrue((await auto.set_power("tof", False, "测试"))["ok"])
        self.assertEqual((auto.power()["tof"], auto.missing()["tof"]), (False, False))

    async def test_not_found_waits_for_update_and_helper_like_before(self):
        self.duck(source="test", camera=False, tofd_enabled=True, mediad=True)
        self.tof_fitted = False
        self.helper_there = False
        auto = self.auto()
        self.assertEqual((await auto.run("开机"))["state"], "unavailable")
        self.helper_there, self.updating = True, True
        self.assertEqual((await auto.run("开机"))["state"], "busy")
        self.assertEqual((self.calls, self.power_calls, self.probes), ([], [], 0))
        self.assertEqual(auto.missing(), {"camera": False, "tof": False})
        self.updating = False
        replies = iter([(False, "busy", {}), (True, "sensors_powered", {})])
        def power(by, **kw):
            self.power_calls.append(kw)
            return next(replies)
        auto.power_apply = power
        last = await auto.run_on_boot("开机", late_settle=0, retry_delay=.01)
        self.assertEqual(last["state"], "ok")
        self.assertEqual(self.power_calls, [{"camera": False, "tof": False}] * 2)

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
