"""蓝牙录音组件（BlueALSA）：查装没装好、离线装随软件带的三个 Debian 包。

不联网、不调 apt、不重启 bluetooth.service、不动手柄配对、不碰 robotd / padd。
已经装好（有带 hfp-ag 的 bluealsa 进程）就什么都不动：以前手动装好的鸭子不能被改乱。
"""
import contextlib
import glob
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
DEBS = HERE / 'bluetooth-audio'
# (包名, 我们带的版本, 文件名, sha256)，按依赖顺序：bluez-alsa-utils 依赖另外两个
PACKAGES = (
    ('libldacbt-abr2', '2.0.2.3+git20200429+ed310a0-5', 'libldacbt-abr2_2.0.2.3+git20200429+ed310a0-5_arm64.deb',
     'a92ee0393921c1694ffae70fa7c328a6bbd33941447cead62759a6a07ac2a184'),
    ('libasound2-plugin-bluez', '4.3.1-3', 'libasound2-plugin-bluez_4.3.1-3_arm64.deb',
     '99a3018d52b1f7491dd74b7b2737788dfe6698ece268ad0d078de486b80f5618'),
    ('bluez-alsa-utils', '4.3.1-3', 'bluez-alsa-utils_4.3.1-3_arm64.deb',
     '1ec66fb1d410a70b76679b87650b2f73ec0b5192845e08a4397d4f885f2eec6c'),
)
DAEMON = '/usr/bin/bluealsa'
PLUGIN = '/usr/lib/*/alsa-lib/libasound_module_pcm_bluealsa.so'
PROC = '/proc'
OVERRIDE = Path('/etc/systemd/system/bluealsa.service.d/50-microduck-headset.conf')
OVERRIDE_TEXT = ('# Microduck：蓝牙耳机当麦克风用，只开 HFP 通话网关\n'
                 '[Service]\nExecStart=\nExecStart=/usr/bin/bluealsa -S -p hfp-ag\n')
APLAY = 'bluealsa-aplay.service'
UPDATING = '/run/microduck-updater/installing'
WORKER = 'MICRODUCK_VOICE_COMPONENTS_WORKER'
SYSTEMD_RUN = '/usr/bin/systemd-run'
ENV = {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin', 'LANG':'C.UTF-8', 'LC_ALL':'C.UTF-8',
       'DEBIAN_FRONTEND':'noninteractive', 'SYSTEMD_PAGER':'', 'SYSTEMD_COLORS':'0'}
TIMEOUT = 200           # 安装总时限（秒）；Studio 那边等 240 秒
DPKG_TIMEOUT = 120
PURGE_TIMEOUT = 60
READY_WAIT = 8.0
BUSY_REASON = '暂时无法确认鸭子的运动状态，请稍后重试'


class Busy(Exception):
    """现在不合适装（更新中、别的蓝牙操作、鸭子在走、dpkg 被占），晚点再试；系统没被动过。"""


class Failed(Exception):
    pass


def validate(value):
    if not isinstance(value, dict) or set(value) != {'action'} or value['action'] not in ('status', 'install'):
        raise ValueError('蓝牙录音组件请求格式不正确')
    return value


def daemons():
    """所有名叫 bluealsa 的进程的命令行参数。不看 systemd：手动起的进程也算。"""
    rows = []
    try: names = os.listdir(PROC)
    except OSError: return rows
    for pid in names:
        if not pid.isdigit(): continue
        try:
            with open(os.path.join(PROC, pid, 'comm'), 'rb') as f:
                if f.read(64).strip() != b'bluealsa': continue
            with open(os.path.join(PROC, pid, 'cmdline'), 'rb') as f: raw = f.read(16384)
        except OSError: continue            # 进程刚好退出
        rows.append([a.decode('utf-8', 'replace') for a in raw.split(b'\0') if a])
    return rows


def component_state():
    """只读、要快（页面会轮询）。装全了 + 有带 hfp-ag 的 bluealsa 进程才算 ready。"""
    installed = bool(os.path.isfile(DAEMON) and shutil.which('bluealsa-cli') and glob.glob(PLUGIN))
    rows = daemons()
    hfp = any('hfp-ag' in arg for args in rows for arg in args)
    state = 'missing' if not installed else 'ready' if hfp else 'stopped'
    # managed：覆盖文件是我们写的。装了却没开 hfp-ag、又不是我们配的，多半是别人另有用途，自动安装不去动它
    return {'state':state, 'installed':installed, 'daemon':bool(rows), 'hfp':hfp, 'managed':OVERRIDE.is_file()}


def _bluetooth():
    # -I 隔离模式下脚本目录不在 sys.path 里，同目录的 voice_bluetooth.py 按路径加载
    spec = importlib.util.spec_from_file_location('microduck_voice_bluetooth', HERE / 'voice_bluetooth.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def tail(text, limit=400):
    text = ' '.join((text or '').split())
    return text if len(text) <= limit else '…' + text[-limit:]


class Backend:
    def state(self): return component_state()
    def updating(self): return os.path.lexists(UPDATING)
    # 跟语音蓝牙、手柄配对、标定同一把 helper.lock，非阻塞，锁文件身份检查也一样
    def lock(self): return _bluetooth().operation_lock()
    def bus(self): return _bluetooth().rpc_state()
    def write(self, path, text): _bluetooth().atomic(path, text)
    def remove(self, path): path.unlink(missing_ok=True)
    def sleep(self, seconds): time.sleep(seconds)
    def clock(self): return time.monotonic()

    def read(self, path):
        try: return path.read_text(encoding='utf-8')
        except FileNotFoundError: return None
        except (OSError, UnicodeError): return ''

    def digest(self, path):
        """普通文件（不跟符号链接）的 sha256；不是普通文件回 None。"""
        try: fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
        except OSError: return None
        with os.fdopen(fd, 'rb') as f:
            if os.path.islink(path) or not stat.S_ISREG(os.fstat(f.fileno()).st_mode): return None
            h = hashlib.sha256()
            for block in iter(lambda: f.read(65536), b''): h.update(block)
        return h.hexdigest()

    def run(self, argv, timeout=20):
        """回 (退出码, 标准输出+错误)；超时 / 起不来时退出码是 None。"""
        try:
            p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, errors='replace', timeout=timeout, env=ENV)
        except subprocess.TimeoutExpired: return None, '%s 超过 %d 秒没有结束' % (argv[0], timeout)
        except OSError: return None, '系统缺少命令 %s' % argv[0]
        return p.returncode, p.stdout or ''


def moving(b):
    """跟软件更新同一个尺度：站着、卸力都行，只要运动模型没在接管（updater/control.py）。"""
    try: bus = b.bus()
    except Exception: raise Busy(BUSY_REASON) from None
    if not isinstance(bus, dict): raise Busy(BUSY_REASON)
    if bus.get('policy_enabled') is True or bus.get('policy_motion_enabled') is True:
        raise Busy('鸭子正在走路，停下后再安装')
    if 'policy_motion_enabled' in bus and bus['policy_motion_enabled'] is not False: raise Busy(BUSY_REASON)
    if bus.get('policy_enabled') is False: return
    # 1104 的标定模式只报 policy_motion_enabled
    if bus.get('mode') == 'commissioning' and 'policy_enabled' not in bus and bus.get('policy_motion_enabled') is False:
        return
    raise Busy(BUSY_REASON)


def current(b, name, version):
    """回 (已装且不低于我们带的, 以前装过)。以前装过 = 有 ii 状态的版本。"""
    code, out = b.run(['dpkg-query', '-W', '-f=${db:Status-Abbrev}\t${Version}\n', name])
    versions = []
    if code == 0:
        for line in out.splitlines():
            status, _, have = line.partition('\t')
            if status.strip() == 'ii' and have.strip(): versions.append(have.strip())
    newer = any(b.run(['dpkg', '--compare-versions', have, 'ge', version])[0] == 0 for have in versions)
    return newer, bool(versions)


def install(b):
    now = b.state()
    if now['state'] == 'ready': return {**now, 'changed':False}
    if b.updating(): raise Busy('软件更新正在进行，请等它完成')
    with contextlib.ExitStack() as stack:
        try: stack.enter_context(b.lock())
        except RuntimeError as error: raise Busy(str(error)) from None
        now = b.state()
        if now['state'] == 'ready': return {**now, 'changed':False}
        moving(b)
        for _, _, filename, digest in PACKAGES:
            if b.digest(DEBS / filename) != digest: raise Failed('安装包校验没通过')
        todo, fresh = [], []
        for name, version, filename, _ in PACKAGES:
            newer, before = current(b, name, version)
            if newer: continue
            todo.append((name, filename))
            if not before: fresh.append(name)        # 这次是我们新装的：失败时只 purge 这些
        # 先写覆盖文件：包的安装脚本第一次启动服务时就是 HFP 的参数
        old = b.read(OVERRIDE)
        created = old is None
        if old != OVERRIDE_TEXT: b.write(OVERRIDE, OVERRIDE_TEXT)

        def undo_override():
            if created:
                b.remove(OVERRIDE)
                b.run(['systemctl', 'daemon-reload'])

        # 包里带一个「把手机音乐放到鸭子喇叭」的服务，我们不要；以前别人装的不归我们管
        aplay = 'bluez-alsa-utils' in fresh
        if todo:
            # 跟真机上手动装那次同一个顺序：装之前先临时挡住它（只在这次开机内有效），包的安装脚本就起不来它；
            # 装完不管成不成都马上放开，下面再正式停用
            if aplay: b.run(['systemctl', 'mask', '--runtime', APLAY], timeout=30)
            code, out = b.run(['dpkg', '-i', '--force-confdef', '--force-confold',
                               *[str(DEBS / filename) for _, filename in todo]], timeout=DPKG_TIMEOUT)
            if aplay: b.run(['systemctl', 'unmask', '--runtime', APLAY], timeout=30)
            if code != 0:
                if code is not None and re.search(r'\block(ed)?\b', out, re.I):
                    undo_override()
                    raise Busy('系统正在安装别的软件包，稍后会再试')
                if fresh: b.run(['dpkg', '--purge', *fresh], timeout=PURGE_TIMEOUT)
                undo_override()
                raise Failed('安装组件出错：' + tail(out))
        b.run(['systemctl', 'daemon-reload'])
        if aplay: b.run(['systemctl', 'disable', '--now', APLAY], timeout=30)
        b.run(['systemctl', 'enable', 'bluealsa.service'], timeout=30)
        if not b.state()['hfp']: b.run(['systemctl', 'restart', 'bluealsa.service'], timeout=30)
        deadline = b.clock() + READY_WAIT
        while True:
            now = b.state()
            if now['state'] == 'ready' or b.clock() >= deadline: break
            b.sleep(.5)
        if now['state'] != 'ready':
            _, active = b.run(['systemctl', 'is-active', 'bluealsa.service'])
            _, journal = b.run(['journalctl', '-u', 'bluealsa.service', '-n', '5', '--no-pager'])
            raise Failed('组件装上了但蓝牙录音服务没有启动（服务状态 %s；%s）' % (tail(active, 20) or '未知', tail(journal, 160)))
        return {**now, 'changed':True, 'installed_now':[name for name, _ in todo]}


def detach_argv():
    # 挪进独立的临时单元：中控被重启（KillMode=control-group）也不会把 dpkg 拦腰截断
    return [SYSTEMD_RUN, '--quiet', '--pipe', '--wait', '--collect', '--service-type=exec', '--setenv=%s=1' % WORKER,
            '/usr/bin/python3', '-IS', str(Path(__file__).resolve()), 'install']


def request(worker):
    if worker:
        if sys.argv[1:] != ['install']: raise ValueError('蓝牙录音组件请求格式不正确')
        return {'action':'install'}
    raw = sys.stdin.buffer.read(1025)
    if len(raw) > 1024: raise ValueError('请求过大')
    try: return validate(json.loads(raw))
    except (ValueError, RecursionError): raise ValueError('蓝牙录音组件请求格式不正确') from None


def main():
    code = 0
    try:
        if os.geteuid() != 0: raise PermissionError('请通过系统小助手安装蓝牙录音组件')
        worker = os.environ.get(WORKER) == '1'
        try: action = request(worker)['action']
        except ValueError as error:
            code = 2; detail = {'exit':code, 'result':'bad_args', 'reason':str(error)}
        else:
            def timeout(signum, frame): raise TimeoutError('安装蓝牙录音组件超时')
            signal.signal(signal.SIGALRM, timeout)
            signal.alarm(TIMEOUT if worker else 15)
            backend = Backend()
            data = backend.state()
            if action == 'install':
                if worker: data = install(backend)
                elif data['state'] == 'ready': data = {**data, 'changed':False}
                else:
                    # 明摆着不合适（更新中、鸭子在走）就别起临时单元了；真正的检查在 worker 里拿到锁之后再做一遍
                    if backend.updating(): raise Busy('软件更新正在进行，请等它完成')
                    moving(backend)
                    signal.alarm(0)
                    os.execve(SYSTEMD_RUN, detach_argv(), ENV)
            detail = {'exit':0, 'result':'ok', 'data':data}
    except Busy as error:
        code = 4; detail = {'exit':code, 'result':'component_busy', 'reason':str(error)[:240]}
    except Exception as error:
        code = 5; detail = {'exit':code, 'result':'component_failed', 'reason':str(error)[:240] or type(error).__name__}
    signal.alarm(0)
    with contextlib.suppress(OSError):      # 中控被重启时管道已经断了：照样装完，只是结果不再回传
        print(json.dumps({'step':'done', 'detail':detail}, ensure_ascii=False), flush=True)
    return code


if __name__ == '__main__': sys.exit(main())
