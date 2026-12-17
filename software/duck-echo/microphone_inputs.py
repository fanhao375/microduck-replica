"""Select a physical HAT input or a preconfigured Bluetooth HFP microphone."""
import json
import logging
from pathlib import Path
import re
import subprocess

from install import MicrophoneRoutes, MICROPHONE_SOURCES

LOG = logging.getLogger('duck-echo')
BLUETOOTH_CONFIG = Path('/etc/microduck/bluetooth-microphone.json')
BLUETOOTH_PCM = 'microduck_bt_microphone'
BOOT_NOTICE = '蓝牙耳机未连接，已改用板载麦克风；耳机连回后，下次开启监听会自动换回'
DROPPED_NOTICE = '蓝牙耳机已断开，已改用板载麦克风继续收音；耳机连回后，下次开启监听会自动换回'
MISSING_NOTICE = '蓝牙耳机没有连上（可能在充电仓里），已改用板载麦克风；耳机连回后，下次开启监听会自动换回'


def bluetooth_ready(path=BLUETOOTH_CONFIG):
    try:
        with Path(path).open('rb') as stream:
            raw = stream.read(1025)
        if len(raw) > 1024:
            raise ValueError('configuration too large')
        value = json.loads(raw)
        if (not isinstance(value, dict) or set(value) != {'address', 'name'}
                or not isinstance(value['address'], str)
                or not re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}', value['address'])
                or not isinstance(value['name'], str) or not 1 <= len(value['name']) <= 80):
            raise ValueError('invalid Bluetooth microphone configuration')
    except (OSError, ValueError, UnicodeError, RecursionError) as error:
        raise RuntimeError('蓝牙麦克风尚未配置，请先配对耳机') from error
    suffix = '/dev_' + value['address'].replace(':', '_') + '/hfpag/source'
    try:
        result = subprocess.run(['bluealsa-cli', 'list-pcms'], check=True,
                                capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError('蓝牙录音服务不可用，请检查耳机连接') from error
    paths = [line.strip() for line in result.stdout.splitlines()]
    if not any(p.startswith('/org/bluealsa/') and p.endswith(suffix) for p in paths):
        raise RuntimeError('蓝牙耳机麦克风未连接，请先连接耳机后重试')
    return value


class InputRoutes:
    def __init__(self, analog, device, ready=bluetooth_ready):
        self.analog, self.device, self.ready = analog, device, ready
        self.path = analog.path
        self.source = None
        self.capture_device = device
        # True = the headset is the chosen input but is missing, so onboard is
        # used only until a later listening start finds the headset again.
        self.fallback = False
        self.notice = None

    @classmethod
    def for_capture(cls, device, channel):
        analog = MicrophoneRoutes.for_capture(device, channel)
        return cls(analog, device) if analog is not None else None

    def restore(self):
        try:
            with self.path.open('rb') as stream:
                raw = stream.read(257)
            if len(raw) > 256:
                raise ValueError('invalid saved microphone source')
            preference = json.loads(raw)
            if not isinstance(preference, dict) or set(preference) != {'source'}:
                raise ValueError('invalid saved microphone source')
            source = preference['source']
        except FileNotFoundError:
            source = 'onboard'
        if source == 'bluetooth':
            try:
                self.select(source)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                # A headset that is off at boot is expected, not an error. An
                # onboard failure here still propagates as a real route error.
                self.fall_back(BOOT_NOTICE)
                LOG.warning('Bluetooth microphone not ready at boot; using onboard until it returns: %s', error)
        else:
            # Preserve the existing analog restoration and mixer rollback contract.
            self.analog.restore()
            self.source = self.analog.source
            self.capture_device = self.device

    def select(self, source):
        if source not in MICROPHONE_SOURCES:
            raise ValueError('invalid microphone source')
        if source == 'bluetooth':
            self.ready()  # Validate before changing the active capture route.
            device = BLUETOOTH_PCM
        else:
            self.analog.select(source)
            device = self.device
        self.capture_device = device
        self.source = source
        # Any successful selection is a definite route; it ends a temporary fallback.
        self.fallback, self.notice = False, None

    def fall_back(self, notice):
        """Use onboard while the chosen headset is missing; the saved choice is untouched."""
        self.select('onboard')
        self.fallback, self.notice = True, notice
        return self

    def resume_bluetooth(self):
        """开始监听 / 自测前核对一次输入；路线变了回 self，没变回 None。

        - 临时用着板载（耳机之前不在）：耳机回来了就换回耳机
        - 选的是耳机、也没在临时用板载：耳机不在（放进充电仓、断开了）就立刻改用板载，
          不再先对一个不存在的耳机录 3 次、每次等 5 秒才放弃
        - 选的是模拟输入：什么都不查
        """
        if self.fallback:
            try:
                self.select('bluetooth')
            except Exception:
                return None
            return self
        if self.source != 'bluetooth':
            return None
        try:
            self.ready()
        except Exception:
            self.fall_back(MISSING_NOTICE)
            return self
        return None

    def speech_threshold(self, default):
        # The near-mouth HFP signal has a much lower floor than the HAT analog
        # input. Preserve short/quiet words without adding another denoiser.
        return min(default, -46) if self.source == 'bluetooth' else default
