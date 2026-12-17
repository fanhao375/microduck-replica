"""「手柄 → 按键设置」页的后端（像游戏的按键设置：每个功能一行、点「改」再按手柄上的键）。

谁说了算：**padd**（配套驱动 control.68 起）。设置存在卡上 /etc/robot/feetech-ft5/pad-keys.json（跟 pad-settings.json
同一个目录，重启、更新 Studio 都还在）；padd 每秒看一次这个文件，改了马上按新的来，网页关着手柄照样这么用。
Studio 只管改这个文件（root 小助手 pad-keys-set），两边都校验：这里先校一遍不让存坏的，padd 再校一遍，
文件坏了 padd 用默认的（跟没有这个文件一样）并在 /run/padd/pad-keys.json 里写明原因，手柄不会废掉。

锁死不能改的两个键：Start（进 / 出模型接管——主人的规矩：除了 Start 什么都不许让鸭子退出接管）和 Select（短按卸力、
按住 2 秒坐下关机）。这两个键不在设置里，也不能当组合键的一部分；文件里手写了 padd 也不认（整份退回默认）。
R3 是语音键：duck-echo 直接读 padd 映射里的 r3（右摇杆按下，按一下开 / 关听你说话），再放别的功能就是按一下两样一起做，
所以出厂不放、这里也不让放（padd 本身不拦，这一条是 Studio 比 padd 严的）。

一个功能放在几个键上：control.68 的 padd 见到这样的文件整份退回默认，所以这里照旧拦（页面先把重复的整理掉）；
control.69 起 padd 认（回执 features 里有 multi_key），这时两边都不拦。旧「动作」页绑过的键 + 出厂的十字左 / L3
在还没存过设置时就会这样（padd 的 legacy 那份），以前页面每次「改」都被「放在了两个键上」拦住（12-08 真机）。

文件格式（microduck-pad-keys/1，和 padd 的 keymap.rs 一一对应，test_pad_keys 核对两边规则一样）：
  {"schema": "microduck-pad-keys/1",
   "modifiers": ["lb"],                       修饰键（只能是 LB / RB / LT / RT）
   "keys": {"south": "do:ground_pick",         键 → 功能；没写的键 = 不用
            "lb+south": "do:yes"},             修饰键按住 + 键 = 组合键
   "sticks": {"lx": {"use": "walk_y", "invert": false, "scale": 1.0, "deadzone": 0.1}, "ly": …, "rx": …, "ry": …}}
功能：do:<技能名>（动作、导入的动作、倒立 / 跳跃、官方情绪、坐下 / 站起）、toggle:<开关>、sys:<系统功能>。

手柄上按开关：追激光、自主由 padd 自己发主程序指令；跟随、允许合唱、东张西望、开机打招呼要改主程序配置
（要 root），合唱开没开只在实时状态里——这几样 padd 写进 /run/padd/pad-requests.json（带序号），这里每 0.2 秒看一次，
照「玩法」页同一条路开 / 关，然后叫一声（开）或两声（关），没成就叫「疑问」。

按键测试：页面每秒在 padd 的映射接口上续一次「按键测试」（key_test，3 秒不续就自己结束）；这期间鸭子不动，
按任何键只在图上亮、显示会做什么；Select 照样能卸力（急停永远有效）。
"""
import asyncio
import json
import os
import re
import socket
import time
from pathlib import Path

from .emotions import CN as EMOTION_CN

SCHEMA = "microduck-pad-keys/1"
STATE_SCHEMA = "microduck-pad-keys-state/1"
FILE = "/etc/robot/feetech-ft5/pad-keys.json"
STATE = "/run/padd/pad-keys.json"
REQUESTS = "/run/padd/pad-requests.json"
MAPPING_SOCKET = "/run/padd/mapping.sock"
MAX_FILE = 64 * 1024
MAX_ENTRIES = 64

KEYS = ("south", "east", "west", "north", "lb", "rb", "du", "dd", "dl", "dr", "l3", "r3", "lt", "rt")
MODIFIER_KEYS = ("lb", "rb", "lt", "rt")
LOCKED_KEYS = ("start", "select", "home")
VOICE_KEYS = ("r3",)                   # 语音键（duck-echo）：不放别的功能
MULTI_KEY_FEATURE = "multi_key"        # padd 回执 features 里有它（control.69 起）：一个功能可以放在几个键上
AXES = ("lx", "ly", "rx", "ry")
STICK_USES = ("walk_x", "walk_y", "walk_yaw", "head_pitch", "head_yaw", "none")
TOGGLES = ("laser_track", "autonomous", "chorale", "follow", "chorale_accept", "idle", "greet")
STUDIO_TOGGLES = ("chorale", "follow", "chorale_accept", "idle", "greet")
DEFAULT_DEADZONE = 0.1
SKILL_RE = re.compile(r"^[a-z0-9_]{1,32}$")

KEY_CN = {"south": "A", "east": "B", "west": "X", "north": "Y", "lb": "LB", "rb": "RB", "du": "十字上", "dd": "十字下",
          "dl": "十字左", "dr": "十字右", "l3": "L3（左摇杆按下）", "r3": "R3（右摇杆按下）", "lt": "LT", "rt": "RT",
          "start": "Start", "select": "Select", "home": "Home"}
# 系统功能：(名字, 分组, 种类)。种类 press = 按一下就做；hold = 按住到时间才做；level = 按着才有用
SYSTEM = {
    "sys:head_mode": ("头模式（摇杆管头）", "走路", "press"),
    "sys:body_mode": ("身体模式（摇杆让身体倾斜、下蹲）", "走路", "press"),
    "sys:slow": ("慢速档（按住时走路速度减半）", "走路", "level"),
    "sys:walk_roller": ("切走路 / 轮滑（按住 3 秒）", "系统", "hold"),
    "sys:roller_action": ("轮滑：A 键蹲 / 转圈切换（按住 2 秒，只在轮滑）", "系统", "hold"),
    "sys:roller_stand": ("轮滑起身测试（只在轮滑）", "系统", "press"),
    "sys:reboot": ("重启全部舵机", "系统", "press"),
    "sys:mouth_chirp": ("张嘴 + 嘎一声", "动作", "level"),
    "sys:mouth_wheee": ("张嘴 + 一直「wheee」", "动作", "level"),
}
TOGGLE_CN = {"laser_track": "追激光", "autonomous": "自主", "follow": "跟随", "chorale": "合唱（开始 / 停止）",
             "chorale_accept": "允许合唱", "idle": "东张西望（小习惯）", "greet": "开机打招呼（小习惯）"}
STICK_CN = {"walk_x": "走路前后", "walk_y": "横移（左右平移）", "walk_yaw": "转向", "head_pitch": "头：抬头 / 低头",
            "head_yaw": "头：左右转", "none": "不用"}
AXIS_CN = {"lx": "左摇杆 左右", "ly": "左摇杆 上下", "rx": "右摇杆 左右", "ry": "右摇杆 上下"}


class PadKeysError(ValueError):
    def __init__(self, message, *, status=409):
        super().__init__(message)
        self.status = status


def _stick(use):
    return {"use": use, "invert": False, "scale": 1.0, "deadzone": DEFAULT_DEADZONE}


def factory():
    """出厂设置：跟以前手柄一模一样（五个动作键是飞特默认），再加两个动作：十字左 = 倒立、L3 = 跳跃。
    和 padd keymap.rs 的 Config::factory 一样；没有设置文件时 padd 按 Config::legacy 走：主程序配置 [pad] 里的五个动作键
    （以前在「动作」页绑的）+ 十字左 / L3 这两个，其余同出厂。"""
    return {"schema": SCHEMA, "modifiers": [],
            "keys": {"south": "do:ground_pick", "west": "do:roulade", "lb": "do:kick_left", "rb": "do:kick_right",
                     "dd": "do:sit_toggle", "north": "sys:head_mode", "east": "sys:body_mode", "du": "sys:walk_roller",
                     "dr": "sys:reboot", "rt": "sys:mouth_chirp", "lt": "sys:mouth_wheee",
                     "dl": "do:handstand", "l3": "do:hop_stable"},
            "sticks": {"lx": _stick("walk_y"), "ly": _stick("walk_x"), "rx": _stick("walk_yaw"), "ry": _stick("none")}}


def kind(function):
    """press / hold / level；不认识的功能抛 PadKeysError。"""
    if not isinstance(function, str):
        raise PadKeysError("功能要写成文字", status=400)
    if function.startswith("do:"):
        if not SKILL_RE.fullmatch(function[3:]):
            raise PadKeysError(f"动作名不对：{function}", status=400)
        return "press"
    if function.startswith("toggle:"):
        if function[7:] not in TOGGLES:
            raise PadKeysError(f"不认识的开关：{function}", status=400)
        return "press"
    if function in SYSTEM:
        return SYSTEM[function][2]
    raise PadKeysError(f"不认识的功能：{function}", status=400)


def _spec(text, modifiers):
    parts = text.split("+") if isinstance(text, str) else [None]
    for part in parts:
        if part in LOCKED_KEYS:
            raise PadKeysError(f"{KEY_CN[part]} 是锁定的键（Start 进出模型接管、Select 卸力 / 关机），不能设置", status=400)
        if part in VOICE_KEYS:
            raise PadKeysError(f"{KEY_CN[part]} 是语音键（duck-echo 按一下开 / 关听你说话），不能再放别的", status=400)
    if len(parts) == 1:
        if parts[0] not in KEYS:
            raise PadKeysError(f"不认识的键：{parts[0]}", status=400)
        return None, parts[0]
    if len(parts) == 2:
        m, k = parts
        if m not in KEYS or k not in KEYS:
            raise PadKeysError(f"不认识的键：{text}", status=400)
        if m not in modifiers:
            raise PadKeysError(f"{text}：{KEY_CN[m]} 没有设成修饰键", status=400)
        if m == k:
            raise PadKeysError(f"{text}：修饰键不能和自己组合", status=400)
        return m, k
    raise PadKeysError(f"组合键只能是「修饰键+键」：{text}", status=400)


def validate(cfg, multi_key=False):
    """完整校验（和 padd keymap.rs 的 from_json + validate 同一套规则，外加 R3 留给语音），回规整后的一份；不对就抛 PadKeysError。
    multi_key：padd 认一个功能放在几个键上（回执 features 里有 multi_key）时不拦重复的。"""
    if not isinstance(cfg, dict):
        raise PadKeysError("设置要是一个对象", status=400)
    extra = sorted(set(cfg) - {"schema", "modifiers", "keys", "sticks"})
    if extra:
        raise PadKeysError(f"不认识的项：{', '.join(extra)}", status=400)
    if cfg.get("schema") != SCHEMA:
        raise PadKeysError(f"schema 要是 {SCHEMA}", status=400)
    modifiers = cfg.get("modifiers", [])
    if not isinstance(modifiers, list):
        raise PadKeysError("modifiers 要是一个列表", status=400)
    for m in modifiers:
        if m in LOCKED_KEYS:
            raise PadKeysError(f"{KEY_CN[m]} 锁定了，不能当修饰键", status=400)
        if m not in MODIFIER_KEYS:
            raise PadKeysError(f"只有 LB / RB / LT / RT 能当修饰键：{m}", status=400)
    if len(set(modifiers)) != len(modifiers):
        raise PadKeysError("修饰键重复", status=400)
    keys = cfg.get("keys")
    if not isinstance(keys, dict):
        raise PadKeysError("keys 要是一个对象", status=400)
    if len(keys) > MAX_ENTRIES:
        raise PadKeysError("按键设置太多", status=400)
    seen = {}
    for spec, function in keys.items():
        m, _ = _spec(spec, modifiers)
        k = kind(function)
        if function in seen and not multi_key:
            raise PadKeysError(f"「{label(function)}」放在了两个键上（{seen[function]} 和 {spec}）", status=400)
        seen[function] = spec
        if m is not None and k != "press":
            raise PadKeysError(f"组合键 {spec_cn(spec)} 只能放按一下就做的功能（「{label(function)}」要按住）", status=400)
    in_use = [m for m in modifiers if any(_spec(s, modifiers)[0] == m for s in keys)]
    for m in in_use:
        own = keys.get(m)
        if own is not None and kind(own) != "press":
            raise PadKeysError(f"{KEY_CN[m]} 当了修饰键，它自己的功能只能是按一下就做的（「{label(own)}」要按住）", status=400)
    sticks = cfg.get("sticks")
    if not isinstance(sticks, dict) or set(sticks) != set(AXES):
        raise PadKeysError("sticks 要正好写 lx / ly / rx / ry 四个轴", status=400)
    uses = set()
    for axis in AXES:
        row = sticks[axis]
        if not isinstance(row, dict) or set(row) - {"use", "invert", "scale", "deadzone"}:
            raise PadKeysError(f"{AXIS_CN[axis]} 的设置认不出来", status=400)
        use = row.get("use")
        if use not in STICK_USES:
            raise PadKeysError(f"{AXIS_CN[axis]} 的用途不对", status=400)
        if not isinstance(row.get("invert"), bool):
            raise PadKeysError(f"{AXIS_CN[axis]} 的「反向」要是开 / 关", status=400)
        for name, low, high, cn in (("scale", 0.1, 1.0, "最大速度"), ("deadzone", 0.0, 0.5, "死区")):
            v = row.get(name)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not low <= v <= high:
                raise PadKeysError(f"{AXIS_CN[axis]} 的{cn}要在 {low}–{high} 之间", status=400)
        if use != "none":
            if use in uses:
                raise PadKeysError(f"两个摇杆轴都管「{STICK_CN[use]}」", status=400)
            uses.add(use)
    if "walk_x" not in uses:
        raise PadKeysError("至少要有一个摇杆轴管「走路前后」，不然鸭子走不了", status=400)
    return {"schema": SCHEMA, "modifiers": list(modifiers), "keys": dict(keys),
            "sticks": {a: {"use": sticks[a]["use"], "invert": sticks[a]["invert"], "scale": float(sticks[a]["scale"]),
                           "deadzone": float(sticks[a]["deadzone"])} for a in AXES}}


def spec_cn(spec):
    return " + ".join(KEY_CN.get(p, p) for p in str(spec).split("+"))


def label(function, names=None):
    if not isinstance(function, str):
        return str(function)
    if function.startswith("do:"):
        skill = function[3:]
        return (names or {}).get(skill) or SKILL_LABELS.get(skill) or skill
    if function.startswith("toggle:"):
        return TOGGLE_CN.get(function[7:], function)
    return SYSTEM.get(function, (function,))[0]


SKILL_LABELS = {"ground_pick": "捡东西", "roulade": "前滚翻", "kick_left": "踢左脚", "kick_right": "踢右脚",
                "sit_toggle": "坐下 / 站起", "handstand": "倒立", "hop_stable": "跳跃",
                "crouch": "深蹲", "idle_chest": "抖一抖", **EMOTION_CN}     # 官方情绪 13 个：主程序自己做（emotions.py）


def catalog():
    """页面左边的固定功能（动作那一组由页面按「动作」页的列表补齐）。"""
    rows = [{"id": f, "label": v[0], "group": v[1], "kind": v[2]} for f, v in SYSTEM.items()]
    rows.append({"id": "do:sit_toggle", "label": "坐下 / 站起", "group": "系统", "kind": "press"})
    rows += [{"id": "toggle:" + t, "label": TOGGLE_CN[t], "group": "开关", "kind": "press"} for t in TOGGLES]
    return {"functions": rows, "keys": [{"key": k, "label": KEY_CN[k], "modifier": k in MODIFIER_KEYS} for k in KEYS],
            "locked": [{"key": "start", "label": "Start", "does": "进 / 出模型接管（站起来、开始走、停下）"},
                       {"key": "select", "label": "Select", "does": "短按卸力（急停）；按住 2 秒坐下、卸力、关机"},
                       {"key": "r3", "label": "R3", "does": "语音：按一下开 / 关听你说话（duck-echo 在用）"}],
            "stick_uses": [{"use": u, "label": STICK_CN[u]} for u in STICK_USES],
            "axes": [{"axis": a, "label": AXIS_CN[a]} for a in AXES]}


class PadKeys:
    """读现状、存设置、按键测试、替 padd 执行要 root 的开关。"""

    REQUEST_MAX_AGE_S = 5.0
    POLL_S = 0.2

    def __init__(self, rd, log, helper=None, play=None, root="/", mapping_socket=None, clock=time.monotonic):
        self.rd, self.log, self.play, self.root, self.clock = rd, log, play, root, clock
        if helper is None:
            from . import helper as helper_module
            helper = helper_module
        self.helper = helper
        self.mapping_socket = mapping_socket or str(self._p(MAPPING_SOCKET))
        self._lock = asyncio.Lock()
        self._seen = {}            # padd 进程号 → 已经处理到的序号
        self._task = None
        self._toggling = False
        self.last_toggle = None

    def _p(self, path):
        return Path(self.root) / path.lstrip("/")

    def _read_json(self, path, limit=MAX_FILE):
        p = self._p(path)
        try:
            if p.stat().st_size > limit:
                return None, "文件太大"
            return json.loads(p.read_text(encoding="utf-8")), None
        except FileNotFoundError:
            return None, None
        except (OSError, ValueError, UnicodeError) as e:
            return None, f"{type(e).__name__}: {e}"

    def _alive(self, pid):
        if self.root != "/":
            return True                    # 台架 / 测试：假的根目录里没有 /proc
        return isinstance(pid, int) and os.path.exists(f"/proc/{pid}")

    def view(self):
        """页面要的全部：padd 现在按什么在走（effective）、卡上文件（file）、出厂设置、功能目录。"""
        state, state_err = self._read_json(STATE)
        supported = (isinstance(state, dict) and state.get("schema") == STATE_SCHEMA and self._alive(state.get("pid"))
                     and isinstance(state.get("config"), dict))
        bus = getattr(getattr(self.rd, "bus", None), "value", None)
        build = bus.get("build") if isinstance(bus, dict) else None
        why = None
        if not supported:
            why = ("手柄服务（padd）还不认按键设置：先到「设置 → 配套驱动更新」装新版配套驱动（control.69）"
                   if state is None and not state_err else f"读不了手柄服务的按键设置回执（{state_err or '格式不对'}）")
        effective = None
        features = []
        if supported:
            effective = {"config": state["config"], "source": state.get("source"), "error": state.get("error"),
                         "key_test": state.get("key_test") is True, "pid": state.get("pid")}
            features = [f for f in state.get("features") or [] if isinstance(f, str)]
        multi_key = supported and MULTI_KEY_FEATURE in features
        raw, file_err = self._read_json(FILE)
        file_view = {"exists": raw is not None or file_err is not None, "error": file_err}
        if raw is not None:
            try:
                file_view["config"] = validate(raw, multi_key=multi_key)
            except PadKeysError as e:
                file_view["error"] = str(e)
        return {"supported": supported, "why": why, "build": build, "effective": effective, "file": file_view,
                "factory": factory(), "catalog": catalog(), "last_toggle": self.last_toggle, "features": features,
                "multi_key": multi_key}

    async def save(self, cfg, by):
        """存设置（cfg = None：删掉文件，回到「没有设置」= 以前的样子）。存完等 padd 读到（最多 3 秒）。"""
        v = self.view()
        if cfg is not None:
            cfg = validate(cfg, multi_key=v["multi_key"])
        if not v["supported"]:
            raise PadKeysError(v["why"])
        async with self._lock:
            ok, result, detail = await asyncio.to_thread(self.helper.pad_keys_set, by, cfg)
        if not ok:
            reason = (detail or {}).get("reason") if isinstance(detail, dict) else None
            if result == "bad_verb":
                reason = "鸭子上的小助手太旧，不认按键设置：先装完整的 Studio 更新"
            raise PadKeysError(reason or f"没存成（{result}）")
        if self.log is not None:
            self.log.info("手柄按键设置：" + ("已保存" if cfg is not None else "删掉了设置文件（回到以前的样子）") + f"（{by}）",
                          cat="手柄", dedup=False)
        applied = False
        deadline = self.clock() + 3.0
        while self.clock() < deadline:
            st, _ = self._read_json(STATE)
            if isinstance(st, dict) and ((cfg is None and st.get("source") == "legacy")
                                         or (cfg is not None and st.get("source") == "file" and st.get("config") == cfg)):
                applied = True
                break
            await asyncio.sleep(0.1)
        return {"applied": applied, "view": self.view()}

    def _mapping_call(self, request, timeout=0.8):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(self.mapping_socket)
            s.sendall(json.dumps(request).encode() + b"\n")
            data = bytearray()
            deadline = time.monotonic() + timeout
            while b"\n" not in data:
                if time.monotonic() > deadline:
                    raise TimeoutError()
                chunk = s.recv(4096)
                if not chunk:
                    raise OSError("closed")
                data.extend(chunk)
                if len(data) > 65536:
                    raise OSError("too long")
            return json.loads(data.split(b"\n", 1)[0])
        finally:
            s.close()

    async def key_test(self, on):
        """按键测试开 / 续 / 关（页面开着时每秒续一次；3 秒不续 padd 自己结束）。"""
        if not isinstance(on, bool):
            raise PadKeysError("on 要是 true / false", status=400)
        try:
            r = await asyncio.to_thread(self._mapping_call, {"op": "key_test", "on": on})
        except (OSError, ValueError, TimeoutError) as e:
            raise PadKeysError(f"连不上手柄服务（padd）：{type(e).__name__}") from e
        if not isinstance(r, dict) or r.get("ok") is not True:
            raise PadKeysError("手柄服务不认按键测试：先装新版配套驱动（control.69）" if isinstance(r, dict) and r.get("version") == 1
                               and r.get("ok") is False else "手柄服务回的话认不出来")
        return {"key_test": r.get("key_test") is True}

    # ================= 替 padd 执行要 root 的开关 =================

    def start(self):
        if self._task is None:
            self._task = asyncio.create_task(self._watch())

    async def close(self):
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._task = None

    def pending(self, now_ms=None):
        """要执行的请求：[(pid, seq, toggle)]。只认 5 秒以内的（Studio 重启后不补做旧的）。"""
        data, _ = self._read_json(REQUESTS)
        if not isinstance(data, dict) or data.get("schema") != "microduck-pad-requests/1":
            return []
        pid, rows = data.get("pid"), data.get("requests")
        if not isinstance(pid, int) or not isinstance(rows, list):
            return []
        now_ms = time.time() * 1000 if now_ms is None else now_ms
        done = self._seen.get(pid, 0)
        out = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            seq, toggle, at = row.get("seq"), row.get("toggle"), row.get("at_ms")
            if (not isinstance(seq, int) or seq <= done or toggle not in STUDIO_TOGGLES
                    or not isinstance(at, (int, float)) or abs(now_ms - at) > self.REQUEST_MAX_AGE_S * 1000):
                if isinstance(seq, int) and seq > done:
                    self._seen[pid] = max(self._seen.get(pid, 0), seq)
                continue
            out.append((pid, seq, toggle))
        if out:
            self._seen[pid] = max(seq for _, seq, _ in out)
        return out

    async def _watch(self):
        while True:
            try:
                for _, seq, toggle in self.pending():
                    await self.run_toggle(toggle, f"手柄（padd 请求 #{seq}）")
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001  一次出错不能让这个循环停掉
                if self.log is not None:
                    self.log.warn(f"手柄开关请求处理出错：{type(e).__name__}: {e}", cat="手柄")
            await asyncio.sleep(self.POLL_S)

    async def _rpc(self, method, params, timeout=2.0):
        addr = getattr(self.rd, "addr", None)
        if addr is None:
            raise PadKeysError("没有主程序连接")
        from .rpc import call_once
        return await call_once(addr, method, params, timeout=timeout, name="按键设置", log=None)

    async def _beep(self, on):
        """开：叫一声；关：叫两声；没成：疑问。叫不出来不要紧。"""
        try:
            if on is None:
                await self._rpc("robot.sound", {"tag": "inquire"})
                return
            await self._rpc("robot.sound", {"tag": "chirp"})
            if not on:
                await asyncio.sleep(0.35)
                await self._rpc("robot.sound", {"tag": "chirp"})
        except Exception:  # noqa: BLE001
            pass

    async def run_toggle(self, toggle, by):
        """手柄上按了一个开关：照「玩法」页同一条路翻过来。回 (ok, on, 说明)。"""
        if toggle not in STUDIO_TOGGLES:
            raise PadKeysError("不认识的开关", status=400)
        on, ok, why = None, False, None
        try:
            if self.play is None:
                raise PadKeysError("这里没有玩法设置")
            snap = await self.play.snapshot()
            sw = snap.get("switches") or {}
            sections = snap.get("sections") or {}
            if toggle == "chorale":
                on = not bool(sw.get("chorale"))
                r = await self._rpc("robot.chorale", {"active": on})
                ok = not (isinstance(r, dict) and r.get("accepted") is False)
                why = None if ok else (r.get("reason") if isinstance(r, dict) else None)
            elif toggle in ("follow", "chorale_accept"):
                on = not bool(sw.get(toggle))
                fn = self.helper.follow_set if toggle == "follow" else self.helper.chorale_set
                ok_, result, detail = await asyncio.to_thread(fn, by, on)
                ok = bool(ok_)
                why = None if ok else ((detail or {}).get("reason") if isinstance(detail, dict) else result)
            else:
                section, key = ("idle", "enabled") if toggle == "idle" else ("audio", "greet")
                values = dict(((sections.get(section) or {}).get("values")) or {})
                if not values:
                    raise PadKeysError("读不了主程序配置")
                if toggle == "idle":
                    on = not bool(sw.get("idle"))
                else:
                    on = not bool(values.get(key))
                values[key] = on
                await self.play.set(section, values, by)
                ok = True
        except Exception as e:  # noqa: BLE001  手柄上按的，没成就叫「疑问」并记下原因
            ok, why = False, str(e) or type(e).__name__
        self.last_toggle = {"toggle": toggle, "on": on, "ok": ok, "why": why, "at": time.time()}
        if self.log is not None:
            text = f"手柄开关：{TOGGLE_CN[toggle]} → {'开' if on else '关'}" if on is not None else f"手柄开关：{TOGGLE_CN[toggle]}"
            (self.log.info if ok else self.log.warn)(text + ("" if ok else f"，没成：{why}") + f"（{by}）", cat="手柄", dedup=False)
        await self._beep(on if ok else None)
        return ok, on, why
