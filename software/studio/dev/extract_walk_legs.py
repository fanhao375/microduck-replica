"""从训练用的 MJCF 抽两条腿的运动链，写成 studio/walk_legs.py（走路体检的步态拆解用，鸭子上没有 MuJoCo）。
模型改了（腿长、脚底、IMU 位置）就在电脑上重跑一次，把生成的文件一起提交。

要 MuJoCo（电脑上有一份在 Robot\\Microduck\\tmp\\mj-py313）：
    py -3.13 dev/extract_walk_legs.py                      # 重写 studio/walk_legs.py
    py -3.13 dev/extract_walk_legs.py --fixture             # 再出一份单元测试用的参考夹具 tests/fixtures/walk-legs-fk.json
    py -3.13 dev/extract_walk_legs.py --compare <记录目录>   # 拿 raw-forward-*.json 跟手算脚本同一个算法比（汇报里那张表）

脚底参考点照手算脚本 gait_split.py / leg_height.py 的做法：官方站姿（关键帧 STAND）下，sole_left / sole_right
网格最低 2 mm 以内的顶点取平均，记在脚的局部坐标里。位置都相对 IMU（site "imu"），单位毫米。
"""
import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MJ = os.environ.get("MUJOCO_PY", "")
MODEL = os.environ.get("MICRODUCK_SCENE", "microduck_rl/src/mjlab_microduck/robot/microduck/scene_walk.xml")
SIDES = ("left", "right")
LEG = ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle")


def load(model_path):
    if MJ and MJ not in sys.path:
        sys.path.insert(0, MJ)
    import mujoco  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415
    m = mujoco.MjModel.from_xml_path(model_path)
    return mujoco, np, m


def sole_geoms(mujoco, m):
    out = {}
    for gi in range(m.ngeom):
        if m.geom_type[gi] != mujoco.mjtGeom.mjGEOM_MESH:
            continue
        name = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_MESH, m.geom_dataid[gi])
        if name in ("sole_left", "sole_right"):
            out["left" if name.endswith("left") else "right"] = gi        # 同一个网格有两个 geom：跟手算脚本一样取最后一个
    return out


def stand_pose(mujoco, m, d):
    key = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_KEY, "STAND")
    d.qpos[:] = m.key_qpos[key]
    d.qpos[0:3] = [0, 0, 0.3]
    d.qpos[3:7] = [1, 0, 0, 0]
    mujoco.mj_forward(m, d)
    return m.key_qpos[key].copy()


def extract(model_path):
    mujoco, np, m = load(model_path)
    d = mujoco.MjData(m)
    stand_pose(mujoco, m, d)
    imu = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, "imu")
    trunk = int(m.site_bodyid[imu])
    sole = sole_geoms(mujoco, m)
    out = {"imu": {"pos": [float(x) for x in m.site_pos[imu]], "quat": [float(x) for x in m.site_quat[imu]]}, "legs": {}}
    for side in SIDES:
        gi = sole[side]
        mid = m.geom_dataid[gi]
        verts = m.mesh_vert[m.mesh_vertadr[mid]:m.mesh_vertadr[mid] + m.mesh_vertnum[mid]]
        R = d.geom_xmat[gi].reshape(3, 3)
        W = verts @ R.T + d.geom_xpos[gi]
        P = W[W[:, 2] < W[:, 2].min() + 0.002]
        loc = R.T @ (P.mean(0) - d.geom_xpos[gi])                       # 脚底点，在 geom 坐标里
        gq = m.geom_quat[gi]
        gR = np.zeros(9)
        mujoco.mju_quat2Mat(gR, gq)
        foot = m.geom_pos[gi] + gR.reshape(3, 3) @ loc                    # 换到脚那一节的坐标里
        chain = []
        b = int(m.geom_bodyid[gi])
        while b != trunk:
            if b == 0:
                raise SystemExit(f"{side} 脚往上找不到 IMU 所在的那一节")
            if m.body_jntnum[b] != 1:
                raise SystemExit(f"{mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, b)} 不是正好一个关节：这个脚本不认")
            j = m.body_jntadr[b]
            if m.jnt_type[j] != mujoco.mjtJoint.mjJNT_HINGE:
                raise SystemExit("腿上有不是转轴的关节：这个脚本不认")
            chain.append({"joint": mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_JOINT, j),
                          "pos": [float(x) for x in m.body_pos[b]], "quat": [float(x) for x in m.body_quat[b]],
                          "axis": [float(x) for x in m.jnt_axis[j]], "anchor": [float(x) for x in m.jnt_pos[j]],
                          "ref": float(m.qpos0[m.jnt_qposadr[j]])})
            b = int(m.body_parentid[b])
        chain.reverse()
        names = [c["joint"] for c in chain]
        if names != [f"{side}_{k}" for k in LEG]:
            raise SystemExit(f"{side} 腿的关节顺序不是 {LEG}：{names}")
        out["legs"][side] = {"chain": chain, "foot": [float(x) for x in foot]}
    return out


def write_module(data, model_path, path):
    r = lambda v: "(" + ", ".join(repr(round(float(x), 9)) for x in v) + ")"   # noqa: E731
    lines = ['"""两条腿的运动链常量：dev/extract_walk_legs.py 从 MJCF 生成的，别手改（模型变了重跑那个脚本）。',
             f"来源：{Path(model_path).name}（mjlab_microduck/robot/microduck）。长度米、四元数 w x y z。",
             '"""',
             f"IMU_POS = {r(data['imu']['pos'])}",
             f"IMU_QUAT = {r(data['imu']['quat'])}",
             "# 每条腿从机身往下：(关节名, 这一节相对上一节的位置, 姿态四元数, 关节轴, 轴上一点, 关节零点)",
             "LEGS = {"]
    for side in SIDES:
        leg = data["legs"][side]
        lines.append(f'    "{side}": {{')
        lines.append('        "chain": (')
        for c in leg["chain"]:
            lines.append(f'            ("{c["joint"]}", {r(c["pos"])}, {r(c["quat"])}, {r(c["axis"])}, {r(c["anchor"])}, '
                         f'{round(c["ref"], 9)!r}),')
        lines.append("        ),")
        lines.append(f'        "foot": {r(leg["foot"])},   # 脚底参考点（站姿下脚底最低 2 mm 的顶点平均），在脚那一节的坐标里')
        lines.append("    },")
    lines.append("}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


class MjFeet:
    """手算脚本（gait_split.py / leg_height.py）的 feet()：用 MuJoCo 算，做参考。"""

    def __init__(self, model_path):
        self.mujoco, self.np, self.m = load(model_path)
        mujoco, m = self.mujoco, self.m
        self.d = mujoco.MjData(m)
        self.stand = stand_pose(mujoco, m, self.d)
        names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_JOINT, j) for j in range(1, m.njnt)]
        self.qadr = {n: m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in names}
        self.imu = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, "imu")
        self.sole = sole_geoms(mujoco, m)
        self.loc = {}
        for side, gi in self.sole.items():
            mid = m.geom_dataid[gi]
            V = m.mesh_vert[m.mesh_vertadr[mid]:m.mesh_vertadr[mid] + m.mesh_vertnum[mid]]
            R = self.d.geom_xmat[gi].reshape(3, 3)
            W = V @ R.T + self.d.geom_xpos[gi]
            P = W[W[:, 2] < W[:, 2].min() + 0.002]
            self.loc[side] = R.T @ (P.mean(0) - self.d.geom_xpos[gi])

    def raw(self, order, qrow):
        """{side: IMU 坐标里的脚底点（米）}"""
        mujoco, d, np = self.mujoco, self.d, self.np
        d.qpos[:] = self.stand
        d.qpos[0:3] = [0, 0, 0.3]
        d.qpos[3:7] = [1, 0, 0, 0]
        for n, v in zip(order, qrow):
            if n in self.qadr:
                d.qpos[self.qadr[n]] = v
        mujoco.mj_forward(self.m, d)
        Ri, pi = d.site_xmat[self.imu].reshape(3, 3), d.site_xpos[self.imu]
        return {side: Ri.T @ (d.geom_xmat[gi].reshape(3, 3) @ self.loc[side] + d.geom_xpos[gi] - pi)
                for side, gi in self.sole.items()}

    def feet(self, order, qrow, g):
        np = self.np
        up = -np.array(g) / np.linalg.norm(g)
        fx = np.array([1.0, 0, 0]) - up * up[0]
        fx /= np.linalg.norm(fx)
        fy = np.cross(up, fx)
        return {s: (float(p @ fx) * 1000, float(p @ fy) * 1000, float(p @ up) * 1000) for s, p in self.raw(order, qrow).items()}


def make_fixture(model_path, path):
    sys.path[:0] = [str(ROOT)]
    from studio.commit import JOINT_ORDER  # noqa: PLC0415
    mj = MjFeet(model_path)
    rng = random.Random(20261130)
    cases = []
    base = [float(mj.stand[mj.qadr[n]]) if n in mj.qadr else 0.0 for n in JOINT_ORDER]
    for k in range(40):
        q = list(base) if k == 0 else [v + rng.uniform(-0.6, 0.6) for v in base]
        g = [0.0, 0.0, -1.0] if k < 20 else [rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), -1.0]
        raw = mj.raw(JOINT_ORDER, q)
        cases.append({"q": [round(v, 6) for v in q], "g": [round(v, 6) for v in g],
                      "raw_mm": {s: [round(float(x) * 1000, 4) for x in p] for s, p in raw.items()},
                      "feet_mm": {s: [round(x, 4) for x in v] for s, v in mj.feet(JOINT_ORDER, q, g).items()}})
    Path(path).write_text(json.dumps({"made_by": "dev/extract_walk_legs.py --fixture", "model": Path(model_path).name,
                                      "order": list(JOINT_ORDER), "cases": cases}, ensure_ascii=False, indent=0),
                          encoding="utf-8")


# ---------- --compare：手算脚本的算法（MuJoCo）对 studio.walk_gait（纯 Python） ----------

def ref_gait(mj, order, c, a, b):
    """gait_split.py（每步时长、往后蹬、抬脚）+ leg_height.py（撑地时左右倾、机身高度）的算法，原样抄过来。"""
    np = mj.np
    t = np.array(c["t"])
    Q, G = np.array(c["q"], float), np.array(c["g"], float)
    F = [mj.feet(order, Q[i], G[i]) for i in range(a, b)]
    hL = np.array([f["left"][2] for f in F]); hR = np.array([f["right"][2] for f in F])      # noqa: E702
    xL = np.array([f["left"][0] for f in F]); xR = np.array([f["right"][0] for f in F])      # noqa: E702
    dh = hL - hR
    lab = np.where(dh < -3.0, "L", np.where(dh > 3.0, "R", "D"))
    tt = t[a:b]
    agg = {"L": {"dur": [], "sweep": [], "lift": []}, "R": {"dur": [], "sweep": [], "lift": []}}
    i = 0
    while i < len(lab):
        j = i
        while j < len(lab) and lab[j] == lab[i]:
            j += 1
        s = lab[i]
        if s in "LR" and j - i >= 3:
            x = xL if s == "L" else xR
            agg[s]["dur"].append(1000 * (tt[j - 1] - tt[i]))
            agg[s]["sweep"].append(x[i] - x[j - 1])
            agg[s]["lift"].append(dh[i:j].max() if s == "R" else (-dh[i:j]).max())
        i = j
    roll = np.degrees(np.arctan2(G[a:b, 1], -G[a:b, 2]))
    Ls, Rs = lab == "L", lab == "R"
    med = lambda v: float(np.median(v)) if len(v) else None   # noqa: E731
    return {"left": {"steps": len(agg["L"]["dur"]), "stance_ms": med(agg["L"]["dur"]), "push_mm": med(agg["L"]["sweep"]),
                     "lift_mm": med(agg["R"]["lift"]), "roll_deg": med(roll[Ls]), "height_mm": med(-hL[Ls])},
            "right": {"steps": len(agg["R"]["dur"]), "stance_ms": med(agg["R"]["dur"]), "push_mm": med(agg["R"]["sweep"]),
                      "lift_mm": med(agg["L"]["lift"]), "roll_deg": med(roll[Rs]), "height_mm": med(-hR[Rs])}}


def compare(model_path, folder):
    sys.path[:0] = [str(ROOT)]
    from studio import walk_gait, walkcheck  # noqa: PLC0415
    from studio.commit import JOINT_ORDER  # noqa: PLC0415
    mj = MjFeet(model_path)
    keys = (("steps", "步数", 0), ("stance_ms", "每步 ms", 0), ("push_mm", "往后蹬 mm", 1), ("lift_mm", "抬脚 mm", 1),
            ("roll_deg", "撑地时左倾 °", 2), ("height_mm", "机身高 mm", 1))
    worst = {}
    for raw_path in sorted(Path(folder).glob("raw-forward-*.json")):
        name = raw_path.stem[4:]
        rec = json.loads((raw_path.parent / f"rec-{name}.json").read_text(encoding="utf-8"))
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        c = raw["cols"]
        order = [j["name"] for j in rec["report"]["joints"]]
        assert order == list(JOINT_ORDER), order
        win = rec["report"]["window"]
        import bisect  # noqa: PLC0415
        # 手算脚本的窗口：np.searchsorted(t, start_s / end_s)（比报告的窗口两头各可能差一帧）
        a, b = bisect.bisect_left(c["t"], win["start_s"]), bisect.bisect_left(c["t"], win["end_s"])
        ref = ref_gait(mj, order, c, a, b)
        mine = walk_gait.gait(c, a, b)
        rep = walkcheck.analyze(c, "forward")["gait"]          # 报告里实际用的窗口
        print(f"\n{name}  窗口 {c['t'][a]:.2f}–{c['t'][b - 1]:.2f} s（手算脚本的窗口）")
        print(f"{'':14s}{'参考 左':>10s}{'鸭子 左':>10s}{'参考 右':>10s}{'鸭子 右':>10s}   报告窗口 左 / 右")
        for k, label, nd in keys:
            vals = []
            for side in ("left", "right"):
                rv, mv = ref[side][k], mine[side][k]
                vals += [rv, mv]
                if rv is not None and mv is not None:
                    worst[k] = max(worst.get(k, 0.0), abs(rv - mv))
            fmt = lambda v: "—" if v is None else f"{v:.{nd}f}"   # noqa: E731
            print(f"{label:14s}" + "".join(f"{fmt(v):>10s}" for v in vals)
                  + f"   {fmt(rep['left'][k])} / {fmt(rep['right'][k])}")
    print("\n最大差（参考 − 鸭子，同一个窗口）:", {k: round(v, 4) for k, v in worst.items()})


def real_fixture(model_path, raw_path, out_path, action="forward", pad=10):
    """一段真实记录裁到「推摇杆那一段」前后各 pad 帧，连同手算脚本算法（MuJoCo）的参考数一起写成 gz 夹具。"""
    import gzip  # noqa: PLC0415
    sys.path[:0] = [str(ROOT)]
    from studio import walkcheck  # noqa: PLC0415
    from studio.commit import JOINT_ORDER  # noqa: PLC0415
    c = json.loads(Path(raw_path).read_text(encoding="utf-8"))["cols"]
    t = c["t"]
    mov = [i for i, x in enumerate(c["app"]) if walkcheck._moving(x)]       # 跟 analyze 定窗口的办法一样
    a0, b0 = mov[0], mov[-1] + 1
    lo, hi = max(0, a0 - pad), min(len(t), b0 + pad)
    cut = {k: v[lo:hi] for k, v in c.items()}
    t1 = cut["t"][0]
    cut["t"] = [round(x - t1, 4) for x in cut["t"]]
    rep2 = walkcheck.analyze(cut, action)
    a, b = a0 - lo, b0 - lo
    assert (rep2["quality"]["used"], round(cut["t"][a], 2)) == (b - a, rep2["window"]["start_s"]), "裁完窗口变了"
    ref = ref_gait(MjFeet(model_path), list(JOINT_ORDER), cut, a, b)
    doc = {"made_by": "dev/extract_walk_legs.py --real-fixture", "source": Path(raw_path).name, "action": action,
           "window": [a, b], "reference": ref, "cols": cut}
    Path(out_path).write_bytes(gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--fixture", action="store_true", help="再写一份单元测试的参考夹具")
    ap.add_argument("--compare", metavar="DIR", help="拿目录里的 raw-forward-*.json / rec-forward-*.json 跟手算脚本比")
    ap.add_argument("--real-fixture", metavar="RAW", help="把一段真实记录裁小、带上参考数，写成 tests/fixtures/walkcheck-real-forward.json.gz")
    a = ap.parse_args()
    if a.compare:
        compare(a.model, a.compare)
        return
    if a.real_fixture:
        out = ROOT / "tests" / "fixtures" / "walkcheck-real-forward.json.gz"
        real_fixture(a.model, a.real_fixture, out)
        print(f"写了 {out}（{out.stat().st_size} 字节）")
        return
    data = extract(a.model)
    out = ROOT / "studio" / "walk_legs.py"
    write_module(data, a.model, out)
    print(f"写了 {out}")
    if a.fixture:
        fx = ROOT / "tests" / "fixtures" / "walk-legs-fk.json"
        make_fixture(a.model, fx)
        print(f"写了 {fx}")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    main()
