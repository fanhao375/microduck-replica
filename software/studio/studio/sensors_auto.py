"""开机自动用上摄像头和 ToF（用户 11-17：接了就能看，不用 SSH 改配置）。

开机先扫，扫得到就开，扫不到就关。每一样都是三种状态：
  你关的   网页上点了「关闭」，记在 state/sensors-power.json：服务停着、开机不启动、不扫；
  扫到了   服务开着（开机启动）；
  没扫到   服务停掉、取消开机启动，但**不记进 sensors-power.json**：下次开机重新扫，扫到了就自己开。
           网页上点「打开」= 现在再扫一次，扫到就开，扫不到就保持关着并说一句「没扫到」。

摄像头：看内核认没认到 IMX219（没接的话驱动探测不过，sysfs 里没有这个设备）。
  认到了：视频服务没开就打开；配置还是测试画面 → 让小助手切成真实画面。
  切成真实画面以后视频服务起不来，小助手自己退回测试画面，这里只把话说清楚。
  开机时驱动可能晚到：等 SETTLE_S；之后还有 60 秒晚到的机会，晚到认上了照样自己开起来。
ToF：tofd 自己去找传感器，这里把它启动、看它的 tof.stream 回复（sensor 字段 = 找到了、固件传完、开始测距）。
  等多久见 TOF_SCAN_S / TOF_SCAN_MAX_S 的说明。不直接去探 I²C 总线：那条线上还有声卡。

每次 Studio 启动时检查。放置 state/sensors-auto-off 可关闭整个自动逻辑。
关着（你关的）的那一样，开机时不自动打开，发现服务又在跑就再关一次。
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
MEDIA_UNITS = tuple(unit.replace("tofd", "mediad") for unit in TOF_UNITS)   # 安装脚本装在 /etc/systemd/system

# 等 ToF 多久（依据 tofd 源码 firmware/tof/src）：
#   main.rs sensor_loop：没接传感器时，每一轮在两条总线、两个地址上探 ID，没应答几毫秒就失败，
#   之后按 RETRY_MIN 1 秒起翻倍退避（1、2、4、8…封顶 60 秒），所以 20 秒内一共试 5 次（第 0、1、3、7、15 秒）；
#   sensor.rs Sensor::open：接着的话第一次就应答，传约 90 KB 固件「400 kHz 下几秒」，传完、开始测距才
#   status.up(型号)，tof.stream 的回复里 sensor 才有值。20 秒够第一次上传，也给偶尔的总线抖动留了几次重试。
TOF_SCAN_S = 20.0
#   status.rs：第一次上电还没结束时，回复里的 unavailable 一直是 "bringing the sensor up"——没接的话几毫秒就变成
#   出错原因，一直是这句 = 有东西应答了、固件还在传（源码说慢总线上要几十秒）。这种情况多等到 40 秒；
#   不再长：网页上点「打开」的请求 60 秒超时，要留出开关服务的时间。
TOF_SCAN_MAX_S = 40.0
TOF_STARTING = "bringing the sensor up"
TOF_POLL_S = 0.5
NAMES = {"camera": "摄像头", "tof": "ToF"}
NOT_FOUND = {"camera": "没扫到摄像头，视频服务没开。关机接好排线再开机。",
             "tof": "没扫到 ToF，ToF 服务没开。接好后重启，或再点一次打开。"}


def unit_installed(kind, root="/"):
    root = Path(root)
    return any((root / unit).is_file() for unit in (MEDIA_UNITS if kind == "camera" else TOF_UNITS))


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
                 power=None, tof_probe=None, tof_scan=TOF_SCAN_S, tof_scan_max=TOF_SCAN_MAX_S, tof_poll=TOF_POLL_S):
        self.log, self.root, self.settle = log, root, settle
        self.off = Path(state_dir) / OFF_NAME if state_dir else None
        self.power_path = Path(state_dir) / POWER_NAME if state_dir else None
        self.apply = apply or helper.sensors_apply
        self.power_apply = power or helper.sensors_power
        self.available = available or helper.available
        self.busy = busy or (lambda: False)
        # 读一次 tofd 的 tof.stream（Sensors.tof）。没给就没法扫 ToF：照旧只把它启动
        self.tof_probe = tof_probe
        self.tof_scan, self.tof_scan_max, self.tof_poll = tof_scan, tof_scan_max, tof_poll
        self._missing = {kind: False for kind in KINDS}   # 没扫到、服务已停（只在内存里：下次开机重新扫）
        self.last = None            # 上一次的结果，给摄像头页看

    def view(self):
        return self.last

    def missing(self):
        """{"camera": True/False, "tof": True/False}：True = 没扫到、服务停着（不是你关的）。"""
        return dict(self._missing)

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
        # 打开 = 先扫。摄像头看 sysfs 就行，不用先开服务；读不懂视频配置就照旧直接开
        if (on and kind == "camera" and unit_installed("camera", self.root)
                and media_source(self.root) in ("camera", "test") and not await self._camera_seen(self.settle)):
            return await self._not_found(kind, by)
        ok, result, detail = await asyncio.to_thread(self.power_apply, by, **{kind: on})
        name = NAMES[kind]
        if not ok:
            reason = (detail or {}).get("reason") if isinstance(detail, dict) else None
            self.log.warn(f"{name}{'打开' if on else '关闭'}没成功", cat="传感器", raw=f"{result}: {str(detail)[:400]}")
            return {"ok": False, "error": reason or f"{name}没{'打开' if on else '关掉'}（{result}）", "power": self.power()}
        # ToF 要服务起来了才扫得了：tofd 自己去找传感器
        if on and kind == "tof" and self.tof_probe is not None and not await self._tof_seen():
            return await self._not_found(kind, by)
        power = {**self.power(), kind: on}
        self._save_power(power, by)
        self._missing[kind] = False
        self.log.info(f"{name}已{'打开' if on else '关闭（开机也不再启动）'}", cat="传感器", dedup=False, ctx={"by": by})
        if on and kind == "camera":
            await self.run(by, tof=False)          # 打开以后照开机的规矩看一次：认到摄像头就用真实画面
        return {"ok": True, "power": power}

    async def _not_found(self, kind, by):
        """点了「打开」但没扫到：服务停着；不算你关的（开关记成开着），下次开机再扫。"""
        name = NAMES[kind]
        if kind == "tof" or service_up(kind, self.root):
            ok, result, detail = await asyncio.to_thread(self.power_apply, by, **{kind: False})
            if not ok:
                self.log.warn(f"没扫到{name}，服务也没关掉", cat="传感器", raw=f"{result}: {str(detail)[:400]}")
                return {"ok": False, "error": f"没扫到{name}，服务也没关掉（{result}）", "power": self.power()}
        power = {**self.power(), kind: True}
        if not self.power()[kind]:
            self._save_power(power, by)            # 原来是你关的：现在不算了，开机照样扫
        self._missing[kind] = True
        self.log.info(f"点了打开，没扫到{name}：服务停着，下次开机再扫", cat="传感器", dedup=False, ctx={"by": by})
        return {"ok": False, "error": NOT_FOUND[kind], "power": power}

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

    async def _tof_seen(self):
        """tofd 说找到传感器（回复里有 sensor）或者来了一帧就算扫到；等不到算没扫到。等多久见 TOF_SCAN_S。"""
        loop = asyncio.get_running_loop()
        start = loop.time()
        while True:
            try:
                view = await self.tof_probe()
            except Exception as e:  # noqa: BLE001 — 读不到就当这一次没扫到，接着等
                view = {"reason": f"{type(e).__name__}: {e}"}
            if not isinstance(view, dict):
                view = {}
            if view.get("sensor") or view.get("state") == "ready":
                return True
            limit = self.tof_scan_max if view.get("reason") == TOF_STARTING else self.tof_scan
            if loop.time() - start >= limit:
                self.log.info("没扫到 ToF", cat="传感器", raw=str(view.get("reason"))[:400])
                return False
            await asyncio.sleep(self.tof_poll)

    async def run_on_boot(self, by, late_settle=60.0, retry_delay=2.0):
        # A normal OTA restarts Studio before clearing the installation marker.
        # Re-read the configuration and detector state after every deferral.
        delay = retry_delay
        tof = True
        while True:
            result = await self.run(by, tof=tof)
            if result["state"] == "busy":
                await asyncio.sleep(delay)
                delay = min(30.0, delay * 2)
                continue
            if (late_settle > 0 and result["state"] == "ok" and result.get("camera_present") is False
                    and await self._camera_seen(late_settle)):
                # 摄像头晚到：再走一遍摄像头（服务没开就打开、换成真实画面）；ToF 已经扫过了
                late_settle, tof = 0, False
                continue
            return result

    async def run(self, by, tof=True):
        """开机的规矩走一遍。tof=False 只管摄像头（摄像头晚到、网页上打开摄像头的时候）。"""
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
        present, want, camera_on, camera_off = None, None, False, False
        if power["camera"] and source in ("camera", "test"):
            # 读不懂配置就不碰摄像头；ToF 照样管
            present = await self._camera_seen(self.settle)
            installed, up = unit_installed("camera", self.root), service_up("camera", self.root)
            want = "camera" if present and source == "test" else None
            camera_on = present and installed and not up
            camera_off = not present and up
            if present:
                self._missing["camera"] = False
            elif installed and not up:
                self._missing["camera"] = True          # 早就停着（上次开机没扫到）
        start_tof = tof and power["tof"] and tof_pending(self.root)
        scan_tof = tof and power["tof"] and self.tof_probe is not None and unit_installed("tof", self.root)
        if not (want or camera_on or camera_off or start_tof or scan_tof):
            return self._done("ok", None, camera_present=present, source=source)
        if not self.available():
            return self._done("unavailable", None, camera_present=present, source=source)
        if self.busy():
            return self._done("busy", "软件更新完成后自动设置传感器。", camera_present=present, source=source)
        waiting = "等待小助手完成当前操作后自动设置传感器。"
        state, note, extra = "ok", None, {}
        if camera_on:
            ok, result, detail = await asyncio.to_thread(self.power_apply, by, camera=True)
            if not ok and result in ("busy", "native_update_active"):
                return self._done("busy", waiting, camera_present=present, source=source)
            if ok:
                self.log.info("扫到了摄像头，视频服务已打开", cat="传感器", dedup=False)
            else:
                self.log.warn("扫到了摄像头，但视频服务没打开", cat="传感器", raw=f"{result}: {str(detail)[:400]}")
                state, note, extra, want = "failed", "扫到了摄像头，但视频服务没打开。", {"result": result}, None
        tof_failed = False
        if want is not None or start_tof:
            ok, result, detail = await asyncio.to_thread(self.apply, by, want, start_tof)
            if not ok and result == "tof_failed" and want is not None:
                # The helper exits before touching the camera if tofd cannot start.
                self.log.warn("ToF 服务启动失败，继续设置摄像头", cat="传感器", raw=str(detail)[:400])
                tof_failed = True
                ok, result, detail = await asyncio.to_thread(self.apply, by, want, False)
            detail = detail if isinstance(detail, dict) else {}
            if not ok and result in ("busy", "native_update_active"):
                return self._done("busy", waiting, camera_present=present, source=source)
            tof_failed = tof_failed or (not ok and result == "tof_failed")
            if start_tof and detail.get("tof") == "enabled":
                self.log.info("已为 ToF 服务启用开机启动，测距状态可在 ToF 页查看", cat="传感器", dedup=False)
            if ok and want == "camera":
                self.log.info("内核已识别 IMX219，视频来源已设为摄像头", cat="传感器", dedup=False)
                note, source = "已选择摄像头来源，视频服务已启动。", "camera"
            elif not ok and result == "camera_unstable":
                self.log.warn("认到了摄像头，但视频服务用真实画面起不来，已退回测试画面", cat="传感器", raw=str(detail)[:400],
                              hint="多半是排线没插好：关机重插，再开机")
                state, note = "failed", "开机认到了摄像头，但真实画面起不来，已退回测试画面。关机重插排线，再开机。"
            elif not ok:
                self.log.warn("自动设摄像头 / ToF 没成功", cat="传感器", raw=f"{result}: {str(detail)[:400]}",
                              hint="不影响站和走；摄像头页、ToF 页照原来的设置显示")
                state, extra = "failed", {"result": result}
        # 没扫到的停掉、取消开机启动；不记进 sensors-power.json，下次开机再扫
        stop = {"camera": False} if camera_off else {}
        if scan_tof and not tof_failed:
            if await self._tof_seen():
                self._missing["tof"] = False
            else:
                stop["tof"] = False
        if stop:
            ok, result, detail = await asyncio.to_thread(self.power_apply, by, **stop)
            if not ok and result in ("busy", "native_update_active"):
                return self._done("busy", waiting, camera_present=present, source=source)
            if ok:
                for kind in stop:
                    self._missing[kind] = True
                    self.log.info(f"开机没扫到{NAMES[kind]}，{'视频' if kind == 'camera' else 'ToF '}服务已停、开机不启动",
                                  cat="传感器", dedup=False, hint="接好后重启，或在网页上点打开再扫一次")
                if camera_off:
                    note = "开机没扫到摄像头，视频服务没开。"
            else:
                self.log.warn("没扫到的摄像头 / ToF 服务没停掉", cat="传感器", raw=f"{result}: {str(detail)[:400]}")
                if state == "ok":
                    state, extra = "failed", {"result": result}
        return self._done(state, note, camera_present=present, source=source, **extra)
