"""「玩法」页：真 Studio + 假主程序（报 control.66 的能力）+ 无头 Edge 画出来，桌面 / 手机各截一张。

看页面能不能正常画出来、侧栏有「玩法」、四个玩法和小习惯都在、开关状态对得上、手机宽度不横向溢出、没有浏览器报错。
真的点追激光的开关（假主程序照真的只在 robot.mode 里报开没开、实时状态里不带 laser 那一块——只看实时状态的页面
就会一直显示「关着」），看标签翻成「开着」再翻回「关着」；配置里有手写的 [laser] v_min = 0 时开关照样能用，
只有设置那一块锁着；允许合唱 / 东张西望标「马上生效」。
写配置要 root 小助手，这里不测（tests/test_helper_play.py、tests/test_play.py 管）。
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_vpad_e2e import EDGE, NODE, ROOT, HERE, _kill, _node_ok, _port, _wait_http

FEATURES64 = {"laser_track": True, "follow": True, "autonomous": True, "quiet_defaults": True, "skill_feetech_p": True}
# control.66：玩法马上生效、激光颜色、摄像头曝光上限
FEATURES65 = {**FEATURES64, "live_play": True, "laser_color": True, "camera_ae": True}
CONFIG = '''["bus"]
"protocol" = "feetech"

["audio"]
"enabled" = true
"device" = "plughw:aic3104"

# Microduck Studio「玩法」页写的这一段；在 Studio 里恢复默认会整段删掉
[follow]
target = "person"

[laser]
v_min = 0
'''


def rpc(port, method, params):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall((json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n").encode())
        return json.loads(s.makefile().readline())


@unittest.skipUnless(_node_ok() and EDGE and os.environ.get('STUDIO_E2E', '1') != '0',
                     '需要 Node >=22 和 Edge；STUDIO_E2E=0 时跳过浏览器测试')
class PlayE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keep = os.environ.get('PLAY_E2E_DIR')
        cls.dir = Path(cls.keep or tempfile.mkdtemp(prefix='play-e2e-')).resolve()
        cls.dir.mkdir(parents=True, exist_ok=True)
        root = cls.dir / 'duck'
        (root / 'etc/robot/feetech-ft5').mkdir(parents=True, exist_ok=True)
        (root / 'etc/robot/feetech-ft5/robotd.toml').write_text(CONFIG, encoding='utf-8')
        rd, cfg, web, cdp = (_port(p) for p in (17161, 17162, 18221, 9461))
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
                    rpc(rd, 'fake.set', {'control_features': FEATURES65})
                    break
                except OSError:
                    import time; time.sleep(0.1)
            boot = cls.dir / 'boot.py'
            boot.write_text(f'import sys\nsys.path[:0]=[{str(ROOT)!r},{str(ROOT / "deps")!r}]\n'
                            'from studio.__main__ import main\nmain(sys.argv[1:])\n', encoding='utf-8')
            cls.procs.append(subprocess.Popen([sys.executable, '-I', str(boot), '--listen', f'127.0.0.1:{web}',
                '--robotd', f'tcp:127.0.0.1:{rd}', '--configd', f'tcp:127.0.0.1:{cfg}', '--dev-duck-root', str(root),
                '--duck-label', '玩法测试鸭', '--dev-autologin', '--state-dir', str(cls.dir / 'state'),
                '--log-dir', str(cls.dir / 'logs')], cwd=ROOT, env=env, stdout=output('studio.out'), stderr=subprocess.STDOUT))
            _wait_http(f'http://127.0.0.1:{web}/healthz', '玩法测试 Studio')
            cls.procs.append(subprocess.Popen([EDGE, '--headless=new', '--disable-gpu', '--no-sandbox', '--no-first-run',
                '--no-default-browser-check', f'--remote-debugging-port={cdp}', f'--user-data-dir={cls.dir / "edge"}',
                'about:blank'], stdout=output('edge.out'), stderr=subprocess.STDOUT))
            _wait_http(f'http://127.0.0.1:{cdp}/json/version', '玩法测试 Edge', timeout=60)
        except Exception:
            cls.tearDownClass(); raise

    @classmethod
    def tearDownClass(cls):
        for process in getattr(cls, 'procs', []): _kill(process)
        for stream in getattr(cls, 'streams', []): stream.close()
        if not cls.keep and cls.dir.name.startswith('play-e2e-') and cls.dir.parent == Path(tempfile.gettempdir()).resolve():
            shutil.rmtree(cls.dir, ignore_errors=True)

    def test_page_renders_with_every_switch(self):
        result = subprocess.run([NODE, str(HERE / 'play_e2e.mjs'), '--url', f'http://127.0.0.1:{self.web}/',
                                 '--cdp', str(self.cdp), '--shots', str(self.dir / 'shots')],
                                cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=180)
        (self.dir / 'node.out').write_text(result.stdout or '', encoding='utf-8')
        (self.dir / 'node.err').write_text(result.stderr or '', encoding='utf-8')
        self.assertEqual(result.returncode, 0, f'{result.stderr[-4000:]}\n测试日志：{self.dir}')
        report = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(report['errors'], [])
        self.assertTrue(report['mobileFits'])
        self.assertIn('玩法', report['nav'])
        self.assertEqual(report['current'], '玩法')
        self.assertEqual(report['cards'], ['追激光', '跟随', '自主', '合唱', '东张西望', '开机打招呼'])
        sw = {s['label']: s for s in report['switches']}
        self.assertEqual(sw['东张西望']['on'], 'false')           # control.66：没写就是关
        self.assertFalse(sw['东张西望']['disabled'])
        self.assertEqual(sw['开机打招呼']['on'], 'true')          # 卡上原来的 control.48 也有，默认开
        self.assertEqual(sw['允许合唱']['on'], 'false')
        # 点了开关，标签跟着主程序的回答翻过来、再翻回去（不用刷新页面）
        self.assertEqual(report['laserFlip'], ['关着', '开着', '关着'], report.get('laserTrace'))
        self.assertTrue(report['laserCustomized'])          # 手写的 [laser] 段：设置锁着、写明开关照常
        self.assertEqual(report['liveBadges'], {'允许合唱': '马上生效', '东张西望': '马上生效'})


if __name__ == '__main__':
    unittest.main()
