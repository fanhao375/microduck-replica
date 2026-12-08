"""root 小助手的 pad-keys-set（2026.12.9 起）：「手柄 → 按键设置」写进 /etc/robot/feetech-ft5/pad-keys.json。

要核对的：写进去的是规整的 JSON（root:root 0644，padd 只读）；一样的内容不重写；config = null 删文件；Start / Select / Home
出现在键、组合、修饰键里任何一处都拒（主人的硬规矩，Studio 和 padd 也各拒一次）；格式不对拒；软件更新中不写；
文件是符号链接不写；不碰主程序配置。

    py -3.13 -I -m unittest tests.test_helper_pad_keys
"""
import json
import os
import shutil
import tempfile
import unittest

from studio import pad_keys as K
from tests.test_helper_bus import H, FakeCtx, World


class PadKeysSetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="helper-pad-keys-")
        self.w = World(self.tmp)
        self.cfg = self.w.path(H.IMU_CONFIG)
        self.cfg.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.write_bytes(b'["bus"]\n"protocol" = "feetech"\n')
        self.file = self.w.path(H.PAD_KEYS_FILE)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, args):
        ctx = FakeCtx(self.w, json.dumps(args).encode())
        code = H.run(["microduck-helper", "pad-keys-set"], ctx)
        lines = [json.loads(x) for x in ctx.stdout.buf.getvalue().decode("utf-8").splitlines() if x.strip()]
        return code, lines[-1]["detail"]

    def test_write_same_again_and_delete(self):
        self.assertIn("pad-keys-set", H.VERBS)
        cfg = K.factory()
        cfg["modifiers"] = ["lb"]
        cfg["keys"]["lb+south"] = "toggle:laser_track"
        code, done = self.call({"by": "测试", "config": cfg})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, True), done)
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8")), cfg)
        if os.name == "posix":
            self.assertEqual(self.file.stat().st_mode & 0o777, 0o644)
        before = self.cfg.read_bytes()
        code, done = self.call({"by": "测试", "config": cfg})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False))
        code, done = self.call({"by": "测试", "config": None})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, True))
        self.assertFalse(self.file.exists())
        code, done = self.call({"by": "测试", "config": None})
        self.assertEqual((code, done["changed"]), (H.EXIT_OK, False))
        self.assertEqual(self.cfg.read_bytes(), before, "主程序配置一个字节都不动")

    def test_locked_keys_and_bad_shapes_are_refused_untouched(self):
        for bad in ({"start": "do:yes"}, {"select": "sys:reboot"}, {"home": "do:yes"}, {"lb+select": "do:yes"}):
            cfg = K.factory()
            cfg["modifiers"] = ["lb"]
            cfg["keys"].update(bad)
            code, done = self.call({"by": "测试", "config": cfg})
            self.assertEqual((code, done["result"]), (H.EXIT_ARGS, "locked_key"), bad)
        cfg = K.factory()
        cfg["modifiers"] = ["start"]
        self.assertEqual(self.call({"by": "测试", "config": cfg})[1]["result"], "locked_key")
        for bad in ({"schema": "x"}, {**K.factory(), "extra": 1}, {**K.factory(), "keys": []}, "text", 5):
            code, done = self.call({"by": "测试", "config": bad})
            self.assertEqual(code, H.EXIT_ARGS, bad)
        code, done = self.call({"by": "测试", "config": K.factory(), "surprise": 1})
        self.assertEqual(code, H.EXIT_ARGS)
        self.assertFalse(self.file.exists())

    def test_not_during_a_software_update_and_never_through_a_symlink(self):
        marker = self.w.path(H.SOFTWARE_MARKER)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("x")
        code, done = self.call({"by": "测试", "config": K.factory()})
        self.assertEqual(code, H.EXIT_BUSY)
        marker.unlink()
        if os.name == "posix":
            target = self.w.path("/etc/passwd-like")
            target.write_text("keep")
            os.symlink(target, self.file)
            code, done = self.call({"by": "测试", "config": K.factory()})
            self.assertEqual((code, done["result"]), (H.EXIT_STATE, "unsafe_config"))
            self.assertEqual(target.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
