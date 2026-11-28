"""开机自动用上摄像头和 ToF（用户 11-17：接了就能看，不用 SSH 改配置）。

摄像头：看内核认没认到 IMX219（没接的话驱动探测不过，sysfs 里没有这个设备）。
  认到了、配置还是测试画面 → 让小助手切成真实画面；
  没认到、配置是真实画面   → 切回测试画面（不然视频服务每 5 秒重启一次，网页上的视频和遥控都没了）。
  切成真实画面以后视频服务起不来，小助手自己退回测试画面，这里只把话说清楚。
ToF：启动已安装的 tofd。有效距离由订阅到的帧和各分区状态判定。

每次 Studio 启动时检查。摄像头驱动较晚就绪时再尝试一次。放置 state/sensors-auto-off 可关闭。

开关：摄像头 / ToF 在网页上关掉以后记在 state/sensors-power.json，服务停掉、开机也不启动；
关着的那一样，开机时不自动打开，发现服务又在跑就再关一次。
"""
import asyncio
import json
import os
import time
import re
import tomllib
from pathlib import Path

from . import helper

OFF_NAME = "sensors-auto-off"
POWER_NAME = "sensors-power.json"
KINDS = ("camera", "tof")
SETTLE_S = 8.0           # 开机时驱动可能还没认完：最多等这么久再下「没接」的结论
TOF_UNITS = ("etc/systemd/system/tofd.service", "usr/lib/systemd/system/tofd.service", "lib/systemd/system/tofd.service")


def camera_present(root="/"):
    try:
        return any(re.fullmatch(r"\d+-0010", entry.name) for entry in (Path(root) / "sys/bus/i2c/drivers/imx219").iterdir())
    except OSError:
        return False


def media_source(root="/"):
    try:
        media = tomllib.loads((Path(root) / "etc/robot/robotd.toml").read_text(encoding="utf-8")).get("media")
    except (OSError, UnicodeError, ValueError):
        return None
    return media.get("source") if isinstance(media, dict) else None


def tof_pending(root="/"):
    """已安装 tofd，开机启动链接或服务端点还没出现。"""
    root = Path(root)
    return (any((root / unit).is_file() for unit in TOF_UNITS)
            and (not os.path.lexists(root / "etc/systemd/system/multi-user.target.wants/tofd.service")
                 or not (root / "run/tofd/tof.sock").exists()))


def service_up(kind, root="/"):
    """服务在跑或者设了开机启动（关着的时候要再关一次的情况）。"""
    root = Path(root)
    unit, sock = ("mediad", "run/mediad/media.sock") if kind == "camera" else ("tofd", "run/tofd/tof.sock")
    return (os.path.lexists(root / f"etc/systemd/system/multi-user.target.wants/{unit}.service")
            or (root / sock).exists())


class SensorAuto:
    def __init__(self, log, state_dir=None, root="/", apply=None, available=None, busy=None, settle=SETTLE_S,
                 power=None):
        self.log, self.root, self.settle = log, root, settle
        self.off = Path(state_dir) / OFF_NAME if state_dir else None
        self.power_path = Path(state_dir) / POWER_NAME if state_dir else None
        self.apply = apply or helper.sensors_apply
        self.power_apply = power or helper.sensors_power
        self.available = available or helper.available
        self.busy = busy or (lambda: False)
        self.last = None            # 上一次的结果，给摄像头页看

    def view(self):
        return self.last

    # ---- 开关 ----
    def power(self):
        """{"camera": True/False, "tof": True/False}：没关过的算开着。"""
        out = {kind: True for kind in KINDS}
        try:
            saved = json.loads(self.power_path.read_text(encoding="utf-8")) if self.power_path else {}
        except (OSError, ValueError):
            saved = {}
        if isinstance(saved, dict):
            for kind in KINDS:
                if saved.get(kind) is False:
                    out[kind] = False
        return out

    def _save_power(self, power, by):
        self.power_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.power_path.with_name(self.power_path.name + ".tmp")
        tmp.write_text(json.dumps({**power, "by": by, "at": time.time()}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.power_path)

    async def set_power(self, kind, on, by):
        """网页上开 / 关。先让小助手开 / 停服务，成了才记下来。回 {"ok", "power", "error"}。"""
        if kind not in KINDS or not isinstance(on, bool):
            return {"ok": False, "error": "不认识的开关"}
        if self.power_path is None:
            return {"ok": False, "error": "这只鸭子没有中控的状态目录，记不住开关"}
        if not self.available():
            return {"ok": False, "error": "鸭子上的小助手不可用，开关不了服务"}
        if self.busy():
            return {"ok": False, "error": "软件正在更新：装完再开关"}
        ok, result, detail = await asyncio.to_thread(self.power_apply, by, **{kind: on})
        name = "摄像头" if kind == "camera" else "ToF"
        if not ok:
            reason = (detail or {}).get("reason") if isinstance(detail, dict) else None
            self.log.warn(f"{name}{'打开' if on else '关闭'}没成功", cat="传感器", raw=f"{result}: {str(detail)[:400]}")
            return {"ok": False, "error": reason or f"{name}没{'打开' if on else '关掉'}（{result}）", "power": self.power()}
        power = {**self.power(), kind: on}
        self._save_power(power, by)
        self.log.info(f"{name}已{'打开' if on else '关闭（开机也不再启动）'}", cat="传感器", dedup=False, ctx={"by": by})
        if on and kind == "camera":
            await self.run(by)                     # 打开以后照开机的规矩看一次：认到摄像头就用真实画面
        return {"ok": True, "power": power}

    def _done(self, state, note, **extra):
        self.last = {"state": state, "note": note, **extra}
        return self.last

    async def _camera_seen(self, timeout):
        """认到了马上回；没认到等一会儿再看，开机早的时候驱动还没认完。"""
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while True:
            if camera_present(self.root):
                return True
            remaining = end - loop.time()
            if remaining <= 0:
                return False
            await asyncio.sleep(min(0.5, remaining))

    async def run_on_boot(self, by, late_settle=60.0, retry_delay=2.0):
        # A normal OTA restarts Studio before clearing the installation marker.
        # Re-read the configuration and detector state after every deferral.
        delay = retry_delay
        while True:
            result = await self.run(by)
            if result["state"] == "busy":
                await asyncio.sleep(delay)
                delay = min(30.0, delay * 2)
                continue
            if (late_settle > 0 and result["state"] == "ok" and result.get("camera_present") is False
                    and result.get("source") == "test" and await self._camera_seen(late_settle)):
                late_settle = 0
                continue
            return result

    async def run(self, by):
        if self.off is not None and self.off.exists():
            return self._done("off", None)
        power = self.power()
        stray = {kind: False for kind in KINDS if not power[kind] and service_up(kind, self.root)}
        if stray and self.available() and not self.busy():
            # 关着的服务又在跑（比如换过卡上的配置）：再关一次，开机也不启动
            ok, result, detail = await asyncio.to_thread(self.power_apply, by, **stray)
            if not ok:
                self.log.warn("关着的摄像头 / ToF 服务没关掉", cat="传感器", raw=f"{result}: {str(detail)[:400]}")
        source = media_source(self.root) if power["camera"] else None
        if not power["camera"]:
            present, want = None, None
        elif source not in ("camera", "test"):
            # 读不懂配置就不碰摄像头；ToF 照样管
            present, want = None, None
        else:
            present = await self._camera_seen(self.settle)
            want = "camera" if present and source == "test" else "test" if not present and source == "camera" else None
        tof = power["tof"] and tof_pending(self.root)
        if want is None and not tof:
            return self._done("ok", None, camera_present=present, source=source)
        if not self.available():
            return self._done("unavailable", None, camera_present=present, source=source)
        if self.busy():
            return self._done("busy", "软件更新完成后自动设置传感器。", camera_present=present, source=source)
        ok, result, detail = await asyncio.to_thread(self.apply, by, want, tof)
        if not ok and result == "tof_failed" and want is not None:
            # The helper exits before touching the camera if tofd cannot start.
            self.log.warn("ToF 服务启动失败，继续设置摄像头", cat="传感器", raw=str(detail)[:400])
            ok, result, detail = await asyncio.to_thread(self.apply, by, want, False)
        detail = detail if isinstance(detail, dict) else {}
        if not ok and result in ("busy", "native_update_active"):
            return self._done("busy", "等待小助手完成当前操作后自动设置传感器。", camera_present=present, source=source)
        if tof and detail.get("tof") == "enabled":
            self.log.info("已为 ToF 服务启用开机启动，测距状态可在 ToF 页查看", cat="传感器", dedup=False)
        if ok and want == "camera":
            self.log.info("内核已识别 IMX219，视频来源已设为摄像头", cat="传感器", dedup=False)
            return self._done("ok", "已选择摄像头来源，视频服务已启动。", camera_present=True, source="camera")
        if ok and want == "test":
            self.log.info("没认到摄像头：视频来源切回测试画面", cat="传感器", dedup=False,
                          hint="接了摄像头的话：关机检查排线方向和有没有插到底，再开机")
            return self._done("ok", "开机没认到摄像头，用测试画面。接了的话关机检查排线，再开机。",
                              camera_present=False, source="test")
        if ok:
            return self._done("ok", None, camera_present=present, source=source)
        if result == "camera_unstable":
            self.log.warn("认到了摄像头，但视频服务用真实画面起不来，已退回测试画面", cat="传感器", raw=str(detail)[:400],
                          hint="多半是排线没插好：关机重插，再开机")
            return self._done("failed", "开机认到了摄像头，但真实画面起不来，已退回测试画面。关机重插排线，再开机。",
                              camera_present=True, source=source)
        self.log.warn("自动设摄像头 / ToF 没成功", cat="传感器", raw=f"{result}: {str(detail)[:400]}",
                      hint="不影响站和走；摄像头页、ToF 页照原来的设置显示")
        return self._done("failed", None, camera_present=present, source=source, result=result)
