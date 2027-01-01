"""Install four pinned Pollen policies on a pristine offline 1104 build only."""
import hashlib
import json
from pathlib import Path

from factory_control import local, require

REVISION = '9a27b7ae49d1d1fadfaeb8e0a4a783514319d8dc'
SOURCE = 'https://huggingface.co/pollen-robotics/microduck-policies/tree/' + REVISION
ASSETS = Path(__file__).with_name('policies-v12')
META_SHA = 'b00297bdc52244de002261ac58954f687e9e28b97a87a6b94601a9f4de0fa001'
SHA = {
    'sitstand': 'a6f102d9fd655782ba85bfffe18175c34621da719cffcdd673be7982a06fc254',
    'swizzle': '7b581097a9bc4782a695fd7654edb0c565649ad593ae439563ddf4b2b2e8a8c7',
    'crouch': 'a1a084be240469c76ac9d3fa44d4792f16d4b1da60398b3ecd3cfc5e2244d990',
    'standup': 'ce894d30b3343036d499bfac1102bdaa58d59a21c1b58401ecb70fb6a2f63e0a',
}
ORIGINAL = {
    'sitstand': '1c94934c6421ec72ed48079cea74966868a7a59f7d732e0207d0f7bdaeed3c50',
    'swizzle': '14195135fcaa60cc45c36181d31542e76f07d873261ecae41dca72c0b795fcc8',
    'crouch': '82be20b115d925ab5adfd20c12188364dd841a2c533eba3bfd64fb9212fe4aa4',
    'standup': '2575b5894bcd8e3fdbe005b1a7b90d9491085726df32000c26cf5b92b7a10ebb',
}
CONFIG_SHA = '2607d98b64818ffc2d27e55fd9722dad022ce43150ea513d410f615f2007f4e9'
BASE = '/opt/robot/feetech-ft5-r5'
DOC = '/usr/share/doc/microduck'
CONFIGS = ['/etc/robot/feetech-ft5/' + f for f in ('robotd.toml', 'robotd.saved.toml')]
OLD = 'models/' + ORIGINAL['sitstand'][:32]
NEW = 'models/' + SHA['sitstand'][:32]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + '\n').encode()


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


def adapt(key, files, entry, onnx):
    """Use only the 1104 HD-1910 runtime interface, never old training/calibration records."""
    contract = json.loads(files['deployment-contract.json'])
    manifest = json.loads(files['manifest.json'])
    policy = entry['policy']
    for obj in (contract, manifest):
        for field in ('training', 'training_snapshot_sha256', 'model_origin', 'export_source_revision',
                      'checkpoint', 'training_snapshot', 'training_source', 'training_adapter_revision',
                      'evaluation_source_revision', 'training_physics', 'configuration_audit', 'command_note',
                      'hardware_calibration', 'training_hardware_calibration', 'action_filter_note',
                      'runtime_only_settings', 'runtime_execution_preset'):
            obj.pop(field, None)
        if 'runtime_compatibility' in obj:
            # control.69 reads this route before it will load a manual recovery model.
            native = obj['runtime_compatibility']['native_runtime']
            obj['runtime_compatibility'] = {'native_runtime': {'route': native['route']},
                                            'requires_passive_roller_hardware': True,
                                            'automatic_deployment': False}
        obj.update(deployment_verified=False, source_revision=REVISION, source_model=policy['file'])
    manifest.update(onnx_sha256=SHA[key], schema_version=2, model_api=1, obs_len=61, action_len=14,
                    robot={'model': 'microduck', 'hw_rev': 1, 'servos': 'hd1910', 'control_hz': 50},
                    description='Pollen Robotics v12 / ' + policy['file'] + ' / HD-1910',
                    action_scale=policy.get('action_scale', 1.0))
    if 'training' in policy:
        manifest['training'] = policy['training']
    contract.update(onnx_metadata=entry['metadata'], note='Pollen Robotics v12 ONNX, 1104 HD-1910 interface')
    if key == 'sitstand':
        for k in ('name', 'kind', 'command', 'ramp_s', 'unwind_s'):
            manifest[k] = policy[k]
        manifest.update(entry_pose='standing', task=contract['task'])
        runtime = json.loads(files['deployment-runtime.json'])
        files['deployment-runtime.json'] = encode({'schema': runtime['schema'], 'model_sha256': SHA[key],
                                                    'commands': runtime['commands'], 'source': '1104 HD-1910'})
    elif key == 'swizzle':
        # The original swizzle used 1.0 with no filter. The v12 gait needs 0.8 and 0.5/0.7.
        for obj in (contract, manifest):
            obj['action_filter'].update(enabled=True, head_alpha=0.5, legs_alpha=0.7)
            obj['required_policy_settings'].update(action_scale=0.8, head_lowpass=0.5, legs_lowpass=0.7)
        contract['actions']['joint_pos'].update(scale=0.8, head_alpha=0.5, legs_alpha=0.7)
        contract.update(runtime_action_scale=0.8, action_mapping='q_target = home + 0.8 * raw_policy_output, then per-joint lowpass')
    elif key == 'standup':
        require(contract['runtime_compatibility']['native_runtime']['route'] == 'manual_skill'
                and contract['command_contract'] == {'encoding': 'constant', 'idle': [0, 0, 0],
                                                     'twist': 'zeros', 'head': 'zeros', 'body': 'zeros'},
                'expected manual zero-command recovery')
        files['deployment-profile.toml'] = (b'# HD-1910 manual roller recovery, zero command, 5 s maximum\n'
                                             b'[policy]\nhead_lowpass = 1.0\nlegs_lowpass = 1.0\n')
    files.update({'policy.onnx': onnx, 'manifest.json': encode(manifest), 'deployment-contract.json': encode(contract)})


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
