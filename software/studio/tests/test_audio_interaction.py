"""Music input never starts the motion core and expires with its evidence."""
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from tests.test_pad import PadTestBase
from studio.pad_combo import Refused
from studio.motion_store import validate_event

from studio import audio_interaction as audio


class SnapshotTests(unittest.TestCase):
    def test_existing_voice_and_music_status_accepts_optional_mic_fields(self):
        status = {'listening': True, 'music': False,
                  'rhythm': {'bpm': None, 'confidence': 0, 'feel': 'unknown'}}
        for source in ('onboard', 'external_j2', 'external_j9', 'bluetooth', None):
            record = {**status, 'microphone_source': source, 'microphone_level_dbfs': -42.5}
            self.assertEqual(audio.validate_status(record), record)
        self.assertEqual(audio.validate_status(status), status)
        for field in ({'microphone_source': 'usb'}, {'microphone_level_dbfs': True},
                      {'capture_state':'connected'},
                      {'microphone_level_dbfs': float('nan')}, {'microphone_level_dbfs': 8}):
            with self.assertRaises(ValueError):
                audio.validate_status({**status, **field})

    def test_headset_fallback_notice_from_the_voice_service_is_accepted_and_passed_on(self):
        # duck-echo 在耳机掉线临时用板载时多报两项；中控不认就会把整个语音状态判成无效
        status = {'listening': True, 'music': False, 'microphone_source': 'onboard',
                  'rhythm': {'bpm': None, 'confidence': 0, 'feel': 'unknown'}}
        notice = '蓝牙耳机已断开，已改用板载麦克风继续收音；耳机连回后，下次开启监听会自动换回'
        record = {**status, 'notice': notice, 'microphone_fallback': True}
        self.assertEqual(audio.validate_status(record), record)
        self.assertEqual(audio.validate_status({**status, 'notice': None, 'microphone_fallback': False})['notice'], None)
        fields = audio._microphone_fields(record)
        self.assertEqual((fields['notice'], fields['microphone_fallback']), (notice, True))
        # 老版本语音服务不报这两项：返回的字段集合跟以前一样
        self.assertEqual(set(audio._microphone_fields(status)),
                         {'self_test', 'capture_state', 'microphone_source', 'microphone_level_dbfs', 'listening', 'error'})
        for change in ({'notice': 5}, {'notice': 'x' * 241}, {'microphone_fallback': 'yes'}, {'microphone_fallback': 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audio.validate_status({**status, **change})

    def test_microphone_request_keeps_the_fallback_notice_for_the_page(self):
        reply = {'ok': True, 'status': {'listening': False, 'microphone_source': 'onboard', 'error': None,
                                        'notice': '蓝牙耳机未连接，已改用板载麦克风', 'microphone_fallback': True}}
        original = audio.audio_request
        audio.audio_request = lambda message, timeout=.4: reply
        try:
            data = audio.microphone_request({'method': 'status'})
        finally:
            audio.audio_request = original
        self.assertEqual((data['notice'], data['microphone_fallback'], data['microphone_source']),
                         ('蓝牙耳机未连接，已改用板载麦克风', True, 'onboard'))

    def test_status_built_by_the_real_voice_service_passes_studio_validation(self):
        # 两边分开拿假数据测，测不出字段对不上：这里拿语音服务真正拼出来的状态过一遍中控的校验
        import sys
        from types import SimpleNamespace
        echo = str(Path(__file__).resolve().parents[2] / 'duck-echo')
        sys.path.insert(0, echo)
        try:
            from audio_control import AudioControl
            from microphone_inputs import InputRoutes, DROPPED_NOTICE
        finally:
            sys.path.remove(echo)

        class Analog:
            path = None
            def select(self, source): self.source = source

        routes = InputRoutes(Analog(), 'mic', ready=lambda: None)
        routes.select('bluetooth')
        sound = SimpleNamespace(active=True, music_mode=False, failed=False, voice=None, music=None,
                                capture_error=None, microphone_level_dbfs=-30., echo_replay=False,
                                capture_state='active')
        control = AudioControl(sound, SimpleNamespace(snapshot=lambda: {'bpm': None, 'confidence': 0, 'feel': 'unknown'}), routes)
        self.addCleanup(control.close)
        normal = audio.validate_status(control.status())
        self.assertEqual((normal['microphone_source'], normal['microphone_fallback'], normal['notice']),
                         ('bluetooth', False, None))
        routes.fall_back(DROPPED_NOTICE)
        fields = audio._microphone_fields(audio.validate_status(control.status()))
        self.assertEqual((fields['microphone_source'], fields['microphone_fallback'], fields['notice']),
                         ('onboard', True, DROPPED_NOTICE))

    def test_only_validated_small_music_status_is_accepted(self):
        state = audio.validate_status({'listening': True, 'music': True,
            'rhythm': {'bpm': 120, 'confidence': .9, 'feel': 'lively', 'last_beat': 10., 'age': .1}})
        self.assertTrue(state['listening'])
        for change in ({'listening': 'yes'}, {'rhythm': {'bpm': float('nan')}},
                       {'rhythm': {'bpm': 10000}}, {'transcript': 'private'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audio.validate_status({'listening': True, 'music': True,
                    'rhythm': {'bpm': 120, 'confidence': .9, 'feel': 'lively', 'last_beat': 10., 'age': .1}, **change})

    def test_voice_last_reason_is_validated(self):
        base = {'listening': True, 'music': True,
                'rhythm': {'bpm': 120, 'confidence': .9, 'feel': 'lively', 'last_beat': 10., 'age': .1}}
        good = {**base, 'last': {'command': 'nod', 'accepted': False, 'age': 1.,
                                 'seq': 3, 'reason': 'robot is sitting; stand up first'}}
        self.assertEqual(audio.validate_status(good)['last']['reason'],
                         'robot is sitting; stand up first')
        for change in ({'reason': 5}, {'reason': 'x' * 201},
                       {'command': 7}, {'seq': -1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audio.validate_status({**base, 'last': {**good['last'], **change}})


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.requests = []
        self.state = {'listening': False, 'music': False,
            'rhythm': {'bpm': None, 'confidence': 0., 'feel': 'unknown', 'last_beat': None, 'age': None}}
        def request(message):
            self.requests.append(message)
            self.state.update({key:value for key,value in message.items() if key in ('listening','music','echo','denoise')})
            return {'ok':True,'status':self.state}
        self.client = audio.AudioClient(request=request, clock=lambda:self.now, autostart=False)

    def test_set_and_snapshot_use_cache_and_expire_without_io(self):
        self.client.set(listening=True, music=True)
        self.assertEqual(self.requests,[{'method':'set','listening':True,'music':True}])
        self.assertTrue(self.client.snapshot()['available'])
        self.assertEqual(len(self.requests),1)
        self.now += .7
        self.assertFalse(self.client.snapshot()['available'])
        self.assertEqual(len(self.requests),1)

    def test_denoise_level_is_confirmed_then_remembered(self):
        """遥控页「降噪」档位，语音服务确认了才存（duck-echo 开机读这个文件）。"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'voice-denoise.json'
            self.client.denoise_path = path
            self.assertEqual(self.client.set(denoise='moderate')['denoise'], 'moderate')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'level': 'moderate'})
            with self.assertRaises(ValueError):
                self.client.set(denoise='loud')
            self.client.request = lambda m: {'ok': True, 'status': {k: v for k, v in self.state.items() if k != 'denoise'}}
            with self.assertRaises(ValueError):
                self.client.set(denoise='off')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'level': 'moderate'})

    def test_echo_switch_is_confirmed_then_remembered(self):
        """「复读」开关，语音服务确认了才存（duck-echo 开机读这个文件）。"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'voice-echo.json'
            self.client.echo_path = path
            self.assertTrue(self.client.set(echo=True)['echo'])
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'echo': True})
            self.client.set(echo=False)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'echo': False})
            # 旧 duck-echo 不认复读：不报 echo，不存
            self.client.request = lambda m: {'ok': True, 'status': {k: v for k, v in self.state.items() if k != 'echo'}}
            with self.assertRaises(ValueError):
                self.client.set(echo=True)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'echo': False})

    def test_mutating_snapshot_cannot_modify_shared_cache(self):
        self.client.set(listening=True)
        state = self.client.snapshot()
        state['rhythm']['confidence'] = 1
        self.assertEqual(self.client.snapshot()['rhythm']['confidence'],0)

    def test_bad_switches_and_private_transcript_are_rejected(self):
        with self.assertRaises(ValueError):
            self.client.set(listening='true')
        self.client.request = lambda _: {'ok':True,'status':{**self.state,'transcript':'private'}}
        with self.assertRaises(ValueError):
            self.client.set(music=True)
        self.assertFalse(self.client.snapshot()['available'])


class RhythmTests(unittest.TestCase):
    def setUp(self):
        self.status = {'available': True, 'listening': True, 'music': True,
            'rhythm': {'bpm': 120., 'confidence': .9, 'feel': 'lively', 'last_beat': 10., 'age': .02}}
        self.rhythm = audio.MusicRhythm(lambda: self.status, rng=random.Random(1))

    def test_music_produces_small_head_and_body_intents_only(self):
        sends = []
        for n in range(30):
            now = 10+n*.04
            self.status['rhythm']['last_beat'] = 10 + math.floor((now-10)/.5)*.5
            sends += self.rhythm.sample(now, 2.5, 100)
        self.assertEqual({method for method, _ in sends}, {'robot.head', 'robot.mouth', 'robot.sound'})
        self.assertTrue(all(abs(value) <= (.8 if method == "robot.mouth" else .32) for method, params in sends if method != "robot.sound" for value in params.values()))
        self.assertTrue(any(abs(params.get('head_yaw',0)) > .001 for _, params in sends))

    def test_music_does_not_invent_a_beat_and_cleans_once_on_silence(self):
        self.status['rhythm']['confidence'] = 0
        self.assertEqual(self.rhythm.sample(10, 2.5, 100), [])
        self.status['rhythm']['confidence'] = .9
        self.rhythm.sample(10, 2.5, 100)
        self.status['rhythm']['age'] = .8
        stopped = self.rhythm.sample(10.8, 2.5, 100)
        self.assertIn(('robot.mouth', {'open': 0.}), stopped)
        self.assertNotIn('robot.move', dict(stopped))
        self.assertEqual(self.rhythm.sample(10.9, 2.5, 100), [])

    def test_user_head_limit_caps_every_head_axis(self):
        self.rhythm.sample(10, .01, 100)
        self.status['rhythm']['last_beat'] = 11.
        head = dict(self.rhythm.sample(11, .01, 100))['robot.head']
        self.assertTrue(all(abs(value)<=.01 for value in head.values()),head)

    def test_off_unavailable_and_expired_beat_never_move(self):
        for change in ({'listening': False}, {'music': False}, {'available': False},
                       {'rhythm': {**self.status['rhythm'], 'last_beat': 1.}}):
            with self.subTest(change=change):
                self.status.update(change)
                self.rhythm = audio.MusicRhythm(lambda: self.status, rng=random.Random(1))
                self.assertEqual(self.rhythm.sample(10, 2.5, 100), [])
                self.setUp()


class AudioApiTests(PadTestBase):
    def test_audio_switch_uses_component_only_and_publishes_status(self):
        state = {'available':True,'listening':False,'music':False,'rhythm':{}}
        class Audio:
            def snapshot(self):
                return dict(state)
            def set(self, **values):
                state.update(values)
                return dict(state)
            def close(self):
                pass
        self.ops.audio = Audio()
        conn = self.ops.new_conn()
        self.ops.handle({'op':'drive','open':True},conn=conn)
        self.ops.handle({'op':'drive','open':False},conn=conn)
        self.assertIn(conn, self.ops._closed)
        self.ops.handle({'op':'audio','listening':True},conn=conn)
        self.assertIn(conn, self.ops._closed)
        self.assertTrue(self.ops.snapshot(conn=conn)['audio']['listening'])
        self.ops.handle({'op':'audio','echo':True,'denoise':'moderate'},conn=conn)
        status = self.ops.snapshot(conn=conn)['audio']
        self.assertTrue(status['echo'])
        self.assertEqual(status['denoise'], 'moderate')
        self.assertIn(conn, self.ops._closed)
        self.assertFalse(any(method in ('robot.enable','robot.init') for method,_ in self.robot.calls))
        for values in ({'listening':'yes'},{'path':'/tmp/arbitrary'},{'method':'robot.init'}):
            with self.subTest(values=values), self.assertRaises(Refused):
                self.ops.handle({'op':'audio',**values},conn=conn)

    def test_disconnected_media_page_cannot_switch_audio(self):
        conn = self.ops.new_conn()
        self.ops._gone[conn] = 0
        for missing in (None, conn):
            with self.assertRaises(Refused):
                self.ops.handle({'op': 'audio', 'listening': True}, conn=missing)

    def test_missing_audio_service_is_actionable(self):
        conn = self.ops.new_conn()
        self.ops.handle({'op':'drive','open':True},conn=conn)
        with self.assertRaisesRegex(Refused,'语音服务'):
            self.ops.handle({'op':'audio','listening':True},conn=conn)


class ChoreographyTests(unittest.TestCase):
    def run_music(self, bpm, seconds=180):
        state = {'available':True, 'listening':True, 'music':True,
                 'rhythm':{'bpm':bpm, 'confidence':.9, 'feel':'lively', 'age':.01, 'last_beat':10.}}
        g = audio.MusicRhythm(lambda:state, rng=random.Random(23), linear_limit=.025, angular_limit=.1)
        seen, moves, previous = set(), [], None
        sounds = []
        for i in range(int(seconds*50)):
            now=10+i/50
            state['rhythm']['last_beat']=10+math.floor((now-10)*bpm/60)*60/bpm
            out=dict(g.sample(now,.05,12))
            for method,params in out.items():
                validate_event({'t':0.,'method':method,'params':params})
            self.assertLessEqual(max(map(abs,out['robot.head'].values())),.05)
            self.assertLessEqual(out['robot.mouth']['open'],.12)
            self.assertNotIn('robot.move',out)
            self.assertNotIn('robot.pose',out)
            if 'robot.sound' in out:
                sounds.append((now,out['robot.sound']['tag']))
                self.assertLess((g.beats-math.floor(g.beats+1e-8))*60/bpm,.121)
            seen.add((g.head_kind,g.body_kind,g.mouth_kind,g.variant))
        self.assertEqual({v[1] for v in seen},{'still'})
        self.assertEqual({v[0] for v in seen},{'nod','shake','tilt','circle','still'})
        self.assertEqual({v[2] for v in seen},{'sound'})
        self.assertEqual({v[3] for v in seen},{1,2})
        self.assertGreater(len(sounds),20)
        self.assertGreaterEqual(len({tag for _,tag in sounds}),3)
        durations = {'chirp':.32,'greet':.87,'inquire':.61,'coo':1.28,'alarm':.30,'peck':.24}
        for (at,tag),(next_at,_) in zip(sounds,sounds[1:]):
            self.assertGreaterEqual(next_at-at+1e-6,durations[tag]+.06)
        state['rhythm']['confidence']=0
        stop=dict(g.sample(now+.02,.05,12))
        self.assertNotIn('robot.move',stop)
        self.assertEqual(stop['robot.mouth'],{'open':0.})
        self.assertNotIn('robot.pose',stop)
        self.assertEqual(g.sample(now+.04,.05,12),[])

    def test_sound_groups_and_tempo_division(self):
        for bpm, quota in ((60,4),(120,4),(150,4),(180,2),(220,2)):
            g = audio.MusicRhythm(lambda:{}, rng=random.Random(9))
            calls = []
            for beat in range(100):
                g.beats = float(beat)
                out = g._sound(10+beat*60/bpm,bpm)
                if out:
                    calls.append((beat,out[0][1]['tag']))
            for i in range(0,len(calls)-quota,quota):
                group = calls[i:i+quota]
                self.assertEqual(len({tag for _,tag in group}),1)
                self.assertNotEqual(group[-1][1],calls[i+quota][1])
            for (a,_),(b,_) in zip(calls,calls[1:]):
                self.assertIn(b-a,(2,4) if bpm>150 else (1,))

    def test_every_call_opens_mouth_and_closes_after_duration(self):
        g = audio.MusicRhythm(lambda:{}, rng=random.Random(5))
        for bpm in (120,220):
            for beat in range(60):
                g.beats=float(beat)
                now=1000*bpm+beat*60/bpm
                if g._sound(now,bpm):
                    self.assertGreater(g._mouth(now,100),0.)
                    self.assertGreater(g._mouth(now+.08,100),.4)
                    self.assertLessEqual(g._mouth(now+.08,100),.8)
                    self.assertLessEqual(g._mouth(now+.08,12),.12)
                    self.assertEqual(g._mouth(now+.08,0),0.)
                    self.assertEqual(g._mouth(now+g.mouth_duration+.001,100),0.)

    def test_random_combinations_limits_and_cleanup(self):
        self.run_music(120)

    def test_fast_music_divides_without_resetting_each_detected_beat(self):
        self.run_music(220)


if __name__ == '__main__':
    unittest.main()
