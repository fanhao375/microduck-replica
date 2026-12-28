"""「更多动作」：动作包解包规则，以及登记 / 卸下 / 绑键都以主程序回读为准、失败就撤回。"""
import asyncio
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.model_package import PackageError, action_suggestion, extract_action_package
from studio.models import ModelError
from tests import test_models

SKILL_TOML = '''# 社区里在用的格式
[[policy.skill]]
name = "crouch"
path = "/替换为实际目录/policy.onnx"
duration = 3.0
command = [1.0, 0.0, 0.0]
unwind = [0.0, 0.0, 0.0]
unwind_s = 1.5
chain = false
[policy.skill.params]
action_scale = 1.0
gain_ratio = 1.0
'''


INLINE_SKILL = '"skill" = [{ "name" = "roulade", "duration" = 1.0 }]'


def make_zip(path, files):
    with zipfile.ZipFile(path, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


class ActionPackageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_skill_toml_becomes_suggestion_and_everything_else_goes_to_extras(self):
        pkg = make_zip(self.dir / 'crouch.zip', {'policy.onnx': b'onnx', 'skill.toml': SKILL_TOML,
                                                 'deployment-contract.json': '{}', 'docs/README.md': 'x'})
        out = self.dir / 'out'
        data = extract_action_package(pkg, out)
        # 模型旁边只能有模型：合同文件放在旁边，主程序会去解析，坏了下次开机整套起不来。
        self.assertEqual(sorted(p.name for p in out.iterdir()), ['extras', 'policy.onnx'])
        self.assertTrue((out / 'extras/deployment-contract.json').is_file())
        self.assertTrue((out / 'extras/docs/README.md').is_file())
        self.assertEqual(data['suggest'], {'name': 'crouch', 'duration': 3.0, 'unwind_s': 1.5, 'command': [1.0, 0.0, 0.0],
                                           'unwind': [0.0, 0.0, 0.0], 'chain': False, 'action_scale': 1.0, 'gain_ratio': 1.0})
        self.assertIn('extras/skill.toml', data['files'])

    def test_single_onnx_and_renamed_model(self):
        single = self.dir / 'bow.onnx'
        single.write_bytes(b'onnx')
        data = extract_action_package(single, self.dir / 'a')
        self.assertEqual(data['files'], ['policy.onnx'])
        self.assertEqual(data['suggest'], {})
        pkg = make_zip(self.dir / 'b.zip', {'nested/dance.onnx': b'onnx', 'nested/action.json': json.dumps(
            {'name': 'dance', 'title': '跳舞', 'duration': 4, 'action_scale': 1.0})})
        data = extract_action_package(pkg, self.dir / 'b')
        self.assertTrue((self.dir / 'b/policy.onnx').is_file())
        self.assertEqual(data['suggest']['title'], '跳舞')
        self.assertEqual(data['suggest']['duration'], 4.0)

    def test_several_models_need_a_policy_onnx(self):
        pkg = make_zip(self.dir / 'two.zip', {'a.onnx': b'1', 'b.onnx': b'2'})
        with self.assertRaisesRegex(PackageError, 'policy.onnx'):
            extract_action_package(pkg, self.dir / 'x')
        self.assertFalse((self.dir / 'x').exists())
        pkg = make_zip(self.dir / 'three.zip', {'policy.onnx': b'keep', 'straddle.onnx': b'other'})
        extract_action_package(pkg, self.dir / 'y')
        self.assertEqual((self.dir / 'y/policy.onnx').read_bytes(), b'keep')
        self.assertTrue((self.dir / 'y/extras/straddle.onnx').is_file())

    def test_unsafe_or_empty_packages_are_refused(self):
        for files, pattern in (({'../evil.onnx': b'x'}, '不规范|不安全'), ({'readme.txt': 'x'}, '没有 .onnx')):
            with self.assertRaisesRegex(PackageError, pattern):
                extract_action_package(make_zip(self.dir / 'bad.zip', files), self.dir / 'bad')
        txt = self.dir / 'model.txt'
        txt.write_text('x')
        with self.assertRaises(PackageError):
            extract_action_package(txt, self.dir / 'c')

    def test_tar_package(self):
        pkg = self.dir / 'p.tar.gz'
        with tarfile.open(pkg, 'w:gz') as tar:
            for name, data in (('policy.onnx', b'onnx'), ('skill.toml', SKILL_TOML.encode())):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        self.assertEqual(extract_action_package(pkg, self.dir / 't')['suggest']['name'], 'crouch')

    def test_bad_suggestions_are_dropped_not_fatal(self):
        self.assertEqual(action_suggestion({'name': 'Bad Name', 'duration': -1, 'command': [9, 0, 0],
                                            'params': {'action_scale': 0}, 'chain': 'yes'}), {})


class ActionServiceTest(test_models.LibraryTest):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.action_pkg = make_zip(Path(self.tmp.name) / 'crouch.zip', {'policy.onnx': b'crouch-model', 'skill.toml': SKILL_TOML})

    async def import_action(self, pkg=None, name=''):
        view = await self.service.import_package(pkg or self.action_pkg, name, kind='action')
        return view, view['actions'][-1]

    async def install_action(self, **extra):
        _, action = await self.import_action()
        args = {'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0,
                'command': [1.0, 0.0, 0.0], 'unwind': [0.0, 0.0, 0.0], 'unwind_s': 1.5}
        args.update(extra)
        view = await self.service.handle(args)
        return view, next(a for a in view['actions'] if a['id'] == action['id'])

    def sent(self, method):
        return [p for m, p in self.runtime.calls if m == method]

    async def test_import_only_adds_to_library_and_keeps_model_alone(self):
        view, action = await self.import_action()
        self.assertEqual(action['state'], 'none')
        self.assertEqual(action['suggest']['name'], 'crouch')
        self.assertEqual(action['name'], 'crouch')
        self.assertFalse(self.sent('robot.setSkill'))
        self.assertNotIn(action['id'], [i['id'] for i in view['items']])
        folder = self.root / action['path'].lstrip('/')
        self.assertEqual(sorted(p.name for p in folder.parent.iterdir()), ['.studio-model.json', 'extras', 'policy.onnx'])
        # 放在 actions/ 子目录：旧版 Studio 只扫模型库第一层，回退时不会把它当成库损坏。
        self.assertEqual(folder.parent.parent, self.state / 'models/actions')
        self.assertFalse([p for p in (self.state / 'models').iterdir() if p.name != 'actions' and (p / '.studio-model.json').is_file()
                          and json.loads((p / '.studio-model.json').read_text(encoding='utf-8')).get('kind') == 'action'])

    async def test_rename_action_display_name(self):
        _, action = await self.import_action()
        view = await self.service.handle({'op': 'rename', 'id': action['id'], 'name': '深蹲'})
        self.assertEqual(next(a for a in view['actions'] if a['id'] == action['id'])['name'], '深蹲')

    async def test_preflight_failure_leaves_nothing(self):
        self.service.validator = lambda p: {'valid': False, 'error': 'bad graph'}
        with self.assertRaisesRegex(ModelError, '预检'):
            await self.import_action()
        self.assertEqual([p.name for p in (self.state / 'models/actions').iterdir()], [])

    async def test_install_sends_full_spec_with_scale_one_and_confirms_load(self):
        view, action = await self.install_action()
        sent = self.sent('robot.setSkill')[-1]
        self.assertEqual(sent['name'], 'crouch')
        self.assertEqual(sent['action_scale'], 1.0)
        self.assertEqual(sent['gain_ratio'], 1.0)
        self.assertEqual(sent['command'], [1.0, 0.0, 0.0])
        self.assertEqual(sent['unwind_s'], 1.5)
        self.assertIs(sent['chain'], False)
        self.assertTrue(sent['path'].endswith('/policy.onnx'))
        self.assertEqual(action['state'], 'loaded')
        self.assertEqual(action['skill'], 'crouch')
        self.assertFalse(action['can_delete'])
        self.assertIn('crouch', self.runtime.known_skills)

    async def test_bad_names_and_numbers_are_refused_before_writing(self):
        _, action = await self.import_action()
        for extra in ({'name': 'Crouch'}, {'name': 'kick_left'}, {'name': 'sit_toggle'}, {'name': 'a' * 33},
                      {'duration': 0.1}, {'duration': 61}, {'command': [3, 0, 0]}, {'command': [1, 0]},
                      {'action_scale': 0}, {'gain_ratio': 5}, {'chain': 'no'}, {'unwind_s': 11}):
            args = {'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0}
            args.update(extra)
            with self.assertRaises(ModelError, msg=str(extra)):
                await self.service.handle(args)
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_needs_relaxed_robot(self):
        _, action = await self.import_action()
        self.runtime.torque = True
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0})
        self.assertEqual(ctx.exception.code, 'not_idle')
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_name_taken_by_someone_else_is_refused(self):
        self.runtime.skills.append({'name': 'crouch', 'path': '/home/radxa/crouch.onnx', 'duration': 2.0, 'overridden': True})
        self.runtime.known_skills.append('crouch')
        _, action = await self.import_action()
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0})
        self.assertEqual(ctx.exception.code, 'name_taken')

    async def test_limit(self):
        for i in range(25):
            self.runtime.skills.append({'name': f'x{i}', 'path': f'/x/{i}.onnx', 'duration': 1.0, 'overridden': True})
        _, action = await self.import_action()
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0})
        self.assertEqual(ctx.exception.code, 'too_many')

    async def test_load_failure_is_rolled_back(self):
        self.runtime.fail_load.add('crouch')
        _, action = await self.import_action()
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0})
        self.assertEqual(ctx.exception.code, 'load_failed')
        self.assertIn('撤回', str(ctx.exception))
        self.assertEqual(self.sent('robot.removeSkill')[-1], {'name': 'crouch'})
        self.assertNotIn('crouch', [s['name'] for s in self.runtime.skills])

    async def test_failed_rollback_has_its_own_code(self):
        self.runtime.fail_load.add('crouch')
        _, action = await self.import_action()
        real = self.runtime.__call__

        async def refuse_remove(method, params=None, timeout=2.0):
            if method == 'robot.removeSkill':
                return {'accepted': False, 'reason': 'config locked'}
            return await real(method, params, timeout)
        self.service.rpc = refuse_remove
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0})
        self.assertEqual(ctx.exception.code, 'rollback_failed')

    async def test_change_params_and_rename(self):
        _, action = await self.install_action()
        view = await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 4.0,
                                          'gain_ratio': 1.2})
        changed = next(a for a in view['actions'] if a['id'] == action['id'])
        self.assertEqual(changed['params']['duration'], 4.0)
        self.assertEqual(changed['params']['gain_ratio'], 1.2)
        view = await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'deep_squat', 'duration': 4.0})
        renamed = next(a for a in view['actions'] if a['id'] == action['id'])
        self.assertEqual(renamed['skill'], 'deep_squat')
        self.assertNotIn('crouch', self.runtime.known_skills)
        self.assertIn({'name': 'crouch'}, self.sent('robot.removeSkill'))

    async def test_rename_while_bound_is_refused(self):
        _, action = await self.install_action()
        await self.service.handle({'op': 'bind', 'button': 'rb', 'skill': 'crouch', 'replace': True})
        with self.assertRaisesRegex(ModelError, '手柄键'):
            await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'other', 'duration': 3.0})

    async def test_bind_conflict_then_uninstall_restores_factory_key(self):
        _, action = await self.install_action()
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({'op': 'bind', 'button': 'rb', 'skill': 'crouch'})
        self.assertEqual(ctx.exception.code, 'binding_conflict')
        view = await self.service.handle({'op': 'bind', 'button': 'rb', 'skill': 'crouch', 'replace': True})
        self.assertEqual(self.runtime.binds['rb'], 'crouch')
        row = next(b for b in view['bindings'] if b['button'] == 'rb')
        self.assertEqual(row['action_name'], 'crouch')
        self.assertEqual(next(a for a in view['actions'] if a['id'] == action['id'])['buttons'], ['rb'])
        view = await self.service.handle({'op': 'action_uninstall', 'id': action['id']})
        self.assertEqual(self.runtime.binds['rb'], 'kick_right')
        # 先还键再撤登记：撤了以后再还，键会短暂指向一个不存在的动作。
        order = [m for m, _ in self.runtime.calls if m in ('pad.bind', 'robot.removeSkill')]
        self.assertEqual(order[-2:], ['pad.bind', 'robot.removeSkill'])
        gone = next(a for a in view['actions'] if a['id'] == action['id'])
        self.assertEqual(gone['state'], 'none')
        self.assertTrue(gone['can_delete'])
        await self.service.handle({'op': 'delete', 'id': action['id']})
        self.assertEqual((await self.service.view())['actions'], [])

    async def test_cannot_bind_unloaded_or_reserved_names(self):
        for skill in ('crouch', 'stand_test', '../x'):
            with self.assertRaises(ModelError):
                await self.service.handle({'op': 'bind', 'button': 'a', 'skill': skill, 'replace': True})
        self.assertFalse(self.sent('pad.bind'))

    async def test_installed_action_cannot_be_deleted(self):
        _, action = await self.install_action()
        with self.assertRaises(ModelError):
            await self.service.handle({'op': 'delete', 'id': action['id']})
        self.assertTrue((self.root / action['path'].lstrip('/')).is_file())

    async def test_seven_slots_ignore_action_entries(self):
        await self.install_action()
        item = await self.install()
        await self.service.handle({'op': 'select', 'id': item['id'], 'slot': 'walk'})
        self.assertEqual(self.runtime.paths['walk'], item['path'])
        view = await self.service.view()
        self.assertTrue(all(i.get('kind') != 'action' for i in view['items']))
        _, action = await self.import_action()
        with self.assertRaises(ModelError):
            await self.service.handle({'op': 'select', 'id': action['id'], 'slot': 'walk'})

    async def test_action_install_refuses_slot_models(self):
        item = await self.install()
        with self.assertRaisesRegex(ModelError, '使用此模型'):
            await self.service.handle({'op': 'action_install', 'id': item['id'], 'name': 'crouch', 'duration': 3.0})

    async def test_hand_added_action_is_listed_read_only_and_bindable(self):
        self.runtime.skills.append({'name': 'idle_chest', 'path': '/home/radxa/idle/policy.onnx', 'duration': 3.1,
                                    'overridden': True})
        self.runtime.known_skills.append('idle_chest')
        view = await self.service.view()
        self.assertEqual([m['name'] for m in view['manual_actions']], ['idle_chest'])
        await self.service.handle({'op': 'bind', 'button': 'lb', 'skill': 'idle_chest', 'replace': True})
        self.assertEqual(self.runtime.binds['lb'], 'idle_chest')

    async def test_contract_next_to_model_blocks_install(self):
        _, action = await self.import_action()
        (self.root / action['path'].lstrip('/')).with_name('deployment-contract.json').write_text('{}')
        with self.assertRaisesRegex(ModelError, '部署合同'):
            await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0})
        self.assertFalse(self.sent('robot.setSkill'))

    def inline_config(self):
        # 镜像带的写法：动作表一整行（主程序自己改动作表不认）
        lines = ['[policy]'] + [f'{s} = "{p}"' for s, p in self.runtime.paths.items()]
        lines.append(INLINE_SKILL)
        self.config.write_text(chr(10).join(lines) + chr(10), encoding='utf-8')

    async def test_inline_skill_table_is_fixed_before_registering(self):
        self.inline_config()
        seen = []

        def fixer():
            seen.append([m for m, _ in self.runtime.calls].count('robot.setSkill'))
            fixed = chr(10).join(['[[policy.skill]]', 'name = "roulade"', 'duration = 1.0'])
            self.config.write_text(self.config.read_text(encoding='utf-8').replace(INLINE_SKILL, fixed), encoding='utf-8')
            return True, 'ok', {}
        self.service.skill_table = fixer
        _, action = await self.install_action()
        self.assertEqual(seen, [0])          # 先改格式，再登记
        self.assertEqual(action['state'], 'loaded')

    async def test_skill_table_failure_stops_before_writing(self):
        self.inline_config()
        self.service.skill_table = lambda: (False, 'busy', None)
        _, action = await self.import_action()
        with self.assertRaises(ModelError) as ctx:
            await self.service.handle({'op': 'action_install', 'id': action['id'], 'name': 'crouch', 'duration': 3.0})
        self.assertEqual(ctx.exception.code, 'skill_table')
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_old_library_records_still_read(self):
        item = await self.install()
        await self.import_action()
        view = await self.service.view()
        self.assertFalse(view['error'])
        self.assertEqual([i['id'] for i in view['items'] if i['source'] == 'imported'], [item['id']])
        self.assertEqual(len(view['actions']), 1)

    # ── 随 Studio 发的动作包（深蹲、抖一抖）────────────────────────────────

    def bundled_service(self, bundled):
        service = self.new_service()
        service.bundled = bundled
        return service

    async def test_bundled_actions_show_up_once_and_stay_deleted(self):
        bundled = Path(self.tmp.name) / 'bundled'
        bundled.mkdir()
        make_zip(bundled / 'crouch.zip', {'policy.onnx': b'crouch-model', 'skill.toml': SKILL_TOML})
        make_zip(bundled / 'idle_chest.zip', {'policy.onnx': b'chest-model', 'skill.toml': SKILL_TOML.replace(
            'name = "crouch"', 'name = "idle_chest"')})
        self.service = self.bundled_service(bundled)
        actions = (await self.service.view())['actions']
        # 只进库、不登记：页面上是「还没装」，装的参数照包里的 skill.toml 预填
        self.assertEqual([(a['name'], a['state'], a['suggest'].get('name')) for a in actions],
                         [('深蹲', 'none', 'crouch'), ('抖一抖', 'none', 'idle_chest')] if actions[0]['name'] == '深蹲'
                         else [('抖一抖', 'none', 'idle_chest'), ('深蹲', 'none', 'crouch')])
        self.assertFalse(self.sent('robot.setSkill'))
        # 重启 Studio 不会再放一份
        self.service = self.bundled_service(bundled)
        self.assertEqual(len((await self.service.view())['actions']), 2)
        # 用户删掉的，下次启动也不会回来
        crouch = next(a for a in actions if a['name'] == '深蹲')
        await self.service.handle({'op': 'delete', 'id': crouch['id']})
        self.service = self.bundled_service(bundled)
        self.assertEqual([a['name'] for a in (await self.service.view())['actions']], ['抖一抖'])

    async def test_bundled_action_already_imported_is_not_doubled(self):
        await self.import_action()
        bundled = Path(self.tmp.name) / 'bundled'
        bundled.mkdir()
        make_zip(bundled / 'crouch.zip', {'policy.onnx': b'crouch-model', 'skill.toml': SKILL_TOML})
        self.service = self.bundled_service(bundled)
        self.assertEqual(len((await self.service.view())['actions']), 1)
        self.assertTrue((self.state / 'models/actions/.bundled.json').is_file())

    async def test_bundled_action_that_fails_preflight_is_retried_next_start(self):
        bundled = Path(self.tmp.name) / 'bundled'
        bundled.mkdir()
        make_zip(bundled / 'crouch.zip', {'policy.onnx': b'crouch-model'})
        self.service = self.bundled_service(bundled)
        self.service.validator = lambda p: {'valid': False, 'error': 'bad'}
        self.assertEqual((await self.service.view())['actions'], [])
        self.service = self.bundled_service(bundled)
        self.assertEqual([a['name'] for a in (await self.service.view())['actions']], ['深蹲'])

    async def test_unreadable_bundled_record_puts_nothing_back(self):
        bundled = Path(self.tmp.name) / 'bundled'
        bundled.mkdir()
        make_zip(bundled / 'crouch.zip', {'policy.onnx': b'crouch-model'})
        (self.state / 'models/actions').mkdir(parents=True)
        (self.state / 'models/actions/.bundled.json').write_text('{oops', encoding='utf-8')
        self.service = self.bundled_service(bundled)
        self.assertEqual((await self.service.view())['actions'], [])

    # ── 出厂动作进库后后台自动装上一次 ────────────────────────────────────

    def bundled_dir(self):
        bundled = Path(self.tmp.name) / 'bundled'
        if not bundled.is_dir():
            bundled.mkdir()
            make_zip(bundled / 'crouch.zip', {'policy.onnx': b'crouch-model', 'skill.toml': SKILL_TOML})
            make_zip(bundled / 'idle_chest.zip', {'policy.onnx': b'chest-model', 'skill.toml': SKILL_TOML.replace(
                'name = "crouch"', 'name = "idle_chest"').replace('command = [1.0, 0.0, 0.0]', 'command = [0.0, 0.0, 0.0]')})
        return bundled

    def auto_service(self, helper_ok=True, busy=False):
        service = self.bundled_service(self.bundled_dir())
        service.auto_helper = lambda: helper_ok
        service.auto_busy = lambda: busy
        return service

    def auto_record(self):
        return json.loads((self.state / 'models/actions/.bundled.json').read_text(encoding='utf-8'))['auto']

    def installed_skills(self):
        return sorted(s['name'] for s in self.runtime.skills if s.get('overridden'))

    async def damaged_chest(self):
        from studio.models import BUNDLED_DIR
        self.service = self.bundled_service(BUNDLED_DIR)
        self.service.auto_helper = lambda: True
        view = await self.service.view()
        action = next(row for row in view['actions'] if row['suggest']['name'] == 'idle_chest')
        self.chest = self.service._local(action['path'])
        self.original = self.chest.read_bytes()
        self.chest.write_bytes(b'broken')
        self.install_chest = dict(op='action_install', id=action['id'], name='idle_chest', duration=3.1)
        self.repair = dict(op='action_repair', id=action['id'], confirmed=True)
        return action

    async def test_pending_damage_repaired_and_loaded_once_after_upgrade(self):
        from studio.models import BUNDLED_DIR
        action = await self.damaged_chest()
        for _ in range(2):
            self.service = self.bundled_service(BUNDLED_DIR)
            self.service.auto_helper = lambda: True
            self.assertFalse(await self.service.auto_install_once())
            self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])
            self.assertEqual(self.chest.read_bytes(), self.original)
            self.assertEqual(self.auto_record()['idle_chest']['why'], 'installed')
            self.assertEqual([p.read_bytes() for p in self.chest.parent.glob('.before-repair-*')], [b'broken'])
            row = next(a for a in (await self.service.view())['actions'] if a['id'] == action['id'])
            self.assertEqual((row['state'], row['buttons']), ('loaded', []))
        self.assertEqual(len(self.sent('robot.setSkill')), 2)
        self.assertFalse(self.sent('pad.bind'))
        self.assertFalse(self.sent('robot.do'))

    async def test_pending_missing_file_restored_on_first_click_only(self):
        action = await self.damaged_chest()
        self.chest.unlink()
        rows = (await self.service.view())['actions']
        self.assertTrue(next(a for a in rows if a['id'] == action['id']).get('can_restore'))
        await self.service.handle(self.install_chest)
        self.assertEqual(self.chest.read_bytes(), self.original)
        self.assertFalse(list(self.chest.parent.glob('.before-repair-*')))
        self.assertEqual(self.installed_skills(), ['idle_chest'])
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(len(self.sent('robot.setSkill')), 2)

    async def test_pending_damage_waits_for_idle_and_retries_failed_registration(self):
        await self.damaged_chest()
        self.runtime.torque = True
        self.assertTrue(await self.service.auto_install_once())
        self.runtime.torque = False
        self.service.auto_busy = lambda: True
        self.assertTrue(await self.service.auto_install_once())
        with self.assertRaises(ModelError):
            await self.service.handle(self.install_chest)
        self.assertEqual(self.chest.read_bytes(), b'broken')
        self.service.auto_busy = lambda: False
        self.runtime.fail_load.add('idle_chest')
        self.assertTrue(await self.service.auto_install_once())
        self.assertEqual(self.chest.read_bytes(), self.original)
        self.assertEqual(self.auto_record()['idle_chest']['state'], 'pending')
        self.assertEqual(self.installed_skills(), ['crouch'])
        self.runtime.fail_load.clear()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])
        self.assertEqual(len(list(self.chest.parent.glob('.before-repair-*'))), 1)

    async def test_pending_repair_stops_for_conflict_or_update_during_preflight(self):
        await self.damaged_chest()
        self.runtime.skills.append(dict(name='idle_chest', path='/another/model.onnx', overridden=True))
        with self.assertRaises(ModelError):
            await self.service.handle(self.install_chest)
        self.assertEqual(self.chest.read_bytes(), b'broken')
        self.runtime.skills.pop()
        def updating(path):
            self.service.auto_busy = lambda: True
            return {'valid': True}
        self.service.validator = updating
        with self.assertRaises(ModelError):
            await self.service.handle(self.install_chest)
        self.assertEqual(self.chest.read_bytes(), b'broken')
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_auto_does_not_settle_unconfirmed_manual_registration(self):
        await self.damaged_chest()
        self.service._auto_settle(self.auto_record()['crouch']['id'], 'deleted')
        self.runtime.fail_load.add('idle_chest')
        wait = self.service._wait_actions
        async def concurrent_round(present, absent):
            if present:
                self.assertTrue(await asyncio.wait_for(self.service.auto_install_once(), 1))
            await wait(present, absent)
        with patch.object(self.service, '_wait_actions', side_effect=concurrent_round):
            with self.assertRaises(ModelError):
                await self.service.handle(self.install_chest)
        self.assertEqual(self.auto_record()['idle_chest']['state'], 'pending')
        self.runtime.fail_load.clear()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['idle_chest'])

    async def test_repair_cannot_overwrite_a_file_changed_after_backup(self):
        from studio.models import _sync_dir
        await self.damaged_chest()
        def change(directory):
            _sync_dir(directory)
            if directory == self.service.actions_dir:
                self.chest.write_bytes(b'new')
        with patch('studio.models._sync_dir', side_effect=change):
            with self.assertRaises(ModelError):
                await self.service.handle(self.install_chest)
        self.assertEqual(self.chest.read_bytes(), b'new')
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_failed_manual_custom_install_is_not_retried_with_different_defaults(self):
        await self.damaged_chest()
        self.runtime.fail_load.add('custom_chest')
        with self.assertRaises(ModelError) as error:
            await self.service.handle(dict(self.install_chest, name='custom_chest'))
        self.assertEqual(error.exception.code, 'load_failed')
        self.runtime.fail_load.clear()
        await self.service.auto_install_once()
        self.assertEqual(self.installed_skills(), ['crouch'])

    async def test_corrupt_shipped_action_can_be_restored_but_not_implicitly_installed(self):
        action = await self.damaged_chest()
        self.service._auto_settle(action['id'], 'uninstalled')
        before = self.chest.with_name('.studio-model.json').read_bytes()
        with self.assertRaises(ModelError) as err:
            await self.service.handle(self.install_chest)
        self.assertEqual(err.exception.code, 'action_repairable')
        self.assertEqual(self.chest.read_bytes(), b'broken')
        self.assertEqual(self.sent('robot.setSkill'), [])
        with self.assertRaises(ModelError):
            await self.service.handle(dict(self.repair, confirmed=1))
        self.assertEqual(self.chest.read_bytes(), b'broken')
        view = await self.service.handle(self.repair)
        self.assertEqual(self.chest.read_bytes(), self.original)
        self.assertEqual(self.chest.with_name('.studio-model.json').read_bytes(), before)
        self.assertEqual(next(a for a in view['actions'] if a['id']==action['id']), action)
        self.assertEqual(self.sent('robot.setSkill'), [])
        self.assertEqual([p.read_bytes() for p in self.chest.parent.glob('.before-repair-*')], [b'broken'])
        with self.assertRaises(ModelError):
            await self.service.handle(self.repair)
        await self.service.auto_install_once()
        self.assertEqual(self.installed_skills(), ['crouch'])
        await self.service.handle(self.install_chest)
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])

    async def test_only_seeded_unreferenced_bundles_can_be_repaired(self):
        action = await self.damaged_chest()
        self.runtime.torque = True
        with self.assertRaises(ModelError) as err:
            await self.service.handle(self.repair)
        self.assertEqual(err.exception.code, 'not_idle')
        self.runtime.torque = False
        cfg = self.config.read_text(encoding='utf8')
        self.config.write_text(cfg + '\n[[policy.skill]]\npath = "' + action['path'] + '"\n', encoding='utf8')
        with self.assertRaises(ModelError):
            await self.service.handle(self.repair)
        self.config.write_text(cfg, encoding='utf8')
        self.assertEqual(self.chest.read_bytes(), b'broken')
        self.assertEqual(self.sent('robot.setSkill'), [])
        # A hand import with the very same model bytes and skill name has no seed marker.
        view = await self.service.import_package(self.service.bundled/'idle_chest.zip', kind='action')
        other = next(a for a in view['actions'] if a['id']!=action['id'] and a['suggest']['name']=='idle_chest')
        path = self.service._local(other['path'])
        path.write_bytes(b'custom')
        with self.assertRaisesRegex(ModelError, 'SHA256') as err:
            await self.service.handle(dict(self.install_chest, id=other['id']))
        self.assertNotEqual(err.exception.code, 'action_repairable')
        with self.assertRaises(ModelError):
            await self.service.handle(dict(self.repair, id=other['id']))
        self.assertEqual(path.read_bytes(), b'custom')

    async def test_refuse_wrong_bundle_or_failed_preflight_or_changed_target(self):
        await self.damaged_chest()
        original = self.service.bundled
        self.service.bundled = self.bundled_dir()
        with self.assertRaises(ModelError):
            await self.service.handle(self.repair)
        self.service.bundled = original
        self.service.validator = lambda p: {'valid':False}
        with self.assertRaises(ModelError):
            await self.service.handle(self.repair)
        self.assertEqual(self.chest.read_bytes(), b'broken')
        def change_target(path):
            self.chest.write_bytes(b'new data')
            return {'valid':True}
        self.service.validator = change_target
        with self.assertRaises(ModelError):
            await self.service.handle(self.repair)
        self.assertEqual(self.chest.read_bytes(), b'new data')
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_import_checks_the_persisted_policy_after_preflight(self):
        def changed(path):
            path.write_bytes(b'bad')
            return {'valid':True}
        self.service.validator = changed
        with self.assertRaises(ModelError):
            await self.import_action()
        self.assertEqual((await self.service.view())['actions'], [])

    async def test_repair_refuses_links_and_a_stale_automatic_install(self):
        from studio.models import AUTO_BY
        await self.damaged_chest()
        sibling = self.chest.with_name('shared')
        os.link(self.chest, sibling)
        with self.assertRaises(ModelError):
            await self.service.handle(self.repair)
        self.assertEqual(sibling.read_bytes(), b'broken')
        sibling.unlink()
        if os.name == 'posix':
            self.chest.rename(sibling)
            self.chest.symlink_to(sibling)
            with self.assertRaises(ModelError):
                await self.service.handle(self.repair)
            self.assertEqual(sibling.read_bytes(), b'broken')
            self.chest.unlink()
            sibling.rename(self.chest)
        await self.service.handle(self.repair)
        # A pending background request may have read its marker before the user repaired the model.
        with self.assertRaises(ModelError):
            await self.service.handle(self.install_chest, by=AUTO_BY)
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_repair_rechecks_idle_and_failure_keeps_bad_bytes_for_retry(self):
        await self.damaged_chest()
        def became_busy(path):
            self.runtime.torque = True
            return {'valid':True}
        self.service.validator = became_busy
        with self.assertRaises(ModelError) as err:
            await self.service.handle(self.repair)
        self.assertEqual(err.exception.code, 'not_idle')
        self.runtime.torque = False
        self.service.validator = lambda path: {'valid':True}
        replace = os.replace
        def interrupt(src, dest):
            if dest == self.chest:
                raise OSError('test storage failure')
            replace(src, dest)
        with patch('studio.models.os.replace', side_effect=interrupt):
            with self.assertRaises(ModelError):
                await self.service.handle(self.repair)
        self.assertEqual(self.chest.read_bytes(), b'broken')
        self.assertFalse(self.sent('robot.setSkill'))
        await self.service.handle(self.repair)
        self.assertEqual(self.chest.read_bytes(), self.original)

    async def test_truncated_and_same_length_damage_recover_after_restart(self):
        from studio.models import BUNDLED_DIR
        action = await self.damaged_chest()
        self.service._auto_settle(action['id'], 'uninstalled')
        for bad in (self.original[:-1], bytes([self.original[0] ^ 1]) + self.original[1:]):
            self.chest.write_bytes(bad)
            self.service = self.bundled_service(BUNDLED_DIR)
            rows = (await self.service.view())['actions']
            self.assertEqual(len(rows), 2)
            self.assertEqual(next(a for a in rows if a['id'] == action['id']), action)
            with self.assertRaises(ModelError) as err:
                await self.service.handle(self.install_chest)
            self.assertEqual(err.exception.code, 'action_repairable')
            await self.service.handle(self.repair)
            self.assertEqual(self.chest.read_bytes(), self.original)
            self.assertIn(bad, [p.read_bytes() for p in self.chest.parent.glob('.before-repair-*')])
            self.assertFalse(self.sent('robot.setSkill'))
            self.assertFalse(self.sent('pad.bind'))

    async def test_marker_flush_failure_cannot_publish_a_repaired_model(self):
        from studio.models import _sync_dir
        await self.damaged_chest()
        def fail_marker(directory):
            if directory == self.service.actions_dir:
                raise OSError('simulated directory sync failure')
            _sync_dir(directory)
        with patch('studio.models._sync_dir', side_effect=fail_marker):
            with self.assertRaises(ModelError):
                await self.service.handle(self.repair)
        self.assertEqual(self.chest.read_bytes(), b'broken')
        self.assertFalse(self.sent('robot.setSkill'))
        await self.service.handle(self.repair)
        self.assertEqual(self.chest.read_bytes(), self.original)
        self.assertEqual(len(list(self.chest.parent.glob('.before-repair-*'))), 1)

    async def test_failed_backup_never_leaves_a_partial_copy_in_the_library(self):
        await self.damaged_chest()
        def disk_full(source, destination):
            destination.write(source.read(1))
            raise OSError('no space')
        with patch('studio.models.shutil.copyfileobj', side_effect=disk_full):
            with self.assertRaises(ModelError):
                await self.service.handle(self.repair)
        self.assertFalse(list(self.chest.parent.glob('.before-repair-*')))
        self.assertEqual(self.chest.read_bytes(), b'broken')
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_install_rechecks_bytes_after_validator_before_registration(self):
        await self.damaged_chest()
        self.chest.write_bytes(self.original)
        def mutate(path):
            path.write_bytes(b'changed during preflight')
            return {'valid': True}
        self.service.validator = mutate
        with self.assertRaises(ModelError):
            await self.service.handle(self.install_chest)
        self.assertFalse(self.sent('robot.setSkill'))

    async def test_new_card_installs_both_once_with_package_params(self):
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])
        self.assertTrue({'crouch', 'idle_chest'} <= set(self.runtime.known_skills))
        crouch = next(p for p in self.sent('robot.setSkill') if p['name'] == 'crouch')
        # 参数照包里的 skill.toml，跟页面预填一样
        self.assertEqual((crouch['duration'], crouch['command'], crouch['unwind_s'], crouch['action_scale'], crouch['chain']),
                         (3.0, [1.0, 0.0, 0.0], 1.5, 1.0, False))
        self.assertEqual({k: v['state'] for k, v in self.auto_record().items()}, {'crouch': 'done', 'idle_chest': 'done'})
        # 页面上就是现成的「已装上」，不绑键
        actions = (await self.service.view())['actions']
        self.assertEqual(sorted((a['skill'], a['state'], tuple(a['buttons'])) for a in actions),
                         [('crouch', 'loaded', ()), ('idle_chest', 'loaded', ())])
        self.assertFalse(self.sent('pad.bind'))
        # 只装一次：再走一轮、重启 Studio 都不再登记
        count = len(self.sent('robot.setSkill'))
        self.assertFalse(await self.service.auto_install_once())
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(len(self.sent('robot.setSkill')), count)

    async def test_waits_while_standing_or_walking_then_installs(self):
        self.service = self.auto_service()
        self.runtime.torque = True                     # 站着：上力
        self.assertTrue(await self.service.auto_install_once())
        self.runtime.torque, self.runtime.policy = False, True   # 策略还在跑
        self.assertTrue(await self.service.auto_install_once())
        self.runtime.policy = False
        self.runtime.responses['robot.busStatus'] = {'mode': 'calib', 'policy_enabled': False,
                                                     'native': {'torque_enabled': False, 'torque_state_confirmed': False},
                                                     'loaded_models': {}, 'active_model': None}
        self.assertTrue(await self.service.auto_install_once())   # 标定模式：等回运动模式
        self.assertFalse(self.sent('robot.setSkill'))
        del self.runtime.responses['robot.busStatus']
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])

    async def test_rejected_install_is_retried_until_it_lands(self):
        self.service = self.auto_service()
        self.runtime.responses['robot.setSkill'] = {'accepted': False, 'reason': 'busy'}
        self.assertTrue(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), [])
        self.assertEqual({v['state'] for v in self.auto_record().values()}, {'pending'})
        del self.runtime.responses['robot.setSkill']
        self.runtime.fail_load.add('idle_chest')        # 登记了但主程序加载失败：撤回，下轮再试
        self.assertTrue(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch'])
        self.runtime.fail_load.clear()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])

    async def test_loop_retries_with_growing_gaps_and_stops_when_done(self):
        self.service = self.auto_service()
        self.runtime.torque = True
        gaps = []
        real_sleep = asyncio.sleep

        async def sleep(delay):
            if delay < 1:                              # 读回确认里的短轮询照常
                return await real_sleep(delay)
            gaps.append(delay)
            if len(gaps) == 3:
                self.runtime.torque = False
            await real_sleep(0)
        with patch('studio.models.asyncio.sleep', sleep):
            await asyncio.wait_for(self.service.auto_install_loop(), 5)
        self.assertEqual(gaps[:3], [20.0, 40.0, 60.0])
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])

    async def test_user_uninstall_or_delete_is_never_undone(self):
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        actions = {a['skill']: a for a in (await self.service.view())['actions']}
        await self.service.handle({'op': 'action_uninstall', 'id': actions['crouch']['id']})
        await self.service.handle({'op': 'action_uninstall', 'id': actions['idle_chest']['id']})
        await self.service.handle({'op': 'delete', 'id': actions['idle_chest']['id']})
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), [])

    async def test_user_acting_before_auto_ends_auto(self):
        # 自动装还没轮到，用户已经自己装上又卸下：不再装回来
        self.service = self.auto_service()
        self.runtime.torque = True
        self.assertTrue(await self.service.auto_install_once())
        self.runtime.torque = False
        crouch = next(a for a in (await self.service.view())['actions'] if a['suggest'].get('name') == 'crouch')
        await self.service.handle({'op': 'action_install', 'id': crouch['id'], 'name': 'crouch', 'duration': 3.0})
        await self.service.handle({'op': 'action_uninstall', 'id': crouch['id']})
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['idle_chest'])

    async def test_same_model_already_imported_and_installed_is_left_alone(self):
        await self.install_action()                    # 用户自己导入并装上了同一个深蹲
        before = len(self.sent('robot.setSkill'))
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(len(self.sent('robot.setSkill')), before + 1)   # 只装了抖一抖
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])
        self.assertEqual(list(self.auto_record()), ['idle_chest'])

    async def test_already_registered_some_other_way_is_not_redone(self):
        self.service = self.auto_service()
        for a in (await self.service.view())['actions']:   # 页面先打开：放进库
            # 不经 Studio 登记上的（比如手改配置）：主程序回读里已经有这个模型
            self.runtime.skills.append({'name': a['suggest']['name'], 'path': a['path'], 'duration': 3.0, 'overridden': True})
            self.runtime.known_skills.append(a['suggest']['name'])
        self.assertFalse(await self.service.auto_install_once())
        self.assertFalse(self.sent('robot.setSkill'))
        self.assertEqual({v['why'] for v in self.auto_record().values()}, {'already'})

    async def test_partial_registration_does_not_prevent_other_actions_from_loading(self):
        self.service = self.auto_service()
        crouch = next(a for a in (await self.service.view())['actions'] if a['suggest']['name'] == 'crouch')
        self.runtime.skills.append(dict(name='crouch', path=crouch['path'], duration=3.0, overridden=True))
        self.runtime.binds['rb'] = 'custom'
        self.assertTrue(await self.service.auto_install_once())
        self.assertEqual(self.auto_record()['crouch']['state'], 'pending')
        self.assertEqual(self.auto_record()['idle_chest']['state'], 'done')
        self.assertEqual(self.runtime.binds['rb'], 'custom')
        self.assertEqual([p['name'] for p in self.sent('robot.setSkill')], ['idle_chest'])
        self.runtime.known_skills.append('crouch')
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.auto_record()['crouch']['why'], 'already')

    # ── 2026.11.27 / 11.28 写的旧记录（没有 auto）：库里还在、没登记的也自动装一次 ──────

    async def old_record(self, before=None):
        """照 2026.11.27 / 11.28 的样子：出厂动作只放进库；before(service) 模拟当时在页面上手动做过的事；记录里没有 auto。"""
        self.service = self.bundled_service(self.bundled_dir())
        actions = {a['suggest']['name']: a for a in (await self.service.view())['actions']}
        if before is not None:
            await before(actions)
        mark = self.state / 'models/actions/.bundled.json'
        mark.write_text(json.dumps({'seeded': json.loads(mark.read_text(encoding='utf-8'))['seeded']}), encoding='utf-8')
        return actions

    async def test_old_record_still_in_library_installs_once(self):
        await self.old_record()
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])
        self.assertEqual({k: (v['state'], v['why']) for k, v in self.auto_record().items()},
                         {'crouch': ('done', 'installed'), 'idle_chest': ('done', 'installed')})
        self.assertFalse(self.sent('pad.bind'))
        count = len(self.sent('robot.setSkill'))
        self.service = self.auto_service()                   # Studio 重启：不再装
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(len(self.sent('robot.setSkill')), count)

    async def test_old_record_is_adopted_once_and_waits_like_a_new_one(self):
        await self.old_record()
        self.runtime.torque = True                           # 站着：先只补记，不装
        self.service = self.auto_service()
        self.assertTrue(await self.service.auto_install_once())
        self.assertEqual({k: (v['state'], v.get('from')) for k, v in self.auto_record().items()},
                         {'crouch': ('pending', 'old-record'), 'idle_chest': ('pending', 'old-record')})
        self.assertFalse(self.sent('robot.setSkill'))
        self.runtime.torque = False
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])

    async def test_old_record_does_not_bring_back_a_deleted_action(self):
        async def delete_chest(actions):
            await self.service.handle({'op': 'delete', 'id': actions['idle_chest']['id']})
        await self.old_record(delete_chest)
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch'])
        self.assertEqual([a['suggest']['name'] for a in (await self.service.view())['actions']], ['crouch'])
        self.assertEqual(list(self.auto_record()), ['crouch'])

    async def test_old_record_already_registered_is_left_alone(self):
        async def install_crouch(actions):
            await self.service.handle({'op': 'action_install', 'id': actions['crouch']['id'], 'name': 'crouch', 'duration': 3.0})
        await self.old_record(install_crouch)
        before = len(self.sent('robot.setSkill'))
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual([p['name'] for p in self.sent('robot.setSkill')[before:]], ['idle_chest'])
        self.assertEqual(self.auto_record()['crouch']['why'], 'already')

    async def test_old_record_then_user_uninstall_is_final(self):
        await self.old_record()
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        actions = {a['skill']: a for a in (await self.service.view())['actions']}
        await self.service.handle({'op': 'action_uninstall', 'id': actions['crouch']['id']})
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['idle_chest'])

    async def test_old_record_with_two_copies_of_one_model_leaves_that_one_alone(self):
        async def import_again(actions):
            await self.import_action()                       # 同一个深蹲模型又自己导入了一份
        await self.old_record(import_again)
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['idle_chest'])
        self.assertEqual(list(self.auto_record()), ['idle_chest'])

    async def test_old_record_cannot_replace_damaged_hand_import_without_confirmation(self):
        async def reimport(actions):
            await self.service.handle(dict(op='delete', id=actions['idle_chest']['id']))
            view = await self.service.import_package(self.bundled_dir() / 'idle_chest.zip', kind='action')
            self.chest = self.service._local(next(a['path'] for a in view['actions']
                                                  if a['suggest']['name'] == 'idle_chest'))
            self.chest.write_bytes(b'mine')
        await self.old_record(reimport)
        self.service = self.auto_service()
        await self.service.auto_install_once()
        self.assertEqual(self.chest.read_bytes(), b'mine')
        self.assertEqual(self.installed_skills(), ['crouch'])

    async def test_helper_missing_updating_or_robot_offline_does_nothing(self):
        for kwargs, online in (({'helper_ok': False}, True), ({'busy': True}, True), ({}, False)):
            self.service = self.auto_service(**kwargs)
            self.runtime.online = online
            self.assertTrue(await self.service.auto_install_once(), msg=str(kwargs))
        self.runtime.online = True
        self.assertFalse(self.sent('robot.setSkill'))
        self.assertEqual({v['state'] for v in self.auto_record().values()}, {'pending'})
        self.service = self.auto_service()
        self.assertFalse(await self.service.auto_install_once())
        self.assertEqual(self.installed_skills(), ['crouch', 'idle_chest'])

    async def test_manual_page_behaviour_without_auto_is_unchanged(self):
        # 不跑后台自动装时：放进库只是「没装」，页面上手动装
        self.service = self.bundled_service(self.bundled_dir())
        actions = (await self.service.view())['actions']
        self.assertEqual({a['state'] for a in actions}, {'none'})
        self.assertFalse(self.sent('robot.setSkill'))


class ShippedBundleTest(unittest.TestCase):
    """仓库里真随包发的两个动作：解得开、参数对（幅度 1.0，深蹲带蹲的指令），模型旁边没有合同文件。"""

    def test_shipped_packages(self):
        from studio.models import BUNDLED_ACTIONS, BUNDLED_DIR
        expect = {'crouch': (3.0, [1.0, 0.0, 0.0], 1.5), 'idle_chest': (3.1, [0.0, 0.0, 0.0], 0.0)}
        with tempfile.TemporaryDirectory() as tmp:
            for key, _ in BUNDLED_ACTIONS:
                data = extract_action_package(BUNDLED_DIR / (key + '.zip'), Path(tmp) / key)
                s = data['suggest']
                self.assertEqual((s['name'], s['duration'], s['command'], s['unwind_s'], s['action_scale']),
                                 (key, *expect[key], 1.0))
                self.assertEqual(sorted(p.name for p in (Path(tmp) / key).iterdir()), ['extras', 'policy.onnx'])

    def test_shipped_packages_survive_the_update_package_filter(self):
        # 升级包只收 Studio 下面几个目录；动作包放错地方会被悄悄丢掉（11-27 第一次出包就这样）
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'updater'))
        from package import runtime_path
        from studio.models import BUNDLED_ACTIONS, BUNDLED_DIR
        studio = Path(__file__).resolve().parents[1]
        for key, _ in BUNDLED_ACTIONS:
            rel = (BUNDLED_DIR / (key + '.zip')).relative_to(studio).as_posix()
            self.assertEqual(runtime_path('software/studio/' + rel), 'studio/' + rel)


# 只借用模型库测试的环境搭建；那边的用例已经在 test_models 里跑，这里不重复。
for _name in dir(test_models.LibraryTest):
    if _name.startswith('test_') and _name not in ActionServiceTest.__dict__:
        setattr(ActionServiceTest, _name, None)


if __name__ == '__main__':
    unittest.main()
