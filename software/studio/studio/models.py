"""Studio 用户模型库；运行配置的成功以主程序实际加载回读为准。"""
import asyncio
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import tomllib
import uuid
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from . import emotions as official_emotions
from .model_package import (ACTION_NAME, ACTION_SUGGEST_LIMIT, MAX_FILE_BYTES, PackageError, action_suggestion,
                            extract_action_package, extract_package, validate_policy)
from .rpc import call_once

SCHEMA = 'microduck-studio-model-library/v1'
META = '.studio-model.json'
BASE = '/opt/robot/feetech-ft5-r5'
PREFLIGHT = BASE + '/robotd'
SLOTS = ('walk', 'sitstand', 'ground_pick', 'kick_left', 'kick_right', 'roulade', 'stand')
LABELS = dict(zip(SLOTS, ('走路 / 保持', '坐下 / 站起', '低头捡东西', '左脚踢', '右脚踢', '前滚翻', '站立（独立）')))
SKILLS = {'sitstand': 'sit_toggle', 'ground_pick': 'ground_pick', 'kick_left': 'kick_left',
          'kick_right': 'kick_right', 'roulade': 'roulade'}
DEFAULT_KEYS = {'a': 'ground_pick', 'x': 'roulade', 'lb': 'kick_left', 'rb': 'kick_right', 'dpad_down': 'sit_toggle'}
BUTTONS = {'a': 'A', 'x': 'X', 'lb': 'LB', 'rb': 'RB', 'dpad_down': '十字下'}
JOINTS = ('left_hip_yaw,left_hip_roll,left_hip_pitch,left_knee,left_ankle,neck_pitch,'
          'head_pitch,head_yaw,head_roll,right_hip_yaw,right_hip_roll,right_hip_pitch,right_knee,right_ankle').split(',')
# 「更多动作」：主程序最多 30 个动作，超出的会被悄悄丢掉；留两个余量给出厂和手动加的。
MAX_ACTIONS = 28
# 不能拿来当自定义动作名的：出厂动作、主程序自己驱动的、按键默认值和运行槽名。
RESERVED = frozenset(SLOTS) | frozenset(SKILLS.values()) | frozenset(DEFAULT_KEYS.values()) | {
    'stand_test', 'roller_stand', 'swizzle', 'crouch_roller', 'spin'}
# 随 Studio 一起发的动作包（software/studio/studio/bundled-actions/；必须在 studio/ 里，升级包只收这几个目录）。升级后 Studio 启动时（或第一次打开「动作」页时）放进「我的动作」，
# 跟自己导入的一样先进库；之后鸭子卸力停在运动模式时，后台替用户「装上」一次（见下面 AUTO_*）。放过的记在动作目录的 .bundled.json 里：
# 只放一次，用户删了不会再冒出来；已经自己导入过同一个模型的也不重复放。
BUNDLED_DIR = Path(__file__).resolve().parent / 'bundled-actions'
BUNDLED_ACTIONS = (('crouch', '深蹲'), ('idle_chest', '抖一抖'))
BUNDLED_MARK = '.bundled.json'
# Studio 自己放进库的出厂动作，后台再替用户「装上」一次（跟页面上点「装上」走同一个 handle）。
# .bundled.json 的 auto 里一个动作一条 {id, state}：pending = 还没装；done = 装成了 / 本来就装着 / 用户自己装、卸、删过，
# 之后永远不再自动装。
# 旧文件没有 auto（2026.11.27 / 11.28 写的：那时只放进库、要手动「装上」）：里面放过的出厂动作，只要库里还有
# 同一个模型（按 policy.onnx 的 sha256 认，正好一条）就补记成 pending，跟新记录一样自动装一次；已经登记在主程序
# 里的在装之前就记成 done，库里已经没有的（用户删了）不放回来、不装。补记只做一次：写回时带上 auto。
AUTO_FIRST_S = 20.0
AUTO_MAX_S = 60.0          # 封顶一分钟：新卡走完上手清单、切到运动模式卸力后，一分钟内就该装上
AUTO_BY = 'Studio 自动装上（随软件带的动作）'
AUTO_ARGS = ('name', 'duration', 'command', 'unwind', 'unwind_s', 'chain', 'action_scale', 'gain_ratio')
READBACK_TIMEOUT = 25.0
READBACK_POLL = 0.2


class ModelError(ValueError):
    def __init__(self, message, *, code=None, status=400):
        super().__init__(message)
        self.code, self.status = code, status


def _json(path, limit=8 << 20):
    if path.is_symlink() or path.stat().st_size > limit:
        raise ValueError('文件为链接或超过大小上限')
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('需要 JSON 对象')
    return value


def _sync_dir(directory):
    if os.name != 'nt':
        fd = os.open(directory, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _policy_sha(path, *, sync=False):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_FILE_BYTES:
        raise ModelError('动作模型文件不安全，请重新导入')
    with path.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ModelError('动作文件发生变化，请刷新后重试')
        if sync and os.name != 'nt':
            os.fsync(stream.fileno())
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _atomic_json(path, value):
    """同目录临时文件、落盘、原子替换，避免掉电留下半份库记录。"""
    fd, name = tempfile.mkstemp(prefix='.write-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
        _sync_dir(path.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _signature(contract):
    """HOME/P 是进程启动时安装的全局量，热换不能改变它们。"""
    try:
        if (type(contract.get('input_dim')) is not int or contract['input_dim'] != 61 or
                type(contract.get('output_dim')) is not int or contract['output_dim'] != 14 or
                contract.get('obs_normalizer') != 'baked_in_onnx'):
            raise ValueError('观测接口必须是已归一化的 61 维输入 / 14 维动作')
        model = contract['model']
        names = contract['onnx_metadata']['joint_names'].split(',')
        if names != JOINTS:
            raise ValueError('关节顺序不同')
        rows = model['joints']
        if not isinstance(rows, list):
            raise ValueError('HOME 关节数量不完整')
        homes = {}
        for name in JOINTS:
            matches = [r for r in rows if isinstance(r, dict) and r.get('name') == name]
            if len(matches) != 1:
                raise ValueError('HOME 关节名称缺失或重复：' + name)
            homes[name] = matches[0]['home_rad']
        if any(isinstance(homes[n], bool) or not isinstance(homes[n], (float, int))
               or not math.isfinite(homes[n]) for n in JOINTS):
            raise ValueError('HOME 含无效角度')
        actuators = model['actuators']
        if not isinstance(actuators, list) or len(actuators) != 1:
            raise ValueError('舵机 P 参数不完整')
        kp = actuators[0]['kp_fw']
        if isinstance(kp, bool) or not isinstance(kp, (int, float)) or not math.isfinite(kp) or int(kp) != kp:
            raise ValueError('舵机 P 参数无效')
        return {'joints': names, 'home': [float(homes[n]) for n in JOINTS], 'kp_fw': int(kp)}
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError) as exc:
        raise ModelError(f'无法确认模型控制合同（HOME / 舵机 P / 关节顺序）：{exc}') from exc


@dataclass(frozen=True)
class _Bundle:
    package: Path
    title: str
    pinned_sha: str | None = None

    def read(self):
        if self.package.parent.is_symlink() or self.package.is_symlink():
            raise ValueError('动作包不能是链接')
        with zipfile.ZipFile(self.package) as archive:
            if archive.getinfo('policy.onnx').file_size > MAX_FILE_BYTES:
                raise ValueError('模型文件过大')
            with archive.open('policy.onnx') as policy:
                digest = hashlib.file_digest(policy, 'sha256').hexdigest()
            if self.pinned_sha and self.pinned_sha != digest:
                raise ValueError('随包动作记录不一致，已停止自动安装')
            suggest = {}
            if 'skill.toml' in archive.namelist():
                if archive.getinfo('skill.toml').file_size > ACTION_SUGGEST_LIMIT:
                    raise ValueError('动作参数文件过大')
                policy = tomllib.loads(archive.read('skill.toml').decode('utf8')).get('policy')
                rows = policy.get('skill') if isinstance(policy, dict) else None
                if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                    suggest = action_suggestion(rows[0])
            return digest, suggest


_PACKAGE_ERRORS = (OSError, ValueError, RuntimeError, KeyError, EOFError, zipfile.BadZipFile, zlib.error)


class _BundleRecord(NamedTuple):
    marker: Path
    key: str
    bundle: _Bundle
    row: dict


class _Repair(NamedTuple):
    path: Path
    package: Path
    damaged_sha: str | None
    first_install: bool


# Public v12 ONNX digests. Read the running driver's snapshot, including the
# nested skill map. A configured path or firmware version alone proves nothing.
V12 = {
    'sitstand': 'a6f102d9fd655782ba85bfffe18175c34621da719cffcdd673be7982a06fc254',
    'swizzle': '7b581097a9bc4782a695fd7654edb0c565649ad593ae439563ddf4b2b2e8a8c7',
    'crouch': 'a1a084be240469c76ac9d3fa44d4792f16d4b1da60398b3ecd3cfc5e2244d990',
    'standup': 'ce894d30b3343036d499bfac1102bdaa58d59a21c1b58401ecb70fb6a2f63e0a',
}


def _motion_models(snap):
    policies = snap.get('policies') or {}
    loaded = (snap.get('bus') or {}).get('loaded_models') or {}
    if snap.get('error') or policies.get('change_error'):
        return {}

    def digest(table, key):
        row = table.get(key) if isinstance(table, dict) else None
        return row.get('sha256') if isinstance(row, dict) else None

    mode = policies.get('mode')
    roller = mode == 'roller'
    pick = digest(loaded, 'ground_pick')
    action = None
    if roller and pick == V12['crouch']:
        action = 'crouch'
    elif roller and pick == '621fe9f3ae3463089033c76354f8290e23457898af7e3e78de008af4a7180569':
        action = 'spin'
    elif roller and pick == '82be20b115d925ab5adfd20c12188364dd841a2c533eba3bfd64fb9212fe4aa4':
        action = 'legacy_crouch'
    return {'mode': mode, 'sitstand': digest(loaded, 'sitstand') == V12['sitstand'],
            'swizzle': roller and digest(loaded, 'walk') == V12['swizzle'],
            'roller_action': action,
            'standup': roller and digest(loaded.get('skills'), 'roller_stand') == V12['standup']}


class Models:
    def __init__(self, rd, log, state_dir, tune=None, root='/', validator=None, rpc=None, skill_table=None, bundled=None):
        self.rd, self.log, self.tune = rd, log, tune
        # 出厂动作包目录；None = 不放（测试和电脑端默认）
        self.bundled = Path(bundled) if bundled is not None else None
        self._bundled_checked = False
        # 后台自动装出厂动作用：软件更新中（app 换成 updates.installing）、小助手在不在（None = helper.available）
        self.auto_busy = lambda: False
        self.auto_helper = None
        payload = Path(__file__).resolve().parents[1] / 'deploy/policies-v12/metadata.json'
        self.v12_status = 'pending' if self.bundled == BUNDLED_DIR and Path(root) == Path('/') and payload.is_file() else None
        self._auto_said = None
        # 改动作表格式要 root（配置归 root），走小助手；测试里换成假的
        self.skill_table = skill_table
        # more_motions.py 装上的钩子（台架模式和测试里是 None）：装上动作前改参数 / 拒、给动作列表加说明、
        # 倒立 / 跳跃的原件和原有登记文件。首次看动作页或启动后台时入库。
        self.action_policy = None
        self.action_annotate = None
        self.extra_bundles = None
        self.root = Path(root)
        self.directory = Path(state_dir) / 'models'
        self.catalog = self.directory / 'library.json'
        self.validator, self.rpc = validator, rpc
        self._lock = asyncio.Lock()
        self._disk_lock = threading.RLock()

    def _local(self, path):
        if not isinstance(path, str) or not path.startswith('/'):
            raise ModelError('主程序模型路径必须是绝对路径')
        return self.root / path.lstrip('/')

    def _remote(self, path):
        path = Path(path).resolve()
        if str(self.root) == '/':
            return str(path)
        try:
            return '/' + path.relative_to(self.root.resolve()).as_posix()
        except ValueError:
            # 用于电脑端独立 state 目录；生产 state 在 /var/lib 下。
            return path.as_posix()

    def _managed(self, path):
        try:
            self._local(path).resolve().relative_to(self.directory.resolve())
            return True
        except (ValueError, ModelError, OSError):
            return False

    def _init_dir(self):
        if self.directory.is_symlink():
            raise ModelError('模型库目录不能是符号链接')
        self.directory.mkdir(parents=True, exist_ok=True)

    @property
    def actions_dir(self):
        # 「更多动作」单放一个子目录：旧版 Studio 只扫模型库第一层，回退到旧版时不会把动作记录当成库损坏。
        return self.directory / 'actions'

    def _init_actions_dir(self):
        self._init_dir()
        if self.actions_dir.is_symlink():
            raise ModelError('动作目录不能是符号链接')
        self.actions_dir.mkdir(exist_ok=True)

    @staticmethod
    def _name(value):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80 or any(ord(c) < 32 for c in value):
            raise ModelError('模型名称需为 1–80 个可见字符')
        return value.strip()

    async def _call(self, method, params=None, timeout=2.0):
        if self.rpc is not None:
            return await self.rpc(method, params or {}, timeout=timeout)
        return await call_once(self.rd.addr, method, params, timeout=timeout, name='models', log=self.log)

    async def _snapshot(self):
        names = ('robot.policies', 'robot.busStatus', 'pad.bindings', 'robot.skills')
        values = await asyncio.gather(*(self._call(n) for n in names), return_exceptions=True)
        snap, errors = {}, []
        for name, val in zip(('policies', 'bus', 'bindings', 'skills'), values):
            if self._report_valid(name, val):
                snap[name] = val
            else:
                snap[name] = None
                errors.append(name)
        snap['error'] = '主程序连接或回读失败，暂时无法确认运行配置' if errors else None
        return snap

    @staticmethod
    def _report_valid(name, value):
        """空对象/半份报告不是权威回读，特别不能据此判定模型无人引用。"""
        if not isinstance(value, dict):
            return False
        def path_ok(path):
            return path is None or isinstance(path, str) and path.startswith('/')
        def rows_ok(key, check):
            rows = value.get(key)
            return isinstance(rows, list) and all(isinstance(row, dict) and check(row) for row in rows)
        if name == 'policies':
            if not isinstance(value.get('enabled'), bool) or not isinstance(value.get('skills'), list) or not all(isinstance(s, str) for s in value['skills']):
                return False
            if not rows_ok('slots', lambda r: isinstance(r.get('slot'), str) and r['slot'] in SLOTS and
                           path_ok(r.get('path')) and isinstance(r.get('overridden'), bool)):
                return False
            return sorted(r['slot'] for r in value['slots']) == sorted(SLOTS)
        if name == 'bus':
            lm = value.get('loaded_models')
            return isinstance(value.get('mode'), str) and isinstance(lm, dict) and all(
                isinstance(k, str) and (v is None or isinstance(v, dict) and path_ok(v.get('path'))) for k, v in lm.items())
        if name == 'bindings':
            return rows_ok('bindings', lambda r: isinstance(r.get('button'), str) and r['button'] in BUTTONS and
                           isinstance(r.get('skill'), str) and isinstance(r.get('overridden'), bool)) and sorted(
                               r['button'] for r in value['bindings']) == sorted(BUTTONS)
        if name == 'skills':
            return rows_ok('skills', lambda r: isinstance(r.get('name'), str) and path_ok(r.get('path'))) and isinstance(
                value.get('built_in'), list) and all(isinstance(n, str) for n in value['built_in'])
        return False

    @staticmethod
    def _idle_reason(snap):
        bus, pol = snap.get('bus'), snap.get('policies')
        if not isinstance(bus, dict) or not isinstance(pol, dict):
            return '主程序连接或回读失败，无法确认卸力状态'
        native = bus.get('native')
        if not isinstance(native, dict) or native.get('torque_enabled') is not False or native.get('torque_state_confirmed') is not False:
            return '请先卸力，等待主程序确认已卸力后再修改模型或按键'
        if bus.get('policy_enabled') is not False:
            return '请先停止策略并卸力后再修改模型或按键'
        if bus.get('mode') != 'motion' or pol.get('enabled') is not True:
            return '当前模式未开启模型运行器，请切回运动模式并保持卸力'
        if snap.get('error'):
            return snap['error']
        return None

    async def _require_idle(self):
        snap = await self._snapshot()
        reason = self._idle_reason(snap)
        if reason:
            raise ModelError(reason, status=409, code='not_idle')
        return snap

    @staticmethod
    def _rows(value, key):
        rows = value.get(key) if isinstance(value, dict) else None
        return rows if isinstance(rows, list) else []

    def _load_catalog(self):
        if not self.catalog.exists():
            return {'schema': SCHEMA, 'defaults': {}}, None
        try:
            data = _json(self.catalog, 1 << 20)
            if data.get('schema') != SCHEMA or not isinstance(data.get('defaults'), dict):
                raise ValueError('库格式不匹配')
            for slot, d in data['defaults'].items():
                if slot not in SLOTS or not isinstance(d, dict) or d.get('id') != 'builtin-' + slot:
                    raise ValueError('默认模型记录无效')
                path = d.get('path')
                disabled = d.get('disabled') is True and slot != 'walk' and path is None
                if not disabled and (not isinstance(path, str) or not path.startswith('/') or self._managed(path)):
                    raise ValueError('默认恢复路径无效或指向导入库')
                self._name(d.get('name'))
                if d.get('sha256') is not None and (not isinstance(d['sha256'], str) or not re.fullmatch(r'[a-f0-9]{64}', d['sha256'])):
                    raise ValueError('默认模型摘要无效')
                sig = d.get('signature')
                if sig is not None:
                    if not isinstance(sig, dict) or sig.get('joints') != JOINTS or not isinstance(sig.get('home'), list) or len(sig['home']) != len(JOINTS):
                        raise ValueError('默认 HOME 合同记录无效')
                    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in sig['home']):
                        raise ValueError('默认 HOME 含无效角度')
                    if type(sig.get('kp_fw')) is not int or not 1 <= sig['kp_fw'] <= 32:
                        raise ValueError('默认舵机 P 记录无效')
            return data, None
        except (OSError, ValueError, RecursionError, OverflowError) as exc:
            return {'schema': SCHEMA, 'defaults': {}}, f'模型库默认记录损坏，已停止配置修改：{exc}'

    def _read_library(self, snap=None):
        with self._disk_lock:
            self._init_dir()
            catalog, error = self._load_catalog()
            if not self.catalog.exists() and snap and not snap.get('error'):
                defaults = self._capture_defaults(snap)
                if defaults:
                    catalog['defaults'] = defaults
                    _atomic_json(self.catalog, catalog)
            entries = []
            folders = [(child, False) for child in sorted(self.directory.iterdir())]
            if self.actions_dir.is_symlink():
                error = error or '动作目录不能是符号链接'
            elif self.actions_dir.is_dir():
                folders += [(child, True) for child in sorted(self.actions_dir.iterdir())]
            for child, action in folders:
                if not re.fullmatch(r'[a-f0-9]{32}', child.name) or child.is_symlink() or not child.is_dir():
                    continue
                try:
                    entry = _json(child / META, 64 << 10)
                    if action:
                        # 动作没有运行槽；建议值只给页面预填，读坏了就当没有。
                        if entry.get('kind') != 'action' or entry.get('slot') is not None:
                            raise ValueError('动作记录无效')
                        entry['slot'] = None
                        if not isinstance(entry.get('suggest'), dict):
                            entry['suggest'] = {}
                    elif entry.get('kind') is not None or entry.get('slot') not in SLOTS:
                        raise ValueError('模型身份记录无效')
                    if entry.get('id') != child.name or not isinstance(entry.get('sha256'), str) or not re.fullmatch(r'[a-f0-9]{64}', entry['sha256']):
                        raise ValueError('模型身份记录无效')
                    entry['name'] = self._name(entry.get('name'))
                    entry['path'] = self._remote(child / 'policy.onnx')
                    entry['source'] = 'imported'
                    entry['installed'] = self._local(entry['path']).is_file() and not self._local(entry['path']).is_symlink()
                    entries.append(entry)
                except (ValueError, OSError, RecursionError) as exc:
                    error = error or f'模型 {child.name[:8]} 的记录无法读取：{exc}'
            builtins = [dict(d, source='builtin', slot=s,
                             installed=self._local(d['path']).is_file() and not self._local(d['path']).is_symlink())
                        for s, d in catalog['defaults'].items() if not d.get('disabled')]
            return catalog, builtins + entries, error

    def _capture_defaults(self, snap):
        """优先随镜像的档案；只在首次建立库时记原始显式路径。"""
        candidates, names = {}, {}
        try:
            profile = _json(self._local(BASE + '/management-profile.json'))
            for row in self._rows(profile, 'builtin_models'):
                if not isinstance(row, dict) or row.get('slot') not in SLOTS:
                    continue
                ident = row.get('id')
                if isinstance(ident, str) and re.fullmatch(r'[A-Za-z0-9_-]+', ident):
                    candidates[row['slot']] = BASE + '/models/' + ident + '/policy.onnx'
                    names[row['slot']] = row.get('name')
        except (OSError, ValueError):
            pass
        for row in self._rows(snap.get('policies'), 'slots'):
            if isinstance(row, dict) and row.get('slot') in SLOTS:
                candidates.setdefault(row['slot'], row.get('path'))
        defaults = {}
        tune_names = (getattr(self.tune, 'disk', {}) or {}).get('builtin_names', {})
        for slot, path in candidates.items():
            if not isinstance(path, str) or not path.startswith('/') or self._managed(path):
                continue
            local = self._local(path)
            if not local.is_file() or local.is_symlink():
                continue
            sig, task, sha = None, None, None
            try:
                con = _json(local.with_name('deployment-contract.json'))
                sig, task = _signature(con), con.get('task')
            except (OSError, ValueError):
                pass
            try:
                sha = hashlib.sha256(local.read_bytes()).hexdigest()
            except OSError:
                pass
            defaults[slot] = {'id': 'builtin-' + slot, 'path': path,
                              'name': names.get(slot) or tune_names.get(local.parent.name) or LABELS[slot],
                              'task': task, 'sha256': sha, 'signature': sig}
        for row in self._rows(snap.get('policies'), 'slots'):
            slot = row.get('slot')
            if slot in SLOTS and slot != 'walk' and slot not in defaults and row.get('path') is None:
                defaults[slot] = {'id': 'builtin-' + slot, 'path': None, 'name': LABELS[slot] + '（默认未安装）',
                                  'task': None, 'sha256': None, 'signature': None, 'disabled': True}
        return defaults

    def _validator_available(self):
        return self.validator is not None or self._local(PREFLIGHT).is_file()

    def _runtime_env(self):
        env = dict(os.environ)
        if str(self.root) != '/' or os.name == 'nt':
            return env
        try:
            result = subprocess.run(['systemctl', 'show', 'robotd.service', '--property=Environment', '--value'],
                                    capture_output=True, text=True, timeout=3, shell=False)
            if result.returncode == 0:
                for item in shlex.split(result.stdout):
                    key, sep, value = item.partition('=')
                    if sep and key in ('ORT_DYLIB_PATH', 'LD_LIBRARY_PATH'):
                        env[key] = value
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        return env

    def _preflight(self, path):
        if self.validator is not None:
            result = self.validator(path)
        else:
            if not self._validator_available():
                raise ModelError('本机没有可信模型运行器，无法执行 ONNX 预检', status=503)
            result = validate_policy(path, str(self._local(PREFLIGHT)), env=self._runtime_env())
        if not isinstance(result, dict) or result.get('valid') is not True:
            raise ModelError('模型运行器预检未通过：' + str((result or {}).get('error', '未确认有效') if isinstance(result, dict) else '返回无效结果'))

    def _install(self, path, name):
        ident = uuid.uuid4().hex
        stage, final = self.directory / ('.stage-' + ident), self.directory / ident
        try:
            self._init_dir()
            data = extract_package(Path(path), stage)
            self._preflight(stage / data['onnx'])
            slot = data.get('slot')
            if slot not in SLOTS:
                raise ModelError('无法识别这个模型的动作用途，暂不能安装')
            record = {'id': ident, 'name': self._name(name or data.get('name') or LABELS[slot]),
                      'task': data['task'], 'slot': slot, 'sha256': data['sha256'], 'files': data['files']}
            _atomic_json(stage / META, record)
            os.replace(stage, final)
        except (PackageError, OSError, KeyError, TypeError) as exc:
            raise ModelError(f'模型导入失败：{exc}') from exc
        finally:
            if stage.exists():
                shutil.rmtree(stage)

    def _install_action(self, path, name):
        """动作只进库不登记。模型单独占一个目录，旁边只有它自己和 extras/（原因见 model_package）。"""
        ident = uuid.uuid4().hex
        stage, final = self.actions_dir / ('.stage-' + ident), self.actions_dir / ident
        try:
            self._init_actions_dir()
            data = extract_action_package(Path(path), stage)
            self._preflight(stage / data['onnx'])
            # Persist and re-read the model before publishing its digest and the seed marker.
            if _policy_sha(stage / data['onnx'], sync=True) != data['sha256']:
                raise ModelError('动作模型写入校验失败，请检查存储后重新导入')
            suggest = data.get('suggest') or {}
            record = {'id': ident, 'kind': 'action',
                      'name': self._name(name or suggest.get('title') or suggest.get('name') or '新动作'),
                      'task': None, 'sha256': data['sha256'], 'files': data['files'], 'suggest': suggest}
            _atomic_json(stage / META, record)
            os.replace(stage, final)
            _sync_dir(self.actions_dir)
        except (PackageError, OSError, KeyError, TypeError) as exc:
            raise ModelError(f'动作导入失败：{exc}') from exc
        finally:
            if stage.exists():
                shutil.rmtree(stage)
        return ident

    @staticmethod
    def _auto_rows(value):
        """.bundled.json 里的 auto：{出厂动作: {id, state, ...}}；不认识的条目丢掉（宁可少装）。"""
        if not isinstance(value, dict):
            return {}
        return {k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, dict)
                and isinstance(v.get('id'), str) and re.fullmatch(r'[a-f0-9]{32}', v['id'])
                and v.get('state') in ('pending', 'done')}

    def _bundle_groups(self):
        # Keep each original marker for upgrades and downgrades. Extra motions require their policy hook.
        if self.bundled is not None:
            yield self.actions_dir / BUNDLED_MARK, {
                k: _Bundle(self.bundled / (k + '.zip'), title) for k, title in BUNDLED_ACTIONS}
        if self.extra_bundles and self.action_policy is not None:
            marker, directory, motions = self.extra_bundles
            yield self.actions_dir / marker, {
                m.key: _Bundle(directory / (m.key + '.zip'), m.title, m.sha256) for m in motions}

    def _seed_bundled(self):
        for marker, bundles in self._bundle_groups():
            self._seed_group(marker, bundles)

    def _seed_group(self, marker, bundles):
        with self._disk_lock:
            try:
                self._init_actions_dir()
                done, auto, legacy = set(), {}, False
                if os.path.lexists(marker):
                    record = _json(marker, 64 << 10)
                    rows = record.get('seeded')
                    if not isinstance(rows, list) or not all(isinstance(r, str) for r in rows):
                        raise ValueError('记录格式不对')
                    done = set(rows)
                    auto = self._auto_rows(record.get('auto'))
                    legacy = 'auto' not in record          # 旧格式：见上面 AUTO_* 的说明
            except (OSError, ValueError, ModelError) as exc:
                # 记录读不出来就不放：宁可少放，也别把用户删掉的又放回来
                self._note(f'出厂动作的记录读不出来，这次不放：{exc}')
                return
            have, owners = set(), {}
            for child in self.actions_dir.iterdir():
                try:
                    if re.fullmatch(r'[a-f0-9]{32}', child.name) and child.is_dir() and not child.is_symlink():
                        meta = _json(child / META, 64 << 10)
                        have.add(meta.get('sha256'))
                        if meta.get('kind') == 'action':
                            owners.setdefault(meta.get('sha256'), []).append(child.name)
                except (OSError, ValueError, RecursionError):
                    continue
            if legacy:
                self._adopt_legacy(marker, bundles, done, auto, owners)
            for key, bundle in bundles.items():
                package, title = bundle.package, bundle.title
                if key in done or not package.is_file():
                    continue
                try:
                    digest, _ = bundle.read()
                    if digest not in have:
                        ident = self._install_action(package, title)
                        have.add(digest)
                        # 只有这里亲手放进库的才自动装；用户自己导入过同一个模型的不碰
                        auto[key] = {'id': ident, 'state': 'pending'}
                        self._note(f'出厂动作「{title}」已放进动作库（还没装到鸭子上）')
                    done.add(key)
                    _atomic_json(marker, {'seeded': sorted(done), 'auto': auto})
                except _PACKAGE_ERRORS as exc:
                    self._note(f'出厂动作「{title}」没放进动作库：{exc}')

    def _adopt_legacy(self, marker, bundles, done, auto, owners):
        """旧记录里放过的出厂动作补记成 pending（库里还有、正好一条同模型的）；写回带 auto，只补这一次。"""
        for key, bundle in bundles.items():
            title = bundle.title
            if key not in done or key in auto or not bundle.package.is_file():
                continue
            try:
                digest, _ = bundle.read()
            except _PACKAGE_ERRORS as exc:
                self._note(f'出厂动作「{title}」读不出来，旧记录这次不补：{exc}')
                return
            ids = owners.get(digest, [])
            if len(ids) == 1:
                auto[key] = {'id': ids[0], 'state': 'pending', 'from': 'old-record'}
                self._note(f'出厂动作「{title}」还在动作库里：没登记的话，鸭子卸力停在运动模式时自动装上一次')
            elif ids:
                # 库里有好几条同一个模型：分不清哪条是 Studio 放的，不自动装
                self._note(f'动作库里有 {len(ids)} 条「{title}」的同一个模型，不自动装，需要的话在动作页手动「装上」')
        try:
            _atomic_json(marker, {'seeded': sorted(done), 'auto': auto})
        except OSError as exc:
            # 没写进去：下次启动再补一次，结果一样
            self._note(f'出厂动作的自动装上记录没写进去：{exc}')

    def _note(self, text):
        if self.log:
            self.log.write(text, cat='models')

    # ── 出厂动作进库以后，后台自动「装上」一次 ──────────────────────────────────
    #
    # 装的时候调的就是页面「装上」那个 handle(op=action_install)：同一把锁、同一个卸力 / 运动模式判断（_idle_reason）、
    # 同样的预检、_ensure_skill_table、读回确认和失败撤回；参数照包里 skill.toml 的建议值，跟页面预填一样。
    # 卸力 + 策略停 + 运动模式 = 鸭子不在站、走、做动作（这几样都要上力和策略），所以不另加判断。

    def _recorded_bundles(self):
        """Only trust a unique id, in the matching package group, recorded as seeded."""
        found, seen = {}, set()
        for marker, bundles in self._bundle_groups():
            try:
                record = _json(marker, 64 << 10)
            except (OSError, ValueError, RecursionError):
                continue
            seeded = record.get('seeded')
            for key, row in self._auto_rows(record.get('auto')).items():
                ident = row['id']
                if ident in seen:
                    found.pop(ident, None)
                elif key in bundles and isinstance(seeded, list) and seeded.count(key) == 1:
                    found[ident] = _BundleRecord(marker, key, bundles[key], row)
                seen.add(ident)
        return found

    def _auto_pending(self):
        with self._disk_lock:
            return {key: ident for ident, (_, key, _, row) in self._recorded_bundles().items()
                    if row['state'] == 'pending'}

    def _auto_args(self, item):
        # Use the shipped parameters even if the local form defaults have been edited.
        with self._disk_lock:
            source = self._recorded_bundles().get(item['id'])
            if source and source.row['state'] == 'pending':
                _, key, bundle, _ = source
                try:
                    digest, suggest = bundle.read()
                    if digest == item['sha256'] and suggest.get('name') == key:
                        return {k: suggest[k] for k in AUTO_ARGS if k in suggest}
                except _PACKAGE_ERRORS:
                    pass
            raise ModelError('随包动作记录不一致，已停止自动安装', status=409)

    def _auto_settle(self, ident, why, by=None):
        """这个库条目要是还等着自动装，记成不再装（装成了、本来就装着、用户自己装 / 卸 / 删过）。不抛异常。"""
        if not isinstance(ident, str):
            return
        with self._disk_lock:
            source = self._recorded_bundles().get(ident)
            if not source or source.row['state'] != 'pending':
                return
            marker, key, _, row = source
            try:
                record = _json(marker, 64 << 10)
                auto = self._auto_rows(record.get('auto'))
                if auto.get(key) != row:
                    return
                auto[key] = {'id': ident, 'state': 'done', 'why': why, 'by': by, 'at': int(time.time())}
                record['auto'] = auto
                _atomic_json(marker, record)
            except (OSError, ValueError, RecursionError) as exc:
                self._note(f'出厂动作的自动装上记录没写进去：{exc}')

    def _auto_wait(self, reason, level='info'):
        """没装成就等下一轮；同一个原因只记一次，不刷屏。"""
        if reason == self._auto_said:
            return
        self._auto_said = reason
        if self.log:
            self.log.write('随软件带的动作还没自动装上，过一会儿再试：' + reason, cat='models', level=level, dedup=False)

    def _helper_available(self):
        available = self.auto_helper
        if available is None:
            from . import helper
            available = helper.available
        return available()

    async def auto_install_once(self):
        """走一轮；回 True = 还有没装上的，过一会儿再来。"""
        if self.bundled is None and not self.extra_bundles:
            return False
        # Never settle an in-flight manual install before its load confirmation or rollback.
        if self._lock.locked():
            return True
        async with self._lock:
            pending = await self._pending_when_idle()
        if pending is None:
            return True
        errors = []
        for key, ident in pending.items():
            try:
                await self.handle(dict(op='action_install', id=ident), by=AUTO_BY)
            except ModelError as exc:
                errors.append(f'「{key}」没装上：{exc}')
                continue
            self._note(f'随软件带的动作「{key}」已自动装上')
        if errors:
            self._auto_wait('。'.join(errors), level='warn')
        return bool(await asyncio.to_thread(self._auto_pending))

    async def _pending_when_idle(self):
        """Return ready actions, {} for none, or None to retry later."""
        await self._seed_once()
        pending = await asyncio.to_thread(self._auto_pending)
        if not pending:
            return {}
        if self.auto_busy():
            self._auto_wait('软件正在更新')
            return None
        if not await asyncio.to_thread(self._helper_available):
            self._auto_wait('鸭子上的小助手不可用')
            return None
        snap = await self._snapshot()
        if snap['error']:
            self._auto_wait(snap['error'])
            return None
        try:
            _, entries, error = await self._disk(self._read_library, snap)
        except ModelError as exc:
            error = str(exc)
        if error:
            self._auto_wait(error)
            return None
        items = {e['id']: e for e in entries if e.get('kind') == 'action'}
        for key, ident in list(pending.items()):
            item = items.get(ident)
            if item is None:
                await asyncio.to_thread(self._auto_settle, ident, 'removed')
            elif rows := self._action_rows(snap, item['path']):
                policies = snap.get('policies') or {}
                if policies.get('change_error'):
                    self._auto_wait('等待主程序确认动作已加载')
                    return None
                if all(r.get('name') in (policies.get('skills') or []) for r in rows):
                    await asyncio.to_thread(self._auto_settle, ident, 'already')
                # A configured but unloaded skill stays pending. Do not issue a duplicate write.
            else:
                continue
            del pending[key]
        if not pending:
            return {}
        reason = self._idle_reason(snap)
        if reason:
            self._auto_wait(reason)
            return None
        return pending

    async def _update_v12(self, *, restore=False):
        """Background migration runs only with the signed payload, never in demo mode."""
        from . import helper
        if self.auto_busy() or not await asyncio.to_thread(self._helper_available):
            return True
        snap = await self._snapshot()
        if self._idle_reason(snap) or snap['policies'].get('mode') != 'walk':
            return True
        if snap['bus'].get('build') != 'replica-0232-feetech-control.69':
            self.v12_status = 'v12_driver'
            return False
        ok, code, _ = await asyncio.to_thread(helper.policy_v12, restore=restore)
        if not ok and code in ('busy', 'refused', 'native_update_active'):
            return True
        if ok and code in ('v12_preloaded', 'v12_applied', 'v12_restored'):
            self.v12_status = code
        else:
            self.v12_status = 'v12_preserved' if code == 'v12_preserved' else 'v12_error'
        self._note('坐站与轮滑模型 · ' + self.v12_status)
        return False

    async def auto_install_loop(self):
        """Studio 启动后在后台跑：先等一会儿（主程序可能还没起来），没装上就隔得越来越久再试，全装好或不用装就退出。"""
        delay = AUTO_FIRST_S
        while True:
            await asyncio.sleep(delay)
            try:
                if self.v12_status == 'pending':
                    async with self._lock:
                        await self._update_v12()
                more = await self.auto_install_once() or self.v12_status == 'pending'
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                more = True
                if self.log:
                    self.log.write('自动装出厂动作的时候出错', cat='models', level='error', exc=True,
                                   raw=f'{type(exc).__name__}: {exc}', hint='不影响站和走；可以在动作页手动「装上」')
            if not more:
                return
            delay = min(AUTO_MAX_S, delay * 2)

    async def import_package(self, path, name='', kind=None):
        if not isinstance(name, str):
            raise ModelError('模型名称必须是文字')
        if kind not in (None, 'action'):
            raise ModelError('不认识的导入类型')
        if name:
            self._name(name)
        async with self._lock:
            snap = await self._snapshot()
            _, _, error = await self._disk(self._read_library, snap)
            if error:
                raise ModelError(error, status=409)
            await asyncio.to_thread(self._install_action if kind == 'action' else self._install, path, name)
        return await self.view()

    @staticmethod
    def _references(snap):
        paths = set()
        for key, field in (('policies', 'slots'), ('skills', 'skills')):
            for row in Models._rows(snap.get(key), field):
                if isinstance(row, dict) and isinstance(row.get('path'), str):
                    paths.add(row['path'])
        lm = (snap.get('bus') or {}).get('loaded_models')
        if isinstance(lm, dict):
            paths.update(v['path'] for v in lm.values() if isinstance(v, dict) and isinstance(v.get('path'), str))
        return paths

    def _needs_skill_table(self):
        """镜像带的主程序配置把动作表写成 `"skill" = [{...}]` 一整行；主程序自己改动作表只认 [[policy.skill]]，
        碰到一整行就拒（「[[policy.skill]] is not a table array」）。读不了配置就不管，让主程序自己报。"""
        path = self._local('/etc/robot/feetech-ft5/robotd.toml')
        try:
            text = path.read_text(encoding='utf-8')
            policy = tomllib.loads(text).get('policy')
        except (OSError, ValueError, UnicodeError):
            return False
        skills = policy.get('skill') if isinstance(policy, dict) else None
        return isinstance(skills, list) and bool(skills) and not re.search(
            r'^\s*\[\[\s*"?policy"?\s*\.\s*"?skill"?\s*\]\]', text, re.M)

    async def _ensure_skill_table(self):
        if not await asyncio.to_thread(self._needs_skill_table):
            return
        fixer = self.skill_table
        if fixer is None:
            from . import helper
            fixer = lambda: helper.skill_table('Studio 动作页')
        ok, result, _ = await asyncio.to_thread(fixer)
        if not ok or await asyncio.to_thread(self._needs_skill_table):
            raise ModelError(f'主程序配置里的动作表要先改成主程序认的格式，没改成（{result}）；鸭子上的动作没动',
                             status=503, code='skill_table')
        if self.log:
            self.log.write('主程序配置的动作表格式已改成 [[policy.skill]]（内容不变）', cat='models')

    def _configured_refs(self):
        """配置先落盘、加载后失败时，运行快照可能还是旧文件；不能遗漏重启引用。"""
        path = self._local('/etc/robot/feetech-ft5/robotd.toml')
        try:
            if path.stat().st_size > 2 << 20:
                raise ValueError('配置超过大小上限')
            with path.open('rb') as f:
                data = tomllib.load(f)
            policy = data.get('policy')
            if not isinstance(policy, dict):
                raise ValueError('缺少 policy 配置')
            rows = policy.get('skill', [])
            if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
                raise ValueError('policy.skill 格式无效')
            paths = [policy.get(s) for s in SLOTS] + [r.get('path') for r in rows]
            if any(p is not None and (not isinstance(p, str) or p != 'none' and not p.startswith('/')) for p in paths):
                raise ValueError('模型配置路径无效')
            return {p for p in paths if p and p != 'none'}, None
        except (OSError, ValueError, RecursionError) as exc:
            return set(), f'无法读取主程序持久化配置，不能确认模型可删除：{exc}'

    def _normalize_refs(self, refs):
        try:
            return {self._remote(self._local(path).resolve()) for path in refs}
        except (OSError, RuntimeError) as exc:
            raise ModelError(f'模型引用路径无法解析，不能确认可删除：{exc}') from exc

    @staticmethod
    def _delete_reason(item, snap, refs, config_error):
        if item['source'] == 'builtin':
            return '内置默认模型不能删除'
        if snap['error'] or config_error:
            return snap['error'] or config_error
        policies = snap.get('policies') or {}
        if policies.get('change_error') or any(r.get('error') for r in Models._rows(policies, 'slots')):
            return '主程序模型加载有错误，无法确认旧配置引用，请先处理加载问题'
        if item['path'] in refs:
            return '模型仍被运行槽、技能或持久化配置引用，请先切换或恢复默认'
        return None

    async def _seed_once(self):
        if not self._bundled_checked:
            await asyncio.to_thread(self._seed_bundled)
            self._bundled_checked = True

    async def view(self):
        await self._seed_once()
        snap = await self._snapshot()
        try:
            catalog, entries, library_error = await asyncio.to_thread(self._read_library, snap)
        except (OSError, ValueError) as exc:
            catalog, entries, library_error = {'defaults': {}}, [], f'模型库无法读取：{exc}'
        reason = library_error or self._idle_reason(snap)
        by_path = {i['path']: i['id'] for i in entries}
        slot_rows = {r.get('slot'): r for r in self._rows(snap.get('policies'), 'slots') if isinstance(r, dict)}
        refs = self._references(snap)
        configured, config_error = await asyncio.to_thread(self._configured_refs)
        refs.update(configured)
        try:
            refs = await asyncio.to_thread(self._normalize_refs, refs)
        except ModelError as exc:
            config_error = str(exc)
        slots = []
        for slot in SLOTS:
            row = slot_rows.get(slot, {})
            default = catalog['defaults'].get(slot, {})
            slots.append({'slot': slot, 'label': LABELS[slot], 'model_id': by_path.get(row.get('path')),
                          'path': row.get('path'), 'error': row.get('error'), 'default_id': default.get('id'),
                          'default_disabled': default.get('disabled') is True,
                          'is_default': bool(default and row and row.get('path') == default.get('path') and not row.get('error'))})
        slots_by_name = {s['slot']: s for s in slots}
        bindings = []
        for row in self._rows(snap.get('bindings'), 'bindings'):
            if not isinstance(row, dict) or row.get('button') not in BUTTONS:
                continue
            b, skill = row['button'], row.get('skill')
            slot = next((s for s, sk in SKILLS.items() if sk == skill), None)
            bindings.append({'button': b, 'label': BUTTONS[b], 'slot': slot, 'skill': skill,
                             'model_id': slots_by_name.get(slot, {}).get('model_id'), 'default_skill': DEFAULT_KEYS[b],
                             'overridden': row.get('overridden'), 'error': row.get('error')})
        actions, manual = self._actions_view(entries, snap, refs, config_error)
        # A missing file normally disables Install. Only offer it if a matching original exists.
        missing = {a['id']: a for a in actions if not a['installed'] and a['can_delete']}
        if missing and not library_error:
            for entry in entries:
                if entry['id'] in missing and await self._disk(self._repair_source, entry, snap):
                    missing[entry['id']]['can_restore'] = True
        names = {a['skill']: a['name'] for a in actions + manual if a.get('skill')}
        for b in bindings:
            if b['slot'] is None and b.get('skill') in names:
                b['action_name'] = names[b['skill']]
        items = []
        active = (snap.get('bus') or {}).get('active_model')
        for entry in entries:
            if entry.get('kind') == 'action':
                continue
            path, slot = entry['path'], entry['slot']
            chosen = [s['slot'] for s in slots if s.get('path') == path]
            delete_reason = self._delete_reason(entry, snap, refs, config_error)
            file_reason = None if entry['installed'] else '模型 policy.onnx 文件缺失或不安全，请重新导入'
            items.append({'id': entry['id'], 'name': entry['name'], 'source': entry['source'], 'task': entry.get('task'),
                          'suggested_slot': slot, 'allowed_slots': [slot], 'slots': chosen,
                          'running': bool(isinstance(active, dict) and active.get('path') == path),
                          'buttons': [b['button'] for b in bindings if b.get('model_id') == entry['id']],
                          'can_delete': delete_reason is None, 'reason': file_reason or delete_reason,
                          'sha12': (entry.get('sha256') or '')[:12] or None, 'path': path, 'installed': entry['installed']})
        available = await asyncio.to_thread(self._validator_available)
        reason = reason or (None if available else '本机没有可信模型运行器，无法预检模型')
        # 动作页列表里写「约 1 秒」用；主程序自己驱动的（捡东西、坐站）没有固定时长。
        durations = {r['name']: r['duration'] for r in self._rows(snap.get('skills'), 'skills')
                     if isinstance(r, dict) and isinstance(r.get('name'), str) and isinstance(r.get('duration'), (int, float))
                     and not isinstance(r.get('duration'), bool)}
        # 官方情绪（主程序自己做）：认没认到看 robot.subscribe 回复里的名单（robotd.py do_names），这里不另外问
        emotions, emotions_note = official_emotions.view(
            getattr(getattr(self.rd, 'do_names', None), 'value', None), (snap.get('policies') or {}).get('skills'))
        return {'items': items, 'slots': slots, 'bindings': bindings, 'actions': actions, 'manual_actions': manual,
                'action_limit': MAX_ACTIONS, 'skill_durations': durations,
                'motion_models': _motion_models(snap), 'v12_status': self.v12_status,
                'loaded_skills': list((snap.get('policies') or {}).get('skills') or []),
                'emotions': emotions, 'emotions_note': emotions_note,
                'buttons': [{'button': b, 'label': l} for b, l in BUTTONS.items()],
                'capabilities': {'import': available and not library_error, 'select': reason is None,
                                 'rename': not library_error, 'delete': not snap['error'] and not config_error and not library_error,
                                 'reason': reason, 'import_reason': library_error or (None if available else '本机没有可信模型运行器，无法预检模型')},
                'error': library_error or snap['error']}

    async def _library(self, snap):
        catalog, entries, error = await self._disk(self._read_library, snap)
        if error:
            raise ModelError(error, status=409, code='library_corrupt')
        return catalog, entries

    @staticmethod
    async def _disk(function, *args):
        try:
            return await asyncio.to_thread(function, *args)
        except ModelError:
            raise
        except (OSError, ValueError) as exc:
            raise ModelError(f'模型文件读取或保存失败：{exc}', status=503) from exc

    @staticmethod
    def _item(entries, ident):
        item = next((i for i in entries if i['id'] == ident), None)
        if item is None:
            raise ModelError('找不到这个模型，请刷新列表')
        return item

    def _rename(self, item, catalog, name):
        with self._disk_lock:
            if item['source'] == 'builtin':
                catalog['defaults'][item['slot']]['name'] = name
                _atomic_json(self.catalog, catalog)
            else:
                path = (self.actions_dir if item.get('kind') == 'action' else self.directory) / item['id'] / META
                record = _json(path, 64 << 10)
                record['name'] = name
                _atomic_json(path, record)

    def _delete(self, item):
        if not re.fullmatch(r'[a-f0-9]{32}', item['id']):
            raise ModelError('模型目录身份无效')
        parent = self.actions_dir if item.get('kind') == 'action' else self.directory
        target = parent / item['id']
        if target.is_symlink() or target.resolve().parent != parent.resolve():
            raise ModelError('模型目录路径不安全')
        shutil.rmtree(target)

    def _check_compatibility(self, item, catalog, snap):
        baseline = (catalog['defaults'].get('walk') or {}).get('signature')
        if not isinstance(baseline, dict):
            raise ModelError('缺少开机行走模型的 HOME / 舵机 P 合同，无法确认安全热切换')
        target = _signature(_json(self._local(item['path']).with_name('deployment-contract.json')))
        current_path = next((r.get('path') for r in self._rows(snap['policies'], 'slots')
                             if isinstance(r, dict) and r.get('slot') == 'walk'), None)
        if not current_path:
            raise ModelError('无法确认当前行走模型的控制合同')
        current = _signature(_json(self._local(current_path).with_name('deployment-contract.json')))
        for candidate in (current, target):
            if candidate.get('joints') != baseline.get('joints'):
                raise ModelError('模型关节顺序与开机控制合同不一致，不能热切换')
            if candidate.get('kp_fw') != baseline.get('kp_fw'):
                raise ModelError('模型舵机 P 与开机控制合同不同；需重新部署并重启主程序')
            a, b = candidate.get('home'), baseline.get('home')
            if not isinstance(a, list) or not isinstance(b, list) or len(a) != len(b) or any(abs(x - y) > 1e-8 for x, y in zip(a, b)):
                raise ModelError('模型 HOME 站姿与开机控制合同不同；需重新部署并重启主程序')
        if item['source'] == 'imported':
            digest = hashlib.sha256(self._local(item['path']).read_bytes()).hexdigest()
            if digest != item['sha256']:
                raise ModelError('导入模型文件已改变，SHA256 校验不通过，请重新导入')
        self._preflight(self._local(item['path']))

    def _check_selection_files(self, item, catalog, snap):
        try:
            self._check_compatibility(item, catalog, snap)
        except ModelError:
            raise
        except (OSError, ValueError, OverflowError) as exc:
            raise ModelError(f'无法读取或预检模型文件及部署合同：{exc}') from exc

    async def _write_rpc(self, method, params):
        result = await self._call(method, params, timeout=8.0)
        if not isinstance(result, dict) or result.get('accepted') is not True:
            raise ModelError('主程序拒绝配置修改：' + str((result or {}).get('reason', '未确认接受') if isinstance(result, dict) else '未返回结果'), status=409)

    async def _wait_loaded(self, slot, path, expected_skill=None):
        deadline = time.monotonic() + READBACK_TIMEOUT
        last = '尚未回读到模型已加载'
        while True:
            snap = await self._snapshot()
            rows = {r.get('slot'): r for r in self._rows(snap.get('policies'), 'slots') if isinstance(r, dict)}
            row = rows.get(slot, {})
            lm = (snap.get('bus') or {}).get('loaded_models')
            lm = lm if isinstance(lm, dict) else {}
            actual = lm.get(slot)
            expected = None if path == 'none' else path
            error = snap['error'] or (snap.get('policies') or {}).get('change_error') or row.get('error')
            skill_ok = True
            if expected_skill:
                sk, skpath = expected_skill
                cfg = next((r for r in self._rows(snap.get('skills'), 'skills') if isinstance(r, dict) and r.get('name') == sk), {})
                loaded = lm.get(sk)
                skill_ok = cfg.get('path') == skpath and isinstance(loaded, dict) and loaded.get('path') == skpath
            loaded_ok = actual is None if expected is None else isinstance(actual, dict) and actual.get('path') == expected
            if not error and row and row.get('path') == expected and isinstance(row.get('overridden'), bool) and loaded_ok and skill_ok:
                return
            last = str(error or ('槽路径或实际加载模型尚不一致' if not loaded_ok else '技能模型或槽回读尚不一致'))
            if time.monotonic() >= deadline:
                raise ModelError('模型加载未确认：' + last, status=503, code='load_unconfirmed')
            await asyncio.sleep(READBACK_POLL)

    async def _select(self, item, slot, catalog, snap):
        if slot not in SLOTS or item['slot'] != slot:
            raise ModelError('这个模型的用途与所选运行槽不匹配')
        if not item.get('installed'):
            raise ModelError('模型 policy.onnx 文件缺失或不安全，请重新导入')
        await asyncio.to_thread(self._check_selection_files, item, catalog, snap)
        # 预检可能持续数秒；写配置前重新确认卸力，不能沿用预检前的状态。
        snap = await self._require_idle()
        old = next((r.get('path') for r in self._rows(snap['policies'], 'slots')
                    if isinstance(r, dict) and r.get('slot') == slot), None)
        if old is None and slot == 'walk':
            raise ModelError('当前行走模型路径未知，无法保存回退来源')
        canonical = SKILLS.get(slot)
        if canonical and canonical not in snap['policies'].get('skills', []) and canonical not in snap['skills'].get('built_in', []):
            raise ModelError('主程序没有提供这个动作技能，不能只改模型槽后宣称选用成功')
        skill = next((r for r in self._rows(snap['skills'], 'skills')
                      if isinstance(r, dict) and r.get('name') == canonical and isinstance(r.get('path'), str)), None)
        changed_skill = skill is not None and slot not in ('sitstand', 'ground_pick') and skill['path'] != item['path']
        expected_skill = (canonical, item['path']) if changed_skill else None
        if changed_skill:
            await self._ensure_skill_table()
        try:
            await self._write_rpc('robot.loadPolicy', {'slot': slot, 'path': item['path']})
            if changed_skill:
                await self._require_idle()
                await self._write_rpc('robot.setSkill', {'name': canonical, 'path': item['path']})
            await self._wait_loaded(slot, item['path'], expected_skill)
        except Exception as exc:
            try:
                await self._require_idle()
                await self._write_rpc('robot.loadPolicy', {'slot': slot, 'path': old or 'none'})
                if changed_skill:
                    await self._write_rpc('robot.setSkill', {'name': canonical, 'path': skill['path']})
                await self._wait_loaded(slot, old or 'none', (canonical, skill['path']) if changed_skill else None)
            except Exception as rollback:
                raise ModelError(f'模型切换失败：{exc}；旧配置回退也未确认：{rollback}', status=503, code='rollback_failed') from exc
            raise ModelError(f'模型切换失败：{exc}；已回退到原来的模型', status=503, code='load_failed') from exc

    async def _restore_disabled(self, slot, snap):
        old = next((r.get('path') for r in self._rows(snap['policies'], 'slots') if r['slot'] == slot), None)
        try:
            await self._require_idle()
            await self._write_rpc('robot.loadPolicy', {'slot': slot, 'path': 'none'})
            await self._wait_loaded(slot, 'none')
        except Exception as exc:
            try:
                await self._require_idle()
                await self._write_rpc('robot.loadPolicy', {'slot': slot, 'path': old or 'none'})
                await self._wait_loaded(slot, old or 'none')
            except Exception as rollback:
                raise ModelError(f'恢复默认未安装失败：{exc}；回退也未确认：{rollback}', status=503, code='rollback_failed') from exc
            raise ModelError(f'恢复默认未安装失败：{exc}；已回退原配置', status=503, code='load_failed') from exc

    async def _wait_bindings(self, expected):
        deadline = time.monotonic() + READBACK_TIMEOUT
        while True:
            try:
                data = await self._call('pad.bindings')
                rows = {r.get('button'): r for r in self._rows(data, 'bindings') if isinstance(r, dict)}
                if all(b in rows and rows[b].get('skill') == spec['skill'] and
                       rows[b].get('overridden') is spec['overridden'] and not rows[b].get('error')
                       for b, spec in expected.items()):
                    return
            except Exception:
                pass
            if time.monotonic() >= deadline:
                raise ModelError('按键配置写入后未能回读确认', status=503)
            await asyncio.sleep(READBACK_POLL)

    async def _bind(self, args, snap):
        op = args['op']
        rows = {r.get('button'): r for r in self._rows(snap['bindings'], 'bindings') if isinstance(r, dict)}
        changes = []
        if op == 'reset_bindings':
            changes = [(b, None) for b in BUTTONS]
        else:
            button = args.get('button')
            if not isinstance(button, str) or button not in BUTTONS:
                raise ModelError('只支持 A、X、LB、RB 和十字下按键')
            skill = ''
            if op == 'bind' and args.get('skill') is not None:
                # 自定义动作：只认主程序已经加载好的名字，绑一个没加载的名字等于这个键按了没反应。
                skill = args.get('skill')
                if not isinstance(skill, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', skill) or skill in RESERVED:
                    raise ModelError('这不是可以绑定的自定义动作')
                if skill not in ((snap.get('policies') or {}).get('skills') or []):
                    raise ModelError('主程序还没加载这个动作，先在「更多动作」里装上并确认加载成功')
                current = rows.get(button, {}).get('skill')
                if current and current != skill and args.get('replace') is not True:
                    label = next((LABELS[s] for s, sk in SKILLS.items() if sk == current), current)
                    raise ModelError(f'{BUTTONS[button]} 当前用于「{label}」，请确认替换后再修改', status=409, code='binding_conflict')
            elif op == 'bind':
                slot = args.get('slot')
                if not isinstance(slot, str) or slot not in SKILLS:
                    raise ModelError('行走和独立站立不是可绑定的单次技能')
                selected = next((r for r in self._rows(snap['policies'], 'slots')
                                 if isinstance(r, dict) and r.get('slot') == slot), {})
                if not selected.get('path') or selected.get('error'):
                    raise ModelError('这个动作还没有可用的模型，请先选用模型')
                skill = SKILLS[slot]
                current = rows.get(button, {}).get('skill')
                if current and current != skill and args.get('replace') is not True:
                    label = next((LABELS[s] for s, sk in SKILLS.items() if sk == current), current)
                    raise ModelError(f'{BUTTONS[button]} 当前用于「{label}」，请确认替换后再修改', status=409, code='binding_conflict')
            changes = [(button, skill)]
        if any(b not in rows or not isinstance(rows[b].get('skill'), str) or not isinstance(rows[b].get('overridden'), bool) for b, _ in changes):
            raise ModelError('按键原配置回读不完整，无法保存回退来源', status=503)
        attempted = []
        try:
            expected = {}
            for button, skill in changes:
                await self._require_idle()
                attempted.append(button)
                params = {'button': button}
                if skill is not None:
                    params['skill'] = skill
                await self._write_rpc('pad.bind', params)
                target_skill = DEFAULT_KEYS[button] if skill is None else skill
                expected[button] = {'skill': target_skill, 'overridden': target_skill != DEFAULT_KEYS[button]}
            await self._wait_bindings(expected)
        except Exception as exc:
            try:
                for button in reversed(attempted):
                    await self._require_idle()
                    params = {'button': button}
                    if rows[button]['overridden']:
                        params['skill'] = rows[button]['skill']
                    await self._write_rpc('pad.bind', params)
                await self._wait_bindings({b: rows[b] for b in attempted})
            except Exception as rollback:
                raise ModelError(f'按键修改失败：{exc}；原按键配置回退也未确认：{rollback}', status=503, code='rollback_failed') from exc
            raise ModelError(f'按键修改失败：{exc}；已恢复原按键配置', status=503, code='binding_failed') from exc

    # ── 更多动作：库里的 kind=action 条目 ↔ 主程序动作表 ────────────────────────────
    #
    # 登记状态只信主程序：配置里有没有（robot.skills）、加载了没有（robot.policies.skills）。
    # 两个会把鸭子开不了机的情况在这里堵：登记着的模型文件不许删（删除走原有的引用检查），
    # 模型旁边不放合同文件（导入时已经收进 extras/）。

    def _same_path(self, a, b):
        if not isinstance(a, str) or not isinstance(b, str):
            return False
        if a == b:
            return True
        try:
            return self._remote(self._local(a).resolve()) == self._remote(self._local(b).resolve())
        except (OSError, RuntimeError, ModelError):
            return False

    def _action_rows(self, snap, path):
        return [r for r in self._rows(snap.get('skills'), 'skills')
                if isinstance(r, dict) and self._same_path(r.get('path'), path)]

    @staticmethod
    def _skill_params(row):
        keys = ('duration', 'command', 'unwind', 'unwind_s', 'chain', 'action_scale', 'gain_ratio', 'feetech_p')
        return {k: row[k] for k in keys if row.get(k) is not None}

    def _actions_view(self, entries, snap, refs, config_error):
        loaded = set((snap.get('policies') or {}).get('skills') or [])
        change_error = (snap.get('policies') or {}).get('change_error')
        bound = {}
        for row in self._rows(snap.get('bindings'), 'bindings'):
            if isinstance(row, dict) and row.get('button') in BUTTONS:
                bound.setdefault(row.get('skill'), []).append(row['button'])
        actions, mine = [], set()
        for entry in entries:
            if entry.get('kind') != 'action':
                continue
            rows = self._action_rows(snap, entry['path'])
            row = rows[0] if rows else None
            name = row.get('name') if row else None
            if name:
                mine.add(name)
            state = 'none' if not row else 'loaded' if name in loaded else 'failed'
            delete_reason = None
            if row:
                delete_reason = '已经装在鸭子上，先「卸下」再删除'
            else:
                delete_reason = self._delete_reason(entry, snap, refs, config_error)
            actions.append({
                'id': entry['id'], 'name': entry['name'], 'kind': 'action', 'skill': name, 'state': state,
                'params': self._skill_params(row) if row else None, 'suggest': entry.get('suggest') or {},
                'error': (str(change_error or '主程序还没加载这个动作') if state == 'failed' else None),
                'buttons': bound.get(name, []) if name else [], 'extra_names': [r.get('name') for r in rows[1:]],
                'installed': entry['installed'], 'can_delete': delete_reason is None, 'reason': delete_reason,
                'sha12': entry['sha256'][:12], 'path': entry['path'], 'files': entry.get('files') or [],
                'pack': self.action_annotate(entry['sha256'], snap) if self.action_annotate is not None else None})
        manual = []
        for row in self._rows(snap.get('skills'), 'skills'):
            name = row.get('name') if isinstance(row, dict) else None
            # 不是从这里装的、也不是出厂的：别人手改配置加的。只读列出，可以绑键，不在这里删。
            if (not isinstance(name, str) or name in RESERVED or name in mine or row.get('overridden') is not True
                    or (isinstance(row.get('path'), str) and self._managed(row['path']))):
                continue
            manual.append({'name': name, 'skill': name, 'state': 'loaded' if name in loaded else 'failed',
                           'params': self._skill_params(row), 'path': row.get('path'), 'buttons': bound.get(name, [])})
        return actions, manual

    @staticmethod
    def _action_spec(args):
        """把页面填的参数收成一份完整的登记。每项都显式发送：改参数时主程序会沿用没给的旧值。"""
        def number(key, low, high, default=None, low_open=False):
            value = args.get(key, default)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ModelError(f'{key} 需要是数字')
            value = float(value)
            if not math.isfinite(value) or value > high or (value <= low if low_open else value < low):
                raise ModelError(f'{key} 超出允许范围')
            return value

        def triple(key):
            value = args.get(key, [0.0, 0.0, 0.0])
            if not isinstance(value, list) or len(value) != 3:
                raise ModelError(f'{key} 需要 3 个数')
            out = []
            for v in value:
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) or abs(float(v)) > 2:
                    raise ModelError(f'{key} 的每个数要在 −2 到 2 之间')
                out.append(float(v))
            return out

        name = args.get('name')
        if not isinstance(name, str) or not re.fullmatch(ACTION_NAME, name):
            raise ModelError('动作名只能用小写英文字母、数字和下划线，最多 32 个字符')
        if name in RESERVED:
            raise ModelError(f'「{name}」是出厂动作或主程序保留的名字，换一个')
        chain = args.get('chain', False)
        if not isinstance(chain, bool):
            raise ModelError('「能否连着做」需要是开或关')
        spec = {'name': name, 'duration': number('duration', 0.2, 60.0),
                'command': triple('command'), 'unwind': triple('unwind'),
                'unwind_s': number('unwind_s', 0.0, 10.0, 0.0), 'chain': chain,
                'action_scale': number('action_scale', 0.0, 2.0, 1.0, low_open=True),
                'gain_ratio': number('gain_ratio', 0.2, 2.0, 1.0)}
        # control.66 起：动作自己的飞特舵机 P，只由 more_motions 的钩子放进来（页面填不了）；0 = 走路模型的 P
        if 'feetech_p' in args:
            p = args['feetech_p']
            if isinstance(p, bool) or not isinstance(p, int) or not 0 <= p <= 32:
                raise ModelError('舵机 P 需要是 0–32 的整数')
            spec['feetech_p'] = p
        return spec

    async def _wait_actions(self, present, absent):
        """present：{名字: 模型路径} 必须在配置里且已加载；absent：这些名字两边都必须没有。"""
        deadline = time.monotonic() + READBACK_TIMEOUT
        last = '尚未回读到动作已加载'
        while True:
            snap = await self._snapshot()
            policies = snap.get('policies') or {}
            loaded = set(policies.get('skills') or [])
            config = {r.get('name'): r for r in self._rows(snap.get('skills'), 'skills') if isinstance(r, dict)}
            error = snap['error'] or policies.get('change_error')
            ok = (not error and all(n in loaded and self._same_path(config.get(n, {}).get('path'), p) for n, p in present.items())
                  and all(n not in loaded and n not in config for n in absent))
            if ok:
                return
            last = str(error or '主程序配置或加载的动作列表还没对上')
            if time.monotonic() >= deadline:
                raise ModelError('动作加载未确认：' + last, status=503, code='load_unconfirmed')
            await asyncio.sleep(READBACK_POLL)

    def _action_path(self, item, *, allow_missing=False):
        # _remote resolves links. Always check the original entry before opening its file.
        if (item.get('kind') != 'action' or item.get('source') != 'imported'
                or not re.fullmatch(r'[a-f0-9]{32}', item['id'])):
            raise ModelError('请选择动作库里的动作')
        folder = self.actions_dir / item['id']
        path = folder / 'policy.onnx'
        if (any(p.is_symlink() for p in (self.directory.parent, self.directory, self.actions_dir, folder, path))
                or self._remote(path) != item['path']
                or (not item['installed'] and (not allow_missing or os.path.lexists(path)))):
            raise ModelError('动作的模型文件缺失或不安全，请重新导入')
        if os.path.lexists(folder / 'deployment-contract.json'):
            raise ModelError('动作模型旁边出现了部署合同文件；为免主程序下次开机失败，请删除后重新导入')
        return path

    def _check_action_file(self, item):
        path = self._action_path(item, allow_missing=True)
        if not item['installed']:
            raise ModelError('动作的模型文件缺失，请重新导入', code='action_missing')
        if _policy_sha(path) != item['sha256']:
            raise ModelError('动作的模型文件已改变，SHA256 校验不通过，请重新导入', code='action_changed')
        self._preflight(path)
        if _policy_sha(self._action_path(item)) != item['sha256']:
            raise ModelError('动作文件发生变化，请刷新后重试', status=409)

    def _repair_source(self, item, snap):
        """Only a unique seed record and an exact bundled ONNX match qualify. Never use the title."""
        try:
            path = self._action_path(item, allow_missing=True)
            record = self._recorded_bundles().get(item['id'])
            if not record:
                return None
            _, _, bundle, row = record
            refs, error = self._configured_refs()
            refs.update(self._references(snap))
            if self._delete_reason(item, snap, self._normalize_refs(refs), error):
                return None
            if bundle.read()[0] != item['sha256']:
                return None
            current = _policy_sha(path) if item['installed'] else None
            if current != item['sha256']:
                # Older markers have no originating id. They can identify a candidate for
                # manual recovery, but cannot authorize replacing a possible hand import.
                return _Repair(path, bundle.package, current, row['state'] == 'pending' and 'from' not in row)
        except _PACKAGE_ERRORS:
            return None

    def _prepare_repair(self, package, stage, expected):
        data = extract_action_package(package, stage)
        candidate = stage / 'policy.onnx'
        if data['sha256'] != expected:
            raise ModelError('随包模型与原记录不符，请重新导入原动作包')
        self._preflight(candidate)
        if _policy_sha(candidate, sync=True) != expected:
            raise ModelError('动作模型写入校验失败，请检查存储后重新导入')
        return candidate

    @staticmethod
    def _backup_damage(path, damaged, stage):
        # Only publish a complete copy. A retry after interruption can reuse a verified backup.
        backup = path.with_name('.before-repair-' + damaged)
        if not os.path.lexists(backup):
            tmp = stage / 'backup'
            with tmp.open('xb') as out, path.open('rb') as old:
                shutil.copyfileobj(old, out)
                out.flush()
                os.fsync(out.fileno())
            if _policy_sha(tmp) != damaged:
                raise ModelError('动作文件发生变化，请刷新后重试', status=409)
            os.replace(tmp, backup)
        _sync_dir(path.parent)
        if _policy_sha(backup) != damaged or _policy_sha(path) != damaged:
            raise ModelError('动作文件发生变化，请刷新后重试', status=409)

    def _finish_repair(self, item, snap, source, candidate, installing):
        with self._disk_lock:
            if self._repair_source(item, snap) != source or _policy_sha(candidate) != item['sha256']:
                raise ModelError('动作文件发生变化，请刷新后重试', status=409)
            path, _, damaged, _ = source
            if damaged is not None:
                self._backup_damage(path, damaged, candidate.parent)
            # Manual recovery must stop auto-install before publishing. First-time installs
            # stay pending until robotd confirms loading, including after a failed registration.
            if not installing:
                self._auto_settle(item['id'], 'repaired')
            record = self._recorded_bundles().get(item['id'])
            if (not record or record.bundle.package != source.package
                    or record.row['state'] != ('pending' if installing else 'done')):
                raise ModelError('自动安装记录已变化，未替换模型', status=409)
            _sync_dir(self.actions_dir)
            if self.auto_busy() or (os.path.lexists(path) if damaged is None else _policy_sha(path) != damaged):
                raise ModelError('软件正在更新或模型已变化，请稍后再试', status=409)
            os.replace(candidate, path)
            _sync_dir(path.parent)

    async def _repair_action(self, item, snap, *, source=None, install_spec=None):
        if source is None:
            source = await self._disk(self._repair_source, item, snap)
        if not source:
            raise ModelError('仅能恢复未使用且与原记录匹配的随包动作，请刷新列表', status=409)
        if self.auto_busy() or (install_spec and not await asyncio.to_thread(self._helper_available)):
            raise ModelError('软件正在更新或小助手不可用，请稍后再试', status=409)
        with tempfile.TemporaryDirectory(dir=self.actions_dir, prefix='.repair-') as tmp:
            candidate = await self._disk(self._prepare_repair, source.package, Path(tmp) / 'new', item['sha256'])
            snap = await self._require_idle()
            _, entries = await self._library(snap)
            if self._item(entries, item['id']) != item:
                raise ModelError('动作文件发生变化，请刷新后重试', status=409)
            if install_spec is not None:
                self._install_changes(item, install_spec, snap)
            await self._disk(self._finish_repair, item, snap, source, candidate, install_spec is not None)

    async def _action_install(self, item, args, snap, *, automatic):
        if item.get('kind') != 'action':
            raise ModelError('这个模型不是「更多动作」，请用上面的「使用此模型」')
        if self.action_policy is not None:
            args = self.action_policy(item, args, snap)
        spec = self._action_spec(args)
        policies = snap.get('policies') or {}
        if policies.get('change_error'):
            raise ModelError('主程序上一次加载动作有错误，先处理它再装新动作：' + str(policies['change_error']), status=409)
        try:
            await self._disk(self._check_action_file, item)
        except ModelError as exc:
            if exc.code not in ('action_changed', 'action_missing'):
                raise
            source = await self._disk(self._repair_source, item, snap)
            if not source:
                raise
            if not source.first_install:
                message = ('动作模型缺失。可恢复随包模型后再装上。' if exc.code == 'action_missing' else
                           '动作模型与导入记录不符，SHA256 校验失败。可恢复随包模型后再装上。')
                raise ModelError(message, code='action_repairable', status=409) from exc
            await self._repair_action(item, snap, source=source, install_spec=spec)
            # Re-read the final file, including a previously missing policy, before registration.
            await self._disk(self._check_action_file, dict(item, installed=True))
        snap = await self._require_idle()
        if self.action_policy is not None:
            spec = self._action_spec(self.action_policy(item, args, snap))
        old_rows, old_names, renamed = self._install_changes(item, spec, snap)
        await self._ensure_skill_table()
        if self.auto_busy():
            raise ModelError('软件正在更新，请稍后再试', status=409)
        if automatic:
            if old_rows or item['id'] not in (await self._disk(self._auto_pending)).values():
                raise ModelError('自动安装记录已变化，请刷新列表', status=409)
        elif item['id'] in (await self._disk(self._auto_pending)).values():
            # An explicit custom name or parameter must not revert to factory defaults on failure.
            default = await self._disk(self._auto_args, item)
            if self.action_policy is not None:
                default = self.action_policy(item, default, snap)
            if spec != self._action_spec(default):
                await self._disk(self._auto_settle, item['id'], 'custom')
        await self._register_action(item, spec, old_rows, old_names, renamed)

    def _install_changes(self, item, spec, snap):
        old_rows = self._action_rows(snap, item['path'])
        old_names = {r.get('name') for r in old_rows}
        config = {r.get('name'): r for r in self._rows(snap.get('skills'), 'skills') if isinstance(r, dict)}
        taken = config.get(spec['name'])
        if taken is not None and spec['name'] not in old_names:
            raise ModelError(f'鸭子上已经有一个叫「{spec["name"]}」的动作，换一个名字', status=409, code='name_taken')
        if spec['name'] in set((snap['skills'] or {}).get('built_in') or []):
            raise ModelError(f'「{spec["name"]}」是主程序自己驱动的动作，换一个名字', status=409, code='name_taken')
        renamed = sorted(n for n in old_names if n != spec['name'])
        bound = [r.get('button') for r in self._rows(snap.get('bindings'), 'bindings')
                 if isinstance(r, dict) and r.get('skill') in renamed]
        if bound:
            raise ModelError('改名前先把这个动作从手柄键上取下来：' + '、'.join(BUTTONS.get(b, b) for b in bound), status=409)
        if spec['name'] not in old_names and len(config) >= MAX_ACTIONS:
            raise ModelError(f'鸭子上已经登记了 {len(config)} 个动作，到上限了；先卸下几个再装', status=409, code='too_many')
        return old_rows, old_names, renamed

    async def _register_action(self, item, spec, old_rows, old_names, renamed):
        params = dict(spec, path=item['path'])
        try:
            await self._write_rpc('robot.setSkill', params)
            for name in renamed:
                await self._require_idle()
                await self._write_rpc('robot.removeSkill', {'name': name})
            await self._wait_actions({spec['name']: item['path']}, renamed)
        except Exception as exc:
            try:
                await self._require_idle()
                if spec['name'] in old_names:
                    previous = next(r for r in old_rows if r.get('name') == spec['name'])
                    await self._write_rpc('robot.setSkill', dict(self._skill_params(previous), name=spec['name'], path=previous['path']))
                else:
                    await self._write_rpc('robot.removeSkill', {'name': spec['name']})
                for row in old_rows:
                    if row.get('name') in renamed:
                        await self._write_rpc('robot.setSkill', dict(self._skill_params(row), name=row['name'], path=row['path']))
                await self._wait_actions({r['name']: r['path'] for r in old_rows},
                                         [] if spec['name'] in old_names else [spec['name']])
            except Exception as rollback:
                raise ModelError(f'动作装上失败：{exc}；撤回也没确认：{rollback}', status=503, code='rollback_failed') from exc
            raise ModelError(f'动作装上失败：{exc}；已经撤回，鸭子上的动作跟原来一样', status=503, code='load_failed') from exc

    async def _action_uninstall(self, item, snap):
        if item.get('kind') != 'action':
            raise ModelError('这个模型不是「更多动作」')
        old_rows = self._action_rows(snap, item['path'])
        if not old_rows:
            raise ModelError('这个动作没有装在鸭子上', status=409)
        names = {r['name'] for r in old_rows}
        rows = {r.get('button'): r for r in self._rows(snap['bindings'], 'bindings') if isinstance(r, dict)}
        buttons = [b for b, r in rows.items() if r.get('skill') in names]
        if any(not isinstance(rows[b].get('overridden'), bool) for b in buttons):
            raise ModelError('按键原配置回读不完整，无法保存回退来源', status=503)
        await self._ensure_skill_table()
        try:
            # 先把键还给出厂动作，再撤登记：撤了以后这个名字就没了，键会变成按了没反应。
            for button in buttons:
                await self._require_idle()
                await self._write_rpc('pad.bind', {'button': button})
            if buttons:
                await self._wait_bindings({b: {'skill': DEFAULT_KEYS[b], 'overridden': False} for b in buttons})
            for name in sorted(names):
                await self._require_idle()
                await self._write_rpc('robot.removeSkill', {'name': name})
            await self._wait_actions({}, sorted(names))
        except Exception as exc:
            try:
                await self._require_idle()
                snap = await self._snapshot()
                config = {r.get('name') for r in self._rows(snap.get('skills'), 'skills') if isinstance(r, dict)}
                for row in old_rows:
                    if row['name'] not in config:
                        await self._write_rpc('robot.setSkill', dict(self._skill_params(row), name=row['name'], path=row['path']))
                await self._wait_actions({r['name']: r['path'] for r in old_rows}, [])
                for button in buttons:
                    await self._write_rpc('pad.bind', {'button': button, 'skill': rows[button]['skill']})
                if buttons:
                    await self._wait_bindings({b: rows[b] for b in buttons})
            except Exception as rollback:
                raise ModelError(f'卸下动作失败：{exc}；恢复原样也没确认：{rollback}', status=503, code='rollback_failed') from exc
            raise ModelError(f'卸下动作失败：{exc}；已恢复原样', status=503, code='unload_failed') from exc

    async def handle(self, args, by=None):
        if not isinstance(args, dict) or args.get('op') not in ('rename', 'select', 'restore', 'delete', 'bind', 'unbind', 'reset_bindings',
                                                                'action_install', 'action_uninstall', 'action_repair', 'v12_restore'):
            raise ModelError('不支持的模型管理操作')
        op = args['op']
        async with self._lock:
            snap = await self._snapshot()
            catalog, entries = await self._library(snap)
            if op == 'rename':
                item = self._item(entries, args.get('id'))
                await self._disk(self._rename, item, catalog, self._name(args.get('name')))
            elif op == 'delete':
                item = self._item(entries, args.get('id'))
                refs, config_error = await asyncio.to_thread(self._configured_refs)
                refs.update(self._references(snap))
                refs = await asyncio.to_thread(self._normalize_refs, refs)
                reason = self._delete_reason(item, snap, refs, config_error)
                if reason:
                    raise ModelError(reason, status=409, code='model_in_use')
                await self._disk(self._delete, item)
            else:
                reason = self._idle_reason(snap)
                if reason:
                    raise ModelError(reason, status=409, code='not_idle')
                if op == 'v12_restore':
                    if (self.v12_status != 'v12_applied' or set(args) != {'op', 'confirmed'}
                            or args['confirmed'] is not True):
                        raise ModelError('请先确认恢复升级前的四个模型')
                    if await self._update_v12(restore=True) or self.v12_status != 'v12_restored':
                        raise ModelError('无法确认恢复，请在普通模式卸力并核对原模型备份')
                elif op == 'action_install':
                    item = self._item(entries, args.get('id'))
                    if by == AUTO_BY:
                        if self.auto_busy() or self._action_rows(snap, item['path']):
                            raise ModelError('自动安装记录已变化，请刷新列表', status=409)
                        args = dict(await self._disk(self._auto_args, item), id=item['id'], op=op)
                    await self._action_install(item, args, snap, automatic=by == AUTO_BY)
                elif op == 'action_repair':
                    if args.get('confirmed') is not True or set(args) != {'op', 'id', 'confirmed'}:
                        raise ModelError('请先确认恢复随包模型')
                    await self._repair_action(self._item(entries, args.get('id')), snap)
                elif op == 'action_uninstall':
                    await self._action_uninstall(self._item(entries, args.get('id')), snap)
                elif op in ('select', 'restore'):
                    slot = args.get('slot')
                    if slot not in SLOTS:
                        raise ModelError('无法识别这个模型运行槽')
                    ident = args.get('id') if op == 'select' else (catalog['defaults'].get(slot) or {}).get('id')
                    if not ident:
                        raise ModelError('没有保存这个动作的内置默认模型，无法恢复')
                    if op == 'restore' and catalog['defaults'][slot].get('disabled'):
                        await self._restore_disabled(slot, snap)
                    else:
                        item = self._item(entries, ident)
                        await self._select(item, slot, catalog, snap)
                else:
                    await self._bind(args, snap)
            if op in ('action_install', 'action_uninstall', 'delete'):
                # 出厂动作装上 / 卸下 / 删过一次，后台就不再自动装它
                await asyncio.to_thread(self._auto_settle, args.get('id'),
                                        {'action_install': 'installed', 'action_uninstall': 'uninstalled'}.get(op, 'deleted'),
                                        by or 'web')
        if self.log:
            self.log.write('模型管理配置已确认', cat='models', raw=f'op={op}; by={by or "web"}')
        return await self.view()
