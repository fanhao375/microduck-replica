import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess

spec = importlib.util.spec_from_file_location('voice_bt_root', Path(__file__).resolve().parents[1]/'deploy'/'voice_bluetooth.py')
bt = importlib.util.module_from_spec(spec); spec.loader.exec_module(bt)
ADDRESS = 'AA:BB:CC:DD:EE:01'


class FakeBackend(bt.Backend):
    def __init__(self, fail=False, headset=True):
        self.calls, self.saved, self.fail = [], None, fail
        self.device = {'address':ADDRESS,'name':'示例耳机','paired':False,'bonded':False,
                       'trusted':False,'connected':False,'headset':headset}
    def idle(self): pass
    def info(self, address): return dict(self.device) if self.device else None
    def ready(self, address): return bool(self.device and self.device['connected'])
    def configure(self, info): self.saved = dict(info)
    def status(self): return {'configured':dict(self.device) if self.device else None}
    def run(self, argv, timeout=6, check=True):
        self.calls.append(argv)
        if argv[:2] == ['btmgmt','info']: return 'current settings: powered ssp br/edr'
        if argv[:2] == ['bluetoothctl','trust']: self.device['trusted'] = True
        if argv[:2] == ['bluetoothctl','untrust']: self.device['trusted'] = False
        if 'pair' in argv:
            if self.fail: raise subprocess.TimeoutExpired(argv,18)
            self.device.update(paired=True,bonded=True)
        if 'connect' in argv: self.device['connected'] = True
        if 'disconnect' in argv: self.device['connected'] = False
        if 'remove' in argv: self.device = None
        return ''


class HeadsetHelperTests(unittest.TestCase):
    def test_rejects_unknown_fields_and_command_injection_before_any_execution(self):
        for value in ({'action':'restart'}, {'action':[]}, {'action':'pair','address':'A; reboot'},
                      {'action':'scan','address':ADDRESS}, {'action':'connect','address':[]}, None):
            with self.assertRaises(ValueError): bt.validate(value)
        self.assertEqual(bt.validate({'action':'pair','address':ADDRESS})['address'],ADDRESS)

    def test_pairs_and_restores_bondable_without_restarting_any_daemon(self):
        backend = FakeBackend()
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            result = backend.connect(ADDRESS)
        self.assertTrue(result['configured']['bonded']); self.assertIsNotNone(backend.saved)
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
                patch.object(backend,'use_headset',side_effect=RuntimeError('耳机已配对，通话麦克风尚未连接')):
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

    def test_non_headset_cannot_be_trusted_or_paired(self):
        backend = FakeBackend(headset=False)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'):
            with self.assertRaises(RuntimeError): backend.connect(ADDRESS)
        self.assertEqual(backend.calls,[['btmgmt','info']])

    def test_saved_headset_reconnects_without_scanning_or_changing_adapter_settings(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True)
        with patch.object(bt.shutil,'which',return_value='/usr/bin/bluealsa-cli'), \
                patch.object(backend,'idle',side_effect=RuntimeError('torque is on')):
            result = backend.connect(ADDRESS)
        self.assertTrue(result['configured']['connected'])
        self.assertEqual(backend.calls,[['bluetoothctl','--timeout','10','connect',ADDRESS]])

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
                    patch.object(backend,'run',return_value='Controller x\n\tPowered: yes\n'):
                result = backend.status()
            self.assertEqual(result, {'available':available, 'component':component, 'powered':True, 'configured':None})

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

    def test_forget_removes_only_selected_headset_and_its_audio_configuration(self):
        backend = FakeBackend(); backend.device.update(paired=True,bonded=True,connected=True)
        with tempfile.TemporaryDirectory() as directory:
            config, alsa = Path(directory)/'config.json', Path(directory)/'alsa.conf'
            with patch.object(bt,'CONFIG',config),patch.object(bt,'ALSA',alsa):
                bt.Backend().configure(backend.device)
                backend.disconnect(ADDRESS,forget=True)
                self.assertFalse(config.exists()); self.assertFalse(alsa.exists())
        self.assertIsNone(backend.device)
        self.assertEqual(backend.calls,[['bluetoothctl','remove',ADDRESS]])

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
