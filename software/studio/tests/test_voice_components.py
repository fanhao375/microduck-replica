"""中控这边的蓝牙录音组件：自动安装循环（等待时间注入，不真睡）。"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from studio import helper
from studio import voice_components as vc


class FakeLog:
    def __init__(self): self.rows = []
    def info(self, msg, **kw): self.rows.append(('info', msg, kw))
    def warn(self, msg, **kw): self.rows.append(('warn', msg, kw))


class Script:
    """按顺序回放小助手的回答：dict 当成功的数据，异常就抛出来。"""
    def __init__(self, status, installs):
        self.status, self.installs, self.calls = status, list(installs), []
    def __call__(self, body):
        self.calls.append(body['action'])
        value = self.status if body['action'] == 'status' else self.installs.pop(0)
        if isinstance(value, Exception): raise value
        return dict(value)


class AutoInstall(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name); self.sleeps = []; self.log = FakeLog(); self.tracked = []

    async def sleep(self, seconds): self.sleeps.append(seconds)

    def make(self, script, version='2026.11.30', busy=lambda: False, available=lambda: True, moving=lambda: False):
        return vc.VoiceComponents(self.dir, version, self.log, call=script, available=available, busy=busy,
                                  track=self.tracked.append, sleep=self.sleep, moving=moving)

    async def test_ready_component_needs_nothing(self):
        script = Script({'state':'ready'}, [])
        manager = self.make(script)
        await manager.auto_loop()
        self.assertEqual(script.calls, ['status']); self.assertEqual(self.log.rows, [])
        self.assertEqual(self.sleeps, [25.]); self.assertFalse(manager.view()['auto'])
        self.assertFalse((self.dir/vc.STATE_FILE).exists())

    async def test_no_helper_means_no_attempt_and_no_log(self):
        script = Script({'state':'missing'}, [])
        manager = self.make(script, available=lambda: False)
        await manager.auto_loop()
        self.assertEqual((script.calls, self.sleeps, self.log.rows), ([], [], []))

    async def test_busy_waits_without_counting_failures_and_logs_each_reason_once(self):
        walking = vc.Busy('鸭子正在走路，停下后再安装')
        script = Script({'state':'missing'}, [walking, walking, walking, {'state':'ready', 'changed':True}])
        updating = iter([True, False])
        manager = self.make(script, busy=lambda: next(updating, False))
        await manager.auto_loop()
        self.assertEqual(self.sleeps, [25., 10., 60., 60., 60.])
        self.assertEqual(manager.failures, 0); self.assertEqual(manager.view()['state'], 'ready')
        self.assertEqual([(level, msg) for level, msg, _ in self.log.rows],
                         [('info', '蓝牙录音组件暂时没装（自动）：鸭子正在走路，停下后再安装；条件满足后会自动安装'),
                          ('info', self.log.rows[-1][1])])
        self.assertRegex(self.log.rows[-1][1], r'^蓝牙录音组件已自动装好（用时 \d+\.\d 秒）$')
        self.assertEqual(len(self.tracked), 4)
        self.assertFalse((self.dir/vc.STATE_FILE).exists())

    async def test_walking_duck_is_left_alone_until_it_stops(self):
        # 鸭子走着的时候一次小助手都不调（每次都要起 sudo 和 python），停下后才去装
        script = Script({'state':'missing'}, [{'state':'ready', 'changed':True}])
        walking = iter([True, True, True, False])
        manager = self.make(script, moving=lambda: next(walking, False))
        seen = []
        original = self.sleep
        async def sleep(seconds):
            seen.append((seconds, list(script.calls), manager.view()['waiting']))
            await original(seconds)
        manager.sleep = sleep
        await manager.auto_loop()
        self.assertEqual(self.sleeps, [25., 10., 10., 10.])
        self.assertEqual([calls for _, calls, _ in seen], [[], [], [], []])
        self.assertEqual(seen[-1][2], '鸭子正在走路，停下后再安装')
        self.assertEqual(script.calls, ['status', 'install'])
        self.assertEqual((manager.failures, manager.view()['state'], manager.view()['waiting']), (0, 'ready', None))
        self.assertEqual([msg for _, msg, _ in self.log.rows][0], '蓝牙录音组件暂时没装（自动）：鸭子正在走路；停下后会自动安装')
        self.assertEqual(len(self.log.rows), 2)        # 走路只记一次，加上装好那一条

    async def test_helper_that_does_not_answer_yet_is_asked_again(self):
        # 刚升级完板子忙，sudo 超时：没问到不等于没有，不能就此放弃自动安装
        script = Script({'state':'missing'}, [{'state':'ready', 'changed':True}])
        answers = iter([None, None, True])
        manager = self.make(script, available=lambda: next(answers))
        await manager.auto_loop()
        self.assertEqual(self.sleeps, [10., 10., 25.])
        self.assertEqual(script.calls, ['status', 'install']); self.assertEqual(manager.view()['state'], 'ready')
        silent = self.make(Script({'state':'missing'}, []), available=lambda: None)
        self.sleeps.clear()
        await silent.auto_loop()
        self.assertEqual(self.sleeps, [10., 10., 10., 10.]); self.assertFalse(silent.view()['auto'])

    def test_helper_probe_tells_a_timeout_from_a_missing_helper(self):
        with mock.patch.object(helper, 'available', return_value=True):
            self.assertIs(vc.helper_ready(), True)
        with mock.patch.object(helper, 'available', return_value=False), mock.patch.object(helper, '_avail', False):
            self.assertIs(vc.helper_ready(), False)
        with mock.patch.object(helper, 'available', return_value=False), mock.patch.object(helper, '_avail', None):
            self.assertIsNone(vc.helper_ready())

    async def test_three_failures_stop_auto_install_and_are_saved(self):
        broken = vc.Failed('安装组件出错：dpkg: dependency problems')
        script = Script(vc.Failed('读不到组件状态'), [broken, broken, broken])
        manager = self.make(script)
        await manager.auto_loop()
        self.assertEqual(script.calls, ['status', 'install']*3)
        self.assertEqual(self.sleeps, [25., 120., 120.])
        view = manager.view()
        self.assertFalse(view['auto']); self.assertEqual(view['error'], '安装组件出错：dpkg: dependency problems')
        self.assertEqual(json.loads((self.dir/vc.STATE_FILE).read_text(encoding='utf-8')),
                         {'version':'2026.11.30', 'failures':3, 'error':'安装组件出错：dpkg: dependency problems'})
        warns = [msg for level, msg, _ in self.log.rows if level == 'warn']
        self.assertEqual(len(warns), 3); self.assertIn('第 3 次自动安装，不再自动试', warns[-1])
        # 同一个版本再起中控：不再自动试，上次的原因还在
        again = Script({'state':'missing'}, [])
        manager = self.make(again)
        await manager.auto_loop()
        self.assertEqual(again.calls, []); self.assertFalse(manager.view()['auto'])
        self.assertEqual(manager.view()['error'], '安装组件出错：dpkg: dependency problems')

    async def test_component_someone_else_installed_for_another_use_is_not_reconfigured_automatically(self):
        # 包在、没开 hfp-ag、覆盖文件也不是我们写的（比如拿鸭子当蓝牙音箱）：自动安装不碰，按钮照样能点
        script = Script({'state':'stopped', 'managed':False}, [{'state':'ready', 'changed':True}])
        manager = self.make(script)
        await manager.auto_loop()
        self.assertEqual(script.calls, ['status'])
        self.assertEqual((manager.view()['state'], manager.view()['auto'], manager.failures), ('stopped', False, 0))
        self.assertEqual([level for level, _, _ in self.log.rows], ['info'])
        self.assertIn('不自动改动', self.log.rows[0][1])
        self.assertEqual(await manager.install('网页'), 'ok')
        self.assertEqual(manager.view()['state'], 'ready')

    async def test_new_software_version_counts_from_zero(self):
        (self.dir/vc.STATE_FILE).write_text(json.dumps({'version':'2026.11.29', 'failures':3, 'error':'旧原因'}), encoding='utf-8')
        script = Script({'state':'stopped', 'managed':True}, [{'state':'ready', 'changed':True}])
        manager = self.make(script, version='2026.11.30')
        self.assertEqual(manager.view(), {'state':'unknown', 'error':None, 'waiting':None, 'auto':True})
        await manager.auto_loop()
        self.assertEqual(script.calls, ['status', 'install']); self.assertEqual(manager.view()['state'], 'ready')

    async def test_manual_install_after_auto_gave_up_still_works_and_resets_count(self):
        (self.dir/vc.STATE_FILE).write_text(json.dumps({'version':'v', 'failures':3, 'error':'旧原因'}), encoding='utf-8')
        manager = self.make(Script({'state':'missing'}, [{'state':'ready', 'changed':True}]), version='v')
        task = manager.start('电脑 10.42.0.2')
        self.assertEqual(manager.view()['state'], 'installing'); self.assertIsNone(manager.start('电脑 10.42.0.2'))
        self.assertEqual(await task, 'ok')
        self.assertEqual(manager.view(), {'state':'ready', 'error':None, 'waiting':None, 'auto':False})
        self.assertEqual(json.loads((self.dir/vc.STATE_FILE).read_text(encoding='utf-8'))['failures'], 0)
        self.assertRegex(self.log.rows[-1][1], r'^蓝牙录音组件已装好（电脑 10\.42\.0\.2 点的，用时')

    async def test_unexpected_error_ends_the_loop_with_one_warning(self):
        manager = self.make(Script({'state':'missing'}, []), busy=mock.Mock(side_effect=KeyError('boom')))
        await manager.auto_loop()
        self.assertEqual([level for level, *_ in self.log.rows], ['warn']); self.assertFalse(manager.view()['auto'])

    async def test_merge_prefers_installing_and_survives_an_old_helper(self):
        manager = self.make(Script({'state':'missing'}, []))
        base = {'state':'missing', 'installed':False, 'daemon':False, 'hfp':False}
        self.assertEqual(manager.merge(base)['state'], 'missing')
        self.assertEqual(manager.merge(None, True)['state'], 'ready')
        self.assertEqual(manager.merge(None, False)['state'], 'unknown')
        manager.state = 'installing'
        merged = manager.merge(base)
        self.assertEqual(merged, {**base, 'state':'installing', 'error':None, 'waiting':None, 'auto':True})


class HelperProtocol(unittest.TestCase):
    def test_busy_and_failed_are_told_apart(self):
        with mock.patch.object(helper, '_call', return_value=(False, 'component_busy', {'reason':'鸭子正在走路，停下后再安装'})):
            with self.assertRaisesRegex(vc.Busy, '走路'): vc.request({'action':'install'})
        with mock.patch.object(helper, '_call', return_value=(False, 'component_failed', {'reason':'安装包校验没通过'})) as call:
            with self.assertRaises(vc.Failed) as error: vc.request({'action':'install'})
        self.assertNotIsInstance(error.exception, vc.Busy)
        self.assertEqual(call.call_args.args, ('voice-components', {'action':'install'}, 240))
        with mock.patch.object(helper, '_call', return_value=(True, 'ok', {'data':{'state':'stopped'}})) as call:
            self.assertEqual(vc.request({'action':'status'}), {'state':'stopped'})
        self.assertEqual(call.call_args.args[2], 15)
        with mock.patch.object(helper, '_call', return_value=(True, 'ok', {'data':{'state':'weird'}})):
            with self.assertRaises(vc.Failed): vc.request({'action':'status'})


if __name__ == '__main__': unittest.main()
