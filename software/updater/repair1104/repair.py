"""Offline issue #74 repair for the stock 1104 online-update overlay."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

OLD = 'd2c08e3a74db6d658dfeb86e161f923513e1764dd5247ea706832c06c2378f97'
FIXED = 'c818c91380c81f4a1abb2c8c03c49eb09a561af21b86ffffedf73a97a43d528f'
OWNER = 0
ONLINE = '/usr/local/lib/microduck-stock1104-online'
HEALTH = ONLINE + '/health.py'
STABLE = '/usr/local/lib/microduck-updater'
SUITE = '/opt/microduck/software'
STATE = '/var/lib/microduck-updater'
BACKUP = STATE + '/health-before-74.py.bak'
JOB = STATE + '/control/job.json'
RUN = '/run/microduck-updater'
MARKER = RUN + '/installing'
LOCK = RUN + '/motion.lock'
CONTROL_SOCKET = RUN + '/control.sock'
ENGINE_SOCKET = RUN + '/engine.sock'
STUDIO_SOCKET = '/run/microduck-studio/update.sock'
ROBOT_SOCKET = '/run/robotd.sock'
ENGINE = 'microduck-updater-engine'
CONTROL = 'microduck-update-control'
SYSTEMD = '/etc/systemd/system/'
TERMINAL = {'completed', 'rolled_back', 'failed', 'waiting_validation', 'interrupted'}
# Public 1104 online preparation. The preparation manifest records the original
# overlay, not the live post-repair file. Never edit the manifest or the key.
ENGINE_BIN = STABLE + '/updaterd'
EXECUTABLES = {ENGINE_BIN, STABLE + '/engine-bin/systemctl', STABLE + '/engine-bin/systemd-run'}
WRAPPER_SHA = '34061276ce13644813753fdb05c5610e75f0107f09de324f78b6c424bb0811a3'
FILES = {
    ENGINE_BIN: 'd5f9086bae5c2ec10ba75fc2d41c27578236a12d9a6364bffa8d9315fda97fa6',
    # Each unit binds just one overlay file. The other module still comes
    # from the original host directory when imported by the service.
    STABLE + '/control.py': '6402c91b29ad8d40f49f768d9f1883eb6676e21f26ccd71938fddfcc47ec6ebd',
    STABLE + '/health.py': '9e82be307e7c5af98eb0062d3b8cbdeb018e426cc46b40fe7e77911de2f943a8',
    STABLE + '/service.py': '7f4f13609c9297c81d81fc19ddb99b50c0b1f2a059ea23ebfbb9cdadd3b9f71c',
    STABLE + '/run_control.py': '86bd0adbbd01b7f0d7443a718b602cfc61c25f93e4a17fdb915148dad83322e3',
    STABLE + '/package.py': '7ac5f8140014201c3db9d22c37c7b61d6e7fdb87957bd89bffb705d744862850',
    STABLE + '/engine_systemctl.py': WRAPPER_SHA,
    STABLE + '/engine-bin/systemctl': WRAPPER_SHA,
    STABLE + '/engine-bin/systemd-run': WRAPPER_SHA,
    '/etc/armbian-image-release': 'abefea6fd764907a4fc0d461dec1199d1f421b3743ef99ad8f92a1be643f9748',
    ONLINE + '/manifest.json': '0a0d386dedcbc078760369c335c639b169177fad5f097a640c382d966083b408',
    ONLINE + '/control.py': '73adac80031bfcdeb49276cb5e95a08e1d9829065fdad8a2774096c113467200',
    ONLINE + '/online/' + ENGINE + '.conf': '861de0db697d2b5c7c1afead3cfae7f7ebe0327a4757e00959a83e8375babadf',
    ONLINE + '/online/' + CONTROL + '.conf': '2b376d67bc3a3bac9827564b8675383a9d76efc721bbaeb217aaa142692d0aa6',
    SYSTEMD + ENGINE + '.service': '679a23b86818247d6bdff6c525002ca92db75facffbcc8ed09d66f5904e05f28',
    SYSTEMD + CONTROL + '.service': '793d4b97dd78c9caf7a0e319e1f0d12984d1f01e459771d811702f73e41b30b1',
    '/etc/microduck-updater/control.json': '49c35a8086ec0ba7e28ccbe2e9f071fd4345ed3c036976909060a65abe49c698',
    '/etc/microduck-updater/updater.toml': 'd23a4f9eb6edd460b1e0a48b3540908992d1ebff10c7d47674918f9c6df58bd2',
    '/etc/microduck-updater/trusted_keys/release.pub': '0878853a92b10c9196c5b63e02087664923c576e6bc2e064d3bbdcc1be056bf5',
}
LINKS = {ONLINE + '/active': 'online'}
for unit in (ENGINE, CONTROL):
    LINKS[SYSTEMD + unit + '.service.d/99-stock1104-software-preparation.conf'] = (
        '../../../..' + ONLINE + '/active/' + unit + '.conf')


class Refuse(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Refuse(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def payload():
    with zipfile.ZipFile(sys.argv[0]) as archive:
        return archive.read('health.py')


def regular(path, limit=2 * 1024 * 1024):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == OWNER
            and not info.st_mode & 0o022 and info.st_size <= limit,
            '文件类型、属主或权限异常：' + str(path))
    return path.read_bytes()


def atomic(path, data, expected=None):
    """Create a non-clobbering backup or swap a rechecked target on the same FS."""
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix='.health74-')
    temp = Path(name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), 0o600 if expected is None else 0o644)
            os.fsync(stream.fileno())
        require(regular(temp) == data, '写入校验失败')
        if expected is None:
            os.link(temp, path)
            temp.unlink()
        else:
            require(digest(regular(path)) == expected, '原文件在检查后发生了变化')
            os.replace(temp, path)
        d = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
        require(regular(path) == data, '落盘校验失败')
    finally:
        temp.unlink(missing_ok=True)


def systemctl(*args):
    return subprocess.check_output(['/usr/bin/systemctl', *args], text=True, timeout=45,
                                   env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'})


def main_pid(unit):
    pid = systemctl('show', unit + '.service', '-p', 'MainPID', '--value').strip()
    require(pid.isdecimal() and int(pid) > 0, unit + ' 未运行')
    return pid


class Host:
    def __init__(self, root=Path('/')):
        self.root = root

    def path(self, name):
        return self.root / name.lstrip('/')

    def checked(self, name):
        parent = self.root
        for part in Path(name).parts[1:-1]:
            parent /= part
            info = parent.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == OWNER and not info.st_mode & 0o022,
                    '不受支持的目录或权限：' + str(parent))
        return self.path(name)

    def link(self, name):
        path = self.checked(name)
        info = path.lstat()
        require(stat.S_ISLNK(info.st_mode) and info.st_uid == OWNER, '不是原版链接：' + name)
        return os.readlink(path)

    def identify(self):
        require(b'BOARD=radxa-zero3' in regular(self.checked('/etc/armbian-release')).splitlines(),
                '只支持瑞莎 Radxa ZERO 3W 的 1104 公版卡，其他主板不适用')
        require(self.path(ONLINE).is_dir(), '未找到 1104 在线更新组件。A7Z 等其他镜像不适用')
        for path, expected in FILES.items():
            limit = (12 if path == ENGINE_BIN else 2) * 1024 * 1024
            target = self.checked(path)
            require(digest(regular(target, limit)) == expected, '更新组件与公版不符：' + path)
            if path in EXECUTABLES:
                require(stat.S_IMODE(target.lstat().st_mode) == 0o755, '更新程序执行权限异常：' + path)
        for path, expected in LINKS.items():
            require(self.link(path) == expected, '在线更新挂载配置不符：' + path)
            if path.endswith('.conf'):
                link = self.checked(path)
                require(set(link.parent.glob('*.conf')) == {link}, '存在其他更新服务配置：' + str(link.parent))
        current = self.link(SUITE + '/current')
        require(re.fullmatch(r'releases/20[0-9]{2}\.[0-9]{1,2}\.[0-9]{1,2}', current),
                '只支持 1104 正式软件版本')
        version = current.split('/')[1]
        meta = json.loads(regular(self.checked(SUITE + '/' + current + '/suite-version.json')))
        require(isinstance(meta, dict) and meta.get('version') == version, '软件清单与当前版本不一致')
        disk = digest(regular(self.checked(HEALTH)))
        require(disk in (OLD, FIXED), 'health.py 已改动或版本未知，不能覆盖')
        return version, disk

    def mounted(self):
        def view(unit, name):
            path = self.path('/proc/' + main_pid(unit) + '/root' + STABLE + '/' + name)
            # An old bind mount after an interrupted swap can have link count 0.
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_uid == OWNER
                    and not info.st_mode & 0o022 and info.st_size <= 2 * 1024 * 1024,
                    '更新服务挂载文件异常')
            return digest(path.read_bytes())
        require(view(CONTROL, 'control.py') == FILES[ONLINE + '/control.py'], '运行中的协调器与公版不符')
        seen = view(ENGINE, 'health.py')
        require(seen in (OLD, FIXED), '运行中的健康检查与公版不符')
        return seen

    def request(self, path, data, timeout):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(str(self.path(path)))
            client.sendall(json.dumps(data, separators=(',', ':')).encode() + b'\n')
            with client.makefile('rb') as stream:
                raw = stream.readline(1024 * 1024 + 1)
        require(raw.endswith(b'\n') and len(raw) <= 1024 * 1024, '本机服务未正常回答：' + path)
        reply = json.loads(raw)
        require(isinstance(reply, dict), '本机服务返回格式错误：' + path)
        return reply

    def rpc(self, path, method, timeout):
        reply = self.request(path, {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': {}}, timeout)
        require(reply.get('id') == 1 and 'error' not in reply and 'result' in reply,
                '无法核实本机服务状态：' + method)
        return reply['result']

    def no_job(self):
        require(not os.path.lexists(self.checked(MARKER)), '有安装标记，请等待更新结束，不要删除标记')
        path = self.checked(JOB)
        if os.path.lexists(path):
            try:
                job = json.loads(regular(path))
            except ValueError as error:
                raise Refuse('更新任务记录损坏，无法确认空闲') from error
            require(isinstance(job, dict) and isinstance(job.get('phase'), str)
                    and job['phase'] in TERMINAL, '更新任务未结束或状态未知')

    def controller(self, version, verify):
        result = self.request(CONTROL_SOCKET, {'op': 'status'}, 18)
        require(result.get('ok') is True and result.get('online_update') is True
                and result.get('busy') is False and result.get('catalog_checking', False) is False,
                '更新协调器忙或未就绪')
        # An old probe can take 80 s. The coordinator gives it 5 s. Permit an
        # unknown version only before repair, with separate proof of engine idle.
        if (not verify and result.get('engine_available') is False
                and 'installed' in result and result['installed'] is None):
            return
        require(result.get('engine_available') is True and result.get('installed') == version,
                '更新服务未能正确读取软件版本')

    def engine(self, version, verify):
        # While the previous status call still holds the component, the 1104
        # engine can return [] immediately. Only retry that exact reply before
        # replacing a file. Never infer idle from an empty or invalid reply.
        deadline = time.monotonic() + (12 if verify else 190)
        waiting = False
        while True:
            self.no_job()
            left = deadline - time.monotonic()
            require(left > 0, '仍无法确认引擎空闲，请关闭所有 Studio 页面，稍后重试')
            status = self.rpc(ENGINE_SOCKET, 'update.status', left)
            if verify or status != []:
                break
            if not waiting:
                print('引擎暂未返回版本。请保持 Studio 页面关闭，正在等待上次查询结束。', flush=True)
                waiting = True
            time.sleep(min(2, left))
        require(isinstance(status, list) and len(status) == 1 and isinstance(status[0], dict)
                and status[0].get('component') == 'software' and status[0].get('phase') == 'idle'
                and status[0].get('installed') == version, '升级引擎忙、版本不符或状态未知')
        if verify:
            require(status[0].get('healthy') is True, '软件健康检查仍未通过，请另查 Studio 和语音服务')

    def idle(self):
        ready = self.request(STUDIO_SOCKET, {'op': 'readiness'}, 5)
        require(ready.get('ready') is True, '请先结束标定、舵机控制、录制、动作和驱动更新')
        bus = self.rpc(ROBOT_SOCKET, 'robot.busStatus', 5)
        require(isinstance(bus, dict) and bus.get('policy_motion_enabled', False) is False
                and (bus.get('policy_enabled') is False or
                     ('policy_enabled' not in bus and bus.get('mode') == 'commissioning'
                      and bus.get('policy_motion_enabled') is False)), '运动模型正在接管或状态未知')
        self.no_job()

    @contextmanager
    def gate(self):
        path = self.checked(LOCK)
        regular(path)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise Refuse('运动锁正在使用，请等待操作结束再试') from error
            self.no_job()
            yield

    def restart(self):
        systemctl('restart', ENGINE + '.service', CONTROL + '.service')

    def wait_live(self, expected):
        for _ in range(30):
            try:
                if (self.mounted() == expected and self.path(CONTROL_SOCKET).is_socket()
                        and self.path(ENGINE_SOCKET).is_socket()):
                    return
            except (FileNotFoundError, ProcessLookupError, Refuse):
                pass
            time.sleep(1)
        raise Refuse('更新服务未加载目标脚本，请检查两项更新服务')

    def confirm(self, version):
        # A socket inode can outlive its listener for a moment during restart.
        for attempt in range(6):
            self.no_job()
            try:
                self.controller(version, True)
                self.engine(version, True)
                break
            except (ConnectionRefusedError, FileNotFoundError, ConnectionResetError):
                if attempt == 5:
                    raise
                time.sleep(1)
        self.no_job()
        require(self.identify() == (version, FIXED) and self.mounted() == FIXED, '复查时版本发生了变化')

    def run(self, mode):
        require(mode in ('check', 'apply', 'restore'), '未指定有效操作')
        version, disk = self.identify()
        self.no_job()
        live = self.mounted()
        if disk == live == FIXED and mode != 'restore':
            self.confirm(version)
            return version + ' 已有修复，版本查询和本机健康检查正常，无需替换。'
        if mode == 'check':
            if disk != live:
                raise Refuse(version + ' 磁盘和运行中的脚本不一致。若上次修复中断，请核对备份后重试修复。')
            return version + ' 命中旧版健康检查脚本，适用本修复。尚未写入。'
        desired = FIXED if mode == 'apply' else OLD
        backup = self.checked(BACKUP)
        if os.path.lexists(backup):
            require(digest(regular(backup)) == OLD, '已有备份摘要不符，拒绝覆盖')
        else:
            require(disk == live == OLD and mode == 'apply', '未找到本工具的有效旧版备份，停止')
        if disk == live == desired:
            return version + ' 已是旧版脚本，无需恢复。'
        replacement = payload() if mode == 'apply' else regular(backup)
        require(digest(replacement) == desired, '修复文件校验失败')
        print('识别到 ' + version + '。正在核实本机升级引擎，旧版可能需要约 3 分钟，请勿断电。', flush=True)
        # Wait for the slow read-only probe before taking the motion lock.
        self.engine(version, False)
        with self.gate():
            self.controller(version, False)
            self.idle()
            require(self.identify() == (version, disk) and self.mounted() == live, '检查期间版本发生变化')
            target = self.checked(HEALTH)
            if not os.path.lexists(backup):
                require(disk == OLD and mode == 'apply', '未找到原始备份')
                atomic(backup, regular(target))
            require(digest(regular(backup)) == OLD, '备份校验失败')
            self.no_job()
            if disk != desired:
                atomic(target, replacement, disk)
            print('已核对原始备份和目标文件，正在重新加载两项更新服务。', flush=True)
            self.no_job()
            self.restart()
            self.wait_live(desired)
            self.no_job()
            if mode == 'restore':
                require(self.identify() == (version, OLD), '恢复校验失败')
                return version + ' 已恢复旧脚本。原来的查询超时问题可能重现。'
            self.confirm(version)
            return version + ' 修复完成，版本查询和本机健康检查均已通过。软件版本未改变。请刷新 Studio，在设置 → 软件更新中继续升级。'


def main():
    parser = argparse.ArgumentParser(description='1104 公版在线更新健康检查离线修复工具')
    group = parser.add_mutually_exclusive_group()
    for action in ('check', 'apply', 'restore'):
        group.add_argument('--' + action, action='store_const', const=action, dest='mode')
    mode = parser.parse_args().mode or 'check'
    try:
        require(os.geteuid() == 0, '请按说明用 sudo 运行')
        print(Host().run(mode))
    except (Refuse, OSError, ValueError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        print('未确认成功：' + str(error), file=sys.stderr)
        if mode != 'check':
            print('不要强制更新。若已替换，请保留备份并按说明复查。', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
