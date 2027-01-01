"""Install four pinned Pollen policies on a pristine offline 1104 build only."""
import json
from pathlib import Path

from factory_control import local, require

from v12_format import (BASE, CONFIGS, DOC, META_SHA, NEW, OLD, ORIGINAL, REVISION,
                        SHA, SOURCE, adapt, digest, encode)

ASSETS = Path(__file__).with_name('policies-v12')
CONFIG_SHA = '2607d98b64818ffc2d27e55fd9722dad022ce43150ea513d410f615f2007f4e9'


def metadata():
    raw = (ASSETS / 'metadata.json').read_bytes()
    require(digest(raw) == META_SHA, 'wrong v12 metadata')
    return json.loads(raw)


def weights():
    result = {}
    for key, entry in metadata().items():
        data = (ASSETS / entry['policy']['file']).read_bytes()
        require(digest(data) == SHA[key], 'wrong v12 ONNX: ' + key)
        result[key] = data
    return result


def guide(original):
    intro = f"""Pollen Robotics 官方策略集 v12 · 四项
{SOURCE}
原始 ONNX 采用 Apache-2.0，许可正文见 /usr/share/common-licenses/Apache-2.0。
普通坐站使用 alpha_sitstand.onnx，滑行使用 roller.onnx，轮滑下蹲使用 roller_crouch.onnx，
手动轮滑起身使用 roller_stand_up.onnx。部署描述沿用 1104 的飞特 HD-1910 接口。
轮滑时先确认手柄设置。手动起身只在倒地时触发，不自动起身，不改原有按键。

一、其余六个模型的作者和许可"""
    text = original.replace('一、作者和许可', intro).replace('下面全部 10 个模型', '其余六个模型')
    text = text.replace('适用范围就是本文件开头说的这两个目录。',
                        '适用范围为普通走路、捡东西、左右踢、前滚翻和轮滑原地旋转。')
    text = text.replace('二、我们改了什么', '二、上述六个模型的处理记录')
    text = text.replace('十字键左按住 2 秒在蹲和转之间切', '切换按键见手柄设置')
    text = text.replace('按一下左摇杆（L3），手动测试用', '在按键设置中绑定轮滑起身，手动触发')
    for key in SHA:
        require(ORIGINAL[key] in text, 'missing model in 1104 guide')
        text = text.replace(ORIGINAL[key], SHA[key])
    require(intro in text, 'unexpected model guide')
    return text.replace(OLD, NEW).encode()


def install(root):
    """Preflight all inputs before writing. The caller discards a failed build."""
    require(root.resolve() != Path('/'), 'offline copy only')
    files = {}
    for name in CONFIGS:
        f = local(root, name)
        require(f.is_file() and digest(f.read_bytes()) == CONFIG_SHA, 'expected original 1104 config')
        files[name] = f.read_bytes().replace(OLD.encode(), NEW.encode())
    require(not local(root, BASE + '/' + NEW).exists(), 'existing sitstand policy')
    payload = local(root, DOC + '/payload.json')
    inventory = json.loads(payload.read_bytes())
    rows = {row['path']: row for row in inventory['files']}
    entries = metadata()
    for key, onnx in weights().items():
        sub = OLD if key == 'sitstand' else 'roller/' + key
        name = BASE + '/' + sub
        directory = local(root, name)
        wanted = {'manifest.json', 'deployment-contract.json', 'policy.onnx'}
        if key == 'standup':
            wanted.add('deployment-profile.toml')
        if key == 'sitstand':
            wanted.add('deployment-runtime.json')
        require({p.name for p in directory.iterdir()} == wanted, 'unexpected model folder ' + sub)
        current = {n: local(root, name + '/' + n).read_bytes() for n in sorted(wanted)}
        require(digest(current['policy.onnx']) == ORIGINAL[key], 'unexpected base weight ' + key)
        adapt(key, current, entries[key], onnx)
        files.update({name + '/' + n: raw for n, raw in current.items()})
    for name, raw in files.items():
        path = local(root, name)
        row = rows[name[1:]]
        require(path.stat().st_nlink == 1 and digest(path.read_bytes()) == row['sha256'], 'changed input ' + name)
        row.update(path=name[1:].replace(OLD, NEW), size=len(raw), sha256=digest(raw))
    files[DOC + '/payload.json'] = encode(inventory)
    model_doc = DOC + '/模型说明.txt'
    files[model_doc] = guide(local(root, model_doc).read_text(encoding='utf8'))
    for name, raw in files.items():
        f = local(root, name)
        require(f.stat().st_nlink == 1, 'linked image file')
        f.write_bytes(raw)
    local(root, BASE + '/' + OLD).rename(local(root, BASE + '/' + NEW))
    return {name.replace(OLD, NEW): digest(b) for name, b in files.items()}


def verify(root, expected):
    for name, sha in expected.items():
        require(digest(local(root, name).read_bytes()) == sha, 'policy readback failed: ' + name)
    for name in CONFIGS:
        raw = local(root, name).read_bytes()
        require(digest(raw.replace(NEW.encode(), OLD.encode())) == CONFIG_SHA and NEW.encode() in raw,
                'unexpected 1104 policy config')
    for key, sha in SHA.items():
        sub = NEW if key == 'sitstand' else 'roller/' + key
        path = local(root, BASE + '/' + sub + '/policy.onnx')
        require(digest(path.read_bytes()) == sha, 'policy mismatch: ' + key)
    return {'revision': REVISION, 'sha256': SHA}
