"""Bounded 48 kHz stereo pipe: selected raw mic left, RNNoise speech right."""
import ctypes
import os
from pathlib import Path
import subprocess

FRAME_SAMPLES = 480
FRAME_BYTES = FRAME_SAMPLES * 4
DEFAULT_LIBRARY = '/opt/microduck/resources/denoise/rnnoise-0.2/librnnoise.so'


def library_path():
    return os.environ.get('ECHO_RNNOISE_LIBRARY', DEFAULT_LIBRARY)


class Denoiser:
    def __init__(self, path):
        self.state = None
        self.lib = ctypes.CDLL(str(path))
        self.lib.rnnoise_get_frame_size.restype = ctypes.c_int
        self.lib.rnnoise_create.argtypes = [ctypes.c_void_p]
        self.lib.rnnoise_create.restype = ctypes.c_void_p
        self.lib.rnnoise_destroy.argtypes = [ctypes.c_void_p]
        self.lib.rnnoise_destroy.restype = None
        self.lib.rnnoise_process_frame.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float)]
        self.lib.rnnoise_process_frame.restype = ctypes.c_float
        if self.lib.rnnoise_get_frame_size() != FRAME_SAMPLES:
            raise ValueError('RNNoise requires 480-sample frames')
        self.state = self.lib.rnnoise_create(None)
        if not self.state:
            raise RuntimeError('RNNoise state allocation failed')
        self.input = (ctypes.c_float * FRAME_SAMPLES)()
        self.output = (ctypes.c_float * FRAME_SAMPLES)()

    def process(self, samples):
        if not self.state or len(samples) != FRAME_SAMPLES:
            raise ValueError('invalid RNNoise frame/state')
        for i, value in enumerate(samples):
            self.input[i] = value
        self.lib.rnnoise_process_frame(self.state, self.output, self.input)
        return self.output

    def close(self):
        if self.state:
            self.lib.rnnoise_destroy(self.state)
            self.state = None


def available(path=None):
    path = path or library_path()
    if not Path(path).is_file():
        return False
    try:
        processor = Denoiser(path)
        processor.close()
        return True
    except (OSError, ValueError, RuntimeError, AttributeError):
        return False


def native_command(channel):
    if channel not in (0, 1):
        raise ValueError('invalid microphone channel')
    library = Path(library_path())
    executable = library.with_name('rnnoise-stream')
    command = [str(executable), '--channel', str(channel)]
    if not (executable.is_file() and os.access(executable, os.X_OK)):
        return None
    # 在子进程里空跑一次（输入立刻结束）：库坏了只会让这次试跑失败，不会带崩语音服务
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return command if result.returncode == 0 else None
