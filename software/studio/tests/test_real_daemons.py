"""配套驱动安装器发给原生程序的每一条消息，对着真的 robotd / padd / mediad 程序跑一遍。

普通测试里的 robotd / padd / mediad 都是假的：2026-12-05 duck-3369 上安装和自动退回都卡在 robotd 的 hello
（官方 0.15 起 HelloParams 要求 api_version，安装器不带），假 robotd 不看 params，所以测试一直是绿的。

这里的程序是真的（AArch64 发布产物，在 WSL 里用 qemu-aarch64、以公版 1104 镜像的根文件系统为库根跑起来，
见 tests/real_daemons_harness.sh）。没有环境变量 MICRODUCK_REAL_ROOT 时整份跳过（平时的测试不受影响）。

harness 每起一组程序跑一次本文件，用环境变量告诉它现在跑的是什么：
  MICRODUCK_REAL_ROOT    chroot 的根（主机上的路径；套接字都在它下面的 /run 里）
  REAL_ROBOTD_SHA        正在跑的 robotd 的 sha256；REAL_ROBOTD_API 它真正的接口号；REAL_MODE commissioning / motion
  REAL_ROBOTD_LABEL      名字（control.48、control.49 …），只用于输出
  REAL_PADD              1 = padd 在跑（/run/padd/mapping.sock）；REAL_PADD_KEYS 1 = 它是带按键设置的 padd（control.68 起）
  REAL_MEDIA_API         mediad 在跑时它的接口号（/run/mediad/media.sock）

覆盖什么、不覆盖什么（也写在 harness 里）：没有舵机，robotd 停在 waiting_for_bus，所以「门」(gate) 只能核到
它确实读了真回包并在第一道检查上拒绝；进程身份（/proc/<pid>/exe 在 qemu 下是 qemu 本身）和 systemd 部分换成桩。
"""
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import time
import types
import unittest

ROOT = os.environ.get('MICRODUCK_REAL_ROOT')
HERE = Path(__file__).resolve().parents[1]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


if ROOT:
    H = load('microduck_helper_real', HERE / 'deploy/microduck-helper')
    N = load('native_update_real', HERE / 'deploy/native_update.py')
    C = load('controller_bundle_real', HERE / 'deploy/controller_bundle.py')

ROBOTD_SHA = os.environ.get('REAL_ROBOTD_SHA', '')
ROBOTD_API = int(os.environ.get('REAL_ROBOTD_API', '0') or 0)
MODE = os.environ.get('REAL_MODE', '')
LABEL = os.environ.get('REAL_ROBOTD_LABEL', '?')
GATE_REFUSAL = {'commissioning': '标定模式未确认新鲜反馈和全部失能', 'motion': '主程序尚未确认十五关节新鲜反馈和全部失能'}
OLD_HELLO_ERROR = "hello：{'code': -32602, 'message': 'missing field `api_version`'}"


def report(what, value):
    print('REAL[%s/%s] %s: %s' % (LABEL, MODE, what, json.dumps(value, ensure_ascii=False, sort_keys=True)[:1500]),
          flush=True)


if ROOT:
    class RealCtx(H.Ctx):
        """真的 robotd 套接字、真的 deployment-info；systemctl 是桩，时钟走得快（不用真等 40 秒）。"""
        def __init__(self):
            super().__init__(root=ROOT, stdin=io.BytesIO(), stdout=io.BytesIO(), env={})
            self.clock = 0.0
            self.commands = []

        def now(self):
            return self.clock

        def sleep(self, seconds):
            # 每次重试让时钟多走一些：40 秒的核验窗口只重试几轮（目标主程序每轮都真跑一次 deployment-info）
            self.clock += max(seconds, 10.0)
            time.sleep(min(seconds, .1))

        def run(self, argv, input=None, timeout=15.0):
            self.commands.append(list(argv))
            if argv[:2] == ['systemctl', 'start']:
                return 0, '', ''
            if len(argv) == 2 and argv[1] == 'deployment-info':
                # 和卡上一样：最小环境（helper 的 CHILD_ENV），在镜像根里跑那份程序
                env = ['%s=%s' % pair for pair in H.CHILD_ENV.items()]
                done = subprocess.run(['chroot', ROOT, '/usr/bin/env', '-i', *env, argv[0], 'deployment-info'],
                                      capture_output=True, timeout=120)
                return done.returncode, done.stdout.decode('utf-8', 'replace'), done.stderr.decode('utf-8', 'replace')
            raise AssertionError('real-daemon test does not run ' + repr(argv))


def transaction(ctx):
    """真的 BundleTransaction.robot_verify：只把 systemd / /proc 身份换成桩（qemu 下 /proc/<pid>/exe 是 qemu）。"""
    op = H.Op(ctx, 'robotd-update')
    tx = C.BundleTransaction.__new__(C.BundleTransaction)
    tx.h, tx.op, tx.ctx, tx.release = H, op, ctx, '/opt/microduck/software/releases/real-daemon-test'
    tx.legacy = types.SimpleNamespace(**vars(N))
    tx.base = N.Transaction(H, op, tx.release)
    tx.base.process = lambda expected, args: {'unit': {'MainPID': '1'}, 'start_ticks': '1', 'boot_id': 'real',
                                              'sha256': expected}
    tx.unchanged = lambda m: None
    return tx


def known_api(sha):
    """这一版安装器认得的接口号（目标 / 能被换下来又换回去的原来的主程序）；不认得就是 None。"""
    return N.IPC_API if sha == N.REVIEWED_SHA256 else N.PREDECESSOR_IPC_API.get(sha)


@unittest.skipUnless(ROOT and ROBOTD_SHA, 'needs a real robotd started by tests/real_daemons_harness.sh')
class RealRobotd(unittest.TestCase):
    def setUp(self):
        self.ctx = RealCtx()

    def test_old_installer_hello_without_api_version_is_refused_by_the_real_robotd(self):
        # 2026-12-05 的失败原样复现：helper 的 Ctx.rpc('hello') 发 params {}
        with self.assertRaises(H.RpcError) as error:
            self.ctx.rpc('hello')
        report('old hello (params {})', str(error.exception))
        self.assertEqual(str(error.exception), OLD_HELLO_ERROR)

    def test_robot_hello_gets_the_real_api_and_the_pinned_table_agrees(self):
        result = N.robot_hello(self.ctx, ROBOTD_API)
        report('hello', result)
        self.assertEqual(result.get('api_version'), ROBOTD_API)
        # 安装器里写死的接口号（PREDECESSOR_IPC_API / IPC_API）要和真程序答的一致
        if known_api(ROBOTD_SHA) is not None:
            self.assertEqual(known_api(ROBOTD_SHA), ROBOTD_API)
        # 接口号不一致只是 skew：照样回答（0.23 的 robotd 记一条警告，0.15 的不看）
        self.assertEqual(N.robot_hello(self.ctx, 42).get('api_version'), ROBOTD_API)

    def test_bus_status_and_health_answer_params_object(self):
        bus = self.ctx.rpc('robot.busStatus')
        report('busStatus keys', sorted(bus))
        report('busStatus mode/phase', {k: bus.get(k) for k in ('mode', 'phase', 'build', 'error')})
        if isinstance(bus.get('native'), dict):
            native = bus['native']
            report('busStatus.native keys', sorted(native))
            # gate() 读的 native 字段：真回包里都在（值要等舵机在线才有意义）
            for key in ('torque_state_confirmed', 'hd1910', 'joints'):
                self.assertIn(key, native)
            self.assertEqual(set(native['hd1910']) >= {'restore_pending', 'temporary_gains_applied'}, True)
            if native['joints']:
                report('busStatus.native.joints[0] keys', sorted(native['joints'][0]))
                self.assertTrue({'id', 'feedback_fresh', 'sample_age_ms', 'velocity_rad_s', 'position_rad'}
                                <= set(native['joints'][0]))
        self.assertEqual(bus.get('mode'), MODE)
        health = self.ctx.rpc('robot.health')
        report('health keys', sorted(health))
        self.assertIsInstance(health, dict)

    def test_gate_reads_the_real_report_and_refuses_without_servos(self):
        tx = transaction(self.ctx)
        with self.assertRaises(H.Stop) as error:
            tx.base.gate()
        report('gate', error.exception.reason)
        self.assertEqual(error.exception.reason, GATE_REFUSAL[MODE])

    def test_robot_verify_passes_hello_and_build_check_and_stops_only_at_the_servo_gate(self):
        tx = transaction(self.ctx)
        if known_api(ROBOTD_SHA) is None:
            # 这一版安装器不认得的主程序：一开始就拒绝，不去碰它
            with self.assertRaises(H.Stop) as error:
                tx.robot_verify({}, ROBOTD_SHA, MODE)
            report('robot_verify (unknown robotd)', error.exception.reason)
            self.assertEqual(error.exception.reason, '主程序摘要没有已审核的 IPC 版本')
            return
        with self.assertRaises(H.Stop) as error:
            tx.robot_verify({}, ROBOTD_SHA, MODE)
        reason = error.exception.reason
        report('robot_verify', reason)
        self.assertIn('40 秒内没核验通过：' + GATE_REFUSAL[MODE], reason)
        self.assertNotIn('api_version', reason)
        if ROBOTD_SHA == C.ROBOTD_SHA256:
            # 目标主程序：deployment-info 真的跑了，而且和冻结的 DEPLOYMENT_INFO 整体相等（否则停在「构建元数据」）
            self.assertTrue(any(argv[1:] == ['deployment-info'] for argv in self.ctx.commands))
            self.assertNotIn('构建元数据', reason)

    def test_robot_verify_with_the_old_hello_reproduces_the_duck_failure(self):
        if known_api(ROBOTD_SHA) is None:
            self.skipTest('robotd unknown to this installer')
        tx = transaction(self.ctx)
        tx.legacy.robot_hello = lambda ctx, api: ctx.rpc('hello')      # 2026.12.5-rc.3 及以前的发法
        with self.assertRaises(H.Stop) as error:
            tx.robot_verify({}, ROBOTD_SHA, MODE)
        report('robot_verify (old hello)', error.exception.reason)
        self.assertTrue(error.exception.reason.endswith('40 秒内没核验通过：' + OLD_HELLO_ERROR), error.exception.reason)

    def test_policy_health_reads_the_real_health_and_policies(self):
        """安装核验新加的一步（policy_health）读的是真 robotd 的 robot.health / robot.policies。目标主程序在镜像自己的
        模型配置上要过得了这一步；别的主程序只记下它们回的是什么（安装核验只问目标主程序）。"""
        if MODE != 'motion':
            # 标定模式的 robotd 只读，robot.policies 直接拒绝；安装核验也只在运动模式问
            self.skipTest('the install verifies the policy set in motion mode only')
        health = self.ctx.rpc('robot.health')
        policies = self.ctx.rpc('robot.policies')
        report('health (policy check)', {k: health.get(k) for k in ('healthy', 'degraded', 'reason')})
        report('policies (policy check)', {'enabled': policies.get('enabled'), 'slots': policies.get('slots')})
        if ROBOTD_SHA != C.ROBOTD_SHA256:
            self.skipTest('only the target robotd is asked')
        transaction(self.ctx).policy_health()

    def test_deployment_info_of_the_target(self):
        if ROBOTD_SHA != N.REVIEWED_SHA256:
            self.skipTest('only the target robotd has a frozen deployment-info')
        rc, out, err = self.ctx.run([N.TARGET, 'deployment-info'])
        report('deployment-info', {'rc': rc, 'out': out.strip(), 'stderr_tail': err[-300:]})
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out), N.DEPLOYMENT_INFO)


@unittest.skipUnless(ROOT and os.environ.get('REAL_PADD') == '1', 'needs a real padd started by the harness')
class RealPadd(unittest.TestCase):
    def test_mapping_status_probe_as_target_health_reads_it(self):
        capability = C.mapping_status(os.path.join(ROOT, 'run/padd/mapping.sock'))
        report('mapping status', capability)
        # target_health 的判定原样
        self.assertIs(capability.get('ok'), True)
        self.assertEqual(capability.get('version'), 1)
        self.assertIsInstance(capability.get('status'), dict)
        self.assertIs(capability['status'].get('output_blocked'), False)
        state = json.loads(Path(ROOT, 'run/padd/mapping-state.json').read_text(encoding='utf-8'))
        report('mapping-state.json', state)
        # BundleTransaction.runtime() 的判定（pid 要等于 systemd 的 MainPID，这里只核字段）
        self.assertEqual(state.get('version'), 1)
        self.assertIs(type(state.get('pid')), int)
        self.assertIs(type(state.get('output_blocked')), bool)


@unittest.skipUnless(ROOT and os.environ.get('REAL_PADD_KEYS') == '1', 'needs the padd with key settings (control.68)')
class RealPaddKeys(unittest.TestCase):
    """control.68 的 padd：按键设置文件（卡上 /etc/robot/feetech-ft5/pad-keys.json，这里是 overlay 里的那份）真的按规则读：
    没有文件 = 以前的手柄；Start / Select 写进文件 = 整份不认、用默认、回执写明原因；合法的文件 1 秒内用上；删掉回到默认。
    按键测试的租约走映射套接字。Studio 的 pad_keys.view() 读同一份回执。"""
    def setUp(self):
        self.file = Path(ROOT, 'etc/robot/feetech-ft5/pad-keys.json')
        self.state = Path(ROOT, 'run/padd/pad-keys.json')
        self.addCleanup(lambda: self.file.unlink(missing_ok=True))

    def wait_state(self, want, timeout=8.0):
        end = time.monotonic() + timeout
        last = None
        while time.monotonic() < end:
            try:
                last = json.loads(self.state.read_text(encoding='utf-8'))
                if want(last):
                    return last
            except (OSError, ValueError):
                pass
            time.sleep(0.2)
        self.fail('padd 的按键设置回执没变成想要的样子：%r' % (last,))

    def test_key_settings_file_rules_and_read_back(self):
        from studio import pad_keys as K
        self.file.unlink(missing_ok=True)
        st = self.wait_state(lambda s: s.get('source') == 'legacy')
        report('pad-keys read-back (no file)', st)
        self.assertEqual(st['schema'], K.STATE_SCHEMA)
        self.assertEqual(st['config']['keys']['dl'], 'do:handstand')
        self.assertEqual(st['config']['keys']['south'], 'do:ground_pick')
        self.assertEqual(st['config'], K.factory())          # 镜像上的 robotd.toml 没写 [pad]：和出厂设置一样
        bad = K.factory(); bad['modifiers'] = ['lb']; bad['keys']['lb+select'] = 'sys:reboot'
        self.file.write_text(json.dumps(bad), encoding='utf-8')
        st = self.wait_state(lambda s: s.get('source') == 'fallback')
        report('pad-keys read-back (Select in a combo)', st)
        self.assertIn('锁定', st['error'])
        self.assertEqual(st['config'], K.factory())
        good = K.factory(); good['modifiers'] = ['lb']; good['keys']['lb+south'] = 'toggle:laser_track'
        good['sticks']['ry'] = {'use': 'head_pitch', 'invert': True, 'scale': 0.5, 'deadzone': 0.2}
        self.file.write_text(json.dumps(good), encoding='utf-8')
        st = self.wait_state(lambda s: s.get('source') == 'file')
        self.assertEqual(st['config'], K.validate(good))
        self.assertIsNone(st['error'])
        view = K.PadKeys(None, None, helper=object(), root=ROOT).view()
        self.assertTrue(view['supported'])
        self.assertEqual(view['effective']['config'], st['config'])
        self.file.unlink()
        self.wait_state(lambda s: s.get('source') == 'legacy')

    def test_key_test_lease_on_the_mapping_socket(self):
        import socket
        def call(request):
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(3)
            s.connect(os.path.join(ROOT, 'run/padd/mapping.sock'))
            s.sendall(json.dumps(request).encode() + b'\n')
            data = b''
            while not data.endswith(b'\n'):
                data += s.recv(4096)
            s.close()
            return json.loads(data)
        r = call({'op': 'key_test', 'on': True})
        report('key_test on', r)
        self.assertEqual((r['ok'], r['key_test'], r['lease_s']), (True, True, 3))
        self.assertIs(call({'op': 'key_test', 'on': 'yes'})['ok'], False)
        self.assertEqual(call({'op': 'key_test', 'on': False})['key_test'], False)
        # 别的映射请求照旧（安装器的健康检查）
        self.assertIs(C.mapping_status(os.path.join(ROOT, 'run/padd/mapping.sock')).get('ok'), True)


@unittest.skipUnless(ROOT and os.environ.get('REAL_MEDIA_API'), 'needs a real mediad started by the harness')
class RealMediad(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(ROOT, 'run/mediad/media.sock')
        self.api = int(os.environ['REAL_MEDIA_API'])

    def test_media_hello_as_target_health_sends_it(self):
        self.assertEqual(C.media_hello(self.path), self.api)

    def test_old_media_hello_without_api_version_is_also_answered(self):
        # rc.3 及以前发的那一行：mediad 的 media.sock 只认 method，不解析 hello 的 params
        import socket
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(3)
            connection.connect(self.path)
            connection.sendall(b'{"jsonrpc":"2.0","id":1,"method":"hello","params":{}}\n')
            data = b''
            while b'\n' not in data:
                chunk = connection.recv(4096)
                if not chunk:
                    break
                data += chunk
        answer = json.loads(data.split(b'\n', 1)[0])
        report('old media hello', answer)
        self.assertEqual(answer.get('result', {}).get('api_version'), self.api)

    def laser_request(self, params):
        """发一条 media.laser 订阅（robotd 的 laser.rs 发的那一行），读 2 秒：拒绝就回错误；接受了就停着等画面（没有摄像头）。"""
        import socket
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(2)
            connection.connect(self.path)
            connection.sendall(json.dumps({'jsonrpc': '2.0', 'id': 7, 'method': 'media.laser', 'params': params}).encode() + b'\n')
            data = b''
            try:
                while b'\n' not in data:
                    chunk = connection.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            except socket.timeout:
                pass
        answer = json.loads(data.split(b'\n', 1)[0]) if data.strip() else None
        report('media.laser ' + json.dumps(params, sort_keys=True)[:80], answer)
        return answer

    def test_laser_request_red_is_accepted_and_green_only_by_the_control66_mediad(self):
        """control.66 的绿色激光：红色的请求（robotd 默认、不写颜色）每一份 mediad 都收；带 color 的只有 control.66 那份 mediad 收，
        更早的 mediad 按名字拒绝（所以 robotd 和 mediad 要成对装，Studio 只在主程序报 laser_color 时才让选颜色）。"""
        if self.api < 72:
            self.skipTest('mediad before the v72 halo detector')
        red = {'core_y': 245, 'core_min': 3, 'core_max': 400, 'v_min': 160, 'u_max': 135, 'min_red': 0.2,
               'min_contrast': 8, 'search_hz': 1.0, 'track_hz': 15.0}
        # mediad 先解析参数（不认的键：-32602 INVALID_PARAMS），再看有没有摄像头几何（这里没有摄像头：-32603
        # 「no camera geometry」）。所以 -32602 = 参数被拒，别的（订上了，或者因为没摄像头才拒）= 参数收下了。
        def params_refused(answer):
            return isinstance(answer, dict) and (answer.get('error') or {}).get('code') == -32602
        answer = self.laser_request(red)
        self.assertFalse(params_refused(answer), answer)
        answer = self.laser_request({**red, 'color': 'green'})
        if os.environ.get('REAL_MEDIA_GREEN') == '1':
            self.assertFalse(params_refused(answer), answer)
        else:
            self.assertTrue(params_refused(answer) and 'color' in json.dumps(answer), answer)

    def test_signaling_port_listens(self):
        if os.environ.get('REAL_MEDIA_SIGNALING') != '1':
            self.skipTest('signaling port not expected in this run')
        self.assertTrue(C.media_signaling(C.MEDIA_SIGNALING_PORT))


if __name__ == '__main__':
    unittest.main()
