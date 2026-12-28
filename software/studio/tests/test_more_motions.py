"""「动作」页里的倒立 / 跳跃（studio/more_motions.py）。

证明：
  (a) 两个包就是记下的模型（sha256），包里的参数照训练时的试跑流程（跳：[1,0,0] 跑 duration_s → 零速 unwind_s → 交回走路）；
  (b) 哪个主程序能用：control.66 能；.60/.61/.62 要求合同，任何动作都不让装；别的（出厂 .48 等）先装配套驱动；
  (c) 装上时参数固定（页面填什么都按合同登记），版本不对就拒；单独打开页面只进库，后台首次安装四个动作、补损并尊重用户卸下 / 删除；
  (d) 开始前的判定：跳要走路模型零速站正，倒立要已经倒过来；
  (e) 看门：开始以后什么都不叫停（只有手柄 Start 或页面「停止」能退出模型接管），只记「哪个在做」和一条姿态观察；
  (f) 手柄页的技能按钮走同一个闸；
  (g) 每个动作可以设自己的飞特舵机 P（要主程序报 skill_feetech_p）：装上时一起登记（没设 = 0 = 走路的 P），
      已经装上的改了就按模型库的装法重新登记（要卸力）；不报的主程序上不给设、存着的值也不让装。
"""
import asyncio
import hashlib
import json
import tomllib
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

from studio import more_motions as S
from studio.models import AUTO_BY, BUNDLED_DIR, BUNDLED_MARK, ModelError
from tests import test_models

UP = [0.0, 0.0, -1.0]
INV = [0.0, 0.0, 1.0]


def frame(t, policy, gz=None, gravity=None, fallen=False, requested=(0.0, 0.0, 0.0)):
    g = gravity if gravity is not None else [0.0, 0.0, gz]
    return {"t": t, "policy": policy, "safety": {"fallen": fallen, "gravity": g},
            "move": {"requested": list(requested), "applied": [0.0, 0.0, 0.0]}}


class Packages(unittest.TestCase):
    """(a)"""

    def test_each_zip_holds_the_recorded_model_and_the_contract_timing(self):
        self.assertEqual({m.key for m in S.MOTIONS}, {"handstand", "hop_stable"})
        for m in S.MOTIONS:
            with self.subTest(m.key), zipfile.ZipFile(S.DIR / (m.key + ".zip")) as z:
                self.assertEqual(hashlib.sha256(z.read("policy.onnx")).hexdigest(), m.sha256)
                row = tomllib.loads(z.read("skill.toml").decode())["policy"]["skill"][0]
                self.assertEqual(row["name"], m.skill)
                for key in ("duration", "command", "unwind", "unwind_s", "chain"):
                    self.assertEqual(row[key], m.spec[key], key)
                self.assertEqual(row["params"]["action_scale"], 1.0)
                self.assertNotIn("deployment-contract.json", [n for n in z.namelist() if "/" not in n and m.kind == "handstand"])
                if m.kind == "hop":
                    contract = json.loads(z.read("deployment-contract.json"))
                    trial = contract["trial"]
                    self.assertEqual((trial["start"], trial["finish"]), ("walk_zero", "continuous_walk"))
                    self.assertEqual(trial["twist"], m.spec["command"])
                    self.assertEqual((trial["duration_s"], trial["unwind_s"]), (m.spec["duration"], m.spec["unwind_s"]))
                    self.assertEqual((contract["action_scale"], contract["action_ema_old_weight"]), (1.0, 0.0))
                    self.assertEqual(contract["action_filter"]["head_alpha"], 0.5)
                    self.assertEqual(json.loads(z.read("model-info.json"))["model_sha256"], m.sha256)

    def test_packages_survive_the_update_package_filter(self):
        # 升级包只收 Studio 的 studio/、web/、deps/、deploy/：放错地方会被悄悄丢掉
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'updater'))
        from package import runtime_path
        studio = Path(__file__).resolve().parents[1]
        for m in S.MOTIONS:
            rel = (S.DIR / (m.key + '.zip')).relative_to(studio).as_posix()
            self.assertEqual(runtime_path('software/studio/' + rel), 'studio/' + rel)
        self.assertEqual(runtime_path('software/studio/studio/more_motions.py'), 'studio/studio/more_motions.py')


class Availability(unittest.TestCase):
    """(b)"""

    def test_per_driver(self):
        self.assertEqual(S.availability("replica-0232-feetech-control.66"), (True, None, None))
        self.assertEqual(S.availability("replica-0232-feetech-control.68"), (True, None, None))
        self.assertEqual(S.availability("replica-0232-feetech-control.69"), (True, None, None))
        self.assertEqual(S.STRICT_BUILDS, ("replica-0211-feetech-control.60", "replica-0232-feetech-control.61",
                                           "replica-0232-feetech-control.62"))
        for build in S.STRICT_BUILDS:
            ok, reason, _ = S.availability(build)
            self.assertFalse(ok)
            self.assertIn("部署合同", reason)
            self.assertIn("control.69", reason)
        for build in ("replica-imu-verify-control.48", "something-else"):
            ok, reason, _ = S.availability(build)
            self.assertFalse(ok)
            self.assertIn("control.69", reason)
        for build in (None, ""):
            self.assertFalse(S.availability(build)[0])


class StartGate(unittest.TestCase):
    """(d)"""
    BUS = {"policy_enabled": True}

    def test_hop_needs_zero_speed_walk_standing_upright(self):
        hop = S.BY_SKILL["hop_stable"]
        self.assertIsNone(S.start_refusal(hop, frame(1, "walk", gravity=UP), self.BUS))
        self.assertIsNone(S.start_refusal(hop, frame(1, "stand", gravity=UP), self.BUS))
        self.assertIn("Start", S.start_refusal(hop, frame(1, "walk", gravity=UP), {"policy_enabled": False}))
        self.assertIn("摇杆", S.start_refusal(hop, frame(1, "walk", gravity=UP, requested=(0.2, 0, 0)), self.BUS))
        self.assertIn("走路模型", S.start_refusal(hop, frame(1, "held", gravity=UP), self.BUS))
        self.assertIn("走路模型", S.start_refusal(hop, frame(1, "crouch", gravity=UP), self.BUS))
        self.assertIn("站正", S.start_refusal(hop, frame(1, "walk", gravity=[0.7, 0, -0.7]), self.BUS))
        self.assertIn("站正", S.start_refusal(hop, frame(1, "walk", gravity=UP, fallen=True), self.BUS))
        self.assertIn("IMU", S.start_refusal(hop, {"t": 1, "policy": "walk"}, self.BUS))

    def test_handstand_needs_the_duck_already_upside_down(self):
        hand = S.BY_SKILL["handstand"]
        self.assertIn("倒过来", S.start_refusal(hand, frame(1, "walk", gravity=UP), self.BUS))
        self.assertIn("倒过来", S.start_refusal(hand, frame(1, "walk", gravity=[1, 0, 0]), self.BUS))
        # 抱起来暂停（0.23.2 的 pickup）时标签是 held，也可以开始
        self.assertIsNone(S.start_refusal(hand, frame(1, "held", gravity=INV), self.BUS))
        self.assertIsNone(S.start_refusal(hand, frame(1, "walk", gravity=[0.3, 0, 0.9]), self.BUS))


class Guard(unittest.TestCase):
    """(e) 纯逻辑：一帧一帧喂。开始以后什么都不叫停，只记「哪个在做」和一条姿态观察。"""

    def run_frames(self, frames, dt=0.1, t0=0.0):
        w, out = S.Watch(), []
        for i, f in enumerate(frames):
            r = w.feed(f, t0 + i * dt)
            if r:
                out.append((i, r))
            self.assertIsNone(w.stale(t0 + i * dt + 5.0), "断流也不叫停")
        return w, out

    def test_a_clean_hop_and_hand_back_notes_nothing(self):
        fs = [frame(0, "walk", -1.0)] + [frame(i, "hop_stable", -0.85) for i in range(1, 11)] +              [frame(i, "hop_stable:unwind", -0.95) for i in range(11, 14)] + [frame(i, "walk", -1.0) for i in range(14, 20)]
        w, out = self.run_frames(fs)
        self.assertEqual(out, [])
        self.assertIsNone(w.running)

    def test_duck3369_hop_1527_is_only_noted(self):
        """2026-12-05 15:27:07.974 skill started hop_stable → 08.814 robotd「fall verdict changed fallen=true
        gravity_z=0.145」→ 08.824 老版本的看门会在这里发 robot.enable off。现在：照样看到，只记一笔，不叫停。"""
        fs = ([frame(i, "hop_stable", -0.9) for i in range(8)]
              + [frame(8, "hop_stable", 0.145, fallen=True), frame(9, "hop_stable", 0.1, fallen=True),
                 frame(10, "hop_stable:unwind", -0.3, fallen=True), frame(11, "hop_stable:unwind", -0.8)]
              + [frame(i, "walk", -0.95) for i in range(12, 20)])
        w, out = self.run_frames(fs)
        self.assertEqual([i for i, _ in out], [8], "一次动作只记一笔")
        self.assertIn("只记下，没有叫停", out[0][1])
        self.assertIsNone(w.running)

    def test_duck3369_hop_1527_second_try_is_only_noted(self):
        """15:27:54.953 started → 55.899 老版本的看门在这里叫停（重力 z=-0.44）。"""
        fs = [frame(i, "hop_stable", -0.9) for i in range(9)] + [frame(9, "hop_stable", -0.44), frame(10, "hop_stable", -0.4)]
        _, out = self.run_frames(fs)
        self.assertEqual([i for i, _ in out], [9])

    def test_a_handstand_falling_or_timing_out_inverted_is_not_stopped(self):
        fs = [frame(1, "held", 0.95), frame(2, "handstand", 0.95), frame(3, "handstand", 0.6),
              frame(4, "handstand", 0.2), frame(5, "handstand", -0.3)]
        w, out = self.run_frames(fs)
        self.assertEqual(len(out), 1)
        self.assertIn("没有叫停", out[0][1])
        self.assertEqual(w.running, "handstand")
        # 到时间主程序交回走路模型，鸭子还倒着：不管
        _, out = self.run_frames([frame(1, "handstand", 0.95), frame(2, "handstand", 0.95), frame(3, "walk", 0.9)])
        self.assertEqual(out, [])

    def test_repeated_frame_is_not_counted_twice(self):
        fs = [frame(1, "hop_stable", 0.2), frame(1, "hop_stable", 0.2), frame(1, "hop_stable", 0.2)]
        self.assertEqual(len(self.run_frames(fs)[1]), 1)

    def test_a_silent_stream_during_a_handstand_is_not_stopped(self):
        w = S.Watch()
        self.assertIsNone(w.feed(frame(1, "handstand", 0.95), 10.0))
        self.assertIsNone(w.stale(11.2))
        self.assertIsNone(w.stale(60.0))
        self.assertEqual(w.running, "handstand")


class FakeSample:
    def __init__(self, value=None, at=None):
        self.value, self.at = value, at

    def age(self):
        return None if self.at is None else 0.05


class Service(unittest.IsolatedAsyncioTestCase):
    """(e)(d) MoreMotions：停的两步、看门循环、开始前的闸。"""

    def make(self, build="replica-0232-feetech-control.66", skills=("hop_stable",)):
        self.sent, self.guard = [], []
        rd = SimpleNamespace(addr="tcp:127.0.0.1:1", bus=FakeSample({"build": build, "policy_enabled": True}, 1.0),
                             policies=FakeSample({"skills": list(skills)}, 1.0), state=FakeSample(None, None),
                             set_motion_guard=self.guard.append)

        async def call(method, params):
            self.sent.append((method, params))
            return {"accepted": True}
        return S.MoreMotions(rd, None, call=call, clock=lambda: self.now), rd

    async def test_guard_startup_leaves_seeding_to_model_library(self):
        svc, _ = self.make()
        self.now = 0
        warnings = []
        svc.log = SimpleNamespace(warn=lambda text, **kw: warnings.append(text))
        ready = asyncio.Event()
        svc.rd.set_motion_guard = lambda _: ready.set()
        task = asyncio.create_task(svc.loop())
        try:
            await asyncio.wait_for(ready.wait(), timeout=2)
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual(warnings, [])
        self.assertEqual(self.sent, [])

    async def test_tick_streams_while_loaded_and_never_stops_on_its_own(self):
        """看门循环从不发 robot.stop / robot.enable off（只有按手柄 Start 或点「停止」才退出模型接管）。
        回放真机上的两次跳（主程序摔倒判断翻成 fallen、重力 z 掠过 0.1 / -0.44），再加倒立断流、到时间还倒着。"""
        self.now = 0.0
        svc, rd = self.make(skills=("hop_stable", "handstand"))
        await svc.tick()
        self.assertEqual(self.guard[-1], True)
        timeline = ([(i, "hop_stable", -0.9, False) for i in range(8)]
                    + [(8, "hop_stable", 0.145, True), (9, "hop_stable", 0.1, True), (10, "hop_stable:unwind", -0.3, True)]
                    + [(i, "walk", -0.95, False) for i in range(11, 20)]
                    + [(i, "hop_stable", -0.44 if i > 28 else -0.9, False) for i in range(20, 31)]
                    + [(i, "walk", -0.95, False) for i in range(31, 35)]
                    + [(i, "handstand", 0.95 if i < 40 else -0.2, False) for i in range(35, 45)]
                    + [(45, "walk", 0.9, False)])
        for t, label, gz, fallen in timeline:
            rd.state = FakeSample(frame(t, label, gz, fallen=fallen), float(t))
            self.now = t * 0.1
            await svc.tick()
        self.now = 100.0           # 倒立时实时状态断了很久
        await svc.tick()
        self.assertEqual(self.sent, [], "Studio 自己一条都没发")
        self.assertIsNone(svc.last_stop)
        rd.policies = FakeSample({"skills": ["roulade"]}, 1.0)
        rd.state = FakeSample(frame(9, "held", -1.0), 9.0)
        await svc.tick()
        self.assertEqual(self.guard[-1], False)

    async def test_stop_sends_both_steps_even_if_the_first_fails(self):
        self.now = 0.0
        svc, _ = self.make()

        async def call(method, params):
            self.sent.append(method)
            if method == "robot.stop":
                raise OSError("socket gone")
            return {"accepted": True}
        svc.call = call
        result = await svc.stop("页面点了「停止」", "web")
        self.assertEqual(self.sent, ["robot.stop", "robot.enable"])
        self.assertFalse(result["ok"])
        self.assertIn("socket gone", result["errors"][0])

    def test_skill_gate(self):
        self.now = 0.0
        svc, rd = self.make()
        self.assertIsNone(svc.skill_gate("roulade"))                 # 不是这两个：不管
        self.assertIn("实时状态", svc.skill_gate("hop_stable"))       # 没有新鲜状态
        rd.state = FakeSample(frame(1, "walk", -1.0), 1.0)
        self.assertIsNone(svc.skill_gate("hop_stable"))
        self.assertIn("倒过来", svc.skill_gate("handstand"))
        rd.bus = FakeSample({"build": "replica-0232-feetech-control.62", "policy_enabled": True}, 1.0)
        self.assertIn("部署合同", svc.skill_gate("hop_stable"))


class WithBuild:
    """测试模型库用的假 robotd，busStatus 带上 build。"""

    def __init__(self, runtime, build):
        self.runtime, self.build = runtime, build
        self.features = None

    async def __call__(self, method, params=None, timeout=2.0):
        r = await self.runtime(method, params, timeout)
        if method == "robot.busStatus" and isinstance(r, dict):
            r = dict(r, build=self.build)
            if self.features is not None:
                r["control_features"] = dict(self.features)
        return r


class Library(test_models.LibraryTest):
    """(c) 跟模型库连起来。"""

    def new_service(self):
        svc = super().new_service()
        self.rpc = WithBuild(self.runtime, "replica-0232-feetech-control.66")
        svc.rpc = self.rpc
        self.motions = S.MoreMotions(self.rd, None, models=svc, state_dir=self.state, root=self.root)
        return svc

    def driver64(self):
        self.rpc.build = S.CONTROL66
        self.rpc.features = {"laser_track": True, "follow": True, "autonomous": True, "quiet_defaults": True,
                             "skill_feetech_p": True}
        self.rd.bus = FakeSample({"build": S.CONTROL66, "control_features": dict(self.rpc.features)}, 1.0)

    def sent_skills(self):
        return [p for m, p in self.runtime.calls if m == "robot.setSkill"]

    async def pack_item(self, key):
        v = await self.view()
        return next(a for a in v["actions"] if (a.get("pack") or {}).get("key") == key)

    # 真实随包 ZIP + test_models.Runtime。只模拟主程序、助手和 ONNX 预检。
    def shipped_service(self, build=S.CONTROL69):
        self.service = self.new_service()
        self.service.bundled = BUNDLED_DIR
        self.service.auto_helper = lambda: True
        self.rpc.build = build
        self.rpc.features = {"skill_feetech_p": True} if build == S.CONTROL69 else {}

    def shipped_record(self, marker):
        return json.loads((self.state / "models/actions" / marker).read_text(encoding="utf-8"))

    def assert_four_registered_once(self):
        sent = self.sent_skills()
        names = {"crouch", "idle_chest", "hop_stable", "handstand"}
        self.assertCountEqual([p["name"] for p in sent], names)
        self.assertTrue(names.issubset(self.runtime.known_skills))
        for marker, keys in ((BUNDLED_MARK, {"crouch", "idle_chest"}), (S.MARK, {"hop_stable", "handstand"})):
            record = self.shipped_record(marker)
            self.assertCountEqual(record["seeded"], keys)
            self.assertEqual({k: v["state"] for k, v in record["auto"].items()}, dict.fromkeys(keys, "done"))
            for key in keys:
                row = next(p for p in sent if p["name"] == key)
                path = self.service.actions_dir / record["auto"][key]["id"] / "policy.onnx"
                self.assertEqual(self.service._local(row["path"]), path)
                self.assertEqual(self.runtime.loaded[key], row["path"])
                folder = S.DIR if marker == S.MARK else BUNDLED_DIR
                with zipfile.ZipFile(folder / (key + ".zip")) as z:
                    self.assertEqual(path.read_bytes(), z.read("policy.onnx"))
        for motion in S.MOTIONS:
            row = next(p for p in sent if p["name"] == motion.skill)
            self.assertEqual({k: row[k] for k in motion.spec}, motion.spec)
            self.assertEqual(row["feetech_p"], 0)
        self.assertEqual(self.runtime.binds, test_models.DEFAULT)
        self.assertFalse([m for m, _ in self.runtime.calls if m in ("pad.bind", "robot.do", "robot.enable")])

    async def test_shipped_boot_without_opening_actions_then_restart(self):
        self.shipped_service()
        await self.service.auto_install_once()  # 故意不调 view()，模拟没人打开动作页。
        self.assert_four_registered_once()
        self.shipped_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assert_four_registered_once()

    async def test_shipped_waits_for_compatible_build(self):
        self.shipped_service("replica-0232-feetech-control.62")
        await self.service.auto_install_once()
        self.assertEqual(self.sent_skills(), [])
        self.shipped_service("unknown-driver")
        await self.service.auto_install_once()
        self.assertFalse({"handstand", "hop_stable"} & {p["name"] for p in self.sent_skills()})
        self.shipped_service()
        await self.service.auto_install_once()
        self.assert_four_registered_once()

    async def test_shipped_restart_keeps_uninstalled_and_deleted_choices(self):
        self.shipped_service()
        await self.service.auto_install_once()
        self.assert_four_registered_once()
        auto = self.shipped_record(S.MARK)["auto"]
        for row in auto.values():
            await self.service.handle({"op": "action_uninstall", "id": row["id"]})
        await self.service.handle({"op": "delete", "id": auto["hop_stable"]["id"]})
        self.shipped_service()
        self.assertFalse(await self.service.auto_install_once())
        actions = {a["id"]: a for a in (await self.view())["actions"]}
        self.assertNotIn(auto["hop_stable"]["id"], actions)
        self.assertEqual(actions[auto["handstand"]["id"]]["state"], "none")
        self.assertEqual(len(actions), 3)
        self.assertFalse({"handstand", "hop_stable"} & set(self.runtime.known_skills))
        self.assertEqual(len(self.sent_skills()), 4)

    async def test_driver_change_during_preflight_must_not_register(self):
        self.shipped_service()
        hop = await self.pack_item("hop_stable")
        def driver_change(path):
            self.rpc.build = S.STRICT_BUILDS[-1]
            return {"valid": True}
        self.service.validator = driver_change
        with self.assertRaises(ModelError) as error:
            await self.service.handle(dict(op="action_install", id=hop["id"]), by=AUTO_BY)
        self.assertEqual(error.exception.code, "needs_contract_driver")
        self.assertFalse(self.sent_skills())

    async def check_pending_repair(self, missing):
        self.shipped_service()
        paths = {}
        for motion in S.MOTIONS:
            item = await self.pack_item(motion.key)
            path = self.service._local(item["path"])
            if missing:
                path.unlink()
            else:
                path.write_bytes(b"truncated")
            paths[motion.key] = path
        self.runtime.torque = True
        await self.service.auto_install_once()
        self.assertFalse(self.sent_skills())
        for path in paths.values():
            self.assertEqual(path.read_bytes() if path.exists() else None, None if missing else b"truncated")
        self.runtime.torque = False
        self.shipped_service()
        await self.service.auto_install_once()
        self.assert_four_registered_once()
        for path in paths.values():
            copies = [f.read_bytes() for f in path.parent.glob(".before-repair-*")]
            self.assertEqual(copies, [] if missing else [b"truncated"])

    async def test_shipped_damaged_jump_and_handstand_restore_with_backups(self):
        await self.check_pending_repair(missing=False)

    async def test_shipped_missing_jump_and_handstand_restore_without_backups(self):
        await self.check_pending_repair(missing=True)

    async def old_public_actions(self):
        # 12.20 recorded only seeded keys for jump / handstand, with no id or opt-out flag.
        self.shipped_service()
        await self.view()
        marker = self.service.actions_dir / S.MARK
        rows = self.shipped_record(S.MARK)
        marker.write_text(json.dumps({"seeded": rows["seeded"]}), encoding="utf8")
        return {k: v["id"] for k, v in rows["auto"].items()}

    async def test_upgrade_adds_original_jump_and_handstand_once_using_existing_ids(self):
        ids = await self.old_public_actions()
        self.shipped_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assert_four_registered_once()
        self.assertEqual({k: v["id"] for k, v in self.shipped_record(S.MARK)["auto"].items()}, ids)
        await self.service.handle({"op": "action_uninstall", "id": ids["handstand"]})
        self.shipped_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertNotIn("handstand", self.runtime.known_skills)
        self.assertEqual(len(self.sent_skills()), 4)

    async def test_upgrade_preserves_deleted_or_duplicate_models(self):
        ids = await self.old_public_actions()
        await self.service.handle(dict(op="delete", id=ids["hop_stable"]))
        await self.service.import_package(S.DIR / "handstand.zip", kind="action")
        self.shipped_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual({p["name"] for p in self.sent_skills()}, {"crouch", "idle_chest"})
        self.assertFalse(self.shipped_record(S.MARK)["auto"])
        self.assertFalse((self.service.actions_dir / ids["hop_stable"]).exists())

    async def test_upgrade_does_not_silently_repair_an_inferred_entry(self):
        ids = await self.old_public_actions()
        path = self.service.actions_dir / ids["hop_stable"] / "policy.onnx"
        path.write_bytes(b"custom")
        self.shipped_service()
        await self.service.auto_install_once()
        self.assertEqual(path.read_bytes(), b"custom")
        self.assertNotIn("hop_stable", self.runtime.known_skills)
        with self.assertRaises(ModelError) as error:
            await self.service.handle(dict(op="action_install", id=ids["hop_stable"]))
        self.assertEqual(error.exception.code, "action_repairable")
        await self.service.handle(dict(op="action_repair", id=ids["hop_stable"], confirmed=True))
        self.assertFalse(await self.service.auto_install_once())
        self.assertNotIn("hop_stable", self.runtime.known_skills)
        await self.service.handle(dict(op="action_install", id=ids["hop_stable"]))
        self.assert_four_registered_once()

    async def test_kp_is_registered_with_the_action_and_changed_by_registering_again(self):
        """(g)"""
        self.driver64()
        hand = await self.pack_item("handstand")
        self.assertEqual(hand["pack"]["kp"]["walk_p"], 5)       # 走路模型合同里的 kp_fw
        self.assertTrue(hand["pack"]["kp"]["supported"])
        self.assertIsNone(hand["pack"]["kp"]["value"])
        await self.service.handle({"op": "action_install", "id": hand["id"]})
        self.assertEqual(self.sent_skills()[-1]["feetech_p"], 0, "no P set: the walk contract's")
        view = await self.motions.set_kp("handstand", 16, "测试")
        sent = self.sent_skills()[-1]
        self.assertEqual((sent["name"], sent["duration"], sent["feetech_p"]), ("handstand", 30.0, 16))
        self.assertEqual(json.loads((self.state / S.KP_FILE).read_text(encoding="utf-8")), {"handstand": 16})
        self.assertEqual(next(m for m in view["motions"] if m["key"] == "handstand")["kp"], 16)
        self.assertEqual((await self.pack_item("handstand"))["pack"]["kp"]["value"], 16)
        # 站着（没卸力）不能重新登记：拒，值不变
        self.runtime.torque = True
        calls = len(self.sent_skills())
        with self.assertRaises(S.Refusal) as ctx:
            await self.motions.set_kp("handstand", 12, "测试")
        self.assertIn("卸力", str(ctx.exception))
        self.assertEqual(self.motions.kp["handstand"], 16)
        self.assertEqual(len(self.sent_skills()), calls)
        self.runtime.torque = False
        # 改回跟走路一样：登记 0，文件里删掉
        await self.motions.set_kp("handstand", None, "测试")
        self.assertEqual(self.sent_skills()[-1]["feetech_p"], 0)
        self.assertEqual(json.loads((self.state / S.KP_FILE).read_text(encoding="utf-8")), {})
        # 一个新的 MoreMotions（Studio 重启）读回同一份
        await self.motions.set_kp("hop_stable", 8, "测试")          # 没装：只记下
        self.assertEqual(S.MoreMotions(self.rd, None, state_dir=self.state).kp, {"hop_stable": 8})
        for bad in (0, 33, 1.5, True, "16"):
            with self.subTest(bad=bad), self.assertRaises(S.Refusal):
                await self.motions.set_kp("handstand", bad, "测试")

    async def test_kp_needs_a_driver_reporting_skill_feetech_p(self):
        """(g) 主程序没报 skill_feetech_p（control_features 里没有）：不给设，装的时候也不带 feetech_p。"""
        self.rd.bus = FakeSample({"build": S.CONTROL66}, 1.0)
        with self.assertRaises(S.Refusal) as ctx:
            await self.motions.set_kp("handstand", 16, "测试")
        self.assertEqual(ctx.exception.code, "kp_unsupported")
        hop = await self.pack_item("hop_stable")
        self.assertFalse(hop["pack"]["kp"]["supported"])
        await self.service.handle({"op": "action_install", "id": hop["id"]})
        self.assertNotIn("feetech_p", self.sent_skills()[-1], "a driver without skill_feetech_p refuses the unknown key")
        # 以前存下的 P，换到不认的主程序上不让悄悄丢掉：装的时候拒，说清楚
        self.motions.kp["handstand"] = 12
        stand = await self.pack_item("handstand")
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({"op": "action_install", "id": stand["id"]})
        self.assertEqual(ctx.exception.code, "kp_unsupported")

    def test_walk_p_reads_the_walk_contract(self):
        self.assertEqual(S.walk_p(self.root), 5)
        self.assertIsNone(S.walk_p(self.root / "nowhere"))

    async def view(self):
        return await self.service.view()

    async def test_seeded_once_not_installed_and_annotated(self):
        v = await self.view()
        mine = {a["pack"]["key"]: a for a in v["actions"] if a.get("pack")}
        self.assertEqual(set(mine), {"handstand", "hop_stable"})
        self.assertTrue(all(a["state"] == "none" for a in mine.values()))
        self.assertFalse([p for m, p in self.runtime.calls if m == "robot.setSkill"])
        self.assertEqual(mine["hop_stable"]["name"], "跳跃")
        self.assertTrue(mine["hop_stable"]["pack"]["available"])
        # 删了不再放回来
        await self.service.handle({"op": "delete", "id": mine["handstand"]["id"]})
        self.service._bundled_checked = False
        v = await self.view()
        self.assertEqual({a["pack"]["key"] for a in v["actions"] if a.get("pack")}, {"hop_stable"})

    async def test_install_uses_the_contract_numbers_whatever_the_page_sends(self):
        v = await self.view()
        hop = next(a for a in v["actions"] if (a.get("pack") or {}).get("key") == "hop_stable")
        v = await self.service.handle({"op": "action_install", "id": hop["id"], "name": "fast", "duration": 9.0,
                                       "command": [2, 0, 0], "action_scale": 0.5})
        sent = [p for m, p in self.runtime.calls if m == "robot.setSkill"][-1]
        self.assertEqual((sent["name"], sent["duration"], sent["command"], sent["unwind"], sent["unwind_s"], sent["chain"],
                          sent["action_scale"]), ("hop_stable", 1.0, [1.0, 0.0, 0.0], [0.0, 0.0, 0.0], 0.3, False, 1.0))
        row = next(a for a in v["actions"] if a["id"] == hop["id"])
        self.assertEqual((row["state"], row["skill"]), ("loaded", "hop_stable"))
        # 绑键走原来的路
        v = await self.service.handle({"op": "bind", "button": "rb", "skill": "hop_stable", "replace": True})
        self.assertEqual(self.runtime.binds["rb"], "hop_stable")

    async def test_contract_strict_driver_refuses_every_action(self):
        v = await self.view()
        hop = next(a for a in v["actions"] if (a.get("pack") or {}).get("key") == "hop_stable")
        self.assertTrue(hop["pack"]["available"])
        self.rpc.build = "replica-0232-feetech-control.62"
        v = await self.view()
        hop = next(a for a in v["actions"] if a["id"] == hop["id"])
        self.assertFalse(hop["pack"]["available"])
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({"op": "action_install", "id": hop["id"]})
        self.assertEqual(ctx.exception.code, "needs_contract_driver")
        # 普通动作（深蹲这类）一样拒
        from tests.test_model_actions import SKILL_TOML, make_zip
        pkg = make_zip(Path(self.tmp.name) / "crouch.zip", {"policy.onnx": b"crouch-model", "skill.toml": SKILL_TOML})
        v = await self.service.import_package(pkg, "", kind="action")
        crouch = v["actions"][-1]
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({"op": "action_install", "id": crouch["id"], "name": "crouch", "duration": 3.0})
        self.assertEqual(ctx.exception.code, "needs_contract_driver")
        self.assertFalse([p for m, p in self.runtime.calls if m == "robot.setSkill"])

    async def test_unknown_driver_refuses_the_three_but_not_other_actions(self):
        self.rpc.build = "replica-imu-verify-control.48"
        v = await self.view()
        hop = next(a for a in v["actions"] if (a.get("pack") or {}).get("key") == "hop_stable")
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({"op": "action_install", "id": hop["id"]})
        self.assertEqual(ctx.exception.code, "motion_unavailable")


try:
    from tests.test_pad import P, PadTestBase
except Exception:  # noqa: BLE001
    PadTestBase = None


@unittest.skipIf(PadTestBase is None, "pad fixtures unavailable")
class PadGate(PadTestBase if PadTestBase is not None else unittest.TestCase):
    """(f) 手柄页 / 动作页的「做」走 pad_drive 的 skill；倒立 / 跳的闸挂在 skill_gate 上。"""

    def test_gate_reason_shows_on_the_button_and_refuses_the_press(self):
        from tests.test_pad import MotionTest
        self.ops.skill_gate = lambda name: "先把鸭子倒过来" if name == "kick_left" else None
        MotionTest.pose(self, "policy")
        sk = {s["name"]: s for s in self.ops.snapshot()["motion"]["skills"]}
        self.assertFalse(sk["kick_left"]["ok"])
        self.assertEqual(sk["kick_left"]["why"], "先把鸭子倒过来")
        self.assertTrue(sk["kick_right"]["ok"])
        with self.assertRaises(P.Refused) as cm:
            self.ops.handle({"op": "skill", "name": "kick_left"})
        self.assertIn("倒过来", str(cm.exception))
        self.ops.handle({"op": "skill", "name": "kick_right"})
        self.assertEqual(self.robot.calls[-1], ("robot.do", {"skill": "kick_right"}))


if __name__ == "__main__":
    unittest.main()
