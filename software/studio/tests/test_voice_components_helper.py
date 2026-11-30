import contextlib
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

DEPLOY = Path(__file__).resolve().parents[1]/'deploy'
spec = importlib.util.spec_from_file_location('voice_components_root', DEPLOY/'voice_components.py')
vc = importlib.util.module_from_spec(spec); spec.loader.exec_module(vc)
NAMES = [name for name, *_ in vc.PACKAGES]
FILES = {filename:name for name, _, filename, _ in vc.PACKAGES}
OURS = {name:version for name, version, *_ in vc.PACKAGES}


class FakeBackend(vc.Backend):
    """假系统：装了哪些包、有没有带 hfp-ag 的 bluealsa 进程、覆盖文件。calls 按顺序记下所有动作。"""
    def __init__(self, packages=None, hfp=False, override=None, updating=False, bus=None, lock_busy=False,
                 bad_digest=False, dpkg=(0, ''), starts=True):
        self.packages = dict(packages or {})
        self.hfp, self.override, self.updating_now = hfp, override, updating
        self.bus_value = {'policy_enabled':False} if bus is None else bus
        self.lock_busy, self.bad_digest, self.dpkg, self.starts = lock_busy, bad_digest, dpkg, starts
        self.calls, self.now, self.locked = [], 0.0, False

    def state(self):
        installed = all(n in self.packages for n in NAMES)
        state = 'missing' if not installed else 'ready' if self.hfp else 'stopped'
        return {'state':state, 'installed':installed, 'daemon':self.hfp, 'hfp':self.hfp}
    def updating(self): return self.updating_now
    @contextlib.contextmanager
    def lock(self):
        if self.lock_busy: raise RuntimeError('蓝牙或调试操作正在进行，请稍后重试')
        self.locked = True
        try: yield
        finally: self.locked = False
    def bus(self):
        if isinstance(self.bus_value, Exception): raise self.bus_value
        return self.bus_value
    def digest(self, path): return '0'*64 if self.bad_digest else dict((f, d) for _, _, f, d in vc.PACKAGES)[path.name]
    def read(self, path): return self.override
    def write(self, path, text): self.calls.append(['write', path.name]); self.override = text
    def remove(self, path): self.calls.append(['remove', path.name]); self.override = None
    def sleep(self, seconds): self.now += seconds
    def clock(self): return self.now

    def run(self, argv, timeout=20):
        self.calls.append(list(argv))
        if argv[0] == 'dpkg-query':
            name = argv[-1]
            return (0, 'ii \t%s\n' % self.packages[name]) if name in self.packages else (1, 'no packages found matching ' + name)
        if argv[:2] == ['dpkg', '--compare-versions']:
            return (0 if argv[2] == argv[4] or argv[2].startswith('9') else 1), ''
        if argv[:2] == ['dpkg', '-i']:
            if self.dpkg[0] != 0: return self.dpkg
            for path in argv[4:]: self.packages[FILES[Path(path).name]] = OURS[FILES[Path(path).name]]
            self.start()
            return 0, ''
        if argv[:2] == ['dpkg', '--purge']:
            for name in argv[2:]: self.packages.pop(name, None)
            return 0, ''
        if argv == ['systemctl', 'restart', 'bluealsa.service']: self.start()
        if argv[:2] == ['systemctl', 'is-active']: return 3, 'failed\n'
        if argv[0] == 'journalctl': return 0, 'bluealsa: Couldn\'t acquire D-Bus name'
        return 0, ''

    def start(self):
        # 包的安装脚本 / restart 起服务：有覆盖文件才带 hfp-ag
        if self.starts and self.override == vc.OVERRIDE_TEXT and all(n in self.packages for n in NAMES): self.hfp = True

    def ran(self, *prefix): return [c for c in self.calls if c[:len(prefix)] == list(prefix)]


class ComponentHelperTests(unittest.TestCase):
    def test_request_validation_is_strict(self):
        for value in ({'action':'remove'}, {'action':'install','force':True}, {'action':[]}, {}, None, [], 'install'):
            with self.assertRaises(ValueError): vc.validate(value)
        for action in ('status', 'install'):
            self.assertEqual(vc.validate({'action':action}), {'action':action})

    def test_ready_component_is_left_completely_alone(self):
        backend = FakeBackend(packages=OURS, hfp=True)
        result = vc.install(backend)
        self.assertEqual(result['state'], 'ready'); self.assertFalse(result['changed'])
        self.assertEqual(backend.calls, []); self.assertIsNone(backend.override)

    def test_fresh_install_writes_override_before_dpkg_and_disables_aplay(self):
        backend = FakeBackend()
        result = vc.install(backend)
        self.assertEqual(result['state'], 'ready'); self.assertTrue(result['changed'])
        self.assertEqual(result['installed_now'], NAMES)
        self.assertEqual(backend.override, vc.OVERRIDE_TEXT)
        write = backend.calls.index(['write', vc.OVERRIDE.name])
        dpkg = next(i for i, c in enumerate(backend.calls) if c[:2] == ['dpkg', '-i'])
        self.assertLess(write, dpkg)
        self.assertEqual(backend.calls[dpkg], ['dpkg', '-i', '--force-confdef', '--force-confold',
                                               *[str(vc.DEBS/f) for _, _, f, _ in vc.PACKAGES]])
        # 跟真机上手动装那次同一个顺序：装之前临时挡住自动播放的服务，装完放开，再正式停用
        self.assertEqual(backend.calls[dpkg-1], ['systemctl', 'mask', '--runtime', 'bluealsa-aplay.service'])
        tail = backend.calls[dpkg+1:]
        self.assertEqual(tail, [['systemctl', 'unmask', '--runtime', 'bluealsa-aplay.service'], ['systemctl', 'daemon-reload'],
                                ['systemctl', 'disable', '--now', 'bluealsa-aplay.service'],
                                ['systemctl', 'enable', 'bluealsa.service']])
        self.assertFalse(any('bluetooth.service' in c or c[0] in ('apt', 'apt-get') or 'robotd' in ' '.join(c)
                             for c in backend.calls))

    def test_installed_packages_without_hfp_only_get_the_override_and_a_restart(self):
        backend = FakeBackend(packages=OURS)
        result = vc.install(backend)
        self.assertEqual(result['state'], 'ready'); self.assertEqual(result['installed_now'], [])
        self.assertEqual(backend.ran('dpkg', '-i'), []); self.assertEqual(backend.ran('dpkg', '--purge'), [])
        self.assertFalse(any('bluealsa-aplay.service' in c for c in backend.calls))
        self.assertIn(['write', vc.OVERRIDE.name], backend.calls)
        self.assertEqual(backend.ran('systemctl', 'restart'), [['systemctl', 'restart', 'bluealsa.service']])
        self.assertLess(backend.calls.index(['systemctl', 'daemon-reload']),
                        backend.calls.index(['systemctl', 'restart', 'bluealsa.service']))

    def test_playback_service_someone_else_installed_is_never_masked_or_disabled(self):
        # 三个包都是别人以前装的旧版本：我们只升级，不碰他那个自动播放的服务
        backend = FakeBackend(packages={name:'4.0.0-1' for name in NAMES})
        result = vc.install(backend)
        self.assertEqual(result['installed_now'], NAMES)
        self.assertFalse(any('bluealsa-aplay.service' in c for c in backend.calls))

    def test_same_override_is_not_rewritten(self):
        backend = FakeBackend(packages=OURS, override=vc.OVERRIDE_TEXT)
        vc.install(backend)
        self.assertNotIn(['write', vc.OVERRIDE.name], backend.calls)

    def test_busy_conditions_never_touch_the_system(self):
        cases = ((dict(updating=True), '软件更新'), (dict(lock_busy=True), '蓝牙或调试操作'),
                 (dict(bus={'policy_enabled':True}), '走路'), (dict(bus={'policy_enabled':False, 'policy_motion_enabled':True}), '走路'),
                 (dict(bus=RuntimeError('无法确认鸭子的运动状态')), '无法确认'), (dict(bus={}), '无法确认'),
                 (dict(bus={'policy_enabled':0}), '无法确认'))
        for kwargs, reason in cases:
            with self.subTest(kwargs=kwargs):
                backend = FakeBackend(**kwargs)
                with self.assertRaisesRegex(vc.Busy, reason): vc.install(backend)
                self.assertEqual(backend.calls, []); self.assertIsNone(backend.override)

    def test_standing_or_commissioning_duck_may_install(self):
        for bus in ({'policy_enabled':False, 'native':{'torque_enabled':True}}, {'mode':'commissioning', 'policy_motion_enabled':False}):
            with self.subTest(bus=bus):
                self.assertEqual(vc.install(FakeBackend(bus=bus))['state'], 'ready')

    def test_bad_checksum_never_runs_dpkg(self):
        backend = FakeBackend(bad_digest=True)
        with self.assertRaisesRegex(vc.Failed, '安装包校验没通过'): vc.install(backend)
        self.assertFalse(any(c[0] in ('dpkg', 'systemctl') for c in backend.calls)); self.assertIsNone(backend.override)

    def test_failed_dpkg_purges_only_packages_new_this_time_and_removes_new_override(self):
        before = {'libldacbt-abr2':OURS['libldacbt-abr2'], 'libasound2-plugin-bluez':'4.0.0-1'}   # 一个是新的、一个要升级
        backend = FakeBackend(packages=before, dpkg=(1, 'dpkg: error processing package bluez-alsa-utils (--install)'))
        with self.assertRaisesRegex(vc.Failed, 'error processing'): vc.install(backend)
        dpkg = backend.ran('dpkg', '-i')[0]
        self.assertEqual([Path(p).name for p in dpkg[4:]], [f for _, _, f, _ in vc.PACKAGES][1:])
        self.assertEqual(backend.ran('dpkg', '--purge'), [['dpkg', '--purge', 'bluez-alsa-utils']])
        self.assertIsNone(backend.override); self.assertIn(['remove', vc.OVERRIDE.name], backend.calls)
        self.assertEqual(backend.calls[-1], ['systemctl', 'daemon-reload'])
        self.assertFalse(backend.ran('systemctl', 'enable'))
        # 装失败也要把临时挡住的放开，而且在卸掉新包之前
        calls = backend.calls
        self.assertLess(calls.index(['systemctl', 'mask', '--runtime', 'bluealsa-aplay.service']), calls.index(dpkg))
        self.assertLess(calls.index(dpkg), calls.index(['systemctl', 'unmask', '--runtime', 'bluealsa-aplay.service']))
        self.assertLess(calls.index(['systemctl', 'unmask', '--runtime', 'bluealsa-aplay.service']),
                        calls.index(['dpkg', '--purge', 'bluez-alsa-utils']))
        self.assertFalse(backend.ran('systemctl', 'disable'))
        backend = FakeBackend(override=vc.OVERRIDE_TEXT, dpkg=(1, 'dpkg: dependency problems'))
        with self.assertRaises(vc.Failed): vc.install(backend)
        self.assertEqual(backend.override, vc.OVERRIDE_TEXT)          # 以前就有的覆盖文件不删
        self.assertNotIn(['remove', vc.OVERRIDE.name], backend.calls)

    def test_locked_dpkg_database_is_busy_not_failure(self):
        backend = FakeBackend(dpkg=(2, 'dpkg: error: dpkg frontend lock was locked by another process with pid 812'))
        with self.assertRaisesRegex(vc.Busy, '别的软件包'): vc.install(backend)
        self.assertEqual(backend.ran('dpkg', '--purge'), []); self.assertIsNone(backend.override)
        self.assertEqual(len(backend.ran('systemctl', 'unmask', '--runtime')), 1)

    def test_service_that_never_gets_hfp_fails_with_status_and_journal(self):
        backend = FakeBackend(starts=False)
        with self.assertRaisesRegex(vc.Failed, '没有启动') as error: vc.install(backend)
        self.assertIn('failed', str(error.exception)); self.assertIn('D-Bus', str(error.exception))
        self.assertGreaterEqual(backend.now, vc.READY_WAIT)
        self.assertEqual(backend.ran('dpkg', '--purge'), [])

    def test_state_reads_proc_and_accepts_a_hand_started_hfp_daemon(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            daemon = root/'bluealsa'; daemon.write_text('')
            (root/'lib'/'aarch64-linux-gnu'/'alsa-lib').mkdir(parents=True)
            plugin = root/'lib'/'aarch64-linux-gnu'/'alsa-lib'/'libasound_module_pcm_bluealsa.so'
            proc = root/'proc'
            def process(pid, comm, *args):
                (proc/pid).mkdir(parents=True)
                (proc/pid/'comm').write_bytes(comm + b'\n')
                (proc/pid/'cmdline').write_bytes(b'\0'.join(args) + b'\0')
            process('412', b'bluealsa-aplay', b'/usr/bin/bluealsa-aplay', b'-S')
            (proc/'self').mkdir()
            with patch.object(vc, 'DAEMON', str(daemon)), patch.object(vc, 'PROC', str(proc)), \
                    patch.object(vc, 'PLUGIN', str(root/'lib'/'*'/'alsa-lib'/'libasound_module_pcm_bluealsa.so')), \
                    patch.object(vc.shutil, 'which', return_value='/usr/bin/bluealsa-cli'),                     patch.object(vc, 'OVERRIDE', root/'etc'/'50-microduck-headset.conf'):
                self.assertEqual(vc.component_state(),
                                 {'state':'missing', 'installed':False, 'daemon':False, 'hfp':False, 'managed':False})
                plugin.write_bytes(b'')
                self.assertEqual(vc.component_state()['state'], 'stopped')
                process('77', b'bluealsa', b'/usr/bin/bluealsa', b'-S', b'-p', b'a2dp-sink')
                self.assertEqual(vc.component_state(),
                                 {'state':'stopped', 'installed':True, 'daemon':True, 'hfp':False, 'managed':False})
                # 覆盖文件是我们写的 = 这套组件归我们管（自动安装只在这种情况下才去修「装了没起来」）
                (root/'etc').mkdir(); (root/'etc'/'50-microduck-headset.conf').write_text(vc.OVERRIDE_TEXT, encoding='utf-8')
                self.assertTrue(vc.component_state()['managed'])
                process('1203', b'bluealsa', b'bluealsa', b'--profile=hfp-ag')       # 以前手动起的，不是我们的服务
                self.assertEqual(vc.component_state(),
                                 {'state':'ready', 'installed':True, 'daemon':True, 'hfp':True, 'managed':True})
                with patch.object(vc.shutil, 'which', return_value=None):
                    self.assertEqual(vc.component_state()['state'], 'missing')

    def test_pinned_checksums_match_the_packages_in_the_repository(self):
        for name, version, filename, digest in vc.PACKAGES:
            with self.subTest(package=name):
                path = DEPLOY/'bluetooth-audio'/filename
                self.assertTrue(filename.startswith(name + '_'))
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
                self.assertEqual(vc.Backend().digest(path), digest)
        self.assertEqual(NAMES, ['libldacbt-abr2', 'libasound2-plugin-bluez', 'bluez-alsa-utils'])

    def run_main(self, backend, request=b'{"action":"install"}'):
        """跑一遍入口（非 worker）：回 (退出码, 打印的结果, execve 收到的参数或 None)。"""
        import io, json
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        launched, printed = [], io.StringIO()
        stdin = SimpleNamespace(buffer=io.BytesIO(request))
        with patch.object(vc.os, 'geteuid', create=True, return_value=0), patch.object(vc, 'signal', MagicMock()),                 patch.object(vc, 'Backend', lambda: backend), patch.object(vc.sys, 'stdin', stdin),                 patch.dict(vc.os.environ, {}, clear=False),                 patch.object(vc.os, 'execve', side_effect=lambda *a: launched.append(a)),                 contextlib.redirect_stdout(printed):
            vc.os.environ.pop(vc.WORKER, None)
            code = vc.main()
        return code, json.loads(printed.getvalue())['detail'], (launched[0] if launched else None)

    def test_entry_point_does_not_start_a_transient_unit_when_obviously_busy(self):
        # 更新中、鸭子在走：入口自己就回「晚点再试」，不起临时单元（自动安装会隔一会儿再问）
        for backend, reason in ((FakeBackend(updating=True), '软件更新正在进行，请等它完成'),
                                (FakeBackend(bus={'policy_enabled':True}), '鸭子正在走路，停下后再安装'),
                                (FakeBackend(bus=OSError('robotd down')), vc.BUSY_REASON)):
            with self.subTest(reason=reason):
                code, detail, launched = self.run_main(backend)
                self.assertEqual((code, detail['result'], detail['reason'], launched), (4, 'component_busy', reason, None))
                self.assertEqual(backend.calls, [])

    def test_entry_point_hands_a_real_install_to_the_transient_unit_and_skips_it_when_ready(self):
        code, detail, launched = self.run_main(FakeBackend())
        self.assertEqual(launched[0], '/usr/bin/systemd-run'); self.assertEqual(launched[1], vc.detach_argv())
        ready = FakeBackend(packages=OURS, hfp=True)
        code, detail, launched = self.run_main(ready)
        self.assertEqual((code, detail['result'], detail['data']['changed'], launched, ready.calls), (0, 'ok', False, None, []))
        code, detail, launched = self.run_main(FakeBackend(), request=b'{"action":"install","force":true}')
        self.assertEqual((code, detail['result'], launched), (2, 'bad_args', None))

    def test_install_detaches_into_its_own_transient_unit(self):
        argv = vc.detach_argv()
        self.assertEqual(argv[:6], ['/usr/bin/systemd-run', '--quiet', '--pipe', '--wait', '--collect', '--service-type=exec'])
        self.assertIn('--setenv=MICRODUCK_VOICE_COMPONENTS_WORKER=1', argv)
        self.assertEqual(argv[-4:], ['/usr/bin/python3', '-IS', str(DEPLOY.resolve()/'voice_components.py'), 'install'])


if __name__ == '__main__': unittest.main()
