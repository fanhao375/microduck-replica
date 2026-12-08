"""走路体检：算数、存、录。

算数用自己造的一段「走路」：目标是正弦，实际按给定的比例缩小、往后拖几帧；身体倾斜、朝向、指令都知道真值。
录用假 robotd（dev/fake_robotd.py）：它的订阅不带 hz 时按 50 帧/秒放夹具里的真实帧。
"""
import asyncio
import math
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "deps"), str(HERE.parent / "dev")]

from fake_robotd import FakeRobotd  # noqa: E402
from studio import walkcheck as W  # noqa: E402
from studio.commit import HOME_RAD, JOINT_ORDER  # noqa: E402
from studio.log import Log  # noqa: E402
from studio.robotd import Robotd  # noqa: E402

FIXTURE = HERE / "fixtures" / "now-20261018.jsonl"
DT = 0.02
HOME = [HOME_RAD[n] for n in JOINT_ORDER]
IDX = {n: i for i, n in enumerate(JOINT_ORDER)}


def walk_frames(seconds=6.0, lead=1.0, tail=0.5, vx=0.15, vy=0.0, vyaw=0.0, pitch=3.0, roll=0.0, turn=10.0,
                gain=None, lag=None, amp=20.0, odom=True, shift=None):
    """造一段：先站 lead 秒，再按指令走，最后站 tail 秒。gain / lag / shift：{关节名: 做到几成 / 慢几帧 / 实际多偏几度}。"""
    gain, lag, shift = gain or {}, lag or {}, shift or {}
    n = int(seconds / DT)
    a, b = int(lead / DT), n - int(tail / DT)
    tq_all = []
    for i in range(n):
        ph = 2 * math.pi * 2.0 * i * DT                      # 2 Hz 的步子
        row = list(HOME)
        if a <= i < b:
            for name in JOINT_ORDER:
                if name.endswith(("hip_pitch", "knee", "ankle", "hip_roll", "hip_yaw")):
                    side = 1.0 if name.startswith("left") else -1.0          # 左右关节读数符号相反
                    row[IDX[name]] += side * math.radians(amp) * math.sin(ph + (0 if name.startswith("left") else math.pi))
        tq_all.append(row)
    frames = []
    for i in range(n):
        walking = a <= i < b
        q = []
        for name in JOINT_ORDER:
            k = IDX[name]
            src = tq_all[max(0, i - lag.get(name, 0))][k]
            q.append(HOME[k] + (src - HOME[k]) * gain.get(name, 1.0) + math.radians(shift.get(name, 0.0)))
        p = math.radians(pitch if walking else 0.5)
        r = math.radians(roll if walking else 0.0)
        g = [math.sin(p), math.sin(r), -math.cos(p) * math.cos(r)]
        yaw = math.radians(turn) * (min(max(i, a), b) - a) / max(1, b - a)
        move = [vx, vy, vyaw] if walking else [0.0, 0.0, 0.0]
        f = {"t": 100.0 + i * DT, "t_ns": int((100.0 + i * DT) * 1e9), "policy": "walk", "joints": q, "targets": tq_all[i],
             "imu": {"gyro": [0.0, 0.0, math.radians(turn) / ((b - a) * DT) if walking else 0.0], "quat": [1, 0, 0, 0]},
             "safety": {"gravity": g}, "move": {"requested": move, "applied": move, "limited_by": []}}
        if odom:
            f["odom"] = {"position": [0.01 * i if walking else 0.0, 0.0, 0.1], "yaw": 3.0 + yaw}   # 3.0 起步：跨过 ±π
        frames.append(f)
    return frames


def cols_of(frames):
    rows, t0 = [], None
    for f in frames:
        row, t0 = W.frame_row(f, t0)
        if row:
            rows.append(row)
    return W.to_cols(rows)


class AnalyzeTest(unittest.TestCase):
    def test_known_walk(self):
        rep = W.analyze(cols_of(walk_frames(gain={"left_knee": 0.5, "right_knee": 0.7}, lag={"left_knee": 5, "right_knee": 3})),
                        "forward")
        self.assertTrue(rep["ok"])
        self.assertAlmostEqual(rep["quality"]["hz"], 50.0, delta=0.5)
        self.assertAlmostEqual(rep["window"]["seconds"], 4.5, delta=0.1)       # 只算推摇杆的那一段
        self.assertEqual(rep["cmd"]["mean"], [0.15, 0.0, 0.0])
        self.assertAlmostEqual(rep["body"]["pitch"]["mean"], 3.0, delta=0.05)
        self.assertAlmostEqual(rep["body"]["pitch"]["before"], 0.5, delta=0.05)   # 走之前站着时
        self.assertAlmostEqual(rep["body"]["roll"]["mean"], 0.0, delta=0.05)
        self.assertEqual(rep["body"]["yaw"]["src"], "imu")
        self.assertAlmostEqual(rep["body"]["yaw"]["deg"], 10.0, delta=0.3)        # 朝向跨过 ±π 也不跳
        by = {j["name"]: j for j in rep["joints"]}
        self.assertAlmostEqual(by["left_knee"]["ratio"], 50.0, delta=2.0)
        self.assertAlmostEqual(by["right_knee"]["ratio"], 70.0, delta=2.0)
        self.assertAlmostEqual(by["left_hip_pitch"]["ratio"], 100.0, delta=1.0)
        self.assertAlmostEqual(by["left_knee"]["lag_ms"], 100.0, delta=1.0)
        self.assertAlmostEqual(by["right_knee"]["lag_ms"], 60.0, delta=1.0)
        self.assertIsNone(by["neck_pitch"]["ratio"])                             # 目标没动的不算「做到百分之几」
        self.assertAlmostEqual(by["neck_pitch"]["from_stand"], 0.0, delta=0.01)
        top = rep["suspects"][0]
        self.assertEqual((top["id"], top["label"]), (23, "左膝"))
        self.assertIn("50%", top["why"][0])
        self.assertIn("70%", top["why"][0])
        self.assertEqual(W.summary(rep)["top"], "左膝 23")

    def test_offset_and_policy_compensation(self):
        """一颗一直离目标偏几度 → 进可疑名单；站着时模型给左右的目标不一样 → 报「它在纠偏」。"""
        rep = W.analyze(cols_of(walk_frames(shift={"left_ankle": 4.0})), "forward")
        ankle = next(s for s in rep["suspects"] if s["id"] == 24)
        self.assertIn("+4.0°", ankle["why"][0])
        frames = walk_frames(vx=0.0, pitch=0.5)
        for f in frames:
            f["targets"][IDX["left_hip_roll"]] += math.radians(5.0)
            f["joints"][IDX["left_hip_roll"]] += math.radians(5.0)
        rep = W.analyze(cols_of(frames), "stand")
        self.assertFalse(rep["window"]["moving"])
        hip = next(s for s in rep["suspects"] if s["label"] == "左右髋横滚")
        self.assertIsNone(hip["id"])
        self.assertIn("+5.0°", hip["why"][0])
        pair = next(p for p in rep["pairs"] if p["key"] == "hip_roll")
        self.assertAlmostEqual(pair["target_asym"], 5.0, delta=0.05)

    def test_short_and_no_command(self):
        self.assertFalse(W.analyze(cols_of(walk_frames(seconds=0.3, lead=0.0, tail=0.0)), "forward")["ok"])
        rep = W.analyze(cols_of(walk_frames(vx=0.0)), "left")
        self.assertTrue(rep["ok"])
        self.assertTrue(any("没看到摇杆指令" in x for x in rep["notes"]))
        self.assertAlmostEqual(rep["window"]["seconds"], 6.0 - DT, delta=0.05)

    def test_gyro_fallback_and_missing_parts(self):
        rep = W.analyze(cols_of(walk_frames(odom=False)), "forward")
        self.assertEqual(rep["body"]["yaw"]["src"], "gyro")
        self.assertAlmostEqual(rep["body"]["yaw"]["deg"], 10.0, delta=0.5)
        self.assertIsNone(rep["odom"])
        frames = walk_frames()
        for f in frames:
            del f["targets"], f["safety"], f["imu"]
        rep = W.analyze(cols_of(frames), "forward")
        self.assertTrue(rep["ok"])
        self.assertIsNone(rep["body"]["pitch"])
        self.assertIsNone(rep["joints"][3]["ratio"])
        self.assertEqual(rep["suspects"], [])
        self.assertIsNone(W.frame_row({"joints": [0.0] * 14, "t": 1.0}, None)[0])     # 关节数不对的帧不要
        self.assertIsNone(W.frame_row({"joints": [0.0] * 15, "t": float("nan")}, None)[0])

    def test_compare_prev_and_mirror(self):
        left = {"report": W.analyze(cols_of(walk_frames(vx=0.0, vy=0.15, roll=2.0, turn=6.0, gain={"left_knee": 0.5})), "left"),
                "landing": {"fwd_cm": -8.0, "left_cm": 40.0}}
        right = {"report": W.analyze(cols_of(walk_frames(vx=0.0, vy=-0.15, roll=-2.0, turn=-6.0, gain={"right_knee": 0.5})),
                                     "right"), "landing": {"fwd_cm": 1.0, "left_cm": -42.0}}
        rows = {r["label"]: r for r in W.compare(left, right, mirror=True)}
        self.assertAlmostEqual(rows["身体左右（正 = 往左倾）"]["d"], 0.0, delta=0.05)      # 镜像以后一样
        self.assertAlmostEqual(rows["转了多少（正 = 往左转）"]["d"], 0.0, delta=0.3)
        self.assertEqual(rows["量的落点：往前"]["d"], -9.0)                            # 左移多退了 9 厘米
        self.assertEqual(rows["量的落点：往左"]["b"], 42.0)
        knee = rows["左膝 23（对 右膝 13） 做到目标的"]
        self.assertAlmostEqual(knee["d"], 0.0, delta=2.0)
        same = {r["label"]: r for r in W.compare(left, left)}
        self.assertEqual(same["左膝 23 做到目标的"]["d"], 0.0)
        self.assertEqual(W.compare(left, {"report": {"ok": False}}), [])


# duck-c84e 11-18 凌晨平躺的三次读数（机身系重力，取中间那一帧）：第一次、原地转 180° 以后、修正写进去以后
LIE_1, LIE_2, LIE_AFTER = (-0.99915, 0.02975, 0.02869), (-0.99821, 0.04542, 0.03888), (-0.99995, 0.008, 0.0052)


class ReferenceTest(unittest.TestCase):
    def test_real_lying_readings(self):
        """那晚手算的数：1.64° / 1.70°、2.23° / 2.61°，平均 1.94° / 2.16°，桌面 0.30° / 0.45°；写进去以后只剩桌面。"""
        a, b, after = (W._reference([list(g)] * 150, "lie") for g in (LIE_1, LIE_2, LIE_AFTER))
        self.assertEqual((a["ok"], a["back"], a["yaw"]), (True, 1.64, 1.71))
        self.assertEqual((b["back"], b["yaw"]), (2.23, 2.61))
        pair = W.ref_pair(b, a)
        self.assertEqual(pair["avg"], {"back": 1.94, "yaw": 2.16})
        self.assertEqual(pair["half"], {"back": 0.3, "yaw": 0.45})
        self.assertAlmostEqual(after["back"], 0.30, delta=0.02)      # 这三个数是抄的四舍五入值，差 0.01° 以内
        self.assertAlmostEqual(after["yaw"], 0.45, delta=0.02)

    def test_guards(self):
        standing = W._reference([[0.02, 0.01, -0.9997]] * 50, "lie")
        self.assertFalse(standing["ok"])
        self.assertIn("不像是背朝下平躺", standing["why"])
        shaky = W._reference([[-0.999, 0.03 + 0.02 * math.sin(i / 3), 0.03] for i in range(100)], "lie")
        self.assertFalse(shaky["ok"])
        self.assertIn("读数在晃", shaky["why"])
        # 刚放下的那几帧还立着：取中间的数，不被带偏
        settle = W._reference([[0.0, 0.0, -1.0]] * 5 + [list(LIE_1)] * 100, "lie")
        self.assertEqual((settle["ok"], settle["back"], settle["yaw"]), (True, 1.64, 1.71))
        self.assertFalse(W._reference([], "lie")["ok"])
        ok = W._reference([list(LIE_1)] * 50, "lie")
        self.assertIsNone(W.ref_pair(ok, standing))
        self.assertIsNone(W.ref_pair(ok, W._reference([[0.0, 0.0, -1.0]] * 50, "wall")))
        self.assertIsNone(W.ref_pair(ok, None))

    def test_analyze_lying(self):
        frames = walk_frames(seconds=3.0, lead=0.0, tail=0.0, vx=0.0)
        for f in frames:
            f["safety"]["gravity"] = list(LIE_1)
            f["policy"] = "held"
        rep = W.analyze(cols_of(frames), "lie")
        self.assertTrue(rep["ok"])
        self.assertEqual((rep["ref"]["kind"], rep["ref"]["back"], rep["ref"]["yaw"]), ("lie", 1.64, 1.71))
        self.assertIsNone(rep["body"]["pitch"])                  # 躺着时不报「往前倾几度」
        self.assertEqual(rep["suspects"], [])
        self.assertEqual(W.summary(rep)["ref"]["back"], 1.64)
        self.assertIsNone(W.analyze(cols_of(walk_frames()), "forward")["ref"])


class StoreTest(unittest.TestCase):
    def test_keep_and_prune(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = W.Store(tmp)
            cols = cols_of(walk_frames(seconds=1.0, lead=0.0, tail=0.0))
            ids = [f"20261118-1200{i:02d}-abcdef" for i in range(W.KEEP + 3)]
            for i, rid in enumerate(ids):
                st.save({"id": rid, "action": "forward", "keep": i == 0}, cols)
            st.prune()
            left = [m["id"] for m in st.list()]
            self.assertEqual(len(left), W.KEEP + 1)             # 最旧那段标了「留着」，不删
            self.assertIn(ids[0], left)
            self.assertNotIn(ids[1], left)
            self.assertEqual(left[0], ids[-1])                  # 新的在前
            self.assertEqual(len(st.cols(ids[-1])["t"]), 50)
            st.delete(ids[-1])
            with self.assertRaises(W.Refused):
                st.meta(ids[-1])
            for bad in ("../x", "20261118-120000-zzzzzz", None, 5):
                with self.assertRaises(W.Refused):
                    st.meta(bad)


class RecordTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Log(Path(self.tmp.name) / "logs", echo=False, background=False)
        self.fake = FakeRobotd(FIXTURE, posture="policy")
        self.server, port = await self.fake.serve_tcp()
        self.rd = Robotd(f"tcp:127.0.0.1:{port}", f"tcp:127.0.0.1:{port}", self.log)     # 不 start：只用它的地址
        self.wc = W.WalkCheck(self.rd, self.log, self.tmp.name)

    async def asyncTearDown(self):
        await self.wc.close()
        self.server.close()
        await self.server.wait_closed()
        self.tmp.cleanup()

    async def test_record_stop_view_edit_export(self):
        out = await self.wc.handle({"op": "start", "action": "forward"})
        self.assertEqual(out["recording"]["label"], "前进")
        with self.assertRaises(W.Refused) as e:
            await self.wc.handle({"op": "start", "action": "back"})
        self.assertIn("正在录「前进」", str(e.exception))
        await asyncio.sleep(1.2)
        st = (await self.wc.handle({"op": "status"}))["recording"]
        self.assertGreater(st["frames"], 30)                    # 鸭子上约 50 帧/秒；Windows 的定时器粗，假主程序发得慢些
        self.assertEqual(self.fake.subscribers, 1)
        done = await self.wc.handle({"op": "stop"})
        self.assertTrue(done["saved"])
        self.assertFalse(self.wc.recording)
        for _ in range(100):                                    # 录完连接关了（假主程序要再写一两帧才发现）
            if self.fake.subscribers == 0:
                break
            await asyncio.sleep(0.03)
        self.assertEqual(self.fake.subscribers, 0)
        view = await self.wc.handle({"op": "view"})
        self.assertIsNone(view["recording"])
        rec = view["records"][0]
        self.assertEqual((rec["id"], rec["action"], rec["keep"]), (done["id"], "forward", False))
        self.assertGreater(rec["seconds"], 1.0)
        got = await self.wc.handle({"op": "get", "id": done["id"]})
        self.assertTrue(got["report"]["ok"])
        self.assertEqual(len(got["report"]["joints"]), 15)
        self.assertTrue(any("没看到摇杆指令" in x for x in got["report"]["notes"]))     # 假主程序不发指令
        self.assertIsNone(got["prev"])
        edited = await self.wc.handle({"op": "edit", "id": done["id"], "note": " 平躺校完第一次 ", "fwd_cm": 31, "left_cm": -4.5,
                                       "keep": True})
        self.assertEqual((edited["note"], edited["keep"], edited["landing"]),
                         ("平躺校完第一次", True, {"fwd_cm": 31.0, "left_cm": -4.5}))
        with self.assertRaises(W.Refused):
            await self.wc.handle({"op": "edit", "id": done["id"], "fwd_cm": "abc"})
        doc = (await self.wc.handle({"op": "export", "id": done["id"]}))["doc"]
        self.assertEqual(doc["format"], W.EXPORT_FORMAT)
        self.assertEqual(len(doc["cols"]["q"]), doc["meta"]["frames"])
        self.assertEqual(doc["meta"]["landing"]["fwd_cm"], 31.0)
        # 再录一次同一个动作：能跟上一次比
        await self.wc.handle({"op": "start", "action": "forward"})
        await asyncio.sleep(1.2)
        again = await self.wc.handle({"op": "stop"})
        got = await self.wc.handle({"op": "get", "id": again["id"]})
        self.assertEqual(got["prev"]["rec"]["id"], done["id"])
        self.assertTrue(any(r["label"].startswith("身体前后") for r in got["prev"]["rows"]))
        await self.wc.handle({"op": "delete", "id": again["id"]})
        self.assertEqual(len((await self.wc.handle({"op": "view"}))["records"]), 1)

    async def test_reference_pair_from_two_placements(self):
        """假主程序放的是站着的帧：当「立着贴竖直面」录两次，第二次能拿到两次的平均。"""
        ids = []
        for _ in range(2):
            await self.wc.handle({"op": "start", "action": "wall"})
            await asyncio.sleep(1.2)
            ids.append((await self.wc.handle({"op": "stop"}))["id"])
        first = await self.wc.handle({"op": "get", "id": ids[0]})
        self.assertEqual(first["report"]["ref"]["kind"], "wall")
        self.assertTrue(first["report"]["ref"]["ok"])
        self.assertIsNone(first["ref_pair"])
        second = await self.wc.handle({"op": "get", "id": ids[1]})
        self.assertEqual(second["ref_pair"]["rec"]["id"], ids[0])
        self.assertAlmostEqual(second["ref_pair"]["pair"]["avg"]["back"], first["report"]["ref"]["back"], delta=0.05)
        self.assertAlmostEqual(second["ref_pair"]["pair"]["half"]["right"], 0.0, delta=0.05)
        self.assertIsNone(second["prev"])                        # 这种放法不出关节对比表
        view = await self.wc.handle({"op": "view"})
        self.assertEqual([a["key"] for a in view["actions"] if a["ref"]], ["lie", "wall"])
        self.assertEqual(view["records"][0]["summary"]["ref"]["kind"], "wall")
        # 站着的帧当「平躺」录：报不能用，不给平均
        await self.wc.handle({"op": "start", "action": "lie"})
        await asyncio.sleep(1.2)
        lie = await self.wc.handle({"op": "get", "id": (await self.wc.handle({"op": "stop"}))["id"]})
        self.assertFalse(lie["report"]["ref"]["ok"])
        self.assertIn("不像是背朝下平躺", lie["report"]["ref"]["why"])

    async def test_discard_too_short_and_refusals(self):
        await self.wc.handle({"op": "start", "action": "left"})
        await asyncio.sleep(0.3)
        out = await self.wc.handle({"op": "stop", "discard": True})
        self.assertFalse(out["saved"])
        self.assertEqual((await self.wc.handle({"op": "view"}))["records"], [])
        await self.wc.handle({"op": "start", "action": "left"})
        out = await self.wc.handle({"op": "stop"})              # 马上结束：不到半秒，不存
        self.assertFalse(out["saved"])
        self.assertIn("太短", out["why"])
        for args in ({"op": "stop"}, {"op": "start", "action": "moonwalk"}, {"op": "get", "id": "x"}, {"op": "nope"}):
            with self.assertRaises(W.Refused):
                await self.wc.handle(args)

    async def test_commissioning_and_unreachable(self):
        self.fake.mode = "commissioning"
        with self.assertRaises(W.Refused) as e:
            await self.wc.handle({"op": "start", "action": "stand"})
        self.assertIn("标定模式下录不了", str(e.exception))
        self.assertFalse(self.wc.recording)
        self.server.close()
        await self.server.wait_closed()
        with self.assertRaises(W.Refused) as e:
            await self.wc.handle({"op": "start", "action": "stand"})
        self.assertIn("连不上主程序", str(e.exception))

    async def _record_with(self, during=None, before=None):
        if before:
            before()
        await self.wc.handle({"op": "start", "action": "stand"})
        await asyncio.sleep(1.2)
        if during:
            during()
        done = await self.wc.handle({"op": "stop"})
        self.assertTrue(done["saved"], done)
        return (await self.wc.handle({"op": "get", "id": done["id"]}))["meta"]["misses"]

    def _joints(self):
        return self.fake.bus["native"]["joints"]

    async def test_missed_reads_per_servo(self):
        """录之前、录完各问一次 busStatus，存每颗的差值（夹具里的累计数不是 0，没变就是全 0）。"""
        m = await self._record_with()
        self.assertEqual((m["ok"], m["text"]), (True, "这一段漏读：全 0"))
        self.assertEqual(len(m["per"]), 15)

        def bump():
            js = {j["id"]: j for j in self._joints()}
            js[12]["missing_total"] += 3
            js[23]["missing_total"] += 1
        m = await self._record_with(during=bump)
        self.assertEqual(m["text"], "这一段漏读：右髋俯仰 12 漏 3 次、左膝 23 漏 1 次")
        self.assertEqual((m["per"]["12"], m["per"]["23"], m["per"]["20"]), (3, 1, 0))

    async def test_missed_reads_restart_and_old_robotd(self):
        def restart():
            self._joints()[0]["missing_total"] = 0               # 主程序重启：计数清零
        m = await self._record_with(during=restart)
        self.assertEqual((m["ok"], m["restart"], m["text"]), (False, True, "这段中途主程序重启，漏读数不可信"))
        tel = self.fake.bus["native"]["telemetry"]
        m = await self._record_with(before=lambda: tel.update(session="111"), during=lambda: tel.update(session="222"))
        self.assertTrue(m["restart"])

        def old():
            for j in self._joints():
                j.pop("missing_total", None)
        m = await self._record_with(before=old)
        self.assertEqual((m["ok"], m["text"]), (False, "主程序没报漏读数"))

    def test_miss_snapshot_shapes(self):
        """逐颗的 communication.missed 优先；启动阶段从 servo_observations 拿；认不出来回 None。"""
        bus = {"native": {"joints": [{"id": 20, "communication": {"missed": 4}, "missing_total": 9}, {"id": 21, "missing_total": 2}],
                          "telemetry": {"session": 77, "total_reads": 100, "failed_reads": 3}}}
        s = W.miss_snapshot(bus, hello_at=5.0)
        self.assertEqual((s["per"], s["session"], s["total"], s["failed"]), ({20: 4, 21: 2}, "77", 100, 3))
        obs = {"native": {"servo_observations": {"rows": [{"id": 10, "communication": {"missed": 1}}]}}}
        self.assertEqual(W.miss_snapshot(obs)["per"], {10: 1})
        for bad in (None, {}, {"native": {"joints": [{"id": 20}]}}, {"native": {"joints": [{"id": True, "missing_total": 1}]}}):
            self.assertIsNone(W.miss_snapshot(bad))
        later = W.miss_snapshot({"native": {"joints": [{"id": 20, "communication": {"missed": 6}}, {"id": 21, "missing_total": 2}],
                                            "telemetry": {"session": 77, "total_reads": 150, "failed_reads": 4}}}, hello_at=5.0)
        d = W.miss_diff(s, later)
        self.assertEqual((d["text"], d["failed_reads"]), ("这一段漏读：左髋偏航 20 漏 2 次", 1))
        self.assertTrue(W.miss_diff(s, dict(later, hello=9.0))["restart"])            # Studio 重新连上了主程序
        self.assertTrue(W.miss_diff(s, dict(later, total=50))["restart"])
        self.assertEqual(W.miss_diff(None, later)["text"], "主程序没报漏读数")

    async def test_stream_dies_keeps_what_it_got(self):
        await self.wc.handle({"op": "start", "action": "stand"})
        await asyncio.sleep(1.0)
        self.server.close()
        for w in list(getattr(self.fake, "writers", [])):
            w.close()
        task = self.wc._task
        self.wc._rec["deadline"] = asyncio.get_running_loop().time() + 0.3      # 不等 60 秒
        out = await asyncio.wait_for(task, 10)
        self.assertTrue(out["saved"])
        got = await self.wc.handle({"op": "get", "id": out["id"]})
        self.assertTrue(any("自动结束" in x or "为止" in x for x in got["report"]["notes"]))


class FakePad:
    """手柄后端（studio.pad.PadOps）的替身：只认按固定指令走用到的那几样，记下收到了什么。
    真的那条路（假 robotd + 真 Studio + 真 PadOps）在 test_walkcheck_e2e 里走。"""

    def __init__(self):
        from studio.pad_combo import Refused as PadRefused
        self.Refused = PadRefused
        import threading
        import time
        self.posture, self.attached, self.relaxed, self.taken = "policy", False, False, False
        self.detect = True                       # False：手柄后端认不出来连没连（_pad_attached 回 None）
        self.calls, self.n = [], 0
        self._lk, self.clock = threading.RLock(), time.monotonic

    def _pad_attached(self, now):
        return (self.attached if self.detect else None), None

    def new_conn(self):
        self.n += 1
        return f"ws{self.n}"

    def executor_for(self, args):
        return None

    def _posture(self):
        return self.posture

    def _speed_limits(self):
        return {"v": 0.3, "w": 1.5, "src": "官方默认"}

    def handle(self, args, by=None, conn=None):
        self.calls.append((args["op"], dict(args), by, conn))
        if args["op"] == "drive" and args.get("on") and self.attached:
            raise self.Refused("实体手柄连着：网页摇杆只跟着它动、只显示，打不开")
        if args["op"] == "move" and self.relaxed:
            raise self.Refused("刚卸了力：2 秒内不接受让它动的指令")
        if args["op"] == "move" and self.taken:
            return {"dropped": "被更新的指令替掉了，或者已经松手"}
        return {}

    def moves(self):
        return [a for op, a, _, _ in self.calls if op == "move"]

    def ops(self):
        return [op for op, *_ in self.calls]


class DriveTest(unittest.IsolatedAsyncioTestCase):
    """按固定指令走：拿遥控 → 录 → 升速 → 保持 → 减速 → 归零 → 交还 → 存。任何异常都归零。"""

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Log(Path(self.tmp.name) / "logs", echo=False, background=False)
        self.fake = FakeRobotd(FIXTURE, posture="policy")
        self.server, port = await self.fake.serve_tcp()
        self.rd = Robotd(f"tcp:127.0.0.1:{port}", f"tcp:127.0.0.1:{port}", self.log)
        self.pad = FakePad()
        self.wc = W.WalkCheck(self.rd, self.log, self.tmp.name, pad=self.pad)
        self.beat = None

    async def asyncTearDown(self):
        if self.beat:
            self.beat.cancel()
        await self.wc.close()
        self.server.close()
        await self.server.wait_closed()
        self.tmp.cleanup()

    def heartbeat(self):
        async def run():
            while True:
                await self.wc.handle({"op": "drive_hb"})
                await asyncio.sleep(0.2)
        self.beat = asyncio.create_task(run())

    async def finished(self, timeout=15):
        for _ in range(int(timeout / 0.05)):
            if not self.wc.recording:
                break
            await asyncio.sleep(0.05)
        self.assertFalse(self.wc.recording)
        rec = (await self.wc.handle({"op": "view"}))["records"][0]
        return await self.wc.handle({"op": "get", "id": rec["id"]})

    def assert_zeroed(self):
        ops = self.pad.ops()
        self.assertEqual(ops[-2:], ["stop", "drive"])                       # 最后两下：发 0、交还遥控
        self.assertEqual(self.pad.calls[-1][1], {"op": "drive", "on": False, "why": "走路体检按固定指令走结束"})
        self.assertEqual(len({c[3] for c in self.pad.calls}), 1)            # 全程同一个连接
        self.assertTrue(all("走路体检" in c[2] for c in self.pad.calls))

    def test_ramp_shape(self):
        self.assertEqual(W._ramp(-0.1, 4, 0.6), 0.0)
        self.assertAlmostEqual(W._ramp(0.3, 4, 0.6), 0.5)
        self.assertEqual(W._ramp(2.0, 4, 0.6), 1.0)
        self.assertAlmostEqual(W._ramp(0.6 + 4 + 0.3, 4, 0.6), 0.5)
        self.assertEqual(W._ramp(5.3, 4, 0.6), 0.0)

    async def test_full_run(self):
        self.heartbeat()
        out = await self.wc.handle({"op": "drive_start", "action": "left", "pct": 50, "seconds": 1}, by="电脑 127.0.0.1")
        self.assertEqual(out["recording"]["label"], "左移")
        self.assertEqual((out["recording"]["drive"]["pct"], out["recording"]["drive"]["hold_s"]), (50.0, 1.0))
        self.assertEqual(self.pad.calls[0][1], {"op": "drive", "on": True})   # 先拿方向盘
        got = await self.finished()
        mv = self.pad.moves()
        vy = [m["vy"] for m in mv]
        self.assertTrue(all(m["vx"] == 0 and m["vyaw"] == 0 for m in mv))
        self.assertAlmostEqual(max(vy), 0.15, places=4)                      # 满杆 0.3 的 50%
        peak = vy.index(max(vy))
        self.assertTrue(all(a <= b + 1e-9 for a, b in zip(vy[:peak], vy[1:peak + 1])), vy)   # 慢慢升上去
        self.assertLess(vy[0], 0.05)
        self.assertLess(vy[-1], 0.05)                                        # 慢慢降下来
        self.assertGreaterEqual(sum(1 for v in vy if v == 0.15), 10)         # 保持 1 秒、每 50 ms 一帧
        self.assert_zeroed()
        meta = got["meta"]
        self.assertEqual(meta["drive"], {"src": "fixed", "pct": 50.0, "hold_s": 1.0, "ramp_s": W.DRIVE_RAMP_S,
                                         "cmd": [0.0, 0.15, 0.0], "aborted": None})
        self.assertFalse(any(x.startswith("固定指令") for x in got["report"]["notes"]))
        view = await self.wc.handle({"op": "view"})
        self.assertEqual(view["records"][0]["src"], "fixed")
        self.assertTrue(view["drive"]["ok"])
        self.assertEqual(view["drive"]["full"], {"v": 0.3, "w": 1.5})

    async def test_turn_uses_angular_full_stick(self):
        self.heartbeat()
        await self.wc.handle({"op": "drive_start", "action": "turn_right", "seconds": 1})
        got = await self.finished()
        self.assertEqual(got["meta"]["drive"]["cmd"], [0.0, 0.0, -1.05])     # 默认 70% × 1.5 rad/s，右转是负的
        self.assertAlmostEqual(min(m["vyaw"] for m in self.pad.moves()), -1.05, places=4)

    async def test_page_gone_zeroes(self):
        """页面不再说「还在看」（断开、转后台）：1 秒内归零、交还，这一段照样存下来并写明。"""
        self.heartbeat()
        await self.wc.handle({"op": "drive_start", "action": "forward", "seconds": 5})
        await asyncio.sleep(1.5)                                             # 先走一会儿（录够帧数），然后页面「没了」
        self.beat.cancel()
        n = len(self.pad.moves())
        got = await self.finished()
        self.assert_zeroed()
        self.assertIn("网页 1 秒没回话", got["meta"]["drive"]["aborted"])
        self.assertTrue(any(x.startswith("固定指令中途停了：网页 1 秒没回话") for x in got["report"]["notes"]))
        self.assertLess(len(self.pad.moves()) - n, 30)                       # 1 秒多一点以内停下（每 50 ms 一帧）

    async def test_stop_button_and_end_button(self):
        self.heartbeat()
        await self.wc.handle({"op": "drive_start", "action": "forward", "seconds": 5})
        await asyncio.sleep(1.2)
        out = await self.wc.handle({"op": "drive_stop"})
        self.assertIsNone((out["recording"] or {}).get("drive"))
        self.assert_zeroed()
        got = await self.finished()
        self.assertEqual(got["meta"]["drive"]["aborted"], "页面上点了停")
        # 「结束并保存」：先归零交还，再结束录
        await self.wc.handle({"op": "drive_start", "action": "back", "seconds": 5})
        await asyncio.sleep(1.2)
        n = len(self.pad.calls)
        done = await self.wc.handle({"op": "stop"})
        self.assertTrue(done["saved"])
        self.assertEqual([c[0] for c in self.pad.calls[n:]][-2:], ["stop", "drive"])
        got = await self.wc.handle({"op": "get", "id": done["id"]})
        self.assertEqual(got["meta"]["drive"]["aborted"], "点了结束")

    async def test_aborts_on_relax_takeover_posture(self):
        for poke, want in ((lambda: setattr(self.pad, "relaxed", True), "手柄后端不让走了：刚卸了力"),
                           (lambda: setattr(self.pad, "taken", True), "遥控被拿走了"),
                           (lambda: setattr(self.pad, "posture", "limp"), "鸭子不在模型接管的状态了（现在：软着）")):
            self.pad.relaxed = self.pad.taken = False
            self.pad.posture = "policy"
            self.pad.calls = []
            self.heartbeat()
            await self.wc.handle({"op": "drive_start", "action": "forward", "seconds": 5})
            await asyncio.sleep(1.0)
            poke()
            got = await self.finished()
            self.beat.cancel()
            self.assertTrue(got["meta"]["drive"]["aborted"].startswith(want), got["meta"]["drive"]["aborted"])
            self.assert_zeroed()

    async def test_refusals(self):
        bad = ({"action": "stand"}, {"action": "sit"}, {"action": "forward", "pct": 150}, {"action": "forward", "pct": 5},
               {"action": "forward", "seconds": 11}, {"action": "forward", "seconds": "4"}, {"action": "forward", "pct": True})
        for args in bad:
            with self.assertRaises(W.Refused):
                await self.wc.handle(dict(args, op="drive_start"))
        self.pad.posture = "holding"
        with self.assertRaises(W.Refused) as e:
            await self.wc.handle({"op": "drive_start", "action": "forward"})
        self.assertIn("要模型接管、鸭子站着不动才能点（现在：站着（保持））", str(e.exception))
        self.assertFalse((await self.wc.handle({"op": "view"}))["drive"]["ok"])
        self.pad.posture = "policy"
        self.pad.attached = True                                            # 手柄后端认得出手柄连着：页面上就灰掉
        view = (await self.wc.handle({"op": "view"}))["drive"]
        self.assertEqual((view["ok"], view["why"]), (False, W.DRIVE_PAD_WHY))
        self.assertIn("手柄连着时用不了：先把手柄关掉", W.DRIVE_PAD_WHY)
        with self.assertRaises(W.Refused) as e:
            await self.wc.handle({"op": "drive_start", "action": "forward"})
        self.assertEqual(str(e.exception), W.DRIVE_PAD_WHY)
        self.assertEqual(self.pad.calls, [])                                # 连方向盘都没去拿
        self.pad.detect = False                                             # 认不出来：不拦，手柄后端拿方向盘时自己拒
        self.assertTrue((await self.wc.handle({"op": "view"}))["drive"]["ok"])
        with self.assertRaises(W.Refused) as e:
            await self.wc.handle({"op": "drive_start", "action": "forward"})
        self.assertIn("实体手柄连着", str(e.exception))
        self.assertFalse(self.wc.recording)
        self.assertEqual(self.pad.moves(), [])
        self.pad.attached, self.pad.detect = False, True
        await self.wc.handle({"op": "start", "action": "forward"})          # 手推的正在录
        with self.assertRaises(W.Refused) as e:
            await self.wc.handle({"op": "drive_start", "action": "forward"})
        self.assertIn("正在录", str(e.exception))
        await self.wc.handle({"op": "drive_stop"})                           # 没在按固定指令走：什么都不做
        await asyncio.sleep(1.0)
        done = await self.wc.handle({"op": "stop"})
        got = await self.wc.handle({"op": "get", "id": done["id"]})
        self.assertEqual(got["meta"]["drive"], {"src": "manual"})
        nopad = W.WalkCheck(self.rd, self.log, self.tmp.name)
        with self.assertRaises(W.Refused):
            await nopad.handle({"op": "drive_start", "action": "forward"})
        self.assertFalse((await nopad.handle({"op": "view"}))["drive"]["ok"])

    async def test_close_zeroes(self):
        self.heartbeat()
        await self.wc.handle({"op": "drive_start", "action": "forward", "seconds": 5})
        await asyncio.sleep(1.0)
        await self.wc.close()
        self.assert_zeroed()
        self.assertFalse(self.wc.recording)


if __name__ == "__main__":
    unittest.main()
