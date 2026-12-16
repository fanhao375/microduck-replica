"""走路体检：按动作录一段、出数（用户 11-17 提，11-18 定：调校要能量化，调完好没好要有数可比）。

怎么录：页面点哪个动作就录哪个（站着不动 / 前进 / 后退 / 左移 / 右移 / 左转 / 右转……），做完点结束，最长 60 秒。
录的是主程序每拍给的实时状态（robot.subscribe 不带 hz，11-04 板上录像实测约 50 帧/秒）：15 颗舵机的目标和实际
位置、机身系重力方向、角速度、摇杆指令（要的 / 实际给的）、主程序自己估的位移。单开一条连接，不碰 Studio 平时
那条 10 Hz 的订阅；主程序不用改。

出什么数（analyze，纯计算，不连鸭子）：
  身体    前后倾、左右倾（平均 / 范围 / 动之前站着时），按机身系重力算：x 朝前、y 朝左、z 朝上，站直 = (0,0,-1)；
  转向    主程序给的朝向一帧一帧累加（正 = 往左转），跟指令要它转的比；
  对背板  「平躺」「立着贴竖直面」两种放法：背板是实物基准，读数直接说 IMU 装歪几度（见 _reference）；
  每颗    目标摆幅、实际摆幅、做到百分之几、平均偏差、慢多少毫秒、离官方站姿几度；
  左右    五对腿关节的对比（左右关节读数符号相反，镜像以后相加应该是 0）；
  可疑    按「比另一边差多少」排的名单，每条带依据。只是提示先查哪，不是结论。
  步态    走的动作按「哪只脚撑地」拆步（walk_gait.py，纯运动学）：每只脚撑地多久、往后蹬多远、抬多高，
          撑地时身体往哪边倾，再给一两句左右对比的结论（门槛在 walk_gait.py 开头）。
另外录之前、录完各问一次主程序每颗舵机的漏读累计，存差值（meta.misses；中途重启了就标不可信）。
零位装歪在关节读数里看不出来（读数就是相对零位的），它表现成身体歪、模型左右给的目标不一样。

记录放在 state 目录的 walk-check/：<id>.json.gz 是原始数据，<id>.meta.json 是说明和算好的报告。
没标「留着」的最多留 KEEP 段，超过删最旧的。
"""
import asyncio
import gzip
import json
import math
import os
import re
import secrets
import socket
import time
from pathlib import Path

from . import walk_gait
from .commit import HOME_RAD, JOINT_ID, JOINT_ORDER
from .rpc import RpcError, Timeout, Unreachable, call_once, encode, open_conn, read_message

ANALYSIS_VERSION = 3                                # 2：加了步态拆解（gait）；3：摇杆直不直（stick）。旧记录打开时按原始数据重算
EXPORT_FORMAT = "microduck-walkcheck"
ACTIONS = (("lie", "平躺（背板贴桌）"), ("wall", "立着（背板贴竖直面）"), ("stand", "站着不动"), ("forward", "前进"), ("back", "后退"), ("left", "左移"), ("right", "右移"),
           ("turn_left", "左转"), ("turn_right", "右转"), ("sit", "坐下"), ("rise", "站起"), ("flip", "翻跟头"),
           ("other", "别的"))
ACTION_LABEL = dict(ACTIONS)
REF = ("lie", "wall")                               # 量 IMU 用的两种放法：不看关节，只看重力方向对不对得上背板
REF_AXIS_MIN, REF_SPREAD_MAX = 0.97, 0.3            # 放法大致对（重力在该在的轴上占这么多）、读数稳（度）才算数
MOVING = ("forward", "back", "left", "right", "turn_left", "turn_right")
SYMMETRIC = ("stand", "forward", "back")           # 这几个动作左右本该一样
MIRROR = {"left": "right", "right": "left", "turn_left": "turn_right", "turn_right": "turn_left"}
MAX_S = 60.0
MIN_FRAMES = 25
KEEP = 40
NOTE_MAX = 80
MISS_ASK_S = 1.0                                   # 录之前 / 录完问一次漏读数，最多等这么久
# 按固定指令走（用户 11-28：手柄推不直，录的段不能互相比）
DRIVE_PCT = (10.0, 100.0, 70.0)                    # 满杆的百分之几：最小、最大、默认
DRIVE_HOLD = (1.0, 10.0, 4.0)                      # 保持几秒：最小、最大、默认
DRIVE_RAMP_S = 0.6                                 # 前后加速、减速各这么久（半个余弦，别一下子给满）
DRIVE_LEAD_S = 0.6                                 # 开始录以后先站这么久再给指令（报告里「动之前」的身体倾斜要用）
DRIVE_TAIL_S = 1.0                                 # 归零以后再录这么久才结束
DRIVE_TICK_S = 0.05                                # 每 50 ms 发一帧（遥控页 100 ms；手柄后端同一通道两帧至少隔 40 ms）
DRIVE_HB_S = 1.0                                   # 页面每 0.25 秒说一次「还在看」；这么久没说：归零、结束
DRIVE_PAD_WHY = "手柄连着时用不了：先把手柄关掉（它连着就每 0.1 秒给主程序发一次「停」，会盖掉页面的指令）"
DRIVE_STANDING = ("policy",)                     # 只有「模型接管、站着」才让点（手柄后端的姿势，pad_drive.POSTURE_CN）
MOVE_LIN, MOVE_YAW = 0.02, 0.05                    # 指令大过这个才算在动（m/s、rad/s）
SWING_MIN_DEG = 2.0                                # 目标摆幅小于这个就不算「做到百分之几」
LAG_MAX_FRAMES = 12
RATIO_GAP, ERR_GAP, LAG_GAP, TARGET_ASYM = 8.0, 1.5, 20.0, 3.0     # 可疑名单的门槛：百分点、度、毫秒、度
_ID = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")
JOINT_LABEL = {
    "left_hip_yaw": "左髋偏航", "left_hip_roll": "左髋横滚", "left_hip_pitch": "左髋俯仰", "left_knee": "左膝",
    "left_ankle": "左踝", "neck_pitch": "脖子", "head_pitch": "头俯仰", "head_yaw": "头偏航", "head_roll": "头横滚",
    "mouth": "嘴", "right_hip_yaw": "右髋偏航", "right_hip_roll": "右髋横滚", "right_hip_pitch": "右髋俯仰",
    "right_knee": "右膝", "right_ankle": "右踝",
}
LEG_PAIRS = (("hip_yaw", "髋偏航"), ("hip_roll", "髋横滚"), ("hip_pitch", "髋俯仰"), ("knee", "膝"), ("ankle", "踝"))
COLS = ("t", "policy", "q", "tq", "g", "w", "req", "app", "odom")


class Refused(Exception):
    pass


# ---------------- 小工具 ----------------

def _vec(v, n):
    if not isinstance(v, (list, tuple)) or len(v) != n:
        return None
    out = []
    for c in v:
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c):
            return None
        out.append(float(c))
    return out


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def _pct(sorted_xs, p):
    if not sorted_xs:
        return None
    k = (len(sorted_xs) - 1) * p
    f = int(k)
    c = min(f + 1, len(sorted_xs) - 1)
    return sorted_xs[f] + (sorted_xs[c] - sorted_xs[f]) * (k - f)


def _r(v, nd=2):
    return None if v is None else round(v, nd)


def _deg(rad):
    return rad * 180.0 / math.pi


def _lean(g):
    """机身系重力 → (往前倾几度, 往左倾几度)。"""
    return _deg(math.atan2(g[0], -g[2])), _deg(math.atan2(g[1], -g[2]))


def frame_row(frame, t0):
    """主程序的一帧 robot.state → 一行（缺关节的帧不要）。t0：第一帧的时间，None 就拿这一帧当起点。"""
    if not isinstance(frame, dict):
        return None, t0
    q, tq = _vec(frame.get("joints"), 15), _vec(frame.get("targets"), 15)
    if q is None:
        return None, t0
    tn = frame.get("t_ns")
    t = tn / 1e9 if isinstance(tn, int) and not isinstance(tn, bool) else frame.get("t")
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t):
        return None, t0
    if t0 is None:
        t0 = t
    imu = frame.get("imu") if isinstance(frame.get("imu"), dict) else {}
    safety = frame.get("safety") if isinstance(frame.get("safety"), dict) else {}
    move = frame.get("move") if isinstance(frame.get("move"), dict) else {}
    od = frame.get("odom") if isinstance(frame.get("odom"), dict) else {}
    pos = _vec(od.get("position"), 3)
    yaw = od.get("yaw")
    odom = ([round(pos[0], 4), round(pos[1], 4), round(float(yaw), 4)]
            if pos and isinstance(yaw, (int, float)) and not isinstance(yaw, bool) and math.isfinite(yaw) else None)
    rnd = lambda v, nd: None if v is None else [round(c, nd) for c in v]
    return {"t": round(t - t0, 4), "policy": frame.get("policy") if isinstance(frame.get("policy"), str) else None,
            "q": rnd(q, 4), "tq": rnd(tq, 4), "g": rnd(_vec(safety.get("gravity"), 3), 5),
            "w": rnd(_vec(imu.get("gyro"), 3), 4), "req": rnd(_vec(move.get("requested"), 3), 3),
            "app": rnd(_vec(move.get("applied"), 3), 3), "odom": odom}, t0


def to_cols(rows):
    return {k: [r[k] for r in rows] for k in COLS}


# ---------------- 算数 ----------------

def _moving(app):
    return bool(app) and (abs(app[0]) > MOVE_LIN or abs(app[1]) > MOVE_LIN or abs(app[2]) > MOVE_YAW)


def _lag_frames(q, tq):
    """实际比目标慢几帧（把目标往后挪 k 帧，跟实际最像的那个 k）。"""
    n = len(q)
    mq, mt = _mean(q), _mean(tq)
    best, best_k = None, 0
    for k in range(0, min(LAG_MAX_FRAMES, n - 2) + 1):
        s = 0.0
        for i in range(n - k):
            s += (q[i + k] - mq) * (tq[i] - mt)
        s /= (n - k)
        if best is None or s > best:
            best, best_k = s, k
    return best_k


def _joint_stats(name, q, tq, dt):
    out = {"name": name, "id": JOINT_ID[name], "label": JOINT_LABEL[name],
           "mean": _r(_deg(_mean(q))), "from_stand": _r(_deg(_mean(q) - HOME_RAD[name])),
           "swing": _r(_deg(_pct(sorted(q), 0.95) - _pct(sorted(q), 0.05))),
           "target_mean": None, "target_swing": None, "ratio": None, "err": None, "rms": None, "lag_ms": None}
    if tq is None:
        return out
    ts = sorted(tq)
    swing_t = _deg(_pct(ts, 0.95) - _pct(ts, 0.05))
    err = [a - b for a, b in zip(q, tq)]
    out.update(target_mean=_r(_deg(_mean(tq))), target_swing=_r(swing_t), err=_r(_deg(_mean(err))),
               rms=_r(_deg(math.sqrt(_mean([e * e for e in err])))))
    if swing_t >= SWING_MIN_DEG:
        out["ratio"] = _r(100.0 * out["swing"] / swing_t, 1)
        if dt:
            out["lag_ms"] = _r(_lag_frames(q, tq) * dt * 1000.0, 0)
    return out


def _reference(gs, action):
    """背板当基准量 IMU（用户 11-18 的办法；仿真核过官方站姿背板正好竖直、背板两个大面朝正前后）。
    平躺：背朝下、背板贴桌，重力应该正好是机身 (-1,0,0)；立着：背板贴竖直面，应该是 (0,0,-1)。
    回「要怎么修正才对得上」（跟 IMU 页微调按钮同一套说法：往后靠 / 往右靠 / 转向，单位度）。
    桌面、盒子自己不平也在读数里：同一个放法放两次、第二次原地转 180°，平均掉（见 ref_pair）。"""
    if not gs:
        return {"kind": action, "ok": False, "why": "这一段没有 IMU 读数"}
    if action == "lie":
        vals = {"back": [_deg(math.atan2(g[2], -g[0])) for g in gs], "yaw": [_deg(math.atan2(g[1], -g[0])) for g in gs]}
        facing, want = -_pct(sorted(g[0] for g in gs), 0.5), "背朝下平躺"
    else:
        vals = {"back": [-_deg(math.atan2(g[0], -g[2])) for g in gs], "right": [-_deg(math.atan2(g[1], -g[2])) for g in gs]}
        facing, want = -_pct(sorted(g[2] for g in gs), 0.5), "立着"
    out = {"kind": action, "ok": True, "why": None, "spread": 0.0}
    for k, xs in vals.items():
        xs = sorted(xs)
        out[k] = _r(_pct(xs, 0.5))                      # 取中间那个数：刚放下还在晃的那几帧不带偏它
        out["spread"] = max(out["spread"], _pct(xs, 0.95) - _pct(xs, 0.05))
    out["spread"] = _r(out["spread"])
    if facing < REF_AXIS_MIN:
        off = _deg(math.acos(max(-1.0, min(1.0, facing))))
        out.update(ok=False, why=f"这一段不像是{want}（差了 {off:.0f}°）：这个读数不能拿来修正 IMU")
    elif out["spread"] > REF_SPREAD_MAX:
        out.update(ok=False, why=f"读数在晃（{out['spread']:.1f}°）：放稳、别碰它，再录一次")
    return out


def ref_pair(now, prev):
    """同一个放法的两次：平均 = IMU 自己的偏差，差的一半 = 桌面（盒子）不平加上两次放得不一样。"""
    if not now or not prev or not now.get("ok") or not prev.get("ok") or now.get("kind") != prev.get("kind"):
        return None
    keys = ("back", "yaw") if now["kind"] == "lie" else ("back", "right")
    return {"avg": {k: _r((now[k] + prev[k]) / 2) for k in keys}, "half": {k: _r(abs(now[k] - prev[k]) / 2) for k in keys}}


def _suspects(joints, pairs, action):
    by = {j["name"]: j for j in joints}
    found = []
    for key, _label in LEG_PAIRS:
        for side, other in (("left", "right"), ("right", "left")):
            me, it = by[f"{side}_{key}"], by[f"{other}_{key}"]
            score, why = 0.0, []
            if me["ratio"] is not None and it["ratio"] is not None and it["ratio"] - me["ratio"] >= RATIO_GAP:
                gap = it["ratio"] - me["ratio"]
                score += gap / RATIO_GAP
                why.append(f"摆幅只做到目标的 {me['ratio']:.0f}%，另一边 {it['ratio']:.0f}%")
            if me["err"] is not None and it["err"] is not None and abs(me["err"]) - abs(it["err"]) >= ERR_GAP:
                score += (abs(me["err"]) - abs(it["err"])) / ERR_GAP
                why.append(f"平均离目标 {me['err']:+.1f}°，另一边 {it['err']:+.1f}°")
            if me["lag_ms"] is not None and it["lag_ms"] is not None and me["lag_ms"] - it["lag_ms"] >= LAG_GAP:
                score += (me["lag_ms"] - it["lag_ms"]) / LAG_GAP
                why.append(f"比目标慢 {me['lag_ms']:.0f} 毫秒，另一边 {it['lag_ms']:.0f} 毫秒")
            if why:
                found.append({"id": me["id"], "label": me["label"], "score": round(score, 2), "why": why})
    if action in SYMMETRIC:
        for p in pairs:
            if p["target_asym"] is not None and abs(p["target_asym"]) >= TARGET_ASYM:
                found.append({"id": None, "label": f"左右{p['label']}", "score": round(abs(p["target_asym"]) / TARGET_ASYM, 2),
                              "why": [f"这个动作左右本该一样，模型给两边的目标却差 {p['target_asym']:+.1f}°：它在纠偏，"
                                      "多半是零位或 IMU 让它觉得身体歪"]})
    found.sort(key=lambda s: -s["score"])
    return found[:6]


# 摇杆直不直（用户 11-28：手柄推不直，录出来的段不能互相比）。主方向是平移时：另一个平移分量超过主方向的 10%、
# 或者转向超过 0.1 rad/s 算不直（11-28 那四段：直的那段别的分量是 0，不直的三段是 26%、52% 左移和 0.63 rad/s 转向）；
# 主方向是转向时：平移超过 0.03 m/s（满杆 0.3 的一成）算不直
STICK_REL, STICK_YAW, STICK_LIN = 0.10, 0.10, 0.03
STICK_MAIN = {"forward": (0, 1), "back": (0, -1), "left": (1, 1), "right": (1, -1), "turn_left": (2, 1), "turn_right": (2, -1)}
STICK_WORD = {0: ("前进", "后退"), 1: ("左移", "右移"), 2: ("左转", "右转")}
STICK_MIN = (0.02, 0.02, 0.05)                     # 主方向平均不到这么多：算没往这个方向推


def stick_check(cmds, action):
    """推着的那些帧的指令 [vx, vy, vyaw] → 摇杆直不直：主方向之外平均带了多少别的。不是走的动作、没指令回 None。"""
    if action not in STICK_MAIN or not cmds:
        return None
    k, sign = STICK_MAIN[action]
    mean = [sum(c[i] for c in cmds) / len(cmds) for i in range(3)]
    main = mean[k]
    out = {"ok": True, "text": "摇杆直", "mean": [round(v, 3) for v in mean], "extra": []}
    if main * sign <= 0 or abs(main) < STICK_MIN[k]:
        got = STICK_WORD[k][0 if main > 0 else 1] if abs(main) >= STICK_MIN[k] else "没往这个方向推"
        out.update(ok=False, text=f"方向对不上：指令是「{got}」，标的是「{STICK_WORD[k][0 if sign > 0 else 1]}」")
        return out
    bad = []
    for i in range(3):
        v = mean[i]
        if i == k:
            continue
        word = STICK_WORD[i][0 if v > 0 else 1]
        if k < 2 and i < 2:
            rel = abs(v) / abs(main)
            if rel > STICK_REL:
                bad.append(f"带了 {rel * 100:.0f}% {word}")
                out["extra"].append({"axis": i, "value": round(v, 3), "pct": round(rel * 100)})
        elif (i == 2 and abs(v) > STICK_YAW) or (i < 2 and abs(v) > STICK_LIN):
            bad.append(f"带了{word} {abs(v):.2f} {'rad/s' if i == 2 else 'm/s'}")
            out["extra"].append({"axis": i, "value": round(v, 3), "pct": None})
    if bad:
        out.update(ok=False, text="不直：" + "、".join(bad))
    return out


def analyze(cols, action):
    """一段记录 → 报告。cols：to_cols() 的列。"""
    t = cols.get("t") or []
    n = len(t)
    if n < MIN_FRAMES:
        return {"version": ANALYSIS_VERSION, "ok": False, "why": f"太短：只有 {n} 帧（不到半秒），没法算"}
    app, req = cols["app"], cols["req"]
    notes = []
    mov = [i for i in range(n) if _moving(app[i])]
    if action in MOVING and mov:
        a, b = mov[0], mov[-1] + 1
    else:
        a, b = 0, n
        if action in MOVING:
            notes.append("这一段里没看到摇杆指令：按整段算的。先点动作再推摇杆，推完再点结束")
    if b - a < MIN_FRAMES:
        a, b = 0, n
        notes.append("推摇杆的时间太短：按整段算的")
    dts = sorted(t[i] - t[i - 1] for i in range(1, n) if t[i] > t[i - 1])
    dt = _pct(dts, 0.5) if dts else None
    policies = {}
    for p in cols["policy"][a:b]:
        policies[p or "?"] = policies.get(p or "?", 0) + 1
    if action in MOVING and policies.get("walk", 0) < (b - a) / 2:
        notes.append("这一段大部分时间走路模型没在跑")

    # 身体
    lean = [(_lean(g) if g else None) for g in cols["g"]]
    win = [x for x in lean[a:b] if x]
    body = {"pitch": None, "roll": None, "yaw": None}
    if win:
        for k, idx in (("pitch", 0), ("roll", 1)):
            xs = sorted(x[idx] for x in win)
            before = [x[idx] for x in lean[:a] if x] if a >= 10 else []
            body[k] = {"mean": _r(_mean(xs)), "lo": _r(_pct(xs, 0.05)), "hi": _r(_pct(xs, 0.95)),
                       "before": _r(_mean(before)) if before else None}
    else:
        notes.append("这一段没有 IMU 读数：身体倾斜和转向算不了")
    ref = _reference([g for g in cols["g"][a:b] if g], action) if action in REF else None
    if action == "lie":
        body["pitch"] = body["roll"] = None            # 躺着时「往前倾几度」没意义
    # 转向（正 = 往左转）。优先用主程序给的朝向（就是 IMU 姿态的偏航角，芯片里高速积分出来的）：一帧一帧累加。
    # 没有才拿 50 帧/秒的角速度自己积分：走路时角速度一下一下的，这么积会少算（11-04 录像：7° 对 12°、32° 对 44°）
    od = cols["odom"]
    yaw = cmd_yaw = gyro_yaw = 0.0
    used = 0
    have_odom = all(od[i] for i in range(a, b))
    for i in range(a + 1, b):
        d = t[i] - t[i - 1]
        if have_odom:
            step = od[i][2] - od[i - 1][2]
            yaw += math.atan2(math.sin(step), math.cos(step))
        if d <= 0 or d > 0.2:
            continue
        if app[i]:
            cmd_yaw += app[i][2] * d
        g, w = cols["g"][i], cols["w"][i]
        if not g or not w:
            continue
        norm = math.sqrt(g[0] * g[0] + g[1] * g[1] + g[2] * g[2])
        if norm < 0.5:
            continue
        gyro_yaw += -(w[0] * g[0] + w[1] * g[1] + w[2] * g[2]) / norm * d      # 「上」= 机身系里重力的反方向
        used += 1
    seconds = t[b - 1] - t[a]
    if have_odom or used:
        turned = yaw if have_odom else gyro_yaw
        body["yaw"] = {"deg": _r(_deg(turned), 1), "rate": _r(_deg(turned) / seconds, 2) if seconds > 0 else None,
                       "cmd_deg": _r(_deg(cmd_yaw), 1), "src": "imu" if have_odom else "gyro"}
    # 指令
    apps = [x for x in app[a:b] if x]
    reqs = [x for x in req[a:b] if x]
    cmd = {"mean": [_r(_mean([x[k] for x in apps]), 3) for k in range(3)] if apps else None,
           "peak": [_r(max((x[k] for x in reqs), key=abs), 3) for k in range(3)] if reqs else None}
    # 每颗
    has_t = all(x is not None for x in cols["tq"][a:b])
    joints = []
    for i, name in enumerate(JOINT_ORDER):
        q = [row[i] for row in cols["q"][a:b]]
        tq = [row[i] for row in cols["tq"][a:b]] if has_t else None
        joints.append(_joint_stats(name, q, tq, dt))
    by = {j["name"]: j for j in joints}
    pairs = []
    for key, label in LEG_PAIRS:
        le, ri = by[f"left_{key}"], by[f"right_{key}"]
        pick = lambda j: {"id": j["id"], "ratio": j["ratio"], "err": j["err"], "lag_ms": j["lag_ms"], "swing": j["swing"],
                          "from_stand": j["from_stand"]}
        pairs.append({"key": key, "label": label, "left": pick(le), "right": pick(ri),
                      # 左右关节读数符号相反：镜像以后相加应该是 0
                      "asym": _r(le["mean"] + ri["mean"]),
                      "target_asym": (_r(le["target_mean"] + ri["target_mean"])
                                      if le["target_mean"] is not None and ri["target_mean"] is not None else None)})
    # 主程序自己估的位移：换到起步时的朝向里（往前、往左），没核对过准不准，只供参考
    odom = None
    o0, o1 = od[a], od[b - 1]
    if o0 and o1:
        dx, dy = o1[0] - o0[0], o1[1] - o0[1]
        c, s = math.cos(o0[2]), math.sin(o0[2])
        odom = {"fwd_cm": _r(100.0 * (c * dx + s * dy), 1), "left_cm": _r(100.0 * (-s * dx + c * dy), 1)}
    gaps = [d for d in dts if d > 0.06]
    # 步态拆解（每只脚撑地多久、往后蹬多远、抬多高、撑地时身体往哪边倾）：只对走的动作、而且看到了指令
    gait = None
    if action in MOVING and mov:
        try:
            g = walk_gait.gait(cols, a, b)
            gait = walk_gait.rounded(g)
            gait["verdict"] = walk_gait.verdict(g, action)
        except (TypeError, ValueError, IndexError, KeyError, ZeroDivisionError):
            gait = None                                    # 数据缺东西：这一块不出，别的照常
    stick = stick_check([x for x in app[a:b] if _moving(x)], action) if action in MOVING and mov else None
    return {"version": ANALYSIS_VERSION, "ok": True, "action": action,
            "window": {"start_s": _r(t[a]), "end_s": _r(t[b - 1]), "seconds": _r(seconds), "moving": bool(mov)},
            "quality": {"frames": n, "used": b - a, "hz": _r(1.0 / dt, 1) if dt else None,
                        "max_gap_ms": _r(max(dts) * 1000.0, 0) if dts else None, "gaps": len(gaps), "policies": policies},
            "cmd": cmd, "body": body, "joints": joints, "pairs": pairs, "ref": ref,
            "suspects": [] if action in REF else _suspects(joints, pairs, action), "odom": odom, "notes": notes,
            "gait": gait, "stick": stick}


def summary(report):
    """列表里一行要的几个数。"""
    if not report or not report.get("ok"):
        return None
    b = report["body"]
    top = report["suspects"][0] if report["suspects"] else None
    return {"ref": report.get("ref"),
            "pitch": b["pitch"]["mean"] if b["pitch"] else None, "roll": b["roll"]["mean"] if b["roll"] else None,
            "yaw": b["yaw"]["deg"] if b["yaw"] else None, "seconds": report["window"]["seconds"],
            "stick": report.get("stick"),
            "top": (f"{top['label']} {top['id']}" if top and top["id"] else top["label"]) if top else None}


def _row(label, kind, a, b, flip=False):
    """对比表的一行。flip：镜像对比时另一边要取反（往左倾 ↔ 往右倾）。"""
    bb = None if b is None else (-b if flip else b)
    return {"label": label, "kind": kind, "a": a, "b": bb,
            "d": _r(a - bb) if a is not None and bb is not None else None}


def compare(now, other, mirror=False):
    """两段记录的对比行。mirror=False：同一个动作的前后两次；True：左移对右移这种镜像动作。
    now / other：{"report", "landing"}。"""
    ra, rb = now.get("report") or {}, other.get("report") or {}
    if not ra.get("ok") or not rb.get("ok"):
        return []
    rows = []
    ba, bb = ra["body"], rb["body"]
    val = lambda body, k, f="mean": body[k][f] if body.get(k) else None
    rows.append(_row("身体前后（正 = 往前倾）", "deg", val(ba, "pitch"), val(bb, "pitch")))
    rows.append(_row("身体左右（正 = 往左倾）", "deg", val(ba, "roll"), val(bb, "roll"), flip=mirror))
    rows.append(_row("转了多少（正 = 往左转）", "deg", val(ba, "yaw", "deg"), val(bb, "yaw", "deg"), flip=mirror))
    la, lb = now.get("landing") or {}, other.get("landing") or {}
    if la.get("fwd_cm") is not None or lb.get("fwd_cm") is not None:
        rows.append(_row("量的落点：往前", "cm", la.get("fwd_cm"), lb.get("fwd_cm")))
    if la.get("left_cm") is not None or lb.get("left_cm") is not None:
        rows.append(_row("量的落点：往左", "cm", la.get("left_cm"), lb.get("left_cm"), flip=mirror))
    ja = {j["name"]: j for j in ra["joints"]}
    jb = {j["name"]: j for j in rb["joints"]}
    for key, label in LEG_PAIRS:
        for side, other_side in (("left", "right"), ("right", "left")):
            a = ja[f"{side}_{key}"]
            b = jb[f"{other_side if mirror else side}_{key}"]
            name = f"{a['label']} {a['id']}" + (f"（对 {b['label']} {b['id']}）" if mirror else "")
            rows.append(_row(f"{name} 做到目标的", "pct", a["ratio"], b["ratio"]))
    return [r for r in rows if r["a"] is not None or r["b"] is not None]


# ---------------- 漏读（每颗舵机这次启动以来没读到几次） ----------------
# 来源跟舵机页一样（servo.view_from_robotd）：busStatus 的 native.joints[] 每颗的 communication.missed
# （没有就 missing_total）；启动阶段是 native.servo_observations.rows[]。会话：native.telemetry.session /
# native.read_order.session / 顶层 session。录之前、录完各取一次，存差值。

def _count(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def miss_snapshot(bus, hello_at=None):
    """busStatus → {"session", "hello", "total", "failed", "per": {舵机号: 累计漏读}}；没有逐颗的数回 None。"""
    if not isinstance(bus, dict):
        return None
    native = bus.get("native") if isinstance(bus.get("native"), dict) else {}
    rows = [j for j in native.get("joints") or [] if isinstance(j, dict)]
    if not rows:
        obs = native.get("servo_observations") if isinstance(native.get("servo_observations"), dict) else {}
        rows = [r for r in obs.get("rows") or [] if isinstance(r, dict)]
    per = {}
    for j in rows:
        sid = j.get("id")
        comm = j.get("communication") if isinstance(j.get("communication"), dict) else {}
        n = _count(comm.get("missed"))
        if n is None:
            n = _count(j.get("missing_total"))
        if isinstance(sid, int) and not isinstance(sid, bool) and n is not None:
            per[sid] = n
    if not per:
        return None
    tel = native.get("telemetry") if isinstance(native.get("telemetry"), dict) else {}
    order = native.get("read_order") if isinstance(native.get("read_order"), dict) else {}
    session = tel.get("session", order.get("session", bus.get("session")))
    return {"session": None if session is None else str(session), "hello": hello_at,
            "total": _count(tel.get("total_reads")), "failed": _count(tel.get("failed_reads")), "per": per}


def miss_diff(a, b):
    """录之前 / 录完的两次 → 存进记录的样子：{"ok", "restart", "per": {舵机号: 这一段漏了几次}, "text"}。"""
    if a is None or b is None:
        return {"ok": False, "restart": False, "per": None, "text": "主程序没报漏读数"}
    restart = ((a["session"] is not None and b["session"] is not None and a["session"] != b["session"])
               or (a["hello"] is not None and b["hello"] is not None and a["hello"] != b["hello"])
               or any(sid in a["per"] and b["per"][sid] < a["per"][sid] for sid in b["per"])
               or (a["total"] is not None and b["total"] is not None and b["total"] < a["total"]))
    if restart:
        return {"ok": False, "restart": True, "per": None, "text": "这段中途主程序重启，漏读数不可信"}
    per = {sid: b["per"][sid] - a["per"][sid] for sid in sorted(b["per"]) if sid in a["per"]}
    bad = {sid: n for sid, n in per.items() if n > 0}
    if not bad:
        text = "这一段漏读：全 0"
    else:
        label = {JOINT_ID[n]: JOINT_LABEL[n] for n in JOINT_ORDER}
        text = "这一段漏读：" + "、".join(f"{label.get(sid, '舵机')} {sid} 漏 {n} 次"
                                        for sid, n in sorted(bad.items(), key=lambda x: (-x[1], x[0])))
    failed = b["failed"] - a["failed"] if a["failed"] is not None and b["failed"] is not None else None
    return {"ok": True, "restart": False, "per": {str(k): v for k, v in per.items()}, "failed_reads": failed, "text": text}


# ---------------- 存 ----------------

class Store:
    def __init__(self, state_dir):
        self.root = Path(state_dir) / "walk-check"

    def _check(self, rid):
        if not isinstance(rid, str) or not _ID.match(rid):
            raise Refused("记录编号不对")
        return rid

    def _put(self, name, data, gz=False):
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.root / f".{name}.tmp"
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        tmp.write_bytes(gzip.compress(raw, 6) if gz else raw)
        os.replace(tmp, self.root / name)

    def save(self, meta, cols):
        self._put(f"{meta['id']}.json.gz", {"id": meta["id"], "cols": cols}, gz=True)
        self._put(f"{meta['id']}.meta.json", meta)

    def save_meta(self, meta):
        self._put(f"{meta['id']}.meta.json", meta)

    def meta(self, rid):
        try:
            return json.loads((self.root / f"{self._check(rid)}.meta.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            raise Refused("找不到这段记录：可能已经被新的挤掉了") from None

    def cols(self, rid):
        try:
            return json.loads(gzip.decompress((self.root / f"{self._check(rid)}.json.gz").read_bytes()))["cols"]
        except (FileNotFoundError, OSError, ValueError, KeyError):
            raise Refused("这段记录的原始数据读不出来") from None

    def list(self):
        out = []
        for p in sorted(self.root.glob("*.meta.json"), reverse=True) if self.root.is_dir() else []:
            try:
                m = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(m, dict) and _ID.match(str(m.get("id"))):
                out.append(m)
        return out

    def delete(self, rid):
        self._check(rid)
        for name in (f"{rid}.meta.json", f"{rid}.json.gz"):
            try:
                (self.root / name).unlink()
            except OSError:
                pass

    def prune(self):
        loose = [m for m in self.list() if not m.get("keep")]
        for m in loose[KEEP:]:
            self.delete(m["id"])


def _text(v, n):
    if v is None:
        return ""
    if not isinstance(v, str):
        raise Refused("备注要是文字")
    return v.strip()[:n]


def _cm(v, what):
    if v is None or v == "":
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > 1000:
        raise Refused(f"{what} 要是 ±1000 以内的数（厘米）")
    return round(float(v), 1)


# ---------------- 录 ----------------

def _ramp(x, hold, ramp):
    """按固定指令走的速度曲线（0..1）：x = 从开始给指令起的秒数。前后各 ramp 秒半个余弦，中间保持 hold 秒。"""
    if x <= 0:
        return 0.0
    if x < ramp:
        return 0.5 - 0.5 * math.cos(math.pi * x / ramp)
    if x < ramp + hold:
        return 1.0
    x -= ramp + hold
    if x < ramp:
        return 0.5 + 0.5 * math.cos(math.pi * x / ramp)
    return 0.0


def _bounded(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise Refused(f"{what}要在 {lo:g}–{hi:g} 之间")
    return float(v)


class WalkCheck:
    """rd：studio.robotd.Robotd（用它的地址和最近一次的 health / busStatus）；imu：IMU 页后端（留着接口，现在不用）；
    pad：手柄页后端（studio.pad.PadOps）。按固定指令走的速度走它的网页遥控通路（pad.op 的 drive / move / stop，
    跟遥控页的虚拟摇杆同一条：方向盘、实体手柄让位、卸力 2 秒保护、robotd 0.5 秒收不到就停，都照它的）。"""

    def __init__(self, rd, log, state_dir, imu=None, pad=None):
        self.rd, self.log, self.imu, self.pad = rd, log, imu, pad
        self.store = Store(state_dir)
        self._rec = None
        self._task = None
        self._gate = asyncio.Lock()
        self._drive = None                     # 按固定指令走：正在走的那一次（见 drive_start）
        self._drive_task = None
        self._drive_gate = asyncio.Lock()

    @property
    def recording(self):
        return self._rec is not None

    # 当时的「旋钮」是什么样：录的数要跟调的东西对得上
    def _sample(self, name):
        v = getattr(getattr(self.rd, name, None), "value", None)
        return v if isinstance(v, dict) else {}

    def _knobs(self):
        out = {}
        bus = self._sample("bus")
        out["build"] = bus.get("build")
        out["action_scale"] = bus.get("active_action_scale")
        am = bus.get("active_model") if isinstance(bus.get("active_model"), dict) else {}
        out["model"] = am.get("name")
        return out

    async def _miss_now(self, fallback=True):
        """现在每颗舵机的漏读累计：单开一条连接问一次 busStatus（不跟 Studio 平时的轮询排队）；
        问不到就用 Studio 最近一次轮询到的（1 秒一次，3 秒以内的才用）。"""
        hello = getattr(getattr(self.rd, "hello", None), "at", None)
        try:
            bus = await call_once(self.rd.addr, "robot.busStatus", {}, timeout=MISS_ASK_S, name="walkcheck")
        except (Unreachable, Timeout, RpcError, OSError, ValueError):
            sample = getattr(self.rd, "bus", None)
            age = sample.age() if fallback and sample is not None and hasattr(sample, "age") else None
            bus = sample.value if age is not None and age < 3.0 else None
        try:
            return miss_snapshot(bus, hello)
        except Exception:  # noqa: BLE001 —— 主程序回的样子不认识：当没报，不挡录制
            return None

    def _volts(self):
        h = self._sample("health")
        b = h.get("battery") if isinstance(h.get("battery"), dict) else {}
        v = b.get("volts")
        return round(float(v), 2) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    async def start(self, action, drive=None):
        """开始录。drive：按固定指令走的那一次的说明（记进这一段；手柄推的是 None）。"""
        if action not in ACTION_LABEL:
            raise Refused("不认识的动作")
        async with self._gate:
            if self._rec is not None:
                raise Refused(f"正在录「{self._rec['label']}」：先点结束")
            if getattr(self.rd, "addr", "none") == "none":
                raise Refused("这台没连主程序，录不了")
            miss0 = await self._miss_now()
            loop = asyncio.get_running_loop()
            try:
                r, w = await asyncio.wait_for(open_conn(self.rd.addr), 3.0)
            except asyncio.TimeoutError:
                raise Refused("主程序 3 秒没连上") from None
            except Unreachable as e:
                raise Refused(f"连不上主程序：{e}") from None
            first, handed = None, False
            try:
                w.write(encode(1, "robot.subscribe", {}))          # 不带 hz：主程序每拍给一帧
                await w.drain()
                deadline = loop.time() + 3.0
                while first is None:
                    msg = await read_message(r, max(0.05, deadline - loop.time()))
                    if msg is None:
                        continue
                    if msg.get("id") == 1 and "error" in msg:
                        err = msg["error"] if isinstance(msg["error"], dict) else {}
                        raise Refused(f"主程序不给实时数据：{err.get('message') or '没说原因'}"
                                      "（标定模式下录不了，要在运动模式）")
                    if msg.get("method") == "robot.state":
                        first = msg.get("params")
                rec = {"action": action, "label": ACTION_LABEL[action], "at": time.time(), "mono": loop.time(),
                       "deadline": loop.time() + MAX_S, "rows": [], "t0": None, "stop": asyncio.Event(),
                       "discard": False, "error": None, "why": None, "volts": [self._volts(), None],
                       "knobs": self._knobs(), "miss": [miss0, None],
                       "drive": drive if drive else {"src": "manual"}}     # 同一个 dict：走的任务中途停了会往里写 aborted
                self._push(rec, first)
                self._rec = rec
                self._task = loop.create_task(self._run(rec, r, w), name="walkcheck-record")
                handed = True                                       # 这条连接交给录制任务了，由它关
            except asyncio.TimeoutError:
                raise Refused("主程序 3 秒没给实时数据") from None
            except (Unreachable, ConnectionError, OSError) as e:
                raise Refused(f"跟主程序的连接断了：{e}") from None
            finally:
                if not handed:
                    try:
                        w.close()
                    except Exception:  # noqa: BLE001
                        pass
            self.log.info(f"走路体检：开始录「{rec['label']}」", cat="体检")
            return self._status()

    def _push(self, rec, frame):
        row, rec["t0"] = frame_row(frame, rec["t0"])
        if row is not None:
            rec["rows"].append(row)

    async def _run(self, rec, r, w):
        loop = asyncio.get_running_loop()
        try:
            while not rec["stop"].is_set():
                left = rec["deadline"] - loop.time()
                if left <= 0:
                    rec["why"] = f"到 {MAX_S:.0f} 秒自动结束"
                    break
                try:
                    msg = await read_message(r, min(left, 3.0))
                except asyncio.TimeoutError:
                    if loop.time() >= rec["deadline"]:
                        continue                                   # 正好到点：回到上面按「到时间」结束
                    rec["error"] = "主程序 3 秒没来新数据，录到这里为止"
                    break
                except Unreachable as e:
                    rec["error"] = f"跟主程序的连接断了，录到这里为止：{e}"
                    break
                if msg is not None and msg.get("method") == "robot.state":
                    self._push(rec, msg.get("params"))
        finally:
            try:
                w.close()
            except Exception:  # noqa: BLE001
                pass
        rec["volts"][1] = self._volts()
        if not rec["discard"]:
            # 录的时候跟主程序断了：只认新问到的，不拿 Studio 轮询的旧数凑（可能是重启之前的）
            rec["miss"][1] = await self._miss_now(fallback=rec["error"] is None)
        try:
            return None if rec["discard"] else await asyncio.to_thread(self._finish, rec)
        finally:
            if self._rec is rec:
                self._rec = None

    def _finish(self, rec):
        cols = to_cols(rec["rows"])
        report = analyze(cols, rec["action"])
        if not report.get("ok"):
            self.log.warn(f"走路体检：「{rec['label']}」没存：{report.get('why')}", cat="体检")
            return {"saved": False, "why": report.get("why")}
        if rec["error"]:
            report["notes"].append(rec["error"])
        if rec["why"]:
            report["notes"].append(rec["why"])
        if rec["drive"].get("aborted"):
            report["notes"].append(f"固定指令中途停了：{rec['drive']['aborted']}")
        rid = time.strftime("%Y%m%d-%H%M%S", time.localtime(rec["at"])) + "-" + secrets.token_hex(3)
        meta = {"id": rid, "at": rec["at"], "action": rec["action"], "label": rec["label"], "duck": socket.gethostname(),
                "frames": len(rec["rows"]), "seconds": report["window"]["seconds"], "volts": rec["volts"],
                "knobs": rec["knobs"], "note": "", "landing": None, "keep": False, "report": report,
                "misses": (miss_diff(*rec["miss"]) if not (rec["error"] and rec["miss"][0] and not rec["miss"][1])
                           else {"ok": False, "restart": True, "per": None,
                                 "text": "录的时候跟主程序断了、录完没问到：漏读数不可信"}),
                "drive": rec["drive"]}
        self.store.save(meta, cols)
        self.store.prune()
        self.log.info(f"走路体检：存了「{rec['label']}」{meta['seconds']:.1f} 秒、{meta['frames']} 帧", cat="体检", raw=rid)
        return {"saved": True, "id": rid}

    async def stop(self, discard=False):
        async with self._gate:
            rec, task = self._rec, self._task
            if rec is None or task is None:
                raise Refused("现在没在录")
            # 按固定指令走着呢：先归零、交还遥控，再结束录（录制由这里结束，走的那个任务不再去结束它）
            await self._drive_halt("点了结束", external=True, wait=True)
            rec["discard"] = bool(discard)
            rec["stop"].set()
            try:
                out = await asyncio.wait_for(asyncio.shield(task), 15.0)
            except asyncio.TimeoutError:
                raise Refused("结束录制花的时间太长：等几秒再看列表") from None
            return out or {"saved": False, "why": "丢掉了"}

    async def close(self):
        """Studio 退出：按固定指令走着就先归零；正在录的那段照样存下来。"""
        await self._drive_halt("Studio 关了", external=True, wait=True)
        if self._rec is not None and self._task is not None:
            self._rec["stop"].set()
            try:
                await asyncio.wait_for(asyncio.shield(self._task), 5.0)
            except Exception:  # noqa: BLE001
                pass

    def _status(self):
        rec = self._rec
        if rec is None:
            return None
        d = self._drive
        drive = None
        if d is not None and d["rec"] is rec and not d["done"]:
            drive = {"pct": d["pct"], "hold_s": d["hold"], "phase": d["phase"], "cmd": d["cmd"],
                     "left_s": round(max(0.0, d["t_end"] - asyncio.get_running_loop().time()), 1)}
        return {"action": rec["action"], "label": rec["label"], "frames": len(rec["rows"]), "max_s": MAX_S,
                "seconds": round(asyncio.get_running_loop().time() - rec["mono"], 1), "drive": drive}

    # ---- 按固定指令走（用户 11-28：手柄推不直，录出来的段不能互相比） ----

    def _drive_view(self):
        """页面上「按固定指令走」那一块能不能点、为什么。姿势以手柄后端看到的为准（跟遥控页同一份）。"""
        if self.pad is None:
            return {"ok": False, "why": "这台没开手柄后端：按固定指令走用不了"}
        posture = self.pad._posture()
        lim = self.pad._speed_limits()
        out = {"ok": posture in DRIVE_STANDING, "why": None, "posture": posture, "full": {"v": lim["v"], "w": lim["w"]},
               "actions": list(STICK_MAIN), "pct": DRIVE_PCT, "hold": DRIVE_HOLD, "ramp_s": DRIVE_RAMP_S}
        # 实体手柄连着：网页拿不到方向盘（padd 每 0.1 秒发一次「停」）。用手柄后端自己的判断；认不出来（None）不拦，
        # 交给手柄后端在拿方向盘时再判
        try:
            with self.pad._lk:
                attached = self.pad._pad_attached(self.pad.clock())[0]
        except Exception:  # noqa: BLE001 —— 判断不了就当认不出来
            attached = None
        if attached is True:
            out.update(ok=False, why=DRIVE_PAD_WHY)
        elif not out["ok"]:
            from .pad_drive import POSTURE_CN
            out["why"] = f"要模型接管、鸭子站着不动才能点（现在：{POSTURE_CN.get(posture, posture)}）"
        return out

    async def _pad_call(self, args, who, conn):
        """在手柄后端的快线程池里调 pad.handle（跟遥控页的 pad.op 同一个入口）；它不让做就抛 Refused（原因原样）。"""
        from .pad_combo import Refused as PadRefused
        loop = asyncio.get_running_loop()
        try:
            return await loop.run_in_executor(self.pad.executor_for(args), lambda: self.pad.handle(args, who, conn)) or {}
        except PadRefused as e:
            raise Refused(str(e)) from None

    async def drive_start(self, args, by=None):
        """按固定指令走：拿遥控（跟遥控页同一个方向盘）→ 开始录 → 先站 0.6 秒 → 0.6 秒升到设定速度 → 保持 →
        0.6 秒降到 0 → 再录 1 秒 → 结束、出报告。页面每 0.25 秒说一次「还在看」，1 秒没说就归零。"""
        if self.pad is None:
            raise Refused("这台没开手柄后端：按固定指令走用不了")
        action = args.get("action")
        if action not in STICK_MAIN:
            raise Refused("按固定指令走只有前进、后退、左移、右移、左转、右转")
        pct = _bounded(args.get("pct", DRIVE_PCT[2]), DRIVE_PCT[0], DRIVE_PCT[1], "速度（满杆的百分之几）")
        hold = _bounded(args.get("seconds", DRIVE_HOLD[2]), DRIVE_HOLD[0], DRIVE_HOLD[1], "时长（秒）")
        async with self._drive_gate:
            if self._rec is not None:
                raise Refused(f"正在录「{self._rec['label']}」：先点结束")
            view = self._drive_view()
            if not view["ok"]:
                raise Refused(view["why"])
            k, sign = STICK_MAIN[action]
            full = view["full"]["w"] if k == 2 else view["full"]["v"]
            target = [0.0, 0.0, 0.0]
            target[k] = round(sign * full * pct / 100.0, 4)
            conn = self.pad.new_conn()
            who = f"{by or '页面'}（走路体检）"
            await self._pad_call({"op": "drive", "on": True}, who, conn)       # 拿方向盘：实体手柄连着、别的页面在开都会拒
            info = {"src": "fixed", "pct": pct, "hold_s": hold, "ramp_s": DRIVE_RAMP_S, "cmd": target, "aborted": None}
            try:
                await self.start(action, drive=info)
            except BaseException:
                try:
                    await self._pad_call({"op": "drive", "on": False, "why": "走路体检没开始录"}, who, conn)
                except Exception:  # noqa: BLE001
                    pass
                raise
            loop = asyncio.get_running_loop()
            now = loop.time()
            d = {"rec": self._rec, "info": info, "conn": conn, "who": who, "target": target, "pct": pct, "hold": hold,
                 "t0": now, "t_end": now + DRIVE_LEAD_S + 2 * DRIVE_RAMP_S + hold + DRIVE_TAIL_S, "hb": now,
                 "stop": asyncio.Event(), "why": None, "external": False, "done": False, "phase": "lead", "cmd": [0.0, 0.0, 0.0]}
            self._drive = d
            self._drive_task = loop.create_task(self._drive_run(d), name="walkcheck-drive")
            self.log.info(f"走路体检：按固定指令走「{ACTION_LABEL[action]}」{pct:.0f}%、保持 {hold:g} 秒（{who}）", cat="体检",
                          raw=json.dumps(target))
            return self._status()

    def _drive_hb(self):
        d = self._drive
        if d is not None and not d["done"]:
            d["hb"] = asyncio.get_running_loop().time()

    async def _drive_halt(self, why, external=False, wait=False):
        """叫停按固定指令走（没在走就什么都不做）。external：录制由调用方结束。wait：等它归零、交还遥控。"""
        d, task = self._drive, self._drive_task
        if d is None or d["done"] or task is None:
            return
        d["why"] = d["why"] or why
        d["external"] = d["external"] or external
        d["stop"].set()
        if wait:
            try:
                await asyncio.wait_for(asyncio.shield(task), 5.0)
            except Exception:  # noqa: BLE001 —— 归零不成也没关系：robotd 0.5 秒收不到指令自己停
                pass

    async def _drive_run(self, d):
        loop = asyncio.get_running_loop()
        rec, conn, who = d["rec"], d["conn"], d["who"]
        why = None
        try:
            while True:
                if d["stop"].is_set():
                    why = d["why"] or "叫停了"
                    break
                if self._rec is not rec:
                    why = "录制已经结束"
                    break
                now = loop.time()
                if now - d["hb"] > DRIVE_HB_S:
                    why = f"网页 {DRIVE_HB_S:g} 秒没回话（断开了，或者页面切到了后台）"
                    break
                x = now - d["t0"] - DRIVE_LEAD_S
                if x >= 2 * DRIVE_RAMP_S + d["hold"]:
                    break                                                    # 走完了（最后一帧已经是 0）
                if x >= 0:
                    posture = self.pad._posture()
                    if posture not in ("policy", "walking"):
                        from .pad_drive import POSTURE_CN
                        why = f"鸭子不在模型接管的状态了（现在：{POSTURE_CN.get(posture, posture)}）"
                        break
                    f = _ramp(x, d["hold"], DRIVE_RAMP_S)
                    cmd = [round(c * f, 4) for c in d["target"]]
                    d["phase"] = "up" if x < DRIVE_RAMP_S else "hold" if x < DRIVE_RAMP_S + d["hold"] else "down"
                    r = await self._pad_call({"op": "move", "vx": cmd[0], "vy": cmd[1], "vyaw": cmd[2]}, who, conn)
                    if r.get("dropped"):
                        why = f"遥控被拿走了（{r['dropped']}）"
                        break
                    d["cmd"] = cmd
                try:
                    await asyncio.wait_for(d["stop"].wait(), DRIVE_TICK_S)
                except asyncio.TimeoutError:
                    pass
        except Refused as e:
            why = f"手柄后端不让走了：{e}"
        except Exception as e:  # noqa: BLE001
            why = f"Studio 出错：{type(e).__name__}: {e}"
            self.log.error("走路体检：按固定指令走出错", cat="体检", raw=f"{type(e).__name__}: {e}", exc=True,
                           hint="已经归零；这是 Studio 的问题，导出诊断包发出来")
        finally:
            # 不管怎么结束都归零、交还遥控（发不出去也没关系：robotd 0.5 秒收不到指令自己停）
            d["cmd"] = [0.0, 0.0, 0.0]
            for args in ({"op": "stop"}, {"op": "drive", "on": False, "why": "走路体检按固定指令走结束"}):
                try:
                    await self._pad_call(args, who, conn)
                except Exception as e:  # noqa: BLE001
                    self.log.warn(f"走路体检：归零 / 交还遥控没发出去（{args['op']}）", cat="安全", raw=str(e),
                                  hint="鸭子 0.5 秒收不到指令会自己停（robotd 的 deadman）")
            d["info"]["aborted"] = why
            d["phase"] = "tail"
            if why:
                self.log.warn(f"走路体检：按固定指令走中途停了：{why}", cat="安全")
        # 再录一会儿（看停下来以后），然后结束录、出报告。是「点了结束」叫停的：录制由那边结束
        if not d["external"] and self._rec is rec:
            if why is None:
                try:
                    await asyncio.wait_for(d["stop"].wait(), DRIVE_TAIL_S)
                except asyncio.TimeoutError:
                    pass
            rec["stop"].set()
        d["done"] = True

    # ---- 看、改、导出（都在线程里跑，读写文件） ----

    @staticmethod
    def _brief(m):
        return {"id": m["id"], "at": m["at"], "action": m["action"], "label": m.get("label") or ACTION_LABEL.get(m["action"]),
                "seconds": m.get("seconds"), "frames": m.get("frames"), "volts": m.get("volts"), "note": m.get("note") or "",
                "landing": m.get("landing"), "keep": bool(m.get("keep")), "summary": summary(m.get("report")),
                "src": (m.get("drive") or {}).get("src")}

    def _fresh(self, meta):
        """分析的算法升过级：拿原始数据重算一遍再给。"""
        rep = meta.get("report") or {}
        if rep.get("version") != ANALYSIS_VERSION:
            notes = [x for x in rep.get("notes") or [] if "为止" in x or "自动结束" in x or x.startswith("固定指令")]
            new = analyze(self.store.cols(meta["id"]), meta["action"])
            if new.get("ok"):
                new["notes"].extend(notes)
            meta = dict(meta, report=new)
            self.store.save_meta(meta)
        return meta

    def _get(self, rid):
        meta = self._fresh(self.store.meta(rid))
        older = [m for m in self.store.list() if m["id"] < rid]
        prev = next((m for m in older if m["action"] == meta["action"]), None)
        mir_action = MIRROR.get(meta["action"])
        mir = next((m for m in self.store.list() if m["action"] == mir_action), None) if mir_action else None
        out = {"meta": {k: v for k, v in meta.items() if k != "report"}, "report": meta["report"], "prev": None,
               "mirror": None, "ref_pair": None}
        if prev is not None and meta["action"] in REF:
            prev = self._fresh(prev)
            pair = ref_pair(meta["report"].get("ref"), (prev.get("report") or {}).get("ref"))
            out["ref_pair"] = {"rec": self._brief(prev), "pair": pair}
        elif prev is not None:
            prev = self._fresh(prev)
            out["prev"] = {"rec": self._brief(prev), "rows": compare(meta, prev)}
        if mir is not None:
            mir = self._fresh(mir)
            out["mirror"] = {"rec": self._brief(mir), "rows": compare(meta, mir, mirror=True)}
        return out

    def _edit(self, args):
        meta = self.store.meta(args.get("id"))
        if "note" in args:
            meta["note"] = _text(args.get("note"), NOTE_MAX)
        if "keep" in args:
            meta["keep"] = bool(args.get("keep"))
        if "fwd_cm" in args or "left_cm" in args:
            land = dict(meta.get("landing") or {})
            if "fwd_cm" in args:
                land["fwd_cm"] = _cm(args.get("fwd_cm"), "往前")
            if "left_cm" in args:
                land["left_cm"] = _cm(args.get("left_cm"), "往左")
            meta["landing"] = land if any(v is not None for v in land.values()) else None
        self.store.save_meta(meta)
        self.store.prune()
        return self._brief(meta)

    def _export(self, rid):
        meta = self._fresh(self.store.meta(rid))
        doc = {"format": EXPORT_FORMAT, "version": 1, "exported_at": time.time(), "meta": meta,
               "cols": self.store.cols(rid)}
        return {"name": f"walkcheck-{meta.get('duck') or 'duck'}-{meta['action']}-{rid}.json", "doc": doc}

    def _view(self):
        return {"actions": [{"key": k, "label": v, "mirror": MIRROR.get(k), "ref": k in REF} for k, v in ACTIONS],
                "records": [self._brief(m) for m in self.store.list()], "keep_n": KEEP, "max_s": MAX_S}

    async def handle(self, args, by=None):
        op = args.get("op") if isinstance(args, dict) else None
        if op == "view":
            out = await asyncio.to_thread(self._view)
            out["recording"] = self._status()
            out["drive"] = self._drive_view()
            return out
        if op == "status":
            return {"recording": self._status(), "drive": self._drive_view()}
        if op == "start":
            return {"recording": await self.start(args.get("action"))}
        if op == "drive_start":
            return {"recording": await self.drive_start(args, by)}
        if op == "drive_hb":                                   # 页面每 0.25 秒：「我还在看」
            self._drive_hb()
            return {"recording": self._status()}
        if op == "drive_stop":                                 # 页面上的「停」、页面要走了：归零，这一段照样存
            await self._drive_halt("页面上点了停", wait=True)
            return {"recording": self._status()}
        if op == "stop":
            return await self.stop(discard=bool(args.get("discard")))
        if op == "get":
            return await asyncio.to_thread(self._get, args.get("id"))
        if op == "edit":
            return await asyncio.to_thread(self._edit, args)
        if op == "delete":
            await asyncio.to_thread(self.store.delete, args.get("id"))
            return {"deleted": args.get("id")}
        if op == "export":
            return await asyncio.to_thread(self._export, args.get("id"))
        raise Refused(f"不认识的操作：{op}")
