import math
import random
import unittest
from studio.audio_interaction import MusicRhythm
from studio.motion_store import validate_event

class ChoreographyTests(unittest.TestCase):
    def run_music(self, bpm, seconds=180):
        state = {'available':True, 'listening':True, 'music':True,
                 'rhythm':{'bpm':bpm, 'confidence':.9, 'feel':'lively', 'age':.01, 'last_beat':10.}}
        g = MusicRhythm(lambda:state, rng=random.Random(23), linear_limit=.025, angular_limit=.1)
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
            g = MusicRhythm(lambda:{}, rng=random.Random(9))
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
        g = MusicRhythm(lambda:{}, rng=random.Random(5))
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
