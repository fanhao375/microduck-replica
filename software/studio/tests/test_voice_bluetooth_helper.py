import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from unittest.mock import patch
import subprocess
import sys

spec = importlib.util.spec_from_file_location('voice_bt_root', Path(__file__).resolve().parents[1]/'deploy'/'voice_bluetooth.py')
bt = importlib.util.module_from_spec(spec); spec.loader.exec_module(bt)
ADDRESS = 'AA:BB:CC:DD:EE:01'


class FakeBackend(bt.Backend):
    def __init__(self, fail=False, headset=True, audio=None, hfp_after_pair=None, known=True, probe=True, alive=True,
                 arrives=True, patch_date=(2023, 11, 6)):
        super().__init__()
        self._patch_date = patch_date            # 默认老固件：板子不主动连
        self.calls, self.saved, self.fail, self.probe_result, self.alive = [], None, fail, probe, alive
        self.arrives, self.said = arrives, []
        self.hfp_after_pair = headset if hfp_after_pair is None else hfp_after_pair
        self.device = {'address':ADDRESS,'name':'示例耳机','paired':False,'bonded':False,
                       'trusted':False,'connected':False,'headset':headset,
                       'audio':headset if audio is None else audio, 'known':known}
    def idle(self): pass
    def info(self, address): return dict(self.device) if self.device else None
    def ready(self, address): return bool(self.device and self.device['connected'])
    def configure(self, info): self.saved = dict(info)
    def probe(self, address):
        # 列表：依次返回（断开重连后第二次试开通话声道的结果不同）
        return self.probe_result.pop(0) if isinstance(self.probe_result, list) else self.probe_result
    def chip_alive(self, address):
        self.calls.append(['hcitool','rssi',address]); return self.alive
    def keep_active(self, address): self.kept = address      # 真实实现单独测（会写 /etc）
    def say(self, step, address):
        # 页面提示「放回充电仓再取出」后，用户照做：耳机自己连上来
        self.said.append(step)
        if step == 'waiting' and self.arrives and self.device: self.device['connected'] = True
    def status(self): return {'configured':dict(self.device) if self.device else None}
    def run(self, argv, timeout=6, check=True):
        self.calls.append(argv)
        if argv[:2] == ['btmgmt','info']: return 'current settings: powered ssp br/edr'
        if argv[:2] == ['bluetoothctl','trust']: self.device['trusted'] = True
        if argv[:2] == ['bluetoothctl','untrust']: self.device['trusted'] = False
        if 'pair' in argv:
            if self.fail: raise subprocess.TimeoutExpired(argv,18)
            # 真机上配对完连接还连着（板子发起的那条）
            self.device.update(paired=True,bonded=True,connected=True,headset=self.hfp_after_pair)
        if 'connect' in argv: self.device['connected'] = True
        if 'disconnect' in argv: self.device['connected'] = False
        if 'remove' in argv: self.device = None
        return ''


class HeadsetHelperTests(unittest.TestCase):
    def setUp(self):
        # 刚连上后等链路安静：默认立刻「安静了」，记下调用（专门的用例自己换）
        self.quiet_calls = []
        link = mock.Mock(MAX_WAIT=15.0)
        link.wait_quiet.side_effect = lambda **kw: (self.quiet_calls.append(kw) or ('quiet', 0.0))
        patcher = patch.object(bt, 'bt_link', return_value=link); patcher.start(); self.addCleanup(patcher.stop)

    def test_rejects_unknown_fields_and_command_injection_before_any_execution(self):
        for value in ({'action':'restart'}, {'action':[]}, {'action':'pair','address':'A; reboot'},
                      {'action':'scan','address':ADDRESS}, {'action':'connect','address':[]}, None):
            with self.assertRaises(ValueError): bt.validate(value)
        self.assertEqual(bt.validate({'action':'pair','address':ADDRESS})['address'],ADDRESS)

    def test_pairs_and_restores_bondable_without_restarting_any_daemon(self):
        backend = FakeBackend()
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            result = backend.connect(ADDRESS)
        self.assertTrue(result['configured']['bonded']); self.assertTrue(result['paired_only'])
        self.assertIsNone(backend.saved)          # 配对只到这里；连上通话服务（页面接着发连接）才存
        self.assertIn(['btmgmt','bondable','on'],backend.calls)
        self.assertEqual(backend.calls[-1],['btmgmt','bondable','off'])
        self.assertFalse(any(c[0] == 'systemctl' or 'remove' in c or 'power' in c for c in backend.calls))

    def test_timeout_restores_pairing_setting_and_does_not_publish_configuration(self):
        backend = FakeBackend(fail=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            with self.assertRaises(subprocess.TimeoutExpired): backend.connect(ADDRESS)
        self.assertEqual(backend.calls[-1],['btmgmt','bondable','off']); self.assertIsNone(backend.saved)

    def test_failed_pairing_removes_only_the_trust_added_by_this_attempt(self):
        untrust = ['bluetoothctl','untrust',ADDRESS]
        backend = FakeBackend(fail=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            with self.assertRaises(subprocess.TimeoutExpired): backend.connect(ADDRESS)
        self.assertIn(untrust,backend.calls); self.assertFalse(backend.device['trusted'])
        self.assertLess(backend.calls.index(untrust),backend.calls.index(['btmgmt','bondable','off']))
        backend = FakeBackend(fail=True); backend.device['trusted'] = True
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            with self.assertRaises(subprocess.TimeoutExpired): backend.connect(ADDRESS)
        self.assertNotIn(untrust,backend.calls); self.assertTrue(backend.device['trusted'])
        backend = FakeBackend()
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            backend.connect(ADDRESS)
        self.assertNotIn(untrust,backend.calls); self.assertTrue(backend.device['trusted'])

    def test_paired_headset_keeps_trust_when_call_microphone_is_not_ready_yet(self):
        untrust = ['bluetoothctl','untrust',ADDRESS]
        backend = FakeBackend()
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                patch.object(backend,'hand_back',side_effect=RuntimeError('耳机已配对，但配对用的连接断不开')):
            with self.assertRaises(RuntimeError): backend.connect(ADDRESS)
        self.assertTrue(backend.device['paired']); self.assertTrue(backend.device['trusted'])
        self.assertNotIn(untrust,backend.calls)
        self.assertEqual(backend.calls[-1],['btmgmt','bondable','off'])

    def test_failed_untrust_does_not_hide_the_pairing_error(self):
        backend = FakeBackend(fail=True); run = backend.run
        def broken_untrust(argv, timeout=6, check=True):
            if argv[:2] == ['bluetoothctl','untrust']: raise RuntimeError('untrust failed')
            return run(argv, timeout, check)
        backend.run = broken_untrust
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            with self.assertRaises(subprocess.TimeoutExpired): backend.connect(ADDRESS)
        self.assertEqual(backend.calls[-1],['btmgmt','bondable','off'])

    def test_real_run_reports_hung_or_missing_commands_in_chinese(self):
        backend = bt.Backend()
        with patch.object(bt.subprocess,'run',side_effect=subprocess.TimeoutExpired(['bluetoothctl','info'],6)):
            with self.assertRaisesRegex(RuntimeError,r'^蓝牙命令没有响应（bluetoothctl），请稍后重试$'):
                backend.run(['bluetoothctl','info',ADDRESS])
        with patch.object(bt.subprocess,'run',side_effect=FileNotFoundError(2,'No such file or directory')):
            with self.assertRaisesRegex(RuntimeError,r'^系统缺少蓝牙命令 btmgmt$'):
                backend.run(['btmgmt','info'],check=False)
        with patch.object(bt.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'\x1b[0mDevice ok','')):
            self.assertEqual(backend.run(['bluetoothctl','show']),'Device ok')

    def test_already_connected_headset_only_saves_route_without_scanning_or_pairing(self):
        backend = FakeBackend()
        backend.device.update(paired=True,bonded=True,connected=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                patch.object(backend,'idle',side_effect=RuntimeError('torque is on')):
            result = backend.connect(ADDRESS)
        self.assertTrue(result['configured']['connected']); self.assertIsNotNone(backend.saved)
        self.assertEqual(backend.calls,[])

    def test_non_audio_device_cannot_be_trusted_or_paired(self):
        backend = FakeBackend(headset=False, audio=False)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            with self.assertRaisesRegex(RuntimeError,'不是蓝牙耳机'): backend.connect(ADDRESS)
        self.assertEqual(backend.calls,[['btmgmt','info']])

    def test_headset_without_hfp_in_advertising_is_paired_then_confirmed(self):
        # 绿联等耳机配对模式下广播里没有 HFP UUID，配对后 SDP 才有
        backend = FakeBackend(headset=False, audio=True, hfp_after_pair=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            result = backend.connect(ADDRESS)
        self.assertTrue(result['configured']['headset']); self.assertTrue(result['paired_only'])
        self.assertNotIn(['bluetoothctl','remove',ADDRESS],backend.calls)

    def test_audio_device_without_hfp_after_pairing_is_unpaired_again(self):
        backend = FakeBackend(headset=False, audio=True, hfp_after_pair=False)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                patch.object(bt.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'没有 HFP'): backend.connect(ADDRESS)
        self.assertIn(['bluetoothctl','remove',ADDRESS],backend.calls)
        self.assertIsNone(backend.saved)
        self.assertEqual(backend.calls[-1],['btmgmt','bondable','off'])

    def test_already_paired_audio_device_without_hfp_is_not_removed(self):
        backend = FakeBackend(headset=False, audio=True)
        backend.device.update(paired=True,bonded=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                patch.object(bt.time,'sleep'):
            with self.assertRaises(RuntimeError): backend.connect(ADDRESS)
        self.assertNotIn(['bluetoothctl','remove',ADDRESS],backend.calls)

    def scan_with(self, scan_output, links='', devices='', info=None, emit=None, stop=None, kernel='', backend=None):
        """假扫描：scanner 的输出 = scan_output，devices 里的「Device 地址 名字」行会接在「开始搜索」之后
        当成这次搜到的 [NEW] 行；时钟每睡一次走 1 秒。回 (结果, 走了几秒)。
        不管正常结束还是报错，都检查搜索进程被停掉了。"""
        backend = backend or bt.Backend(); clock = [100.0]
        text = scan_output + ''.join('[NEW] ' + line + '\n' for line in devices.splitlines() if line)
        scanner = mock.Mock(); scanner.poll.return_value = text
        def run(argv, timeout=6, check=True):
            if argv[:2] == ['hcitool','con']: return links
            if argv[0] == 'journalctl': return kernel
            return ''
        def sleep(seconds): clock[0] += seconds
        try:
            with patch.object(backend,'idle'), patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                    patch.object(backend,'run',side_effect=run), patch.object(backend,'status',return_value={}), \
                    patch.object(backend,'scanner',return_value=scanner), \
                    patch.object(backend,'info',side_effect=info or (lambda address: None)), \
                    patch.object(bt,'saved_headset',return_value=None), \
                    patch.object(bt.time,'sleep',side_effect=sleep), patch.object(bt.time,'monotonic',side_effect=lambda: clock[0]):
                result = backend.scan(emit=emit, stop=stop)
        finally:
            scanner.stop.assert_called_once()                     # 正常结束、报错、提前停：都要停掉搜索进程
        return result, clock[0] - 100.0

    def test_scan_that_never_started_is_reported_not_returned_as_empty_success(self):
        # 芯片卡住时 bluetoothctl 只回这一行，从来没开始搜
        with self.assertRaisesRegex(RuntimeError,'蓝牙搜索没有启动.*重启鸭子'):
            self.scan_with('SetDiscoveryFilter success\n')        # 4 秒内没开始就报，不等满 16 秒
        with self.assertRaisesRegex(RuntimeError,'卡着到 2C:DE:DF:14:10:99 的旧连接'):
            self.scan_with('SetDiscoveryFilter success\n',
                           'Connections:\n\t< ACL 2C:DE:DF:14:10:99 handle 128 state 1 lm CENTRAL AUTH ENCRYPT\n')
        with self.assertRaisesRegex(RuntimeError,'另一个蓝牙搜索正在进行'):
            self.scan_with('Failed to start discovery: org.bluez.Error.InProgress\n')
        result, took = self.scan_with('[CHG] Controller E4:85:FB:49:80:AA Discovering: yes\n')
        self.assertEqual(result['devices'], []); self.assertEqual(took, bt.SCAN_SECONDS)   # 没找到：搜满再回

    def test_scan_reports_each_headset_as_soon_as_it_is_found_and_keeps_searching(self):
        headset = {'address':ADDRESS,'name':'UGREEN','paired':False,'bonded':False,'connected':False,
                   'trusted':False,'headset':False,'audio':True,'known':True}
        emitted = []
        result, took = self.scan_with('Discovery started\n', devices='Device %s UGREEN\n' % ADDRESS,
                                      info=lambda address: dict(headset), emit=emitted.append)
        self.assertEqual([d['address'] for d in emitted], [ADDRESS])        # 找到就报，每副只报一次
        self.assertEqual([d['address'] for d in result['devices']], [ADDRESS])
        self.assertEqual(took, bt.SCAN_SECONDS)                             # 找到了也接着搜满，不提前停
        self.assertIn('搜索', result['timings'])

    def test_forget_warns_when_a_dead_link_to_the_headset_remains(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        run = backend.run
        backend.run = lambda argv, timeout=6, check=True: (
            'Connections:\n\t< ACL %s handle 128 state 1 lm CENTRAL\n' % ADDRESS if argv[:2] == ['hcitool','con']
            else run(argv, timeout, check))
        with tempfile.TemporaryDirectory() as directory:
            config, alsa = Path(directory)/'config.json', Path(directory)/'alsa.conf'
            with patch.object(bt,'CONFIG',config),patch.object(bt,'ALSA',alsa):
                bt.Backend().configure({'address':ADDRESS,'name':'示例耳机'})
                result = backend.disconnect(ADDRESS, forget=True)
                self.assertFalse(config.exists())        # 照样删掉保存的耳机
        self.assertIn('重启鸭子', result['warning'])

    def test_helper_prints_one_found_line_per_headset_before_the_done_line(self):
        import contextlib, io, json
        headset = {'address':ADDRESS,'name':'UGREEN'}
        def scan(self, emit=None, stop=None):
            self.stop_given = stop is not None
            emit(dict(headset)); return {'devices':[headset]}
        out = io.StringIO()
        with patch.object(bt.os,'geteuid',return_value=0), patch.object(bt,'operation_lock',contextlib.nullcontext), \
                patch.object(bt.Backend,'scan',scan), patch.object(bt.sys,'stdin') as stdin, \
                contextlib.redirect_stdout(out):
            stdin.buffer.read.return_value = b'{"action":"scan"}'
            self.assertEqual(bt.main(), 0)
        lines = [json.loads(l) for l in out.getvalue().splitlines()]
        self.assertEqual([l['step'] for l in lines], ['found','done'])
        self.assertEqual(lines[0]['detail']['address'], ADDRESS)

    def test_stop_ends_the_scan_early_and_keeps_what_was_found(self):
        headset = {'address':ADDRESS,'name':'UGREEN','audio':True}
        stop = lambda: bt.time.monotonic() >= 103                       # 用户在第 3 秒点了「停止搜索」
        result, took = self.scan_with('Discovery started\n', devices='Device %s UGREEN\n' % ADDRESS,
                                      info=lambda a: dict(headset), stop=stop)
        self.assertEqual(took, 3)                                          # 第 3 秒就停，不搜满 16 秒
        self.assertEqual([d['address'] for d in result['devices']], [ADDRESS])

    def test_inprogress_with_kernel_timeouts_is_reported_as_a_stuck_chip_not_another_scan(self):
        out = 'Failed to start discovery: org.bluez.Error.InProgress\n'
        with self.assertRaisesRegex(RuntimeError,'蓝牙芯片没有响应.*重启鸭子'):
            self.scan_with(out, kernel='Bluetooth: hci0: command 0x0408 tx timeout\n')
        with self.assertRaisesRegex(RuntimeError,'另一个蓝牙搜索正在进行'):
            self.scan_with(out, kernel='')

    def test_connect_stops_background_discovery_before_pairing(self):
        # 2026-12-02 13:25：后台 35 秒搜索一直开到试开通话声道之后，声道超时、芯片随后卡死
        backend = FakeBackend(); device = backend.device; backend.device = None
        events = []
        class Proc:
            def poll(self): return 0 if 'stopped' in events else None
            def terminate(self): events.append('stopped')
            def wait(self, timeout=None): return 0
        scanner = mock.Mock(); scanner.proc = Proc()
        scanner.poll.return_value = 'SetDiscoveryFilter success\nDiscovery started\n'
        def start_scan(seconds):
            events.append('scan'); return scanner
        run = backend.run
        def tracking_run(argv, timeout=6, check=True):
            if 'pair' in argv: events.append('pair')
            return run(argv, timeout, check)
        backend.run = tracking_run
        real_info = backend.info
        def info(address):
            if events == ['scan']: backend.device = device       # 开搜以后耳机出现
            return real_info(address)
        backend.info = info
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'), \
                patch.object(backend,'scanner',side_effect=start_scan):
            backend.connect(ADDRESS)
        self.assertEqual(events[:3], ['scan','stopped','pair'])           # 先停搜，再配对

    def test_connect_reports_a_discovery_that_never_started(self):
        backend = FakeBackend(); backend.device = None
        scanner = mock.Mock(); scanner.proc = mock.Mock(); scanner.proc.poll.return_value = None
        scanner.poll.return_value = 'SetDiscoveryFilter success\n'
        clock = [0.0]
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                patch.object(bt.time,'sleep',side_effect=lambda s: clock.__setitem__(0, clock[0]+s)), \
                patch.object(bt.time,'monotonic',side_effect=lambda: clock[0]), \
                patch.object(backend,'scanner',return_value=scanner), patch.object(backend,'chip_stuck',return_value=True):
            with self.assertRaisesRegex(RuntimeError,'蓝牙芯片没有响应'): backend.connect(ADDRESS)
        scanner.proc.terminate.assert_called()                             # 没开始的搜索也要停掉
        self.assertNotIn(['btmgmt','bondable','on'], backend.calls)

    def test_sigalrm_timeout_is_not_reported_as_a_missing_command(self):
        backend = bt.Backend()
        with patch.object(bt.subprocess,'run',side_effect=TimeoutError('语音蓝牙操作超时，请重试')):
            with self.assertRaisesRegex(TimeoutError,'操作超时'): backend.run(['bluetoothctl','connect',ADDRESS])

    def test_missing_hcitool_does_not_break_forget(self):
        backend = bt.Backend()
        with patch.object(bt.subprocess,'run',side_effect=FileNotFoundError(2,'No such file')):
            self.assertEqual(backend.links(), set())

    def test_failing_bondable_off_does_not_hide_the_real_error(self):
        backend = FakeBackend(fail=True); run = backend.run
        def broken(argv, timeout=6, check=True):
            if argv == ['btmgmt','bondable','off']: raise RuntimeError('蓝牙命令没有响应（btmgmt），请稍后重试')
            return run(argv, timeout, check)
        backend.run = broken
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            with self.assertRaises(subprocess.TimeoutExpired): backend.connect(ADDRESS)   # 原来的配对错误

    def test_each_scan_starts_its_own_timing_log(self):
        # 中控进程里一直用同一个 Backend：上一次的分步用时不能混进这一次的日志
        backend = bt.Backend(); backend.mark('上一次的步骤')
        headset = {'address':ADDRESS,'name':'UGREEN','audio':True}
        result, _ = self.scan_with('Discovery started\n', devices='Device %s UGREEN\n' % ADDRESS,
                                   info=lambda a: dict(headset), backend=backend)
        self.assertNotIn('上一次', result['timings'])
        self.assertEqual(result['timings'].count('搜索'), 1)

    def test_connect_gives_up_cleanly_when_the_time_budget_runs_out(self):
        backend = bt.Backend(); clock = [0.0]
        with patch.object(bt.time,'monotonic',side_effect=lambda: clock[0]):
            backend.begin(55); clock[0] = 54
            with self.assertRaisesRegex(RuntimeError,'连接用时太长'): backend.left(6)
            clock[0] = 50
            self.assertEqual(backend.left(6), 5)                           # 只剩 5 秒：这一步最多给 5 秒

    def test_probe_waits_for_discovery_to_stop_before_opening_the_voice_channel(self):
        backend = bt.Backend(); shows = iter(['Discovering: yes', 'Discovering: yes', 'Discovering: no'])
        calls = []
        pcms = '/org/bluealsa/hci0/dev_AA_BB_CC_DD_EE_01/hfpag/source\n'
        def run(argv, timeout=6, check=True):
            calls.append(argv[:2])
            if argv[:2] == ['bluetoothctl','show']: return next(shows)
            if argv[1] == 'info': return 'Selected codec: mSBC\n'
            return pcms
        with patch.object(backend,'run',side_effect=run), patch.object(bt.time,'sleep'), \
                patch.object(bt.subprocess,'Popen',side_effect=OSError('stop here')):
            self.assertIsNone(backend.probe(ADDRESS))
        self.assertEqual(calls.count(['bluetoothctl','show']), 3)         # 等到不在搜了才往下走

    def test_paired_headsets_are_listed_without_scanning(self):
        # 配对成功但最后试开声道失败：配对留着、没写保存记录。它必须出现在「已配对的耳机」里
        other = '11:22:33:44:55:66'; pad = '8D:55:E2:4F:DB:AA'
        backend = bt.Backend()
        infos = {ADDRESS:{'address':ADDRESS,'name':'UGREEN','paired':True,'connected':True,'audio':True},
                 other:{'address':other,'name':'旧耳机','paired':True,'connected':False,'audio':True},
                 pad:{'address':pad,'name':'Pro Controller','paired':True,'connected':True,'audio':False}}
        listing = ''.join('Device %s x\n' % a for a in infos)
        with patch.object(backend,'run',return_value=listing) as run, \
                patch.object(backend,'info',side_effect=lambda a: dict(infos[a])), \
                patch.object(backend,'ready',side_effect=lambda a: a == ADDRESS):
            rows = backend.paired_headsets()
        run.assert_called_once_with(['bluetoothctl','devices','Paired'], check=False)
        self.assertEqual([(r['address'], r['microphone_ready']) for r in rows], [(ADDRESS, True), (other, False)])

    def test_paired_audio_device_without_cached_hfp_can_still_be_forgotten(self):
        backend = FakeBackend(headset=False, audio=True); backend.device.update(paired=True, bonded=True)
        with patch.object(bt,'saved_headset',return_value=None):
            backend.disconnect(ADDRESS, forget=True)
        self.assertIsNone(backend.device)

    def test_info_treats_not_available_as_missing(self):
        # bluetoothctl 对已删除的设备回的也是「Device 开头」的一行
        for out in ('Device %s not available\n' % ADDRESS, '', 'Device %s (public)\n' % ADDRESS):
            backend = bt.Backend()
            with patch.object(backend,'run',return_value=out):
                self.assertIsNone(backend.info(ADDRESS), out)

    def test_forget_after_device_already_removed_still_clears_saved_headset(self):
        backend = FakeBackend(); backend.device = None            # BlueZ 里已经没有这台了
        with tempfile.TemporaryDirectory() as directory:
            config, alsa = Path(directory)/'config.json', Path(directory)/'alsa.conf'
            with patch.object(bt,'CONFIG',config),patch.object(bt,'ALSA',alsa):
                bt.Backend().configure({'address':ADDRESS,'name':'示例耳机'})
                backend.disconnect(ADDRESS, forget=True)
                self.assertFalse(config.exists()); self.assertFalse(alsa.exists())
        self.assertEqual(backend.calls, [['hcitool','con']])        # 没有 remove，只读查一次连接

    def test_forget_with_failing_remove_command_is_judged_by_recheck(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        run = backend.run
        def remove_hangs_but_works(argv, timeout=6, check=True):
            if 'remove' in argv:
                self.assertFalse(check); self.assertGreaterEqual(timeout, 20)
                backend.device = None
                return 'Failed to remove device'
            return run(argv, timeout, check)
        backend.run = remove_hangs_but_works
        with tempfile.TemporaryDirectory() as directory:
            config, alsa = Path(directory)/'config.json', Path(directory)/'alsa.conf'
            with patch.object(bt,'CONFIG',config),patch.object(bt,'ALSA',alsa):
                bt.Backend().configure({'address':ADDRESS,'name':'示例耳机'})
                backend.disconnect(ADDRESS, forget=True)
                self.assertFalse(config.exists())

    def test_device_whose_type_is_not_known_yet_is_paired_not_rejected(self):
        backend = FakeBackend(headset=False, audio=False, known=False, hfp_after_pair=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            result = backend.connect(ADDRESS)
        self.assertTrue(result['configured']['headset'])

    def test_known_non_audio_device_is_still_rejected(self):
        backend = FakeBackend(headset=False, audio=False, known=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            with self.assertRaisesRegex(RuntimeError,'不是蓝牙耳机'): backend.connect(ADDRESS)

    def test_headset_that_never_comes_back_explains_reseat_and_forget(self):
        backend = FakeBackend(arrives=False); backend.device.update(paired=True,bonded=True)
        clock = iter(range(0, 10000, 5))
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'), \
                patch.object(bt.time,'monotonic',side_effect=lambda: next(clock)):
            with self.assertRaisesRegex(RuntimeError,'没等到耳机连过来.*放回充电仓.*忘记.*重新配对'): backend.connect(ADDRESS)
        self.assertIsNone(backend.saved)
        self.assertEqual(backend.said, ['waiting'])
        self.assertFalse(any('connect' in c for c in backend.calls))

    def test_connected_headset_that_refuses_the_voice_channel_is_not_reported_as_ready(self):
        backend = FakeBackend(probe=False); backend.device.update(paired=True,bonded=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'没有回应通话声道.*放回充电仓'): backend.connect(ADDRESS)
        self.assertIsNone(backend.saved)
        backend = FakeBackend(probe=None); backend.device.update(paired=True,bonded=True)   # 判断不了就不拦
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            backend.connect(ADDRESS)
        self.assertIsNotNone(backend.saved)

    def test_probe_reads_audio_from_the_headset_source(self):
        backend = bt.Backend()
        pcms = '/org/bluealsa/hci0/dev_AA_BB_CC_DD_EE_01/hfpag/sink\n/org/bluealsa/hci0/dev_AA_BB_CC_DD_EE_01/hfpag/source\n'
        for script, expected in (("import sys;sys.stdout.buffer.write(bytes(4096));sys.stdout.flush()", True),
                                 ("import sys;sys.stderr.write('Couldnt open PCM: Connection timed out')", False),
                                 ("import sys;sys.stderr.write('Device or resource busy')", None)):
            real = subprocess.Popen
            def fake_popen(argv, **kw):
                self.assertEqual(argv[:2], ['bluealsa-cli','open']); self.assertTrue(argv[2].endswith('/hfpag/source'))
                return real([sys.executable, '-c', script], **kw)
            with patch.object(backend,'run',return_value=pcms), patch.object(bt.subprocess,'Popen',side_effect=fake_popen):
                self.assertEqual(backend.probe(ADDRESS, wait=3), expected, script)

    def test_info_recognises_headsets_from_class_icon_or_audio_uuid(self):
        base = 'Device %s (public)\n\tName: UGREEN HiTune\n\tPaired: no\n' % ADDRESS
        cases = {'\tClass: 0x00240404\n':True, '\tIcon: audio-headphones\n':True,
                 '\tUUID: Audio Sink (0000110b-0000-1000-8000-00805f9b34fb)\n':True,
                 '\tClass: 0x0002010c\n\tIcon: computer\n':False, '\tClass: 0x00240414\n':False, '':False}
        for extra, audio in cases.items():
            backend = bt.Backend()
            with patch.object(backend,'run',return_value=base + extra):
                info = backend.info(ADDRESS)
            self.assertEqual(info['audio'],audio,extra); self.assertFalse(info['headset'])
        with patch.object(backend,'run',return_value=base + '\tUUID: Handsfree (0000111e-0000-1000-8000-00805f9b34fb)\n'):
            info = backend.info(ADDRESS)
        self.assertTrue(info['headset']); self.assertTrue(info['audio'])

    def test_scan_lists_headsets_without_hfp_and_checks_named_devices_first(self):
        beacons = ['11:22:33:44:%02X:%02X' % (i // 256, i % 256) for i in range(150)]
        listing = ''.join('Device %s %s\n' % (a, a.replace(':','-')) for a in beacons)
        listing += 'Device %s UGREEN HiTune\nDevice 66:55:44:33:22:11 LAPTOP\n' % ADDRESS
        looked = []
        def info(address):
            looked.append(address)
            return {'address':address,'name':address,'paired':False,'bonded':False,'connected':False,
                    'trusted':False,'headset':address == '66:55:44:33:22:11',
                    'audio':address in (ADDRESS,'66:55:44:33:22:11')}
        result, _ = self.scan_with('SetDiscoveryFilter success\nDiscovery started\n', devices=listing, info=info)
        self.assertEqual(looked[:2],[ADDRESS,'66:55:44:33:22:11'])
        self.assertEqual([d['address'] for d in result['devices']],[ADDRESS,'66:55:44:33:22:11'])
        self.assertEqual(len(looked),bt.SCAN_DEVICES)             # 每台只查一次，总数有上限
        self.assertEqual(len(set(looked)),len(looked))

    def test_probe_reports_codec_never_agreed_separately(self):
        backend = bt.Backend()
        pcms = '/org/bluealsa/hci0/dev_AA_BB_CC_DD_EE_01/hfpag/source\n'
        clock = [0.0]
        def run(argv, timeout=6, check=True):
            return 'Running: false\nSelected codec: \n' if argv[1] == 'info' else pcms
        with patch.object(backend,'run',side_effect=run), \
                patch.object(bt.time,'sleep',side_effect=lambda s: clock.__setitem__(0, clock[0]+s)), \
                patch.object(bt.time,'monotonic',side_effect=lambda: clock[0]), \
                patch.object(bt.subprocess,'Popen',side_effect=AssertionError('must not open without a codec')):
            self.assertEqual(backend.probe(ADDRESS), 'codec')

    def test_codec_stall_with_a_live_chip_asks_to_reseat_and_never_reconnects_from_the_board(self):
        backend = FakeBackend(probe='codec'); backend.device.update(paired=True,bonded=True,connected=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'没谈好通话编码.*放回充电仓'): backend.connect(ADDRESS)
        self.assertIsNone(backend.saved)
        # 实测：板子发起的连接会让 AIC8800 固件崩溃——这里既不断开也不重连
        self.assertFalse(any('connect' in c or 'disconnect' in c for c in backend.calls))
    def test_codec_stall_on_a_wedged_chip_asks_for_reboot_and_never_disconnects(self):
        # 实测：芯片卡死时再让板子断开，内核报命令超时、bluealsa 也卡死——这时只能重启
        for probe in ('codec', False):
            backend = FakeBackend(probe=probe, alive=False); backend.device.update(paired=True,bonded=True,connected=True)
            with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
                with self.assertRaisesRegex(RuntimeError,'蓝牙芯片停止响应.*重启鸭子'): backend.connect(ADDRESS)
            self.assertFalse(any('disconnect' in c for c in backend.calls))
            self.assertIsNone(backend.saved)

    def test_kernel_timeouts_also_count_as_a_wedged_chip(self):
        backend = FakeBackend(probe='codec', alive=None); backend.device.update(paired=True,bonded=True,connected=True)
        with patch.object(backend,'chip_stuck',return_value=True), \
                patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'蓝牙芯片停止响应'): backend.connect(ADDRESS)
        self.assertFalse(any('disconnect' in c for c in backend.calls))

    def test_chip_alive_reads_rssi_and_treats_timeouts_as_wedged(self):
        backend = bt.Backend()
        def result(out='', err=''): return subprocess.CompletedProcess(['hcitool'], 0, out, err)
        for reply, expected in ((result('RSSI return value: -7\n'), True),
                                (result(err='Read RSSI failed: Connection timed out\n'), False),
                                (result(err='Not connected.\n'), None),
                                (subprocess.TimeoutExpired(['hcitool'], 5), False),
                                (FileNotFoundError(), None)):
            with patch.object(bt.subprocess,'run',side_effect=[reply] if isinstance(reply, BaseException) else None,
                              return_value=None if isinstance(reply, BaseException) else reply) as run:
                self.assertIs(backend.chip_alive(ADDRESS), expected, reply)
            self.assertEqual(run.call_args.args[0], ['hcitool','rssi',ADDRESS])

    def test_saved_headset_reconnects_without_scanning_or_changing_adapter_settings(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                patch.object(backend,'idle',side_effect=RuntimeError('torque is on')):
            result = backend.connect(ADDRESS)
        self.assertTrue(result['configured']['connected'])
        self.assertEqual(backend.calls, [])                 # 板子不主动连：等耳机自己连过来
        self.assertEqual(backend.said, ['waiting','linked'])

    def test_already_linked_headset_is_used_without_asking_to_reseat(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            backend.connect(ADDRESS)
        self.assertIsNotNone(backend.saved); self.assertEqual(backend.said, [])

    def test_new_pairing_drops_the_board_made_link_and_returns_without_waiting(self):
        backend = FakeBackend()
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            result = backend.connect(ADDRESS)
        self.assertTrue(result['paired_only']); self.assertIsNone(backend.saved)
        steps = [c for c in backend.calls if c[0] == 'bluetoothctl' and c[1] != 'info']
        pair = next(i for i, c in enumerate(steps) if 'pair' in c)
        self.assertIn(['bluetoothctl','disconnect',ADDRESS], steps[pair:])
        self.assertFalse(any('connect' in c for c in steps))
        self.assertEqual(backend.said, [])       # 等耳机连回来是下一个请求（连接）的事
        self.assertIn('断开配对用的连接', backend.timings())
        # 接着的「连接」：耳机自己连回来，试开、存下
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            backend.connect(ADDRESS)
        self.assertIsNotNone(backend.saved); self.assertEqual(backend.said, ['waiting','linked'])
    def test_pairing_link_that_cannot_be_dropped_on_a_wedged_chip_asks_for_reboot(self):
        backend = FakeBackend(alive=False)
        run = backend.run
        backend.run = lambda argv, timeout=6, check=True: '' if 'disconnect' in argv else run(argv, timeout, check)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'蓝牙芯片停止响应'): backend.connect(ADDRESS)
        self.assertIsNone(backend.saved)

    def test_configuration_uses_fixed_sco_input_and_keeps_name_out_of_alsa_syntax(self):
        with tempfile.TemporaryDirectory() as directory:
            config, alsa = Path(directory)/'config.json', Path(directory)/'alsa.conf'
            with patch.object(bt,'CONFIG',config),patch.object(bt,'ALSA',alsa):
                bt.Backend().configure({'address':ADDRESS,'name':'name"; arbitrary'})
            self.assertIn('profile "sco"',alsa.read_text())
            self.assertNotIn('arbitrary',alsa.read_text())
            self.assertIn('microduck_bt_microphone',alsa.read_text())

    def test_status_is_available_only_when_component_is_ready(self):
        module = bt.components()     # 按路径加载同目录的 voice_components.py（-I 下不在 sys.path 里）
        self.assertTrue(callable(module.component_state))
        for state, available in (('ready', True), ('stopped', False), ('missing', False)):
            component = {'state':state, 'installed':state != 'missing', 'daemon':state == 'ready', 'hfp':state == 'ready'}
            fake = type('Components', (), {'component_state':staticmethod(lambda c=component: dict(c))})
            backend = bt.Backend()
            with patch.object(bt,'components',return_value=fake), patch.object(bt,'saved_headset',return_value=None), \
                    patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                    patch.object(backend,'run',return_value='Controller x\n\tPowered: yes\n'), \
                    patch.object(backend,'stuck_this_boot',return_value=False):
                result = backend.status()
            self.assertEqual(result, {'available':available, 'component':component, 'powered':True, 'configured':None,
                                      'paired':[], 'chip_stuck':False})

    def test_chip_stuck_means_any_hci_timeout_since_boot(self):
        for log, expected in (('Dec 03 16:57:16 duck kernel: Bluetooth: hci0: command 0x0406 tx timeout\n', True),
                              ('', False)):
            backend = bt.Backend(); calls = []
            backend.run = lambda argv, timeout=6, check=True, log=log: calls.append(argv) or log
            self.assertEqual(backend.stuck_this_boot(), expected)
            self.assertEqual(calls, [['journalctl','-k','-b','--no-pager','-q','--grep','tx timeout']])   # 只读日志，不发蓝牙命令
        backend = bt.Backend()
        def broken(argv, timeout=6, check=True): raise RuntimeError('journalctl 没有响应')
        backend.run = broken
        self.assertFalse(backend.stuck_this_boot())

    def test_reboot_needs_a_stopped_unpowered_duck_and_is_delayed(self):
        backend = FakeBackend(); calls = []
        backend.run = lambda argv, timeout=6, check=True: calls.append(argv) or ''
        with patch.object(backend,'idle',side_effect=RuntimeError('请先停止动作并卸力')):
            with self.assertRaisesRegex(RuntimeError,'卸力'): backend.reboot()
        self.assertEqual(calls, [])
        with patch.object(backend,'idle'), patch.object(backend,'status',return_value={'available':True}):
            self.assertEqual(backend.reboot(), {'available':True, 'rebooting':True})
        self.assertEqual(calls, [['systemd-run','--on-active=5','--unit=microduck-voice-bt-reboot','--quiet',
                                  '/usr/bin/systemctl','reboot']])
        self.assertEqual(bt.validate({'action':'reboot'}), {'action':'reboot'})
        with self.assertRaises(ValueError): bt.validate({'action':'reboot','address':ADDRESS})

    def test_missing_component_message_points_to_the_microphone_page(self):
        backend = FakeBackend()
        with patch.object(bt.shutil,'which',return_value=None):
            with self.assertRaisesRegex(RuntimeError,'请先在「麦克风」页安装'): backend.connect(ADDRESS)
            with patch.object(backend,'idle'), self.assertRaisesRegex(RuntimeError,'请先在「麦克风」页安装'):
                bt.Backend.scan(backend)
        self.assertEqual(backend.calls,[])

    def test_scan_fails_closed_when_motion_state_is_not_idle(self):
        for bus in ({'policy_enabled':True,'native':{'torque_enabled':False}},
                    {'policy_enabled':False,'native':{'torque_enabled':True}}, {}):
            backend = bt.Backend()
            with patch.object(bt,'rpc_state',return_value=bus),patch.object(backend,'run') as run:
                with self.assertRaises(RuntimeError):backend.scan()
                run.assert_not_called()

    def test_disconnect_preserves_pairing_and_saved_audio_route(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        with tempfile.TemporaryDirectory() as directory:
            config, alsa = Path(directory)/'config.json', Path(directory)/'alsa.conf'
            with patch.object(bt,'CONFIG',config),patch.object(bt,'ALSA',alsa):
                bt.Backend().configure(backend.device)
                result = backend.disconnect(ADDRESS)
                self.assertTrue(config.exists()); self.assertTrue(alsa.exists())
        self.assertFalse(result['configured']['connected']); self.assertTrue(result['configured']['paired'])
        self.assertEqual(backend.calls,[['bluetoothctl','disconnect',ADDRESS]])

    def test_disconnect_that_completes_after_the_command_times_out_is_a_success(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        run = backend.run
        def slow(argv, timeout=6, check=True):
            if 'disconnect' in argv:
                backend.device['connected'] = False         # 实测：耳机已经断开，命令本身 15 秒没返回
                raise RuntimeError('蓝牙命令没有响应（bluetoothctl），请稍后重试')
            return run(argv, timeout, check)
        backend.run = slow
        with patch.object(bt, 'saved_headset', return_value={'address':ADDRESS,'name':'示例耳机'}), \
                patch.object(bt.time,'sleep'):
            backend.disconnect(ADDRESS)
        self.assertFalse(backend.device['connected'])

    def test_connect_turns_sniff_off_before_anything_else(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            backend.connect(ADDRESS)
        self.assertEqual(backend.kept, ADDRESS)

    def test_keep_active_writes_boot_dropin_once_and_sets_link_policy(self):
        with tempfile.TemporaryDirectory() as d:
            dropin = Path(d) / 'bluealsa.service.d' / '60-microduck-no-sniff.conf'
            backend = bt.Backend(); calls = []
            backend.run = lambda argv, timeout=6, check=True: calls.append(argv) or ''
            backend.links = lambda: {ADDRESS}
            with patch.object(bt, 'NO_SNIFF', dropin):
                backend.keep_active(ADDRESS)
                self.assertEqual(dropin.read_text(encoding='utf-8'), bt.NO_SNIFF_TEXT)
                # 开机时 hci0 可能还没出现、芯片重新初始化会把 SNIFF 写回：后台循环补上，不是只设一次；
                # 同一个循环把 ACL 计数写给 bt_link（语音服务读不了 hci）
                self.assertTrue(bt.NO_SNIFF_TEXT.startswith('# Microduck'))
                self.assertIn("ExecStartPost=-+/bin/sh -c '", bt.NO_SNIFF_TEXT)
                self.assertIn('hciconfig hci0 lp RSWITCH', bt.NO_SNIFF_LOOP)
                self.assertIn('/run/microduck-bt/acl', bt.NO_SNIFF_LOOP)
                self.assertEqual(calls, [['systemctl','daemon-reload'], ['hciconfig','hci0','lp','RSWITCH'],
                                         ['hcitool','lp',ADDRESS,'RSWITCH']])
                calls.clear(); backend.links = lambda: set()
                backend.keep_active(ADDRESS)                     # 已经写过：不再 daemon-reload；耳机没连着就不改单条连接
                self.assertEqual(calls, [['hciconfig','hci0','lp','RSWITCH']])

    def test_keep_active_failures_never_block_connecting(self):
        backend = bt.Backend()
        def broken(argv, timeout=6, check=True): raise RuntimeError('蓝牙命令没有响应')
        backend.run = broken; backend.links = lambda: {ADDRESS}
        with patch.object(bt, 'NO_SNIFF', Path('/nonexistent-dir/x/60.conf')), patch.object(bt, 'atomic', side_effect=OSError('ro')):
            backend.keep_active(ADDRESS)                         # 不抛

    def test_freshly_linked_headset_waits_for_a_quiet_link_before_the_voice_channel(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            backend.connect(ADDRESS)
        self.assertEqual(len(self.quiet_calls), 1)                 # 看着它连上的：等链路安静
        self.assertLessEqual(self.quiet_calls[0]['max_wait'], 15.0)
        self.assertIn('等链路安静 0.0 秒（安静了）', backend.timings())
        self.quiet_calls.clear()
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            backend.connect(ADDRESS)
        self.assertEqual(self.quiet_calls, [])                     # 早就连着的：链路早安静了，不用等
    def test_bt_patch_date_is_read_from_the_kernel_log(self):
        for log, expected in (('aicbsp: bt patch version: - Aug 01 2025 11:05:26 - git a26f071\n', (2025, 8, 1)),
                              ('aicbsp: bt patch version: - Nov 06 2023 12:44:17 - git 1f5d13b\n', (2023, 11, 6)),
                              ('nothing here\n', None)):
            backend = bt.Backend()
            backend.run = lambda argv, timeout=6, check=True, log=log: log
            self.assertEqual(backend.bt_patch_date(), expected)
            self.assertFalse(backend.can_dial())                     # 默认哪个固件都不主动连（新固件也会崩溃）
            with patch.object(bt, 'SAFE_DIAL_FROM', (2025, 8, 1)):
                self.assertEqual(backend.can_dial(), expected is not None and expected >= (2025, 8, 1))
        backend = bt.Backend()
        def broken(argv, timeout=6, check=True): raise RuntimeError('journalctl 没有响应')
        backend.run = broken
        with patch.object(bt, 'SAFE_DIAL_FROM', (2025, 8, 1)):
            self.assertFalse(backend.can_dial())                    # 判断不了：按老固件，不主动连

    def test_new_firmware_does_not_dial_by_default(self):
        # 实测 12-03 16:56：新固件下板子主动连，3 秒后芯片崩溃（同一个 Vendor 事件），断开时卡死
        backend = FakeBackend(patch_date=(2025, 8, 1)); backend.device.update(paired=True,bonded=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            backend.connect(ADDRESS)
        self.assertFalse(any('connect' in c for c in backend.calls))
        self.assertEqual(backend.said, ['waiting','linked'])
        backend = FakeBackend(patch_date=(2025, 8, 1))                # 配对：照样交还连接，等耳机自己连回来
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            result = backend.connect(ADDRESS)
        self.assertTrue(result.get('paired_only'))
        self.assertTrue(any('disconnect' in c for c in backend.calls))

    @patch.object(bt, 'SAFE_DIAL_FROM', (2025, 8, 1))   # 假如以后有固件真的能主动连
    def test_new_firmware_dials_a_paired_headset_instead_of_asking_to_reseat(self):
        backend = FakeBackend(patch_date=(2025, 8, 1)); backend.device.update(paired=True,bonded=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            backend.connect(ADDRESS)
        self.assertIsNotNone(backend.saved)
        self.assertIn(['bluetoothctl','--timeout','12','connect',ADDRESS], backend.calls)
        self.assertEqual(backend.said, [])                          # 不用提示放回充电仓
        self.assertEqual(len(self.quiet_calls), 1)                  # 板子刚连上：照样等链路安静
        self.assertIn('板子连上耳机', backend.timings())

    @patch.object(bt, 'SAFE_DIAL_FROM', (2025, 8, 1))   # 假如以后有固件真的能主动连
    def test_new_firmware_falls_back_to_waiting_when_the_headset_does_not_answer(self):
        backend = FakeBackend(patch_date=(2025, 8, 1)); backend.device.update(paired=True,bonded=True)
        run = backend.run
        backend.run = lambda argv, timeout=6, check=True: '' if 'connect' in argv else run(argv, timeout, check)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            backend.connect(ADDRESS)                                 # 耳机在充电仓里：连不上，改等它自己连过来
        self.assertEqual(backend.said, ['waiting','linked']); self.assertIsNotNone(backend.saved)

    def test_old_firmware_never_dials(self):
        backend = FakeBackend(patch_date=(2023, 11, 6)); backend.device.update(paired=True,bonded=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            backend.connect(ADDRESS)
        self.assertFalse(any('connect' in c for c in backend.calls))
        backend = FakeBackend(patch_date=None); backend.device.update(paired=True,bonded=True)   # 查不到版本
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            backend.connect(ADDRESS)
        self.assertFalse(any('connect' in c for c in backend.calls))

    @patch.object(bt, 'SAFE_DIAL_FROM', (2025, 8, 1))   # 假如以后有固件真的能主动连
    def test_new_firmware_pairing_keeps_the_link_and_finishes_in_one_request(self):
        backend = FakeBackend(patch_date=(2025, 8, 1))
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), patch.object(bt.time,'sleep'):
            result = backend.connect(ADDRESS)
        self.assertNotIn('paired_only', result); self.assertIsNotNone(backend.saved)
        self.assertFalse(any('disconnect' in c for c in backend.calls))
        self.assertEqual(backend.said, [])
        self.assertEqual(backend.calls[-1], ['btmgmt','bondable','off'])

    def test_forget_removes_only_selected_headset_and_its_audio_configuration(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        with tempfile.TemporaryDirectory() as directory:
            config, alsa = Path(directory)/'config.json', Path(directory)/'alsa.conf'
            with patch.object(bt,'CONFIG',config),patch.object(bt,'ALSA',alsa):
                bt.Backend().configure(backend.device)
                backend.disconnect(ADDRESS,forget=True)
                self.assertFalse(config.exists()); self.assertFalse(alsa.exists())
        self.assertIsNone(backend.device)
        # 忘记后只读查一次内核连接（看有没有卡住的旧连接），其它命令只有 remove
        self.assertEqual([c for c in backend.calls if c != ['hcitool','con']],[['bluetoothctl','remove',ADDRESS]])

    def test_non_headset_cannot_be_disconnected_or_forgotten(self):
        backend = FakeBackend(headset=False)
        with patch.object(bt,'saved_headset',return_value=None):
            for forget in (False,True):
                with self.assertRaises(RuntimeError):backend.disconnect(ADDRESS,forget=forget)
        self.assertEqual(backend.calls,[])

    def test_forgetting_another_headset_preserves_current_configuration(self):
        backend = FakeBackend()
        with tempfile.TemporaryDirectory() as directory:
            config, alsa = Path(directory)/'config.json', Path(directory)/'alsa.conf'
            with patch.object(bt,'CONFIG',config),patch.object(bt,'ALSA',alsa):
                bt.Backend().configure({'address':'11:22:33:44:55:66','name':'Other headset'})
                original=(config.read_bytes(),alsa.read_bytes())
                backend.disconnect(ADDRESS,forget=True)
                self.assertEqual((config.read_bytes(),alsa.read_bytes()),original)


if __name__ == '__main__': unittest.main()
