"""One continuous PCM source, bounded utterances, and cancellable echo dispatch."""
import logging
from collections import deque
import subprocess
import tempfile
import threading
import time
from voice_commands import updates_allowed,motion_lease,UpdateLocked

LOG = logging.getLogger('duck-echo')
RATE, FRAME_BYTES = 48000, 4
BLUETOOTH_PCM = 'microduck_bt_microphone'
BLUETOOTH_RETRY_DELAYS = (.5, 1., 2.)
# 开耳机通话声道前等链路安静（规则同 studio/deploy/bt_link.py，常数由 studio/tests/test_bt_link.py 核对一致）。
# 耳机刚连上时建 eSCO 要 1.4–5.3 秒，超过 bluealsa 的 5 秒就失败，芯片里还会留下没人接管的 eSCO，之后再开都被拒，
# 直到耳机断开整条链路——所以第一次就要开在链路安静的时候，失败了重试也救不回来。
# 链路忙不忙看 bluealsa 服务里 root 小循环写的 ACL 计数（这个服务的沙箱不让开蓝牙套接字，自己读不了）。
BT_LINK_COUNTERS = '/run/microduck-bt/acl'
BT_LINK_QUIET_SECONDS = 2.0
BT_LINK_STALE_SECONDS = 3.0
BT_LINK_FALLBACK_SECONDS = 15.0   # 小助手读不到计数时的固定等待；这里读不到就不等（不知道耳机连上多久了）
BT_LINK_MAX_WAIT = 15.0
STUCK_NOTICE = ('蓝牙耳机的通话声道卡住了（刚连上时建立太慢），已改用板载麦克风；'
                '请把耳机放回充电仓、合盖 5 秒再取出，下次开启监听会自动换回')


def bt_link_quiet_for(path=BT_LINK_COUNTERS):
    """链路已经安静了几秒；读不到（文件不在、格式不对、太久没更新）回 None。"""
    try:
        with open('/proc/uptime', 'rb') as stream:
            now = float(stream.read(64).split()[0])
        with open(path, 'rb') as stream:
            fields = stream.read(160).split()
        stamp, changed = float(fields[0]), float(fields[3])
        int(fields[1]), int(fields[2])
    except (OSError, ValueError, IndexError):
        return None
    if not 0 <= now - stamp <= BT_LINK_STALE_SECONDS or changed > stamp:
        return None
    return now - changed


def bt_link_wait(stop, quiet_for=bt_link_quiet_for, clock=time.monotonic, sleep=time.sleep):
    """等链路安静 BT_LINK_QUIET_SECONDS 秒（最多 BT_LINK_MAX_WAIT 秒）。读不到计数就不等。
    返回 (原因, 等了几秒)：'quiet' / 'busy' / 'unknown' / 'stopped'。"""
    start = clock()
    while True:
        if stop(): return 'stopped', clock() - start
        value = quiet_for()
        if value is None: return 'unknown', clock() - start
        if value >= BT_LINK_QUIET_SECONDS: return 'quiet', clock() - start
        if clock() - start >= BT_LINK_MAX_WAIT: return 'busy', clock() - start
        sleep(.25)


def bluetooth_stuck(message):
    """录音打不开是不是「通话声道建不起来」：超时（会留下孤儿 eSCO）或被拒（已经有孤儿了）。
    这两种重试都没用，只能让耳机断开整条链路。"""
    text = (message or '').lower()
    return 'timed out' in text or 'refused' in text
CAPTURE_STALL_SECONDS = 5.
DENOISE_LEVELS = ('low', 'moderate', 'high', 'very-high')


def denoise_command(channel, level):
    """arecord 的双声道原始流 → GStreamer webrtcdsp（降噪 + 高通 + 自动增益）。

    输出格式跟 arecord 一样（S16LE、48 kHz、双声道），但两个声道换了用途：
    左 = 选中麦克风的原始声音（听音乐看节拍用，降噪会把音乐当噪声压掉），
    右 = 同一路降噪后的声音（认口令、复读用）。所以开了降噪，说话认右声道、音乐认左声道。
    """
    if channel not in (0, 1) or level not in DENOISE_LEVELS + ('off',):
        raise ValueError('invalid denoise channel or level')
    if level == 'very-high':
        from rnnoise_filter import native_command
        command = native_command(channel)
        if command:
            LOG.info('microphone neural denoise engine=rnnoise rate=48000')
            return command
    pcm = 'audio/x-raw,format=S16LE,rate=48000,channels=1'
    # off：右声道也是原始声音，声道用途不变，遥控页随时切档不用改别处
    clean = '' if level == 'off' else (
        '! webrtcdsp echo-cancel=false high-pass-filter=true noise-suppression=true noise-suppression-level=%s '
        'gain-control=true compression-gain-db=15 target-level-dbfs=3 limiter=true ' % level)
    return ('gst-launch-1.0 -q fdsrc fd=0 blocksize=%d '
            '! rawaudioparse use-sink-caps=false format=pcm pcm-format=s16le sample-rate=48000 num-channels=2 '
            '! deinterleave name=d d.src_%d ! tee name=t '
            't. ! queue ! audioconvert ! %s ! i.sink_0 '
            't. ! queue ! audioconvert ! %s %s'
            '! audioconvert ! %s ! i.sink_1 '
            'interleave name=i ! audio/x-raw,format=S16LE,rate=48000,channels=2,layout=interleaved '
            '! fdsink fd=1 sync=false' % (round(RATE * .02) * FRAME_BYTES, channel, pcm, pcm, clean, pcm)).split()


def denoise_threshold(level):
    """不降噪时「有人说话」的最低门槛照旧 -42 dBFS；降噪后底噪低了，门槛跟实际底噪走。"""
    return -42 if level == 'off' else -60


def denoise_available():
    try:
        return subprocess.run(['gst-inspect-1.0', 'webrtcdsp'], capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class ToggleButton:
    def __init__(self, audio, initially_down=False):
        self.audio, self.down = audio, initially_down
        self._recording = False

    @property
    def recording(self):
        return getattr(self.audio, 'active', self._recording)

    def event(self, value, now=None):
        if value == 0:
            self.down = False
        elif value == 1 and not self.down:
            self.down = True
            if self.recording:
                self.cancel(announce=True)
            else:
                self.audio.start()
                self._recording = True

    def tick(self, now=None):
        if self.recording and self.audio.expired():
            self.cancel()

    def cancel(self, announce=False):
        self._recording = False
        if announce:
            self.audio.stop(play=False, announce=True)
        else:
            self.audio.stop(play=False)


class PcmSegmenter:
    """DC-free 20 ms windows, ambient contrast, and bounded speech pre-roll."""
    def __init__(self, channel=1, maximum=10, silence=.6, minimum=.25, threshold=-42):
        from duck_echo import prepare_audio
        if channel not in (0, 1) or not .25 <= maximum <= 10:
            raise ValueError('invalid microphone channel or phrase maximum')
        self.prepare = prepare_audio
        self.channel = channel
        self.window_bytes = round(RATE * .02) * FRAME_BYTES
        self.maximum_bytes = round(maximum * RATE) * FRAME_BYTES
        self.minimum_bytes = round(minimum * RATE) * FRAME_BYTES
        self.silence_bytes = round(silence * RATE) * FRAME_BYTES
        self.threshold = threshold
        self.reset_noise()
        self.pre_roll_windows = 6  # 120 ms preserves the start of an utterance.
        self.reset()

    def reset_noise(self):
        self.minimum_noise = 32768 * 10 ** (self.threshold / 20)
        self.noise_floor = self.minimum_noise
        # Denoising/AGC can leave ambient above the nominal -60 dBFS floor.
        # Estimate it before classification so hiss cannot latch speech forever.
        self.calibration_windows = 30 if self.threshold < -42 else 0
        self.noise_calibrated = self.calibration_windows == 0
        self.calibration = []

    def reset(self):
        self.calibration = []
        self.level_dbfs = None
        self.partial = bytearray()
        self.phrase = bytearray()
        self.quiet = 0
        self.voiced = 0
        self.pre_roll = deque(maxlen=self.pre_roll_windows)
        self.startup_bytes = round(.06 * RATE) * FRAME_BYTES

    @property
    def buffered_bytes(self):
        return (len(self.partial) + len(self.phrase) + sum(map(len, self.pre_roll))
                + sum(len(frame) for frame, _ in self.calibration))

    def feed(self, data, detect_speech=True):
        phrases = []
        # Never retain an unbounded source chunk, even with a non-ALSA source.
        for offset in range(0, len(data), self.window_bytes):
            self.partial.extend(data[offset:offset + self.window_bytes])
            while len(self.partial) >= self.window_bytes:
                raw = bytes(self.partial[:self.window_bytes])
                del self.partial[:self.window_bytes]
                selected, level = self.prepare(raw, self.channel, center=True)
                # Discard the short analog settling transient after capture or
                # output suppression. Do not put that transient in pre-roll.
                if self.startup_bytes > 0:
                    self.startup_bytes -= len(selected)
                    continue
                self.level_dbfs = max(-96., min(0., level['dbfs']))
                if not detect_speech:
                    continue
                if not self.noise_calibrated:
                    self.calibration.append((selected, level['rms']))
                    if len(self.calibration) < self.calibration_windows:
                        continue
                    levels = sorted(rms for _, rms in self.calibration)
                    self.noise_floor = max(self.minimum_noise, levels[len(levels) // 4])
                    self.noise_calibrated = True
                    LOG.info('speech ambient calibrated ac_rms=%.0f windows=%d',
                             self.noise_floor, len(levels))
                    pending, self.calibration = self.calibration, []
                    # Replay bounded pre-roll after estimating the floor: a word
                    # spoken during calibration must not be discarded.
                    for frame, rms in pending:
                        phrases.extend(self._classify_window(frame, rms))
                else:
                    phrases.extend(self._classify_window(selected, level['rms']))
        return phrases

    def _classify_window(self, selected, rms):
        phrases = []
        voiced = rms >= self.noise_floor * 2.5
        if not self.phrase and not voiced:
            # Only non-speech trains the environment estimate. Keep a
            # conservative initial floor so quiet/DC windows cannot
            # make the measured microphone hiss look like speech.
            self.noise_floor = max(self.minimum_noise,
                                   .95 * self.noise_floor + .05 * rms)
            self.pre_roll.append(selected)
            return []
        if not self.phrase:
            self.phrase.extend(b''.join(self.pre_roll))
            self.pre_roll.clear()
        self.phrase.extend(selected)
        self.voiced += len(selected) if voiced else 0
        self.quiet = 0 if voiced else self.quiet + len(selected)
        if len(self.phrase) >= self.maximum_bytes or self.quiet >= self.silence_bytes:
            if self.voiced >= self.minimum_bytes:
                phrases.append(bytes(self.phrase[:self.maximum_bytes]))
                LOG.info('speech phrase %.2fs endpoint=%s ambient_ac_rms=%.0f',
                         min(len(self.phrase), self.maximum_bytes) / RATE / FRAME_BYTES,
                         'silence' if self.quiet >= self.silence_bytes else 'maximum',
                         self.noise_floor)
            if self.quiet >= self.silence_bytes:
                tail = self.phrase[-self.pre_roll_windows * self.window_bytes:]
                self.pre_roll.extend(bytes(tail[offset:offset + self.window_bytes])
                                     for offset in range(0, len(tail), self.window_bytes))
            self.phrase.clear()
            self.quiet = self.voiced = 0
        return phrases


class ContinuousAudio:
    """Capture never waits for ASR/playback, and input cancellation never joins workers.

    Only the capture thread owns arecord, so rapid off/on cannot open two capture
    streams. The dispatch thread keeps one pending phrase or playback request.
    Generation changes invalidate work across stop, EOF, and reconnect.
    """
    def __init__(self, backend, capture_device=None, channel=None, maximum=None,
                 silence=.6, minimum=.25, tail=.35, clock=time.monotonic, observer=None,
                 threshold=-42,guard=updates_allowed,lease=motion_lease,
                 bluetooth_lost=None,bluetooth_resume=None):
        self.backend = backend
        self.guard,self.lease=guard,lease
        # Route hooks, both returning the route now in use (capture_device +
        # speech_threshold): bluetooth_lost() switches to onboard or raises;
        # bluetooth_resume() returns None unless it switched back to the headset.
        self.bluetooth_lost, self.bluetooth_resume = bluetooth_lost, bluetooth_resume
        self.capture_device = capture_device or backend.capture_device
        self.channel = backend.channel if channel is None else channel
        self.maximum = backend.maximum if maximum is None else maximum
        self.segmenter = PcmSegmenter(self.channel, self.maximum, silence, minimum, threshold)
        self.tail, self.clock = tail, clock
        self.observer = observer
        self.voice = None
        self.music = None
        self.music_mode = False
        self.switching_source = False
        self.level_at = None
        self.activation_cue = None
        self.deactivation_cue = None
        self.deactivation_pending = None
        self.activation_duration = .45
        self.activation_pending = self.activation_inflight = None
        self.condition = threading.Condition()
        # Never acquire this while holding condition: VoiceControl._echo holds
        # its own condition while calling our nonblocking play() enqueue.
        self.dispatch_lock = threading.Lock()
        self.generation = 0
        self.mode_generation = 0
        self.active = self.closed = self.failed = False
        self.pending = None
        self.stop_output = False
        self.output_pending = False
        self.cue_active = False
        self.suppress_until = 0
        self.capture = None
        self.capture_stop = None
        self._capture_state = 'off'
        self.capture_error = None
        self.last_pcm_at = None
        self.denoise = None     # denoise_command() 的参数表；None = 直接用 arecord 的原始声音
        self.capture_thread = threading.Thread(target=self._capture_loop, name='continuous-capture', daemon=True)
        self.worker = threading.Thread(target=self._dispatch, name='continuous-dispatch', daemon=True)
        self.capture_thread.start()
        self.worker.start()

    def start(self):
        if not self.guard():self.stop(play=False);return
        try:
            with self.lease():
                if not self.guard():self.stop(play=False);return
                self._start()
        except UpdateLocked:self.stop(play=False)

    def _start(self):
        # Keep capture/play inactive until both consumers have invalidated old
        # work. Otherwise an old VoiceControl._echo can enqueue into this session.
        with self.dispatch_lock:
            with self.condition:
                if self.closed or self.active:
                    return
                generation = self._invalidate()
                self.segmenter.reset_noise()
                capture_stop = self.capture_stop
            # Still inactive and under dispatch_lock: no capture runs and a
            # concurrent change_microphone() waits, so the route cannot race.
            routes = self._resume_input()
            if self.voice is not None:
                self.voice.cancel()
            if self.music is not None:
                self.music.set_enabled(False)
            with self.condition:
                if routes is not None:
                    self._use_route(routes)
                if self.closed or generation != self.generation:
                    return
                self.active, self.failed = True, False
                self._capture_state, self.capture_error = 'starting', None
                self.last_pcm_at = None
                self.stop_output = True
                if self.activation_cue is not None:
                    self.activation_pending = generation
                self.condition.notify_all()
        if capture_stop is not None:
            capture_stop.set()
        LOG.info('continuous listening ON; click R3 again to stop')

    def expired(self):
        with self.condition:
            return self.failed

    @property
    def capture_state(self):
        with self.condition:
            if self.failed: return 'failed'
            if not self.active: return 'off'
            if self._capture_state == 'active' and (self.last_pcm_at is None or time.monotonic()-self.last_pcm_at > 1.5):
                return 'starting'
            return self._capture_state

    @property
    def microphone_level_dbfs(self):
        with self.condition:
            if self.active and self.level_at is not None and self.clock() - self.level_at <= .6:
                return self.segmenter.level_dbfs
            return None

    def change_microphone(self, routes, source):
        # Invalidate everything made from the previous route before it changes.
        # A new arecord instance discards old samples buffered in ALSA/the pipe.
        with self.dispatch_lock:
            with self.condition:
                self.switching_source = True
                self._invalidate()
                self.segmenter.reset_noise()
                if self.capture_stop is not None:
                    self.capture_stop.set()
                self.stop_output = True
                self.condition.notify_all()
            try:
                if self.voice is not None:
                    self.voice.cancel()
                if self.music is not None:
                    self.music.cancel()
                routes.select(source)
                with self.condition:
                    self.capture_device = getattr(routes, 'capture_device', self.capture_device)
                    self.failed, self.capture_error, self.last_pcm_at = False, None, None
                    self._capture_state = 'starting' if self.active else 'off'
                    if hasattr(routes, 'speech_threshold'):
                        self.segmenter.threshold = routes.speech_threshold(
                            denoise_threshold(getattr(self, 'denoise_level', 'off')))
                    self.segmenter.reset_noise()
                    self.segmenter.reset()
            except Exception:
                if routes.source is None:
                    with self.condition:
                        self.active = self.music_mode = False
                    if self.music is not None:
                        self.music.set_enabled(False)
                raise
            finally:
                with self.condition:
                    self.switching_source = False
                    self.condition.notify_all()

    def change_denoise(self, command, threshold):
        """遥控页换降噪档位。旧档位录到的东西全作废，录音进程按新参数重开。"""
        with self.dispatch_lock:
            with self.condition:
                self._invalidate()
                self.denoise = command
                self.segmenter.threshold = threshold
                self.segmenter.reset_noise()
                self.segmenter.reset()
                if self.capture_stop is not None:
                    self.capture_stop.set()
                self.stop_output = True
                self.condition.notify_all()
            if self.voice is not None:
                self.voice.cancel()
            if self.music is not None:
                self.music.cancel()

    def cancel_processing(self):
        with self.condition:
            generation = self._invalidate()
        self._cancel_voice(generation)
        if self.music is not None:
            self.music.cancel()

    def set_music(self, enabled):
        if enabled and not self.guard():self.stop(play=False);return
        # Changing consumers must not invalidate the generation owned by the
        # still-running capture process. Each recognizer cancels its own work.
        with self.dispatch_lock:
            with self.condition:
                self.music_mode = bool(enabled) and self.active and not self.closed
                self.mode_generation += 1
                self.pending = None
                self.output_pending = False
                self.segmenter.reset()
                self.stop_output = True
                self.condition.notify_all()
            if self.voice is not None:
                self.voice.cancel()
            if self.music is not None:
                self.music.set_enabled(self.music_mode)

    def _invalidate(self):
        self.generation += 1
        self.level_at = None
        self.pending = None
        self.activation_pending = self.activation_inflight = None
        self.deactivation_pending = None
        self.output_pending = False
        self.segmenter.reset()
        return self.generation

    def _valid(self, generation, mode_generation=None):
        with self.condition:
            return (self.guard() and self.active and generation == self.generation and not self.closed and
                    not self.music_mode and (mode_generation is None or mode_generation == self.mode_generation))

    def _cancel_voice(self, generation, stop_music=False):
        with self.dispatch_lock:
            with self.condition:
                current = generation == self.generation
            if current and self.voice is not None:
                self.voice.cancel()
            if current and stop_music and not self.music_mode and self.music is not None:
                self.music.set_enabled(False)

    def stop(self, play=False, expected_generation=None, announce=False):
        with self.condition:
            if expected_generation is not None and expected_generation != self.generation:
                return
            if announce and not self.active:
                return
            was_active = self.active
            self.active = False
            self.music_mode = False
            generation = self._invalidate()
            capture_stop = self.capture_stop
            self.stop_output = True
            self.condition.notify_all()
        if was_active:
            LOG.info('continuous listening OFF; pending speech and playback canceled')
        self._cancel_voice(generation, stop_music=True)
        if capture_stop is not None:
            capture_stop.set()
        with self.condition:
            if (announce and was_active and self.deactivation_cue is not None and
                    not self.active and not self.closed and generation == self.generation):
                self.deactivation_pending = generation
                self.condition.notify_all()

    def stop_playback(self):
        with self.condition:
            self.stop_output = True
            self.condition.notify_all()

    def _suppressed(self):
        if self.activation_pending is not None or self.activation_inflight is not None:
            return True
        playing = self.backend.playback_active()
        if playing or self.output_pending or self.cue_active:
            self.suppress_until = self.clock() + self.tail
            return True
        return self.clock() < self.suppress_until

    def suppressed(self):
        with self.condition:
            return self._suppressed()

    def feed(self, data, generation=None):
        """Feed captured PCM; this is also the future single-source analysis hook."""
        if not self.guard():self.stop(play=False);return
        with self.condition:
            if not self.active or self.switching_source or (generation is not None and generation != self.generation):
                return
            if self._suppressed():
                self.segmenter.reset()
                return
            for phrase in self.segmenter.feed(data, detect_speech=not self.music_mode):
                self.pending = ('phrase', self.generation, phrase)
                self.condition.notify_all()
            observer, timestamp = self.observer, self.clock()
            self.level_at = timestamp
            session, mode = self.generation, self.mode_generation
        # Observers must be quick in-memory consumers. They never run under the
        # capture lock and never receive output-contaminated or inactive input.
        if observer is not None:
            with self.dispatch_lock:
                with self.condition:
                    if not self.active or session != self.generation or mode != self.mode_generation:
                        return
                try:
                    observer(data, timestamp)
                except Exception:
                    LOG.exception('PCM observer failed')

    def play(self, data):
        if not self.guard():return
        with self.condition:
            if self.active and not self.closed and not self.switching_source:
                self.output_pending = True
                self.segmenter.reset()
                self.pending = ('play', self.generation, data)
                self.condition.notify_all()

    def command_cue(self, callback, accepted, duration=1, allowed=None):
        if not self.guard():return
        with self.condition:
            if not self.active or self.closed or (allowed is not None and not allowed()):
                return
            self.cue_active = True
            self.pending = None
            self.output_pending = False
            self.segmenter.reset()
        try:
            if allowed is None or allowed():
                callback(accepted)
        finally:
            with self.condition:
                self.cue_active = False
                # robot.sound acknowledges asynchronously, so reserve enough
                # time for the short chirp itself as well as the acoustic tail.
                self.suppress_until = max(self.suppress_until, self.clock() + duration + self.tail)

    def _activation_valid(self, generation):
        with self.condition:
            return self.guard() and self.active and not self.closed and generation == self.generation

    def _deactivation_valid(self, generation):
        with self.condition:
            return not self.active and not self.closed and generation == self.generation

    def _dispatch(self):
        while True:
            with self.condition:
                while (self.pending is None and self.activation_pending is None and self.deactivation_pending is None and
                       not self.stop_output and not self.closed):
                    self.condition.wait()
                stop = self.stop_output
                self.stop_output = False
                job, self.pending = self.pending, None
                activation, self.activation_pending = self.activation_pending, None
                deactivation, self.deactivation_pending = self.deactivation_pending, None
                if activation is not None:
                    self.activation_inflight = activation
                mode_generation = self.mode_generation
                closed = self.closed
            if stop or closed:
                self.backend.stop_playback()
            if closed:
                self.backend.close()
                return
            if deactivation is not None:
                allowed = lambda generation=deactivation: self._deactivation_valid(generation)
                try:
                    if allowed():
                        self.deactivation_cue(allowed)
                except Exception:
                    LOG.exception('listening deactivation sound unavailable')
                continue
            if activation is not None:
                allowed = lambda generation=activation: self._activation_valid(generation)
                try:
                    self.command_cue(lambda _: self.activation_cue(allowed), True,
                                     duration=self.activation_duration, allowed=allowed)
                except Exception:
                    LOG.exception('listening activation sound unavailable')
                finally:
                    with self.condition:
                        if self.activation_inflight == activation:
                            self.activation_inflight = None
                continue
            if job is None:
                continue
            kind, generation, data = job
            if kind == 'phrase' and self.voice is not None:
                with self.dispatch_lock:
                    with self.condition:
                        valid = self.active and generation == self.generation
                    if valid and self.guard() and not self.music_mode and mode_generation == self.mode_generation:
                        self.voice.submit(data)
                continue
            with self.condition:
                valid = (self.active and generation == self.generation and not self.music_mode
                         and mode_generation == self.mode_generation)
                if kind == 'phrase' and valid:
                    self.output_pending = True
                    self.segmenter.reset()
            if valid:
                try:
                    self.backend.play(data, allowed=lambda generation=generation, mode=mode_generation:
                                      self._valid(generation, mode))
                except Exception:
                    LOG.exception('continuous playback failed')
                finally:
                    with self.condition:
                        if generation == self.generation:
                            self.output_pending = False
                            self.suppress_until = self.clock() + self.tail

    @staticmethod
    def _reap_capture(process, requested, cleaner=None, heartbeat=None):
        if heartbeat is None:   # 只有蓝牙收音才看断流；板载/外接麦一直等停止信号
            requested.wait()
        else:
            while not requested.wait(.05):
                if time.monotonic()-heartbeat[0] > CAPTURE_STALL_SECONDS:
                    LOG.warning('microphone stream stalled; reopening capture')
                    break
        from duck_echo import terminate
        terminate(process)
        if cleaner is not None:     # 降噪进程一般读到结尾自己退；卡住也不能让录音线程等死
            terminate(cleaner)

    def _capture_loop(self):
        retries, retry_generation = 0, None
        while True:
            with self.condition:
                while (not self.active or self.switching_source) and not self.closed:
                    self.condition.wait()
                if self.closed:
                    return
                generation = self.generation
                if generation != retry_generation: retries = 0
                device = self.capture_device
                self._capture_state = 'starting'
            if device == BLUETOOTH_PCM:
                reason, waited = bt_link_wait(lambda: self.closed or not self.active or generation != self.generation)
                if reason != 'quiet' or waited >= .5:
                    LOG.info('Bluetooth link settle before capture: %s after %.1fs', reason, waited)
                if reason == 'stopped':
                    continue
            errors = tempfile.TemporaryFile()
            process = cleaner = None
            reaper = capture_stop = None
            try:
                timing = ('--period-time=40000','--buffer-time=480000') if device == BLUETOOTH_PCM else (
                    '--period-time=20000','--buffer-time=80000')
                process = subprocess.Popen([
                    'arecord', '-q', '-D', device, '-t', 'raw',
                    '-f', 'S16_LE', '-c', '2', '-r', str(RATE),
                    *timing,
                ], stdout=subprocess.PIPE, stderr=errors)
                source = process.stdout
                if self.denoise:
                    # 停的时候照旧只结束 arecord；降噪进程读到结尾自己退，finally 里再兜底
                    cleaner = subprocess.Popen(self.denoise, stdin=process.stdout,
                                               stdout=subprocess.PIPE, stderr=errors)
                    process.stdout.close()
                    source = cleaner.stdout
                # Exactly one reaper owns this process. Repeated off/cancel
                # events only set its Event; cleanup joins the same owner.
                capture_stop = threading.Event()
                heartbeat = [time.monotonic()]
                reaper = threading.Thread(target=self._reap_capture, args=(
                                              process, capture_stop, cleaner, heartbeat if device == BLUETOOTH_PCM else None),
                                          name='continuous-reaper', daemon=True)
                reaper.start()
                with self.condition:
                    self.capture = process
                    self.capture_stop = capture_stop
                    valid = self.active and generation == self.generation
                if valid:
                    received = 0
                    while True:
                        data = source.read(self.segmenter.window_bytes)
                        if not data:
                            break
                        heartbeat[0] = time.monotonic()
                        received += len(data)
                        if received >= RATE*FRAME_BYTES*5: retries = 0
                        with self.condition:
                            if self.active and generation == self.generation:
                                self.last_pcm_at = heartbeat[0]
                                self._capture_state, self.capture_error = 'active', None
                        self.feed(data, generation)
                        with self.condition:
                            if not self.active or generation != self.generation:
                                break
            except (OSError, ValueError):
                LOG.exception('continuous capture unavailable')
            finally:
                if process is not None:
                    # Also handles stop arriving during Popen, before the
                    # process and its stop Event were visible to evdev.
                    if capture_stop is not None: capture_stop.set()
                    if reaper is not None: reaper.join()
                    else:
                        cleanup = threading.Event(); cleanup.set()
                        self._reap_capture(process, cleanup, cleaner)
                    process.stdout.close()
                if cleaner is not None:
                    cleaner.stdout.close()
                errors.seek(0, 2)
                errors.seek(max(0, errors.tell()-2048))
                message = errors.read(2048).decode(errors='replace').strip()
                errors.close()
                with self.condition:
                    if self.capture is process:
                        self.capture = None
                        self.capture_stop = None
                    failed = self.active and generation == self.generation
                if failed:
                    stuck = device == BLUETOOTH_PCM and bluetooth_stuck(message)
                    if stuck:
                        LOG.warning('Bluetooth voice channel could not be set up (%s); retries cannot help', message[-160:])
                    if device == BLUETOOTH_PCM and not stuck and retries < len(BLUETOOTH_RETRY_DELAYS):
                        retries += 1
                        retry_generation = self._retry_capture(generation, retries)
                        if retry_generation is not None:
                            continue
                        if not self.guard():    # 软件更新中：跟模拟麦一样只停监听，不算录音失败
                            self.stop(play=False, expected_generation=generation)
                            continue
                    elif device == BLUETOOTH_PCM and self.bluetooth_lost is not None:
                        if not self.guard():    # 软件更新中：只停监听，不切板载、不算失败
                            self.stop(play=False, expected_generation=generation)
                            continue
                        # 重试用完：改用板载继续听；只有切板载本身失败才算录音失败
                        switched, generation = self._fall_back(generation, STUCK_NOTICE if stuck else None)
                        if switched:
                            retries, retry_generation = 0, generation
                            continue
                    with self.condition:
                        if self.active and generation == self.generation:
                            self.failed = True
                    LOG.warning('continuous capture ended; press R3 after release to retry: %s', message)
                    self.stop(play=False, expected_generation=generation)

    def _retry_capture(self, generation, attempt):
        with self.dispatch_lock:
            with self.condition:
                if self.closed or not self.active or generation != self.generation or not self.guard():
                    return None
                generation = self._invalidate()
                self.segmenter.reset_noise()
                self._capture_state = 'recovering'
                self.capture_error = '蓝牙收音中断，正在重试（%d/%d）' % (attempt,len(BLUETOOTH_RETRY_DELAYS))
                self.stop_output = True
                self.condition.notify_all()
            if self.voice is not None: self.voice.cancel()
            if self.music is not None: self.music.cancel()
        LOG.warning('Bluetooth capture retry %d/%d',attempt,len(BLUETOOTH_RETRY_DELAYS))
        with self.condition:
            self.condition.wait_for(lambda: self.closed or not self.active or generation != self.generation,
                                    timeout=BLUETOOTH_RETRY_DELAYS[attempt-1])
        if not self.guard(): self.stop(play=False, expected_generation=generation)
        return generation

    def _fall_back(self, generation, notice=None):
        """Capture thread: the headset stayed gone, so keep listening on onboard.

        Same lock order and invalidation as change_microphone(); a user stop or
        source change that got dispatch_lock first wins through the generation.
        Returns (switched, generation now owned by this capture loop).
        """
        with self.dispatch_lock:
            with self.condition:
                if self.closed or not self.active or generation != self.generation:
                    return False, generation
                self.switching_source = True
                generation = self._invalidate()
                self.segmenter.reset_noise()
                self.stop_output = True
                self.condition.notify_all()
            try:
                if self.voice is not None: self.voice.cancel()
                if self.music is not None: self.music.cancel()
                routes = self.bluetooth_lost()
                if notice is not None:
                    routes.notice = notice     # 比默认的「耳机已断开」更准：要放回充电仓再取出
                with self.condition:
                    self._use_route(routes)
                    self.capture_error, self.last_pcm_at = None, None
                    self._capture_state = 'starting' if self.active else 'off'
            except Exception:
                LOG.exception('could not fall back to the onboard microphone')
                return False, generation
            finally:
                with self.condition:
                    self.switching_source = False
                    self.condition.notify_all()
        LOG.warning('Bluetooth microphone lost; listening continues on the onboard microphone')
        return True, generation

    def _resume_input(self):
        """Caller holds dispatch_lock. Probes the headset only when it is the chosen input
        (temporary onboard fallback, or bluetooth selected); analog inputs never probe."""
        if self.bluetooth_resume is None:
            return None
        try:
            routes = self.bluetooth_resume()
        except Exception:   # 换不回就当耳机没就绪，照旧用板载开监听
            LOG.exception('Bluetooth microphone resume check failed')
            return None
        if routes is not None:
            if getattr(routes, 'source', None) == 'bluetooth':
                LOG.info('Bluetooth microphone is back; listening on the headset again')
            else:
                LOG.warning('Bluetooth microphone is not connected; listening on the onboard microphone')
        return routes

    def _use_route(self, routes):
        # Caller holds condition. Device, speech threshold and ambient estimate follow the route.
        self.capture_device = routes.capture_device
        self.segmenter.threshold = routes.speech_threshold(
            denoise_threshold(getattr(self, 'denoise_level', 'off')))
        self.segmenter.reset_noise()
        self.segmenter.reset()

    def close(self):
        self.stop(play=False)
        with self.condition:
            self.closed = True
            self.condition.notify_all()
        self.capture_thread.join(timeout=2)
        self.worker.join(timeout=2)
