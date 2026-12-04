"""Call the fixed voice-headset helper; never invoke the gamepad pairing flow."""
import asyncio
import importlib.util
from pathlib import Path
import time

from . import helper

# 只读状态（bluetoothctl show/info、bluealsa-cli list-pcms、读 /etc/microduck 配置）不需要 root：
# 中控用户在 bluetooth 组里。按路径加载 root 小助手用的同一份实现，在中控进程里直接查，
# 省掉每次 sudo + 两个冷启动 Python（约 3 秒 → 约 0.1 秒）。查不了再退回小助手。
ROOT_SCRIPT = Path(__file__).resolve().parents[1] / 'deploy' / 'voice_bluetooth.py'
_local = None


def request(body, on_line=None):
    """on_line(obj)：小助手边跑边吐的进度行（搜索时每找到一副耳机一行 {'step':'found', 'detail':{...}}）。"""
    ok, result, detail = helper._call('voice-bluetooth', body, 15 if body.get('action') == 'status' else 110,
                                      on_line=on_line)
    if not ok:
        reason = detail.get('reason') if isinstance(detail, dict) else None
        raise RuntimeError(reason or '语音蓝牙操作未完成：' + str(result))
    data = detail.get('data') if isinstance(detail, dict) else None
    if not isinstance(data, dict):
        raise RuntimeError('语音蓝牙服务未返回有效状态，请更新控制器软件')
    return data


def _local_backend():
    global _local
    if _local is None:
        spec = importlib.util.spec_from_file_location('microduck_voice_bluetooth_local', ROOT_SCRIPT)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        _local = module.Backend()
    return _local


# 「停止搜索」的旗子：和小助手 deploy/voice_bluetooth.py 的 SCAN_STOP 是同一个文件。
# 搜索由小助手以 root 跑（拿着和手柄配对共用的 helper.lock），中控只能用这个文件让它提前收尾。
SCAN_STOP = Path('/run/microduck-studio/voice-scan.stop')


def scan(emit):
    """经小助手搜索；每找到一副耳机 emit(info) 一次（边搜边显示）。开始前清掉上次留下的停止旗子。"""
    clear_stop()
    def line(obj):
        if isinstance(obj, dict) and obj.get('step') == 'found' and isinstance(obj.get('detail'), dict):
            emit(obj['detail'])
    try:
        return request({'action':'scan'}, on_line=line)
    finally:
        clear_stop()


def stop_scan():
    """让正在进行的搜索在 1 秒内收尾（已经搜到的保留）。"""
    try:
        SCAN_STOP.parent.mkdir(parents=True, exist_ok=True)
        SCAN_STOP.touch()
    except OSError:
        pass                       # 停不了也没关系：搜索最多 16 秒自己结束


def clear_stop():
    try: SCAN_STOP.unlink()
    except FileNotFoundError: pass
    except OSError: pass


def status():
    """只读状态：先在本进程查，失败（缺命令、没权限、文件不在）再走 root 小助手。"""
    try:
        data = _local_backend().status()
        if isinstance(data, dict): return data
    except Exception:
        pass
    return request({'action':'status'})


class StatusCache:
    """GET 用：同一时间只查一次，并发请求共用结果；ttl 秒内直接回上次结果。
    蓝牙操作结束时 invalidate()：正在进行的旧查询结果作废，不会写回缓存。"""

    ttl = 3.0

    def __init__(self, read=status, ttl=None, clock=time.monotonic):
        self.read, self.clock = read, clock
        if ttl is not None: self.ttl = ttl
        self._lock = asyncio.Lock()
        self._value, self._at, self._generation = None, 0.0, 0

    def _fresh(self):
        return self._value is not None and self.clock() - self._at < self.ttl

    async def get(self):
        if self._fresh(): return dict(self._value)
        async with self._lock:
            if self._fresh(): return dict(self._value)
            generation = self._generation
            value = await asyncio.to_thread(self.read)
            if generation == self._generation:
                self._value, self._at = dict(value), self.clock()
            return dict(value)

    def invalidate(self):
        self._generation += 1
        self._value = None
