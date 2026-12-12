"""All hardware writes exercise an in-memory model of amixer cget/cset."""
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import install


class MicrophoneRoutesTests(unittest.TestCase):
    mic = 'Right PGA Mixer Mic3R Switch'
    line = 'Right PGA Mixer Line1L Switch'
    line_j9 = 'Right PGA Mixer Line1R Switch'

    def test_a7z_pulse_uses_fixed_mic2r_without_mixer_writes(self):
        with patch.dict(install.os.environ, PULSE_SOURCE='alsa_input.platform-i2s0_audio_test.stereo-fallback'):
            route = install.MicrophoneRoutes.for_capture('pulse', 1)
            self.assertIsNone(install.MicrophoneRoutes.for_capture('pulse', 0))
        with patch.object(install, 'mixer_controls', side_effect=AssertionError('fixed input')):
            route.select('onboard')
            with self.assertRaises(ValueError):
                route.select('external_j2')
            self.assertEqual(route.source, 'onboard')
        with patch.dict(install.os.environ, PULSE_SOURCE='some-other-source'):
            self.assertIsNone(install.MicrophoneRoutes.for_capture('pulse', 1))

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / 'microphone.json'
        self.values = dict(install.CAPTURE_SETTINGS)
        self.calls = []
        self.reject = None

        def run(args, check=True):
            self.assertEqual(args[:3], ['amixer', '-c', 'aic3104'])
            if args[3] == 'controls':
                return SimpleNamespace(stdout='\n'.join("name='%s'" % n for n in self.values))
            name = args[4].removeprefix('name=')
            if args[3] == 'cset':
                self.calls.append((name, args[5]))
                self.values[name] = args[5]
                if self.reject and self.reject(name, args[5]):
                    raise subprocess.CalledProcessError(1, args)
            return SimpleNamespace(stdout='  : values=' + self.values[name])

        self.addCleanup(patch.stopall)
        patch.object(install, 'run', side_effect=run).start()

    def routes(self):
        self.assertTrue(hasattr(install, 'MicrophoneRoutes'), 'microphone route selection is missing')
        return install.MicrophoneRoutes('aic3104', self.path)

    def test_all_modes_route_into_the_right_adc_and_do_not_touch_gain_or_speaker(self):
        routes = self.routes()
        routes.restore()
        self.assertEqual(routes.source, 'onboard')
        for source, mic, line, gain in [('external', 'off', 'on', '40,40'), ('both', 'on', 'on', '40,40'),
                                        ('onboard', 'on', 'off', '60,60')]:
            routes.select(source)
            # 外接 = J2、J9 两个口都接进右声道（跟着一起开、一起关）
            self.assertEqual((self.values[self.mic], self.values[self.line], self.values[self.line_j9]), (mic, line, line))
            # 两个外接口各带约 20 mV 直流、叠在一起，放大降到 20 dB；只用板载回到 30 dB
            self.assertEqual(self.values[install.CAPTURE_GAIN], gain)
            self.assertEqual(routes.source, source)
            self.assertFalse(self.path.exists())
        self.assertTrue(all(name in (self.mic, self.line, self.line_j9, install.CAPTURE_GAIN) for name, _ in self.calls))
        # 左声道那两路一直没动
        self.assertEqual((self.values['Left PGA Mixer Line1L Switch'], self.values['Left PGA Mixer Line1R Switch']), ('off', 'off'))

    def test_single_ports_close_the_unused_input_in_both_directions(self):
        routes = self.routes()
        for source, j2, j9 in [('external', 'on', 'on'), ('external_j2', 'on', 'off'),
                               ('external_j9', 'off', 'on'), ('external_j2', 'on', 'off')]:
            routes.select(source)
            self.assertEqual((self.values[self.mic], self.values[self.line], self.values[self.line_j9]),
                             ('off', j2, j9))
            self.assertEqual(routes.source, source)
            self.assertEqual(self.values[install.CAPTURE_GAIN], '40,40' if source == 'external' else '50,50')

    def test_explicit_j9_without_codec_support_does_not_write(self):
        del self.values[self.line_j9]
        routes = self.routes()
        with self.assertRaisesRegex(RuntimeError, 'J9'):
            routes.select('external_j9')
        self.assertEqual(self.calls, [])
        self.assertEqual(routes.source, 'onboard')

    def test_failed_switch_between_single_ports_restores_mixer_and_gain(self):
        routes = self.routes()
        routes.select('external_j2')
        expected = self.values.copy()
        self.reject = lambda n, v: n == self.line_j9 and v == 'on'
        with self.assertRaises((RuntimeError, subprocess.SubprocessError)):
            routes.select('external_j9')
        self.assertEqual(self.values, expected)
        self.assertEqual(routes.source, 'external_j2')

    def test_each_saved_single_port_is_restored_after_boot_preparation(self):
        for source, j2, j9 in [('external_j2', 'on', 'off'), ('external_j9', 'off', 'on')]:
            with self.subTest(source=source):
                self.path.write_text(json.dumps({'source': source}))
                install.prepare_microphone('aic3104', self.path.with_name('boot-baseline.json'))
                routes = self.routes()
                routes.restore()
                self.assertEqual(routes.source, source)
                self.assertEqual((self.values[self.mic], self.values[self.line], self.values[self.line_j9]),
                                 ('off', j2, j9))

    def test_codec_without_the_j9_switch_keeps_the_j2_only_route_and_gain(self):
        del self.values[self.line_j9]
        routes = self.routes()
        for source, mic, line, gain in [('external', 'off', 'on', '50,50'), ('both', 'on', 'on', '50,50'),
                                        ('onboard', 'on', 'off', '60,60')]:
            routes.select(source)
            self.assertEqual((self.values[self.mic], self.values[self.line]), (mic, line))
            self.assertEqual(self.values[install.CAPTURE_GAIN], gain)
            self.assertEqual(routes.source, source)
        self.assertTrue(all(name in (self.mic, self.line, install.CAPTURE_GAIN) for name, _ in self.calls))

    def test_failure_on_the_j9_switch_restores_both_ports(self):
        routes = self.routes()
        routes.select('onboard')
        expected = self.values.copy()
        self.reject = lambda n, v: n == self.line_j9 and v == 'on'
        with self.assertRaises((RuntimeError, subprocess.SubprocessError)):
            routes.select('external')
        self.assertEqual(self.values, expected)
        self.assertEqual(routes.source, 'onboard')

    def test_daemon_restore_reapplies_studio_preference_after_original_boot_prepare(self):
        routes = self.routes()
        self.path.write_text(json.dumps({'source': 'both'}))
        backup = self.path.with_name('baseline.json')
        baseline = {'card': 'aic3104', 'values': {'saved': 'untouched'}}
        backup.write_text(json.dumps(baseline))
        install.prepare_microphone('aic3104', backup)
        self.assertEqual(json.loads(backup.read_text()), baseline)
        self.assertEqual(self.values[self.line], 'off')
        routes.restore()
        self.assertEqual(routes.source, 'both')
        self.assertEqual(self.values[self.line], 'on')
        self.assertEqual(self.values[self.mic], 'on')

    def test_partial_hardware_failure_restores_previous_route(self):
        routes = self.routes()
        routes.select('external')
        expected = self.values.copy()
        self.reject = lambda n, v: n == self.line and v == 'off'
        with self.assertRaises((RuntimeError, subprocess.SubprocessError)):
            routes.select('onboard')
        self.assertEqual(self.values, expected)
        self.assertEqual(routes.source, 'external')

    def test_corrupt_setting_is_reported_and_explicit_selection_recovers(self):
        self.path.write_text('{"source":["external"]}')
        routes = self.routes()
        with self.assertRaises(ValueError):
            routes.restore()
        self.assertIsNone(routes.source)
        self.assertEqual(self.calls, [])
        routes.select('onboard')
        self.assertEqual(routes.source, 'onboard')

    def test_failed_mixer_rollback_reports_unknown_route(self):
        routes = self.routes()
        routes.select('external')
        self.reject = lambda n, v: n == self.line
        with self.assertRaises(RuntimeError):
            routes.select('onboard')
        self.assertIsNone(routes.source)

    def test_routing_only_applies_to_addressable_right_channel_alsa_devices(self):
        self.assertTrue(hasattr(install.MicrophoneRoutes, 'for_capture'), 'ALSA card detection is missing')
        factory = install.MicrophoneRoutes.for_capture
        self.assertEqual(factory('plughw:CARD=aic3104,DEV=0', 1).card, 'aic3104')
        self.assertEqual(factory('hw:0,0', 1).card, '0')
        self.assertIsNone(factory('default', 1))
        self.assertIsNone(factory('plughw:CARD=aic3104,DEV=0', 0))

    def test_onboard_alias_works_without_external_control_and_reports_unavailable_mode(self):
        self.values['Right PGA Mixer Mic2R Switch'] = self.values.pop(self.mic)
        del self.values[self.line]
        routes = self.routes()
        routes.restore()
        self.assertEqual(routes.source, 'onboard')
        with self.assertRaises(RuntimeError):
            routes.select('both')
        self.assertEqual(routes.source, 'onboard')
        self.assertEqual(self.calls, [])
        self.assertFalse(self.path.exists())
