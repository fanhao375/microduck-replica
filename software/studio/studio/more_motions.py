"""「动作」页里的两个动作：倒立、跳跃（模型包在 more-motions/）。

怎么跑：两个模型都是 61 维观测 / 14 维动作、关节顺序和站姿 HOME 跟走路模型一样，所以就用主程序现成的
动作表（[[policy.skill]]，robot.setSkill 登记、robot.do 触发、pad.bind 绑键）。动作表一条的写法正好装得下训练时的
试跑流程：
  跳跃：command = [1, 0, 0]（跳的触发）跑 duration 秒 → unwind = [0, 0, 0] 跑 unwind_s 秒（头回中、收住）
        → 主程序自己交回走路模型（continuous walk）。起跳前要在走路模型、零速站着（walk_zero）。
  倒立：command 全 0；先把鸭子倒过来拿稳，再开始；它自己找平衡。最长 HANDSTAND_S 秒，随时可以停。
幅度 1.0（action_scale 1.0，按动作单独设，不动走路的设置）；没有 EMA（不放合同 = 主程序不做 EMA）；头滤波 0.5 是
主程序全局默认，跟合同一样。**腿滤波对不上**：合同要 1.0（不滤），主程序没有按动作单独设滤波的地方，动作用的是
全局的 0.7（卡上配置没写，主程序默认）。要完全照合同只能再改主程序，这一版没改，在页面上写明了。

主程序版本：Studio 装的动作只有 ONNX、旁边没有部署合同。配套驱动 .60 / .61 / .62 的
selftrained_profile.rs accept() 要求动作表里每个模型都有合同，登记一个这样的动作，下次启动 / 重新加载时整套模型连走路都
起不来。control.66 只要求固定槽（走路、站、坐站、捡球）有合同，动作照 0.15.1 线的老规矩跑。所以：
这两个动作只在 control.66 / .68 上能装能用；要求合同的那几版上任何动作都不让装（深蹲、抖一抖也一样），页面写明先换配套驱动。

安全规矩：
- **除了按手柄 Start、或者在页面上点「停止」，什么都不许让鸭子退出模型接管**（robot.enable off / 关策略）。
  跳的时候主程序的摔倒判断会短暂翻成 fallen、重力 z 也会掠过阈值，所以 Studio 不看这些自己叫停：动作跑完它自己的
  时长，跳是 command + unwind 后主程序自己交回走路模型，倒立是到 HANDSTAND_S 秒主程序像别的动作一样交回，Studio 不插手。
- 停：手柄 Start、页面「停止」（robot.stop + robot.enable off），什么时候都能按，不排队。
- 实时状态照样订阅（10 Hz）：只用来知道哪个动作正在做（页面显示、改舵机 P 时判忙），并把做动作时看到的倾斜 / 主程序
  报摔倒记进日志，**不据此叫停**。
- 从 Studio 点「做」之前先判：跳要在走路模型上、摇杆松开（零速）、站正；倒立要已经倒过来。没过就不发（只是不开始，
  开始以后不管）。
- 不会自己开始：只在有人点 / 按键时做。开机不会动；装上（登记）也不会动。

舵机 P（要 control.66）：倒立的训练名里有 kp16。飞特上主程序一上力就把走路模型合同里的 P（kp_fw）写进
每颗舵机的 RAM P（HD1910 50 号）。control.66 起动作表一条可以带 feetech_p：这个动作开始时写进去，
结束 / 叫停 / 摔倒 / 卸力 / 主程序停时写回走路的 P（RAM，不动 EEPROM）。这里每个动作可以设一个 P（默认 = 走路的 P，
不改），存在 Studio 的状态目录里，装上（登记）时一起登记；已经装上的动作改了 P 要重新登记一次，所以要先卸力。
训练里的 kp 跟飞特固件的 P 单位不一定一样，页面上写明了。
"""
import asyncio
import hashlib
import json
import re
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .rpc import call_once

DIR = Path(__file__).resolve().parent / "more-motions"
MARK = ".more-motions.json"
HANDSTAND_S = 30.0

# 核对过动作表写法、实时状态里有 policy 标签和重力的主程序。别的版本一律「用不了」，并写明原因。
CONTROL66 = "replica-0232-feetech-control.66"
CONTROL68 = "replica-0232-feetech-control.68"      # .66 的主程序原样换了身份（新东西在 padd：手柄按键设置）
CONTROL69 = "replica-0232-feetech-control.69"      # .68 + 情绪时嘴跟着动、总线抖一下后一次 Start 就能上力（动作表写法没变）
SUPPORTED_BUILDS = {
    CONTROL69: None,
    CONTROL68: None,
    CONTROL66: None,
}
# 这几版主程序要求动作表里每个模型旁边都有部署合同（selftrained_profile.rs accept()）：Studio 装的动作只有 ONNX，
# 一登记，下次启动 / 重新加载时整套模型（连走路）都起不来。在这些主程序上任何「更多动作」都不让装，换配套驱动再装。
STRICT_BUILDS = ("replica-0211-feetech-control.60", "replica-0232-feetech-control.61", "replica-0232-feetech-control.62")
STRICT_REASON = ("这个主程序（{build}）要求每个动作模型旁边都有部署合同；装上 Studio 的动作，下次启动时连走路都会起不来。"
                 "先在「设置 → 配套驱动」装新版配套驱动（control.69）再装动作")

STATE_FRESH_S = 1.0       # 开始前读到的实时状态不能比这旧
# 只用于「开始之前」的判定（开始以后不据此叫停）。robot.state 的 safety.gravity 和 robotd 日志
# 「the fall verdict changed … gravity_z=」是同一个量（duck-control safety.rs：sensors.imu.gravity，机身坐标系的
# 投影重力，站正约 [0, 0, -1]，z 高过 fall_gravity_z 一段时间判摔倒）。日志只在判断翻转时写，所以真机上
# fallen=false 那几行的 -0.52…-0.54 是「刚回到阈值以内」那一刻的值，不是稳稳站着的值。
HOP_START_Z = -0.8        # 跳之前要站正：重力 z 低过这个（倾斜不到约 37°）
HAND_START_Z = 0.5        # 倒立之前要倒过来：重力 z 高过这个（倒着约 +1）
HOP_TILT_Z = -0.5         # 只记日志：跳的时候重力 z 高过这个（倾斜超过 60°）记一笔
HAND_TILT_Z = 0.3         # 只记日志：倒立中重力 z 低过这个记一笔
ZERO_TWIST = 0.05
TICK_S = 0.1


@dataclass(frozen=True)
class Motion:
    key: str
    skill: str
    title: str
    kind: str                 # hop / handstand
    sha256: str
    spec: dict = field(hash=False)
    how: str = ""


MOTIONS = (
    Motion("handstand", "handstand", "倒立", "handstand",
           "d8bc24da4ca5585963e1ac2a4dbde9704f64bd38a26ff5f82f8c82630a2381b2",
           {"duration": HANDSTAND_S, "command": [0.0, 0.0, 0.0], "unwind": [0.0, 0.0, 0.0], "unwind_s": 0.0,
            "chain": False, "action_scale": 1.0, "gain_ratio": 1.0},
           "先按 Start 让它站好，再用手把鸭子抱起来、倒过来拿稳（头朝下），然后点「做」或按绑的键；它自己找平衡。"
           f"最长 {HANDSTAND_S:.0f} 秒，到时间主程序交回走路模型（Studio 不会自己叫停）；"
           "要停：点「停止」或手柄 Start。时间到之前把鸭子翻回来拿稳。"),
    Motion("hop_stable", "hop_stable", "跳跃", "hop",
           "ddc7f7a0221b5c3e0cfa1d7cc392bba3e270a348b9cf21d66bef3cd7eff37bca",
           {"duration": 1.0, "command": [1.0, 0.0, 0.0], "unwind": [0.0, 0.0, 0.0], "unwind_s": 0.3,
            "chain": False, "action_scale": 1.0, "gain_ratio": 1.0},
           "按 Start 站好、松开摇杆原地站着，再点「做」或按绑的键：往前跳 1 秒，0.3 秒收住、头回中，接着走路。"),
)
BY_SKILL = {m.skill: m for m in MOTIONS}
BY_SHA = {m.sha256: m for m in MOTIONS}
SKILL_CN = {m.skill: m.title for m in MOTIONS}


class Refusal(ValueError):
    def __init__(self, message, *, code="motion", status=409):
        super().__init__(message)
        self.code, self.status = code, status


def availability(build):
    """(能不能用, 原因, 说明)。build 是 robot.busStatus 里的 build。"""
    if not isinstance(build, str) or not build:
        return False, "读不到主程序版本，不能确认这两个动作能跑", None
    if build in STRICT_BUILDS:
        return False, STRICT_REASON.format(build=build), None
    if build not in SUPPORTED_BUILDS:
        return False, f"主程序 {build} 跑不了这两个动作：先在「设置 → 配套驱动」装新版配套驱动（control.69）", None
    return True, None, SUPPORTED_BUILDS[build]


def _gz(state):
    g = (state.get("safety") or {}).get("gravity") if isinstance(state, dict) else None
    if isinstance(g, list) and len(g) == 3 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in g):
        return float(g[2])
    return None


def _label(state):
    p = state.get("policy") if isinstance(state, dict) else None
    return p.split(":", 1)[0] if isinstance(p, str) else None


def start_refusal(motion, state, bus):
    """从 Studio 开始一个动作之前的判定：回 None = 可以做，否则是写给人看的原因。state 是 robot.state 一帧。"""
    if not isinstance(bus, dict) or bus.get("policy_enabled") is not True:
        return "先按 Start 让它站好（走路模型在跑）再做"
    gz = _gz(state)
    if gz is None:
        return "实时状态里读不到 IMU 方向，不能判断姿态"
    if motion.kind == "hop":
        if _label(state) not in ("walk", "stand"):
            return "要在走路模型上原地站着才能跳（现在是 %s）" % (state.get("policy") or "不知道")
        twist = ((state.get("move") or {}).get("requested")) or [0, 0, 0]
        if not isinstance(twist, list) or any(not isinstance(v, (int, float)) or abs(v) > ZERO_TWIST for v in twist):
            return "先松开摇杆，让它原地站着（零速）再跳"
        if (state.get("safety") or {}).get("fallen") is True or gz > HOP_START_Z:
            return "鸭子没站正，扶正了再跳"
        return None
    if gz < HAND_START_Z:
        return "先把鸭子抱起来倒过来拿稳（头朝下），再开始倒立"
    return None


class Watch:
    """看着正在做的动作：只记「哪个在做」和做的时候看到了什么，**从不叫停**。
    只吃实时状态帧，不碰 IO（好测）。feed 回的是一条要记进日志的观察（或 None），不是叫停的原因。"""

    def __init__(self):
        self.running = None       # 正在做的动作的 skill 名
        self.last_t = None
        self.last_at = None
        self.last_gz = None
        self.noted = False        # 这一次动作的倾斜 / 摔倒已经记过一笔

    def feed(self, frame, now):
        if not isinstance(frame, dict):
            return None
        t = frame.get("t")
        if t is not None and t == self.last_t:
            return None
        self.last_t = t
        label = _label(frame)
        gz = _gz(frame)
        motion = BY_SKILL.get(label)
        if motion is not None:
            if self.running != motion.skill:
                self.running, self.noted = motion.skill, False
            self.last_at, self.last_gz = now, gz
            if motion.kind == "hop":
                odd = (frame.get("safety") or {}).get("fallen") is True or (gz is not None and gz > HOP_TILT_Z)
            else:
                odd = gz is not None and gz < HAND_TILT_Z
            if odd and not self.noted:
                self.noted = True
                return (f"「{motion.title}」做的时候姿态偏了（重力 z={gz if gz is None else round(gz, 2)}，"
                        f"主程序摔倒判断={(frame.get('safety') or {}).get('fallen')}）：只记下，没有叫停")
            return None
        self.running, self.noted = None, False
        return None

    def stale(self, now):
        """实时状态断了也不叫停；留着这个名字给老调用方，永远回 None。"""
        return None


KP_FILE = "more-motion-kp.json"
KP_MIN, KP_MAX = 1, 32          # 飞特固件 P 的范围（主程序也只认这么多）
ROBOTD_TOML = "/etc/robot/feetech-ft5/robotd.toml"
KP_UNIT_NOTE = "训练名里的 kp16 是仿真里的数，跟飞特舵机固件的 P 不一定是同一个单位；先在手里试，再放到地上"


def walk_p(root="/"):
    """走路模型合同里的舵机 P（model.actuators[0].kp_fw）：主程序一上力写进每颗舵机的就是它。读不到回 None。"""
    try:
        import tomllib
        base = Path(root)
        cfg = tomllib.loads((base / ROBOTD_TOML.lstrip("/")).read_text(encoding="utf-8"))
        walk = (cfg.get("policy") or {}).get("walk")
        if not isinstance(walk, str) or not walk.startswith("/"):
            return None
        contract = json.loads((base / walk.lstrip("/")).parent.joinpath("deployment-contract.json").read_text(encoding="utf-8"))
        p = contract["model"]["actuators"][0]["kp_fw"]
        if isinstance(p, bool) or not isinstance(p, (int, float)) or float(p) != int(p) or not KP_MIN <= int(p) <= KP_MAX:
            return None
        return int(p)
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def kp_supported(bus):
    feats = bus.get("control_features") if isinstance(bus, dict) else None
    return isinstance(feats, dict) and feats.get("skill_feetech_p") is True


class MoreMotions:
    def __init__(self, rd, log, models=None, call=None, clock=time.monotonic, state_dir=None, root="/"):
        self.rd, self.log, self.models, self.clock = rd, log, models, clock
        self.call = call
        self.root = root
        self.kp_path = Path(state_dir) / KP_FILE if state_dir else None
        self.kp = self._load_kp()
        self.watch = Watch()
        self.last_stop = None
        self._seen_at = None
        if models is not None:
            models.action_policy = self.action_policy
            models.action_annotate = self.annotate
            models.extra_seed = self.seed

    # ── 主程序版本 ──
    def _build(self, snap=None):
        bus = (snap or {}).get("bus") if snap is not None else getattr(getattr(self.rd, "bus", None), "value", None)
        return bus.get("build") if isinstance(bus, dict) else None

    def available(self, snap=None):
        return availability(self._build(snap))

    # ── 模型库的三个钩子（models.py） ──
    def action_policy(self, item, args, snap):
        """装上时：认出是这两个就用固定参数（照训练方的合同），不让页面改；主程序版本不对就拒。
        任何动作（包括深蹲、抖一抖）在要求合同的主程序上都拒：装上会让整套模型起不来。"""
        from .models import ModelError
        build = self._build(snap)
        if build in STRICT_BUILDS:
            raise ModelError(STRICT_REASON.format(build=build), status=409, code="needs_contract_driver")
        motion = BY_SHA.get(item.get("sha256"))
        if motion is None:
            return args
        ok, reason, _ = self.available(snap)
        if not ok:
            raise ModelError(reason, status=409, code="motion_unavailable")
        spec = dict(motion.spec, op="action_install", id=item.get("id"), name=motion.skill)
        if kp_supported((snap or {}).get("bus")):
            spec["feetech_p"] = self.kp.get(motion.key) or 0      # 0 = 走路模型的 P（主程序清掉这一项）
        elif self.kp.get(motion.key):
            raise ModelError(f"给「{motion.title}」设了舵机 P {self.kp[motion.key]}，这个主程序（{self._build(snap)}）不认；"
                             "先把 P 改回「跟走路一样」，或装新版配套驱动（control.69）", status=409, code="kp_unsupported")
        return spec

    def annotate(self, sha256, snap):
        motion = BY_SHA.get(sha256)
        if motion is None:
            return None
        ok, reason, note = self.available(snap)
        return {"key": motion.key, "title": motion.title, "kind": motion.kind, "how": motion.how,
                "available": ok, "reason": reason, "note": note, "spec": dict(motion.spec),
                "legs_filter_note": "合同要腿不滤波（1.0），主程序给动作用的是全局腿滤波（默认 0.7）",
                "kp": {"value": self.kp.get(motion.key), "walk_p": walk_p(self.root),
                       "supported": kp_supported((snap or {}).get("bus")), "min": KP_MIN, "max": KP_MAX,
                       "note": KP_UNIT_NOTE}}

    def seed(self):
        """把两个包放进「我的动作」（只进库，不登记、不自动装）。只放一次：删了不再放。线程里跑。"""
        models = self.models
        if models is None or not DIR.is_dir():
            return
        with models._disk_lock:
            try:
                models._init_actions_dir()
                marker = models.actions_dir / MARK
                done = set()
                if marker.exists():
                    rows = json.loads(marker.read_text(encoding="utf-8")).get("seeded")
                    if not isinstance(rows, list) or not all(isinstance(r, str) for r in rows):
                        raise ValueError("记录格式不对")
                    done = set(rows)
            except (OSError, ValueError) as exc:
                self._note(f"动作包的记录读不出来，这次不放：{exc}", "warn")
                return
            have = set()
            for child in models.actions_dir.iterdir():
                meta = child / ".studio-model.json"
                if re.fullmatch(r"[a-f0-9]{32}", child.name) and meta.is_file():
                    try:
                        have.add(json.loads(meta.read_text(encoding="utf-8")).get("sha256"))
                    except (OSError, ValueError):
                        continue
            for motion in MOTIONS:
                package = DIR / (motion.key + ".zip")
                if motion.key in done or not package.is_file():
                    continue
                try:
                    with zipfile.ZipFile(package) as z:
                        digest = hashlib.sha256(z.read("policy.onnx")).hexdigest()
                    if digest != motion.sha256:
                        raise ValueError("包里的模型跟记下的 sha256 不一样")
                    if digest not in have:
                        models._install_action(package, motion.title)
                        self._note(f"动作「{motion.title}」已放进动作库（还没装到鸭子上）")
                    done.add(motion.key)
                    from .models import _atomic_json
                    _atomic_json(marker, {"seeded": sorted(done)})
                except Exception as exc:  # noqa: BLE001  放不进去只记日志，下次再试
                    self._note(f"动作「{motion.title}」没放进动作库：{exc}", "warn")

    # ── 开始之前（手柄页 / 动作页的「做」都走 pad_drive 的 skill，这里是它的闸） ──
    def skill_gate(self, skill):
        motion = BY_SKILL.get(skill)
        if motion is None:
            return None
        ok, reason, _ = self.available()
        if not ok:
            return reason
        sample = getattr(self.rd, "state", None)
        state = getattr(sample, "value", None)
        age = sample.age() if sample is not None else None
        if not isinstance(state, dict) or age is None or age > STATE_FRESH_S:
            return "读不到鸭子现在的姿态（实时状态没来），等一两秒再点"
        return start_refusal(motion, state, getattr(getattr(self.rd, "bus", None), "value", None))

    # ── 舵机 P ──
    def _load_kp(self):
        if self.kp_path is None or not self.kp_path.is_file():
            return {}
        try:
            data = json.loads(self.kp_path.read_text(encoding="utf-8"))
            return {k: v for k, v in data.items() if k in {m.key for m in MOTIONS}
                    and isinstance(v, int) and not isinstance(v, bool) and KP_MIN <= v <= KP_MAX}
        except (OSError, ValueError, AttributeError) as exc:
            self._note(f"动作的舵机 P 设置读不出来，按「跟走路一样」：{exc}", "warn")
            return {}

    def _save_kp(self):
        if self.kp_path is None:
            return
        from .models import _atomic_json
        _atomic_json(self.kp_path, dict(sorted(self.kp.items())))

    async def set_kp(self, key, p, by):
        """给一个动作设舵机 P（None = 跟走路一样）。已经装在鸭子上就重新登记一次（要卸力，走模型库的装法和回滚），
        没装就只记下，装上时一起登记。回 view()。"""
        motion = next((m for m in MOTIONS if m.key == key), None)
        if motion is None:
            raise Refusal("没有这个动作", code="bad_args", status=400)
        if p is not None and (isinstance(p, bool) or not isinstance(p, int) or not KP_MIN <= p <= KP_MAX):
            raise Refusal(f"舵机 P 要是 {KP_MIN}–{KP_MAX} 的整数，或者「跟走路一样」", code="bad_args", status=400)
        if self.watch.running is not None:
            raise Refusal("这个动作正在做，停下来再改", code="busy")
        bus = getattr(getattr(self.rd, "bus", None), "value", None)
        if p is not None and not kp_supported(bus):
            raise Refusal("现在的主程序不能给动作单独设舵机 P：要装新版配套驱动（control.69）",
                          code="kp_unsupported")
        if self.kp.get(key) == p:
            return self.view()
        models = self.models
        installed = None
        if models is not None:
            snap = await models._snapshot()
            rows = [r for r in models._rows(snap.get("skills"), "skills")
                    if isinstance(r, dict) and r.get("name") == motion.skill]
            if rows:
                _, entries = await models._library(snap)
                installed = next((e for e in entries if e.get("kind") == "action" and e.get("sha256") == motion.sha256), None)
                if installed is None:
                    raise Refusal(f"鸭子上登记着「{motion.title}」，但动作库里找不到它的包，没改", code="not_found")
        old = self.kp.get(key)
        if p is None:
            self.kp.pop(key, None)
        else:
            self.kp[key] = p
        try:
            if installed is not None:
                await models.handle({"op": "action_install", "id": installed["id"], "name": motion.skill}, by=by)
            self._save_kp()
        except Exception as exc:
            if old is None:
                self.kp.pop(key, None)
            else:
                self.kp[key] = old
            reason = str(exc)
            if getattr(exc, "code", None) == "not_idle":
                reason = f"「{motion.title}」已经装在鸭子上，改舵机 P 要重新登记：先卸力再改（{exc}）"
            raise Refusal(reason, code=getattr(exc, "code", "kp_failed")) from exc
        self._note(f"动作「{motion.title}」的舵机 P：{'跟走路一样' if p is None else p}"
                   f"{'（已重新登记）' if installed is not None else '（装上时登记）'}（{by}）")
        return self.view()

    # ── 停 ──
    async def _rpc(self, method, params):
        if self.call is not None:
            return await self.call(method, params)
        return await call_once(self.rd.addr, method, params, timeout=2.0, name="动作", log=self.log)

    async def stop(self, why, by):
        """跟手柄 Start 一样：先清速度，再关策略（主程序会结束正在做的动作、回站姿）。两步都发，前一步失败也发后一步。"""
        errors = []
        for method, params in (("robot.stop", {}), ("robot.enable", {"on": False, "toggle": False})):
            try:
                r = await self._rpc(method, params)
                if isinstance(r, dict) and r.get("accepted") is False:
                    errors.append(f"{method}: {r.get('reason')}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{method}: {type(exc).__name__}: {exc}")
        self.last_stop = {"why": why, "by": by, "at": time.time(), "ok": not errors, "errors": errors}
        self._note(f"动作叫停：{why}（{by}）" + ("；" + "；".join(errors) if errors else ""),
                   "warn" if errors else "info")
        return self.last_stop

    def _note(self, text, level="info"):
        if self.log is None:
            return
        if hasattr(self.log, level):
            getattr(self.log, level)(text, cat="动作")
        elif hasattr(self.log, "write"):
            self.log.write(text, cat="动作")

    # ── 后台：这几个动作装在鸭子上时一直看着 ──
    def _loaded(self):
        pol = getattr(getattr(self.rd, "policies", None), "value", None)
        skills = pol.get("skills") if isinstance(pol, dict) else None
        return isinstance(skills, list) and any(s in BY_SKILL for s in skills)

    async def tick(self):
        """只观察：记下哪个动作在做、做的时候姿态偏了就记一笔日志。**从不叫停**（只有按手柄 Start
        或点「停止」才退出模型接管）。回的是记下的那条观察（测试用），不是叫停原因。"""
        now = self.clock()
        sample = getattr(self.rd, "state", None)
        seen = None
        if sample is not None and sample.at is not None and sample.at != self._seen_at:
            self._seen_at = sample.at
            seen = self.watch.feed(sample.value, now)
        # 动作装在鸭子上、或者正在做：一直订阅实时状态（页面显示哪个在做）
        setter = getattr(self.rd, "set_motion_guard", None)
        if setter is not None:
            setter(self._loaded() or self.watch.running is not None)
        if seen is not None:
            self._note(seen)
        return seen

    async def loop(self):
        try:
            await asyncio.to_thread(self.seed)
        except Exception as exc:  # noqa: BLE001
            self._note(f"动作包放进动作库时出错：{exc}", "warn")
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001  看门的循环不能停
                self._note(f"动作的看门循环出错：{type(exc).__name__}: {exc}", "warn")
            await asyncio.sleep(TICK_S)

    def view(self):
        ok, reason, note = self.available()
        return {"motions": [{"key": m.key, "skill": m.skill, "title": m.title, "kind": m.kind, "how": m.how,
                             "kp": self.kp.get(m.key)} for m in MOTIONS],
                "walk_p": walk_p(self.root),
                "kp_supported": kp_supported(getattr(getattr(self.rd, "bus", None), "value", None)),
                "available": ok, "reason": reason, "note": note, "running": self.watch.running,
                "last_stop": self.last_stop}
