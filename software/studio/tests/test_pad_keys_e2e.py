"""「手柄 → 按键设置」：真 Studio + 假主程序 + 无头 Edge。

小助手（root）和 padd 都换成假的：pad_keys_set 把设置写进假根目录、马上写 padd 的回执（像 padd 1 秒内读到）；
实时按键从 fake-live.json 来（像 padd 旁路推的）；按键测试的租约只回「开着」。真的 padd 规则在 Rust 单元测试和
real-daemon 试验台里测，小助手在 tests/test_helper_pad_keys.py 里测。

核对：四组 + 锁定的键都在、侧栏亮「手柄」、图上每个键都有引线、出厂键对、选中描黄；按住 LB 再按 A 抓到组合键并存进文件；
冲突时互换；摇杆没有轴管走路前后时不存；按键测试说明对；手柄页的旧折叠换成入口；动作页键帽换成链接、键名照按键设置；
手机宽度不横向溢出；没有浏览器报错。截图在 PAD_KEYS_E2E_DIR/shots（不设就在临时目录、跑完删）。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.test_vpad_e2e import EDGE, NODE, ROOT, HERE, _kill, _node_ok, _port, _wait_http
from tests.test_play_e2e import CONFIG, FEATURES65, rpc
from studio.emotions import NAMES as EMOTION_NAMES

BOOT = r'''import json, sys, pathlib
sys.path[:0] = [{root!r}, {deps!r}]
DUCK = pathlib.Path({duck!r})
from studio import helper, pad_keys, pad
def write_state(cfg, source):
    p = DUCK / 'run/padd/pad-keys.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({{'schema': pad_keys.STATE_SCHEMA, 'pid': 1, 'path': pad_keys.FILE, 'source': source, 'error': None,
                              'key_test': False, 'config': cfg}}), encoding='utf-8')
def fake_set(by, config):
    p = DUCK / 'etc/robot/feetech-ft5/pad-keys.json'
    if config is None:
        p.unlink(missing_ok=True); write_state(pad_keys.factory(), 'legacy')
    else:
        p.write_text(json.dumps(config), encoding='utf-8'); write_state(config, 'file')
    return True, 'ok', {{'exit': 0, 'changed': True}}
helper.pad_keys_set = fake_set
async def fake_test(self, on):
    return {{'key_test': on is True}}
pad_keys.PadKeys.key_test = fake_test
original = pad.PadOps.snapshot
def snapshot(self, robot=None, conn=None):
    out = original(self, robot=robot, conn=conn)
    f = DUCK / 'fake-live.json'
    try:
        out['live'] = {{**(out.get('live') or {{}}), **json.loads(f.read_text(encoding='utf-8'))}}
    except (OSError, ValueError):
        pass
    return out
pad.PadOps.snapshot = snapshot
write_state(pad_keys.factory(), 'legacy')
from studio.__main__ import main
main(sys.argv[1:])
'''


@unittest.skipUnless(_node_ok() and EDGE and os.environ.get('STUDIO_E2E', '1') != '0',
                     '需要 Node >=22 和 Edge；STUDIO_E2E=0 时跳过浏览器测试')
class PadKeysE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keep = os.environ.get('PAD_KEYS_E2E_DIR')
        cls.dir = Path(cls.keep or tempfile.mkdtemp(prefix='pad-keys-e2e-')).resolve()
        cls.dir.mkdir(parents=True, exist_ok=True)
        cls.duck = cls.dir / 'duck'
        (cls.duck / 'etc/robot/feetech-ft5').mkdir(parents=True, exist_ok=True)
        (cls.duck / 'etc/robot/feetech-ft5/robotd.toml').write_text(CONFIG, encoding='utf-8')
        (cls.duck / 'etc/robot/feetech-ft5/pad-keys.json').unlink(missing_ok=True)
        rd, cfg, web, cdp = (_port(p) for p in (17171, 17172, 18231, 9471))
        cls.web, cls.cdp = web, cdp
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        cls.procs, cls.streams = [], []

        def output(name):
            stream = open(cls.dir / name, 'w', encoding='utf-8'); cls.streams.append(stream); return stream
        try:
            cls.procs.append(subprocess.Popen([sys.executable, '-I', str(ROOT / 'dev/fake_robotd.py'), '--fixture',
                str(HERE / 'fixtures/now-20261018.jsonl'), '--posture', 'limp', '--robotd-port', str(rd),
                '--configd-port', str(cfg)], cwd=ROOT, env=env, stdout=output('fake.out'), stderr=subprocess.STDOUT))
            for _ in range(100):
                try:
                    rpc(rd, 'fake.set', {'control_features': FEATURES65, 'build': 'replica-0232-feetech-control.68',
                                         'emotions': list(EMOTION_NAMES)})
                    break
                except OSError:
                    time.sleep(0.1)
            boot = cls.dir / 'boot.py'
            boot.write_text(BOOT.format(root=str(ROOT), deps=str(ROOT / 'deps'), duck=str(cls.duck)), encoding='utf-8')
            cls.procs.append(subprocess.Popen([sys.executable, '-I', str(boot), '--listen', f'127.0.0.1:{web}',
                '--robotd', f'tcp:127.0.0.1:{rd}', '--configd', f'tcp:127.0.0.1:{cfg}', '--dev-duck-root', str(cls.duck),
                '--duck-label', '按键测试鸭', '--dev-autologin', '--state-dir', str(cls.dir / 'state'),
                '--log-dir', str(cls.dir / 'logs')], cwd=ROOT, env=env, stdout=output('studio.out'), stderr=subprocess.STDOUT))
            _wait_http(f'http://127.0.0.1:{web}/healthz', '按键设置测试 Studio')
            cls.procs.append(subprocess.Popen([EDGE, '--headless=new', '--disable-gpu', '--no-sandbox', '--no-first-run',
                '--no-default-browser-check', f'--remote-debugging-port={cdp}', f'--user-data-dir={cls.dir / "edge"}',
                'about:blank'], stdout=output('edge.out'), stderr=subprocess.STDOUT))
            _wait_http(f'http://127.0.0.1:{cdp}/json/version', '按键设置测试 Edge', timeout=60)
        except Exception:
            cls.tearDownClass(); raise

    @classmethod
    def tearDownClass(cls):
        for process in getattr(cls, 'procs', []): _kill(process)
        for stream in getattr(cls, 'streams', []): stream.close()
        if not cls.keep and cls.dir.name.startswith('pad-keys-e2e-') and cls.dir.parent == Path(tempfile.gettempdir()).resolve():
            shutil.rmtree(cls.dir, ignore_errors=True)

    def test_page(self):
        result = subprocess.run([NODE, str(HERE / 'pad_keys_e2e.mjs'), '--url', f'http://127.0.0.1:{self.web}/',
                                 '--cdp', str(self.cdp), '--shots', str(self.dir / 'shots'),
                                 '--live', str(self.duck / 'fake-live.json'),
                                 '--keys', str(self.duck / 'etc/robot/feetech-ft5/pad-keys.json')],
                                cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=240)
        (self.dir / 'node.out').write_text(result.stdout or '', encoding='utf-8')
        (self.dir / 'node.err').write_text(result.stderr or '', encoding='utf-8')
        self.assertEqual(result.returncode, 0, f'{result.stderr[-4000:]}\n测试日志：{self.dir}')
        r = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(r['errors'], [])
        self.assertEqual(r['groups'], ['走路', '动作', '情绪', '开关', '系统', '锁定的键'])
        self.assertEqual(r['current'], '手柄')
        self.assertTrue(r['legacyNote'])
        self.assertEqual(r['callouts'], sorted(['south', 'east', 'west', 'north', 'lb', 'rb', 'du', 'dd', 'dl', 'dr', 'l3', 'r3',
                                                'lt', 'rt', 'ls', 'rs', 'start', 'select']))
        rows = r['factoryRows']
        self.assertEqual((rows['倒立'], rows['跳跃']), ('十字左', 'L3'))
        self.assertEqual((rows['前滚翻'], rows['追激光'], rows['慢速档（按住时走路速度减半）']), ('X', '不用', '不用'))
        self.assertEqual(r['comboSaved'], 'toggle:laser_track')
        self.assertEqual(r['modifiers'], ['lb'])
        self.assertIn('互换', r['conflictText'])
        self.assertEqual(r['afterSwap'], {'south': 'do:roulade', 'west': 'do:ground_pick'})
        self.assertTrue(r['stickRefused'])
        self.assertIn('LB + A：追激光', r['testLines'])
        self.assertTrue(any('左摇杆 上下' in line and '走路前后' in line for line in r['testLines']), r['testLines'])
        self.assertEqual(r['padOldPanels'], [])
        self.assertEqual((r['actionsKeycaps'], r['actionsLink']), (0, '#/pad-keys'))
        self.assertEqual(r['actionsRouladeKey'], 'A')
        self.assertEqual(r['actionsEmotions'], 13)          # 假主程序报了 13 个官方情绪：动作页都列出来
        self.assertEqual(r['actionsEmotionsMissing'], 0)
        self.assertEqual(r['actionsLayout'], {'same': True, 'fits': True, 'scrolls': True})   # 动作再多也是一个框，框里滚
        self.assertEqual(r['actionsEmotionFilter'], [13, '前滚翻'])   # 筛选只动右边的列表，左边还是选中的那个
        self.assertTrue(r['mobileFits'])


if __name__ == '__main__':
    unittest.main()
