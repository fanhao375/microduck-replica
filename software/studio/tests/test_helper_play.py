"""root 小助手的 play-set：「玩法」页的设置写进主程序配置。

要核对的：只写跟默认不一样的项；一段全回到默认就整段删掉、文件逐字节回到改之前（几段叠在一起时删一段不碰别的段，
跟随 / 合唱老开关写的段也一样）；[audio] 卡上本来就有，greet 只插一行、删时只删那两行；手写的设置不动；范围 / 类型
不对不写；非默认值要主程序报了对应能力（[idle] 要 control.66 报的 quiet_defaults）；回到默认不挡；
跟主程序抢配置锁、软件更新 / 配套驱动事务进行中都不写。

    py -3.13 -I -m unittest tests.test_helper_play
"""
import json
import shutil
import tempfile
import tomllib
import unittest
from unittest import mock

from tests.test_helper_bus import H, FakeCtx, World

# 复刻卡上的写法（删短了，键带引号、[audio] 原样）
CONFIG = '''["bus"]
"port" = "/dev/ttyS2"
"protocol" = "feetech"

["pad"]
"a" = "ground_pick"

["audio"]
"enabled" = true
"device" = "plughw:aic3104"
"bank" = "/var/lib/robot/sounds"
'''

FEATURES64 = {"laser_track": True, "follow": True, "autonomous": True, "quiet_defaults": True,
              "skill_feetech_p": True}


class PlaySetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="helper-play-")
        self.w = World(self.tmp)
        self.cfg = self.w.path(H.IMU_CONFIG)
        self.cfg.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.write_bytes(CONFIG.encode("utf-8"))
        self.features = dict(FEATURES64)
        real = self.w.robot.rpc

        def rpc(method, params=None):
            if method == "robot.busStatus":
                bus = dict(real(method, params) or {})
                if self.features is not None:
                    bus["control_features"] = self.features
                return bus
            return real(method, params)
        patch = mock.patch.object(self.w.robot, "rpc", side_effect=rpc)
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, args, verb="play-set"):
        ctx = FakeCtx(self.w, json.dumps(args).encode())
        code = H.run(["microduck-helper", verb], ctx)
        lines = [json.loads(x) for x in ctx.stdout.buf.getvalue().decode("utf-8").splitlines() if x.strip()]
        return code, lines[-1]["detail"]

    def text(self):
        return self.cfg.read_bytes().decode("utf-8")

    def test_every_section_round_trips_to_the_exact_bytes(self):
        cases = {
            "follow": {"enabled": True, "target": "person", "walk": False, "duck_stop_m": 0.3,
                       "person_stop_m": 0.5, "vx_max": 0.1},
            "laser": {"walk": False, "stop_m": 0.4, "vx_max": 0.15},
            "autonomous": {"pad_idle_s": 60},
            "chorale": {"accept": True},
            "idle": {"enabled": True, "after_s": 5},
            "audio": {"greet": False},
        }
        for section, values in cases.items():
            code, done = self.call({"by": "测试", "section": section, "values": values})
            self.assertEqual(code, H.EXIT_OK, (section, done))
            self.assertTrue(done["changed"])
        data = tomllib.loads(self.text())
        self.assertEqual(data["follow"]["target"], "person")
        self.assertEqual(data["autonomous"], {"pad_idle_s": 60.0})
        self.assertEqual(data["idle"], {"enabled": True, "after_s": 5.0})
        self.assertEqual(data["audio"], {"enabled": True, "device": "plughw:aic3104",
                                         "bank": "/var/lib/robot/sounds", "greet": False})
        self.assertTrue(self.text().startswith(CONFIG.split('["audio"]')[0]))
        # 一段一段恢复默认，顺序跟写的时候不一样：每段只删自己
        for section in ("idle", "follow", "audio", "laser", "chorale", "autonomous"):
            code, done = self.call({"by": "测试", "section": section, "values": {}})
            self.assertEqual((code, done["changed"]), (H.EXIT_OK, True), (section, done))
            self.assertNotIn(section, tomllib.loads(self.text()) if section != "audio" else {})
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))
        # 再恢复一次：不改
        code, done = self.call({"by": "测试", "section": "idle", "values": {}})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False))

    def test_only_non_default_values_are_written(self):
        code, done = self.call({"by": "测试", "section": "follow",
                                "values": {"enabled": False, "target": "any", "walk": True, "vx_max": 0.2}})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False), done)
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))
        self.assertEqual(done["values"]["target"], "any")
        code, done = self.call({"by": "测试", "section": "follow", "values": {"walk": False, "vx_max": 0.2}})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertEqual(tomllib.loads(self.text())["follow"], {"walk": False})

    def test_follow_switch_keeps_play_settings_and_play_keeps_the_switch(self):
        self.call({"by": "测试", "section": "follow", "values": {"target": "duck"}})
        self.assertEqual(self.call({"by": "测试", "on": True}, "follow-set")[0], H.EXIT_OK)
        self.assertEqual(tomllib.loads(self.text())["follow"], {"enabled": True, "target": "duck"})
        self.assertEqual(self.call({"by": "测试", "on": False}, "follow-set")[0], H.EXIT_OK)
        self.assertEqual(tomllib.loads(self.text())["follow"], {"target": "duck"})
        self.call({"by": "测试", "section": "follow", "values": {}})
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_legacy_switch_blocks_stacked_come_off_independently(self):
        self.assertEqual(self.call({"by": "测试", "on": True}, "follow-set")[0], H.EXIT_OK)
        self.assertEqual(self.call({"by": "测试", "on": True}, "chorale-set")[0], H.EXIT_OK)
        self.assertEqual(self.call({"by": "测试", "section": "idle", "values": {"enabled": True}})[0], H.EXIT_OK)
        self.assertEqual(self.call({"by": "测试", "on": False}, "chorale-set")[0], H.EXIT_OK)
        data = tomllib.loads(self.text())
        self.assertEqual((data["follow"], data["idle"]), ({"enabled": True}, {"enabled": True}))
        self.assertIn(H.FOLLOW_MARK, self.text())
        self.assertEqual(self.call({"by": "测试", "on": False}, "follow-set")[0], H.EXIT_OK)
        self.assertEqual(self.call({"by": "测试", "section": "idle", "values": {}})[0], H.EXIT_OK)
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_hand_written_settings_are_left_alone(self):
        for section, extra, values in (
                ("follow", '\n[follow]\nk_dist = 2.0\n', {"walk": False}),
                ("idle", '\n[idle]\nglance_yaw = 0.3\n', {"enabled": True}),
                ("laser", '\n[laser]\nenabled = true\n', {"walk": False})):
            with self.subTest(section=section):
                text = CONFIG + extra
                self.cfg.write_bytes(text.encode("utf-8"))
                for v in (values, {}):
                    code, done = self.call({"by": "测试", "section": section, "values": v})
                    self.assertEqual((code, done["result"]), (H.EXIT_STATE, section + "_customized"))
                    self.assertEqual(self.text(), text)
        # [audio] 里手写的 greet（没有标记行）不动
        text = CONFIG + '"greet" = false\n'
        self.cfg.write_bytes(text.encode("utf-8"))
        code, done = self.call({"by": "测试", "section": "audio", "values": {"greet": True}})
        self.assertEqual((code, done["result"]), (H.EXIT_STATE, "audio_customized"))
        self.assertEqual(self.text(), text)

    def test_greet_is_one_marked_line_under_the_audio_header(self):
        code, _ = self.call({"by": "测试", "section": "audio", "values": {"greet": False}})
        self.assertEqual(code, H.EXIT_OK)
        lines = self.text().splitlines()
        i = lines.index('["audio"]')
        self.assertEqual(lines[i + 1:i + 3], [H.PLAY_LINE_MARK, "greet = false"])
        self.assertEqual(self.call({"by": "测试", "section": "audio", "values": {"greet": True}})[0], H.EXIT_OK)
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_bad_values_and_ranges_are_refused_without_writing(self):
        for args in ({"by": "x", "section": "nope", "values": {}},
                     {"by": "x", "section": "follow"},
                     {"by": "x", "section": "follow", "values": {"enabled": 1}},
                     {"by": "x", "section": "follow", "values": {"target": "cat"}},
                     {"by": "x", "section": "follow", "values": {"k_dist": 2.0}},
                     {"by": "x", "section": "laser", "values": {"enabled": True}},
                     {"by": "x", "section": "laser", "values": {"vx_max": 0.4}},
                     {"by": "x", "section": "autonomous", "values": {"pad_idle_s": 1}},
                     {"by": "x", "section": "idle", "values": {"after_s": float("nan")}},
                     {"by": "x", "section": "idle", "values": {"after_s": True}},
                     {"by": "x", "section": "idle", "values": {}, "path": "/etc/passwd"}):
            with self.subTest(args=args):
                code, done = self.call(args)
                self.assertEqual(code, H.EXIT_ARGS, done)
                self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_non_default_values_need_the_driver_feature_but_defaults_do_not(self):
        self.features = {"laser_track": True, "follow": True, "autonomous": True}      # control.62：没有 quiet_defaults
        code, done = self.call({"by": "测试", "section": "idle", "values": {"enabled": True}})
        self.assertEqual((code, done["result"]), (H.EXIT_STATE, "play_unsupported"))
        self.assertIn("配套驱动", done["reason"])
        # greet：control.49 起就认，不挡
        self.assertEqual(self.call({"by": "测试", "section": "audio", "values": {"greet": False}})[0], H.EXIT_OK)
        # 回到默认：主程序连不上也照样删
        self.cfg.write_bytes((CONFIG + '\n' + H.PLAY_MARK + '\n[idle]\nenabled = true\n').encode("utf-8"))
        with mock.patch.object(self.w.robot, "rpc", side_effect=H.RpcError("down")):
            code, done = self.call({"by": "测试", "section": "idle", "values": {}})
            self.assertEqual(code, H.EXIT_OK, done)
            code, done = self.call({"by": "测试", "section": "laser", "values": {"walk": False}})
            self.assertEqual((code, done["result"]), (H.EXIT_STATE, "robotd_unavailable"))
        self.assertNotIn("idle", tomllib.loads(self.text()))

    # ---- 激光颜色 / 摄像头曝光上限 ----
    def test_camera_ae_is_written_as_integers_and_comes_off_cleanly(self):
        self.features = {**FEATURES64, "live_play": True, "laser_color": True, "camera_ae": True}
        code, done = self.call({"by": "测试", "section": "camera_ae", "values": {"max_exposure_lines": 1760, "max_digital_gain": 16}})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertIn("max_exposure_lines = 1760\n", self.text())
        self.assertEqual(tomllib.loads(self.text())["camera_ae"], {"max_exposure_lines": 1760})
        for bad in (1760.0, 1700.5, 2000, 599, True):
            with self.subTest(bad=bad):
                self.assertEqual(self.call({"by": "x", "section": "camera_ae", "values": {"max_exposure_lines": bad}})[0], H.EXIT_ARGS)
        code, done = self.call({"by": "测试", "section": "camera_ae", "values": {}})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_laser_colour_needs_laser_color_and_stop_default_is_012(self):
        self.features = dict(FEATURES64)            # laser_track but no laser_color
        code, done = self.call({"by": "x", "section": "laser", "values": {"color": "green"}})
        self.assertEqual((code, done["result"]), (H.EXIT_STATE, "play_unsupported"))
        self.assertIn("color", done["reason"])
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))
        # 0.12 is now the default: not written
        code, done = self.call({"by": "x", "section": "laser", "values": {"stop_m": 0.12, "color": "red"}})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False), done)
        self.features = {**FEATURES64, "laser_color": True}
        code, done = self.call({"by": "x", "section": "laser", "values": {"color": "any", "stop_m": 0.25}})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertEqual(tomllib.loads(self.text())["laser"], {"stop_m": 0.25, "color": "any"})

    def test_busy_states_do_not_write(self):
        self.w.locks.add(H.IMU_CONFIG_DIR + "/robotd.lock")
        code, _ = self.call({"by": "测试", "section": "idle", "values": {"enabled": True}})
        self.assertEqual(code, H.EXIT_BUSY)
        self.w.locks.discard(H.IMU_CONFIG_DIR + "/robotd.lock")
        self.w.path(H.SOFTWARE_MARKER).parent.mkdir(parents=True, exist_ok=True)
        self.w.path(H.SOFTWARE_MARKER).write_text("1")
        self.assertEqual(self.call({"by": "x", "section": "idle", "values": {"enabled": True}})[0], H.EXIT_BUSY)
        self.w.path(H.SOFTWARE_MARKER).unlink()
        journal = self.w.path("/var/lib/microduck-helper/controller-update/journal.json")
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text(json.dumps({"schema": "microduck-controller-update/1", "active": True,
                                       "restore_pending": False, "cleanup_pending": False}))
        code, done = self.call({"by": "x", "section": "idle", "values": {"enabled": True}})
        self.assertEqual((code, done["result"]), (H.EXIT_STATE, "native_update_active"))
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))
        self.assertIn("play-set", H.VERBS)


if __name__ == "__main__":
    unittest.main()
