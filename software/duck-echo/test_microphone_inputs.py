import array
import json
import math
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import microphone_inputs as inputs
from continuous_audio import PcmSegmenter


class FakeAnalog:
    def __init__(self, path):
        self.path, self.source, self.calls = path, None, []
    def select(self, source):
        self.calls.append(source)
        self.source = source
    def restore(self):
        self.select(json.loads(self.path.read_text())['source'] if self.path.exists() else 'onboard')


class InputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'source.json'
        self.analog = FakeAnalog(self.path)
        self.routes = inputs.InputRoutes(self.analog, 'plughw:CARD=aic3104,DEV=0', ready=lambda: None)

    def test_switches_capture_without_changing_the_speaker_or_analog_mixer_for_bluetooth(self):
        self.routes.restore(); self.routes.select('bluetooth')
        self.assertEqual(self.routes.source, 'bluetooth')
        self.assertEqual(self.routes.capture_device, inputs.BLUETOOTH_PCM)
        self.assertEqual(self.analog.calls, ['onboard'])
        self.routes.select('external_j2')
        self.assertEqual(self.routes.capture_device, 'plughw:CARD=aic3104,DEV=0')
        self.assertEqual(self.routes.source, 'external_j2')

    def test_unavailable_headset_does_not_change_current_route(self):
        self.routes.select('external_j9')
        self.routes.ready = lambda: (_ for _ in ()).throw(RuntimeError('disconnected'))
        with self.assertRaises(RuntimeError): self.routes.select('bluetooth')
        self.assertEqual(self.routes.source, 'external_j9')
        self.assertEqual(self.routes.capture_device, self.routes.device)
        self.assertEqual(self.analog.calls, ['external_j9'])

    def test_restores_bluetooth_preference_without_touching_analog_inputs(self):
        self.path.write_text(json.dumps({'source': 'bluetooth'}))
        self.routes.restore()
        self.assertEqual(self.routes.source, 'bluetooth')
        self.assertEqual(self.analog.calls, [])

    def test_missing_saved_headset_falls_back_with_notice_not_error_and_keeps_preference(self):
        # 开机时耳机没连：临时用板载 + 提示，不抛错（不会变成 route_error）
        self.path.write_text(json.dumps({'source': 'bluetooth'}))
        self.routes.ready = lambda: (_ for _ in ()).throw(RuntimeError('disconnected'))
        with self.assertLogs('duck-echo', level='WARNING'):
            self.routes.restore()
        self.assertEqual(self.routes.source, 'onboard')
        self.assertEqual(self.routes.capture_device, self.routes.device)
        self.assertEqual(self.analog.calls, ['onboard'])
        self.assertTrue(self.routes.fallback)
        self.assertEqual(self.routes.notice, inputs.BOOT_NOTICE)
        self.assertEqual(json.loads(self.path.read_text()), {'source': 'bluetooth'})

    def test_boot_fallback_whose_onboard_switch_fails_is_still_an_error(self):
        self.path.write_text(json.dumps({'source': 'bluetooth'}))
        self.routes.ready = lambda: (_ for _ in ()).throw(RuntimeError('disconnected'))
        def broken(source):
            raise RuntimeError('onboard AIC3x microphone control unavailable')
        self.analog.select = broken
        with self.assertRaisesRegex(RuntimeError, 'AIC3x'): self.routes.restore()
        self.assertFalse(self.routes.fallback)
        self.assertIsNone(self.routes.notice)

    def test_invalid_saved_source_is_still_reported(self):
        self.path.write_text(json.dumps({'source': 'bluetooth', 'x': 1}))
        with self.assertRaises(ValueError): self.routes.restore()
        self.assertFalse(self.routes.fallback)

    def test_resume_probes_the_headset_only_while_temporarily_on_onboard(self):
        probes, headset = [], [False]
        def ready():
            probes.append(True)
            if not headset[0]: raise RuntimeError('蓝牙耳机麦克风未连接，请先连接耳机后重试')
        self.routes.ready = ready
        self.routes.select('external_j2')
        self.assertIsNone(self.routes.resume_bluetooth())
        self.assertEqual(probes, [])                       # 正常用模拟输入：不多跑任何检查
        self.routes.fall_back(inputs.DROPPED_NOTICE)
        self.assertEqual((self.routes.source, self.routes.fallback), ('onboard', True))
        self.assertIsNone(self.routes.resume_bluetooth())  # 耳机还没回来
        self.assertEqual((self.routes.source, self.routes.notice), ('onboard', inputs.DROPPED_NOTICE))
        headset[0] = True
        self.assertIs(self.routes.resume_bluetooth(), self.routes)
        self.assertEqual((self.routes.source, self.routes.capture_device), ('bluetooth', inputs.BLUETOOTH_PCM))
        self.assertEqual((self.routes.fallback, self.routes.notice), (False, None))
        self.assertEqual(len(probes), 2)
        self.routes.ready = lambda: (_ for _ in ()).throw(AssertionError('unexpected error type'))
        self.routes.fall_back(inputs.DROPPED_NOTICE)
        self.assertIsNone(self.routes.resume_bluetooth())  # 任何异常都当没就绪

    def test_chosen_headset_that_is_gone_switches_to_onboard_at_listening_start(self):
        # 耳机放进充电仓后再开自测：不该对一个不存在的耳机录 3 次才放弃
        headset = [True]
        def ready():
            if not headset[0]: raise RuntimeError('蓝牙耳机麦克风未连接，请先连接耳机后重试')
        self.routes.ready = ready
        self.routes.select('bluetooth')
        self.assertIsNone(self.routes.resume_bluetooth())          # 耳机在：路线不变
        self.assertEqual(self.routes.source, 'bluetooth')
        headset[0] = False
        self.assertIs(self.routes.resume_bluetooth(), self.routes)  # 耳机不在：马上改用板载
        self.assertEqual((self.routes.source, self.routes.fallback), ('onboard', True))
        self.assertEqual(self.routes.notice, inputs.MISSING_NOTICE)
        self.assertFalse(self.path.exists())                         # 保存的选择不动（这里本来就没写过）
        headset[0] = True
        self.assertIs(self.routes.resume_bluetooth(), self.routes)  # 耳机回来：下次开监听换回
        self.assertEqual((self.routes.source, self.routes.fallback), ('bluetooth', False))

    def test_explicit_selection_ends_fallback_but_failed_headset_choice_keeps_it(self):
        self.routes.ready = lambda: (_ for _ in ()).throw(RuntimeError('disconnected'))
        self.routes.fall_back(inputs.DROPPED_NOTICE)
        with self.assertRaises(RuntimeError): self.routes.select('bluetooth')
        self.assertEqual((self.routes.source, self.routes.fallback), ('onboard', True))
        self.routes.select('onboard')
        self.assertEqual((self.routes.fallback, self.routes.notice), (False, None))

    def test_only_the_configured_headset_capture_endpoint_is_accepted(self):
        config = Path(self.temp.name) / 'headset.json'
        config.write_text(json.dumps({'address': 'AA:BB:CC:DD:EE:01', 'name': '示例耳机'}))
        endpoint = '/org/bluealsa/hci0/dev_AA_BB_CC_DD_EE_01/hfpag/source'
        with patch.object(inputs.subprocess, 'run', return_value=SimpleNamespace(stdout=endpoint)):
            self.assertEqual(inputs.bluetooth_ready(config)['name'], '示例耳机')
        for wrong in (endpoint.replace('/source', '/sink'), endpoint.replace('EE_01', 'EE_02')):
            with patch.object(inputs.subprocess, 'run', return_value=SimpleNamespace(stdout=wrong)):
                with self.assertRaisesRegex(RuntimeError, '未连接'): inputs.bluetooth_ready(config)
        with patch.object(inputs.subprocess, 'run', side_effect=subprocess.TimeoutExpired('bluealsa-cli', 3)):
            with self.assertRaisesRegex(RuntimeError, '服务不可用'): inputs.bluetooth_ready(config)

    def test_invalid_config_does_not_run_a_command(self):
        config = Path(self.temp.name) / 'headset.json'
        config.write_text(json.dumps({'address': 'bad; address', 'name': 'test'}))
        with patch.object(inputs.subprocess, 'run') as run:
            with self.assertRaises(RuntimeError): inputs.bluetooth_ready(config)
            run.assert_not_called()

    def test_bluetooth_sensitivity_keeps_short_quiet_words_without_weakening_analog_threshold(self):
        def pcm(seconds, amplitude):
            return array.array('h', [v for i in range(round(48000*seconds))
                                    for v in [round(amplitude*math.sin(2*math.pi*i/192))]*2]).tobytes()
        recording = pcm(.8, 25) + pcm(.3, 800) + pcm(.8, 25)
        self.routes.select('bluetooth')
        self.assertEqual(len(PcmSegmenter(threshold=self.routes.speech_threshold(-42)).feed(recording)), 1)
        self.routes.select('onboard')
        self.assertEqual(self.routes.speech_threshold(-42), -42)
        self.assertEqual(PcmSegmenter(threshold=-42).feed(recording), [])
        self.routes.select('bluetooth')
        self.assertEqual(self.routes.speech_threshold(-60), -60)


if __name__ == '__main__': unittest.main()
