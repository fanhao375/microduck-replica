"""Private audio-service status and small, policy-mediated rhythm intents."""
import copy
import json
import math
import os
from pathlib import Path
import socket
import tempfile
import threading
import time

HEAD_ZERO = {'neck_pitch': 0., 'head_pitch': 0., 'head_yaw': 0., 'head_roll': 0.}
MICROPHONE_SOURCES = ('onboard', 'external_j2', 'external_j9', 'external', 'both', 'bluetooth')
DENOISE_LEVELS = ('off', 'low', 'moderate', 'high', 'very-high')


def _number(value, lo, hi):
    if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError('invalid audio status number')
    return value


def _microphone_fields(value):
    source, level = value.get('microphone_source'), value.get('microphone_level_dbfs')
    if source is not None and source not in MICROPHONE_SOURCES:
        raise ValueError('invalid microphone source')
    if level is not None:
        _number(level, -96., 0.)
    listening, error = value.get('listening'), value.get('error')
    if type(listening) is not bool:
        raise ValueError('invalid listening state')
    if error is not None and (not isinstance(error, str) or len(error) > 240):
        raise ValueError('invalid audio error')
    if type(value.get('self_test', False)) is not bool:
        raise ValueError('invalid microphone self-test state')
    capture = value.get('capture_state','unknown')
    if capture not in ('off','starting','active','recovering','failed','unknown'):
        raise ValueError('invalid capture state')
    notice = value.get('notice')
    if notice is not None and (not isinstance(notice, str) or len(notice) > 240):
        raise ValueError('invalid microphone notice')
    if type(value.get('microphone_fallback', False)) is not bool:
        raise ValueError('invalid microphone fallback state')
    data = {'self_test': value.get('self_test', False), 'capture_state':capture,
            'microphone_source': source, 'microphone_level_dbfs': level if listening else None,
            'listening': listening, 'error': error}
    # 耳机掉线临时用板载（新版 duck-echo 才报）：有就原样带给页面，老版本没有这两项
    for name in ('notice', 'microphone_fallback'):
        if name in value:
            data[name] = value[name]
    return data


def validate_status(value):
    if not isinstance(value, dict) or set(value)-{'listening','music','rhythm','error','runtime_root','voice_ready','last',
                                                  'microphone_source','microphone_level_dbfs','echo','denoise','self_test','capture_state',
                                                  'notice','microphone_fallback'}:
        raise ValueError('invalid audio status fields')
    _microphone_fields(value)
    if 'echo' in value and type(value['echo']) is not bool:
        raise ValueError('invalid echo switch')
    if 'denoise' in value and value['denoise'] not in DENOISE_LEVELS:
        raise ValueError('invalid denoise level')
    if 'voice_ready' in value and type(value['voice_ready']) is not bool:
        raise ValueError('invalid voice readiness')
    if 'runtime_root' in value and (not isinstance(value['runtime_root'],str) or len(value['runtime_root'])>512):
        raise ValueError('invalid voice runtime')
    if type(value.get('music')) is not bool:
        raise ValueError('invalid audio switches')
    rhythm = value.get('rhythm')
    if not isinstance(rhythm, dict) or set(rhythm)-{'bpm','confidence','feel','last_beat','age','level'}:
        raise ValueError('invalid rhythm status')
    if rhythm.get('bpm') is not None:
        _number(rhythm['bpm'], 40, 220)
    _number(rhythm.get('confidence'), 0, 1)
    if rhythm.get('feel') not in ('unknown','lively','mellow','sway'):
        raise ValueError('invalid music feel')
    for name in ('last_beat','age','level'):
        if rhythm.get(name) is not None:
            _number(rhythm[name], 0, 1e12)
    # 「最近一次认出的指令」（新版 duck-echo 才有）。只带指令名、成没成、失败原因、
    # 多久之前、第几次：整句原话不落这里，所以校验也只放这几样
    last = value.get('last')
    if last is not None:
        if not isinstance(last, dict) or set(last)-{'command','accepted','age','seq','reason'}:
            raise ValueError('invalid voice result shape')
        command = last.get('command')
        if not isinstance(command, str) or not 0 < len(command) <= 32:
            raise ValueError('invalid voice command')
        accepted = last.get('accepted')
        if accepted is not None and type(accepted) is not bool:
            raise ValueError('invalid voice acceptance')
        reason = last.get('reason')
        if reason is not None and (not isinstance(reason, str) or len(reason) > 200):
            raise ValueError('invalid voice reason')
        _number(last.get('age'), 0, 1e9)
        if type(last.get('seq')) is not int or last['seq'] < 0:
            raise ValueError('invalid voice sequence')
    return copy.deepcopy(value)


def audio_request(message, path='/run/duck-echo/control.sock', timeout=.4):
    encoded = json.dumps(message,allow_nan=False,separators=(',',':')).encode()+b'\n'
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
        connection.settimeout(timeout)
        connection.connect(path)
        connection.sendall(encoded)
        data = bytearray()
        while b'\n' not in data:
            block = connection.recv(min(2048,8193-len(data)))
            if not block:
                raise ValueError('audio service closed response')
            data.extend(block)
            if len(data)>8192:
                raise ValueError('audio response too large')
        return json.loads(bytes(data).split(b'\n',1)[0])


def microphone_request(message):
    """Return only settings-page fields. A mode must be confirmed before saving it."""
    try:
        reply = audio_request(message, timeout=5. if message['method'] in ('microphone', 'self-test') else .4)
        if not isinstance(reply, dict):
            raise ValueError()
        if reply.get('ok') is not True:
            reason = reply.get('error')
            raise RuntimeError(reason[:240] if isinstance(reason, str) and reason else '语音服务未完成请求')
        status = reply.get('status')
        if not isinstance(status, dict):
            raise ValueError()
        if 'microphone_source' not in status:
            raise RuntimeError('当前语音服务未报告麦克风输入源，请更新控制器软件。')
        data = _microphone_fields(status)
        if message['method'] == 'microphone' and data['microphone_source'] != message['source']:
            raise RuntimeError(data['error'] or '语音服务未确认所选输入源，请查看当前状态。')
        return data
    except OSError:
        raise RuntimeError('连接不到语音服务，请检查 duck-echo。') from None
    except (ValueError, RecursionError, OverflowError):
        raise RuntimeError('语音服务返回的麦克风状态无效。') from None


def save_echo(path, on):
    """记下遥控页「复读」开关（duck-echo 开机时读 install.ECHO_FILE）。先写临时文件再换名。"""
    _save_small(path, {'echo': bool(on)})


def save_denoise(path, level):
    """记下遥控页「降噪」档位（duck-echo 开机时读 install.DENOISE_FILE）。"""
    if level not in DENOISE_LEVELS:
        raise ValueError('invalid denoise level')
    _save_small(path, {'level': level})


def _save_small(path, data):
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix='.voice-', delete=False,
                                     encoding='utf-8') as tmp:
        scratch = Path(tmp.name)
        try:
            json.dump(data, tmp)
            tmp.write('\n')
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            scratch.unlink(missing_ok=True)
            raise
    try:
        os.replace(scratch, path)
    finally:
        scratch.unlink(missing_ok=True)


class AudioClient:
    """Network operations are background/command work; snapshots only copy cache."""
    def __init__(self, request=audio_request, clock=time.monotonic, autostart=True, echo_path=None,
                 denoise_path=None):
        self.request,self.clock,self.autostart = request,clock,autostart
        self.echo_path, self.denoise_path = echo_path, denoise_path
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = None
        self.until = 0.
        self.cached = None
        self.at = None
        self.why = '语音服务尚未连接'

    def _call(self, message):
        try:
            result = self.request(message)
            if not isinstance(result,dict) or result.get('ok') is not True:
                raise ValueError('语音服务未完成操作')
            status = validate_status(result.get('status'))
            with self.lock:
                self.cached,self.at,self.why = status,self.clock(),None
            return copy.deepcopy(status)
        except (OSError,ValueError,TypeError):
            with self.lock:
                self.cached = self.at = None
                self.why = '连接不到语音服务，请检查 duck-echo'
            raise

    def set(self, **switches):
        if (not switches or set(switches)-{'listening','music','echo','denoise'}
                or any(type(v) is not bool for k, v in switches.items() if k != 'denoise')
                or switches.get('denoise', 'off') not in DENOISE_LEVELS):
            raise ValueError('监听、音乐和复读开关必须为布尔值，降噪是固定几档')
        status = self._call({'method':'set',**switches})
        if 'denoise' in switches:
            if status.get('denoise') != switches['denoise']:
                raise ValueError('语音服务没确认降噪档位（duck-echo 太旧？）')
            if self.denoise_path is not None:
                save_denoise(self.denoise_path, switches['denoise'])
        if 'echo' in switches:
            if status.get('echo') is not switches['echo']:
                raise ValueError('语音服务没确认复读开关（duck-echo 太旧？）')
            if self.echo_path is not None:
                save_echo(self.echo_path, switches['echo'])     # 存不下来抛 OSError：页面说「没完成」
        return status

    def snapshot(self):
        with self.lock:
            now = self.clock()
            self.until = now+5
            if self.autostart and not self.stop.is_set() and (self.thread is None or not self.thread.is_alive()):
                self.thread = threading.Thread(target=self._loop,name='audio-status',daemon=True)
                self.thread.start()
            if self.cached is None or self.at is None or now-self.at > .6:
                return {'available':False,'why':self.why or '语音状态超过600毫秒未更新'}
            result = copy.deepcopy(self.cached)
            result['available'] = True
            if result['rhythm'].get('age') is not None:
                result['rhythm']['age'] += max(0.,now-self.at)
            return result

    def _loop(self):
        try:
            while not self.stop.is_set():
                with self.lock:
                    if self.clock()>self.until:
                        return
                try:
                    self._call({'method':'status'})
                except (OSError,ValueError,TypeError):
                    pass
                self.stop.wait(.2)
        finally:
            with self.lock:
                self.thread = None

    def close(self):
        self.stop.set()
        with self.lock:
            thread = self.thread
        if thread is not None:
            thread.join(timeout=.8)


class MusicRhythm:
    """Same generator interface as Lively; the caller owns motion arbitration."""
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.moving = False
        self.source_active = False
        self.started = None

    def sample(self, now, head_limit, mouth_percent):
        state = self.snapshot()
        rhythm = state.get('rhythm') or {}
        bpm, beat = rhythm.get('bpm'), rhythm.get('last_beat')
        self.source_active = (state.get('available') is True and state.get('listening') is True
                              and state.get('music') is True and not state.get('error'))
        valid = (self.source_active and type(bpm) in (int,float) and math.isfinite(bpm) and 40 <= bpm <= 220
                 and type(beat) in (int,float) and math.isfinite(beat)
                 and 0 <= now-beat <= max(1.5,120/bpm)
                 and type(rhythm.get('age')) in (int,float) and 0 <= rhythm['age'] <= .5
                 and type(rhythm.get('confidence')) in (int,float) and .55 <= rhythm['confidence'] <= 1)
        if not valid:
            self.started = None
            if self.moving:
                self.moving = False
                return [('robot.head',dict(HEAD_ZERO)),('robot.pose',{'active':False})]
            return []
        if self.started is None:
            self.started = now
        self.moving = True
        fade = min(1.,max(0.,now-self.started))
        amount = {'lively':1.,'mellow':.55,'sway':.75}.get(rhythm.get('feel'),.5)*fade
        phase = 2*math.pi*(now-beat)*bpm/60
        sway, nod = math.sin(phase), math.cos(phase)
        limit = min(.18,max(0.,head_limit))
        head = {'neck_pitch':.06*amount*nod,'head_pitch':-.08*amount*nod,
                'head_yaw':limit*amount*sway,'head_roll':.06*amount*sway}
        head = {key:max(-limit,min(limit,value)) for key,value in head.items()}
        return [('robot.head',head),
                ('robot.pose',{'active':True,'roll':.025*amount*sway,
                               'pitch':.018*amount*nod,'z':.0015*amount*nod})]
