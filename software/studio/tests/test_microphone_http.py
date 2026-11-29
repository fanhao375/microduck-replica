"""Exercise the Settings card through an authenticated Studio and a local audio fixture."""
import asyncio
import json
import os
import unittest
from unittest import mock

from tests import test_http as http
from tests import test_vpad_e2e as browser
from studio import audio_interaction as audio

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
        device = {'address':'88:81:B9:27:AF:50','name':'HUAWEI FreeBuds 4i',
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
        device = {'address':'88:81:B9:27:AF:50','name':'FreeBuds 4i'}
        operations=[]
        def backend(body):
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

    @unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0', 'requires Playwright and Edge')
    async def test_connected_bluetooth_capture_failure_has_working_retry_and_no_false_ready_claim(self):
        self.state.update(microphone_source='bluetooth',listening=False,capture_state='failed',error='录音已中断，请重试')
        device={'address':'88:81:B9:27:AF:50','name':'FreeBuds 4i','paired':True,'connected':True,'microphone_ready':True}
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
        device = {'address':'88:81:B9:27:AF:50','name':'HUAWEI FreeBuds 4i',
                  'paired':False,'connected':False,'microphone_ready':False}
        configured = [None]
        def bluetooth(body):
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
                    await expect(page.get_by_role('list',name='搜索到的语音蓝牙设备')).to_contain_text('HUAWEI FreeBuds 4i')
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
