import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from studio.microphone_settings import MicrophoneSettings


class TestMicrophoneSettings(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.path = self.dir / 'microphone-source.json'
        self.settings = MicrophoneSettings(self.dir)
        self.source = 'onboard'
        self.calls = []

    async def request(self, message):
        self.calls.append(message)
        if message['method'] == 'microphone':
            self.source = message['source']
        return {'microphone_source': self.source, 'listening': False}

    async def test_change_survives_new_manager_and_noop_does_not_set_twice(self):
        status = await self.settings.apply('both', self.request)
        self.assertEqual(status['microphone_source'], 'both')
        self.assertEqual(json.loads(self.path.read_text()), {'source': 'both'})
        await MicrophoneSettings(self.dir).apply('both', self.request)
        self.assertEqual(sum(m['method'] == 'microphone' for m in self.calls), 1)

    async def test_forced_bluetooth_selection_reopens_even_when_source_name_is_unchanged(self):
        await self.settings.apply('bluetooth', self.request)
        self.calls.clear()
        await self.settings.apply('bluetooth', self.request, force=True)
        self.assertEqual([c for c in self.calls if c['method'] == 'microphone'],
                         [{'method':'microphone','source':'bluetooth'}])

    async def test_reselecting_current_input_retries_only_when_status_reports_an_error(self):
        # 保存的是蓝牙、开机退回板载并留了报错：点「板载麦克风」要发一次切换把报错清掉
        self.path.write_text('{"source":"bluetooth"}')
        error = ['蓝牙耳机未连接，已退回板载麦克风']
        async def request(message):
            self.calls.append(message)
            if message['method'] == 'microphone':
                self.source, error[0] = message['source'], None
            return {'microphone_source': self.source, 'listening': False, 'error': error[0]}
        status = await self.settings.apply('onboard', request)
        self.assertEqual(self.calls, [{'method': 'status'}, {'method': 'microphone', 'source': 'onboard'}])
        self.assertIsNone(status['error'])
        self.assertEqual(json.loads(self.path.read_text()), {'source': 'onboard'})
        self.calls.clear()
        await self.settings.apply('onboard', request)
        self.assertEqual(self.calls, [{'method': 'status'}])

    async def test_choosing_onboard_during_headset_fallback_settles_it_and_saves(self):
        # 耳机掉线临时用板载：实际是板载、保存的是蓝牙，点「板载」也要发切换，语音服务才会定下来
        self.path.write_text('{"source":"bluetooth"}')
        fallback = [True]
        async def request(message):
            self.calls.append(message)
            if message['method'] == 'microphone':
                self.source, fallback[0] = message['source'], False
            return {'microphone_source': self.source, 'listening': True, 'error': None,
                    'microphone_fallback': fallback[0]}
        status = await self.settings.apply('onboard', request)
        self.assertEqual(self.calls, [{'method': 'status'}, {'method': 'microphone', 'source': 'onboard'}])
        self.assertFalse(status['microphone_fallback'])
        self.assertEqual(json.loads(self.path.read_text()), {'source': 'onboard'})
        self.calls.clear()
        await self.settings.apply('onboard', request)
        self.assertEqual(self.calls, [{'method': 'status'}])

    async def test_single_ports_survive_new_settings_instances(self):
        for source in ('external_j2', 'external_j9', 'bluetooth'):
            await self.settings.apply(source, self.request)
            again = MicrophoneSettings(self.dir)
            self.assertEqual(again._saved(), source)
            await again.apply(source, self.request)
            self.assertEqual(self.source, source)

    async def test_new_pref_is_saved_if_hardware_already_matches(self):
        self.source = 'external'
        await self.settings.apply('external', self.request)
        self.assertEqual(json.loads(self.path.read_text())['source'], 'external')
        self.assertEqual(self.calls, [{'method': 'status'}])

    async def test_failed_disk_rolls_back_active_route(self):
        await self.settings.apply('external', self.request)
        with patch('studio.microphone_settings.os.replace', side_effect=OSError('full')):
            with self.assertRaisesRegex(RuntimeError, '保存'):
                await self.settings.apply('both', self.request)
        self.assertEqual(self.source, 'external')
        self.assertEqual(json.loads(self.path.read_text())['source'], 'external')
        self.assertEqual(list(self.dir.iterdir()), [self.path])

    async def test_lost_set_ack_restores_previous_route(self):
        async def lose_ack(msg):
            state = await self.request(msg)
            if msg.get('source') == 'both':
                raise TimeoutError()
            return state

        with self.assertRaises((RuntimeError, TimeoutError)):
            await self.settings.apply('both', lose_ack)
        self.assertEqual(self.source, 'onboard')
        self.assertFalse(self.path.exists())

    async def test_concurrent_set_is_serial(self):
        async def slow(msg):
            await asyncio.sleep(.001)
            return await self.request(msg)
        await asyncio.gather(self.settings.apply('external', slow), self.settings.apply('both', slow))
        self.assertEqual([m['method'] for m in self.calls], ['status', 'microphone', 'status', 'microphone'])
        self.assertEqual(self.source, json.loads(self.path.read_text())['source'])

    async def test_explicit_onboard_selection_is_saved_on_a_fresh_card(self):
        await self.settings.apply('onboard', self.request)
        self.assertEqual(json.loads(self.path.read_text()), {'source': 'onboard'})
        self.assertEqual(self.calls, [{'method': 'status'}])

    async def test_can_repair_unknown_route_and_corrupt_saved_preference(self):
        self.path.write_text('{"source":"external","unsupported":1}')
        self.source = None
        await self.settings.apply('external', self.request)
        self.assertEqual(self.source, 'external')
        self.assertEqual(json.loads(self.path.read_text()), {'source': 'external'})

    async def test_failed_repair_of_unknown_route_recovers_last_saved(self):
        await self.settings.apply('external', self.request)
        self.source = None
        with patch('studio.microphone_settings.os.replace', side_effect=OSError('full')):
            with self.assertRaisesRegex(RuntimeError, '保存'):
                await self.settings.apply('both', self.request)
        self.assertEqual(self.source, 'external')
        self.assertEqual(json.loads(self.path.read_text()), {'source': 'external'})

    async def test_legacy_status_and_bad_input_do_not_write(self):
        async def legacy_status(message):
            self.calls.append(message)
            return {'listening': False}
        with self.assertRaises(RuntimeError):
            await self.settings.apply('both', legacy_status)
        with self.assertRaises(ValueError):
            await self.settings.apply('usb', self.request)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.calls, [{'method': 'status'}])
