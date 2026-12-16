"""走路体检的步态拆解（纯 Python、只用标准库：鸭子上没有 MuJoCo、numpy）。

做法跟 11-28 在电脑上手算的 gait_split.py / leg_height.py 一样，只做运动学：
  1. 每一帧按实际关节角算两只脚底的位置（walk_legs.py 是从训练用的 MJCF 抽出来的运动链），相对 IMU，
     再按这一帧的重力方向换到「水平前 / 水平左 / 竖直上」里，单位毫米；
  2. 两只脚底高度差 > 3 mm：低的那只在撑地；差不到 3 mm 算两只都着地（D）；
  3. 连着 ≥ 3 帧同一只脚撑地 = 一步：时长 = 头尾两帧的时间差；往后蹬 = 撑地脚开始时的前后位置 − 结束时的；
     抬脚 = 这一步里另一只脚比撑地脚最高高多少；
  4. 撑地时身体左右倾 = 这只脚撑地的所有帧，按重力算的左右倾取中位数（正 = 往左倾）。
都取中位数。左脚的「抬脚」是右脚撑地那几步里左脚抬了多高。
"""
import math
from statistics import median

from .commit import JOINT_ORDER
from .walk_legs import IMU_POS, IMU_QUAT, LEGS

MARGIN_MM = 3.0            # 两只脚高度差不到这么多算两只都着地（跟手算脚本一样）
MIN_SEG = 3                # 连着这么多帧才算一步
IDX = {n: i for i, n in enumerate(JOINT_ORDER)}

# 下结论的门槛（宁可不下结论也别乱下）。都要两边各有 MIN_STEPS 步以上
MIN_STEPS = 3
PUSH_GAP_MM, PUSH_GAP_REL = 8.0, 0.15      # 往后蹬：差 8 mm 以上、而且差了长的那边的 15% 以上，才说哪边短
STANCE_GAP_MS, STANCE_GAP_REL = 30.0, 0.10  # 每步时长：差 30 ms（1.5 帧）以上、10% 以上，才在「蹬得短」后面顺带说
ROLL_REACH_DEG = 1.0                       # 撑地时往撑地那边倾不到 1° 算「没压过去」
ROLL_GAP_DEG = 1.5                         # 两边压过去的角度差 1.5° 以上才说


# ---------------- 正运动学 ----------------

def _qmat(q):
    w, x, y, z = q
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
            (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
            (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))


def _mm(A, B):
    return tuple(tuple(A[i][0] * B[0][j] + A[i][1] * B[1][j] + A[i][2] * B[2][j] for j in range(3)) for i in range(3))


def _mv(A, v):
    return (A[0][0] * v[0] + A[0][1] * v[1] + A[0][2] * v[2], A[1][0] * v[0] + A[1][1] * v[1] + A[1][2] * v[2],
            A[2][0] * v[0] + A[2][1] * v[1] + A[2][2] * v[2])


def _axis_rot(axis, ang):
    x, y, z = axis
    n = math.sqrt(x * x + y * y + z * z)
    x, y, z = x / n, y / n, z / n
    c, s = math.cos(ang), math.sin(ang)
    C = 1 - c
    return ((c + x * x * C, x * y * C - z * s, x * z * C + y * s),
            (y * x * C + z * s, c + y * y * C, y * z * C - x * s),
            (z * x * C - y * s, z * y * C + x * s, c + z * z * C))


_CHAINS = {side: [(IDX[name], tuple(pos), _qmat(quat), tuple(axis), tuple(anchor), ref)
                  for name, pos, quat, axis, anchor, ref in leg["chain"]] for side, leg in LEGS.items()}
_FOOT = {side: tuple(leg["foot"]) for side, leg in LEGS.items()}
_IMU_RT = tuple(zip(*_qmat(IMU_QUAT)))                  # IMU 姿态的转置


def foot_raw(q, side):
    """一只脚的脚底参考点在 IMU 坐标里的位置（米）。q：15 个关节角（JOINT_ORDER 的顺序，弧度）。
    跟 MuJoCo 的 mj_kinematics 一样：先放这一节（相对上一节的位置、姿态），再绕关节轴转 (q − 零点)。"""
    R = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    p = (0.0, 0.0, 0.0)
    for k, pos, Rb, axis, anchor, ref in _CHAINS[side]:
        d = _mv(R, pos)
        p = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
        R = _mm(R, Rb)
        ang = q[k] - ref
        if any(anchor):
            an = _mv(R, anchor)
            R = _mm(R, _axis_rot(axis, ang))
            back = _mv(R, anchor)
            p = (p[0] + an[0] - back[0], p[1] + an[1] - back[1], p[2] + an[2] - back[2])
        else:
            R = _mm(R, _axis_rot(axis, ang))
    f = _mv(R, _FOOT[side])
    w = (p[0] + f[0] - IMU_POS[0], p[1] + f[1] - IMU_POS[1], p[2] + f[2] - IMU_POS[2])
    return _mv(_IMU_RT, w)


def _frame(g):
    """机身系重力 → 水平前、水平左、竖直上三个方向（都在机身系里）；读数不对回 None。"""
    n = math.sqrt(g[0] * g[0] + g[1] * g[1] + g[2] * g[2])
    if n < 0.5:
        return None
    up = (-g[0] / n, -g[1] / n, -g[2] / n)
    fx = (1.0 - up[0] * up[0], -up[1] * up[0], -up[2] * up[0])
    m = math.sqrt(fx[0] * fx[0] + fx[1] * fx[1] + fx[2] * fx[2])
    if m < 1e-6:
        return None
    fx = (fx[0] / m, fx[1] / m, fx[2] / m)
    fy = (up[1] * fx[2] - up[2] * fx[1], up[2] * fx[0] - up[0] * fx[2], up[0] * fx[1] - up[1] * fx[0])
    return fx, fy, up


def feet(q, g):
    """{"left"/"right": (往前 mm, 往左 mm, 往上 mm)}：脚底在「IMU 原点、跟重力对齐」的坐标里。g 不对回 None。"""
    fr = _frame(g)
    if fr is None:
        return None
    fx, fy, up = fr
    out = {}
    for side in ("left", "right"):
        p = foot_raw(q, side)
        dot = lambda a: (p[0] * a[0] + p[1] * a[1] + p[2] * a[2]) * 1000.0     # noqa: E731
        out[side] = (dot(fx), dot(fy), dot(up))
    return out


# ---------------- 拆步 ----------------

def _med(xs):
    return median(xs) if xs else None


def _r(v, nd=1):
    return None if v is None else round(v, nd)


def gait(cols, a, b):
    """cols 的第 a..b-1 帧 → 左右脚各自的步数、每步撑地时长、往后蹬、横着蹬、抬脚高度、撑地时左右倾、机身离撑地脚多高。
    数都不取整（报告里再取）。帧里没关节或没重力的当「看不出哪只撑地」，会把前后两步断开。"""
    t, Q, G = cols["t"], cols["q"], cols["g"]
    TQ = cols.get("tq") or [None] * len(t)
    F, FT, lab, roll = [], [], [], []
    for i in range(a, b):
        f = feet(Q[i], G[i]) if Q[i] and G[i] else None
        F.append(f)
        FT.append(feet(TQ[i], G[i]) if f is not None and TQ[i] else None)
        if f is None:
            lab.append("?")
            roll.append(None)
            continue
        dh = f["left"][2] - f["right"][2]
        lab.append("L" if dh < -MARGIN_MM else "R" if dh > MARGIN_MM else "D")
        g = G[i]
        roll.append(math.degrees(math.atan2(g[1], -g[2])))
    side_of = {"L": "left", "R": "right"}
    agg = {s: {"dur": [], "push": [], "side": [], "lift": [], "lift_t": []} for s in "LR"}
    steps = []
    i, n = 0, len(lab)
    while i < n:
        j = i
        while j < n and lab[j] == lab[i]:
            j += 1
        s = lab[i]
        if s in "LR" and j - i >= MIN_SEG:
            me, other = side_of[s], side_of["R" if s == "L" else "L"]
            dur = 1000.0 * (t[a + j - 1] - t[a + i])
            push = F[i][me][0] - F[j - 1][me][0]
            side = F[i][me][1] - F[j - 1][me][1]
            lift = max(F[k][other][2] - F[k][me][2] for k in range(i, j))
            lt = [FT[k][other][2] - FT[k][me][2] for k in range(i, j) if FT[k] is not None]
            A = agg[s]
            A["dur"].append(dur)
            A["push"].append(push)
            A["side"].append(side)
            A["lift"].append(lift)
            if lt:
                A["lift_t"].append(max(lt))
            steps.append({"foot": me, "t": round(t[a + i], 2), "ms": round(dur), "push_mm": round(push, 1),
                          "lift_mm": round(lift, 1)})
        i = j
    out = {"frames": n, "share": {k: round(100.0 * lab.count(k) / n, 1) if n else None for k in ("L", "R", "D")}}
    for s, me in side_of.items():
        other = "R" if s == "L" else "L"
        rolls = [roll[k] for k in range(n) if lab[k] == s]
        hs = [-F[k][me][2] for k in range(n) if lab[k] == s]
        out[me] = {"steps": len(agg[s]["dur"]), "stance_ms": _med(agg[s]["dur"]), "push_mm": _med(agg[s]["push"]),
                   "side_mm": _med(agg[s]["side"]),
                   "lift_mm": _med(agg[other]["lift"]), "lift_target_mm": _med(agg[other]["lift_t"]),   # 这只脚抬的：另一只撑地那几步
                   "roll_deg": _med(rolls), "height_mm": _med(hs)}
    out["steps"] = steps
    return out


def rounded(g):
    """报告里存的样子：数取整到合适的位数。"""
    out = {"frames": g["frames"], "share": g["share"], "steps": g["steps"][:80]}
    for me in ("left", "right"):
        s = g[me]
        out[me] = {"steps": s["steps"], "stance_ms": _r(s["stance_ms"], 0), "push_mm": _r(s["push_mm"]),
                   "side_mm": _r(s["side_mm"]), "lift_mm": _r(s["lift_mm"]), "lift_target_mm": _r(s["lift_target_mm"]),
                   "roll_deg": _r(s["roll_deg"]), "height_mm": _r(s["height_mm"])}   # 1 位：跟结论句里的说法对得上
    L, R = g["left"]["roll_deg"], g["right"]["roll_deg"]
    out["roll_mid_deg"] = _r((L + R) / 2, 2) if L is not None and R is not None else None   # 两边撑地时倾斜的中点
    return out


# ---------------- 结论 ----------------

def _gap(a, b, abs_gap, rel_gap):
    """a 比 b 小得够多吗（都是正数比）。"""
    return a is not None and b is not None and b - a >= abs_gap and b - a >= rel_gap * max(abs(a), abs(b))


def _word(v, side):
    """往撑地那边（side）倾了 v 度 → 人话。"""
    if abs(v) < 0.05:
        return "左右没倾"
    return f"往{side} {v:.1f}°" if v > 0 else f"反而往{'右' if side == '左' else '左'} {-v:.1f}°"


def verdict(g, action):
    """左右对比的结论句（list），只有两类：哪只脚蹬得短（顺带说撑地时间）、撑地时身体压没压到那一边。
    前进 / 后退两类都看；左移 / 右移只看横着蹬；转向只给数不下结论。抬脚、机身高这些只存数、不下结论。
    步数不够、差得不够大就不说（在句子里说为什么不说）。"""
    L, R = g["left"], g["right"]
    if L["steps"] < MIN_STEPS or R["steps"] < MIN_STEPS:
        return [f"步数太少（左脚 {L['steps']} 步、右脚 {R['steps']} 步，要各 {MIN_STEPS} 步以上）：不下结论，录长一点"]
    if action not in ("forward", "back", "left", "right"):
        return ["转向的左右本来就不一样：只给数，不下结论"]
    out = []
    if action in ("forward", "back"):
        key, what = "push_mm", ("往后蹬" if action == "forward" else "往前蹬")
    else:
        key, what = "side_mm", "横着蹬"
    pl, pr = (abs(L[key]) if L[key] is not None else None), (abs(R[key]) if R[key] is not None else None)
    sl, sr = L["stance_ms"], R["stance_ms"]
    short = "右" if _gap(pr, pl, PUSH_GAP_MM, PUSH_GAP_REL) else "左" if _gap(pl, pr, PUSH_GAP_MM, PUSH_GAP_REL) else None
    if short:
        mine, other = (pr, pl) if short == "右" else (pl, pr)
        s = f"{short}脚蹬得短：每步{what} {mine:.0f} mm，另一只 {other:.0f} mm"
        ms_me, ms_ot = (sr, sl) if short == "右" else (sl, sr)
        if _gap(ms_me, ms_ot, STANCE_GAP_MS, STANCE_GAP_REL):
            s += f"；{short}脚撑地的时间也短（{ms_me:.0f} ms 对 {ms_ot:.0f} ms）"
        out.append(s)
    else:
        out.append(f"两只脚{what}差不多（左 {pl:.0f} mm、右 {pr:.0f} mm）" if pl is not None and pr is not None
                   else f"{what}算不出来")
    if action in ("forward", "back") and L["roll_deg"] is not None and R["roll_deg"] is not None:
        to_l, to_r = L["roll_deg"], -R["roll_deg"]          # 往撑地那边倾了多少（正 = 压过去了）
        if abs(to_l - to_r) >= ROLL_GAP_DEG and min(to_l, to_r) < ROLL_REACH_DEG:
            bad, good = ("右", "左") if to_r < to_l else ("左", "右")
            vb, vg = (to_r, to_l) if bad == "右" else (to_l, to_r)
            out.append(f"{bad}脚撑地时身体没压到{bad}边（{_word(vb, bad)}）；{good}脚撑地时压到了（{_word(vg, good)}）")
        elif to_l < ROLL_REACH_DEG and to_r < ROLL_REACH_DEG:
            out.append(f"两只脚撑地时身体都没怎么往撑地那边压（左撑 {_word(to_l, '左')}、右撑 {_word(to_r, '右')}）")
        else:
            out.append(f"撑地时身体两边都压过去了（左撑 {_word(to_l, '左')}、右撑 {_word(to_r, '右')}）")
    return out
