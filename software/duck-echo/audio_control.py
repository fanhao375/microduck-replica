"""Private one-request JSON control socket; no PCM, text or robot RPC surface."""
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import threading
from install import DENOISE_CHOICES, MICROPHONE_SOURCES
SWITCHES = ('listening', 'music', 'echo')

MAX_REQUEST = 8192
DEFAULT_SOCKET = '/run/duck-echo/control.sock'
RUNTIME_ROOT = str(Path(__file__).resolve().parent.parent)


def decode_request(raw):
    if len(raw) > MAX_REQUEST or not raw.endswith(b'\n') or raw.count(b'\n') != 1:
        raise ValueError('expected one JSON line of at most 8192 bytes')
    try:
        return json.loads(raw.decode('utf-8'))
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ValueError('invalid JSON request') from error


class AudioControl:
    def __init__(self, audio, feel, routes=None, route_error=None):
        self.audio, self.feel = audio, feel
        self.routes = routes
        self.route_error = route_error
        self.lock = threading.RLock()

    def status(self):
        voice = getattr(self.audio,'voice',None)
        voice_ready = bool(voice is not None and voice.ready.is_set() and voice.recognizer is not None)
        interaction = getattr(self.audio, 'music', None)
        error = self.route_error or getattr(interaction, 'error', None)
        if self.audio.failed:
            error = 'microphone capture unavailable; enable listening to retry'
        last = None
        if voice is not None and hasattr(voice, 'last_view'):
            try:
                last = voice.last_view()
                # 太久以前的指令不再往外说：手机页看到的是「刚刚听到了什么」，不是历史
                if isinstance(last, dict) and last.get('age', 0) > 30:
                    last = None
            except Exception:
                last = None
        status = {'listening': bool(self.audio.active), 'music': bool(self.audio.music_mode),
                'microphone_source': self.routes.source if self.routes is not None else None,
                'microphone_level_dbfs': getattr(self.audio, 'microphone_level_dbfs', None),
                'runtime_root':RUNTIME_ROOT,'voice_ready':voice_ready,
                'rhythm': self.feel.snapshot(), 'error': str(error)[:240] if error else None,
                'last': last, 'echo': bool(getattr(self.audio, 'echo_replay', False))}
        if getattr(self.audio, 'set_denoise', None) is not None:     # 能降噪才报档位，页面才出下拉框
            status['denoise'] = self.audio.denoise_level
        return status

    def request(self, request):
        with self.lock:
            if not isinstance(request, dict):
                return {'ok': False, 'error': 'request must be an object'}
            method = request.get('method')
            if method == 'status' and set(request) == {'method'}:
                return {'ok': True, 'status': self.status()}
            if method == 'microphone':
                if set(request) != {'method', 'source'} or request['source'] not in MICROPHONE_SOURCES:
                    return {'ok': False, 'error': 'expected microphone source onboard, external or both'}
                if self.routes is None:
                    return {'ok': False, 'error': 'microphone route unavailable for this capture device/channel'}
                try:
                    self.audio.change_microphone(self.routes, request['source'])
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                    self.route_error = 'microphone: ' + str(error)
                    return {'ok': False, 'error': self.route_error[:240]}
                self.route_error = None
                return {'ok': True, 'status': self.status()}
            if (method != 'set' or not {*SWITCHES, 'denoise'} & set(request) or
                    not set(request) <= {'method', *SWITCHES, 'denoise'} or
                    any(type(request[key]) is not bool for key in SWITCHES if key in request) or
                    request.get('denoise', 'off') not in DENOISE_CHOICES):
                return {'ok': False, 'error': 'allowed methods are status, microphone and set with boolean '
                                              'listening/music/echo or a denoise level'}
            if request.get('listening') is False and request.get('music') is True:
                return {'ok': False, 'error': 'music requires listening'}
            if 'denoise' in request:
                if getattr(self.audio, 'set_denoise', None) is None:
                    return {'ok': False, 'error': 'denoise unavailable (no webrtcdsp)'}
                self.audio.set_denoise(request['denoise'])
                if set(request) == {'method', 'denoise'}:
                    return {'ok': True, 'status': self.status()}
            if 'echo' in request:
                if getattr(self.audio, 'voice', None) is None:
                    return {'ok': False, 'error': 'echo needs the speech service'}
                self.audio.echo_replay = request['echo']
                if set(request) == {'method', 'echo'}:
                    return {'ok': True, 'status': self.status()}
            if request.get('listening') is False:
                self.audio.stop(play=False, announce=True)
            else:
                if (request.get('listening') is True or request.get('music') is True) and not self.audio.active:
                    self.audio.start()
                if 'music' in request:
                    self.audio.set_music(request['music'])
            return {'ok': True, 'status': self.status()}


class AudioControlServer:
    def __init__(self, control, path=DEFAULT_SOCKET):
        self.control, self.path = control, Path(path)
        self.stopped = threading.Event()
        self.socket = None
        self.thread = None

    def start(self):
        # systemd creates the private runtime directory; never create arbitrary
        # parents or unlink a regular file at a mistaken configured path.
        if self.path.exists():
            if not stat.S_ISSOCK(self.path.lstat().st_mode):
                raise RuntimeError('control socket path is not a socket')
            self.path.unlink()
        server = socket.socket(socket.AF_UNIX)
        try:
            server.bind(str(self.path))
            os.chmod(self.path, 0o600)
            server.listen(4)
            server.settimeout(.2)
        except BaseException:
            server.close()
            raise
        self.socket = server
        self.thread = threading.Thread(target=self._run, name='audio-control', daemon=True)
        self.thread.start()

    def _run(self):
        while not self.stopped.is_set():
            try:
                client, _ = self.socket.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with client:
                client.settimeout(.5)
                try:
                    raw = bytearray()
                    while b'\n' not in raw and len(raw) <= MAX_REQUEST:
                        block = client.recv(min(1024, MAX_REQUEST+1-len(raw)))
                        if not block:
                            break
                        raw.extend(block)
                    response = self.control.request(decode_request(bytes(raw)))
                except (OSError, ValueError) as error:
                    response = {'ok': False, 'error': str(error)[:240]}
                try:
                    client.sendall((json.dumps(response, ensure_ascii=False, allow_nan=False)+'\n').encode())
                except OSError:
                    pass

    def close(self):
        self.stopped.set()
        if self.socket is not None:
            self.socket.close()
        if self.thread is not None:
            self.thread.join(timeout=1)
            self.path.unlink(missing_ok=True)
