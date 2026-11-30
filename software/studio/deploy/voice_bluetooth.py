"""Fixed root operations for voice headsets; never restart the Bluetooth daemon."""
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time

CONFIG = Path('/etc/microduck/bluetooth-microphone.json')
ALSA = Path('/etc/alsa/conf.d/99-microduck-bluetooth-microphone.conf')
LOCK = '/run/microduck-helper/helper.lock'
MAC = re.compile(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}')
ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')


def validate(value):
    if not isinstance(value, dict) or not isinstance(value.get('action'), str):
        raise ValueError('请选择语音蓝牙操作')
    action = value['action']
    keys = {'action', 'address'} if action in ('pair', 'connect', 'disconnect', 'forget') else {'action'}
    if action not in ('status', 'scan', 'pair', 'connect', 'disconnect', 'forget') or set(value) != keys:
        raise ValueError('语音蓝牙请求格式不正确')
    if 'address' in keys and (not isinstance(value['address'], str) or not MAC.fullmatch(value['address'])):
        raise ValueError('蓝牙设备地址不正确')
    return value


def rpc_state():
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2); s.connect('/run/robotd.sock')
        s.sendall(json.dumps({'jsonrpc':'2.0','id':1,'method':'robot.busStatus','params':{}}).encode()+bytes([10]))
        with s.makefile('rb') as f: raw = f.readline(131073)
    if not raw or len(raw) > 131072:
        raise RuntimeError('无法确认鸭子的运动状态')
    reply = json.loads(raw)
    value = reply.get('result')
    if reply.get('id') != 1 or 'error' in reply or not isinstance(value, dict):
        raise RuntimeError('无法确认鸭子的运动状态')
    return value


def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', dir=path.parent, prefix='.voice-bt-', delete=False, encoding='utf-8') as f:
            temporary = Path(f.name)
            f.write(text); f.flush(); os.fsync(f.fileno())
        temporary.chmod(0o644)
        os.replace(temporary, path)
    finally:
        if temporary is not None: temporary.unlink(missing_ok=True)


def components():
    # -I 隔离模式下脚本目录不在 sys.path 里：组件状态只在 voice_components.py 实现一份，按路径加载
    import importlib.util
    spec = importlib.util.spec_from_file_location('microduck_voice_components',
                                                  Path(__file__).resolve().parent / 'voice_components.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def saved_headset():
    try:
        with CONFIG.open('rb') as stream: raw = stream.read(1025)
        if len(raw) > 1024: return None
        value = json.loads(raw)
        if (not isinstance(value, dict) or set(value) != {'address','name'}
                or not isinstance(value['address'], str) or not MAC.fullmatch(value['address'])
                or not isinstance(value['name'], str) or not 1 <= len(value['name']) <= 80):
            return None
        return value
    except (OSError, ValueError, RecursionError): return None


class Backend:
    def run(self, argv, timeout=6, check=True):
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise RuntimeError('蓝牙命令没有响应（%s），请稍后重试' % argv[0]) from error
        except OSError as error:
            raise RuntimeError('系统缺少蓝牙命令 %s' % argv[0]) from error
        out = ANSI.sub('', p.stdout or '')
        if check and p.returncode:
            raise RuntimeError(('蓝牙操作失败：' + (out or p.stderr or str(p.returncode)).strip())[:240])
        return out

    def info(self, address):
        out = self.run(['bluetoothctl', 'info', address], check=False)
        if not out.startswith('Device '): return None
        def field(name):
            match = re.search(r'^\s*' + re.escape(name) + r': (.+)$', out, re.M)
            return match[1].strip() if match else ''
        return {'address':address, 'name':(field('Name') or field('Alias') or address)[:80],
                'paired':field('Paired') == 'yes', 'bonded':field('Bonded') == 'yes',
                'connected':field('Connected') == 'yes', 'trusted':field('Trusted') == 'yes',
                'headset':'0000111e-0000-1000-8000-00805f9b34fb' in out}

    def ready(self, address):
        suffix = '/dev_' + address.replace(':', '_') + '/hfpag/source'
        out = self.run(['bluealsa-cli', 'list-pcms'], check=False)
        return any(p.startswith('/org/bluealsa/') and p.endswith(suffix) for p in out.splitlines())

    def status(self):
        component = components().component_state()
        installed = bool(shutil.which('bluealsa-cli'))
        show = self.run(['bluetoothctl', 'show'], check=False)
        configured = None
        value = saved_headset()
        if value:
            configured = self.info(value['address'])
            if configured is None:
                configured = {'address':value['address'], 'name':value['name'], 'paired':False,
                              'bonded':False, 'trusted':False, 'connected':False, 'headset':True}
            configured['microphone_ready'] = installed and self.ready(value['address'])
        return {'available':component['state'] == 'ready', 'component':component,
                'powered':bool(re.search(r'Powered: yes', show)), 'configured':configured}

    def disconnect(self, address, forget=False):
        saved = saved_headset()
        selected = bool(saved and saved['address'] == address)
        info = self.info(address)
        if not selected and (not info or not info['headset']):
            raise RuntimeError('只能断开或忘记已识别的语音耳机')
        if forget:
            if info:
                self.run(['bluetoothctl','remove',address])
                current = self.info(address)
                if current and (current['paired'] or current['bonded'] or current['connected']):
                    raise RuntimeError('耳机配对尚未移除，请重试')
            if selected:
                ALSA.unlink(missing_ok=True)
                CONFIG.unlink(missing_ok=True)
        elif info and info['connected']:
            self.run(['bluetoothctl','disconnect',address],timeout=12)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                current = self.info(address)
                if not current or not current['connected']: break
                time.sleep(.25)
            if current and current['connected']:
                raise RuntimeError('耳机仍在连接，请稍后重试')
        return self.status()

    def idle(self):
        bus = rpc_state()
        if (bus.get('policy_enabled') is not False or
                bus.get('native', {}).get('torque_enabled') is not False):
            raise RuntimeError('请先停止动作并卸力，再搜索或配对语音蓝牙')

    def scan(self):
        self.idle()
        if not shutil.which('bluealsa-cli'):
            raise RuntimeError('蓝牙录音组件还没装好，请先在「麦克风」页安装')
        self.run(['bluetoothctl', 'power', 'on'])
        self.run(['bluetoothctl', '--timeout', '16', 'scan', 'on'], timeout=22, check=False)
        devices = self.run(['bluetoothctl', 'devices'])
        rows = []; deadline = time.monotonic() + 8
        for line in devices.splitlines()[:40]:
            if time.monotonic() > deadline: break
            match = re.match(r'Device ([0-9A-F:]{17}) ', line)
            if not match: continue
            info = self.info(match[1])
            if info and info['headset']: rows.append(info)
        return {**self.status(), 'devices':rows}

    def configure(self, info):
        value = {'address':info['address'], 'name':info['name']}
        text = ('pcm.microduck_bt_microphone { type plug slave.pcm { type bluealsa device "' +
                info['address'] + '" profile "sco" } }' + chr(10))
        before = {p:p.read_bytes() if p.exists() else None for p in (ALSA, CONFIG)}
        try:
            atomic(ALSA, text)
            atomic(CONFIG, json.dumps(value, ensure_ascii=False) + chr(10))
        except BaseException:
            for path, raw in before.items():
                if raw is None: path.unlink(missing_ok=True)
                else: atomic(path, raw.decode('utf-8'))
            raise

    def connect(self, address):
        if not shutil.which('bluealsa-cli'):
            raise RuntimeError('蓝牙录音组件还没装好，请先在「麦克风」页安装')
        info = self.info(address)
        if info and info['headset'] and info['paired'] and info['bonded']:
            # A saved headset can reconnect without scanning or pairing again.
            return self.use_headset(address, info)
        self.idle()
        scanner = None; changed = added_trust = paired = False
        settings = self.run(['btmgmt', 'info'])
        current = next((s for s in settings.splitlines() if 'current settings:' in s), '')
        bonded_before = 'bondable' in current.split(':', 1)[-1].split()
        try:
            info = self.info(address)
            if info is None:
                scanner = subprocess.Popen(['bluetoothctl','--timeout','35','scan','on'],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    info = self.info(address)
                    if info: break
                    time.sleep(.5)
            if not info: raise RuntimeError('没有找到耳机，请重新进入配对模式并搜索')
            if not info['headset']: raise RuntimeError('此设备没有 HFP 通话麦克风服务')
            trusted_before = info['trusted']
            self.run(['bluetoothctl', 'trust', address]); added_trust = not trusted_before
            if not info['paired'] or not info['bonded']:
                self.run(['btmgmt', 'bondable', 'on']); changed = True
                self.run(['bluetoothctl','--agent','NoInputNoOutput','--timeout','18','pair',address],
                         timeout=24, check=False)
                info = self.info(address)
                if not info or not info['paired'] or not info['bonded']:
                    raise RuntimeError('配对未保存，请让耳机重新进入配对模式后重试')
            paired = True   # 配对已经存下；后面通话麦克风没连上也保留信任，下次直接「连接并使用」
            return self.use_headset(address, info)
        finally:
            try:
                if scanner and scanner.poll() is None:
                    scanner.terminate(); scanner.wait(timeout=5)
            finally:
                if added_trust and not paired:
                    # 没配上就撤掉这次加的信任；尽力而为，出错不能盖住原来的异常
                    with contextlib.suppress(Exception):
                        self.run(['bluetoothctl', 'untrust', address], check=False)
                if changed and not bonded_before:
                    self.run(['btmgmt','bondable','off'])

    def use_headset(self, address, info):
        if not info['connected'] or not self.ready(address):
            self.run(['bluetoothctl','--timeout','10','connect',address], timeout=15, check=False)
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            info = self.info(address)
            if info and info['connected'] and self.ready(address): break
            time.sleep(.5)
        if not info or not info['connected'] or not self.ready(address):
            raise RuntimeError('耳机已配对，通话麦克风尚未连接；请取出佩戴后重试')
        self.configure(info)
        return self.status()


@contextlib.contextmanager
def operation_lock():
    import fcntl
    Path(LOCK).parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        value = os.fstat(fd)
        if not stat.S_ISREG(value.st_mode) or value.st_uid != 0 or value.st_mode & 0o022:
            raise RuntimeError('蓝牙操作锁状态无效')
        try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('蓝牙或调试操作正在进行，请稍后重试') from None
        yield
    finally: os.close(fd)


def main():
    code = 0
    try:
        if os.geteuid() != 0: raise RuntimeError('请通过系统小助手操作语音蓝牙')
        raw = sys.stdin.buffer.read(1025)
        if len(raw) > 1024: raise ValueError('请求过大')
        request = validate(json.loads(raw))
        def timeout(signum, frame): raise TimeoutError('语音蓝牙操作超时，请重试')
        signal.signal(signal.SIGALRM, timeout)
        signal.alarm(70)
        backend = Backend()
        if request['action'] == 'status': result = backend.status()
        else:
            with operation_lock():
                if request['action'] == 'scan': result = backend.scan()
                elif request['action'] in ('disconnect','forget'):
                    result = backend.disconnect(request['address'], forget=request['action'] == 'forget')
                else: result = backend.connect(request['address'])
        detail = {'exit':0, 'result':'ok', 'data':result}
    except Exception as error:
        code = 5
        detail = {'exit':code, 'result':'voice_bluetooth_failed', 'reason':str(error)[:240]}
    signal.alarm(0)
    print(json.dumps({'step':'done', 'detail':detail}, ensure_ascii=False), flush=True)
    return code


if __name__ == '__main__': sys.exit(main())
