"""「手柄 → 按键设置」后端（studio/pad_keys.py）。

- 校验和 padd 的 keymap.rs 同一套规则（同样的例子，padd 那边是 Rust 单元测试）；Start / Select 锁死；R3 留给语音（Studio 比 padd 严）。
- 一个功能放几个键：padd 回执 features 有 multi_key（control.69 起）才让存。
- 出厂设置 = 以前的手柄 + 十字左倒立 / L3 跳跃（R3 空着），和 padd、网页三处一样（网页那份 tests/pad_keys_ui_unit.mjs 核对）。
- view()：padd 的回执在不在（不在 = 配套驱动还不是 control.68 起的）、文件坏了怎么报。
- save()：交给小助手、等 padd 读到。
- padd 的开关请求：按序号只做一次、过时的不补做、照「玩法」页同一条路翻、叫一声 / 两声 / 疑问。

    py -3.13 -I -m unittest tests.test_pad_keys
"""
import asyncio
import json
import os
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from studio import pad_keys as K


def good():
    return K.factory()


class Validate(unittest.TestCase):
    def test_factory_is_todays_mapping_plus_three_motions(self):
        f = K.factory()
        self.assertEqual(K.validate(f), f)
        self.assertEqual(f["keys"]["dl"], "do:handstand")
        self.assertEqual(f["keys"]["l3"], "do:hop_stable")
        self.assertNotIn("r3", f["keys"])                       # R3 留给语音（duck-echo）
        self.assertEqual(len(f["keys"]), 13)
        for spec in ("r3", "lb+r3"):
            c = K.factory(); c["modifiers"] = ["lb"]; c["keys"][spec] = "do:yes"
            with self.assertRaisesRegex(K.PadKeysError, "语音键"):
                K.validate(c)
            with self.assertRaisesRegex(K.PadKeysError, "语音键"):
                K.validate(c, multi_key=True)
        self.assertEqual([l["key"] for l in K.catalog()["locked"]], ["start", "select", "r3"])
        self.assertEqual({k: f["keys"][k] for k in ("south", "west", "lb", "rb", "dd", "north", "east", "du", "dr", "rt", "lt")},
                         {"south": "do:ground_pick", "west": "do:roulade", "lb": "do:kick_left", "rb": "do:kick_right",
                          "dd": "do:sit_toggle", "north": "sys:head_mode", "east": "sys:body_mode", "du": "sys:walk_roller",
                          "dr": "sys:reboot", "rt": "sys:mouth_chirp", "lt": "sys:mouth_wheee"})
        self.assertEqual([f["sticks"][a]["use"] for a in K.AXES], ["walk_y", "walk_x", "walk_yaw", "none"])

    def test_same_as_padd_keymap_rs(self):
        """padd/src/feetech/keymap.rs 里的 FACTORY / KEYS / 功能名和这里一样（读源码对一遍，源码不在就跳过）。
        源码是公版 control.69 的 padd（官方仓库分支 own/runtime-0232-public-20261209，79e1cb80）。"""
        rs = Path(os.environ.get("MICRODUCK_CONTROL_SOURCE", Path(__file__).resolve().parents[3] / "microduck")) / "padd/src/feetech/keymap.rs"
        if not rs.exists():
            self.skipTest("padd 源码不在旁边")
        text = rs.read_text(encoding="utf-8")
        keys = re.search(r'pub const KEYS: \[&str; 14\] = \[(.*?)\];', text, re.S).group(1)
        self.assertEqual(re.findall(r'"([a-z0-9]+)"', keys), list(K.KEYS))
        for name in K.SYSTEM:
            self.assertIn(f'"{name}"', text)
        toggles = re.search(r'pub const TOGGLES: \[&str; 7\] = \[(.*?)\];', text, re.S).group(1)
        self.assertEqual(re.findall(r'"([a-z_]+)"', toggles), list(K.TOGGLES))
        studio = re.search(r'pub const STUDIO_TOGGLES: \[&str; 5\] = \[(.*?)\];', text, re.S).group(1)
        self.assertEqual(re.findall(r'"([a-z_]+)"', studio), list(K.STUDIO_TOGGLES))
        # 出厂多出来的两个键和这里一样，R3 空着
        for spec, function in (("dl", "handstand"), ("l3", "hop_stable")):
            self.assertIn(f'("{spec}", Function::Do("{function}".into()))', text)
        self.assertNotIn('("r3", Function::', text)
        # control.69：一个功能可以放在几个键上，回执 features 报 multi_key（Studio 见到它才不拦重复的）
        self.assertIn(f'"{K.MULTI_KEY_FEATURE}"', text)
        self.assertNotIn("放在了两个键上", text)

    def refused(self, cfg, pattern):
        with self.assertRaises(K.PadKeysError) as e:
            K.validate(cfg)
        self.assertRegex(str(e.exception), pattern)

    def test_locked_keys_anywhere(self):
        for spec in ("start", "select", "home", "lb+start", "select+south"):
            c = good(); c["modifiers"] = ["lb"]; c["keys"][spec] = "do:yes"
            self.refused(c, "锁定")
        c = good(); c["modifiers"] = ["select"]
        self.refused(c, "锁定")
        c = good(); c["modifiers"] = ["south"]
        self.refused(c, "修饰键")

    def test_rules(self):
        c = good(); c["keys"]["south"] = "do:kick_left"
        self.refused(c, "两个键")
        c = good(); c["keys"]["lb+south"] = "do:yes"
        self.refused(c, "没有设成修饰键")
        c = good(); c["modifiers"] = ["rb"]; c["keys"]["rb+south"] = "sys:slow"
        self.refused(c, "组合键")
        c = good(); c["modifiers"] = ["lt"]; c["keys"]["lt+south"] = "do:yes"
        self.refused(c, "修饰键")                       # LT 自己是「按着」的张嘴
        c = good(); c["modifiers"] = ["lt"]
        K.validate(c)                                   # 列了没组合用：照旧
        c = good(); c["keys"]["south"] = "do:Bad"
        self.refused(c, "动作名")
        c = good(); c["keys"]["south"] = "toggle:nuke"
        self.refused(c, "开关")
        c = good(); c["extra"] = 1
        self.refused(c, "不认识")
        c = good(); c["sticks"]["ly"]["use"] = "head_pitch"
        self.refused(c, "走路前后")
        c = good(); c["sticks"]["ry"]["use"] = "walk_x"
        self.refused(c, "两个摇杆轴")
        for field, value in (("scale", 0.0), ("scale", 1.5), ("deadzone", 0.6), ("invert", "yes"), ("use", "fly")):
            c = good(); c["sticks"]["lx"][field] = value
            with self.assertRaises(K.PadKeysError):
                K.validate(c)
        c = good(); c["modifiers"] = ["lb", "rb"]; c["keys"]["lb+rb"] = "toggle:laser_track"; c["keys"]["lb+south"] = "do:yes"
        K.validate(c)


class FakeHelper:
    def __init__(self, root, state_after=True):
        self.root, self.calls, self.state_after = Path(root), [], state_after
        self.features = None
        self.toggles = []

    def pad_keys_set(self, by, config):
        self.calls.append((by, config))
        p = self.root / "etc/robot/feetech-ft5/pad-keys.json"
        if config is None:
            p.unlink(missing_ok=True)
        else:
            p.write_text(json.dumps(config), encoding="utf-8")
        if self.state_after:
            write_state(self.root, config or K.factory(), "file" if config else "legacy", features=self.features)
        return True, "ok", {"exit": 0, "changed": True}

    def follow_set(self, by, on):
        self.toggles.append(("follow", on)); return True, "ok", {}

    def chorale_set(self, by, on):
        self.toggles.append(("chorale_accept", on)); return False, "busy", {"reason": "主程序正在改配置"}


FEATURES68 = ["keys", "combos", "toggles", "sticks", "key_test", "slow"]
FEATURES69 = FEATURES68 + ["multi_key"]


def write_state(root, cfg, source="file", error=None, features=None):
    p = Path(root) / "run/padd/pad-keys.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"schema": K.STATE_SCHEMA, "pid": 1, "path": K.FILE, "source": source, "error": error,
                             "key_test": False, "config": cfg, "features": features or FEATURES68}), encoding="utf-8")


class FakePlay:
    def __init__(self):
        self.sets = []
        self.switches = {"follow": False, "chorale_accept": True, "idle": False, "chorale": False}

    async def snapshot(self):
        return {"switches": self.switches, "sections": {"idle": {"values": {"enabled": False, "after_s": 4.0}},
                                                         "audio": {"values": {"greet": True}}}}

    async def set(self, section, values, by):
        self.sets.append((section, values)); return {"changed": True}


class Backend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pad-keys-")
        (Path(self.tmp) / "etc/robot/feetech-ft5").mkdir(parents=True)
        self.helper = FakeHelper(self.tmp)
        self.play = FakePlay()
        self.k = K.PadKeys(None, None, helper=self.helper, play=self.play, root=self.tmp)
        self.sounds = []

        async def rpc(method, params, timeout=2.0):
            if method == "robot.sound":
                self.sounds.append(params["tag"]); return {"accepted": True}
            if method == "robot.chorale":
                return {"accepted": True}
            raise AssertionError(method)
        self.k._rpc = rpc

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_unsupported_until_padd_reports(self):
        v = self.k.view()
        self.assertFalse(v["supported"])
        self.assertIn("control.69", v["why"])
        with self.assertRaises(K.PadKeysError):
            asyncio.run(self.k.save(K.factory(), "测试"))
        self.assertEqual(self.helper.calls, [])

    def test_save_waits_for_padd_and_reports_bad_files(self):
        write_state(self.tmp, K.factory(), "legacy")
        v = self.k.view()
        self.assertTrue(v["supported"])
        self.assertEqual(v["effective"]["source"], "legacy")
        cfg = K.factory(); cfg["keys"]["south"] = "toggle:follow"; del cfg["keys"]["east"]
        r = asyncio.run(self.k.save(cfg, "测试"))
        self.assertTrue(r["applied"])
        self.assertEqual(r["view"]["file"]["config"], cfg)
        with self.assertRaises(K.PadKeysError):
            asyncio.run(self.k.save({**cfg, "keys": {**cfg["keys"], "start": "do:yes"}}, "测试"))
        self.assertEqual(len(self.helper.calls), 1)
        # 卡上的文件被手改坏了：页面要看到原因；padd 报 fallback
        (Path(self.tmp) / "etc/robot/feetech-ft5/pad-keys.json").write_text('{"schema":"microduck-pad-keys/1","keys":{"select":"do:yes"},"sticks":{}}')
        write_state(self.tmp, K.factory(), "fallback", "select 是锁定的键")
        v = self.k.view()
        self.assertRegex(v["file"]["error"], "锁定")
        self.assertEqual(v["effective"]["source"], "fallback")

    def test_one_function_on_several_keys_needs_a_padd_that_lists_multi_key(self):
        """control.68 的 padd 见到一个功能放在两个键上的文件整份退回默认：回执 features 里没有 multi_key 就照旧不让存、
        卡上这样的文件报出来；control.69 的 padd 有 multi_key，这时不拦。R3 两种情况都不让放。"""
        write_state(self.tmp, K.factory(), "legacy")
        v = self.k.view()
        self.assertEqual((v["features"], v["multi_key"]), (FEATURES68, False))
        dup = K.factory(); dup["keys"]["rb"] = "do:hop_stable"              # 旧「动作」页绑的 RB = 跳跃 + 出厂 L3 = 跳跃
        with self.assertRaisesRegex(K.PadKeysError, "两个键"):
            asyncio.run(self.k.save(dup, "测试"))
        self.assertEqual(self.helper.calls, [])
        (Path(self.tmp) / "etc/robot/feetech-ft5/pad-keys.json").write_text(json.dumps(dup), encoding="utf-8")
        v = self.k.view()
        self.assertNotIn("config", v["file"])
        self.assertIn("两个键", v["file"]["error"])
        self.helper.features = FEATURES69
        write_state(self.tmp, K.factory(), "legacy", features=FEATURES69)
        v = self.k.view()
        self.assertIs(v["multi_key"], True)
        self.assertEqual(v["file"], {"exists": True, "error": None, "config": dup})
        r = asyncio.run(self.k.save(dup, "测试"))
        self.assertTrue(r["applied"])
        self.assertEqual((r["view"]["file"]["config"]["keys"]["rb"], r["view"]["file"]["config"]["keys"]["l3"]),
                         ("do:hop_stable", "do:hop_stable"))
        bad = K.factory(); bad["keys"]["r3"] = "do:roulade"; del bad["keys"]["west"]
        with self.assertRaisesRegex(K.PadKeysError, "语音键"):
            asyncio.run(self.k.save(bad, "测试"))
        self.assertEqual(len(self.helper.calls), 1)
        # padd 没起来（没有回执）：不报 multi_key
        (Path(self.tmp) / "run/padd/pad-keys.json").unlink()
        self.assertEqual((self.k.view()["features"], self.k.view()["multi_key"]), ([], False))

    def test_padd_requests_run_once_in_order_and_old_ones_are_dropped(self):
        req = Path(self.tmp) / "run/padd/pad-requests.json"
        req.parent.mkdir(parents=True, exist_ok=True)
        now = time.time() * 1000
        req.write_text(json.dumps({"schema": "microduck-pad-requests/1", "pid": 42, "requests": [
            {"seq": 1, "toggle": "follow", "at_ms": now - 60000},          # 过时（Studio 重启前的）
            {"seq": 2, "toggle": "follow", "at_ms": now},
            {"seq": 3, "toggle": "laser_track", "at_ms": now},             # 不是 Studio 管的
            {"seq": 4, "toggle": "idle", "at_ms": now}]}))
        self.assertEqual(self.k.pending(now), [(42, 2, "follow"), (42, 4, "idle")])
        self.assertEqual(self.k.pending(now), [])
        req.write_text(json.dumps({"schema": "microduck-pad-requests/1", "pid": 43, "requests": [
            {"seq": 1, "toggle": "chorale", "at_ms": now}]}))          # padd 重启：序号从 1 来
        self.assertEqual(self.k.pending(now), [(43, 1, "chorale")])

    def test_toggles_follow_the_play_page_and_beep(self):
        ok, on, _ = asyncio.run(self.k.run_toggle("follow", "手柄"))
        self.assertEqual((ok, on), (True, True))
        self.assertEqual(self.helper.toggles, [("follow", True)])
        self.assertEqual(self.sounds, ["chirp"])
        ok, on, why = asyncio.run(self.k.run_toggle("chorale_accept", "手柄"))
        self.assertEqual((ok, on), (False, False))
        self.assertEqual(self.sounds[-1], "inquire")
        self.sounds.clear()
        ok, on, _ = asyncio.run(self.k.run_toggle("idle", "手柄"))
        self.assertEqual(self.play.sets[-1], ("idle", {"enabled": True, "after_s": 4.0}))
        ok, on, _ = asyncio.run(self.k.run_toggle("greet", "手柄"))
        self.assertEqual((ok, on, self.play.sets[-1]), (True, False, ("audio", {"greet": False})))
        self.assertEqual(self.sounds, ["chirp", "chirp", "chirp"])      # 开一声，关两声
        self.assertEqual(self.k.last_toggle["toggle"], "greet")


if __name__ == "__main__":
    unittest.main()
