"""生成「官方情绪」那一段：data/emotions.js、data/emotions-sources.json、motions/emotion-*/{preview.mp4, poster.webp}。

素材全部来自 Pollen Robotics 的 microduck_emotions（Apache-2.0），钉在下面的 SHA。
预览视频就是官方仓库 previews/ 里的演示（官方在自己的仿真里按关键帧做出来的），这里只做了：
按鸭子的上下范围裁成正方形、缩到 540×540、重新编码（声音留着，单声道 64 kbps）。不画、不补帧。
封面是同一段视频里取的一帧（时间点在 POSTER_AT），同样裁剪。

装死（play_dead）不收：鸭子主程序没有它要的分关节姿态和卸力，Studio 也不列。
中文名、一句话说明、秒数跟 Studio 的 software/studio/studio/emotions.py（2026.12.9）一致：秒数是鸭子上那份关键帧的长度，
跟官方视频的长度不完全一样。

用法（要 ffmpeg 和 numpy）：
    python tools/import_emotions.py [--cache 放下载文件的目录]
没给 --cache 就用系统临时目录，跑完删掉。
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHA = "431c73df8a9d3cb6b6067d09ced6c169fdfa59fd"
REPO = "https://github.com/pollen-robotics/microduck_emotions"
RAW = f"https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/{SHA}/"
TREE = f"{REPO}/tree/{SHA}"
ARCHIVE = f"{REPO}/archive/{SHA}.zip"

# (名字, 中文名, 一句话, 鸭子上的秒数)：顺序和文字照 Studio 的 emotions.py
CATALOG = (
    ("sad", "难过", "垂下头，轻轻摇头，发出低低的咕咕声。", 7.5),
    ("devastated", "委屈", "坐下来，垂头抽泣，做完保持坐着（用「坐下 / 站起」站回来）。", 8.5),
    ("curious", "好奇", "左右歪头，像在问「这是什么？」。", 2.9),
    ("mmh", "疑惑", "小幅歪头，发出一声疑问。", 1.9),
    ("yes", "点头", "点一下头，嘎一声表示同意。", 1.4),
    ("yes_fast", "爽快答应", "利落地点头，短短地应一声。", 1.4),
    ("no", "摇头", "摇一下头，用两声叫声表示拒绝。", 1.7),
    ("defiant", "不服气", "抬起嘴巴，左右各叫一声。", 2.1),
    ("angry", "生气", "昂头，连续甩头和叫几声。", 2.5),
    ("mock", "调皮", "左右晃头，发出逗趣的声音。", 2.5),
    ("excited", "兴奋", "越来越快地摆头，身体跟着起伏。", 3.3),
    ("impatient", "不耐烦", "快速摇头、晃身，催促一下。", 2.5),
    ("laugh", "大笑", "抬头晃身，发出一串笑声。", 2.9),
)
SKIP = {"play_dead"}
POSTER_AT = {"sad": 3.0, "devastated": 4.0, "curious": 1.0, "mmh": 0.8, "yes": 0.5, "yes_fast": 0.5, "no": 0.6,
             "defiant": 0.7, "angry": 0.9, "mock": 1.0, "excited": 1.4, "impatient": 0.8, "laugh": 1.1}
BG = ("#FFD3A6", "#FFC21F", "#ECE9E1")

# 跟某一个情绪有关的额外说明（官方 emotions.json 的 robot_note，和鸭子上那份文件的差别）
NOTES = {
    "sad": "官方特意把低头幅度减了一半：低得太多，头的重量往前，真鸭子会往前迈一步。",
    "devastated": "做到一半会坐下，做完保持坐着，要用「坐下 / 站起」站回来。官方视频开头多 0.3 秒，鸭子上没有这一段。",
    "curious": "鸭子上只做左右歪头。视频里头还会先往前伸，那一段会让真鸭子往前迈步，官方给真机的版本去掉了。",
    "no": "官方视频里的叫声有三种，鸭子上装的是其中一种。",
    "angry": "第一声叫时嘴张到最大（嘴里叼着东西会掉）。官方的叫声有两种，鸭子上装的是其中一种。",
}

COMMON = [
    {"s": "todo", "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"},
    {"s": "ok", "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"},
    {"s": "half", "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"},
    {"s": "half", "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"},
    {"s": "half", "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"},
]


def fetch(path, cache):
    target = cache / path
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(RAW + path, headers={"User-Agent": "motion-plaza-import"})
        with urllib.request.urlopen(req, timeout=120) as r:
            target.write_bytes(r.read())
    return target


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def size_text(n):
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def duck_rows(video):
    """白壳和橙色（嘴、脚）在画面里的最高、最低行（1080×1920 的坐标），用来定正方形裁剪的位置。"""
    import numpy as np
    w, h = 270, 480
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps=10,scale={w}:{h}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(int)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    duck = ((r > 170) & (g > 165) & (b > 150) & (abs(r - b) < 60)) | ((r > 180) & (g > 60) & (g < 210) & (b < 110))
    rows = np.where(duck.any(axis=(0, 2)))[0]
    return int(rows.min()) * 4, int(rows.max()) * 4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="plaza-emotions-") as scratch:
        cache = Path(args.cache) if args.cache else Path(scratch)
        catalog_path = fetch("emotions.json", cache)
        catalog = {e["name"]: e for e in json.loads(catalog_path.read_text(encoding="utf-8"))["emotions"]}
        if set(catalog) - SKIP != {c[0] for c in CATALOG}:
            raise SystemExit("官方目录跟这里的 13 个对不上，先看一眼上游再改 CATALOG")
        motions, records = [], []
        for i, (eid, label, desc, seconds) in enumerate(CATALOG):
            entry, mid = catalog[eid], "emotion-" + eid
            folder = ROOT / "motions" / mid
            folder.mkdir(parents=True, exist_ok=True)
            video = fetch(entry["video"], cache)
            top, bottom = duck_rows(video)
            y = max(0, min(1920 - 1080, (top + bottom) // 2 - 540)) // 2 * 2
            crop = f"crop=1080:1080:0:{y}"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", crop + ",scale=540:540:flags=lanczos",
                            "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                            "-map_metadata", "-1", "-c:a", "aac", "-b:a", "64k", "-ac", "1", str(folder / "preview.mp4")], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(POSTER_AT[eid]), "-i", str(video), "-frames:v", "1",
                            "-vf", crop + ",scale=560:560:flags=lanczos", "-quality", "82", str(folder / "poster.webp")], check=True)
            files = []
            for path, what in [(entry["keyframes"], "官方关键帧：头、身体、嘴，每 0.1 秒一格")] + \
                              [(s, "官方叫声") for s in entry["sounds"]]:
                local = fetch(path, cache)
                files.append({"name": path, "what": what, "size": size_text(local.stat().st_size), "href": RAW + path})
            files.append({"name": "LICENSE", "what": "Apache-2.0 许可全文", "size": "11 KB", "href": RAW + "LICENSE"})
            checks = list(COMMON)
            if eid in NOTES:
                checks.insert(2, {"s": "half", "t": NOTES[eid]})
            motions.append({
                "id": mid, "emotionId": eid, "name": label, "source": "official", "type": "emotion",
                "desc": desc, "meta": f"{seconds:g} s", "bg": BG[i % 3],
                "pills": ["关键帧 + 叫声", f"{seconds:g} s", "要配套驱动 control.68"],
                "status": {"text": "下一版软件（2026.12.9）起能用", "kind": "dashed"},
                "media": {"label": "Pollen 官方演示", "audio": True, "original": RAW + entry["video"],
                          "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"},
                "checksTitle": "在复刻版上怎么用",
                "checks": checks,
                "filesTitle": "官方原始文件",
                "files": files,
                "download": {"href": ARCHIVE, "label": "下载官方原始文件 ↗", "external": True},
                "credit": {"author": "Pollen Robotics", "license": "Apache-2.0", "url": TREE,
                           "text": "pollen-robotics/microduck_emotions · 提交 " + SHA[:7]},
                "retrainTitle": "想做一个自己的情绪？",
                "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。"
                           "官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
                "retrainLink": {"href": TREE, "label": "看官方的格式说明"},
            })
            records.append({"id": eid, "video": RAW + entry["video"], "video_sha256": sha256(video), "crop_y": y,
                            "preview": f"motions/{mid}/preview.mp4", "preview_sha256": sha256(folder / "preview.mp4"),
                            "poster": f"motions/{mid}/poster.webp", "poster_at_s": POSTER_AT[eid],
                            "poster_sha256": sha256(folder / "poster.webp")})
            print("ok", mid, "crop y", y, flush=True)
    head = ("// 官方情绪（Pollen Robotics microduck_emotions，Apache-2.0）。tools/import_emotions.py 生成，不要手改。\n"
            "// 不放进「全部动作」：首页单独一段（#emotions），详情页按 id 照样能打开。\n")
    body = "(function (P) {\n  P.sources.official = '官方情绪';\n  P.emotions = " + \
           json.dumps(motions, ensure_ascii=False, indent=2).replace("\n", "\n  ") + ";\n})(window.PLAZA);\n"
    (ROOT / "data/emotions.js").write_text(head + body, encoding="utf-8", newline="\n")
    sources = {"repo": REPO, "commit": SHA, "catalog_sha256": sha256(catalog_path), "excluded": sorted(SKIP),
               "changes": "预览：官方 previews/<名字>.mp4 按鸭子上下范围裁成 1080×1080、缩到 540×540、重新编码（H.264 + AAC 单声道 64 kbps）；"
                          "封面：同一视频 poster_at_s 处的一帧，同样裁剪，缩到 560×560 存 WebP。",
               "items": records}
    (ROOT / "data/emotions-sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2) + "\n",
                                                     encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
