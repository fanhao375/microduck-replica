"""health.py: the engine runs it for update.status and for the post-swap gate (issue #74)."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import health

APP_JS=b'console.log("studio")\n'
IDS={'robotd':{'MainPID':'10','InvocationID':'a'},'padd':{'MainPID':'11','InvocationID':'b'}}

class Fake:
    """systemctl / Studio / duck-echo as seen by health.py; studio_up: how many Studio checks fail first."""
    def __init__(self,root,current,studio_down=0,ids=IDS):
        self.root,self.current,self.studio_down,self.ids=root,current,studio_down,ids
        self.units=[];self.urls=[];self.sleeps=0
    def unit(self,name):
        self.units.append(name)
        return dict(self.ids.get(name,{'MainPID':'1'}))
    def urlopen(self,url,timeout):
        self.urls.append(url)
        if url.endswith('/healthz'):
            if self.studio_down:
                self.studio_down-=1
                raise ConnectionRefusedError('Studio not listening yet')
            return io.BytesIO(json.dumps({'suite_version':'2026.12.9','runtime_root':str(self.current)}).encode())
        return io.BytesIO(APP_JS)
    def json_socket(self,path,body):
        return {'ok':True,'status':{'runtime_root':str(self.current),'voice_ready':True}}
    def sleep(self,seconds): self.sleeps+=1

class HealthProbe(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); root=Path(self.tmp.name)
        current=root/'software/releases/2026.12.9'; current.mkdir(parents=True)
        (current/'suite-version.json').write_text(json.dumps({'version':'2026.12.9',
            'files':{'studio/web/app.js':hashlib.sha256(APP_JS).hexdigest()}}))
        for name in ('resources-manifest.json','models/vosk-model-small-cn-0.22/am/final.mdl','asr-deps/vosk/__init__.py'):
            (root/'resources'/name).parent.mkdir(parents=True,exist_ok=True); (root/'resources'/name).write_text('x')
        self.root,self.current=root,current.resolve()
        self.marker=root/'run/installing'; self.baseline=root/'run/protected-services.json'
        self.marker.parent.mkdir()

    def tearDown(self): self.tmp.cleanup()

    def run_probe(self,fake,clock=None):
        patches=[mock.patch.object(health,'CURRENT',str(self.current)),mock.patch.object(health,'RESOURCES',str(self.root/'resources')),
                 mock.patch.object(health,'BASELINE',str(self.baseline)),mock.patch.object(health,'unit',fake.unit),
                 mock.patch.object(health,'urlopen',fake.urlopen),mock.patch.object(health,'json_socket',fake.json_socket),
                 mock.patch.object(health.time,'sleep',fake.sleep)]
        if clock: patches.append(mock.patch.object(health.time,'monotonic',clock))
        for p in patches: p.start()
        try: return health.probe(str(self.marker))
        finally:
            for p in reversed(patches): p.stop()

    def install(self,baseline=IDS):
        self.marker.write_text('job')
        if baseline is not None: self.baseline.write_text(json.dumps(baseline))

    # ---------- update.status (no install marker): one quick check ----------

    def test_status_after_reboot_without_a_baseline_is_one_quick_healthy_check(self):
        fake=Fake(self.root,self.current)
        self.assertTrue(self.run_probe(fake))
        self.assertEqual(fake.units,['microduck-studio','duck-echo'])          # robotd / padd not compared
        self.assertEqual(len(fake.urls),2)
        self.assertEqual(fake.sleeps,0)

    def test_status_ignores_a_stale_baseline(self):
        self.baseline.write_text(json.dumps({'robotd':{'MainPID':'99'},'padd':{}}))   # driver install restarted robotd since
        fake=Fake(self.root,self.current)
        self.assertTrue(self.run_probe(fake))
        self.assertNotIn('robotd',fake.units)

    def test_status_with_studio_down_fails_at_once_instead_of_waiting(self):
        fake=Fake(self.root,self.current,studio_down=1000)
        with self.assertRaises(ConnectionRefusedError):
            self.run_probe(fake)
        self.assertEqual((len(fake.urls),fake.sleeps),(1,0))

    # ---------- install gate (marker present): waits for the new Studio, as before ----------

    def test_install_gate_waits_for_studio_to_come_up(self):
        self.install()
        fake=Fake(self.root,self.current,studio_down=5)
        self.assertTrue(self.run_probe(fake))
        self.assertEqual(fake.sleeps,5)
        self.assertIn('robotd',fake.units)

    def test_install_gate_gives_up_after_80_seconds(self):
        self.install()
        fake=Fake(self.root,self.current,studio_down=10**6)
        now=[0.0]
        def clock():
            now[0]+=0.5
            return now[0]
        with self.assertRaises(ConnectionRefusedError):
            self.run_probe(fake,clock)
        self.assertGreaterEqual(now[0],80)
        self.assertGreater(fake.sleeps,100)

    def test_install_gate_without_a_baseline_fails_at_once(self):
        """Also the status refresh control.py makes after writing the marker but before its preflight records the
        baseline (first online install after a reboot): it must answer within control.py's 5 s, not loop 80 s."""
        self.install(baseline=None)
        fake=Fake(self.root,self.current)
        with self.assertRaisesRegex(health.Permanent,'not recorded'):
            self.run_probe(fake)
        self.assertEqual((fake.urls,fake.sleeps),([],0))

    def test_install_gate_with_changed_robotd_fails_at_once(self):
        self.install(baseline={'robotd':{'MainPID':'99'},'padd':IDS['padd']})
        fake=Fake(self.root,self.current)
        with self.assertRaisesRegex(health.Permanent,'changed'):
            self.run_probe(fake)
        self.assertEqual(fake.sleeps,0)

    def test_bootstrap_and_control_keep_their_entry_points(self):
        self.assertEqual(health.MARKER,'/run/microduck-updater/installing')
        from service import DEFAULT_CONFIG
        self.assertEqual(DEFAULT_CONFIG['marker'],health.MARKER)            # control.py writes exactly this marker
        self.assertEqual(health.BASELINE,str(Path(DEFAULT_CONFIG['marker']).parent/'protected-services.json').replace('\\','/'))
        source=(Path(health.__file__).read_text(encoding='utf-8'))
        self.assertIn("if __name__=='__main__':\n    try: probe()",source)

if __name__=='__main__': unittest.main()
