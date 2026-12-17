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
HFP = '0000111e-0000-1000-8000-00805f9b34fb'
# 没配对的耳机在搜索广播里常常只报名字和设备类别，不带（或只带一部分）服务 UUID；
# HFP 要等配对后的 SDP 才看得到。所以搜索时按「像耳机」列出，配对后再确认 HFP。
AUDIO_UUIDS = (HFP, '00001108-0000-1000-8000-00805f9b34fb',   # Headset (HSP)
               '0000110b-0000-1000-8000-00805f9b34fb')        # Audio Sink (A2DP)
AUDIO_ICONS = ('audio-headset', 'audio-headphones')
# Class of Device：主类别 0x04 = Audio/Video；次类别 1 头戴式耳机、2 免提、6 耳机
AUDIO_MINORS = (1, 2, 6)
SCAN_DEVICES = 120
# 搜索 16 秒；边搜边查，每找到一副耳机就马上报给页面（流式），搜满再结束
SCAN_SECONDS, SCAN_START_WAIT = 16, 4
CODEC_WAIT = 6      # 连上后等耳机谈好通话编码（AT+BCS）的时间
HEADSET_WAIT = 40   # 等耳机自己连过来（用户把耳机放回充电仓再取出）的时间，受连接总预算限制
CONNECT_BUDGET = 80 # 连接 / 配对整体用时上限（小助手 95 秒 SIGALRM 之内，留出收尾时间）
# 关掉 sniff（省电）：实测耳机进了 sniff 后，板子叫它退出常常没回音（LMP Response Timeout），通话声道建不起来。
# 开机时由 bluealsa 起来后设一次（这个 drop-in 由小助手写），连接耳机前小助手也设一次（含已有的连接）
NO_SNIFF = Path('/etc/systemd/system/bluealsa.service.d/60-microduck-no-sniff.conf')
# 不能只在 bluealsa 起来时设一次：实测（12-03 开机）那时 hci0 还没出现（No such device）；芯片每次重新初始化
# （例如手柄配对重启适配器）内核也会按芯片能力把默认策略写回带 SNIFF。所以随 bluealsa 起一个 root 小循环
# （在它的 cgroup 里、跟它一起停）：每 0.5 秒读一次 hciconfig（只读，不发蓝牙命令）——
#   - 把 ACL 收发计数写进 bt_link.COUNTERS，给小助手和语音服务判断「链路安静了没有」（语音服务的沙箱读不了 hci）；
#   - 每 10 秒看一次默认链路策略，带 SNIFF 就改成 RSWITCH。
NO_SNIFF_LOOP = (
    # bluealsa 服务是 UMask=0077：不改的话计数文件只有 root 能读，语音服务（radxa）读不到
    "umask 022; mkdir -p /run/microduck-bt; chmod 755 /run/microduck-bt; n=0; prev=; ch=0; "
    "while :; do "
    "c=$(/usr/bin/hciconfig hci0 2>/dev/null | sed -n 's/.*RX bytes:[0-9]* acl:\\([0-9]*\\).*/\\1/p;"
    "s/.*TX bytes:[0-9]* acl:\\([0-9]*\\).*/\\1/p' | tr '\\n' ' '); "
    "if [ -n \"$c\" ]; then read up _ < /proc/uptime; "
    "if [ \"$c\" != \"$prev\" ]; then prev=$c; ch=$up; fi; "
    "echo \"$up $c$ch\" > /run/microduck-bt/acl.tmp && mv -f /run/microduck-bt/acl.tmp /run/microduck-bt/acl; fi; "
    "n=$((n+1)); if [ $n -ge 20 ]; then n=0; "
    "if /usr/bin/hciconfig hci0 lp 2>/dev/null | grep -q SNIFF; then /usr/bin/hciconfig hci0 lp RSWITCH; fi; fi; "
    "sleep 0.5; done")
NO_SNIFF_TEXT = ('# Microduck：耳机链路不进 sniff（省电），否则通话声道常常叫不醒耳机、建不起来；\n'
                 '# 同时把 ACL 收发计数写到 /run/microduck-bt/acl，判断耳机刚连上后链路安静了没有。\n'
                 '# 后台每 0.5 秒读一次 hci0（不发蓝牙命令），每 10 秒查一次链路策略（开机晚到、芯片重新初始化都能补上）\n'
                 "[Service]\nExecStartPost=-+/bin/sh -c '" + NO_SNIFF_LOOP.replace("'", "'\\''") + " >/dev/null 2>&1 &'\n")
# 「停止搜索」：中控（radxa）在自己的运行目录里放这个文件，搜索循环每秒看一次。
# 搜索仍由小助手以 root 跑、拿着和手柄配对共用的 helper.lock——不能绕开那把锁（手柄配对会重启蓝牙适配器）。
SCAN_STOP = '/run/microduck-studio/voice-scan.stop'
# 蓝牙芯片固件：板子主动连接耳机会不会让芯片崩溃，取决于加载的蓝牙补丁版本。
# 实测（btmon）：2023-11 的补丁（armbian-firmware 26.2.x 自带）板子主动连 2/2 崩溃（Vendor 事件 57 00…33 8a 09 00）；
# 2025-08-01 的补丁（Armbian master / Radxa SDK 5.0，git a26f071）起初 2/2 正常，但 12-03 16:56 复现了同样的崩溃：
# 板子发起连接后 3 秒，芯片不再上报发出去的 ACL 包（没有 Number of Completed Packets），耳机不回 +BCS，
# 断开时的 Read Clock Offset 换来同一个 Vendor 事件，Disconnect 命令超时，只能重启。所以新固件也不让板子主动连。
# 两个固件都会崩，所以现在只等耳机自己连过来（耳机发起的连接实测没出过问题）。保留按补丁日期放开的开关，
# 以后真有能主动连的固件再改 SAFE_DIAL_FROM。
# 驱动开机时把版本打进内核日志：「aicbsp: bt patch version: - Aug 01 2025 11:05:26 - git a26f071」。
BT_PATCH = re.compile(r'bt patch version: *-? *([A-Z][a-z]{2}) +(\d{1,2}) +(\d{4})')
MONTHS = {m:i for i, m in enumerate(('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'), 1)}
SAFE_DIAL_FROM = None               # 板子可以主动连接耳机的补丁日期；None = 哪个固件都不行（见上）
CHIP_WEDGED = ('鸭子的蓝牙芯片停止响应了（连接耳机、协商通话编码时卡住）。放回充电仓或重试都没用，'
               '只能重启鸭子：先停止动作并卸力，再点本页的「重启鸭子」')
# 「重启鸭子」：蓝牙芯片卡死后唯一可靠的恢复办法。实测（12-03）只重新挂接蓝牙串口、重载芯片驱动都救不回来
# （芯片断电后 SDIO 认不出它，Wi-Fi 也跟着没了），所以只做整机重启。


def validate(value):
    if not isinstance(value, dict) or not isinstance(value.get('action'), str):
        raise ValueError('请选择语音蓝牙操作')
    action = value['action']
    keys = {'action', 'address'} if action in ('pair', 'connect', 'disconnect', 'forget') else {'action'}
    if action not in ('status', 'scan', 'pair', 'connect', 'disconnect', 'forget', 'reboot') or set(value) != keys:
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


def bt_link():
    """链路安静判断（同目录 bt_link.py）；-I 隔离模式下脚本目录不在 sys.path 里，按路径加载。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location('microduck_bt_link', Path(__file__).resolve().parent / 'bt_link.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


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


def looks_like_audio(out, field):
    """搜索阶段的耳机判断：音频类 UUID、图标或 Class of Device 任一命中即可。"""
    lower = out.lower()
    if any(uuid in lower for uuid in AUDIO_UUIDS): return True
    if field('Icon') in AUDIO_ICONS: return True
    try: value = int(field('Class'), 16)
    except ValueError: return False
    return (value >> 8) & 0x1f == 0x04 and (value >> 2) & 0x3f in AUDIO_MINORS


def seen_devices(text):
    """bluetoothctl scan 的输出里这次搜索收到的设备：[(地址, 名字)]，按第一次出现的顺序。
    只看「开始搜索」之后的行：有的 bluetoothctl 一连上就把缓存里的旧设备都打印成 [NEW]。"""
    marker = re.search(r'Discovery started|Discovering: yes', text)
    text = text[marker.end():] if marker else ''
    names = {}
    for kind, address, rest in re.findall(r'\[(NEW|CHG)\] Device ((?:[0-9A-F]{2}:){5}[0-9A-F]{2}) ?(.*)', text):
        if address not in names: names[address] = ''
        if kind == 'NEW' and rest and not names[address]: names[address] = rest.strip()
    return list(names.items())


def stop_scanner(proc):
    if proc.poll() is None:
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()


def unnamed(name, address):
    # BlueZ 给没广播名字的设备用地址当名字（XX-XX-...）；这类多是 BLE 信标，排到最后再查
    return name.replace('-', ':').upper() == address


class Scanner:
    """后台跑 bluetoothctl scan，边搜边把输出攒起来（看搜索到底开没开始）。"""
    def __init__(self, seconds):
        self.proc = subprocess.Popen(['bluetoothctl', '--timeout', str(seconds), 'scan', 'on'],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        self.text = ''

    def poll(self):
        import select
        while self.proc.stdout is not None:
            ready, _, _ = select.select([self.proc.stdout], [], [], 0)
            if not ready: break
            chunk = os.read(self.proc.stdout.fileno(), 4096)
            if not chunk: break
            self.text += ANSI.sub('', chunk.decode('utf-8', 'replace'))
        return self.text

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait()


class Backend:
    def __init__(self, emit=None):
        self.marks, self._mark_at = [], time.monotonic()
        self.emit = emit          # emit(step, address)：进度行（见 say）

    def mark(self, step):
        """记一步用了多久，结果里带回去写进日志：配对为什么要 40 秒得看得出来。"""
        now = time.monotonic()
        self.marks.append('%s %.1f 秒' % (step, now - self._mark_at)); self._mark_at = now

    def timings(self):
        return ' · '.join(self.marks)

    def scanner(self, seconds):
        return Scanner(seconds)

    def run(self, argv, timeout=6, check=True):
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise RuntimeError('蓝牙命令没有响应（%s），请稍后重试' % argv[0]) from error
        except TimeoutError:
            raise                      # 小助手整体超时（SIGALRM）：TimeoutError 也是 OSError，不能报成「缺少命令」
        except OSError as error:
            raise RuntimeError('系统缺少蓝牙命令 %s' % argv[0]) from error
        out = ANSI.sub('', p.stdout or '')
        if check and p.returncode:
            raise RuntimeError(('蓝牙操作失败：' + (out or p.stderr or str(p.returncode)).strip())[:240])
        return out

    def info(self, address):
        out = self.run(['bluetoothctl', 'info', address], check=False)
        # 设备不在时 bluetoothctl 回「Device XX not available」，也是 Device 开头：要看到属性行才算有这台设备
        if not out.startswith('Device ' + address) or not re.search(r'^\s*Paired: ', out, re.M): return None
        def field(name):
            match = re.search(r'^\s*' + re.escape(name) + r': (.+)$', out, re.M)
            return match[1].strip() if match else ''
        headset = HFP in out.lower()
        return {'address':address, 'name':(field('Name') or field('Alias') or address)[:80],
                'paired':field('Paired') == 'yes', 'bonded':field('Bonded') == 'yes',
                'connected':field('Connected') == 'yes', 'trusted':field('Trusted') == 'yes',
                'headset':headset, 'audio':headset or looks_like_audio(out, field),
                # 刚被搜到的设备，类别 / 图标 / 服务可能还没报上来：这时「不像耳机」只是还不知道
                'known':headset or bool(field('Class') or field('Icon') or re.search(r'^\s*UUID: ', out, re.M)),
                # 只有这次搜索真的收到它的广播才有 RSSI；缓存里过时的设备没有
                'rssi':int(re.search(r'\((-?\d+)\)', field('RSSI'))[1]) if re.search(r'\((-?\d+)\)', field('RSSI')) else None}

    def links(self):
        """内核里现有的蓝牙连接（地址大写）。hcitool con 不需要 root。"""
        try: out = self.run(['hcitool', 'con'], check=False)
        except RuntimeError: return set()          # hcitool 已经过时，没装就当查不到，别让「忘记」失败
        return set(re.findall(r'(?:ACL|LE|e?SCO) ((?:[0-9A-F]{2}:){5}[0-9A-F]{2})', out.upper()))

    def stuck_this_boot(self):
        """这次开机以来内核报过 HCI 命令超时：芯片卡死过（实测只有重启能恢复），页面据此提示「重启鸭子」。
        只读内核日志，不发蓝牙命令（状态每几秒查一次）。"""
        try: out = self.run(['journalctl', '-k', '-b', '--no-pager', '-q', '--grep', 'tx timeout'], timeout=8, check=False)
        except RuntimeError: return False
        return 'tx timeout' in out

    def reboot(self):
        """整机重启（logind 正常关机）。鸭子得先停下、卸力；几秒后才重启，先让结果回到页面。"""
        self.idle()
        self.run(['systemd-run', '--on-active=5', '--unit=microduck-voice-bt-reboot', '--quiet',
                  '/usr/bin/systemctl', 'reboot'], timeout=20)
        # 带上完整状态（页面拿它整个替换蓝牙状态）；状态只问 bluetoothd / bluealsa、读日志，芯片卡死时也答得出来
        return {**self.status(), 'rebooting':True}

    def chip_stuck(self):
        """最近 3 分钟内核报过 HCI 命令超时：蓝牙芯片没在回应命令，只能重启恢复。"""
        out = self.run(['journalctl', '-k', '--since', '-3 min', '--no-pager', '-q'], check=False)
        return 'tx timeout' in out

    def chip_alive(self, address):
        """现在问一下芯片：读一次到耳机这条连接的信号强度（hcitool rssi，不需要 root）。
        True = 芯片回话了；False = 命令超时（芯片卡死）；None = 判断不了（没装 hcitool、连接已经没了……）。
        只看内核日志不够：芯片卡死后如果没人发命令，内核一条超时也不会报。
        实测（2026-12-02 15:04）：芯片卡死时 hcitool rssi 回「Connection timed out」，计数器全停。"""
        try:
            p = subprocess.run(['hcitool', 'rssi', address], capture_output=True, text=True, timeout=5)
        except subprocess.TimeoutExpired:
            return False
        except TimeoutError:
            raise
        except OSError:
            return None
        text = ((p.stdout or '') + (p.stderr or '')).lower()
        if 'rssi return value' in text: return True
        if 'timed out' in text: return False
        return None

    def _stuck_hint(self):
        saved = saved_headset()
        known = {d['address'] for d in (saved,) if d}
        stuck = [a for a in self.links() if a not in known and self.info(a) is None]
        return '（芯片里还卡着到 %s 的旧连接）' % '、'.join(sorted(stuck)) if stuck else ''

    def ready(self, address):
        suffix = '/dev_' + address.replace(':', '_') + '/hfpag/source'
        out = self.run(['bluealsa-cli', 'list-pcms'], check=False)
        return any(p.startswith('/org/bluealsa/') and p.endswith(suffix) for p in out.splitlines())

    def paired_headsets(self):
        """BlueZ 里已经配对的耳机（不靠搜索）：像手机的「我的设备」。
        例如配对成功、但最后试开通话声道失败时，配对留着、却没写「已保存的耳机」——不列出来用户就找不到它。"""
        out = self.run(['bluetoothctl', 'devices', 'Paired'], check=False)
        rows = []
        for address in re.findall(r'^Device ((?:[0-9A-F]{2}:){5}[0-9A-F]{2})', out, re.M)[:20]:
            info = self.info(address)
            if info and info['audio'] and info['paired']:
                rows.append({**info, 'microphone_ready':info['connected'] and self.ready(address)})
        return rows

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
                'powered':bool(re.search(r'Powered: yes', show)), 'configured':configured,
                'paired':self.paired_headsets(), 'chip_stuck':self.stuck_this_boot()}

    def disconnect(self, address, forget=False):
        saved = saved_headset()
        selected = bool(saved and saved['address'] == address)
        info = self.info(address)
        if not selected and (not info or not info['audio']):
            raise RuntimeError('只能断开或忘记已识别的语音耳机')
        if forget:
            if info:
                # 链路卡住时 remove 要等内核把连接踢掉，6 秒不够；成没成看下面的复查，不看命令本身
                self.run(['bluetoothctl','remove',address], timeout=20, check=False)
                current = self.info(address)
                if current and (current['paired'] or current['bonded'] or current['connected']):
                    raise RuntimeError('耳机配对尚未移除，请重试')
            if selected:
                ALSA.unlink(missing_ok=True)
                CONFIG.unlink(missing_ok=True)
            if address in self.links():
                # 配对删了，但芯片没回应断开命令时，内核里还留着一条到耳机的死连接：搜索和重新配对多半会失败
                return {**self.status(), 'warning':'耳机已忘记，但蓝牙芯片里还卡着一条到它的旧连接，'
                        '现在搜索和重新配对多半会失败。请先重启鸭子，再搜索配对'}
        elif info and info['connected']:
            try: self.run(['bluetoothctl','disconnect',address], timeout=15, check=False)
            except RuntimeError: pass       # 实测（12-02 17:41）：命令 15 秒没返回，耳机其实已经断开——以下面的复查为准
            deadline = time.monotonic() + 8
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

    def scan(self, emit=None, stop=None):
        """emit(info)：每找到一副耳机马上调用一次（页面边搜边显示）。
        stop()：返回 True 就提前结束（用户点了「停止搜索」或要去连接已经搜到的耳机）。
        「停止」和 16 秒上限在逐台查询的循环里也会检查，不会因为附近设备多而拖很久。"""
        self.marks, self._mark_at = [], time.monotonic()
        self.idle()
        if not shutil.which('bluealsa-cli'):
            raise RuntimeError('蓝牙录音组件还没装好，请先在「麦克风」页安装')
        self.run(['bluetoothctl', 'power', 'on'])
        scanner = self.scanner(SCAN_SECONDS)
        rows, checked, started_at = [], set(), time.monotonic()
        def over():
            return time.monotonic() - started_at >= SCAN_SECONDS or (stop is not None and stop())
        try:
            while not over():
                time.sleep(1)
                text = scanner.poll()
                if 'InProgress' in text:
                    # 实测：芯片卡住（内核 command tx timeout）时 BlueZ 也回 InProgress，并不是真有别的搜索
                    if self.chip_stuck():
                        raise RuntimeError('蓝牙芯片没有响应（内核报命令超时），搜索启动不了。请重启鸭子后再搜索')
                    raise RuntimeError('另一个蓝牙搜索正在进行（可能是手柄配对），等它结束后再搜索')
                if not re.search(r'Discovery started|Discovering: yes', text):
                    # 芯片卡住时只回 SetDiscoveryFilter success，根本没开始搜：别装作搜完了没找到
                    if time.monotonic() - started_at >= SCAN_START_WAIT:
                        if self.chip_stuck():
                            raise RuntimeError('蓝牙芯片没有响应（内核报命令超时），搜索启动不了。请重启鸭子后再搜索')
                        raise RuntimeError('蓝牙搜索没有启动，蓝牙芯片可能卡住了。请重启鸭子后再搜索' + self._stuck_hint())
                    continue
                # 只看这次搜索真正收到的设备（bluetoothctl 输出里的 [NEW]/[CHG] Device 行）：
                # 设备缓存里还有很多早就不在附近的旧设备，不能当成「搜到了」
                found = seen_devices(text)
                # 有名字的先查：耳机配对模式下一定会广播名字，周围大量匿名 BLE 设备不能把它挤出时间
                found.sort(key=lambda item: unnamed(item[1], item[0]))
                for address, _ in found:
                    if over(): break
                    if address in checked or len(checked) >= SCAN_DEVICES: continue
                    info = self.info(address)
                    if info is None: continue
                    checked.add(address)
                    if info['audio']:
                        rows.append(info)
                        if emit is not None: emit(info)
        finally:
            scanner.stop()
        self.mark('搜索（%d 台里找到 %d 副耳机%s）' % (len(checked), len(rows), '，已停止' if stop and stop() else ''))
        return {**self.status(), 'devices':rows, 'timings':self.timings()}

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

    # ---- 连接：所有步骤共用一个时间预算 ----
    # 小助手整体 95 秒（SIGALRM），收尾（撤信任、还原 bondable）还要几秒，所以连接本身最多 80 秒；
    # 每一步的超时都按剩余时间截短，时间不够就明确报超时，而不是让 SIGALRM 打断在某个命令中间。

    def begin(self, budget):
        self.marks, self._mark_at = [], time.monotonic()
        self.deadline = time.monotonic() + budget

    def left(self, step):
        remaining = getattr(self, 'deadline', time.monotonic() + step) - time.monotonic()
        if remaining < 2:
            raise RuntimeError('连接用时太长，已停止。请确认耳机已经取出、就在鸭子旁边，再点「连接并使用」')
        return min(step, remaining)

    def wait_until(self, step, check, interval=.5):
        """最多等 step 秒（受总预算限制），check() 为真就返回它的值；超时返回最后一次的值。"""
        deadline = time.monotonic() + self.left(step)
        value = check()
        while not value and time.monotonic() < deadline:
            time.sleep(interval)
            value = check()
        return value

    def connect(self, address):
        if not shutil.which('bluealsa-cli'):
            raise RuntimeError('蓝牙录音组件还没装好，请先在「麦克风」页安装')
        self.begin(CONNECT_BUDGET)
        self.keep_active(address)
        info = self.info(address)
        if info and info['headset'] and info['paired'] and info['bonded']:
            # 已配对的耳机直接连，不用搜索、不用再配对
            return self.use_headset(address, info)
        self.idle()
        scanner = None; changed = added_trust = paired = new_pairing = False
        settings = self.run(['btmgmt', 'info'], timeout=self.left(6))
        current = next((s for s in settings.splitlines() if 'current settings:' in s), '')
        bonded_before = 'bondable' in current.split(':', 1)[-1].split()
        try:
            info = self.info(address)
            if info is None:
                # 耳机不在设备缓存里（搜到后太久没点）：短暂再搜一下。和页面的搜索一样，要确认搜索真的开始了
                scanner = self.scanner(int(self.left(12)) + 2)
                def found():
                    text = scanner.poll()
                    if 'InProgress' in text or not re.search(r'Discovery started|Discovering: yes', text):
                        return None
                    return self.info(address)
                info = self.wait_until(12, found)
                text = scanner.poll()
                if not info and not re.search(r'Discovery started|Discovering: yes', text):
                    stop_scanner(scanner.proc); scanner = None
                    if self.chip_stuck():
                        raise RuntimeError('蓝牙芯片没有响应（内核报命令超时），请重启鸭子后再配对')
                    raise RuntimeError('蓝牙搜索没有启动，找不到耳机。请稍后重试，反复出现就重启鸭子')
            if scanner is not None:
                # 找到就马上停搜：搜索占着射频，边搜边配对 / 建通话声道会超时，还会把芯片拖进卡死状态
                # （2026-12-02 13:25 实测：配对时后台 35 秒搜索没停，通话声道超时，随后芯片不再回应命令）
                stop_scanner(scanner.proc); scanner = None
            if not info: raise RuntimeError('没有找到耳机，请重新进入配对模式并搜索')
            self.mark('找到耳机')
            if not info['known']:
                info = self.wait_until(5, lambda: (lambda i: i if i and i['known'] else None)(self.info(address))) or info
            if info['known'] and not info['audio']: raise RuntimeError('此设备不是蓝牙耳机')
            trusted_before = info['trusted']
            self.run(['bluetoothctl', 'trust', address], timeout=self.left(6)); added_trust = not trusted_before
            if not info['paired'] or not info['bonded']:
                self.run(['btmgmt', 'bondable', 'on'], timeout=self.left(6)); changed = True
                wait = int(self.left(24)) - 4
                if wait < 6: raise RuntimeError('连接用时太长，已停止。请让耳机重新进入配对模式后重试')
                self.run(['bluetoothctl', '--agent', 'NoInputNoOutput', '--timeout', str(wait), 'pair', address],
                         timeout=wait + 4, check=False)
                info = self.info(address)
                if not info or not info['paired'] or not info['bonded']:
                    raise RuntimeError('配对未保存，请让耳机重新进入配对模式后重试')
                new_pairing = True
                self.mark('配对')
            # 搜索时多半只看得到「像耳机」，HFP 要等配对后的服务查询；稍等一下再确认
            if not info['headset']:
                info = self.wait_until(4, lambda: (lambda i: i if i and i['headset'] else None)(self.info(address))) or info
            if not info['headset']:
                if new_pairing:
                    with contextlib.suppress(Exception):
                        self.run(['bluetoothctl', 'remove', address], check=False)
                raise RuntimeError('此耳机没有 HFP 通话麦克风服务，不能用作语音麦克风')
            paired = True   # 配对已经存下；后面通话麦克风没连上也保留，耳机出现在「已配对的耳机」里，可直接再连
            self.mark('确认通话服务')
            if self.can_dial():
                # 能主动连时（can_dial，目前关着）：板子这条连接可以留着，接着就用（等链路安静、试开、存下），不用用户再动耳机
                return self.use_headset(address, self.info(address) or info)
            self.hand_back(address)
            self.mark('断开配对用的连接')
            # 配对到这里就结束：等耳机自己连回来由页面紧接着发的「连接」做，那边有完整的时间预算
            # （实测 12-02 18:30：配对和等耳机挤在一个预算里，耳机晚 4 秒连上就超时了）
            return {**self.status(), 'paired_only':True, 'timings':self.timings()}
        finally:
            # 收尾都尽力而为：出错不能盖住原来的异常（例如芯片卡住时 btmgmt 也会超时）
            if scanner is not None:
                with contextlib.suppress(Exception): stop_scanner(scanner.proc)
            if added_trust and not paired:
                with contextlib.suppress(Exception):
                    self.run(['bluetoothctl', 'untrust', address], check=False)
            if changed and not bonded_before:
                with contextlib.suppress(Exception):
                    self.run(['btmgmt', 'bondable', 'off'])

    def use_headset(self, address, info):
        """让已配对的耳机当麦克风：连上（或等它连上）、等链路安静、试开通话声道、存下来。
        目前：板子不主动连——实测板子发起的连接会让芯片固件崩溃（新旧固件都会），只等耳机自己连过来。
        can_dial 打开时：板子先主动连，连不上（耳机在充电仓里）再请用户把耳机取出。"""
        def linked():
            current = self.info(address)
            return current if current and current['connected'] and self.ready(address) else None
        current = linked()
        fresh = current is None                # 这次才连上的：要等链路安静
        if current is None and self.can_dial() and self.dial(address):
            self.mark('板子连上耳机')
            current = self.wait_until(6, linked)
        if current is None:
            # 等耳机自己连过来：页面收到 waiting 就提示「放回充电仓再取出」
            self.say('waiting', address)
            current = self.wait_until(HEADSET_WAIT, linked)
            if current is None:
                now = self.info(address)
                if now and now['connected'] and self.wedged(address): raise RuntimeError(CHIP_WEDGED)
                raise RuntimeError('没等到耳机连过来。请把两只耳机放回充电仓、合盖 5 秒，再取出戴上，'
                                   '然后点「连接并使用」。耳机如果在提示「配对中」，说明它已经不认这次的配对：'
                                   '点「忘记」，再搜索并重新配对')
            self.say('linked', address)
        if fresh:
            self.settle(address)
            current = linked() or current
        info = current
        self.mark('耳机连上')
        result = self.probe(address)
        self.mark('试开通话声道')
        if result == 'discovering':
            raise RuntimeError('蓝牙正在搜索设备，通话声道没法建立。等搜索结束（或停止搜索）后再点「连接并使用」')
        if result in ('codec', False) and self.wedged(address):
            # 芯片卡死：计数器全停、改选编码也没回音；这时再让板子断开，内核报命令超时，bluealsa 也跟着卡死。
            # 所以不断开、不重试，直接请用户重启（放回充电仓也没用：芯片不上报断线）
            raise RuntimeError(CHIP_WEDGED)
        if result == 'codec':
            # 芯片还活着、耳机就是没回话：让耳机自己重新连一次（板子不能主动重连，见上）
            raise RuntimeError('耳机连上了，但没谈好通话编码（耳机没有回应）。请把耳机放回充电仓、合盖 5 秒，'
                               '再取出戴上，然后点「连接并使用」')
        if result is False:
            # 实测：耳机摘下放着、进了省电状态时，芯片叫它醒来它不回（LMP Response Timeout），通话声道建不起来
            raise RuntimeError('耳机没有回应通话声道（可能摘下后进了省电状态）。请把耳机放回充电仓、合盖 5 秒，'
                               '再取出戴上，然后点「连接并使用」')
        self.configure(info)
        return {**self.status(), 'timings':self.timings()}

    def keep_active(self, address):
        """关掉 sniff：以后的连接（芯片默认策略）和现在这条（如果连着）都不进省电模式；开机时也生效（drop-in）。
        都是尽力而为：设不上不拦连接。"""
        with contextlib.suppress(Exception):
            current = NO_SNIFF.read_text(encoding='utf-8') if NO_SNIFF.exists() else None
            if current != NO_SNIFF_TEXT:
                atomic(NO_SNIFF, NO_SNIFF_TEXT)
                self.run(['systemctl', 'daemon-reload'], timeout=20, check=False)
        with contextlib.suppress(Exception):
            self.run(['hciconfig', 'hci0', 'lp', 'RSWITCH'], timeout=5, check=False)
        with contextlib.suppress(Exception):
            if address in self.links():
                self.run(['hcitool', 'lp', address, 'RSWITCH'], timeout=5, check=False)

    def bt_patch_date(self):
        """这次开机加载的蓝牙补丁构建日期 (年, 月, 日)；查不到回 None。读内核日志（radxa 在 systemd-journal 组、root 都能读）。"""
        if hasattr(self, '_patch_date'): return self._patch_date
        self._patch_date = None
        with contextlib.suppress(Exception):
            out = self.run(['journalctl', '-k', '-b', '--no-pager', '-q', '-o', 'cat'], timeout=8, check=False)
            found = BT_PATCH.findall(out)
            if found:
                month, day, year = found[-1]
                if month in MONTHS: self._patch_date = (int(year), MONTHS[month], int(day))
        return self._patch_date

    def can_dial(self):
        """板子能不能主动连接耳机。目前哪个固件都不行（SAFE_DIAL_FROM = None），只等耳机自己连过来。"""
        if SAFE_DIAL_FROM is None: return False
        date = self.bt_patch_date()
        return date is not None and date >= SAFE_DIAL_FROM

    def dial(self, address):
        """can_dial 打开时：板子主动连接已配对的耳机。连上回 True，没连上（耳机在充电仓里、关着）回 False。"""
        wait = int(self.left(15)) - 3
        if wait < 3: return False
        self.run(['bluetoothctl', '--timeout', str(wait), 'connect', address], timeout=wait + 3, check=False)
        return bool(self.wait_until(3, lambda: (lambda i: i and i['connected'])(self.info(address))))

    def settle(self, address):
        """耳机刚连上：等链路安静再开通话声道（见 bt_link），把等了多久、为什么开记进耗时日志。"""
        link = bt_link()
        remaining = getattr(self, 'deadline', time.monotonic() + 60) - time.monotonic()
        reason, waited = link.wait_quiet(max_wait=max(0.0, min(link.MAX_WAIT, remaining - 14)))   # 留 14 秒给试开
        self.quiet_reason = reason
        self.mark('等链路安静 %.1f 秒（%s）' % (waited, {'quiet':'安静了', 'busy':'一直忙，到上限', 'fallback':'读不到计数，固定等待',
                                     'stopped':'中止'}.get(reason, reason)))

    def say(self, step, address):
        """进度行：中控转给页面（等耳机连过来时提示用户放回充电仓再取出）。"""
        if self.emit is not None: self.emit(step, address)

    def wedged(self, address):
        """通话声道打不开 / 编码没谈好时，分清是芯片卡死（只能重启）还是耳机那边的问题。"""
        return self.chip_alive(address) is False or self.chip_stuck()

    def hand_back(self, address):
        """刚配对完：板子发起的这条连接立刻断开（留着它，芯片几秒后可能崩溃）；
        之后页面发「连接」，等耳机自己连回来。"""
        self.run(['bluetoothctl', 'disconnect', address], timeout=self.left(10), check=False)
        gone = self.wait_until(6, lambda: (lambda i: not i or not i['connected'])(self.info(address)))
        if not gone:
            if self.wedged(address): raise RuntimeError(CHIP_WEDGED)
            raise RuntimeError('耳机已配对，但配对用的连接断不开。请把耳机放回充电仓、合盖 5 秒，'
                               '再取出戴上，然后点「连接并使用」')

    def probe(self, address, wait=5.0):
        """真开一次耳机的通话录音声道（会建立 SCO），几秒内收到声音数据回 True；
        收不到回 False；没谈好编码回 'codec'；一直有搜索在跑回 'discovering'；
        声道被占用 / 工具不支持之类判断不了的情况回 None（不拦）。"""
        import select
        suffix = '/dev_' + address.replace(':', '_') + '/hfpag/source'
        out = self.run(['bluealsa-cli', 'list-pcms'], check=False)
        path = next((p for p in out.splitlines() if p.startswith('/org/bluealsa/') and p.endswith(suffix)), None)
        if path is None: return None
        # 搜索时建通话声道很容易超时、还可能把芯片拖进卡死：等搜索停（最多 3 秒），一直在搜就不建
        idle = self.wait_until(3, lambda: not re.search(r'Discovering: yes', self.run(['bluetoothctl', 'show'], check=False)))
        if not idle: return 'discovering'
        # 先看耳机有没有谈好通话编码：没谈好时打开必失败（HFP audio codec not selected），
        # 这是耳机那边僵住了，跟「声道打不开」是两回事，提示也不一样
        def codec():
            text = self.run(['bluealsa-cli', 'info', path], check=False)
            match = re.search(r'^Selected codec: *(\S*)', text, re.M)
            return 'old' if match is None else match[1]          # 老版本没有这一行：不管
        if not self.wait_until(CODEC_WAIT, codec): return 'codec'
        try:
            proc = subprocess.Popen(['bluealsa-cli', 'open', path], stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        except OSError:
            return None
        received = 0; deadline = time.monotonic() + self.left(wait)
        try:
            while received < 640 and time.monotonic() < deadline:
                ready, _, _ = select.select([proc.stdout], [], [], max(0.0, deadline - time.monotonic()))
                if not ready: break
                chunk = os.read(proc.stdout.fileno(), 4096)
                if not chunk: break                  # 进程退出了（打开失败）
                received += len(chunk)
        finally:
            if proc.poll() is None: proc.terminate()
            try: _, err = proc.communicate(timeout=3)
            except subprocess.TimeoutExpired: proc.kill(); _, err = proc.communicate()
        if received >= 640: return True
        if b'busy' in (err or b'').lower(): return None   # 别的程序正在用这个声道：说明能用，不拦
        return False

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
        signal.alarm(95)
        def progress(step, address):
            print(json.dumps({'step':step, 'detail':{'address':address}}, ensure_ascii=False), flush=True)
        backend = Backend(emit=progress)
        if request['action'] == 'status': result = backend.status()
        else:
            with operation_lock():
                if request['action'] == 'scan':
                    def found(info):
                        # 一行一副耳机，Studio 边收边转给页面；done 那一行照旧带完整结果
                        print(json.dumps({'step':'found', 'detail':info}, ensure_ascii=False), flush=True)
                    result = backend.scan(emit=found, stop=lambda: os.path.lexists(SCAN_STOP))
                elif request['action'] == 'reboot':
                    result = backend.reboot()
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
