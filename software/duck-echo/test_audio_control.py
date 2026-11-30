"""Private bounded control protocol, with optional real local UNIX socket."""
import importlib
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from types import SimpleNamespace

try:
    control = importlib.import_module('audio_control')
except ModuleNotFoundError:
    control = SimpleNamespace()


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(hasattr(control, 'AudioControl'), 'audio control protocol missing')
        class Audio:
            active = music_mode = failed = False
            def start(self): self.active = True
            def stop(self, play=False, announce=False): self.active = self.music_mode = False
            def set_music(self, enabled): self.music_mode = enabled
        self.audio = Audio()
        self.feel = SimpleNamespace(snapshot=lambda: {'bpm': None, 'confidence': 0, 'feel': 'unknown'})
        self.hub = control.AudioControl(self.audio, self.feel)

    def test_starts_off_and_only_reports_bounded_public_state(self):
        status = self.hub.request({'method': 'status'})
        self.assertEqual(set(status['status']),
                         {'listening', 'music', 'rhythm', 'error', 'runtime_root', 'voice_ready', 'last',
                          'microphone_source', 'microphone_level_dbfs', 'echo', 'self_test', 'capture_state',
                          'microphone_fallback', 'notice'})
        self.assertFalse(status['status']['microphone_fallback'])
        self.assertIsNone(status['status']['notice'])
        self.assertFalse(status['status']['echo'])
        self.assertFalse(status['status']['listening'])
        self.assertFalse(status['status']['voice_ready'])
        # 还没听过任何话：last 是空的，而不是一个空壳对象
        self.assertIsNone(status['status']['last'])

    def test_failed_capture_message_mentions_headset_only_for_bluetooth_input(self):
        self.audio.failed = True
        for source in (None, 'onboard', 'external_j2'):
            self.hub.routes = None if source is None else SimpleNamespace(source=source)
            error = self.hub.status()['error']
            self.assertEqual(error, '录音已中断，请重新开启监听或重试自测')
        self.hub.routes = SimpleNamespace(source='bluetooth')
        self.assertEqual(self.hub.status()['error'], '录音已中断，请重试自测或重新开启监听；蓝牙耳机需保持佩戴和连接')

    def test_last_command_is_reported_from_voice_without_transcript(self):
        class Voice:
            ready = SimpleNamespace(is_set=lambda: True)
            recognizer = object()
            def last_view(self): return {'command': 'stand', 'accepted': True, 'age': 0.4, 'seq': 3}
        self.audio.voice = Voice()
        status = self.hub.status()
        self.assertEqual(status['last'], {'command': 'stand', 'accepted': True, 'age': 0.4, 'seq': 3})
        self.assertNotIn('text', status['last'])          # 原话不外泄

    def test_echo_switch_changes_only_replay_and_needs_speech(self):
        """遥控页「复读」开关。只改复读，不碰监听；没有语音服务时拒。"""
        self.assertFalse(self.hub.request({'method': 'set', 'echo': True})['ok'])
        self.audio.voice = SimpleNamespace(ready=SimpleNamespace(is_set=lambda: True), recognizer=object())
        self.audio.echo_replay = False
        result = self.hub.request({'method': 'set', 'echo': True})
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['status']['echo'])
        self.assertTrue(self.audio.echo_replay)
        self.assertFalse(result['status']['listening'])
        result = self.hub.request({'method': 'set', 'echo': False, 'listening': True})
        self.assertTrue(result['ok'])
        self.assertEqual((result['status']['echo'], result['status']['listening']), (False, True))
        self.assertFalse(self.hub.request({'method': 'set', 'echo': 'yes'})['ok'])

    def test_denoise_level_is_reported_only_when_available_and_changes_on_request(self):
        """遥控页「降噪」下拉框。没有 webrtcdsp 时不报档位、换档被拒。"""
        self.assertNotIn('denoise', self.hub.status())
        self.assertFalse(self.hub.request({'method': 'set', 'denoise': 'moderate'})['ok'])
        changed = []
        self.audio.denoise_level = 'high'
        def set_denoise(level):
            changed.append(level)
            self.audio.denoise_level = level
        self.audio.set_denoise = set_denoise
        self.assertEqual(self.hub.status()['denoise'], 'high')
        result = self.hub.request({'method': 'set', 'denoise': 'moderate'})
        self.assertTrue(result['ok'], result)
        self.assertEqual((result['status']['denoise'], changed), ('moderate', ['moderate']))
        self.assertFalse(result['status']['listening'])          # 只换档，不开监听
        for bad in ('loud', True, None):
            self.assertFalse(self.hub.request({'method': 'set', 'denoise': bad})['ok'])
        result = self.hub.request({'method': 'set', 'denoise': 'off', 'listening': True})
        self.assertEqual((result['status']['denoise'], result['status']['listening']), ('off', True))

    def test_saved_denoise_reads_only_a_known_level(self):
        from install import saved_denoise
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'voice-denoise.json'
            self.assertIsNone(saved_denoise(path))
            for raw, want in (('{"level": "moderate"}', 'moderate'), ('{"level": "off"}', 'off'),
                              ('{"level": "loud"}', None), ('{"level": "high", "x": 1}', None), ('nope', None)):
                path.write_text(raw, encoding='utf-8')
                self.assertEqual(saved_denoise(path), want, raw)

    def test_saved_echo_reads_only_a_small_boolean_file(self):
        from install import saved_echo
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'voice-echo.json'
            self.assertIsNone(saved_echo(path))
            for raw, want in (('{"echo": true}', True), ('{"echo": false}', False), ('{"echo": 1}', None),
                              ('{"echo": true, "x": 1}', None), ('nope', None), ('{"echo": true}' + ' ' * 80, None)):
                path.write_text(raw, encoding='utf-8')
                self.assertIs(saved_echo(path), want, raw)

    def test_microphone_accepts_only_fixed_sources_and_reports_actual_result(self):
        routes = SimpleNamespace(source='onboard', restore=lambda: None)
        routes.select = lambda source: setattr(routes, 'source', source)
        self.audio.change_microphone = lambda routes, source: routes.select(source)
        self.assertIn('microphone_source', self.hub.status())
        self.hub = control.AudioControl(self.audio, self.feel, routes)
        for source in ('both', 'external', 'external_j2', 'external_j9', 'onboard'):
            result = self.hub.request({'method': 'microphone', 'source': source})
            self.assertTrue(result['ok'])
            self.assertEqual(result['status']['microphone_source'], source)
            self.assertIsNone(result['status']['microphone_level_dbfs'])
            self.assertFalse(result['status']['listening'])
        for fields in ({}, {'source': []}, {'source': 'line2'}, {'source': True},
                       {'source': 'external', 'listening': True}):
            self.assertFalse(self.hub.request({'method': 'microphone', **fields})['ok'])
        def fail(source):
            raise RuntimeError('route readback mismatch')
        routes.select = fail
        self.assertFalse(self.hub.request({'method': 'microphone', 'source': 'both'})['ok'])
        self.assertEqual(self.hub.status()['microphone_source'], 'onboard')
        self.assertIn('readback', self.hub.status()['error'])

    def test_temporary_onboard_is_a_notice_and_only_an_explicit_choice_ends_it(self):
        from microphone_inputs import InputRoutes, BOOT_NOTICE
        class Analog:
            path, source = None, None
            def select(self, source): self.source = source
        def missing():
            raise RuntimeError('蓝牙耳机麦克风未连接，请先连接耳机后重试')
        routes = InputRoutes(Analog(), 'mic', ready=missing)
        routes.fall_back(BOOT_NOTICE)
        self.audio.change_microphone = lambda routes, source: routes.select(source)
        self.hub = control.AudioControl(self.audio, self.feel, routes)
        status = self.hub.status()
        self.assertEqual((status['microphone_source'], status['microphone_fallback'], status['notice']),
                         ('onboard', True, BOOT_NOTICE))
        self.assertIsNone(status['error'])
        # 当场选蓝牙但耳机没就绪：照旧报错，不偷偷变成「临时板载」成功
        result = self.hub.request({'method': 'microphone', 'source': 'bluetooth'})
        self.assertFalse(result['ok'])
        self.assertIn('未连接', result['error'])
        self.assertIn('未连接', self.hub.status()['error'])
        self.assertEqual(self.hub.status()['microphone_source'], 'onboard')
        result = self.hub.request({'method': 'microphone', 'source': 'onboard'})
        self.assertTrue(result['ok'])
        self.assertEqual((result['status']['microphone_fallback'], result['status']['notice'],
                          result['status']['error']), (False, None, None))

    def test_stale_last_command_drops_out(self):
        class Voice:
            ready = SimpleNamespace(is_set=lambda: True)
            recognizer = object()
            def last_view(self): return {'command': 'sit', 'accepted': True, 'age': 31, 'seq': 1}
        self.audio.voice = Voice()
        self.assertIsNone(self.hub.status()['last'])

    def test_voice_health_requires_loaded_recognizer(self):
        self.audio.voice=SimpleNamespace(ready=SimpleNamespace(is_set=lambda:True),recognizer=None)
        self.assertFalse(self.hub.status()['voice_ready'])
        self.audio.voice.recognizer=object()
        self.assertTrue(self.hub.status()['voice_ready'])

    def test_music_enables_listening_off_cancels_both(self):
        status = self.hub.request({'method': 'set', 'music': True})['status']
        self.assertTrue(status['music'] and status['listening'])
        self.hub.request({'method': 'set', 'music': False})
        self.assertTrue(self.audio.active)
        self.hub.request({'method': 'set', 'listening': False})
        self.assertFalse(self.audio.active or self.audio.music_mode)

    def test_reads_actual_active_state_after_physical_toggle(self):
        self.hub.request({'method': 'set', 'listening': True})
        self.audio.stop()
        self.assertFalse(self.hub.request({'method': 'status'})['status']['listening'])

    def test_rejects_commands_wrong_types_unknown_keys_and_contradiction(self):
        for request in [[], {'method': 'robot.sound'}, {'method': 'status', 'pcm': 'abc'},
                        {'method': 'set'}, {'method': 'set', 'listening': 1},
                        {'method': 'set', 'music': 'yes'},
                        {'method': 'set', 'listening': False, 'music': True},
                        {'method': 'set', 'path': '/tmp/recording'}]:
            self.assertIs(self.hub.request(request)['ok'], False, request)
        self.assertFalse(self.audio.active)

    def test_wire_rejects_invalid_json_oversize_and_multiple_requests(self):
        self.assertTrue(hasattr(control, 'decode_request'), 'bounded JSON reader missing')
        for data in [b'{bad}\n', b'x' * 8193, b'{}\n{}\n', b'{}', b'\xff\n']:
            with self.assertRaises(ValueError):
                control.decode_request(data)

    @unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'requires local UNIX sockets')
    def test_socket_one_request_mode_and_cleanup(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'control.sock')
            server = control.AudioControlServer(self.hub, path)
            server.start()
            try:
                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(1)
                    client.connect(path)
                    client.sendall(b'{"method":"set","music":true}\n')
                    answer = json.loads(client.recv(8192))
                self.assertTrue(answer['ok'])
                self.assertTrue(answer['status']['music'])
                if os.name != 'nt':
                    self.assertEqual(Path(path).stat().st_mode & 0o777, 0o600)
            finally:
                server.close()
            self.assertFalse(Path(path).exists())


if __name__ == '__main__':
    unittest.main()


class SelfTestTests(unittest.TestCase):
    def make(self, listening=False, music=False):
        import threading
        from speech_control import VoiceControl
        calls, echoed = [], []
        class Audio:
            active, music_mode, failed, echo_replay, pitch = listening, music, False, False, 1.25
            def start(self): self.active, self.failed = True, False
            def stop(self, play=False, announce=False): self.active = self.music_mode = False
            def set_music(self, enabled): self.music_mode = enabled
        audio = Audio()
        class Recognizer:
            def recognize(self, pcm): calls.append('ASR'); return {'text':'坐下','confidence':1}
        class Executor:
            def execute(self, command, allowed): calls.append(command); return {'accepted':True}
        voice = VoiceControl(Recognizer, Executor(), lambda pcm: echoed.append(pcm) if audio.echo_replay else None,
                             guard=lambda:True)
        self.addCleanup(voice.close); self.assertTrue(voice.ready.wait(1))
        audio.voice = voice
        hub = control.AudioControl(audio, SimpleNamespace(snapshot=lambda:{}))
        self.addCleanup(hub.close)
        return hub, audio, voice, calls, echoed

    def test_pure_echo_bypasses_recognition_and_actions_then_restores_every_mode(self):
        hub, audio, voice, calls, echoed = self.make()
        result = hub.request({'method':'self-test','action':'start'})
        self.assertTrue(result['ok']); self.assertTrue(result['status']['self_test'])
        self.assertEqual(audio.pitch, 1.0)
        voice.submit(b'sit-command-recording'); self.assertTrue(voice.idle.wait(1))
        self.assertEqual(echoed, [b'sit-command-recording']); self.assertEqual(calls, [])
        hub.request({'method':'self-test','action':'stop'})
        self.assertFalse(audio.active); self.assertFalse(audio.echo_replay)
        self.assertEqual(audio.pitch, 1.25)
        self.assertTrue(voice.execute_commands); self.assertTrue(voice.recognize_speech)

    def test_expiry_restores_original_listening_and_music(self):
        hub, audio, voice, calls, echoed = self.make(True, True)
        self.assertTrue(hub.request({'method':'self-test','action':'start'})['ok'])
        hub._test_expired()
        self.assertTrue(audio.active); self.assertTrue(audio.music_mode)
        self.assertFalse(hub.status()['self_test'])
        self.assertFalse(hub.request({'method':'self-test','action':'keepalive'})['ok'])

    def test_explicit_listening_off_ends_test_and_does_not_restart_listening(self):
        hub, audio, voice, calls, echoed = self.make(True)
        hub.request({'method':'self-test','action':'start'})
        hub.request({'method':'set','listening':False})
        self.assertFalse(audio.active); self.assertFalse(hub.status()['self_test'])
        self.assertTrue(voice.execute_commands)

    def test_server_close_clears_watchdog_without_starting_old_listening(self):
        hub, audio, voice, calls, echoed = self.make(True)
        hub.request({'method':'self-test','action':'start'}); hub.close()
        self.assertFalse(audio.active); self.assertIsNone(hub._test_timer)


    def test_cancelled_watchdog_cannot_end_a_renewed_test(self):
        hub, audio, voice, calls, echoed = self.make()
        hub.request({'method':'self-test','action':'start'}); old = hub._test_generation
        hub.request({'method':'self-test','action':'keepalive'})
        hub._test_expired(old)
        self.assertTrue(hub.status()['self_test'])
        hub._test_expired(hub._test_generation)
        self.assertFalse(hub.status()['self_test'])

    def test_failed_capture_exits_test_without_restarting_actions_and_can_retry(self):
        hub, audio, voice, calls, echoed = self.make(True)
        hub.request({'method':'self-test','action':'start'})
        audio.active, audio.failed = False, True
        status=hub.status()
        self.assertFalse(status['self_test']); self.assertFalse(audio.active)
        self.assertIn('重试',status['error']); self.assertTrue(voice.execute_commands)
        result=hub.request({'method':'self-test','action':'start'})
        self.assertTrue(result['ok']); self.assertTrue(result['status']['self_test'])
        self.assertIsNone(result['status']['error']); self.assertFalse(voice.execute_commands)
