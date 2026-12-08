"""「玩法」页：追激光 / 跟随 / 自主 / 合唱的开关和主要设置，加 0.23.2 带来的「小习惯」开关。

开关：
- 追激光、自主、合唱（开始 / 停止）走主程序的指令（手柄页、顶栏同一套 pad.op，网页直接发），重启鸭子后是关的。
- 跟随、允许合唱、小习惯走主程序配置文件（root 小助手 play-set / follow-set / chorale-set）。

设置都落在官方 0.23.2 的配置段里（[follow] [laser] [autonomous] [chorale] [idle]，加 [audio] 的 greet 一项）。这里只读
（Studio 不是 root），写都交给小助手：只写跟默认不一样的项，一段全回到默认就整段删掉，文件逐字节回到改之前（配套驱动
「恢复旧的」要求配置没被改过）。键、范围、默认值和小助手 PLAY_SECTIONS 一一对应（test_play.py 核对两边一样）。

哪些马上生效、哪些要重启（照 robotd 的读法）：
- [follow]、[laser]：主程序每秒看一次配置文件有没有变，改了马上生效（follow.rs / laser.rs reload）。
- [autonomous] pad_idle_s：手柄服务每秒重读一次（padd-feetech autonomy.rs）。
- [chorale] accept、[idle]：control.66 起主程序每秒重读（live_play.rs，上报 control_features.live_play）→ 马上生效；
  更早的配套驱动只在启动时读 → 重启鸭子后生效。页面按主程序报的能力显示。
- [audio] greet：开机打招呼，本来就是主程序起来那一刻的事 → 下次开机生效。
- [laser] color（红 / 绿 / 都追）：只有报了 control_features.laser_color 的主程序（control.66 起）认这个键
  （0.23.2 线的老主程序把不认识的键丢掉、照旧追红色；更老的可能整份配置都不用），所以不支持时不让写。
- [laser] stop_m 默认 0.12：control.66 起飞特上不写就是 0.12（官方 0.25），搜索每秒 5 次（官方 1 次）。
- [camera_ae]（摄像头页）：自动曝光的快门 / 数字增益上限，mediad 每秒重读，马上生效；要主程序报 camera_ae。

开关的现状：只看手柄页后端的快照（1 秒一次，追激光看实时状态里有没有 laser 那一块）会显示错——主程序已经开了追激光，
页面还显示「关着」。所以每次读这一页都直接问主程序 robot.mode（追激光 / 自主），跟随 / 允许合唱看配置文件，合唱看实时状态；
页面点了以后马上连着读，直到看到新状态。
"""
import asyncio
import tomllib
from pathlib import Path

ROBOTD_TOML = "/etc/robot/feetech-ft5/robotd.toml"

# (类型, 默认, 下限 / 可选值, 上限)：和 deploy/microduck-helper 的 PLAY_SECTIONS 一样（测试核对）
SECTIONS = {
    "follow": {"feature": "follow", "live": True, "keys": {
        "enabled": ("bool", False), "target": ("enum", "any", ("any", "duck", "person")),
        "walk": ("bool", True), "duck_stop_m": ("float", 0.20, 0.15, 0.60),
        "person_stop_m": ("float", 0.30, 0.20, 1.00), "vx_max": ("float", 0.2, 0.05, 0.3)}},
    "laser": {"feature": "laser_track", "live": True, "keys": {
        "walk": ("bool", True), "stop_m": ("float", 0.12, 0.10, 0.60), "vx_max": ("float", 0.25, 0.05, 0.3),
        "color": ("enum", "red", ("red", "green", "any"))}},
    "autonomous": {"feature": "autonomous", "live": True, "keys": {"pad_idle_s": ("float", 30.0, 5.0, 300.0)}},
    "chorale": {"feature": "chorale", "live": False, "keys": {"accept": ("bool", False)}},
    "idle": {"feature": "quiet_defaults", "live": False, "keys": {
        "enabled": ("bool", False), "after_s": ("float", 2.0, 1.0, 30.0)}},
    "audio": {"feature": None, "live": False, "inline": True, "keys": {"greet": ("bool", True)}},
    # 摄像头自动曝光的上限，摄像头页上改（mediad 每秒重读 → 马上生效）
    "camera_ae": {"feature": "camera_ae", "live": True, "keys": {
        "max_exposure_lines": ("int", 1700, 600, 1760), "max_digital_gain": ("float", 16.0, 1.0, 64.0)}},
}


def _ok(spec, v):
    kind = spec[0]
    if kind == "bool":
        return isinstance(v, bool)
    if kind == "enum":
        return isinstance(v, str) and v in spec[2]
    if kind == "int":
        return type(v) is int and spec[2] <= v <= spec[3]
    return not isinstance(v, bool) and isinstance(v, (int, float)) and spec[2] - 1e-9 <= float(v) <= spec[3] + 1e-9


def section_view(data, section):
    """一段的现状：生效的值（没写的用默认）、文件里写了哪些、是不是有「玩法」页不管的手写设置。"""
    spec = SECTIONS[section]
    keys = spec["keys"]
    table = data.get(section) if isinstance(data, dict) else None
    written, customized = {}, None
    if table is not None:
        if not isinstance(table, dict):
            customized = f"[{section}] 写法认不出来"
        else:
            extra = sorted(set(table) - set(keys))
            if extra and not spec.get("inline"):
                customized = f"[{section}] 里有手写的设置（{', '.join(extra)}），这一段请手动改"
            for k in keys:
                if k in table:
                    if _ok(keys[k], table[k]):
                        written[k] = table[k]
                    else:
                        customized = f"[{section}] {k} 的值认不出来（{table[k]!r}）"
    values = {k: written.get(k, s[1]) for k, s in keys.items()}
    return {"values": values, "written": written, "customized": customized,
            "defaults": {k: s[1] for k, s in keys.items()},
            "ranges": {k: (list(s[2]) if s[0] == "enum" else [s[2], s[3]]) for k, s in keys.items() if s[0] != "bool"},
            "live": spec["live"]}


def features_of(bus):
    """主程序在 busStatus 里报的能力（合唱照 state.control_features：报了自主模式的那一批配套驱动才有新蓝牙）。"""
    feats = bus.get("control_features") if isinstance(bus, dict) else None
    feats = feats if isinstance(feats, dict) else {}
    out = {k: feats.get(k) is True for k in ("laser_track", "follow", "autonomous", "quiet_defaults", "skill_feetech_p",
                                             "live_play", "laser_color", "camera_ae")}
    out["chorale"] = out["autonomous"]
    return out


# 不靠配置文件、跟主程序 robot.mode 的回答走的开关（只看手柄页快照会显示错）
MODE_KEYS = {"laser_track": "laser", "autonomous": "autonomous"}


class Play:
    def __init__(self, rd, log, helper=None, root="/"):
        self.rd, self.log, self.root = rd, log, root
        if helper is None:
            from . import helper as helper_module
            helper = helper_module
        self.helper = helper
        self._lock = asyncio.Lock()

    def _read(self):
        path = Path(self.root) / ROBOTD_TOML.lstrip("/")
        try:
            return tomllib.loads(path.read_text(encoding="utf-8")), None
        except FileNotFoundError:
            return {}, None
        except (OSError, ValueError) as e:
            return None, f"读不了主程序配置（{type(e).__name__}: {e}）"

    def view(self):
        bus = getattr(getattr(self.rd, "bus", None), "value", None)
        data, error = self._read()
        build = bus.get("build") if isinstance(bus, dict) else None
        feats = features_of(bus)
        sections = {s: section_view(data or {}, s) for s in SECTIONS} if data is not None else None
        if sections is not None:
            # [chorale] accept / [idle]：control.66 起马上生效（主程序上报 live_play）
            for name in ("chorale", "idle"):
                sections[name]["live"] = feats["live_play"]
        return {"build": build, "features": feats, "config_error": error, "sections": sections}

    async def _mode(self):
        """主程序 robot.mode 的回答（追激光 / 自主开没开）；问不到回 None。新开一条连接问一次，本机不到 1 毫秒。"""
        addr = getattr(self.rd, "addr", None)
        if addr is None:
            return None
        try:
            from .rpc import call_once
            mode = await call_once(addr, "robot.mode", {}, timeout=1.0, name="玩法", log=None)
        except Exception:  # noqa: BLE001  问不到就让页面用手柄页的快照
            return None
        return mode if isinstance(mode, dict) else None

    async def snapshot(self):
        """view() 加上每个开关的现状（switches）：每一项是 True / False，或者 None（这一项读不到，页面退回手柄页快照）。"""
        out = self.view()
        mode = await self._mode()
        switches = {k: (mode.get(field) if isinstance(mode, dict) and isinstance(mode.get(field), bool) else None)
                    for k, field in MODE_KEYS.items()}
        sections = out.get("sections") or {}
        follow = (sections.get("follow") or {}).get("values") or {}
        chorale = (sections.get("chorale") or {}).get("values") or {}
        switches["follow"] = follow.get("enabled") if isinstance(follow.get("enabled"), bool) else None
        switches["chorale_accept"] = chorale.get("accept") if isinstance(chorale.get("accept"), bool) else None
        # 东张西望：control.66 起不写就是关；更早的 0.23.2 主程序不写就是开（官方默认），只有写了 false 才关
        idle = sections.get("idle") or {}
        if idle:
            switches["idle"] = (bool((idle.get("values") or {}).get("enabled")) if out["features"]["quiet_defaults"]
                                else (idle.get("written") or {}).get("enabled") is not False)
        else:
            switches["idle"] = None
        sample = getattr(self.rd, "state", None)
        st = getattr(sample, "value", None)
        age = sample.age() if sample is not None and hasattr(sample, "age") else None
        ch = st.get("chorale") if isinstance(st, dict) and age is not None and age <= 1.5 else None
        switches["chorale"] = (bool(ch.get("listening") or ch.get("joining") or ch.get("part")) if isinstance(ch, dict)
                               else (False if isinstance(st, dict) and age is not None and age <= 1.5 else None))
        out["switches"] = switches
        return out

    async def set(self, section, values, by):
        """交给小助手 play-set。values 是这一段完整的设置（页面上这一段的所有项）；全是默认 = 恢复默认。"""
        if section not in SECTIONS:
            raise PlayError("不认识的玩法设置", status=400)
        if not isinstance(values, dict):
            raise PlayError("设置格式不对", status=400)
        keys = SECTIONS[section]["keys"]
        for k, v in values.items():
            if k not in keys or not _ok(keys[k], v):
                raise PlayError(f"{k} 的值不对", status=400)
        if section == "laser" and values.get("color", "red") != "red":
            bus = getattr(getattr(self.rd, "bus", None), "value", None)
            if not features_of(bus)["laser_color"]:
                raise PlayError("现在的配套驱动不认激光颜色（写了也照样只追红色）：先在「设置 → 配套驱动」装新版配套驱动（control.68）")
        async with self._lock:
            ok, result, detail = await asyncio.to_thread(self.helper.play_set, by, section, values)
        if not ok:
            reason = (detail or {}).get("reason") if isinstance(detail, dict) else None
            if result == "bad_verb":
                reason = "鸭子上的小助手太旧，不认「玩法」设置：先装完整的 Studio 更新"
            raise PlayError(reason or f"没改成（{result}）", status=409)
        if self.log is not None:
            self.log.info(f"玩法 [{section}]：{values or '恢复默认'}（{by}）", cat="玩法")
        return {"changed": bool((detail or {}).get("changed")), "view": await self.snapshot()}


class PlayError(ValueError):
    def __init__(self, message, *, status=409):
        super().__init__(message)
        self.status = status
