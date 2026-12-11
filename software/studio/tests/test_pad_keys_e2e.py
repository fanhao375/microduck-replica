"""「手柄 → 按键设置」：真 Studio + 假主程序 + 无头 Edge。

小助手（root）和 padd 都换成假的：pad_keys_set 把设置写进假根目录、马上写 padd 的回执（像 padd 1 秒内读到）；
实时按键从 fake-live.json 来（像 padd 旁路推的）；按键测试的租约只回「开着」。真的 padd 规则在 Rust 单元测试和
real-daemon 试验台里测，小助手在 tests/test_helper_pad_keys.py 里测。

核对：四组 + 锁定的键都在、侧栏亮「手柄」、图上每个键都有引线、出厂键对、选中描黄；按住 LB 再按 A 抓到组合键并存进文件；
从下拉选一个有功能的键就直接换（带撤销），下拉里没有 R3，锁定的键里有 R3（语音）；摇杆没有轴管走路前后时不存；按键测试说明对；手柄页的旧折叠换成入口；动作页键帽换成链接、键名照按键设置；
手机宽度不横向溢出；没有浏览器报错。第二个测试：还没存过设置、padd 自带的那份有重复（旧「动作」页绑的键 + 出厂键），
页面说清要整理什么，按手柄上的键就换、存下的文件没有重复。截图在 PAD_KEYS_E2E_DIR/shots（不设就在临时目录、跑完删）。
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
                              'key_test': False, 'config': cfg,
                              'features': ['keys', 'combos', 'toggles', 'sticks', 'key_test', 'slow', 'multi_key']}}),
                 encoding='utf-8')   # 公版 control.69 的 padd（.68 没有 multi_key：下面 test_z 那个场景）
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
                    rpc(rd, 'fake.set', {'control_features': FEATURES65, 'build': 'replica-0232-feetech-control.69',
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
        self.assertIs(r['multiKey'], True)                     # 假 padd 报的是 control.69 的回执
        self.assertFalse(r['tidyShown'])                      # 出厂那份没有要整理的
        self.assertEqual(r['callouts'], sorted(['south', 'east', 'west', 'north', 'lb', 'rb', 'du', 'dd', 'dl', 'dr', 'l3', 'r3',
                                                'lt', 'rt', 'ls', 'rs', 'start', 'select']))
        rows = r['factoryRows']
        self.assertEqual((rows['倒立'], rows['跳跃']), ('十字左', 'L3'))
        self.assertEqual((rows['前滚翻'], rows['追激光'], rows['慢速档（按住时走路速度减半）']), ('X', '不用', '不用'))
        self.assertEqual(r['comboSaved'], 'toggle:laser_track')
        self.assertEqual(r['modifiers'], ['lb'])
        self.assertIn('A 原来是「捡东西」，已换成「前滚翻」；X 改成不用', r['conflictText'])
        self.assertFalse(r['r3Option'])
        self.assertEqual(r['afterSwap'], {'south': 'do:roulade', 'west': None})
        self.assertEqual(r['afterUndo'], {'south': 'do:ground_pick', 'west': 'do:roulade'})
        self.assertEqual(r['lockedRows'], ['Start', 'Select', 'R3'])
        self.assertIn('语音', r['r3Callout'])
        self.assertTrue(r['stickRefused'])
        self.assertIn('LB + A：追激光', r['testLines'])
        self.assertTrue(any('左摇杆 上下' in line and '走路前后' in line for line in r['testLines']), r['testLines'])
        self.assertEqual(r['padOldPanels'], [])
        self.assertEqual((r['actionsKeycaps'], r['actionsLink']), (0, '#/pad-keys'))
        self.assertEqual(r['actionsRouladeKey'], 'X')                   # 换到 A 以后又撤销了：回到 X
        self.assertEqual(r['actionsEmotions'], 13)          # 假主程序报了 13 个官方情绪：动作页都列出来
        self.assertEqual(r['actionsEmotionsMissing'], 0)
        self.assertEqual(r['actionsLayout'], {'same': True, 'fits': True, 'scrolls': True})   # 动作再多也是一个框，框里滚
        self.assertEqual(r['actionsEmotionFilter'], [13, '前滚翻'])   # 筛选只动右边的列表，左边还是选中的那个
        self.assertTrue(r['mobileFits'])

    def test_z_legacy_duplicates(self):
        """12-08 真机：还没存过自己的设置，padd 自带的按键有重复（旧「动作」页把 RB 绑成跳跃、A 绑成倒立，
        出厂又在 L3 / 十字左放了这两个）；以前每次「改」都被「放在了两个键上」拦住。control.68 的 padd（没有 multi_key）。"""
        from studio import pad_keys
        legacy = pad_keys.factory()
        legacy['keys'].update({'rb': 'do:hop_stable', 'south': 'do:handstand'})
        (self.duck / 'etc/robot/feetech-ft5/pad-keys.json').unlink(missing_ok=True)
        (self.duck / 'run/padd/pad-keys.json').write_text(json.dumps({'schema': pad_keys.STATE_SCHEMA, 'pid': 1,
            'path': pad_keys.FILE, 'source': 'legacy', 'error': None, 'key_test': False, 'config': legacy,
            'features': ['keys', 'combos', 'toggles', 'sticks', 'key_test', 'slow']}), encoding='utf-8')
        result = subprocess.run([NODE, str(HERE / 'pad_keys_legacy_e2e.mjs'), '--url', f'http://127.0.0.1:{self.web}/',
                                 '--cdp', str(self.cdp), '--shots', str(self.dir / 'shots'),
                                 '--live', str(self.duck / 'fake-live.json'),
                                 '--keys', str(self.duck / 'etc/robot/feetech-ft5/pad-keys.json')],
                                cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=240)
        (self.dir / 'node-legacy.out').write_text(result.stdout or '', encoding='utf-8')
        self.assertEqual(result.returncode, 0, f'{result.stderr[-4000:]}\n测试日志：{self.dir}')
        r = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(r['errors'], [])
        self.assertIn('「跳跃」原来在 RB 和 L3 上，留下 RB，L3 改成不用', r['tidy'])
        self.assertIn('「倒立」原来在 A 和 十字左 上，留下 A，十字左 改成不用', r['tidy'])
        self.assertEqual((r['caps']['跳跃'], r['caps']['倒立']), ('RB', 'A'))
        self.assertIn('RT 原来是「张嘴 + 嘎一声」，已换成「追激光」', r['note'])
        keys = r['file']['keys']
        self.assertEqual(keys['rt'], 'toggle:laser_track')
        self.assertNotIn('r3', keys)
        self.assertEqual(len(set(keys.values())), len(keys))                 # 一个功能只在一个键上
        self.assertEqual((keys['rb'], keys['south']), ('do:hop_stable', 'do:handstand'))
        self.assertFalse(r['tidyAfter'])


if __name__ == '__main__':
    unittest.main()
