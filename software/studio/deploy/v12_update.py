"""One-time 1104 policy switch. No service restarts, motor commands or caller paths.

Only the signed helper may invoke run(). Keep the previous sitstand directory.
Exchange each complete roller directory with its backup on the same filesystem.
The intent file is durable before the first switch and makes power loss resumable.
"""
import ctypes
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import tomllib


DRIVER = '7112f291fb9f3ae12704803ec0dcb868abcbe666e78866c3cb7df4f671d65d9b'
BASE_HASH = 'f9970ec551bcddbeeae9748b0ce38f36450fa1497618c07920723849f975aa78'
ROLLERS = ('swizzle', 'crouch', 'standup')
DEPLOY = 'studio/deploy/'


class Refuse(ValueError):
    """Unrecognized card, model or config. Never adopt an unknown tree."""


def require(ok, why):
    if not ok:
        raise Refuse(why)


def trusted(path, directory=False):
    st = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022,
            'unsafe path '+path.name)
    if not directory:
        require(st.st_nlink == 1, 'unexpected hard link')
    return st


def safe_dir(path):
    for directory in [*reversed(path.parents), path]:
        trusted(directory, True)


def read(path, limit=2**20):
    safe_dir(path.parent)
    require(trusted(path).st_size <= limit, 'unexpected size '+path.name)
    return path.read_bytes()


def sync(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, data, previous=None):
    safe_dir(path.parent)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            if previous:
                os.fchown(fd, previous.st_uid, previous.st_gid)
                os.fchmod(fd, stat.S_IMODE(previous.st_mode))
            out.write(data)
            out.flush()
            os.fsync(fd)
        os.replace(tmp, path)
        sync(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def exchange(a, b):
    # Linux renameat2(RENAME_EXCHANGE). A non-atomic fallback would leave robotd
    # without a complete model folder across an unexpected power loss.
    swap = ctypes.CDLL(None, use_errno=True).renameat2
    if swap(-100, os.fsencode(a), -100, os.fsencode(b), 2):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))
    sync(a.parent)
    sync(b.parent)


def stage(directory, files):
    safe_dir(directory.parent)
    temp = Path(tempfile.mkdtemp(dir=directory.parent, prefix='.v12-stage-'))
    try:
        for name, data in files.items():
            with (temp/name).open('xb') as out:
                os.fchmod(out.fileno(), 0o644)
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
        temp.chmod(0o755)
        sync(temp)
        require(not os.path.lexists(directory), 'occupied staging path')
        temp.rename(directory)
        sync(directory.parent)
    finally:
        if temp.exists():
            shutil.rmtree(temp)


def updated_config(raw, fmt, restore):
    """Change one verified value, never restore a whole old calibration file."""
    parsed = tomllib.loads(raw.decode())
    pol = parsed['policy']
    old, new = [fmt.BASE+'/'+folder+'/policy.onnx' for folder in (fmt.OLD, fmt.NEW)]
    expected = fmt.BASE+'/roller/standup/policy.onnx'
    require([s.get('path') for s in pol.get('skill', []) if s.get('name') == 'roller_stand'] == [expected],
            'custom roller skill')
    current = pol.get('sitstand')
    require(current in (old, new) and raw.count(current.encode()) == 1, 'custom sitstand')
    desired = old if restore else new
    data = raw.replace(current.encode(), desired.encode())
    pol['sitstand'] = desired
    require(tomllib.loads(data.decode()) == parsed, 'unexpected TOML change')
    return data, current == new


def run(root, fmt, signed, action, check_idle):
    require(action in ('apply', 'restore'), 'invalid action')
    root = Path(root)
    base = root/fmt.BASE[1:]
    saved = base/'.v12-1104'
    marker = saved/'phase'
    safe_dir(base)
    if os.path.lexists(saved):
        safe_dir(saved)
    phase = read(marker, 32).decode() if os.path.lexists(marker) else ''
    require(phase in ('', 'applying', 'restoring', 'applied', 'restored'), 'unknown migration phase')
    if action == 'apply' and phase in ('applied', 'restored'):
        return phase
    if action == 'restore':
        require(phase in ('applied', 'applying', 'restoring'), 'no earlier models')
    restore = action == 'restore' or phase == 'restoring'
    preload = root/'usr/share/doc/microduck/factory-preload.json'
    require(preload.exists(), 'unrecognized base image')
    info = json.loads(read(preload))
    require(info.get('base_version') == '1104' and info.get('base_sha256') == BASE_HASH
            and b'BOARD=radxa-zero3' in read(root/'etc/armbian-release').splitlines(), 'wrong board')
    require(fmt.digest(read(base/'robotd', 16*1024*1024)) == DRIVER, 'unsupported driver')
    records = json.loads(signed(DEPLOY+'v12-files.json'))
    meta = signed(DEPLOY+'policies-v12/metadata.json')
    require(fmt.digest(meta) == fmt.META_SHA, 'metadata mismatch')
    entries = json.loads(meta)

    def check(key, files, version):
        return {n: fmt.digest(data) for n, data in files.items()} == records[key][version]

    def load(key, directory):
        safe_dir(directory)
        expected = records[key]['original']
        require(set(os.listdir(directory)) == set(expected), 'extra or missing file in '+key)
        files = {n: read(directory/n) for n in expected}
        require(check(key, files, 'original') or check(key, files, 'target'), 'custom files in '+key)
        return files

    def build(key, files):
        entry = entries[key]
        policy = signed(DEPLOY+'policies-v12/'+entry['policy']['file'])
        require(fmt.digest(policy) == fmt.SHA[key], 'wrong model '+key)
        changed = dict(files)
        fmt.adapt(key, changed, entry, policy)
        require(check(key, changed, 'target'), 'unexpected deployment '+key)
        return changed

    configs = [root/name[1:] for name in fmt.CONFIGS]
    inputs = [read(c) for c in configs]
    configs_out = [updated_config(raw, fmt, restore) for raw in inputs]
    roller = base/'roller'
    live = {k: load(k, roller/k) for k in ROLLERS}
    present = {k: check(k, live[k], 'target') for k in ROLLERS}
    target = base/fmt.NEW
    existing = os.path.lexists(target)
    if existing:
        require(check('sitstand', load('sitstand', target), 'target'), 'sitstand target modified')
    if not phase:
        states = [*present.values(), *(current for _, current in configs_out)]
        if all(states) and existing:
            return 'preloaded'
        require(not any(states) and not existing, 'mixed policy set')
        require(not os.path.lexists(saved) or not os.listdir(saved), 'unexpected backup')
    original = load('sitstand', base/fmt.OLD)
    require(check('sitstand', original, 'original'), 'original sitstand missing')
    if not restore:
        sit = build('sitstand', original)
    pending = {}
    for k in ROLLERS:
        other = saved/k
        if os.path.lexists(other):
            backup = load(k, other)
            require(check(k, backup, 'original' if present[k] else 'target'), 'backup mismatch '+k)
        else:
            require(not present[k], 'missing backup '+k)
            if not restore:
                pending[k] = build(k, live[k])

    check_idle()
    if not os.path.lexists(saved):
        saved.mkdir(mode=0o700)
        sync(base)
    replace(marker, b'restoring' if restore else b'applying')
    if not restore and not existing:
        stage(target, sit)
    for k, files in pending.items():
        stage(saved/k, files)
    # All deployment contracts and model bytes must be ready before switching.
    for k in ROLLERS:
        require(load(k, roller/k) == live[k], 'model changed during update')
        if present[k] == restore:
            require(check(k, load(k, saved/k), 'original' if restore else 'target'), 'bad staged model')
    if not restore:
        require(check('sitstand', load('sitstand', target), 'target'), 'bad sitstand')
    require([read(c) for c in configs] == inputs, 'config changed during update')
    check_idle()
    done = []
    try:
        for key in ROLLERS:
            if present[key] == restore:
                exchange(roller/key, saved/key)
                done.append(key)
        for path, raw, (data, _) in zip(configs, inputs, configs_out):
            if raw != data:
                replace(path, data, trusted(path))
        require([read(c) for c in configs] == [row[0] for row in configs_out], 'config readback mismatch')
        for key in ROLLERS:
            require(check(key, load(key, roller/key), 'original' if restore else 'target'), 'model readback mismatch')
        result = 'restored' if restore else 'applied'
        replace(marker, result.encode())
        return result
    except Exception:
        # Best effort immediate recovery. A durable intent also covers abrupt power loss.
        for path, raw, (data, _) in zip(configs, inputs, configs_out):
            if raw != data and read(path) == data:
                replace(path, raw, trusted(path))
        for key in reversed(done):
            exchange(roller/key, saved/key)
        raise
