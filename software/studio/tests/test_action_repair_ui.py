"""Desktop action recovery through Studio HTTP with a fake model library and robot."""
import asyncio
import json
import os
import unittest
from contextlib import asynccontextmanager

from studio import more_motions
from studio.models import BUNDLED_DIR, ModelError
from tests import test_model_actions as actions, test_models_http as http, test_more_motions, test_vpad_e2e as browser

try:
    from playwright.async_api import Page, async_playwright, expect
except ImportError:
    async_playwright = None


@unittest.skipUnless(async_playwright and browser.EDGE and os.getenv('STUDIO_E2E') != '0',
                     'requires Playwright and Edge')
class ActionRepairUi(unittest.IsolatedAsyncioTestCase):
    call = http.ModelsHttp.call
    make_pad = http.ModelsHttp.make_pad

    async def asyncSetUp(self):
        await asyncio.wait_for(http.ModelsHttp.asyncSetUp(self), timeout=10)
        self.server.config.timeout_graceful_shutdown = 2

    async def asyncTearDown(self):
        await asyncio.wait_for(http.ModelsHttp.asyncTearDown(self), timeout=6)

    @asynccontextmanager
    async def browser_page(self):
        async with async_playwright() as pw:
            edge = await pw.chromium.launch(executable_path=browser.EDGE, timeout=10000)
            try:
                page = await edge.new_page(locale='zh-CN')
                page.set_default_timeout(4000)
                self.writes = []
                page.on('request', lambda r: self.writes.append(r.post_data_json)
                        if r.method == 'POST' and r.url.endswith('/api/models/op') else None)
                key, value = self.headers['Cookie'].split('=', 1)
                await page.context.add_cookies([{'name': key, 'value': value, 'url': self.origin}])
                if hasattr(page, 'clock'):
                    await page.clock.install()
                await page.goto(self.origin + '/#/actions', wait_until='domcontentloaded')
                yield page
            finally:
                self.server.should_exit = True
                try:
                    await asyncio.wait_for(asyncio.shield(self.task), timeout=5)
                finally:
                    await edge.close()

    async def damaged_bundle(self, *, uninstalled=False, missing=False):
        # Real bundle and model manager, temporary library, simulated ONNX preflight and robot.
        fixture = actions.ActionServiceTest()
        self.addCleanup(fixture.doCleanups)
        await fixture.asyncSetUp()
        fixture.service = fixture.bundled_service(BUNDLED_DIR)
        fixture.service.auto_helper = lambda: True
        view = await fixture.service.view()
        action = next(row for row in view['actions'] if row['suggest']['name'] == 'idle_chest')
        if uninstalled:
            await fixture.service.auto_install_once()
            self.assertIn('idle_chest', fixture.installed_skills())
            await fixture.service.handle({'op': 'action_uninstall', 'id': action['id']})
            fixture.runtime.calls.clear()
        record = fixture.auto_record()['idle_chest']
        self.assertEqual(record['id'], action['id'])
        self.assertEqual(record['state'], 'done' if uninstalled else 'pending')
        fixture.chest = fixture.service._local(action['path'])
        fixture.original = fixture.chest.read_bytes()
        if missing:
            fixture.chest.unlink()
        else:
            fixture.chest.write_bytes(b'broken')
        self.models.view = fixture.service.view
        self.models.handle = fixture.service.handle
        return fixture

    async def missing_motion_pack(self, *, legacy=False):
        fixture = test_more_motions.Library()
        self.addCleanup(fixture.doCleanups)
        await fixture.asyncSetUp()
        fixture.shipped_service()
        for motion in more_motions.MOTIONS:
            row = await fixture.pack_item(motion.key)
            fixture.service._local(row['path']).unlink()
        if legacy:
            marker = fixture.service.actions_dir / more_motions.MARK
            marker.write_text(json.dumps({'seeded': [m.key for m in more_motions.MOTIONS]}), encoding='utf-8')
            fixture.shipped_service()
        self.models.view = fixture.service.view
        self.models.handle = fixture.service.handle
        return fixture

    @unittest.skipUnless(async_playwright and hasattr(Page, 'clock'), 'requires Playwright 1.45 or newer')
    async def test_hop_install_requires_compatible_driver_and_open_handstand_panel_refreshes(self):
        fixture = await self.missing_motion_pack()
        fixture.rpc.build = 'unknown-driver'
        async with self.browser_page() as page:
            await page.locator('.ac-item', has_text='跳跃').click()
            install = page.locator('div.ac-install').get_by_role('button', name='装上', exact=True)
            await expect(install).to_be_disabled()
            problem = page.locator('.ac-tags').get_by_text('这个主程序上用不了', exact=True)
            await expect(problem).to_be_visible()
            fixture.rpc.build = more_motions.CONTROL69
            await page.clock.fast_forward(5100)
            await expect(problem).to_have_count(0)
            await expect(install).to_be_enabled(timeout=1500)
            await install.click()
            await expect(page.locator('.ac-stage .ac-play')).to_be_enabled()
            self.assertEqual([p['name'] for p in fixture.sent_skills()], ['hop_stable'])

            await page.locator('.ac-item', has_text='倒立').click()
            await expect(install).to_be_enabled()
            await fixture.service.auto_install_once()
            await page.clock.fast_forward(5100)
            await expect(page.locator('.ac-stage h2')).to_contain_text('倒立')
            await expect(page.locator('.ac-stage .ac-play')).to_be_enabled()
            await expect(install).to_have_count(0)
            self.assertEqual(self.writes, [{'op': 'action_install', 'id': (await fixture.pack_item('hop_stable'))['id']}])
            fixture.assert_four_registered_once()

    async def test_missing_legacy_hop_needs_explicit_restore_before_install(self):
        fixture = await self.missing_motion_pack(legacy=True)
        async with self.browser_page() as page:
            await page.locator('.ac-item', has_text='跳跃').click()
            install = page.locator('div.ac-install').get_by_role('button', name='装上', exact=True)
            await expect(install).to_be_enabled(timeout=1500)
            await install.click()
            await page.get_by_role('button', name='恢复随包模型').click()
            await expect(page.locator('.ac-confirm')).to_contain_text('原文件已缺失')
            await page.locator('.ac-confirm .btn-danger').click()
            await expect(page.locator('.ac-note.ok')).to_contain_text('手动')
            self.assertFalse(fixture.sent_skills())
            await install.click()
            await expect(page.locator('.ac-stage .ac-play')).to_be_enabled()
            self.assertEqual([p['name'] for p in fixture.sent_skills()], ['hop_stable'])
            self.assertEqual([w['op'] for w in self.writes], ['action_install', 'action_repair', 'action_install'])
            self.assertFalse([m for m, _ in fixture.runtime.calls if m in ('robot.do', 'pad.bind')])

    async def assert_chest_ready(self, page, fixture, *, missing=False):
        await expect(page.locator('.ac-stage h2')).to_contain_text('idle_chest')
        await expect(page.locator('.ac-stage .ac-play')).to_be_enabled()
        await expect(page.get_by_role('button', name='恢复随包模型')).to_have_count(0)
        await expect(page.locator('.ac-install')).to_have_count(0)
        self.assertEqual(fixture.auto_record()['idle_chest']['state'], 'done')
        self.assertEqual(fixture.chest.read_bytes(), fixture.original)
        self.assertEqual([p.read_bytes() for p in fixture.chest.parent.glob('.before-repair-*')],
                         [] if missing else [b'broken'])
        self.assertEqual([p['name'] for p in fixture.sent('robot.setSkill')].count('idle_chest'), 1)
        self.assertFalse(fixture.sent('robot.do'))
        self.assertFalse(fixture.sent('pad.bind'))
        self.assertFalse(any(m in ('robot.do', 'pad.bind') for _, m in self.fake.calls))

    async def test_pending_damage_recovers_in_background_before_opening_actions(self):
        fixture = await self.damaged_bundle()
        await fixture.service.auto_install_once()
        self.assertEqual(fixture.installed_skills(), ['crouch', 'idle_chest'])
        async with self.browser_page() as page:
            await page.locator('.ac-item', has_text='idle_chest').click()
            await self.assert_chest_ready(page, fixture)
            self.assertEqual(self.writes, [])

    async def test_pending_damage_recovers_in_one_install_request(self):
        await self.check_one_install(missing=False)

    async def test_pending_missing_file_recovers_in_one_install_request(self):
        await self.check_one_install(missing=True)

    async def check_one_install(self, *, missing):
        fixture = await self.damaged_bundle(missing=missing)
        async with self.browser_page() as page:
            await page.locator('.ac-item', has_text='idle_chest').click()
            install = page.locator('.ac-install button[type=submit]')
            await expect(install).to_be_enabled(timeout=1500)
            async with page.expect_response(self.origin + '/api/models/op') as result:
                await install.click()
            self.assertEqual((await result.value).status, 200)
            await self.assert_chest_ready(page, fixture, missing=missing)
            self.assertEqual([(w['op'], w['id']) for w in self.writes],
                             [('action_install', fixture.auto_record()['idle_chest']['id'])])

    async def test_restore_then_manually_install_an_uninstalled_bundled_action(self):
        await self.check_manual_restore(missing=False)

    async def test_uninstalled_missing_file_needs_confirmation_and_has_no_backup(self):
        await self.check_manual_restore(missing=True)

    async def check_manual_restore(self, *, missing):
        fixture = await self.damaged_bundle(uninstalled=True, missing=missing)
        await fixture.service.auto_install_once()
        self.assertEqual(fixture.installed_skills(), ['crouch'])
        if missing:
            self.assertFalse(fixture.chest.exists())
        else:
            self.assertEqual(fixture.chest.read_bytes(), b'broken')
        self.assertFalse(list(fixture.chest.parent.glob('.before-repair-*')))
        async with self.browser_page() as page:
            await page.locator('.ac-item', has_text='idle_chest').click()
            install = page.locator('.ac-install button[type=submit]')
            await expect(install).to_be_enabled(timeout=1500)
            await install.click()
            await page.get_by_role('button', name='恢复随包模型').click()
            dialog = page.locator('.ac-confirm')
            await expect(dialog).to_contain_text('抖一抖')
            if missing:
                await expect(dialog).to_contain_text('原文件已缺失')
                await expect(dialog).not_to_contain_text('备份')
            else:
                await expect(dialog).to_contain_text('备份')
            await dialog.locator('.btn-danger').click()
            await expect(page.locator('.ac-note.ok')).to_contain_text('手动')
            self.assertEqual(fixture.chest.read_bytes(), fixture.original)
            self.assertFalse(fixture.sent('robot.setSkill'))
            await install.click()
            await expect(page.locator('.ac-note.ok')).to_contain_text('装上了')
            self.assertEqual(fixture.installed_skills(), ['crouch', 'idle_chest'])
            await self.assert_chest_ready(page, fixture, missing=missing)
            self.assertEqual([w['op'] for w in self.writes], ['action_install', 'action_repair', 'action_install'])

    @unittest.skipUnless(async_playwright and hasattr(Page, 'clock'), 'requires Playwright 1.45 or newer')
    async def test_only_confirmed_recovery_for_the_selected_uninstalled_action(self):
        view = await self.models.view()
        action = dict(id='a' * 32, name='抖一抖', installed=True, state='none', skill=None,
                      suggest={'name': 'idle_chest', 'duration': 3.1})
        view['actions'] = [action, dict(action, id='b' * 32, name='同名模型'),
                           dict(action, id='c' * 32, name='自定义动作', installed=False),
                           dict(action, id='d' * 32, name='无效标记', installed=False, can_restore='true')]
        code = 'invalid'
        release = asyncio.Event()

        async def library():
            return view

        async def handle(args, by=None):
            self.models.operations.append(args)
            if args['op'] == 'action_install':
                raise ModelError('SHA256 校验不通过', status=409, code=code)
            await asyncio.wait_for(release.wait(), timeout=5)
            return view

        self.models.view, self.models.handle = library, handle
        async with self.browser_page() as page:
            first = page.locator('.ac-item', has_text='抖一抖')
            install = page.get_by_role('button', name='装上', exact=True)
            repair = page.get_by_role('button', name='恢复随包模型')
            dialog = page.locator('.ac-confirm')
            for name in ('自定义动作', '无效标记'):
                await page.locator('.ac-item', has_text=name).click()
                await expect(install).to_be_disabled()
                await page.locator('form.ac-install').evaluate('(form) => form.requestSubmit()')
                await expect(repair).to_have_count(0)
            self.assertEqual(self.writes, [])
            await first.click()
            await install.click()
            await expect(page.locator('.ac-note.bad')).to_contain_text('SHA256')
            await expect(repair).to_have_count(0)

            code = 'action_repairable'
            await install.click()
            await repair.click()
            await expect(dialog).to_contain_text('抖一抖')
            await expect(dialog).to_contain_text('备份')
            await expect(dialog).to_contain_text('不会安装或播放')
            await dialog.get_by_text('取消').click()
            await expect(dialog).to_have_count(0)
            # The periodic refresh can revoke write permission while confirmation is open.
            await repair.click()
            view['capabilities'].update(select=False, reason='请先卸力')
            await page.clock.fast_forward(5100)
            await expect(repair).to_be_disabled()
            await expect(dialog).to_have_count(0)
            view['capabilities'].update(select=True, reason=None)
            await page.clock.fast_forward(5100)
            await expect(repair).to_be_enabled()
            await expect(dialog).to_have_count(0)
            await repair.click()
            await page.locator('.ac-item', has_text='同名模型').click()
            await expect(repair).to_have_count(0)
            await expect(dialog).to_have_count(0)
            self.assertEqual([op['op'] for op in self.models.operations], ['action_install'] * 2)

            await first.click()
            await install.click()
            await repair.click()
            await dialog.locator('.btn-danger').click()
            await expect(install).to_be_disabled()
            release.set()
            await expect(page.locator('.ac-note.ok')).to_contain_text('请手动点「装上」')
            await expect(repair).to_have_count(0)
            await expect(install).to_be_enabled()
            self.assertEqual(len(self.models.operations), 4)
            self.assertEqual(self.models.operations[-1],
                             {'op': 'action_repair', 'id': action['id'], 'confirmed': True})
            # A failed parameter save on an installed action must never offer a file replacement.
            action.update(state='loaded', skill='idle_chest')
            await page.clock.fast_forward(5100)
            await page.get_by_role('button', name='改参数').click()
            await page.get_by_role('button', name='保存参数').click()
            await expect(page.locator('.ac-note.bad')).to_contain_text('SHA256')
            await expect(repair).to_have_count(0)
            self.assertFalse(any(m == 'robot.do' for _, m in self.fake.calls))
