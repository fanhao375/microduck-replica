"""官方情绪：鸭子主程序 robotd 自己会做的 13 个情绪（官方 0.23.2 robotd/src/emotion.rs；配套驱动 control.68 起带上情绪文件）。

怎么做：`robot.do <名字>`，跟踢腿、倒立、跳一样（网页点「做」走同一条 pad.op skill；手柄键在「按键设置」里存成
do:<名字>，padd 照样发 robot.do）。做的时候主程序自己管头、身体、嘴，速度归零、摇杆暂停，叫声走主程序自己的声卡；
「委屈」做到一半会坐下，做完保持坐着。只在「上一拍走路策略在驱动、没摔、没在做别的动作」时开始，一次一个，
正做着再按会被主程序丢掉（X 键按住会连着发：做完一遍接着再做）。

主程序认哪些：robot.policies 和 robot.skills 都不带情绪名，只有 robot.subscribe 的回复里 skills 把情绪名接在技能后面
（robotd main.rs RobotSubscribe）。Studio 本来就有这条订阅（有页面在看才开），robotd.py 把回复存在 do_names，
不为这个另外问。情绪文件在卡上 /var/lib/robot/emotions/（robotd.toml [emotions] dir 的默认值），主程序启动时读，
缺了就不认。配套驱动（control.68 起）的安装会把 13 个情绪的 26 个文件（Pollen Robotics microduck_emotions，Apache-2.0，
同目录 NOTICE.txt）装到那里，「恢复旧配套驱动」时和驱动一起拿走。

装死（play_dead）要分关节姿态和卸力，主程序没有，不列。
"""

EMOTION_DIR = "/var/lib/robot/emotions"

# (名字, 中文名, 一句话, 大约几秒)：顺序就是页面上的顺序；中文名沿用 12-07 那版，秒数是主程序那份关键帧的长度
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
NAMES = tuple(c[0] for c in CATALOG)
CN = {c[0]: c[1] for c in CATALOG}


def loaded(do_names, policy_skills=None):
    """主程序认的官方情绪（集合）。do_names：robot.subscribe 回复的 skills（robot.do 认的全部名字）；
    减掉走路模型自带的技能（同名时 robot.do 先做技能）。没读到（订阅还没开过、主程序太旧回复里没有 skills）回 None。"""
    if not isinstance(do_names, (list, tuple)):
        return None
    skills = {s for s in policy_skills or () if isinstance(s, str)}
    return {n for n in do_names if isinstance(n, str) and n in CN and n not in skills}


def missing_why(name):
    return (f"主程序没认到「{CN.get(name, name)}」：卡上 {EMOTION_DIR}/ 缺 {name}.json。"
            "到「设置 → 配套驱动更新」装新版配套驱动（control.69），会一起装上情绪文件")


def view(do_names, policy_skills=None):
    """动作页用：[{name, label, note, seconds, loaded(True / False / None=没读到), why}]，和一句总说明（都认到 / 没读到时 None）。"""
    got = loaded(do_names, policy_skills)
    rows = []
    for name, label, note, seconds in CATALOG:
        ok = None if got is None else name in got
        rows.append({"name": name, "label": label, "note": note, "seconds": seconds, "loaded": ok,
                     "why": missing_why(name) if ok is False else None})
    note = None
    if got is not None and not got:
        note = (f"主程序没认到官方情绪：卡上 {EMOTION_DIR}/ 缺情绪文件（或者主程序版本不带情绪）。"
                "到「设置 → 配套驱动更新」装新版配套驱动（control.69），会一起装上 13 个情绪")
    elif got is not None and len(got) < len(NAMES):
        lack = "、".join(CN[n] for n in NAMES if n not in got)
        note = f"主程序有 {len(NAMES) - len(got)} 个情绪没认到（{lack}）：卡上 {EMOTION_DIR}/ 缺对应的文件，重新装一次新版配套驱动（control.69）就会补上"
    return rows, note
