"""root 小助手的 chorale-set：「允许合唱」= 主程序配置里的 [chorale] accept（官方 0.23：主程序只在启动时读这一项）。

要核对的：打开只在现在跑着的主程序是带合唱的配套驱动（control.62 起，报自主模式）时写；关掉把那一段整段删掉、
文件逐字节回到打开之前（配套驱动「恢复旧的」要求配置没被改过）；用户自己写了别的 [chorale] 设置不动；
跟主程序抢同一把配置锁时不写；软件更新 / 配套驱动事务进行中不写；和跟随开关共用的改写逻辑互不影响。

    py -3.13 -I -m unittest tests.test_helper_chorale
"""
import json
import shutil
import tempfile
import tomllib
import unittest
from unittest import mock

from tests.test_helper_bus import H, FakeCtx, World

# 公版 1104 卡上 /etc/robot/feetech-ft5/robotd.toml 的写法（删短了，[audio] 原样）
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


class ChoraleSetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="helper-chorale-")
        self.w = World(self.tmp)
        self.cfg = self.w.path(H.IMU_CONFIG)
        self.cfg.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.write_bytes(CONFIG.encode("utf-8"))
        self.features = {"laser_track": True, "follow": True, "autonomous": True}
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

    def call(self, args, verb="chorale-set"):
        ctx = FakeCtx(self.w, json.dumps(args).encode())
        code = H.run(["microduck-helper", verb], ctx)
        lines = [json.loads(x) for x in ctx.stdout.buf.getvalue().decode("utf-8").splitlines() if x.strip()]
        return code, lines[-1]["detail"]

    def test_on_then_off_restores_exact_bytes_and_says_restart(self):
        code, done = self.call({"by": "测试", "on": True})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertEqual((done["accept"], done["changed"]), (True, True))
        self.assertIn("重启鸭子", done["reason"])
        text = self.cfg.read_bytes().decode("utf-8")
        self.assertEqual(tomllib.loads(text)["chorale"], {"accept": True})
        self.assertTrue(text.startswith(CONFIG))
        self.assertIn(H.CHORALE_MARK, text)
        code, done = self.call({"by": "测试", "on": True})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False))
        code, done = self.call({"by": "测试", "on": False})
        self.assertEqual((code, done["accept"], done["changed"]), (H.EXIT_OK, False, True))
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))
        code, done = self.call({"by": "测试", "on": False})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False))
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_follow_and_chorale_blocks_coexist_and_come_off_independently(self):
        self.assertEqual(self.call({"by": "测试", "on": True}, "follow-set")[0], H.EXIT_OK)
        self.assertEqual(self.call({"by": "测试", "on": True})[0], H.EXIT_OK)
        data = tomllib.loads(self.cfg.read_bytes().decode("utf-8"))
        self.assertEqual((data["follow"], data["chorale"]), ({"enabled": True}, {"accept": True}))
        # 先关跟随（不在末尾的那一段按段删）、再关合唱：回到最开始的样子
        self.assertEqual(self.call({"by": "测试", "on": False}, "follow-set")[0], H.EXIT_OK)
        self.assertEqual(tomllib.loads(self.cfg.read_bytes().decode("utf-8"))["chorale"], {"accept": True})
        self.assertEqual(self.call({"by": "测试", "on": False})[0], H.EXIT_OK)
        self.assertEqual(self.cfg.read_bytes(), CONFIG.encode("utf-8"))

    def test_custom_chorale_settings_are_left_alone(self):
        text = CONFIG + '\n[chorale]\naccept = false\npiece = 2\n'
        self.cfg.write_bytes(text.encode("utf-8"))
        for on in (True, False):
            code, done = self.call({"by": "测试", "on": on})
            self.assertEqual((code, done["result"]), (H.EXIT_STATE, "chorale_customized"))
            self.assertEqual(self.cfg.read_bytes().decode("utf-8"), text)

    def test_on_flips_an_existing_section_in_place(self):
        text = CONFIG + '\n[chorale]\naccept = false\n'
        self.cfg.write_bytes(text.encode("utf-8"))
        code, done = self.call({"by": "测试", "on": True})
        self.assertEqual(code, H.EXIT_OK, done)
        self.assertEqual(tomllib.loads(self.cfg.read_bytes().decode("utf-8"))["chorale"], {"accept": True})

    def test_on_needs_the_driver_that_ships_the_new_bluetooth(self):
        # control.61 及以前（不报自主模式）：蓝牙服务还是老的，听不见新信标
        for features in (None, {"laser_track": True, "follow": True, "autonomous": False}, {"autonomous": "yes"}):
            with self.subTest(features=features):
                self.features = features
                code, done = self.call({"by": "测试", "on": True})
                self.assertEqual((code, done["result"]), (H.EXIT_STATE, "chorale_unsupported"))
                self.assertIn("配套驱动", done["reason"])
                self.assertEqual(self.cfg.read_bytes().decode("utf-8"), CONFIG)
        self.features = {"autonomous": True}
        with mock.patch.object(self.w.robot, "rpc", side_effect=H.RpcError("down")):
            code, done = self.call({"by": "测试", "on": True})
        self.assertEqual((code, done["result"]), (H.EXIT_STATE, "robotd_unavailable"))
        self.assertEqual(self.cfg.read_bytes().decode("utf-8"), CONFIG)

    def test_off_works_without_robotd(self):
        self.cfg.write_bytes((CONFIG + '\n' + H.CHORALE_MARK + '\n[chorale]\naccept = true\n').encode("utf-8"))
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
        new = H.chorale_rewrite(CONFIG, True)
        self.assertEqual({k: v for k, v in tomllib.loads(new).items() if k != "chorale"}, tomllib.loads(CONFIG))
        self.assertIsNone(H.chorale_rewrite(CONFIG, False))
        self.assertEqual(H.chorale_rewrite(new, False), CONFIG)
        bare = CONFIG.rstrip("\n")
        self.assertEqual(H.chorale_rewrite(H.chorale_rewrite(bare, True), False), bare + "\n")
        self.assertIn("chorale-set", H.VERBS)


if __name__ == "__main__":
    unittest.main()
