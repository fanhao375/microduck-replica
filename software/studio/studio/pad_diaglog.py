"""手柄断开 / 连不上的现场记录。

手柄连久了断开、再连连不上这类问题，出事时没人在鸭子上抓日志，事后重启就没了。这里只多留一份记录，
手柄的配对、连接、遥控、映射一点不碰：

- 一只手柄连着满 10 秒以后变成不连着（不是 Studio 里点的「忘掉」、不是正在搜索 / 配对、不是 Studio 在关）
  → 后台让 root 小助手跑一次只读的 pad-diag（蓝牙 / 手柄服务的 journal、内核里蓝牙和 WiFi 芯片的行、
  bluetoothctl、rfkill、hciconfig、iw、服务状态），存成 state/pad-diag/<时间>-disconnect.json；
- 配对向导「连不上」那一类失败（CAPTURE_CODES）→ 同样存一份 <时间>-<失败码>.json；
- 手柄蓝牙还连着（满 10 秒），手柄服务 padd 却从 active 掉下来、连续 PADD_DOWN_S 秒没回来（灯亮着、按键没反应）
  → 存一份 <时间>-padd-down.json；一次正常的重启是 5 秒，主程序本身不在（被舵机页接管、正在启动、
  Studio 收不到它的回读）时 padd 够不着它、隔 5 秒退出一次是正常的，都不抓；每一轮掉线只抓一次；
  padd 的状态每变一次往 events.jsonl 记一行；
- 60 秒内最多存一份；目录最多留 30 份；每次连上 / 断开往 events.jsonl 追加一行，最多 500 行；
- 存完往 Studio 日志写一条（分类「手柄」）；小助手不可用也照样存 Studio 自己知道的那部分，并写明没抓到。

线程：observe / forgetting / job_failed 由 PadOps 调（可能拿着 PadOps 的锁、可能在事件循环里），
这里只改内存、不做 IO、不等任何东西。写 events.jsonl 走自己的单线程池；抓现场每次另开一个后台线程。
小助手卡住、出错只影响这份记录。
"""
import json
import os
import queue
import re
import threading
import time
from pathlib import Path

MIN_CONNECTED_S = 10.0        # 连着满这么久才算「连上过」，断开才抓
RATE_S = 60.0                 # 两份现场之间至少隔这么久
KEEP_FILES = 30
KEEP_EVENTS = 500
FORGET_QUIET_S = 30.0         # 在 Studio 里点了「忘掉」：这只手柄这么久里的断开不算
BUSY_GRACE_S = 15.0           # 搜索 / 配对刚结束（weird-ble 板上 robotctl 会重开蓝牙）：这么久里的断开不算
PADD_DOWN_S = 12.0            # padd 连续这么久不是 active 才抓（systemd 隔 5 秒重启一次，正常重启不抓）
HELPER_TIMEOUT_S = 90
CLOSE_WAIT_S = 2.0
DIR_NAME = "pad-diag"
EVENTS = "events.jsonl"
SCHEMA = "microduck-pad-diag/1"
# 配对向导里「连不上」这一类失败才抓（含搜不到 not_found）；人点了停下、权限、手柄正在走、附近只有不像手柄的设备这类不抓
CAPTURE_CODES = frozenset(("not_connected", "no_input", "timeout", "rejected", "auth_failed", "key_missing",
                           "le_abort", "dhkey", "no_adapter", "powered_off", "bluez_down", "rfkill",
                           "padd_down", "agent", "other", "not_found"))   # not_found：「再连连不上」可能就是搜不到
_SAFE = re.compile(r"[^0-9A-Za-z_-]+")


def duration_text(seconds):
    s = max(0, int(seconds))
    if s < 60:
        return f"{s} 秒"
    if s < 3600:
        return f"{s // 60} 分钟"
    h, m = divmod(s // 60, 60)
    return f"{h} 小时 {m} 分钟" if m else f"{h} 小时"


class PadDiagLog:
    def __init__(self, log, state_dir, *, helper=None, clock=time.monotonic, wall=time.time, quiet=None, context=None,
                 robot_away=None, spawn=None, events_async=None):
        self.log = log
        self.dir = Path(state_dir) / DIR_NAME if state_dir else None
        self.helper = helper
        self.clock, self.wall = clock, wall
        self.quiet = quiet              # () -> 原因 / None：正在搜索、配对，Studio 在关……
        self.context = context          # () -> dict：主程序状态摘要、旁路看到的设备
        self.robot_away = robot_away    # () -> 原因 / None：主程序本身不在（这时 padd 退出是正常的）
        self._spawn = spawn             # 测试换成同步的；None = 每次另开一个后台线程
        self._events_async = events_async
        self._ev_q = queue.Queue()
        self._ev_thread = None
        self._threads = set()
        self._lk = threading.Lock()     # 只护这里的内存；拿着它时不调 PadOps 的任何东西
        self._file_lk = threading.Lock()
        self._connected = {}            # MAC -> {"since", "name", "entry"}
        self._forgot = {}               # MAC -> 点「忘掉」的时间
        self._busy_at = None            # 最近一次看到「正在搜索 / 配对」的时间
        self._last_capture = None
        self._padd_drv = None           # 最近一次看到的 padd 状态（configd pad.status 的 driver）
        self._padd_out = None           # padd 这一轮不是 active：{"since", "count_from", "states", "done", "robot_said"}
        self._closed = False
        self._said = set()              # 入口出过的错：同一种只记一次

    # ---------------- PadOps 调的（不做 IO、不阻塞、绝不往外抛） ----------------
    # 这三个在手柄后端的状态轮询、忘掉、配对失败里直接调：出了错只记一条日志（同一种错只记一次）就返回，
    # 不能打断手柄后端自己的逻辑。

    def observe(self, status):
        """configd pad.status 换了一份新的（PadOps 刚放进 _status 的那份）。只认真拿到的状态，读不到不算断开。"""
        try:
            self._observe(status)
        except Exception as e:  # noqa: BLE001
            self._oops("observe", e)
        try:
            self._observe_padd(status)
        except Exception as e:  # noqa: BLE001 —— 跟上面分开兜：这一半出错不影响断开那一半
            self._oops("observe", e)

    def forgetting(self, mac):
        """Studio 里点了「忘掉」这只手柄：接下来这只手柄的断开是人点的，不抓。"""
        try:
            with self._lk:
                self._forgot[str(mac or "").upper()] = self.clock()
        except Exception as e:  # noqa: BLE001
            self._oops("forgetting", e)

    def job_failed(self, code, mac=None, name=None, step=None, msg=None, raw=None):
        """配对向导失败（PadOps._fail 调）：只抓「连不上」那一类。"""
        try:
            self._job_failed(code, mac, name, step, msg, raw)
        except Exception as e:  # noqa: BLE001
            self._oops("job_failed", e)

    def _oops(self, where, e):
        key = f"{where}: {type(e).__name__}: {e}"[:200]
        try:
            with self._lk:
                if key in self._said:
                    return
                self._said.add(key)
            self.log.error("手柄现场记录出错（手柄本身不受影响）", cat="手柄", raw=key, exc=True, dedup=False,
                           hint="这是 Studio 的问题；同一种错只记这一次")
        except Exception:  # noqa: BLE001 —— 连日志都记不了也不能往外抛
            pass

    def _observe(self, status):
        if self.dir is None or not isinstance(status, dict):
            return
        now = self.clock()
        why_quiet = self._quiet()
        pads = {}
        for p in status.get("pads") or []:
            if isinstance(p, dict) and p.get("connected") and p.get("mac"):
                pads[str(p["mac"]).upper()] = p
        jobs = []
        with self._lk:
            if self._closed:
                return
            if why_quiet:
                self._busy_at = now
            for mac, p in pads.items():
                if mac not in self._connected:
                    self._connected[mac] = {"since": now, "name": p.get("name"), "entry": dict(p)}
                    jobs.append(("event", {"mac": mac, "name": p.get("name"), "event": "connected"}))
                else:
                    self._connected[mac].update(name=p.get("name") or self._connected[mac]["name"], entry=dict(p))
            for mac in [m for m in self._connected if m not in pads]:
                rec = self._connected.pop(mac)
                held = now - rec["since"]
                skip = self._skip_reason(mac, held, now, why_quiet)
                row = {"mac": mac, "name": rec["name"], "event": "disconnected", "connected_s": round(held, 1)}
                if skip:
                    row["capture"] = skip
                else:
                    row["capture"] = "saved"
                    self._last_capture = now
                    jobs.append(("capture", {"kind": "disconnect", "mac": mac, "name": rec["name"],
                                             "connected_s": round(held, 1), "pad_last_status": rec["entry"]}))
                jobs.append(("event", row))
        self._dispatch(jobs)

    def _observe_padd(self, status):
        """手柄还连着、padd 却掉了：从 active 变成别的、连续 PADD_DOWN_S 秒没回来才抓（每一轮一次）。"""
        if self.dir is None or not isinstance(status, dict):
            return
        drv = status.get("driver")
        if not isinstance(drv, str) or not drv:
            return                       # 读不到 / 畸形的不算变化
        now = self.clock()
        away = why_quiet = None
        if drv != "active":
            away = self._robot_away()
            why_quiet = self._quiet()
        jobs = []
        with self._lk:
            if self._closed:
                return
            prev, self._padd_drv = self._padd_drv, drv
            if prev is not None and prev != drv:
                jobs.append(("event", {"event": "padd", "from": prev, "to": drv}))
            if drv == "active":
                self._padd_out = None
            else:
                out = self._padd_out
                if out is None and prev == "active":
                    out = self._padd_out = {"since": now, "count_from": now, "states": [], "done": False,
                                            "robot_said": False}
                if out is not None:
                    if drv not in out["states"]:
                        out["states"].append(drv)
                    if not out["done"]:
                        jobs += self._padd_decide(out, now, away, why_quiet)
        self._dispatch(jobs)

    def _padd_decide(self, out, now, away, why_quiet):
        """调用方持有 self._lk。返回要做的事（event / capture）。"""
        down_s = round(now - out["since"], 1)
        row = {"event": "padd_down", "down_s": down_s, "states": list(out["states"])}
        if away:
            # 主程序本身不在：padd 够不着它是正常的。从主程序回来那一刻起重新计时；原因只记一行
            out["count_from"] = now
            if out["robot_said"]:
                return []
            out["robot_said"] = True
            return [("event", {**row, "capture": f"主程序不在（{away}）"})]
        if now - out["count_from"] < PADD_DOWN_S:
            return []
        held = [(now - rec["since"], mac, rec) for mac, rec in self._connected.items()
                if now - rec["since"] >= MIN_CONNECTED_S]
        if not held:
            return []                    # 没有连着满 10 秒的手柄：不算这种情况，接着看
        connected_s, mac, rec = max(held, key=lambda x: x[0])
        out["done"] = True
        row.update(mac=mac, name=rec["name"])
        skip = why_quiet
        if not skip and self._busy_at is not None and now - self._busy_at < BUSY_GRACE_S:
            skip = "刚搜索 / 配对完"
        if not skip and self._last_capture is not None and now - self._last_capture < RATE_S:
            skip = f"{RATE_S:g} 秒内已经存过一份"
        if skip:
            return [("event", {**row, "capture": skip})]
        self._last_capture = now
        return [("capture", {"kind": "padd-down", "mac": mac, "name": rec["name"], "connected_s": round(connected_s, 1),
                             "pad_last_status": rec["entry"], "padd_down_s": down_s,
                             "padd_states": list(out["states"])}),
                ("event", {**row, "capture": "saved"})]

    def _job_failed(self, code, mac, name, step, msg, raw):
        if self.dir is None or code not in CAPTURE_CODES:
            return
        now = self.clock()
        with self._lk:
            if self._closed:
                return
            if self._last_capture is not None and now - self._last_capture < RATE_S:
                return
            self._last_capture = now
        info = {"kind": str(code), "mac": str(mac).upper() if mac else None, "name": name,
                "failure": {"code": code, "step": step, "msg": msg, "raw": (str(raw)[-2000:] if raw else None)}}
        self._dispatch([("capture", info)])

    def close(self, wait_s=CLOSE_WAIT_S):
        """Studio 关的时候：不再记新的；已经在写的最多等 wait_s 秒（小助手还在跑的不等，它写完照样存）。"""
        with self._lk:
            self._closed = True
            ev, threads = self._ev_thread, list(self._threads)
        end = time.monotonic() + wait_s
        if ev is not None:
            self._ev_q.put(None)
            ev.join(max(0.0, end - time.monotonic()))
        for t in threads:
            t.join(max(0.0, end - time.monotonic()))

    # ---------------- 内部 ----------------

    def _quiet(self):
        if self.quiet is None:
            return None
        try:
            return self.quiet()
        except Exception:  # noqa: BLE001 —— 判断不了就当不安静：多抓一份比漏抓好
            return None

    def _robot_away(self):
        if self.robot_away is None:
            return None
        try:
            return self.robot_away()
        except Exception:  # noqa: BLE001 —— 判断不了就当主程序在：多抓一份比漏抓好
            return None

    def _skip_reason(self, mac, held, now, why_quiet):
        if held < MIN_CONNECTED_S:
            return f"连了不到 {MIN_CONNECTED_S:g} 秒"
        at = self._forgot.get(mac)
        if at is not None and now - at < FORGET_QUIET_S:
            return "Studio 里点了忘掉"
        if why_quiet:
            return why_quiet
        if self._busy_at is not None and now - self._busy_at < BUSY_GRACE_S:
            return "刚搜索 / 配对完"
        if self._last_capture is not None and now - self._last_capture < RATE_S:
            return f"{RATE_S:g} 秒内已经存过一份"
        return None

    def _dispatch(self, jobs):
        for kind, info in jobs:
            if kind == "event":
                info = {"time": self._stamp(), **info}
                self._run_event(info)
            else:
                info = {"wall": self.wall(), **info}
                info["studio"] = self._context()
                self._spawn_capture(info)

    def _run_event(self, row):
        if self._events_async is not None:
            self._events_async(lambda: self._append_event(row))
            return
        with self._lk:
            if self._closed:
                return
            if self._ev_thread is None:
                self._ev_thread = threading.Thread(target=self._event_loop, name="pad-diag-events", daemon=True)
                self._ev_thread.start()
            self._ev_q.put(row)

    def _event_loop(self):
        while True:
            row = self._ev_q.get()
            if row is None:
                return
            self._append_event(row)

    def _spawn_capture(self, info):
        if self._spawn is not None:
            self._spawn(lambda: self._capture(info), "pad-diag")
            return
        t = threading.Thread(target=self._capture, args=(info,), name="pad-diag", daemon=True)
        with self._lk:
            self._threads = {x for x in self._threads if x.is_alive()} | {t}
            t.start()                      # 在锁里启动：close() 拿到这份名单时线程一定已经起来了，join 不会抛

    def _context(self):
        if self.context is None:
            return None
        try:
            return self.context()
        except Exception as e:  # noqa: BLE001
            return {"error": f"{type(e).__name__}: {e}"}

    def _stamp(self, wall=None):
        return time.strftime("%Y-%m-%d %H:%M:%S %z", time.localtime(self.wall() if wall is None else wall))

    def _append_event(self, row):
        try:
            with self._file_lk:
                self.dir.mkdir(parents=True, exist_ok=True)
                path = self.dir / EVENTS
                try:
                    lines = path.read_text(encoding="utf-8").splitlines()
                except FileNotFoundError:
                    lines = []
                lines.append(json.dumps(row, ensure_ascii=False))
                lines = [x for x in lines if x.strip()][-KEEP_EVENTS:]
                tmp = path.with_name(f".{EVENTS}.tmp")
                tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
                os.replace(tmp, path)
        except Exception as e:  # noqa: BLE001 —— 只是记录：写不进去记一行日志就算了
            self.log.warn("手柄连接记录写不进去", cat="手柄", raw=f"{type(e).__name__}: {e}")

    def _call_helper(self, mac):
        h = self.helper
        if h is None:
            return None, "Studio 没配小助手"
        try:
            if not h.available():
                return None, "小助手不可用（没装，或者 sudo 没放行）"
            ok, result, detail = h.pad_diag("Studio", mac=mac, timeout=HELPER_TIMEOUT_S)
        except Exception as e:  # noqa: BLE001
            return None, f"调小助手出错：{type(e).__name__}: {e}"
        if result == "bad_verb":
            return None, "小助手太旧，不认 pad-diag（重装 deploy/install.sh）"
        if not isinstance(detail, dict):
            return None, f"小助手没回结果：{result}"
        return detail, None if ok else f"小助手回的是 {result}"

    def _capture(self, info):
        try:
            self._capture_inner(info)
        except Exception as e:  # noqa: BLE001 —— 后台线程不能悄悄死，也不能影响手柄
            self.log.error("存手柄现场时 Studio 出错", cat="手柄", raw=f"{type(e).__name__}: {e}", exc=True)

    def _capture_inner(self, info):
        diag, why = self._call_helper(info.get("mac"))
        wall = info.pop("wall")
        rec = {"schema": SCHEMA, "time": self._stamp(wall), "wall": wall, **info}
        if "connected_s" in rec:
            rec["connected_text"] = duration_text(rec["connected_s"])
        if "padd_down_s" in rec:
            rec["padd_down_text"] = duration_text(rec["padd_down_s"])
        rec["pad_diag"] = diag
        rec["pad_diag_error"] = why
        name = self._save(rec, wall)
        if info["kind"] == "disconnect":
            head = f"手柄断开了（连了 {rec['connected_text']}）"
        elif info["kind"] == "padd-down":
            head = f"手柄还连着，但手柄服务 padd 掉了 {rec['padd_down_text']}（{'、'.join(map(str, rec['padd_states']))}）"
        else:
            head = f"手柄配对没成功（{(info.get('failure') or {}).get('msg') or info['kind']}）"
        if diag is not None:
            self.log.info(f"{head}，蓝牙和手柄日志已存：{name}", cat="手柄", dedup=False,
                          raw=why, hint="导出诊断包会带上；也可以直接看 Studio 的 state/pad-diag/")
        else:
            self.log.warn(f"{head}，没抓到蓝牙和手柄日志（{why}），Studio 这边知道的已存：{name}", cat="手柄",
                          dedup=False)

    def _save(self, rec, wall):
        with self._file_lk:
            self.dir.mkdir(parents=True, exist_ok=True)
            base = time.strftime("%Y%m%d-%H%M%S", time.localtime(wall)) + "-" + (_SAFE.sub("_", rec["kind"]) or "x")
            path, n = self.dir / f"{base}.json", 1
            while path.exists():
                n += 1
                path = self.dir / f"{base}-{n}.json"
            tmp = path.with_name(f".{path.name}.tmp")
            tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            os.replace(tmp, path)
            files = sorted(self.dir.glob("*.json"), key=lambda p: (p.stat().st_mtime, p.name))
            for old in files[:-KEEP_FILES]:
                try:
                    old.unlink()
                except OSError:
                    pass
            return path.name


def recent_files(state_dir, count=5, max_bytes=2 * 1024 * 1024):
    """诊断包用：最近几份现场（按时间新的在前，总大小不超过 max_bytes）和 events.jsonl。"""
    if not state_dir:
        return []
    d = Path(state_dir) / DIR_NAME
    try:
        files = sorted(d.glob("*.json"), key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    except OSError:
        return []
    out, total = [], 0
    events = d / EVENTS
    if events.is_file():
        out.append(events)
        total += events.stat().st_size
    for p in files[:count]:
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if total + size > max_bytes:
            break
        out.append(p)
        total += size
    return out
