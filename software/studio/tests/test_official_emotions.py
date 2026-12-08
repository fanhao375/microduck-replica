"""官方情绪放进「动作」——主程序 robotd 自己做（robot.do <名字>），Studio 只列、只发、只说明。

- 情绪名从哪来：robot.subscribe 回复里的 skills（robotd.py 存成 do_names），不为它另开轮询；
- 动作页 / 网页「做」：走 pad.op skill 同一条路，前置条件跟踢腿一样；主程序没认到时说清楚卡上缺文件；
- 装死不列。
"""
import asyncio
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "deps"), str(HERE.parent / "dev")]

from fake_robotd import FakeRobotd  # noqa: E402
from studio import emotions as E  # noqa: E402
from studio import pad as P  # noqa: E402
from studio import pad_combo as C  # noqa: E402
from studio import pad_keys as K  # noqa: E402
from studio.log import Log  # noqa: E402
from studio.robotd import Robotd  # noqa: E402
import test_pad as TP  # noqa: E402  （只拿基类和数据：别把那边的用例再跑一遍）

FIXTURE = HERE / "fixtures" / "now-20261018.jsonl"
SKILLS = list(TP.POLICIES["skills"])


class CatalogTest(unittest.TestCase):
    def test_thirteen_without_play_dead(self):
        self.assertEqual(len(E.NAMES), 13)
        self.assertNotIn("play_dead", E.NAMES)
        self.assertEqual(E.CN["devastated"], "委屈")
        self.assertEqual(E.CN["yes_fast"], "爽快答应")
        for name in E.NAMES:
            self.assertEqual(C.SKILL_CN[name], E.CN[name])           # 手柄页 / 日志里的名字
            self.assertEqual(K.SKILL_LABELS[name], E.CN[name])       # 按键设置里的名字
            self.assertRegex(name, K.SKILL_RE)                      # padd 认 do:<名字>（只校验写法）

    def test_web_list_matches(self):
        """按键设置页（web/pad-keys-logic.js 的 EMOTION_CN）跟这里同一份：名字、中文名、顺序。"""
        text = (HERE.parent / "web/pad-keys-logic.js").read_text(encoding="utf-8")
        body = re.search(r"export const EMOTION_CN = \{(.*?)\};", text, re.S).group(1)
        self.assertEqual(re.findall(r"(\w+): '([^']+)'", body), [(n, E.CN[n]) for n in E.NAMES])

    def test_loaded_from_subscribe_skills(self):
        self.assertIsNone(E.loaded(None))
        self.assertEqual(E.loaded(SKILLS + ["yes", "no", "play_dead"], SKILLS), {"yes", "no"})
        # 走路模型自己有同名技能时 robot.do 先做技能：不算情绪
        self.assertEqual(E.loaded(["yes", "sad"], ["yes"]), {"sad"})

    def test_view_explains_missing_files(self):
        rows, note = E.view(None)
        self.assertTrue(all(r["loaded"] is None for r in rows))
        self.assertIsNone(note)
        rows, note = E.view(SKILLS, SKILLS)
        self.assertTrue(all(r["loaded"] is False for r in rows))
        self.assertIn("/var/lib/robot/emotions", note)
        self.assertIn("/var/lib/robot/emotions", rows[0]["why"])
        rows, note = E.view(SKILLS + list(E.NAMES), SKILLS)
        self.assertTrue(all(r["loaded"] is True and r["why"] is None for r in rows))
        self.assertIsNone(note)
        rows, note = E.view([n for n in E.NAMES if n != "laugh"])
        self.assertIn("大笑", note)
        self.assertEqual({r["name"] for r in rows if r["loaded"] is False}, {"laugh"})


class SubscribeReplyTest(unittest.IsolatedAsyncioTestCase):
    """robot.subscribe 的回复（本来就收）里拿名单：订阅开着才有，不新增请求。"""

    async def run_with(self, emotions):
        fake = FakeRobotd(FIXTURE)
        fake.emotions = emotions
        s1, p1 = await fake.serve_tcp()
        s2, p2 = await fake.serve_tcp()
        with tempfile.TemporaryDirectory() as tmp:
            rd = Robotd(f"tcp:127.0.0.1:{p1}", f"tcp:127.0.0.1:{p2}", Log(Path(tmp) / "logs", echo=False, background=False))
            rd.start()
            try:
                for _ in range(100):
                    if rd.bus.value:
                        break
                    await asyncio.sleep(0.02)
                self.assertIsNone(rd.do_names.value)                 # 没人看：没订阅，也没为它去问
                rd.set_viewers(1)
                for _ in range(100):
                    if rd.do_names.at is not None:
                        break
                    await asyncio.sleep(0.02)
                methods = {m for _, m in fake.calls}
                self.assertNotIn("robot.skills", methods)
                return rd.do_names.value, P.robot_view(rd)
            finally:
                await rd.stop()
                s1.close()
                s2.close()

    async def test_names_come_from_the_subscribe_reply(self):
        names, view = await self.run_with(["sad", "yes"])
        self.assertEqual(names[-2:], ["sad", "yes"])
        self.assertEqual(view["do_names"], names)

    async def test_old_reply_without_skills_is_unknown(self):
        names, view = await self.run_with(None)
        self.assertIsNone(names)
        self.assertIsNone(view["do_names"])


class EmotionSkillTest(TP.PadTestBase):
    """网页「做」：pad.op skill，跟踢腿同一套前置条件；手柄页的技能按钮不多出 13 个。"""

    def pose(self, posture, **kw):
        b = TP.bus(True, policy_enabled=posture in ("policy", "walking"), homed=True)
        self.robot_ok(posture=posture, policies=dict(TP.POLICIES), bus=b, **kw)
        self.ops._relax_at = -1e9

    def test_do_an_emotion_like_a_skill(self):
        self.pose("policy", do_names=SKILLS + list(E.NAMES))
        self.ops.handle({"op": "skill", "name": "devastated"})
        self.assertEqual(self.robot.calls[-1], ("robot.do", {"skill": "devastated"}))
        self.assertEqual(self.ops.snapshot()["motion"]["last"]["what"], "情绪：委屈")
        names = [s["name"] for s in self.ops.snapshot()["motion"]["skills"]]
        self.assertFalse(set(names) & set(E.NAMES))
        self.assertNotIn("emotions", self.ops.snapshot()["motion"])  # 常推的那份不变大

    def test_same_preconditions_as_kicks(self):
        self.pose("holding", do_names=SKILLS + list(E.NAMES))
        with self.assertRaises(P.Refused) as cm:
            self.ops.handle({"op": "skill", "name": "yes"})
        self.assertIn("开始走", str(cm.exception))
        self.assertNotIn("robot.do", self.robot.methods())

    def test_missing_file_is_explained(self):
        self.pose("policy", do_names=SKILLS + ["yes"])
        with self.assertRaises(P.Refused) as cm:
            self.ops.handle({"op": "skill", "name": "laugh"})
        self.assertIn("/var/lib/robot/emotions", str(cm.exception))
        self.assertIn("laugh.json", str(cm.exception))
        self.ops.handle({"op": "skill", "name": "yes"})
        self.assertEqual(self.robot.calls[-1], ("robot.do", {"skill": "yes"}))

    def test_unknown_list_lets_the_duck_answer(self):
        # 订阅还没回过话：不猜，照发，主程序不认会回原因
        self.pose("policy")
        self.ops.handle({"op": "skill", "name": "mmh"})
        self.assertEqual(self.robot.calls[-1], ("robot.do", {"skill": "mmh"}))

    def test_play_dead_is_not_offered(self):
        self.pose("policy", do_names=SKILLS + list(E.NAMES) + ["play_dead"])
        with self.assertRaises(P.Refused):
            self.ops.handle({"op": "skill", "name": "play_dead"})

    def test_web_playback_ops_are_gone(self):
        self.pose("policy")
        for op in ("emotion_list", "emotion_start", "emotion_hold", "emotion_stop"):
            with self.assertRaises(Exception):
                self.ops.handle({"op": op, "id": "yes"})


if __name__ == "__main__":
    unittest.main()
