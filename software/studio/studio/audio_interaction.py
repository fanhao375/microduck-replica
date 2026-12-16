"""Private audio-service status and small, policy-mediated rhythm intents."""
import copy
import json
import math
import random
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
    def __init__(self, snapshot, rng=None, linear_limit=.15, angular_limit=.5):
        self.snapshot = snapshot
        self.rng = rng or random.Random()
        # Keep constructor compatibility; body motion is disabled in music mode.
        self.sound_tag = None
        self.sound_count = 0
        self.sound_fast = None
        self.sound_last_emit = None
        self.sound_ready_at = 0.
        self.sound_beat = None
        self.sound_divisor = 1
        self.mouth_started = None
        self.mouth_duration = 0.
        self.moving = False
        self.source_active = False
        self.started = None
        self.last_time = None
        self.beats = 0.
        self.phrase_start = self.phrase_end = 0.
        self.head_kind = self.body_kind = self.mouth_kind = None

    def _choose_phrase(self, bpm, now):
        # Independent choices permit head-only, body-only and mixed phrases.
        def choose(options, previous):
            return self.rng.choice([v for v in options if v != previous])
        self.head_kind = choose(('nod', 'shake', 'tilt', 'circle', 'still'), self.head_kind)
        self.body_kind = 'still'
        self.mouth_kind = 'sound'
        self.variant = self.rng.choice((1, 2))
        self.sign = self.rng.choice((-1, 1))
        # One full head cycle per effective beat; cap at 3 Hz, using powers of 2.
        # This is command timing, not measured footfall control by the policy.
        self.divisor = 1
        while bpm / 60 / self.divisor > 3.:
            self.divisor *= 2
        self.phrase_start = math.floor(self.beats)
        period = 60*self.divisor/bpm
        self.half_duration = math.ceil((2.5 if self.variant == 1 else 3.)/period)*period
        self.body_start = now
        self.body_end = now+2*self.half_duration
        self.phrase_end = self.beats+2*self.half_duration*bpm/60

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
            self.mouth_started = None
            self.last_time = None
            self.sound_beat = None
            self.sound_last_emit = None
            self.sound_count = 0
            self.sound_fast = None
            if self.moving:
                self.moving = False
                return [('robot.head',dict(HEAD_ZERO)),
                        ('robot.mouth', {'open':0.})]
            return []
        if self.started is None:
            self.started = now
            self.beats = (now-beat)*bpm/60
            self._choose_phrase(bpm, now)
        elif self.last_time is not None:
            # Unwrapped clock: last_beat advances every beat, so using it directly
            # would reset a half-time or multi-beat movement before it finishes.
            self.beats += max(0., now-self.last_time)*bpm/60
            # Gently track detector phase without jumping at each new last_beat.
            error = ((now-beat)*bpm/60-self.beats+.5) % 1-.5
            self.beats += max(-.02, min(.02, error))
        self.last_time = now
        if now >= self.body_end:
            self._choose_phrase(bpm, now)
        self.moving = True
        fade = min(1.,max(0.,now-self.started))
        local = (self.beats-self.phrase_start)/self.divisor
        length = (self.phrase_end-self.phrase_start)/self.divisor
        # Fade through neutral at phrase boundaries, including mouth and velocity.
        envelope = math.sin(math.pi*min(1., local/length))**2
        amount = {'lively':1.,'mellow':.55,'sway':.75}.get(rhythm.get('feel'),.5)*fade*envelope
        phase = 2*math.pi*local
        sway, nod = math.sin(phase), math.cos(phase)
        limit = min(.32,max(0.,head_limit))
        heads = {'nod': (.12*nod, -.16*nod, 0., .04*sway),
                 'shake': (0., .06*nod, .32*sway, .06*sway),
                 'tilt': (.04*nod, 0., .14*sway, .18*sway),
                 'circle': (.08*nod, -.12*nod, .24*sway, .12*nod),
                 'still': (0., 0., 0., 0.)}
        gain = amount*(1. if self.variant == 1 else .7)
        head = {key:max(-limit,min(limit,value*gain*self.sign))
                for key,value in zip(HEAD_ZERO, heads[self.head_kind])}
        sounds = self._sound(now, bpm)
        mouth = self._mouth(now, mouth_percent)
        # Queue mouth and sound in the same sample; no random silent-mouth phrase.
        return [('robot.head',head), ('robot.mouth',{'open':mouth})]+sounds

    def _mouth(self, now, mouth_percent):
        if self.mouth_started is None:
            return 0.
        t = now-self.mouth_started
        if t < 0 or t >= self.mouth_duration:
            return 0.
        attack = min(1., t/.06)
        attack = .25+.75*attack*attack*(3-2*attack)
        release = min(1., (self.mouth_duration-t)/min(.15,self.mouth_duration*.35))
        release = release*release*(3-2*release)
        # Gentle articulation during long calls, closing fully between calls.
        articulation = .9+.1*math.cos(4*math.pi*t/self.mouth_duration)
        return min(.8,max(0.,mouth_percent/100))*attack*release*articulation

    def _sound(self, now, bpm):
        durations = {'chirp':.32, 'greet':.87, 'inquire':.61,
                     'coo':1.28, 'alarm':.30, 'peck':.24}
        beat = math.floor(self.beats+1e-8)
        previous = self.sound_beat
        self.sound_beat = beat
        fast = bpm > 150.
        if self.sound_fast != fast:
            self.sound_fast = fast
            self.sound_count = 0
            self.sound_divisor = self.rng.choice((2,4)) if fast else 1
        # No startup call, late-beat replay, or catch-up burst.
        if (previous is None or beat <= previous
                or (self.beats-beat)*60/bpm > .12 or now < self.sound_ready_at
                or (self.sound_last_emit is not None
                    and beat-self.sound_last_emit < self.sound_divisor)):
            return []
        quota = 2 if fast else 4
        if self.sound_count >= quota:
            self.sound_count = 0
        eligible = [tag for tag,duration in durations.items()
                    if duration+.06 <= self.sound_divisor*60/bpm]
        if self.sound_count == 0 or self.sound_tag not in eligible:
            # Short calls at full rate; longer calls only when they fit the interval.
            choices = [tag for tag in eligible if tag != self.sound_tag]
            self.sound_tag = self.rng.choice(choices or eligible)
            self.sound_count = 0
        self.mouth_started = now
        self.mouth_duration = durations[self.sound_tag]
        self.sound_ready_at = now+durations[self.sound_tag]+.06
        self.sound_last_emit = beat
        self.sound_count += 1
        if self.sound_count == quota:
            self.sound_divisor = self.rng.choice((2,4)) if fast else 1
            if fast and self.sound_divisor*60/bpm < durations[self.sound_tag]+.06:
                self.sound_divisor = 4
        return [('robot.sound', {'tag':self.sound_tag})]
