"""Select a physical HAT input or a preconfigured Bluetooth HFP microphone."""
import json
from pathlib import Path
import re
import subprocess

from install import MicrophoneRoutes, MICROPHONE_SOURCES

BLUETOOTH_CONFIG = Path('/etc/microduck/bluetooth-microphone.json')
BLUETOOTH_PCM = 'microduck_bt_microphone'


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
                self.select('onboard')
                raise RuntimeError('蓝牙麦克风未就绪，当前已恢复板载输入：' + str(error)) from error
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

    def speech_threshold(self, default):
        # The near-mouth HFP signal has a much lower floor than the HAT analog
        # input. Preserve short/quiet words without adding another denoiser.
        return min(default, -46) if self.source == 'bluetooth' else default
