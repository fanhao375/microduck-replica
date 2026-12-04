"""链路安静判断（deploy/bt_link.py）和写计数的 root 小循环（voice_bluetooth.NO_SNIFF_LOOP）。"""
import importlib.util
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


link = load('bt_link_under_test', HERE / 'deploy' / 'bt_link.py')
vb = load('voice_bt_for_link', HERE / 'deploy' / 'voice_bluetooth.py')


class Clock:
    """假开机时钟：sleep 推进时间；每次 sleep 后按剧本写计数文件（像 root 小循环那样记最后一次变化）。"""
    def __init__(self, path, script, start=1000.0, changed=None):
        self.t, self.path, self.script = start, path, script     # script(t) -> (rx, tx) 或 None（文件没了）
        self.prev, self.changed = None, start if changed is None else changed
        self.write(first=True)

    def write(self, first=False):
        value = self.script(self.t)
        if value is None:
            Path(self.path).unlink(missing_ok=True); return
        if value != self.prev:
            if not first: self.changed = self.t
            self.prev = value
        Path(self.path).write_text('%.2f %d %d %.2f\n' % (self.t, *value, self.changed))

    def clock(self): return self.t

    def sleep(self, seconds):
        self.t += seconds
        self.write()


class WaitQuiet(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, 'acl')

    def run_wait(self, script, changed=None, **kw):
        c = Clock(self.path, script, changed=changed)
        return link.wait_quiet(path=self.path, clock=c.clock, sleep=c.sleep, **kw)

    def test_link_quiet_for_long_opens_immediately(self):
        reason, waited = self.run_wait(lambda t: (100, 200), changed=900.0)     # 100 秒前就不动了
        self.assertEqual(reason, 'quiet'); self.assertEqual(waited, 0.0)

    def test_just_changed_link_waits_two_seconds(self):
        reason, waited = self.run_wait(lambda t: (100, 200))                    # 刚刚还在变
        self.assertEqual(reason, 'quiet'); self.assertAlmostEqual(waited, 2.0, delta=0.3)

    def test_waits_until_traffic_stops(self):
        # 刚连上的 4 秒里一直在收发（实测：编码刚谈好时 5 秒里 77 个包），之后安静
        reason, waited = self.run_wait(lambda t: (int(t * 10), int(t * 10)) if t < 1004 else (10040, 10040))
        self.assertEqual(reason, 'quiet'); self.assertAlmostEqual(waited, 6.0, delta=0.5)

    def test_busy_link_gives_up_at_the_cap(self):
        reason, waited = self.run_wait(lambda t: (int(t * 10), 0), max_wait=5.0)
        self.assertEqual(reason, 'busy'); self.assertAlmostEqual(waited, 5.0, delta=0.3)

    def test_missing_counters_fall_back_to_a_fixed_wait(self):
        reason, waited = self.run_wait(lambda t: None)
        self.assertEqual(reason, 'fallback'); self.assertAlmostEqual(waited, link.FALLBACK_SECONDS, delta=0.3)
        reason, waited = self.run_wait(lambda t: None, fallback=0)              # 语音服务：读不到就不等
        self.assertEqual((reason, waited), ('fallback', 0.0))

    def test_counters_vanishing_midway_finish_on_the_fixed_wait_from_the_start(self):
        reason, waited = self.run_wait(lambda t: (int(t * 10), 0) if t < 1003 else None)
        self.assertEqual(reason, 'fallback'); self.assertAlmostEqual(waited, link.FALLBACK_SECONDS, delta=0.3)

    def test_stop_ends_the_wait(self):
        reason, _ = self.run_wait(lambda t: (int(t * 10), 0), stop=lambda: True)
        self.assertEqual(reason, 'stopped')

    def test_stale_or_garbled_files_count_as_missing(self):
        Path(self.path).write_text('1000.00 5 6 990.00\n')
        self.assertEqual(link.read_state(self.path, now=1001.0), 11.0)
        self.assertIsNone(link.read_state(self.path, now=1000.0 + link.STALE_SECONDS + 1))   # 循环停了
        self.assertIsNone(link.read_state(self.path, now=999.0))                             # 时间对不上
        Path(self.path).write_text('1000.00 5 6\n')                                          # 老格式（没有变化时间）
        self.assertIsNone(link.read_state(self.path, now=1000.0))
        Path(self.path).write_text('garbage\n')
        self.assertIsNone(link.read_state(self.path, now=1000.0))
        self.assertIsNone(link.read_state(os.path.join(self.dir.name, 'missing'), now=1000.0))


class RootLoopWritesWhatBtLinkReads(unittest.TestCase):
    """跑真的 drop-in 循环（假 hciconfig、临时目录），确认写出来的正好是 bt_link 读的格式。"""

    @unittest.skipUnless(os.path.exists('/proc/uptime'), 'needs Linux /proc/uptime')
    def test_loop_output_parses(self):
        self._run()

    def test_loop_output_parses_with_a_fake_uptime(self):
        self._run(fake_uptime=True)

    def _run(self, fake_uptime=False):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / 'hciconfig'
            fake.write_text('#!/bin/sh\n'
                            'if [ "$2" = lp ]; then echo "\tLink policy: RSWITCH "; exit 0; fi\n'
                            'printf "hci0:\\tType: Primary  Bus: UART\\n\\tUP RUNNING PSCAN \\n'
                            '\\tRX bytes:17723 acl:35 sco:0 events:557 errors:0\\n'
                            '\\tTX bytes:4434 acl:45 sco:0 commands:85 errors:0\\n"\n')
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
            out = Path(d) / 'run'
            script = vb.NO_SNIFF_LOOP.replace('/usr/bin/hciconfig', str(fake)).replace('/run/microduck-bt', str(out))
            if fake_uptime:
                (Path(d) / 'uptime').write_text('1234.56 99.00\n')
                script = script.replace('/proc/uptime', str(Path(d) / 'uptime'))
            # 跟 bluealsa 服务一样 UMask=0077 起：计数文件也得是谁都能读（语音服务以 radxa 读）
            proc = subprocess.Popen(['sh', '-c', 'umask 077; ' + script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(40):
                    if (out / 'acl').exists(): break
                    subprocess.run(['sleep', '0.1'])
            finally:
                proc.kill(); proc.wait()
            text = (out / 'acl').read_text()
            fields = text.split()
            self.assertEqual(fields[1:3], ['35', '45'], text)
            self.assertAlmostEqual(link.read_state(str(out / 'acl'), now=float(fields[0]) + 0.1), 0.1, delta=0.6)
            self.assertEqual(oct((out).stat().st_mode & 0o777), '0o755')
            self.assertEqual(oct((out / 'acl').stat().st_mode & 0o777), '0o644')


class SameRulesInDuckEcho(unittest.TestCase):
    """语音服务（duck-echo/continuous_audio.py）里的精简实现：常数和文件位置跟这里一致。"""

    def test_constants_match(self):
        source = (HERE.parent / 'duck-echo' / 'continuous_audio.py').read_text(encoding='utf-8')
        for name in ('COUNTERS', 'QUIET_SECONDS', 'STALE_SECONDS', 'FALLBACK_SECONDS', 'MAX_WAIT'):
            value = getattr(link, name)
            self.assertIn('BT_LINK_%s = %r' % (name, value), source, name)


if __name__ == '__main__':
    unittest.main()
