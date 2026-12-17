"""Exercise the Settings card through an authenticated Studio and a local audio fixture."""
import asyncio
import json
import os
import threading
import unittest
from unittest import mock

from tests import test_http as http
from tests import test_vpad_e2e as browser
from studio import app as studio_app
from studio import audio_interaction as audio
from studio import voice_bluetooth, voice_components
from studio.updates import Updates

try:
    from playwright.async_api import async_playwright, expect
except ImportError:
    async_playwright = None


class MicrophoneHttp(unittest.IsolatedAsyncioTestCase):
    make_pad = http.HttpTest.make_pad
    call = http.HttpTest.call
    login = http.HttpTest.login
    asyncTearDown = http.HttpTest.asyncTearDown

    async def asyncSetUp(self):
        # 这些用例模拟的是 root 小助手的回包：状态读取直接走 request，不用本进程的蓝牙查询，也不缓存
        local = mock.patch('studio.voice_bluetooth._local_backend', side_effect=RuntimeError('no local bluetooth'))
        local.start(); self.addCleanup(local.stop)
        ttl = mock.patch.object(voice_bluetooth.StatusCache, 'ttl', 0.0)
        ttl.start(); self.addCleanup(ttl.stop)
        await http.HttpTest.asyncSetUp(self)
        self.state = {'microphone_source': 'both', 'microphone_level_dbfs': -32.4,
                      'listening': True, 'capture_state':'active', 'runtime_root': '/private', 'last': {'command': 'private'}}
        self.requests = []
        self.reject = None

        def dispatch(message, **kwargs):
            self.requests.append(message)
            if message.get('method') == 'microphone':
                if message['source'] == self.reject:
                    return {'ok': False, 'error': 'mixer busy'}
                self.state['microphone_source'] = message['source']
            if message.get('method') == 'self-test':
                self.state['self_test'] = message['action'] != 'stop'
                if message['action'] == 'start': self.state.update(listening=True,capture_state='active',error=None)
            if message.get('method') == 'set':
                self.state.update({k:v for k,v in message.items() if k in ('listening','music','echo')})
            return {'ok': True, 'status': dict(self.state)}

        self.wire = self.enterContext(mock.patch.object(audio, 'audio_request', side_effect=dispatch))
        self.token, _ = await self.login()
        self.cookie = f'{http.COOKIE}={self.token}'
        _, _, raw = await self.call('GET', '/api/session', headers={'Cookie': self.cookie})
        self.headers = {'Cookie': self.cookie, 'X-CSRF': json.loads(raw)['csrf'], 'Origin': self.origin}

    async def test_scoped_status_and_confirmed_changes_only(self):
        code, headers, raw = await self.call('GET', '/api/microphone', headers=self.headers)
        self.assertEqual(code, 200, raw)
        self.assertEqual(headers['cache-control'], 'no-store')
        self.assertEqual(json.loads(raw)['data'], {'microphone_source': 'both', 'listening': True,
                         'microphone_level_dbfs': -32.4, 'error': None, 'self_test': False, 'capture_state':'active'})
        for source in ('external', 'external_j2', 'external_j9', 'onboard', 'both', 'bluetooth'):
            code, _, raw = await self.call('POST', '/api/microphone', {'source': source}, self.headers)
            self.assertEqual(code, 200, raw)
            self.assertEqual(json.loads(raw)['data']['microphone_source'], source)
            self.assertEqual(json.loads((self.auth.dir / 'microphone-source.json').read_text()), {'source': source})
        changes = [call for call in self.wire.call_args_list if call.args[0] != {'method': 'status'}]
        self.assertEqual([call.args[0] for call in changes],
                         [{'method': 'microphone', 'source': s} for s in ('external', 'external_j2', 'external_j9', 'onboard', 'both', 'bluetooth')])
        self.assertTrue(all(call.kwargs['timeout'] >= 5 for call in changes))

    async def test_auth_origin_and_bounded_input(self):
        for method in ('GET', 'POST'):
            for headers, expected in (({}, 401), ({'Cookie': self.cookie}, 403),
                    ({**self.headers, 'Origin': 'https://other.example'}, 403)):
                code, _, _ = await self.call(method, '/api/microphone', headers=headers)
                self.assertEqual(code, expected, (method, headers))
        without_origin = {k: v for k, v in self.headers.items() if k != 'Origin'}
        code, _, _ = await self.call('POST', '/api/microphone', {'source': 'onboard'}, without_origin)
        self.assertEqual(code, 403)
        for body, expected in (({'source': 'other'}, 400), ({'source': []}, 400),
                ({'source': 'external', 'listening': True}, 400), (b'null', 400), (b'{'*2048, 413)):
            code, _, _ = await self.call('POST', '/api/microphone', body, self.headers)
            self.assertEqual(code, expected)
        self.assertEqual(self.requests, [])
        # Same-origin browser GETs normally omit Origin.
        code, _, _ = await self.call('GET', '/api/microphone', headers=without_origin)
        self.assertEqual(code, 200)

    async def test_no_guessed_source_or_stale_level(self):
        self.reject = 'external'
        code, _, raw = await self.call('POST', '/api/microphone', {'source': 'external'}, self.headers)
        self.assertEqual(code, 503)
        self.assertIn('mixer busy', json.loads(raw)['error'])
        self.state.update(listening=False, microphone_source=None, error='mixer unavailable')
        code, _, raw = await self.call('GET', '/api/microphone', headers=self.headers)
        self.assertEqual(code, 200)
        data = json.loads(raw)['data']
        self.assertIsNone(data['microphone_source'])
        self.assertIsNone(data['microphone_level_dbfs'])
        self.assertEqual(data['error'], 'mixer unavailable')
        del self.state['microphone_source']
        code, _, raw = await self.call('GET', '/api/microphone', headers=self.headers)
        self.assertEqual(code, 503)
        self.assertIn('更新', json.loads(raw)['error'])
        self.wire.side_effect = OSError()
        code, _, raw = await self.call('GET', '/api/microphone', headers=self.headers)
        self.assertEqual(code, 503)
        self.assertIn('duck-echo', json.loads(raw)['error'])

    async def test_voice_endpoints_require_authentication_and_confirm_connection_before_selection(self):
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机',
                  'paired':True,'connected':True,'microphone_ready':True}
        with mock.patch('studio.voice_bluetooth.request', return_value={'available':True,'powered':True,'configured':device}) as backend:
            for path in ('/api/voice-bluetooth','/api/microphone-test'):
                code, _, _ = await self.call('GET', path)
                self.assertEqual(code, 401)
                code, _, _ = await self.call('GET', path, headers={'Cookie':self.cookie})
                self.assertEqual(code, 403)
            backend.assert_not_called()
            for body in ({'action':'pair','address':'bad; command'}, {'action':[]}, {'action':'status'}, {'action':'scan','extra':True}):
                code, _, _ = await self.call('POST','/api/voice-bluetooth',body,self.headers)
                self.assertEqual(code, 400)
            backend.assert_not_called()
            code, headers, raw = await self.call('POST','/api/voice-bluetooth',
                {'action':'connect','address':device['address']},self.headers)
            self.assertEqual(code,200,raw); self.assertEqual(headers['cache-control'],'no-store')
            self.assertEqual(self.state['microphone_source'],'bluetooth')
            self.assertEqual(json.loads((self.auth.dir/'microphone-source.json').read_text()),{'source':'bluetooth'})
            for action, active in (('start',True),('keepalive',True),('stop',False)):
                code, headers, raw = await self.call('POST','/api/microphone-test',{'action':action},self.headers)
                self.assertEqual(code,200,raw); self.assertEqual(headers['cache-control'],'no-store')
                self.assertEqual(json.loads(raw)['data']['self_test'],active)

    async def test_disconnect_and_forget_stop_test_and_restore_onboard_before_removing_active_input(self):
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机'}
        operations=[]
        def backend(body, on_line=None):
            if body['action'] != 'status':
                operations.append(body['action'])
                self.assertEqual(self.state['microphone_source'],'onboard')
                self.assertFalse(self.state.get('self_test'))
            return {'configured':device if body['action'] != 'forget' else None,'available':True}
        with mock.patch('studio.voice_bluetooth.request',side_effect=backend):
            for action in ('disconnect','forget'):
                self.state.update(microphone_source='bluetooth',self_test=True)
                code,_,raw=await self.call('POST','/api/voice-bluetooth',
                    {'action':action,'address':device['address']},self.headers)
                self.assertEqual(code,200,raw)
                self.assertEqual(json.loads(raw)['data']['microphone_source'],'onboard')
                self.assertEqual(json.loads((self.auth.dir/'microphone-source.json').read_text()),{'source':'onboard'})
        self.assertEqual(operations,['disconnect','forget'])

    async def test_scan_results_stream_to_status_polls_while_searching(self):
        import threading
        first = {'address':'AA:BB:CC:DD:EE:01','name':'绿联','paired':False,'audio':True}
        second = {'address':'AA:BB:CC:DD:EE:02','name':'第二副','paired':False,'audio':True}
        reported, finish = threading.Event(), threading.Event()
        def bluetooth(body, on_line=None):
            if body['action'] == 'status':
                return {'available':True,'powered':True,'configured':None}
            on_line({'step':'found','detail':first})
            on_line({'step':'found','detail':first})                 # 同一副重复报：只算一次
            on_line({'step':'progress'})                              # 别的进度行：忽略
            reported.set(); finish.wait(5)
            on_line({'step':'found','detail':second})
            return {'available':True,'powered':True,'configured':None,'devices':[first, second]}
        with mock.patch('studio.voice_bluetooth.request', side_effect=bluetooth):
            scan = asyncio.create_task(self.call('POST','/api/voice-bluetooth',{'action':'scan'},self.headers))
            await asyncio.to_thread(reported.wait, 5)
            code, _, raw = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
            self.assertEqual(code, 200, raw)
            live = json.loads(raw)['data']['scan']
            self.assertTrue(live['running']); self.assertIsNotNone(live['elapsed_s'])
            self.assertEqual([d['address'] for d in live['devices']], [first['address']])   # 搜到一副就能看到
            finish.set()
            code, _, raw = await scan
            self.assertEqual(code, 200, raw)
            self.assertEqual(len(json.loads(raw)['data']['devices']), 2)
            code, _, raw = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
            done = json.loads(raw)['data']['scan']
            self.assertFalse(done['running']); self.assertIsNone(done['elapsed_s'])
            self.assertEqual([d['address'] for d in done['devices']], [first['address'], second['address']])

    async def test_stop_scan_ends_a_running_search_without_waiting_for_the_lock(self):
        import threading
        seen, stopped = threading.Event(), threading.Event()
        def scan(emit):
            emit({'address':'AA:BB:CC:DD:EE:01','name':'绿联','audio':True}); seen.set()
            stopped.wait(5)                                       # 小助手看到停止旗子才收尾
            return {'available':True,'powered':True,'configured':None,'devices':[{'address':'AA:BB:CC:DD:EE:01'}]}
        with mock.patch('studio.voice_bluetooth.scan', side_effect=scan), \
                mock.patch('studio.voice_bluetooth.stop_scan', side_effect=stopped.set) as stop:
            code, _, _ = await self.call('POST','/api/voice-bluetooth',{'action':'stop-scan'},self.headers)
            self.assertEqual(code, 200)
            stop.assert_not_called()                              # 没在搜：不放旗子，免得留到下一次搜索
            task = asyncio.create_task(self.call('POST','/api/voice-bluetooth',{'action':'scan'},self.headers))
            await asyncio.to_thread(seen.wait, 5)
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'stop-scan'},self.headers)
            self.assertEqual(code, 200, raw)                      # 搜索占着锁也能马上停
            self.assertTrue(json.loads(raw)['data']['scan']['running'])
            stop.assert_called_once()
            code, _, raw = await task
            self.assertEqual(code, 200, raw)
        code, _, _ = await self.call('POST','/api/voice-bluetooth',{'action':'stop-scan','address':'AA:BB:CC:DD:EE:01'},self.headers)
        self.assertEqual(code, 400)

    async def test_connect_during_scan_stops_it_and_connects_in_the_same_request(self):
        import threading
        headset = {'address':'AA:BB:CC:DD:EE:01','name':'绿联','audio':True,'paired':False}
        seen, stopped, order = threading.Event(), threading.Event(), []
        def scan(emit):
            emit(headset); seen.set()
            stopped.wait(5); order.append('scan-done')
            return {'available':True,'powered':True,'configured':None,'devices':[headset]}
        def request(body, on_line=None):
            order.append(body['action'])
            return {'available':True,'powered':True,'configured':{**headset,'paired':True,'microphone_ready':True}}
        with mock.patch('studio.voice_bluetooth.scan', side_effect=scan), \
                mock.patch('studio.voice_bluetooth.request', side_effect=request), \
                mock.patch('studio.voice_bluetooth.stop_scan', side_effect=lambda: (order.append('stop'), stopped.set())):
            searching = asyncio.create_task(self.call('POST','/api/voice-bluetooth',{'action':'scan'},self.headers))
            await asyncio.to_thread(seen.wait, 5)
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'pair','address':headset['address']},self.headers)
            self.assertEqual(code, 200, raw)
            self.assertEqual(json.loads(raw)['data']['configured']['address'], headset['address'])
            self.assertEqual(order, ['stop','scan-done','pair'])         # 先停搜索、等它收尾，再配对
            code, _, raw = await searching
            self.assertEqual(code, 200, raw)                              # 被停下的搜索照常返回已经搜到的
            self.assertEqual(json.loads(raw)['data']['devices'], [headset])
        self.assertEqual(self.state['microphone_source'], 'bluetooth')

    async def test_only_one_request_can_take_over_a_running_scan(self):
        import threading
        seen, release = threading.Event(), threading.Event()
        def scan(emit):
            seen.set(); release.wait(5)
            return {'available':True,'powered':True,'configured':None,'devices':[]}
        with mock.patch('studio.voice_bluetooth.scan', side_effect=scan), \
                mock.patch('studio.voice_bluetooth.request', return_value={'available':True,'configured':None}), \
                mock.patch('studio.voice_bluetooth.stop_scan'):          # 旗子放了，但搜索还没收尾
            searching = asyncio.create_task(self.call('POST','/api/voice-bluetooth',{'action':'scan'},self.headers))
            await asyncio.to_thread(seen.wait, 5)
            # 搜索中别的操作（断开 / 忘记 / 再搜）不能接手
            code, _, _ = await self.call('POST','/api/voice-bluetooth',{'action':'forget','address':'AA:BB:CC:DD:EE:01'},self.headers)
            self.assertEqual(code, 409)
            first = asyncio.create_task(self.call('POST','/api/voice-bluetooth',{'action':'connect','address':'AA:BB:CC:DD:EE:01'},self.headers))
            for _ in range(50):
                code, _, raw = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
                if json.loads(raw)['data']['scan']['handoff']: break
                await asyncio.sleep(.02)
            self.assertEqual(json.loads(raw)['data']['scan']['handoff'], 'AA:BB:CC:DD:EE:01')
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'pair','address':'AA:BB:CC:DD:EE:02'},self.headers)
            self.assertEqual(code, 409, raw)                              # 第二个接手的请求被拒
            release.set()
            code, _, raw = await first
            self.assertEqual(code, 200, raw)
            await searching
            code, _, raw = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
            self.assertIsNone(json.loads(raw)['data']['scan']['handoff'])

    async def test_handoff_gives_up_when_the_scan_does_not_stop(self):
        import threading
        seen, release = threading.Event(), threading.Event()
        def scan(emit):
            seen.set(); release.wait(5)
            return {'available':True,'powered':True,'configured':None,'devices':[]}
        with mock.patch('studio.voice_bluetooth.scan', side_effect=scan), \
                mock.patch('studio.voice_bluetooth.request') as backend, \
                mock.patch('studio.voice_bluetooth.stop_scan'), mock.patch.object(studio_app, 'VOICE_HANDOFF_WAIT', 0.2):
            searching = asyncio.create_task(self.call('POST','/api/voice-bluetooth',{'action':'scan'},self.headers))
            await asyncio.to_thread(seen.wait, 5)
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'connect','address':'AA:BB:CC:DD:EE:01'},self.headers)
            self.assertEqual(code, 409, raw)
            self.assertIn('搜索没有及时停下', json.loads(raw)['error'])
            backend.assert_not_called()
            release.set(); await searching
            # 放弃接手后锁照常可用
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'connect','address':'AA:BB:CC:DD:EE:01'},self.headers)
            self.assertNotEqual(code, 409, raw)

    async def test_status_says_when_the_helper_waits_for_the_headset_to_connect_itself(self):
        import threading
        address = 'AA:BB:CC:DD:EE:01'
        waiting, arrive = threading.Event(), threading.Event()
        def request(body, on_line=None):
            if body['action'] == 'status': return {'available':True,'powered':True,'configured':None}
            on_line({'step':'waiting','detail':{'address':address}}); waiting.set()
            arrive.wait(5)
            on_line({'step':'linked','detail':{'address':address}})
            return {'available':True,'powered':True,'configured':{'address':address,'name':'绿联','microphone_ready':True}}
        with mock.patch('studio.voice_bluetooth.request', side_effect=request):
            code, _, raw = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
            self.assertIsNone(json.loads(raw)['data']['waiting'])
            task = asyncio.create_task(self.call('POST','/api/voice-bluetooth',{'action':'connect','address':address},self.headers))
            await asyncio.to_thread(waiting.wait, 5)
            code, _, raw = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
            self.assertEqual(json.loads(raw)['data']['waiting'], address)
            arrive.set()
            code, _, raw = await task
            self.assertEqual(code, 200, raw)
            code, _, raw = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
            self.assertIsNone(json.loads(raw)['data']['waiting'])

    async def test_waiting_flag_is_cleared_when_the_headset_never_comes(self):
        address = 'AA:BB:CC:DD:EE:01'
        def request(body, on_line=None):
            if body['action'] == 'status': return {'available':True,'powered':True,'configured':None}
            on_line({'step':'waiting','detail':{'address':address}})
            raise RuntimeError('没等到耳机连过来')
        with mock.patch('studio.voice_bluetooth.request', side_effect=request):
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'connect','address':address},self.headers)
            self.assertEqual(code, 503)
            code, _, raw = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
            self.assertIsNone(json.loads(raw)['data']['waiting'])

    async def test_pairing_alone_does_not_switch_the_microphone_to_bluetooth(self):
        address = 'AA:BB:CC:DD:EE:01'
        self.state['microphone_source'] = 'onboard'
        def request(body, on_line=None):
            return {'available':True,'powered':True,'configured':None,'paired_only':True}
        with mock.patch('studio.voice_bluetooth.request', side_effect=request):
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'pair','address':address},self.headers)
        self.assertEqual(code, 200, raw)
        self.assertTrue(json.loads(raw)['data']['paired_only'])
        self.assertEqual(self.state['microphone_source'], 'onboard')   # 通话服务还没连上：先不切

    async def test_reboot_action_goes_to_the_helper(self):
        with mock.patch('studio.voice_bluetooth.request', return_value={'rebooting':True}) as backend:
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'reboot'},self.headers)
            self.assertEqual(code, 200, raw)
            self.assertTrue(json.loads(raw)['data']['rebooting'])
            self.assertEqual(backend.call_args.args[0], {'action':'reboot'})
            code, _, _ = await self.call('POST','/api/voice-bluetooth',{'action':'reboot','address':'AA:BB:CC:DD:EE:01'},self.headers)
            self.assertEqual(code, 400)

    async def test_scan_stops_the_self_test_first(self):
        self.state.update(self_test=True)
        def scan(emit):
            self.assertFalse(self.state.get('self_test'))          # 搜索和通话声道不同时占射频
            return {'available':True,'powered':True,'configured':None,'devices':[]}
        with mock.patch('studio.voice_bluetooth.scan', side_effect=scan) as backend:
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'scan'},self.headers)
        self.assertEqual(code, 200, raw); backend.assert_called_once()

    async def test_only_one_of_two_simultaneous_operations_runs(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        calls = []
        def bluetooth(body, on_line=None):
            if body['action'] == 'status': return {'available':True,'configured':None}
            calls.append(body['action']); entered.set(); release.wait(5)
            return {'available':True,'configured':None}
        with mock.patch('studio.voice_bluetooth.request', side_effect=bluetooth):
            body = {'action':'connect','address':'AA:BB:CC:DD:EE:01'}
            first = asyncio.create_task(self.call('POST','/api/voice-bluetooth',body,self.headers))
            second = asyncio.create_task(self.call('POST','/api/voice-bluetooth',body,self.headers))
            done, _ = await asyncio.wait({first, second}, timeout=5, return_when=asyncio.FIRST_COMPLETED)
            codes = [t.result()[0] for t in done]
            self.assertEqual(codes, [409])                        # 第二个立刻被拒，不排队等着执行一个过时的操作
            release.set()
            await asyncio.gather(first, second)
        self.assertEqual(calls, ['connect'])

    async def test_failed_forget_switches_the_input_back_to_the_headset(self):
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机'}
        def backend(body, on_line=None):
            if body['action'] == 'status': return {'configured':device,'available':True}
            raise RuntimeError('耳机配对尚未移除，请重试')
        self.state.update(microphone_source='bluetooth')
        with mock.patch('studio.voice_bluetooth.request', side_effect=backend), \
                mock.patch('studio.voice_bluetooth.status', return_value={'configured':device,'available':True}):
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'forget','address':device['address']},self.headers)
        self.assertEqual(code, 503, raw)
        self.assertEqual(self.state['microphone_source'], 'bluetooth')   # 没忘成：收音不能永久变成板载

    async def test_voice_bluetooth_operations_are_logged_but_status_polls_are_not(self):
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机','paired':True,'connected':True,'microphone_ready':True}
        def backend(body, on_line=None):
            if body['action'] == 'scan': raise RuntimeError('蓝牙命令没有响应（bluetoothctl），请稍后重试')
            return {'available':True,'configured':device}
        def voice_lines():
            return [e for e in self.log.recent(limit=500) if e['cat'] == '语音']
        with mock.patch('studio.voice_bluetooth.request', side_effect=backend):
            code, _, _ = await self.call('GET','/api/voice-bluetooth',headers=self.headers)
            self.assertEqual(code,200); self.assertEqual(voice_lines(),[])
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'connect','address':device['address']},self.headers)
            self.assertEqual(code,200,raw)
            code, _, raw = await self.call('POST','/api/voice-bluetooth',{'action':'scan'},self.headers)
            self.assertEqual(code,503,raw)
        ok, failed = voice_lines()
        self.assertEqual((ok['level'],ok['step']),('info','voice-bluetooth connect'))
        self.assertIn('连接成功',ok['msg']); self.assertIn(device['address'],ok['msg']); self.assertRegex(ok['msg'],r'用时 \d+\.\d 秒')
        self.assertEqual((failed['level'],failed['step']),('warn','voice-bluetooth scan'))
        self.assertIn('搜索没成功',failed['msg']); self.assertIn('没有响应',failed['msg'])
        self.assertRegex(failed['msg'],r'用时 \d+\.\d 秒'); self.assertIn('RuntimeError',failed['raw'])

    async def test_component_install_endpoint_requires_login_csrf_and_waits_for_updates(self):
        with mock.patch('studio.voice_components.request') as backend:
            for headers, expected in (({}, 401), ({'Cookie':self.cookie, 'Origin':self.origin}, 403),
                    ({**self.headers, 'Origin':'https://other.example'}, 403)):
                code, _, _ = await self.call('POST', '/api/voice-components', {'action':'install'}, headers)
                self.assertEqual(code, expected, headers)
            for body in ({'action':'status'}, {'action':'install', 'extra':1}, {'action':[]}, b'null', b'{'):
                code, _, _ = await self.call('POST', '/api/voice-components', body, self.headers)
                self.assertEqual(code, 400, body)
            code, _, _ = await self.call('GET', '/api/voice-components', headers=self.headers)
            self.assertIn(code, (404, 405))       # 只有 POST；GET 落到静态文件那层
            with mock.patch.object(Updates, 'installing', return_value=True):
                code, headers, raw = await self.call('POST', '/api/voice-components', {'action':'install'}, self.headers)
            self.assertEqual(code, 409); self.assertEqual(headers['cache-control'], 'no-store')
            self.assertIn('软件更新正在进行', json.loads(raw)['error'])
            backend.assert_not_called()

    async def test_bluetooth_status_carries_component_state_even_from_an_old_helper(self):
        component = {'state':'missing', 'installed':False, 'daemon':False, 'hfp':False}
        with mock.patch('studio.voice_bluetooth.request', return_value={'available':False, 'component':dict(component), 'configured':None}):
            code, _, raw = await self.call('GET', '/api/voice-bluetooth', headers=self.headers)
        self.assertEqual(code, 200, raw)
        self.assertEqual(json.loads(raw)['data']['component'], {**component, 'error':None, 'waiting':None, 'auto':False})
        with mock.patch('studio.voice_bluetooth.request', return_value={'available':True, 'configured':None}):
            code, _, raw = await self.call('GET', '/api/voice-bluetooth', headers=self.headers)
        self.assertEqual(code, 200, raw)
        self.assertEqual(json.loads(raw)['data']['component']['state'], 'ready')

    async def test_component_install_runs_in_background_and_reports_through_status(self):
        release, installed = threading.Event(), [False]
        def install(body):
            self.assertEqual(body, {'action':'install'})
            release.wait(10); installed[0] = True
            return {'state':'ready', 'installed':True, 'daemon':True, 'hfp':True, 'changed':True, 'installed_now':['bluez-alsa-utils']}
        def status(body, on_line=None):
            state = 'ready' if installed[0] else 'missing'
            return {'available':installed[0], 'configured':None,
                    'component':{'state':state, 'installed':installed[0], 'daemon':installed[0], 'hfp':installed[0]}}
        try:
            with mock.patch('studio.voice_components.request', side_effect=install) as backend, \
                    mock.patch('studio.voice_bluetooth.request', side_effect=status):
                code, _, raw = await self.call('POST', '/api/voice-components', {'action':'install'}, self.headers)
                self.assertEqual(code, 200, raw); self.assertEqual(json.loads(raw)['data']['state'], 'installing')
                code, _, raw = await self.call('POST', '/api/voice-components', {'action':'install'}, self.headers)
                self.assertEqual((code, json.loads(raw)['data']['state']), (200, 'installing'))
                code, _, raw = await self.call('GET', '/api/voice-bluetooth', headers=self.headers)
                self.assertEqual(json.loads(raw)['data']['component']['state'], 'installing')
                release.set()
                for _ in range(100):
                    code, _, raw = await self.call('GET', '/api/voice-bluetooth', headers=self.headers)
                    if json.loads(raw)['data']['component']['state'] == 'ready': break
                    await asyncio.sleep(.05)
                self.assertEqual(json.loads(raw)['data']['component'], {'state':'ready', 'installed':True, 'daemon':True,
                                 'hfp':True, 'error':None, 'waiting':None, 'auto':False})
                self.assertEqual(backend.call_count, 1)
        finally: release.set()
        lines = [e for e in self.log.recent(limit=500) if e['cat'] == '语音']
        self.assertEqual(len(lines), 1); self.assertRegex(lines[0]['msg'], r'^蓝牙录音组件已装好（电脑 127\.0\.0\.1 点的，用时')

    async def test_disconnect_while_onboard_stands_in_for_the_headset_restores_onboard(self):
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机'}
        (self.auth.dir/'microphone-source.json').write_text(json.dumps({'source':'bluetooth'}))
        self.state.update(microphone_source='onboard', self_test=False)
        real = studio_app.microphone_request
        def fallback(message):
            data = real(message)
            if message.get('method') == 'status': data['microphone_fallback'] = True
            return data
        with mock.patch('studio.voice_bluetooth.request', return_value={'available':True, 'configured':device}), \
                mock.patch.object(studio_app, 'microphone_request', side_effect=fallback):
            code, _, raw = await self.call('POST', '/api/voice-bluetooth', {'action':'disconnect','address':device['address']}, self.headers)
        self.assertEqual(code, 200, raw)
        self.assertIn({'method':'microphone', 'source':'onboard'}, self.requests)
        self.assertEqual(json.loads((self.auth.dir/'microphone-source.json').read_text()), {'source':'onboard'})

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0', 'requires Playwright and Edge')
    async def test_missing_component_is_installed_from_the_page(self):
        release, installed = threading.Event(), [False]
        def install(body):
            release.wait(10); installed[0] = True
            return {'state':'ready', 'installed':True, 'daemon':True, 'hfp':True, 'changed':True, 'installed_now':[]}
        def status(body, on_line=None):
            state = 'ready' if installed[0] else 'missing'
            data = {'available':installed[0], 'powered':True, 'configured':None,
                    'component':{'state':state, 'installed':installed[0], 'daemon':installed[0], 'hfp':installed[0]}}
            if body['action'] == 'scan': data['devices'] = [{'address':'AA:BB:CC:DD:EE:01', 'name':'示例耳机', 'paired':False}]
            return data
        try:
            with mock.patch('studio.voice_components.request', side_effect=install), \
                    mock.patch('studio.voice_bluetooth.request', side_effect=status):
                async with async_playwright() as pw:
                    edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
                    try:
                        page = await edge.new_page(viewport={'width':390,'height':844})
                        await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                        await page.goto(self.origin + '/#/microphone')
                        panel = page.get_by_role('region', name='语音蓝牙')
                        await expect(panel).to_contain_text('蓝牙录音组件还没装上。不用联网，点一下就装，大约半分钟；安装时别让鸭子走路。')
                        await expect(panel).not_to_contain_text('未就绪')
                        search = panel.get_by_role('button', name='搜索蓝牙耳机', exact=True)
                        await expect(search).to_be_disabled()
                        await panel.get_by_role('button', name='安装蓝牙录音组件', exact=True).click()
                        await expect(panel.get_by_text('正在安装蓝牙录音组件，大约半分钟…', exact=True)).to_be_visible()
                        await expect(panel.get_by_role('button', name='安装蓝牙录音组件', exact=True)).to_have_count(0)
                        await expect(search).to_be_disabled()
                        release.set()
                        await expect(page.get_by_text('蓝牙录音组件已装好，可以搜索耳机了。', exact=True)).to_be_visible(timeout=8000)
                        await expect(panel.get_by_text('正在安装蓝牙录音组件，大约半分钟…', exact=True)).to_have_count(0)
                        await expect(search).to_be_enabled()
                        await search.click()
                        await expect(page.get_by_role('list', name='搜索到的语音蓝牙设备')).to_contain_text('示例耳机')
                    finally: await edge.close()
        finally: release.set()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0', 'requires Playwright and Edge')
    async def test_failed_or_waiting_install_is_explained_with_a_retry_button(self):
        component = {'state':'stopped', 'installed':True, 'daemon':False, 'hfp':False}
        with mock.patch('studio.voice_bluetooth.request', return_value={'available':False, 'configured':None, 'component':component}), \
                mock.patch('studio.voice_components.request', side_effect=voice_components.Busy('鸭子正在走路，停下后再安装')):
            async with async_playwright() as pw:
                edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
                try:
                    page = await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin + '/#/microphone')
                    panel = page.get_by_role('region', name='语音蓝牙')
                    await panel.get_by_role('button', name='安装蓝牙录音组件', exact=True).click()
                    await expect(panel).to_contain_text('鸭子正在走路，停下后再安装。', timeout=8000)
                    await expect(panel).not_to_contain_text('条件满足后会自动安装')
                    with mock.patch('studio.voice_components.request', side_effect=voice_components.Failed('安装包校验没通过')):
                        await panel.get_by_role('button', name='安装蓝牙录音组件', exact=True).click()
                        await expect(panel.get_by_role('alert')).to_have_text('上次安装没成功：安装包校验没通过', timeout=8000)
                    await expect(panel.get_by_role('button', name='重新安装', exact=True)).to_be_enabled()
                finally: await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0', 'requires Playwright and Edge')
    async def test_microphone_notice_from_voice_service_is_shown(self):
        text = '蓝牙耳机已断开，已改用板载麦克风继续收音；耳机连回后，下次开启监听会自动换回'
        real = studio_app.microphone_request
        def with_notice(message):
            data = real(message); data['notice'] = text
            return data
        with mock.patch('studio.voice_bluetooth.request', return_value={'available':True, 'configured':None}), \
                mock.patch.object(studio_app, 'microphone_request', side_effect=with_notice):
            async with async_playwright() as pw:
                edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
                try:
                    page = await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin + '/#/microphone')
                    test = page.get_by_role('region', name='复读自测')
                    await expect(test.get_by_role('status').filter(has_text=text)).to_be_visible()
                    self.state['error'] = '录音已中断，请重试'
                    await expect(test.get_by_role('alert')).to_have_text('录音已中断，请重试', timeout=5000)
                    await expect(page.get_by_text(text)).to_have_count(0)
                finally: await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0', 'requires Playwright and Edge')
    async def test_bluetooth_status_failure_does_not_block_onboard_self_test(self):
        self.state.update(microphone_source='onboard',listening=False,self_test=False)
        with mock.patch('studio.voice_bluetooth.request',side_effect=RuntimeError('蓝牙小助手没有响应')) as backend:
            async with async_playwright() as pw:
                edge=await pw.chromium.launch(executable_path=browser.EDGE,headless=True)
                try:
                    page=await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin+'/#/microphone')
                    panel=page.get_by_role('region',name='语音蓝牙')
                    await expect(panel.get_by_role('alert')).to_contain_text('蓝牙小助手没有响应')
                    await expect(page.get_by_text('当前收音：板载麦克风')).to_be_visible()
                    start=page.get_by_role('button',name='开始复读自测',exact=True)
                    await expect(start).to_be_enabled()
                    calls=backend.call_count
                    await start.click()
                    await expect(page.get_by_text('正在收音与回放',exact=True)).to_be_visible()
                    self.assertTrue(self.state['self_test'])
                    await asyncio.sleep(3)
                    self.assertLessEqual(backend.call_count-calls,2)
                    stop=page.get_by_role('button',name='停止自测',exact=True)
                    await expect(stop).to_be_enabled();await stop.click()
                    await expect(page.get_by_text('自测未开启',exact=True)).to_be_visible()
                    self.assertFalse(self.state['self_test'])
                    self.assertEqual(self.state['microphone_source'],'onboard')
                finally:await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0', 'requires Playwright and Edge')
    async def test_connected_bluetooth_capture_failure_has_working_retry_and_no_false_ready_claim(self):
        self.state.update(microphone_source='bluetooth',listening=False,capture_state='failed',error='录音已中断，请重试')
        device={'address':'AA:BB:CC:DD:EE:01','name':'示例耳机','paired':True,'connected':True,'microphone_ready':True}
        with mock.patch('studio.voice_bluetooth.request',return_value={'available':True,'configured':device}):
            async with async_playwright() as pw:
                edge=await pw.chromium.launch(executable_path=browser.EDGE,headless=True)
                try:
                    page=await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin+'/#/microphone')
                    await expect(page.get_by_text('耳机已连接，录音失败',exact=True)).to_be_visible()
                    self.assertNotIn('可收音',await page.locator('.microphone-page').inner_text())
                    retry=page.get_by_role('button',name='重试复读自测',exact=True)
                    await expect(retry).to_be_enabled();await retry.click()
                    await expect(page.get_by_text('正在收音与回放',exact=True)).to_be_visible()
                    self.assertTrue(self.state['self_test']);self.assertIsNone(self.state['error'])
                finally:await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0', 'requires Playwright and Edge')
    async def test_dedicated_microphone_page_search_pair_echo_and_leave(self):
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机',
                  'paired':False,'connected':False,'microphone_ready':False}
        configured = [None]
        def bluetooth(body, on_line=None):
            if body['action'] in ('pair','connect'):
                configured[0] = {**device,'paired':True,'connected':True,'microphone_ready':True}
            elif body['action'] == 'disconnect':
                configured[0] = {**device,'paired':True,'connected':False,'microphone_ready':False}
            elif body['action'] == 'forget': configured[0] = None
            data = {'available':True,'powered':True,'configured':configured[0]}
            if body['action'] == 'scan': data['devices'] = [device]
            return data
        with mock.patch('studio.voice_bluetooth.request', side_effect=bluetooth):
            async with async_playwright() as pw:
                edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
                try:
                    page = await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin + '/#/microphone')
                    await expect(page.get_by_role('heading',name='麦克风',exact=True)).to_be_visible()
                    await page.get_by_role('button',name='搜索蓝牙耳机',exact=True).click()
                    await expect(page.get_by_role('list',name='搜索到的语音蓝牙设备')).to_contain_text('示例耳机')
                    await page.get_by_role('button',name='配对并使用',exact=True).click()
                    source = page.get_by_role('button',name='蓝牙耳机',exact=True)
                    await expect(source).to_have_attribute('aria-pressed','true')
                    await page.get_by_role('button',name='开始复读自测',exact=True).click()
                    await expect(page.get_by_text('正在收音与回放',exact=True)).to_be_visible()
                    await page.get_by_role('button',name='停止自测',exact=True).click()
                    await expect(page.get_by_text('自测未开启',exact=True)).to_be_visible()
                    shots = os.environ.get('MICROPHONE_SHOTS')
                    if shots:
                        from pathlib import Path
                        Path(shots).mkdir(parents=True,exist_ok=True)
                        await page.evaluate('window.scrollTo(0, 0)')
                        await page.screenshot(path=str(Path(shots)/'microphone-mobile.png'),full_page=True)
                        await page.set_viewport_size({'width':1280,'height':900})
                        await page.screenshot(path=str(Path(shots)/'microphone-desktop.png'),full_page=True)
                    await page.get_by_role('button',name='开始复读自测',exact=True).click()
                    await expect(page.get_by_text('正在收音与回放',exact=True)).to_be_visible()
                    await page.locator('nav:visible a[href="#/camera"]').click()
                    for _ in range(40):
                        if not self.state.get('self_test'): break
                        await asyncio.sleep(.05)
                    self.assertFalse(self.state.get('self_test'))
                    await page.goto(self.origin+'/#/microphone')
                    await page.get_by_role('button',name='断开连接',exact=True).click()
                    await expect(page.get_by_role('button',name='板载麦克风',exact=True)).to_have_attribute('aria-pressed','true')
                    await expect(page.get_by_text('耳机已配对，通话麦克风未连接',exact=True)).to_be_visible()
                    await page.get_by_role('button',name='忘记耳机',exact=True).click()
                    await page.wait_for_timeout(750)
                    await page.get_by_role('button',name='确认忘记',exact=True).click()
                    await expect(page.get_by_text('尚未连接蓝牙麦克风',exact=True)).to_be_visible()
                    self.assertIsNone(configured[0])
                finally: await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0',
                         'requires Playwright and Edge')
    async def test_pick_a_headset_while_searching_connects_without_waiting_for_the_search(self):
        import threading
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机','paired':False,'connected':False,'audio':True}
        configured, stopped, order = [None], threading.Event(), []
        def scan(emit):
            emit(device)
            stopped.wait(15); order.append('scan-done')                 # 没人停就搜满（这里 15 秒）
            return {'available':True,'powered':True,'configured':configured[0],'devices':[device]}
        def bluetooth(body, on_line=None):
            if body['action'] in ('pair','connect'):
                order.append(body['action'])
                configured[0] = {**device,'paired':True,'connected':True,'microphone_ready':True}
            return {'available':True,'powered':True,'configured':configured[0]}
        with mock.patch('studio.voice_bluetooth.scan', side_effect=scan), \
                mock.patch('studio.voice_bluetooth.request', side_effect=bluetooth), \
                mock.patch('studio.voice_bluetooth.stop_scan', side_effect=lambda: (order.append('stop'), stopped.set())):
            async with async_playwright() as pw:
                edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
                try:
                    page = await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin + '/#/microphone')
                    await page.get_by_role('button',name='搜索蓝牙耳机',exact=True).click()
                    await expect(page.get_by_role('button',name='停止搜索',exact=True)).to_be_visible()
                    found = page.get_by_role('list',name='搜索到的语音蓝牙设备')
                    await expect(found).to_contain_text('示例耳机')
                    started = asyncio.get_running_loop().time()
                    await found.get_by_role('button',name='配对并使用',exact=True).click()
                    await expect(page.get_by_text('通话服务已连接，已选择蓝牙输入。开启监听或复读自测后开始收音。')).to_be_visible()
                    self.assertLess(asyncio.get_running_loop().time() - started, 8)   # 没等满搜索时间
                    self.assertEqual(order, ['stop','scan-done','pair'])
                    await expect(page.get_by_role('button',name='蓝牙耳机',exact=True)).to_have_attribute('aria-pressed','true')
                    await expect(page.get_by_role('button',name='搜索蓝牙耳机',exact=True)).to_be_enabled()
                    await expect(page.get_by_role('button',name='停止搜索',exact=True)).to_have_count(0)
                    await expect(page.get_by_text('已配对 · 已连接 · 通话服务就绪')).to_be_visible()
                    # 只看语音蓝牙卡片和页面底部的操作错误（别的卡片的提示——例如喇叭音量读不到——不归这里管）
                    voice_errors = page.locator('section[aria-labelledby="voice-bluetooth-title"] [role=alert], .microphone-page > p[role=alert]')
                    await expect(voice_errors).to_have_count(0)
                    shots = os.environ.get('MICROPHONE_SHOTS')
                    if shots:
                        from pathlib import Path
                        Path(shots).mkdir(parents=True,exist_ok=True)
                        await page.screenshot(path=str(Path(shots)/'microphone-handoff.png'),full_page=True)
                finally: await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0',
                         'requires Playwright and Edge')
    async def test_connect_asks_to_reseat_the_earbuds_while_waiting_for_them(self):
        import threading
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机','paired':True,'bonded':True,'connected':False,
                  'microphone_ready':False,'audio':True,'headset':True}
        configured, arrive, started = [None], threading.Event(), threading.Event()
        def bluetooth(body, on_line=None):
            if body['action'] == 'connect':
                started.set()
                import time as _t; _t.sleep(3)                       # 真机上小助手起来、查完状态约 7 秒
                on_line({'step':'waiting','detail':{'address':device['address']}})
                arrive.wait(15)
                on_line({'step':'linked','detail':{'address':device['address']}})
                configured[0] = {**device,'connected':True,'microphone_ready':True}
            return {'available':True,'powered':True,'configured':configured[0],
                    'paired':[device] if configured[0] is None else []}
        with mock.patch('studio.voice_bluetooth.request', side_effect=bluetooth):
            async with async_playwright() as pw:
                edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
                try:
                    page = await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin + '/#/microphone')
                    paired = page.get_by_role('list',name='已配对的语音蓝牙耳机')
                    await paired.get_by_role('button',name='连接并使用',exact=True).click()
                    hint = page.get_by_text('请把两只耳机放回充电仓、合盖 5 秒，再取出戴上，耳机会自己连上鸭子。')
                    await expect(hint).to_be_visible(timeout=1000)        # 一点就提示，不等服务端
                    await page.wait_for_timeout(1500)
                    await expect(hint).to_be_visible()                     # 服务端开始等之前也不收回
                    # 另开一个页面（或页面重开）：服务端在等耳机，那边也显示提示
                    second = await edge.new_context(viewport={'width':390,'height':844})
                    await second.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    other = await second.new_page()
                    await other.goto(self.origin + '/#/microphone')
                    await expect(other.get_by_text('请把两只耳机放回充电仓、合盖 5 秒，再取出戴上，耳机会自己连上鸭子。')).to_be_visible(timeout=15000)
                    await second.close()
                    await expect(page.get_by_text('等耳机连过来…',exact=True)).to_be_visible()
                    shots = os.environ.get('MICROPHONE_SHOTS')
                    if shots:
                        from pathlib import Path
                        Path(shots).mkdir(parents=True,exist_ok=True)
                        await page.screenshot(path=str(Path(shots)/'microphone-waiting.png'),full_page=True)
                    arrive.set()
                    await expect(page.get_by_text('通话服务已连接，已选择蓝牙输入。开启监听或复读自测后开始收音。')).to_be_visible()
                    await expect(hint).to_have_count(0)
                    await expect(page.get_by_text('已配对 · 已连接 · 通话服务就绪')).to_be_visible()
                finally:
                    arrive.set(); await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0',
                         'requires Playwright and Edge')
    async def test_pairing_then_waits_for_the_headset_in_a_fresh_connect(self):
        import threading
        device = {'address':'AA:BB:CC:DD:EE:01','name':'示例耳机','paired':False,'connected':False,'audio':True}
        configured, arrive, order = [None], threading.Event(), []
        def bluetooth(body, on_line=None):
            order.append(body['action'])
            if body['action'] == 'scan':
                return {'available':True,'powered':True,'configured':None,'devices':[device]}
            if body['action'] == 'pair':                       # 配好、断开板子那条连接，就返回
                return {'available':True,'powered':True,'configured':None,'paired_only':True,
                        'paired':[{**device,'paired':True,'bonded':True,'headset':True}]}
            if body['action'] == 'connect':
                on_line({'step':'waiting','detail':{'address':device['address']}})
                arrive.wait(15)
                on_line({'step':'linked','detail':{'address':device['address']}})
                configured[0] = {**device,'paired':True,'connected':True,'microphone_ready':True}
            return {'available':True,'powered':True,'configured':configured[0]}
        with mock.patch('studio.voice_bluetooth.request', side_effect=bluetooth):
            async with async_playwright() as pw:
                edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
                try:
                    page = await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin + '/#/microphone')
                    await page.get_by_role('button',name='搜索蓝牙耳机',exact=True).click()
                    found = page.get_by_role('list',name='搜索到的语音蓝牙设备')
                    await found.get_by_role('button',name='配对并使用',exact=True).click()
                    hint = page.get_by_text('请把两只耳机放回充电仓、合盖 5 秒，再取出戴上，耳机会自己连上鸭子。')
                    await expect(hint).to_be_visible()
                    self.assertEqual([a for a in order if a != 'status'], ['scan','pair','connect'])   # 配对一结束页面就接着发连接
                    self.assertEqual(self.state['microphone_source'], 'both')   # 还没连上：收音来源不动
                    arrive.set()
                    await expect(page.get_by_text('通话服务已连接，已选择蓝牙输入。开启监听或复读自测后开始收音。')).to_be_visible()
                    await expect(hint).to_have_count(0)
                    await expect(page.get_by_role('button',name='蓝牙耳机',exact=True)).to_have_attribute('aria-pressed','true')
                finally:
                    arrive.set(); await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0',
                         'requires Playwright and Edge')
    async def test_wedged_chip_offers_a_confirmed_reboot(self):
        order = []
        def bluetooth(body, on_line=None):
            order.append(body['action'])
            state = {'available':True,'powered':True,'configured':None,'paired':[],'chip_stuck':True}
            return {**state,'rebooting':True} if body['action'] == 'reboot' else state
        with mock.patch('studio.voice_bluetooth.request', side_effect=bluetooth), \
                mock.patch('studio.voice_bluetooth.status', return_value={'available':True,'powered':True,
                           'configured':None,'paired':[],'chip_stuck':True}):
            async with async_playwright() as pw:
                edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
                try:
                    page = await edge.new_page(viewport={'width':390,'height':844})
                    await page.context.add_cookies([{'name':http.COOKIE,'value':self.token,'url':self.origin}])
                    await page.goto(self.origin + '/#/microphone')
                    await expect(page.get_by_text('鸭子的蓝牙芯片停止响应了', exact=False)).to_be_visible()
                    await page.get_by_role('button',name='重启鸭子',exact=True).click()
                    self.assertNotIn('reboot', order)                        # 要再点一次确认才重启
                    await page.wait_for_timeout(750)
                    await page.get_by_role('button',name='确认重启',exact=True).click()
                    await expect(page.get_by_text('鸭子几秒后重启', exact=False)).to_be_visible()
                    self.assertEqual(order.count('reboot'), 1)
                finally: await edge.close()

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0',
                         'requires Playwright and Edge')
    async def test_settings_in_browser(self):
        async with async_playwright() as pw:
            edge = await pw.chromium.launch(executable_path=browser.EDGE, headless=True)
            try:
                page = await edge.new_page(viewport={'width': 390, 'height': 844})
                await page.context.add_cookies([{'name': http.COOKIE, 'value': self.token, 'url': self.origin}])
                await page.goto(self.origin + '/#/microphone')
                card = page.get_by_role('region', name='麦克风输入')
                external = card.get_by_role('button', name='外接 · J2＋J9', exact=True)
                both = card.get_by_role('button', name='板载＋外接（J2＋J9）', exact=True)
                onboard = card.get_by_role('button', name='板载麦克风')
                await expect(both).to_have_attribute('aria-pressed', 'true')
                await expect(card).to_contain_text('-32.4 dBFS')
                # An operator can keep a route already set on the codec as the boot preference.
                async with page.expect_response(lambda r: r.url.endswith('/api/microphone')
                                                and r.request.method == 'POST', timeout=2500):
                    await both.click()
                self.assertEqual(json.loads((self.auth.dir / 'microphone-source.json').read_text()), {'source': 'both'})
                await external.click()
                await expect(external).to_have_attribute('aria-pressed', 'true')
                for source, label in [('external_j2', '外接 · 仅 J2'), ('bluetooth', '蓝牙耳机'), ('external_j9', '外接 · 仅 J9')]:
                    button = card.get_by_role('button', name=label, exact=True)
                    await button.click()
                    await expect(button).to_have_attribute('aria-pressed', 'true')
                    self.assertEqual(json.loads((self.auth.dir / 'microphone-source.json').read_text()), {'source': source})
                await page.reload()
                await expect(card.get_by_role('button', name='外接 · 仅 J9', exact=True)).to_have_attribute('aria-pressed', 'true')
                self.reject = 'onboard'
                await onboard.click()
                await expect(card).to_contain_text('mixer busy')
                await expect(onboard).to_have_attribute('aria-pressed', 'false')
                self.state['listening'] = False
                await expect(card).to_contain_text('监听已关闭')
                await expect(card).not_to_contain_text('-32.4 dBFS')
                await card.get_by_text('比较收音距离').click()
                await expect(card).to_contain_text('叫一声')
                self.assertLessEqual(await card.evaluate('(el) => el.scrollWidth - el.clientWidth'), 1)
                self.assertTrue(all(r['method'] in ('status', 'microphone') for r in self.requests))
                movement = {'robot.init', 'robot.enable', 'robot.do', 'robot.head', 'robot.pose', 'robot.move'}
                self.assertFalse(any(method in movement for _, method in self.fake.calls))
                await page.evaluate("""Object.defineProperty(document, 'hidden', {value:true, configurable:true});
                    document.dispatchEvent(new Event('visibilitychange'));""")
                await asyncio.sleep(.2)
                reads = len(self.requests)
                await asyncio.sleep(2.6)
                self.assertEqual(len(self.requests), reads)
                self.state.pop('microphone_source')
                await page.evaluate("""delete document.hidden; document.dispatchEvent(new Event('visibilitychange'));""")
                await expect(card).to_contain_text('更新')
                await expect(external).to_be_disabled()
                await page.evaluate("location.hash = '#/logs'")
                await card.wait_for(state='detached')
                await asyncio.sleep(.2)
                reads = len(self.requests)
                await asyncio.sleep(2.6)
                self.assertEqual(len(self.requests), reads)
                await page.goto(self.origin + '/m.html#/voice')
                await expect(page.get_by_role('button', name='鸭子麦克风', exact=True)).to_be_visible()
                await page.evaluate("location.hash = '#/more'")
                await expect(page.get_by_role('button', name='鸭子麦克风 鸭子自己听，离线识别')).to_be_visible()
            finally:
                await edge.close()
