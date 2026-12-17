"""蓝牙录音组件（BlueALSA）：经 root 小助手查状态、离线安装。

软件升级后中控自己装一次（auto_loop），「麦克风」页也有按钮。小助手那边已经装好就什么都不动。
「现在不合适」（更新中、鸭子在走、别的蓝牙操作）不算失败；真失败同一个软件版本最多自动试 3 次。
"""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import time

from . import helper

STATE_FILE = 'voice-components.json'
AUTO_MAX = 3
STATES = ('ready', 'stopped', 'missing')


class Busy(RuntimeError):
    """现在不合适装，晚点再试；系统没被动过。"""


class Failed(RuntimeError):
    pass


def request(body):
    install = body.get('action') == 'install'
    ok, result, detail = helper._call('voice-components', body, 240 if install else 15)
    reason = detail.get('reason') if isinstance(detail, dict) else None
    if not ok:
        if result == 'component_busy':
            raise Busy(reason or '现在不方便安装，稍后再试')
        if result == 'TimeoutExpired':
            raise Failed('等了 240 秒还没装完' if install else '读不到蓝牙录音组件状态（小助手没有响应）')
        raise Failed(reason or '蓝牙录音组件操作未完成：' + str(result))
    data = detail.get('data') if isinstance(detail, dict) else None
    if not isinstance(data, dict) or data.get('state') not in STATES:
        raise Failed('小助手没有回有效的组件状态，请更新控制器软件')
    return data


def helper_ready():
    """True / False = 小助手在 / 确定不在；None = 这次没问到（刚开机、刚升级完板子忙，sudo 超时），待会儿再问。"""
    if helper.available(): return True
    return False if helper._avail is not None else None


class VoiceComponents:
    def __init__(self, state_dir, version, log, *, call=None, available=None, busy=None, track=None, moving=None,
                 sleep=asyncio.sleep, first_wait=25., busy_wait=10., retry_busy=60., retry_failed=120.):
        self.path = Path(state_dir) / STATE_FILE if state_dir else None
        self.version, self.log, self.sleep = version, log, sleep
        self.call = call or (lambda body: request(body))
        self.available = available or helper_ready
        self.busy = busy or (lambda: False)
        self.moving = moving or (lambda: False)        # 中控自己就知道鸭子在走的时候，不去敲小助手
        self.track = track or (lambda task: None)      # 安装任务交给软件更新的就绪检查等
        self.first_wait, self.busy_wait = first_wait, busy_wait
        self.retry_busy, self.retry_failed = retry_busy, retry_failed
        self.state, self.error, self.waiting = 'unknown', None, None
        self._lock = asyncio.Lock()
        self._logged_wait = None
        self.failures = 0
        saved = self._load()
        if saved.get('version') == version:
            self.failures = saved.get('failures', 0)
            if self.failures: self.error = saved.get('error')
        self.auto = self.failures < AUTO_MAX

    def view(self):
        return {'state':self.state, 'error':self.error, 'waiting':self.waiting, 'auto':self.auto}

    def installing(self):
        return self.state == 'installing'

    def merge(self, component, available=None):
        """GET 用：小助手回的组件状态为底，叠上安装中 / 上次失败 / 在等什么 / 还会不会自动装。"""
        data = dict(component) if isinstance(component, dict) else {}
        if self.installing():
            data['state'] = 'installing'
        elif data.get('state') not in STATES:
            # 旧小助手没回 component：只能照 available 猜
            data['state'] = 'ready' if available else 'unknown'
        data.update(error=self.error, waiting=self.waiting, auto=self.auto)
        return data

    def _load(self):
        if self.path is None: return {}
        try:
            value = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError, RecursionError):
            return {}
        if (not isinstance(value, dict) or type(value.get('failures')) is not int
                or not isinstance(value.get('error'), (str, type(None)))):
            return {}
        return value

    def _save(self):
        if self.path is None: return
        text = json.dumps({'version':self.version, 'failures':self.failures, 'error':self.error}, ensure_ascii=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix='.voice-components-')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(text + '\n'); f.flush(); os.fsync(f.fileno())
            os.replace(name, self.path)
        except BaseException:
            Path(name).unlink(missing_ok=True)
            raise

    def start(self, by):
        """页面按钮：后台开始装，马上返回；已经在装就什么都不做。"""
        if self.installing(): return None
        self.state = 'installing'
        task = asyncio.create_task(self.install(by))
        self.track(task)
        return task

    async def install(self, by, auto=False):
        """回 'ok' / 'busy' / 'failed'；不抛异常（取消除外）。"""
        async with self._lock:
            self.state, self.waiting = 'installing', None
            who = '自动' if auto else f'{by} 点的'
            started = time.monotonic()
            try:
                data = await asyncio.to_thread(self.call, {'action':'install'})
            except Busy as e:
                self.state, self.waiting = 'unknown', str(e)
                if not auto or self._logged_wait != self.waiting:
                    self._logged_wait = self.waiting
                    self.log.info(f"蓝牙录音组件暂时没装（{who}）：{e}" + ('；条件满足后会自动安装' if auto else ''),
                                  cat="语音", step="voice-components install", dedup=False)
                return 'busy'
            except Exception as e:  # noqa: BLE001
                self.state, self.error = 'unknown', str(e) or type(e).__name__
                used = time.monotonic() - started
                extra = ''
                if auto:
                    self.failures += 1
                    self.auto = self.failures < AUTO_MAX
                    extra = f'；第 {self.failures} 次自动安装' + ('' if self.auto else '，不再自动试，可以在「麦克风」页点「重新安装」')
                    await asyncio.to_thread(self._save_quietly)
                self.log.warn(f"蓝牙录音组件没装上（{who}，用时 {used:.1f} 秒）：{self.error}{extra}",
                              cat="语音", step="voice-components install", raw=f"{type(e).__name__}: {e}", dedup=False)
                return 'failed'
            used = time.monotonic() - started
            self.state, self.error, self._logged_wait = data['state'], None, None
            if self.state == 'ready': self.auto = False
            if self.failures:
                self.failures = 0
                await asyncio.to_thread(self._save_quietly)
            if not data.get('changed', True):
                msg = f"蓝牙录音组件本来就装好了（{who}）"
            elif auto:
                msg = f"蓝牙录音组件已自动装好（用时 {used:.1f} 秒）"
            else:
                msg = f"蓝牙录音组件已装好（{who}，用时 {used:.1f} 秒）"
            self.log.info(msg, cat="语音", step="voice-components install", dedup=False)
            return 'ok'

    def _save_quietly(self):
        try:
            self._save()
        except OSError as e:
            self.log.warn("蓝牙录音组件的自动安装次数没存下", cat="语音", raw=f"{type(e).__name__}: {e}")

    async def auto_loop(self):
        """中控启动后在后台跑：没装好就装一次；不合适就等，失败隔一会儿再试，装好或试满就结束。"""
        try:
            for _ in range(4):
                found = await asyncio.to_thread(self.available)
                if found is not None: break
                await self.sleep(self.busy_wait)    # 没问到不等于没有：刚升级完正是板子最忙的时候
            if not found:
                self.auto = False           # 开发机 / 没有小助手：不报错、不刷日志
                return
            if not self.auto: return
            await self.sleep(self.first_wait)   # 让软件更新的健康检查先过
            while self.auto:
                if self.busy() or self._lock.locked():
                    await self.sleep(self.busy_wait)
                    continue
                if self.moving():
                    # 每问一次小助手都要起 sudo 和 python：鸭子走着的时候不添这个负担，停下再说
                    self.waiting = '鸭子正在走路，停下后再安装'
                    if self._logged_wait != self.waiting:
                        self._logged_wait = self.waiting
                        self.log.info("蓝牙录音组件暂时没装（自动）：鸭子正在走路；停下后会自动安装",
                                      cat="语音", step="voice-components install", dedup=False)
                    await self.sleep(self.busy_wait)
                    continue
                try:
                    status = await asyncio.to_thread(self.call, {'action':'status'})
                except Exception:  # noqa: BLE001 —— 读不到就直接装：小助手装之前自己会再看一遍，失败照样计数
                    status = None
                if status is not None and status['state'] == 'ready':
                    self.state, self.auto = 'ready', False
                    return
                if status is not None and status['state'] == 'stopped' and not status.get('managed'):
                    # 包是别人自己装的、没开耳机通话麦克风（比如拿鸭子当蓝牙音箱）：自动安装不改人家的设置，
                    # 留给「麦克风」页的按钮，由用户自己决定
                    self.state, self.auto = 'stopped', False
                    self.log.info("系统里已经有蓝牙录音组件，但不是按耳机麦克风配置的：不自动改动，可以在「麦克风」页手动启用",
                                  cat="语音", step="voice-components install", dedup=False)
                    return
                job = asyncio.create_task(self.install('自动', auto=True))
                self.track(job)
                outcome = await job
                if outcome == 'ok' or not self.auto: return
                await self.sleep(self.retry_busy if outcome == 'busy' else self.retry_failed)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self.auto = False
            self.log.warn("自动安装蓝牙录音组件的时候出错，不再自动安装", cat="语音", raw=f"{type(e).__name__}: {e}",
                          hint="不影响站和走；可以在「麦克风」页点「安装蓝牙录音组件」")
