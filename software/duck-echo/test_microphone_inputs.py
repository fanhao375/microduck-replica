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

    def test_missing_saved_headset_falls_back_explicitly_and_keeps_preference(self):
        self.path.write_text(json.dumps({'source': 'bluetooth'}))
        self.routes.ready = lambda: (_ for _ in ()).throw(RuntimeError('disconnected'))
        with self.assertRaisesRegex(RuntimeError, '板载'): self.routes.restore()
        self.assertEqual(self.routes.source, 'onboard')
        self.assertEqual(self.routes.capture_device, self.routes.device)
        self.assertEqual(json.loads(self.path.read_text()), {'source': 'bluetooth'})

    def test_only_the_configured_headset_capture_endpoint_is_accepted(self):
        config = Path(self.temp.name) / 'headset.json'
        config.write_text(json.dumps({'address': '88:81:B9:27:AF:50', 'name': 'FreeBuds 4i'}))
        endpoint = '/org/bluealsa/hci0/dev_88_81_B9_27_AF_50/hfpag/source'
        with patch.object(inputs.subprocess, 'run', return_value=SimpleNamespace(stdout=endpoint)):
            self.assertEqual(inputs.bluetooth_ready(config)['name'], 'FreeBuds 4i')
        for wrong in (endpoint.replace('/source', '/sink'), endpoint.replace('AF_50', 'AF_51')):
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
