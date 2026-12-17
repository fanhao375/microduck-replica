"""root 小助手的 follow-set：跟随开关 = 主程序配置里的 [follow] enabled（官方 0.23 的跟随没有开关指令）。

要核对的：打开只在主程序自己报「能跟随」时写；关掉把那一段整段删掉、文件逐字节回到打开之前
（配套驱动「恢复旧的」要求配置没被改过，老版本主程序也不认 [follow]）；用户自己写了别的 [follow] 设置不动；
跟主程序抢同一把配置锁时不写；软件更新 / 配套驱动事务进行中不写。

    py -3.13 -I -m unittest tests.test_helper_follow
"""
import json
import shutil
import tempfile
import tomllib
import unittest
from unittest import mock

from tests.test_helper_bus import H, FakeCtx, World

# 公版 1104 卡上 /etc/robot/feetech-ft5/robotd.toml 的写法（删短了）
CONFIG = '''["bus"]
"port" = "/dev/ttyS2"
"protocol" = "feetech"

["policy"]
"walk" = "/opt/robot/feetech-ft5-r5/models/x/policy.onnx"

["pad"]
"a" = "ground_pick"
'''


class FollowSetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="helper-follow-")
        self.w = World(self.tmp)
        self.cfg = self.w.path(H.IMU_CONFIG)
        self.cfg.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.write_bytes((CONFIG).encode("utf-8"))
        self.features = {"laser_track": True, "follow": True, "autonomous": False}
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

    def call(self, args):
        ctx = FakeCtx(self.w, json.dumps(args).encode())
        code = H.run(["microduck-helper", "follow-set"], ctx)
        lines = [json.loads(x) for x in ctx.stdout.buf.getvalue().decode("utf-8").splitlines() if x.strip()]
        return code, lines[-1]["detail"]

    def test_on_then_off_restores_exact_bytes(self):
        code, done = self.call({"by": "测试", "on": True})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertEqual((done["enabled"], done["changed"]), (True, True))
        text = self.cfg.read_bytes().decode("utf-8")
        self.assertEqual(tomllib.loads(text)["follow"], {"enabled": True})
        self.assertTrue(text.startswith(CONFIG))
        # 再开一次：不改
        code, done = self.call({"by": "测试", "on": True})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False))
        # 关掉：逐字节回到打开之前
        code, done = self.call({"by": "测试", "on": False})
        self.assertEqual((code, done["enabled"], done["changed"]), (H.EXIT_OK, False, True))
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))
        # 再关一次：没有这一段，不改
        code, done = self.call({"by": "测试", "on": False})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False))
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_off_removes_a_reformatted_section_too(self):
        # 主程序自己改配置时可能把这一段重新排版（带引号、挪到中间）：照样整段删掉，其余不动
        text = CONFIG.replace('["pad"]', '["follow"]\n"enabled" = true\n\n["pad"]')
        self.cfg.write_bytes((text).encode("utf-8"))
        code, done = self.call({"by": "测试", "on": False})
        self.assertEqual(code, H.EXIT_OK, done)
        after = tomllib.loads(self.cfg.read_bytes().decode("utf-8"))
        self.assertNotIn("follow", after)
        self.assertEqual(after, tomllib.loads(CONFIG))

    def test_on_flips_an_existing_disabled_section_in_place(self):
        text = CONFIG + '\n[follow]\nenabled = false\n'
        self.cfg.write_bytes((text).encode("utf-8"))
        code, done = self.call({"by": "测试", "on": True})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertEqual(tomllib.loads(self.cfg.read_bytes().decode("utf-8"))["follow"], {"enabled": True})

    def test_custom_follow_settings_are_left_alone(self):
        # 「玩法」页管的项（target / walk / 距离 / 速度）之外的设置算手写的，不动（target 归玩法页管）
        text = CONFIG + '\n[follow]\nenabled = false\nk_dist = 2.0\n'
        self.cfg.write_bytes((text).encode("utf-8"))
        for on in (True, False):
            code, done = self.call({"by": "测试", "on": on})
            self.assertEqual((code, done["result"]), (H.EXIT_STATE, "follow_customized"))
            self.assertEqual(self.cfg.read_bytes().decode("utf-8"), text)

    def test_on_needs_a_robotd_that_reports_follow(self):
        for features in (None, {"laser_track": True, "autonomous": False}, {"follow": False}):
            with self.subTest(features=features):
                self.features = features
                code, done = self.call({"by": "测试", "on": True})
                self.assertEqual((code, done["result"]), (H.EXIT_STATE, "follow_unsupported"))
                self.assertIn("配套驱动", done["reason"])
                self.assertEqual(self.cfg.read_bytes().decode("utf-8"), CONFIG)
        # 主程序读不到也不写
        self.w.robot.reachable = False
        self.features = {"follow": True}
        with mock.patch.object(self.w.robot, "rpc", side_effect=H.RpcError("down")):
            code, done = self.call({"by": "测试", "on": True})
        self.assertEqual((code, done["result"]), (H.EXIT_STATE, "robotd_unavailable"))
        self.assertEqual(self.cfg.read_bytes().decode("utf-8"), CONFIG)

    def test_off_works_without_robotd(self):
        self.cfg.write_bytes((CONFIG + '\n' + H.FOLLOW_MARK + '\n[follow]\nenabled = true\n').encode("utf-8"))
        with mock.patch.object(self.w.robot, "rpc", side_effect=H.RpcError("down")):
            code, done = self.call({"by": "测试", "on": False})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_waits_for_robotd_config_lock_then_gives_up_without_writing(self):
        self.w.locks.add(H.IMU_CONFIG_DIR + "/robotd.lock")
        code, done = self.call({"by": "测试", "on": True})
        self.assertEqual(code, H.EXIT_BUSY, done)
        self.assertEqual(self.cfg.read_bytes().decode("utf-8"), CONFIG)

    def test_bad_args_software_update_and_native_transaction(self):
        for args in ({"by": "x"}, {"by": "x", "on": 1}, {"by": "x", "on": True, "path": "/etc/passwd"}):
            self.assertEqual(self.call(args)[0], H.EXIT_ARGS, args)
        self.w.path(H.SOFTWARE_MARKER).parent.mkdir(parents=True, exist_ok=True)
        self.w.path(H.SOFTWARE_MARKER).write_text("1")
        self.assertEqual(self.call({"by": "x", "on": True})[0], H.EXIT_BUSY)
        self.w.path(H.SOFTWARE_MARKER).unlink()
        journal = self.w.path("/var/lib/microduck-helper/controller-update/journal.json")
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text(json.dumps({"schema": "microduck-controller-update/1", "active": True,
                                       "restore_pending": False, "cleanup_pending": False}))
        code, done = self.call({"by": "x", "on": True})
        self.assertEqual((code, done["result"]), (H.EXIT_STATE, "native_update_active"))
        self.assertEqual(self.cfg.read_bytes().decode("utf-8"), CONFIG)

    def test_rewrite_keeps_every_other_key(self):
        new = H.follow_rewrite(CONFIG, True)
        self.assertEqual({k: v for k, v in tomllib.loads(new).items() if k != "follow"}, tomllib.loads(CONFIG))
        self.assertIsNone(H.follow_rewrite(CONFIG, False))
        self.assertEqual(H.follow_rewrite(new, False), CONFIG)
        # 文件末尾没有换行也能逐字节回去（加的时候补的那个换行留着，内容不变）
        bare = CONFIG.rstrip("\n")
        self.assertEqual(H.follow_rewrite(H.follow_rewrite(bare, True), False), bare + "\n")


if __name__ == "__main__":
    unittest.main()
