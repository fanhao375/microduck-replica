"""Fixed companion bundle: synthetic bytes and isolated root/service fixtures."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tests import test_native_update as legacy

SOURCE=Path(__file__).resolve().parents[1]/'deploy/controller_bundle.py'
C=None
if SOURCE.exists():
    spec=importlib.util.spec_from_file_location('controller_bundle_tests',SOURCE)
    C=importlib.util.module_from_spec(spec);spec.loader.exec_module(C)
# 2026.12.1 发布的配套驱动代码原样（git 47914dcb）。用它在假系统里真的装 / 恢复一遍，
# 得到老代码写出的第 1 种布局记录，再交给本版代码，避免手捏的「老记录」和真实的不一样。
PUBLISHED_SOURCE=Path(__file__).resolve().parent/'fixtures/controller_bundle_20261201.py'
spec=importlib.util.spec_from_file_location('controller_bundle_20261201',PUBLISHED_SOURCE)
OLD_C=importlib.util.module_from_spec(spec);spec.loader.exec_module(OLD_C)

OLD_PAD,NEW_PAD,MEDIA=legacy.elf(b'pad-old'),legacy.elf(b'pad-new'),legacy.elf(b'media-preserved')
# .48 那一套的替身：padd dc1c（自己也写映射运行时）、mediad 0417 就是 MEDIA
PAD48,NEW_MEDIA,C48=legacy.elf(b'pad-control48'),legacy.elf(b'media-new'),legacy.CONTROL48
SHA=lambda data:hashlib.sha256(data).hexdigest()
DEPLOYMENT47={'build':'0791fcd-feetech-qinmo-control.47','model_api':2,'official_version':'0.15.1'}


class PublishedContract(unittest.TestCase):
    def test_target_robotd_identity_matches_native_update_and_api62(self):
        self.assertEqual((C.ROBOTD_SHA256,C.ROBOTD_SIZE,C.ROBOTD_SOURCE,C.ROBOTD_BUILD),
                         (legacy.N.REVIEWED_SHA256,legacy.N.REVIEWED_SIZE,legacy.N.SOURCE,legacy.N.BUILD))
        self.assertEqual(C.ROBOTD_BUILD,'replica-0211-feetech-control.60')
        self.assertEqual((C.ROBOTD_IPC_API,legacy.N.IPC_API),(62,62))
        self.assertEqual(C.bundle_manifest('2026.12.2',b'',b'',b'')['components']['robotd']['ipc_api'],62)

    def test_pending_block_is_obvious_and_refused_with_reason(self):
        # 以后出下一版时先换回占位值：任何校验都明确说「待冻结」，不靠占位值本身碰巧对不上
        self.assertEqual(C.pending_pins(),[])
        placeholders={p+s:v for p in ('ROBOTD','PADD','MEDIAD') for s,v in (('_SHA256',C.PENDING_SHA256),('_SIZE',0),('_SOURCE',C.PENDING_SOURCE))}
        with mock.patch.multiple(C,**placeholders):
            self.assertEqual(set(C.pending_pins()),set(placeholders))
        with mock.patch.multiple(C,MEDIAD_SHA256='0'*64,MEDIAD_SIZE=0),self.assertRaisesRegex(ValueError,'待冻结.*MEDIAD_SHA256'):
            C.validate_bundle(C48,PAD48,{},'2026.12.2',MEDIA)
        self.assertEqual(C.MEMBERS,('robotd','padd','mediad'))

    def test_published48_vector_and_accepted_predecessors_are_exact(self):
        self.assertEqual(C.VECTOR_48,{'robotd':'e5ff7fb429fd0dfb762eb4da1bcc5a26b48b6d2dfdae4bb4904213e37e022ed0',
            'padd':'dc1c7043a108964583fc09a11e3d6f87a25e259c346f7ce9154e77500a0881ec',
            'mediad':'0417c8c2dc5a63dd2e1c2a65d652f31609c232abab95d50e4acbd1faab0f742b'})
        self.assertEqual(C.SUPPORTED_PADD_SHA256,('85fc8051df2ce496abf32bbb5eba3c94c44d875365a8f33a2f53f90facba90db',
                                                  'dc1c7043a108964583fc09a11e3d6f87a25e259c346f7ce9154e77500a0881ec'))
        self.assertEqual(C.SUPPORTED_MEDIAD_SHA256,('0417c8c2dc5a63dd2e1c2a65d652f31609c232abab95d50e4acbd1faab0f742b',))
        self.assertIn(C.VECTOR_48['robotd'],legacy.N.SUPPORTED_SHA256)
        self.assertEqual(legacy.N.PREDECESSOR_IPC_API[C.VECTOR_48['robotd']],43)
        # .48 是直接升级的前一版，.47 仍然要先恢复
        vectors=C.vectors()
        self.assertTrue(vectors[C.VECTOR_48['robotd']]['direct']);self.assertFalse(vectors[C.LEGACY_ROBOTD_SHA256]['direct'])
        self.assertEqual({v['layout'] for k,v in vectors.items() if k!=C.ROBOTD_SHA256},{1})

    def test_component_table_declares_every_field_for_the_next_step(self):
        fields={'name','path','pin','mode','uid','gid','service','user','unit','sysusers','enable','absent_ok','health'}
        for component in C.COMPONENTS:
            self.assertEqual(set(component),fields)
            self.assertEqual((component['mode'],component['uid'],component['gid']),(0o755,0,0))
        self.assertEqual([c['path'] for c in C.COMPONENTS],[C.ROBOTD,C.PADD,C.MEDIAD])
        self.assertEqual(C.BundleTransaction.paths(None)[:3],(C.ROBOTD,C.PADD,C.MEDIAD))
        self.assertEqual(C.BundleTransaction.paths(None,1),(C.ROBOTD,C.PADD,*C.UNITS,C.VOICE_GUARD,C.COMPAT))
        self.assertIn('zzzz-replica-netpad.conf',C.KNOWN_OVERRIDES['padd'])

    def test_frozen_identities_match_the_actual_release_artifacts(self):
        self.assertEqual((C.ROBOTD_SHA256,C.ROBOTD_SIZE,C.ROBOTD_SOURCE),
            ('659436e21fb386275b35ebf9649a1f061be793b0af7b15b9c619e5933b9c5f35',8493392,'4334c5332c5bdfa77a4e8642c4c89d8cb4d86fd8'))
        self.assertEqual((C.PADD_SHA256,C.PADD_SIZE,C.PADD_SOURCE),
            ('b125c9faab6b0f5784a76a466e7042a33101e2c62c950b51235a6fa254bee7ce',4891592,'4334c5332c5bdfa77a4e8642c4c89d8cb4d86fd8'))
        self.assertEqual((C.MEDIAD_SHA256,C.MEDIAD_SIZE,C.MEDIAD_SOURCE),
            ('d0f19e99f443f01ea1553c6a3877d59481db4cd2b65bf83d865fc7419fa3165f',12163992,'4334c5332c5bdfa77a4e8642c4c89d8cb4d86fd8'))
        for root in (Path('F:/chengshenzhilu/Robot/Microduck'),Path('/mnt/f/chengshenzhilu/Robot/Microduck')):
            folder=root/'artifacts/runtime-0211-laser-auto-20261130/arm64-4334c533'
            if folder.is_dir():break
        else:self.skipTest('frozen 0211 release artifacts not present')
        robot,pad,media=((folder/name).read_bytes() for name in ('robotd','padd-feetech','mediad'))
        manifest=C.bundle_manifest('2026.12.2',robot,pad,media)
        C.validate_bundle(robot,pad,manifest,'2026.12.2',media)
        legacy.N.validate_payload(robot,legacy.N.native_manifest('2026.12.2',robot),'2026.12.2')
        for name,value in manifest['components'].items():self.assertEqual(value['source_revision'],'4334c5332c5bdfa77a4e8642c4c89d8cb4d86fd8',name)
        with self.assertRaises(ValueError):C.validate_bundle(robot,media,manifest,'2026.12.2',pad)

    def test_published_fixture_is_the_exact_released_module(self):
        # Windows 检出可能把换行改成 CRLF：按 LF 算摘要，和发布包里的那份逐字节对照
        self.assertEqual(SHA(PUBLISHED_SOURCE.read_bytes().replace(b'\r\n',b'\n')),
                         '08788373ac7b253d4b32503aef16e5f13f38862f61bdc125a5af00d59833b060')

    def test_restore_first_reason_points_to_exact_documented_ui_procedure(self):
        document=Path(__file__).resolve().parents[3]/'docs/native-update-20261104.md'
        self.assertTrue(document.is_file())
        self.assertIn('docs/native-update-20261104.md',C.PREDECESSOR_PROCEDURE)
        self.assertIn('恢复旧配套驱动',C.PREDECESSOR_PROCEDURE)
        self.assertIn('**恢复旧配套驱动**',document.read_text(encoding='utf-8'))


def frozen_pins():
    """测试用的审核身份：替身二进制，不依赖待冻结块里的占位值。"""
    return dict(ROBOTD_SHA256=SHA(legacy.NEW),ROBOTD_SIZE=len(legacy.NEW),ROBOTD_SOURCE='b'*40,
        PADD_SHA256=SHA(NEW_PAD),PADD_SIZE=len(NEW_PAD),PADD_SOURCE='a'*40,
        MEDIAD_SHA256=SHA(NEW_MEDIA),MEDIAD_SIZE=len(NEW_MEDIA),MEDIAD_SOURCE='c'*40,
        SUPPORTED_PADD_SHA256=(SHA(OLD_PAD),SHA(PAD48)),SUPPORTED_MEDIAD_SHA256=(SHA(MEDIA),),
        VECTOR_48={'robotd':SHA(C48),'padd':SHA(PAD48),'mediad':SHA(MEDIA)})


class BundleManifest(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(C,'controller companion module must exist')
        patch=mock.patch.multiple(C,**frozen_pins())
        patch.start();self.addCleanup(patch.stop)

    def test_distinct_manifest_binds_all_three_binaries_and_all_fixed_unit_bytes(self):
        manifest=C.bundle_manifest('2026.10.31',legacy.NEW,NEW_PAD,NEW_MEDIA)
        self.assertEqual(manifest['schema'],'microduck-controller-payload/1')
        self.assertEqual(set(manifest['components']),{'robotd','padd','mediad'})
        self.assertEqual(manifest['components']['padd']['sha256'],SHA(NEW_PAD))
        self.assertEqual(manifest['components']['mediad']['sha256'],SHA(NEW_MEDIA))
        self.assertEqual(manifest['components']['mediad']['supported_installed_sha256'],[SHA(MEDIA)])
        self.assertEqual(manifest['components']['robotd']['ipc_api'],62)
        self.assertEqual(set(manifest['units']),set(C.UNITS))
        self.assertEqual(C.pending_pins(),[])
        C.validate_bundle(legacy.NEW,NEW_PAD,manifest,'2026.10.31',NEW_MEDIA)

    def test_unknown_pins_wrong_bytes_partial_or_altered_manifest_refuse(self):
        manifest=C.bundle_manifest('2026.10.31',legacy.NEW,NEW_PAD,NEW_MEDIA)
        for robot,pad,media,body,version in ((legacy.OLD,NEW_PAD,NEW_MEDIA,manifest,'2026.10.31'),
            (legacy.NEW,OLD_PAD,NEW_MEDIA,manifest,'2026.10.31'),(legacy.NEW,NEW_PAD,MEDIA,manifest,'2026.10.31'),
            (legacy.NEW,NEW_PAD,None,manifest,'2026.10.31'),
            (legacy.NEW,NEW_PAD,NEW_MEDIA,{**manifest,'extra':True},'2026.10.31'),
            (legacy.NEW,NEW_PAD,NEW_MEDIA,manifest,'2026.11.1')):
            with self.assertRaises(ValueError):C.validate_bundle(robot,pad,body,version,media)
        for name in ('PADD_SHA256','MEDIAD_SHA256'):
            with self.subTest(pin=name),mock.patch.object(C,name,None),self.assertRaises(ValueError):
                C.validate_bundle(legacy.NEW,NEW_PAD,manifest,'2026.10.31',NEW_MEDIA)
        for name,value in (('MEDIAD_SHA256','0'*64),('MEDIAD_SIZE',0),('ROBOTD_SOURCE','0'*40)):
            with self.subTest(pending=name),mock.patch.object(C,name,value),self.assertRaisesRegex(ValueError,'待冻结'):
                C.validate_bundle(legacy.NEW,NEW_PAD,manifest,'2026.10.31',NEW_MEDIA)

    def test_units_add_state_group_network_and_external_legacy_voice_guard(self):
        all_units=b'\n'.join(C.UNITS.values()).decode()
        self.assertIn('StateDirectory=padd',all_units)
        self.assertIn('SupplementaryGroups=robot',all_units)
        self.assertIn('AF_NETLINK',all_units)
        self.assertIn('ExecStartPre=/usr/bin/python3 -I '+C.VOICE_GUARD,all_units)
        self.assertNotIn('ExecStart=',all_units)


class VoiceCompatibility(unittest.TestCase):
    def test_external_gate_permission_error_is_not_a_missing_marker(self):
        namespace={'__name__':'fixture_voice_guard'}
        exec(compile(C.VOICE_GUARD_PROGRAM,'external-voice-guard.py','exec'),namespace)
        with mock.patch.object(os,'lstat',side_effect=PermissionError('fixture EACCES')),mock.patch.object(Path,'lstat',side_effect=PermissionError('fixture EACCES')):
            self.assertEqual(namespace['guard']('/unreadable-fixture'),1)

    def test_legacy_suite_is_denied_until_explicit_component_restore(self):
        self.assertIsNotNone(C,'controller companion module must exist')
        old={'files':{'duck-echo/duck_echo.py':'a'*64}}
        modern={'contracts':{'padd_mapping':1},'files':{
            'duck-echo/duck_echo.py':'a'*64,'duck-echo/pad_mapping.py':'b'*64}}
        files={'duck-echo/duck_echo.py':b'echo','duck-echo/pad_mapping.py':b'reader'}
        modern['files']={name:SHA(data) for name,data in files.items()}
        self.assertFalse(C.compatible_suite(old,files))
        self.assertTrue(C.compatible_suite(modern,files))
        self.assertFalse(C.compatible_suite({**modern,'contracts':{'padd_mapping':True}},files))
        self.assertFalse(C.compatible_suite(modern,{**files,'duck-echo/duck_echo.py':b'changed'}))

    @unittest.skipUnless(os.name=='posix','requires real POSIX current symlink')
    def test_actual_external_gate_blocks_downgrade_and_survives_release_switch(self):
        self.assertIsNotNone(C)
        namespace={'__name__':'fixture_voice_guard'}
        exec(compile(C.VOICE_GUARD_PROGRAM,'external-voice-guard.py','exec'),namespace)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            marker=root/C.COMPAT.lstrip('/');marker.parent.mkdir(parents=True)
            old=root/'opt/microduck/software/releases/2026.10.27'
            new=old.with_name('2026.10.31')
            for release in (old,new):release.mkdir(parents=True)
            current=old.parent.parent/'current';current.symlink_to('releases/2026.10.27')
            (old/'suite-version.json').write_text(json.dumps({'version':'2026.10.27','files':{}}))
            self.assertEqual(namespace['guard'](temporary),0)
            marker.write_text(json.dumps({'schema':'microduck-controller-compat/1','required':True}))
            self.assertEqual(namespace['guard'](temporary),1)
            files={name:name.encode() for name in C.VOICE_FILES}
            for name,data in files.items():
                path=new/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            (new/'suite-version.json').write_text(json.dumps({'version':'2026.10.31','contracts':{'padd_mapping':1},
                'files':{name:SHA(data) for name,data in files.items()}}))
            current.unlink();current.symlink_to('releases/2026.10.31')
            self.assertEqual(namespace['guard'](temporary),0)
            current.unlink();current.symlink_to('releases/2026.10.27')
            self.assertEqual(namespace['guard'](temporary),1)
            marker.unlink()
            self.assertEqual(namespace['guard'](temporary),0)

    @unittest.skipUnless(os.name=='posix' and hasattr(os,'geteuid') and os.geteuid()==0,'requires isolated root/nobody POSIX child')
    def test_external_gate_is_traversable_by_actual_unprivileged_service_uid(self):
        import subprocess,sys
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);root.chmod(0o755)
            marker=root/C.COMPAT.lstrip('/');marker.parent.mkdir(parents=True);marker.write_bytes(C.COMPAT_BYTES)
            new=root/'opt/microduck/software/releases/2026.10.31';new.mkdir(parents=True)
            files={name:name.encode() for name in C.VOICE_FILES}
            for name,data in files.items():
                path=new/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            metadata={'contracts':{'padd_mapping':1},'files':{n:SHA(b) for n,b in files.items()}}
            suite=new/'suite-version.json';suite.write_text(json.dumps(metadata))
            (new.parent.parent/'current').symlink_to('releases/2026.10.31')
            program=root/'voice-guard.py';program.write_bytes(C.VOICE_GUARD_PROGRAM)
            def unprivileged():os.setgroups([]);os.setgid(65534);os.setuid(65534)
            command=['/usr/bin/python3','-I','-c','import runpy,sys;raise SystemExit(runpy.run_path(sys.argv[1])["guard"](sys.argv[2]))',str(program),temporary]
            self.assertEqual(subprocess.run(command,preexec_fn=unprivileged,capture_output=True).returncode,0)
            marker.parent.chmod(0o700)
            self.assertEqual(subprocess.run(command,preexec_fn=unprivileged,capture_output=True).returncode,1)
            marker.parent.chmod(0o755)
            suite.write_text(json.dumps({'files':{}}))
            self.assertEqual(subprocess.run(command,preexec_fn=unprivileged,capture_output=True).returncode,1)


class BundleWorld(legacy.NativeWorld):
    def __init__(self,root):
        super().__init__(root)
        self.units.update({'microduck-studio':'active','mediad':'active'})
        self.generations={'padd':20,'duck-echo':30,'microduck-studio':40,'mediad':50}
        self.fail_service=None
        self.padd_dropins=['/etc/systemd/system/padd.service.d/zzzz-r17-0151.conf']
        self.pad_args=[C.PADD,'--socket','/run/robotd.sock','--config',legacy.H.IMU_CONFIG,
                       '--max-head','2.5','--input-settings','/etc/robot/feetech-ft5/pad-settings.json']
        path=self.path(C.PADD);path.write_bytes(OLD_PAD);path.chmod(0o755)
        self.path('/etc/group').write_text('root:x:0:\nrobot:x:1001:padd,radxa\n')
        self.path('/etc/passwd').write_text('root:x:0:0::/root:/bin/sh\npadd:x:999:1001::/:/bin/false\nradxa:x:1000:1000::/:/bin/sh\n')
        with self.path('/etc/passwd').open('a') as source:source.write('mediad:x:998:998::/:/bin/false\n')
        for unit in self.generations:self.publish_controller(unit)

    def publish_controller(self,unit):
        pid=self.generations[unit];folder=self.path('/proc/'+str(pid));folder.mkdir(parents=True,exist_ok=True)
        target=C.PADD if unit=='padd' else '/opt/robot/feetech-ft5-r5/mediad' if unit=='mediad' else '/usr/bin/python3'
        binary=self.path(target);binary.parent.mkdir(parents=True,exist_ok=True)
        if not binary.exists():binary.write_bytes(MEDIA if unit=='mediad' else b'fixture python')
        if (folder/'exe').exists():(folder/'exe').unlink()
        os.link(binary,folder/'exe')
        args=(self.pad_args if unit=='padd' else [target,'/opt/microduck/software/current/duck-echo/duck_echo.py','daemon','--control-socket','/run/duck-echo/control.sock']
              if unit=='duck-echo' else [target,'-I','run.py','--listen','0.0.0.0:8000','--state-dir','/var/lib/microduck-studio','--log-dir','/var/log/microduck-studio']
              if unit=='microduck-studio' else [target])
        if unit=='microduck-studio':
            cwd=folder/'cwd'
            if not cwd.is_symlink():cwd.symlink_to(self.path('/opt/microduck/software/releases/2026.10.28/studio'),target_is_directory=True)
        (folder/'cmdline').write_bytes(b'\0'.join(a.encode() for a in args)+b'\0')
        (folder/'stat').write_text(str(pid)+' ('+unit+') S '+' '.join(['0']*18+[str(pid)]))
        owned='/etc/systemd/system/'+unit+'.service.d/'+C.DROPIN
        groups='1001' if unit=='padd' or self.path(owned).exists() else '1000'
        uid=999 if unit=='padd' else 998 if unit=='mediad' else 1000
        (folder/'status').write_text(f'Uid:\t{uid}\t{uid}\t{uid}\t{uid}\nGroups:\t{groups}\n')
        if unit=='padd':
            runtime=self.path('/run/padd/mapping-state.json');runtime.parent.mkdir(parents=True,exist_ok=True)
            # RuntimeDirectoryPreserve may retain new state after restoring old
            # padd, which never publishes this file. Do not let the fixture
            # accidentally make old padd implement the new protocol.
            if binary.read_bytes() in (NEW_PAD,PAD48):
                runtime.write_text(json.dumps({'version':1,'pid':pid,'output_blocked':False,'device':None,'profile':None}));runtime.chmod(0o640)

    def show(self,unit,props):
        raw=super().show(unit,props)
        if unit not in getattr(self,'generations',{}):return raw
        values=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
        pid=self.generations[unit];active=self.units[unit]=='active'
        values.update(LoadState='loaded',ActiveState=self.units[unit],SubState='running' if active else 'dead',
            MainPID=str(pid if active else 0),InvocationID='controller-'+str(pid),ExecMainStartTimestampMonotonic=str(pid),
            FragmentPath='/etc/systemd/system/'+unit+'.service',DropInPaths='',StateDirectory='',SupplementaryGroups='',
            RestrictAddressFamilies='AF_UNIX AF_INET AF_INET6')
        if unit=='padd':
            values['ExecStart']='{ path='+C.PADD+' ; argv[]='+' '.join(self.pad_args)+' ; ignore_errors=no ; }'
            values['User']='padd';values['Group']='robot';values['SupplementaryGroups']='input robot'
            values['DropInPaths']=' '.join(self.padd_dropins)
        else:values['User']='mediad' if unit=='mediad' else 'radxa'
        owned='/etc/systemd/system/'+unit+'.service.d/'+C.DROPIN
        if self.path(owned).exists():
            values['DropInPaths']+=' '+owned
            if unit=='padd':values['StateDirectory']='padd'
            if unit in ('duck-echo','microduck-studio'):values['SupplementaryGroups']='robot'
            if unit=='mediad':values['RestrictAddressFamilies']+=' AF_NETLINK'
        return '\n'.join(key+'='+value for key,value in values.items())

    def run(self,argv):
        if len(argv)==3 and argv[:2] in (['systemctl','stop'],['systemctl','start']) and argv[2] in getattr(self,'generations',{}):
            unit=argv[2];self.calls.append(argv)
            if argv[1]=='stop':self.units[unit]='inactive';return 0,'',''
            if self.fail_service==unit:self.fail_service=None;return 1,'','injected service start failure'
            self.generations[unit]+=100;self.units[unit]='active';self.publish_controller(unit);return 0,'',''
        return super().run(argv)


class BundleTransaction(unittest.TestCase):
    def fresh(self,bus):
        legacy.NativeTest.fresh(self,bus);bus['homed']=False
    def socket(self,path,payload):
        if payload.get('op')=='native-recovery-readiness':
            intent=json.loads(self.w.path(C.PREPARED).read_text(encoding='utf-8'))
            self.assertEqual(payload,{'op':'native-recovery-readiness','transaction_id':intent['transaction_id']})
            return {'ready':True}
        return legacy.NativeTest.socket(self,path,payload)

    def setUp(self):
        self.assertIsNotNone(C)
        with mock.patch.object(legacy,'NativeWorld',BundleWorld):legacy.NativeTest.setUp(self)
        patch=mock.patch.multiple(C,**frozen_pins())
        patch.start();self.addCleanup(patch.stop)
        predecessor=mock.patch.object(C,'LEGACY_ROBOTD_SHA256',SHA(legacy.PUBLISHED),create=True)
        predecessor.start();self.addCleanup(predecessor.stop)
        self.w.path(legacy.TARGET).write_bytes(legacy.NEW);self.w.publish_process()
        self.publish_new_payload()
        for unit in self.w.generations:
            path=self.w.path('/etc/systemd/system/'+unit+'.service');path.parent.mkdir(parents=True,exist_ok=True);path.write_text('[Service]\n')
        path=self.w.path('/etc/systemd/system/padd.service.d/zzzz-r17-0151.conf');path.parent.mkdir(parents=True,exist_ok=True);path.write_text('[Service]\n')
        self.assertTrue(hasattr(C,'handle'),'bundle transaction must exist')
        probe=mock.patch.object(C,'mapping_status',return_value={'ok':True,'version':1,'status':{'output_blocked':False}},create=True)
        probe.start();self.addCleanup(probe.stop)
        for name,value in (('media_hello',3),('media_signaling',True)):
            media=mock.patch.object(C,name,return_value=value);media.start();self.addCleanup(media.stop)

    def publish_new_payload(self):
        directory=self.release+'/studio/deploy/native/'
        self.w.path(directory+'robotd').write_bytes(legacy.NEW)
        self.w.path(directory+'manifest.json').write_text(json.dumps(legacy.N.native_manifest('2026.10.28',legacy.NEW)))
        self.w.path(directory+'padd').write_bytes(NEW_PAD)
        self.w.path(directory+'mediad').write_bytes(NEW_MEDIA)
        self.w.path(directory+'controller-manifest.json').write_text(json.dumps(C.bundle_manifest('2026.10.28',legacy.NEW,NEW_PAD,NEW_MEDIA)))

    def update(self,action='install',module=None):
        self.op=legacy.H.Op(self.ctx,'robotd-update')
        return (module or C).handle(legacy.H,self.op,{'by':'Studio','action':action,**({'confirmed':True} if action!='status' else {})},self.release,legacy.N)

    def journal(self):return json.loads(self.w.path(C.JOURNAL).read_text(encoding='utf-8'))

    def final(self):
        """journal 还在就读它；以 restored 结束、已归档删除的，读最近写下的那份归档。"""
        if self.w.path(C.JOURNAL).exists():return self.journal()
        archives=sorted(self.w.path(C.STATE).glob('*/journal.json'),key=lambda p:p.stat().st_mtime_ns)
        return json.loads(archives[-1].read_text(encoding='utf-8'))

    def archived(self,transaction_id):
        """用户主动恢复完成后 journal 被归档进事务目录、原位置删掉：读归档的那份。"""
        self.assertFalse(self.w.path(C.JOURNAL).exists(),'恢复完成后 journal 应已归档并删除')
        return json.loads(self.w.path(C.STATE+'/'+transaction_id+'/journal.json').read_text(encoding='utf-8'))

    def assert_restored_and_retired(self,transaction_id):
        record=self.archived(transaction_id)
        self.assertEqual(record['phase'],'restored');self.assertFalse(record['active'])
        self.assertFalse(record['restore_pending'] or record['cleanup_pending'])
        return record

    def old_terminal(self,target,start,phase='completed',restore_origin=True):
        """用 2026.12.1 发布的代码原样装一套前一版（.47 或 .48），得到它真实写出的第 1 种布局记录。"""
        self.w.path(legacy.TARGET).write_bytes(start);self.w.publish_process()
        directory=self.release+'/studio/deploy/native/'
        build,ipc,info=(('replica-imu-verify-control.48',43,legacy.DEPLOYMENT48) if target==C48 else
                        ('0791fcd-feetech-qinmo-control.47',42,DEPLOYMENT47))
        with mock.patch.multiple(legacy.N,REVIEWED_SHA256=SHA(target),REVIEWED_SIZE=len(target),
                BUILD=build,IPC_API=ipc,DEPLOYMENT_INFO=info),mock.patch.multiple(OLD_C,
                ROBOTD_SHA256=SHA(target),ROBOTD_SIZE=len(target),ROBOTD_BUILD=build,
                PADD_SHA256=SHA(PAD48),PADD_SIZE=len(PAD48),PADD_SOURCE='a'*40,SUPPORTED_PADD_SHA256=(SHA(OLD_PAD),),
                MEDIAD_SHA256=SHA(MEDIA),LEGACY_ROBOTD_SHA256=SHA(legacy.PUBLISHED),
                mapping_status=mock.Mock(return_value={'ok':True,'version':1,'status':{'output_blocked':False}})):
            self.w.path(directory+'robotd').write_bytes(target)
            self.w.path(directory+'manifest.json').write_text(json.dumps(legacy.N.native_manifest('2026.10.28',target)))
            self.w.path(directory+'padd').write_bytes(PAD48)
            self.w.path(directory+'controller-manifest.json').write_text(json.dumps(OLD_C.bundle_manifest('2026.10.28',target,PAD48)))
            self.assertEqual(self.update(module=OLD_C),0)
            if phase=='restored':
                if restore_origin:self.assertEqual(self.update('restore',module=OLD_C),0)
                else:
                    # The actual published .47 updater predates restore-origin
                    # publication. Keep its terminal fixture byte schema faithful.
                    with mock.patch.object(OLD_C.BundleTransaction,'begin_restore',return_value=None):
                        self.assertEqual(self.update('restore',module=OLD_C),0)
        self.publish_new_payload()
        record=self.journal()
        self.assertNotIn('layout',record)
        self.assertNotIn(C.MEDIAD,[row['path'] for row in record['records']])
        return record,self.w.path(C.JOURNAL).read_bytes()

    def published_terminal(self,phase='completed'):
        # The old .47 journal, written by the actual published code from the
        # same service bytes; no fabricated backups or safety state.
        return self.old_terminal(legacy.PUBLISHED,legacy.PUBLISHED,phase,restore_origin=False)

    def test_published47_completed_is_read_only_and_requires_explicit_restore(self):
        record,raw=self.published_terminal()
        def lifecycle():return [c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'],['systemctl','daemon-reload'])]
        calls=lifecycle()
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertFalse(detail['bundle_current']);self.assertTrue(detail['restorable'])
        self.assertIs(detail['direct_upgrade'],False)
        self.assertIn('docs/native-update-20261104.md',detail['reason'])
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        self.assertEqual(lifecycle(),calls)
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertEqual(error.exception.result,'controller_predecessor_restore_required')
        self.assertIn('.47',str(error.exception))
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        self.assertEqual(lifecycle(),calls)
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),legacy.PUBLISHED)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)
        self.assert_restored_and_retired(record['transaction_id'])

    def test_published47_restored_history_is_archived_before_new_bundle_install(self):
        record,raw=self.published_terminal('restored')
        self.assertEqual(self.update('status'),0)
        self.assertFalse(self.ctx.stdout.lines()[-1]['detail']['restorable'])
        self.assertEqual(self.update(),0)
        history=C.STATE+'/'+record['transaction_id']+'/journal.json'
        self.assertEqual(self.w.path(history).read_bytes(),raw)
        self.assertNotEqual(self.journal()['transaction_id'],record['transaction_id'])
        self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),legacy.NEW)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),NEW_MEDIA)
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),legacy.PUBLISHED)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)

    def test_published47_unfinished_record_requires_original_signed_updater(self):
        record,_=self.published_terminal()
        for fields in ({'active':True},{'restore_pending':True},{'cleanup_pending':True},{'phase':'recovery_required'}):
            with self.subTest(fields=fields):
                raw=json.dumps({**record,**fields}).encode();self.w.path(C.JOURNAL).write_bytes(raw)
                calls=list(self.w.calls)
                for action in ('status','install','recover','restore'):
                    with self.assertRaises(legacy.H.Stop) as error:self.update(action)
                    self.assertEqual(error.exception.result,'controller_recovery_required')
                    self.assertIn('.47',str(error.exception))
                self.assertEqual(self.w.calls,calls);self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)

    def test_published47_remaining_exclusions_require_original_signed_updater(self):
        _,raw=self.published_terminal()
        transaction=legacy.N.Transaction(legacy.H,self.op,self.release)
        for marker in (legacy.N.ACTIVE,legacy.N.RESTORE_PERMIT,legacy.GUARD,*transaction.controller_guard_paths()):
            with self.subTest(marker=marker):
                path=self.w.path(marker);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'preserve')
                calls=list(self.w.calls)
                with self.assertRaises(legacy.H.Stop) as error:self.update('restore')
                self.assertEqual(error.exception.result,'controller_recovery_required')
                self.assertEqual(self.w.calls,calls);self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
                self.assertEqual(path.read_bytes(),b'preserve');path.unlink()

    def test_owned_published47_restore_interruption_can_recover_with_new_updater(self):
        record,_=self.published_terminal()
        original=C.BundleTransaction.write
        def cut(transaction,path,data,*args,**kwargs):
            result=original(transaction,path,data,*args,**kwargs)
            if path==C.JOURNAL and json.loads(data).get('phase')=='recovery_required':raise legacy.PowerCut()
            return result
        with mock.patch.object(C.BundleTransaction,'write',cut),self.assertRaises(legacy.PowerCut):self.update('restore')
        self.assertEqual(self.update('recover'),0)
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),legacy.PUBLISHED)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())

    def test_current_restore_cut_before_protected_commit_can_recover(self):
        self.assertEqual(self.update(),0)
        transaction_id=self.journal()['transaction_id']
        original=C.BundleTransaction.write
        def cut(transaction,path,data,*args,**kwargs):
            result=original(transaction,path,data,*args,**kwargs)
            if path==C.JOURNAL:
                record=json.loads(data)
                if record.get('phase')=='restored' and record.get('active') is True:raise legacy.PowerCut()
            return result
        with mock.patch.object(C.BundleTransaction,'write',cut),self.assertRaises(legacy.PowerCut):self.update('restore')
        self.assertEqual(self.update('recover'),0)
        self.assert_restored_and_retired(transaction_id)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)

    def test_retire_power_cut_keeps_terminal_record_and_next_call_finishes_it(self):
        self.assertEqual(self.update(),0)
        transaction_id=self.journal()['transaction_id']
        remove=legacy.H.remove
        def cut(ctx,path):
            if path==C.JOURNAL:raise legacy.PowerCut()
            return remove(ctx,path)
        with mock.patch.object(legacy.H,'remove',cut),self.assertRaises(legacy.PowerCut):self.update('restore')
        self.assertEqual(self.journal()['phase'],'restored');self.assertFalse(self.journal()['active'])
        self.assertTrue(self.w.path(C.STATE+'/'+transaction_id+'/journal.json').exists())
        calls=[c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])]
        self.assertEqual(self.update('recover'),0)
        self.assert_restored_and_retired(transaction_id)
        self.assertEqual([c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])],calls)

    def test_owned_published47_restore_needs_exact_immutable_terminal_origin(self):
        record,raw=self.published_terminal()
        origin=C.STATE+'/'+record['transaction_id']+'/restore-origin.json'
        self.w.path(origin).write_bytes(raw)
        marked={**record,'phase':'restoring','active':True,'running_verified':False,
                'restore_origin_sha256':SHA(raw),'restore_updater_sha256':C.ROBOTD_SHA256}
        unfinished=json.dumps({**record,'phase':'recovery_required','active':True}).encode()
        for fields,body in (({'restore_origin_sha256':'a'*64},raw),
                            ({'restore_updater_sha256':SHA(legacy.PUBLISHED)},raw),
                            ({'restore_origin_sha256':SHA(unfinished)},unfinished),
                            ({'profile_sha256':'b'*64},raw)):
            with self.subTest(fields=fields):
                self.w.path(origin).write_bytes(body)
                self.w.path(C.JOURNAL).write_text(json.dumps({**marked,**fields}))
                calls=list(self.w.calls)
                with self.assertRaises(legacy.H.Stop):self.update('recover')
                self.assertEqual(self.w.calls,calls)

    def test_owned_published47_restore_never_overwrites_foreign_protected_baseline(self):
        self.published_terminal()
        original=C.BundleTransaction.write
        def cut(transaction,path,data,*args,**kwargs):
            result=original(transaction,path,data,*args,**kwargs)
            if path==C.JOURNAL and json.loads(data).get('phase')=='restoring':raise legacy.PowerCut()
            return result
        with mock.patch.object(C.BundleTransaction,'write',cut),self.assertRaises(legacy.PowerCut):self.update('restore')
        foreign=b'{"robotd":{"MainPID":"999"},"padd":{}}'
        self.w.path(legacy.N.PROTECTED).write_bytes(foreign)
        self.assertEqual(self.update('recover'),5)
        self.assertEqual(self.w.path(legacy.N.PROTECTED).read_bytes(),foreign)
        self.assertTrue(self.journal()['active'])

    def test_owned_published47_restore_write_and_cleanup_boundaries_recover(self):
        self.assert_owned_restore_boundaries(published=True)

    def test_current_restore_write_and_cleanup_boundaries_recover(self):
        self.assert_owned_restore_boundaries(published=False)

    def assert_owned_restore_boundaries(self,published):
        guards=legacy.N.Transaction(legacy.H,self.op,self.release).controller_guard_paths()
        boundaries=[('origin',None),('journal',('restoring',True)),('journal',('recovery_required',True)),
                    ('journal',('restored',True)),('journal',('restored',False))]
        boundaries += [('write',path) for path in (legacy.N.ACTIVE,legacy.GUARD,legacy.N.RESTORE_PERMIT,
                       legacy.N.PROTECTED,C.ROBOTD,C.PADD,*(() if published else (C.MEDIAD,)))]
        boundaries += [('remove',path) for path in (*C.UNITS,C.VOICE_GUARD,C.COMPAT,C.RUNTIME,
                       legacy.GUARD,legacy.N.ACTIVE,*guards,legacy.N.RESTORE_PERMIT)]
        for kind,boundary in boundaries:
            fixture=BundleTransaction();fixture.setUp()
            try:
                with self.subTest(kind=kind,boundary=boundary):
                    if published:record,_=fixture.published_terminal()
                    else:
                        self.assertEqual(fixture.update(),0)
                        record=fixture.journal()
                    origin=C.STATE+'/'+record['transaction_id']+'/restore-origin.json'
                    write=C.BundleTransaction.write;remove=legacy.H.remove
                    def cut_write(transaction,path,data,*args,**kwargs):
                        result=write(transaction,path,data,*args,**kwargs)
                        cut=(kind=='origin' and path==origin) or (kind=='write' and path==boundary)
                        if kind=='journal' and path==C.JOURNAL:
                            value=json.loads(data);cut=(value.get('phase'),value.get('active'))==boundary
                        if cut:raise legacy.PowerCut()
                        return result
                    def cut_remove(ctx,path):
                        existed=os.path.lexists(ctx.p(path));result=remove(ctx,path)
                        if kind=='remove' and path==boundary and existed:raise legacy.PowerCut()
                        return result
                    with mock.patch.object(C.BundleTransaction,'write',cut_write),mock.patch.object(legacy.H,'remove',cut_remove),self.assertRaises(legacy.PowerCut):
                        fixture.update('restore')
                    self.assertEqual(fixture.update('restore' if kind=='origin' else 'recover'),0)
                    fixture.assert_restored_and_retired(record['transaction_id'])
                    self.assertEqual(fixture.w.path(C.ROBOTD).read_bytes(),legacy.PUBLISHED if published else legacy.NEW)
                    self.assertEqual(fixture.w.path(C.PADD).read_bytes(),OLD_PAD)
                    self.assertEqual(fixture.w.path(C.MEDIAD).read_bytes(),MEDIA)
                    self.assertFalse(fixture.w.path(legacy.N.ACTIVE).exists())
                    self.assertFalse(any(fixture.w.path(path).exists() for path in (*C.UNITS,C.VOICE_GUARD,C.COMPAT,*guards)))
            finally:fixture.doCleanups()

    def test_published47_completed_vector_tamper_never_mutates(self):
        _,raw=self.published_terminal();self.w.path(C.ROBOTD).write_bytes(legacy.OLD)
        calls=list(self.w.calls)
        for action in ('status','install','restore'):
            with self.assertRaises(legacy.H.Stop):self.update(action)
        self.assertEqual(self.w.calls,calls);self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)

    def test_published47_cannot_claim_future_or_arbitrary_original_robotd(self):
        record,_=self.published_terminal()
        record['old_sha256']=record['records'][0]['sha256']=SHA(legacy.NEW)
        self.w.path(C.STATE+'/'+record['transaction_id']+'/component-0').write_bytes(legacy.NEW)
        raw=json.dumps(record).encode();self.w.path(C.JOURNAL).write_bytes(raw)
        calls=list(self.w.calls)
        with self.assertRaises(legacy.H.Stop):self.update('status')
        self.assertEqual(self.w.calls,calls);self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)

    def test_published47_archive_power_loss_keeps_old_record_and_retry(self):
        record,raw=self.published_terminal('restored')
        history=C.STATE+'/'+record['transaction_id']+'/journal.json'
        original=C.BundleTransaction.write
        def cut(transaction,path,*args,**kwargs):
            result=original(transaction,path,*args,**kwargs)
            if path==history:raise legacy.PowerCut()
            return result
        with mock.patch.object(C.BundleTransaction,'write',cut),self.assertRaises(legacy.PowerCut):self.update()
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        self.assertEqual(self.w.path(history).read_bytes(),raw)
        self.assertEqual(self.update(),0)

    def test_published47_foreign_archive_is_never_overwritten(self):
        record,raw=self.published_terminal('restored')
        history=C.STATE+'/'+record['transaction_id']+'/journal.json';self.w.path(history).write_bytes(b'foreign')
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertEqual(self.w.path(history).read_bytes(),b'foreign')
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)

    def test_published47_existing_archive_must_sync_before_new_intent(self):
        record,raw=self.published_terminal('restored')
        directory=C.STATE+'/'+record['transaction_id'];self.w.path(directory+'/journal.json').write_bytes(raw)
        original=legacy.N.Transaction.sync_dir
        def fail(transaction,path):
            if path==directory:raise OSError('archive directory sync failure')
            return original(transaction,path)
        with mock.patch.object(legacy.N.Transaction,'sync_dir',fail),self.assertRaises(OSError):self.update()
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        self.assertFalse(self.w.path(C.PREPARED).exists());self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())

    def test_new_prepared_intent_after_archived47_restored_record_can_recover(self):
        self.assert_archived47_prepared_recovery(C.PREPARED)

    def test_new_active_publication_after_archived47_restored_record_can_recover(self):
        self.assert_archived47_prepared_recovery(legacy.N.ACTIVE)

    def assert_archived47_prepared_recovery(self,boundary):
        record,raw=self.published_terminal('restored')
        original=C.BundleTransaction.write
        def cut(transaction,path,*args,**kwargs):
            result=original(transaction,path,*args,**kwargs)
            if path==boundary:raise legacy.PowerCut()
            return result
        with mock.patch.object(C.BundleTransaction,'write',cut),self.assertRaises(legacy.PowerCut):self.update()
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        self.assertEqual(self.update('recover'),0)
        self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),legacy.PUBLISHED)

    def test_robotd_current_still_installs_padd_and_owned_units_then_explicitly_restores(self):
        self.assertEqual(self.update(),0)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),NEW_PAD)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),NEW_MEDIA)
        self.assertEqual(self.journal()['phase'],'completed')
        self.assertEqual(self.journal()['layout'],2)
        for path,body in C.UNITS.items():self.assertEqual(self.w.path(path).read_bytes(),body)
        self.assertTrue(self.w.path(C.COMPAT).exists())
        self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual({p:self.w.path(p).read_bytes() for p in legacy.FILES},self.saved)
        transaction_id=self.journal()['transaction_id']
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)
        self.assertFalse(self.w.path(C.COMPAT).exists())
        for path in C.UNITS:self.assertFalse(self.w.path(path).exists())
        self.assert_restored_and_retired(transaction_id)

    def factory_vector(self,robot=None,pad=NEW_PAD,media=NEW_MEDIA):
        if robot is not None:self.w.path(C.ROBOTD).write_bytes(robot);self.w.publish_process()
        self.w.path(C.PADD).write_bytes(pad);self.w.path(C.MEDIAD).write_bytes(media)
        for path in (C.ROBOTD,C.PADD,C.MEDIAD):self.w.path(path).chmod(0o755)
        for path,body in {**C.UNITS,C.VOICE_GUARD:C.VOICE_GUARD_PROGRAM,C.COMPAT:C.COMPAT_BYTES}.items():
            target=self.w.path(path);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body);target.chmod(0o644)
        for unit in self.w.generations:self.w.publish_controller(unit)

    def test_exact_factory_pair_without_journal_is_current_without_restore_claim(self):
        self.factory_vector()
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['bundle_current']);self.assertTrue(detail['running_verified'])
        self.assertFalse(detail['restorable']);self.assertFalse(detail['active'])
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        calls=[c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])]
        self.assertEqual(self.update(),0)
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.assertEqual([c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])],calls)
        with self.assertRaises(legacy.H.Stop):self.update('restore')

    def test_factory_current_requires_exact_support_vector_and_mapping_health(self):
        self.factory_vector()
        path=next(iter(C.UNITS));original=self.w.path(path).read_bytes()
        self.w.path(path).write_bytes(b'foreign')
        self.assertEqual(self.update('status'),0)
        self.assertFalse(self.ctx.stdout.lines()[-1]['detail']['bundle_current'])
        self.w.path(path).write_bytes(original)
        with mock.patch.object(C,'mapping_status',return_value={'ok':False}):
            self.assertEqual(self.update('status'),0)
            self.assertFalse(self.ctx.stdout.lines()[-1]['detail']['bundle_current'])

    def test_partial_bundle_and_unknown_installed_padd_refuse_without_changes(self):
        self.w.path(self.release+'/studio/deploy/native/padd').unlink()
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.w.path(self.release+'/studio/deploy/native/padd').write_bytes(NEW_PAD)
        self.w.path(C.PADD).write_bytes(legacy.elf(b'unreviewed'));self.w.publish_controller('padd')
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    def test_restart_failure_rolls_back_complete_component_vector(self):
        self.w.fail_service='padd'
        self.assertNotEqual(self.update(),0)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertEqual(self.final()['phase'],'restored')
        self.assertFalse(self.w.path(C.COMPAT).exists())

    def test_real_relax_clears_homed_but_fresh_unloaded_stationary_state_is_installable(self):
        original=self.w.bus_mutate
        def relaxed(bus):original(bus);bus['homed']=False
        self.w.bus_mutate=relaxed
        self.assertEqual(self.update(),0)

    def test_restore_removes_only_owned_new_runtime_and_preserves_later_profiles(self):
        self.assertEqual(self.update(),0)
        profile=self.w.path('/var/lib/padd/mappings.json');profile.parent.mkdir(parents=True,exist_ok=True)
        profile.write_bytes(b'{"schema":1,"profiles":{"later-user-change":{}}}');profile.chmod(0o600)
        saved=profile.read_bytes()
        self.assertTrue(self.w.path('/run/padd/mapping-state.json').exists())
        self.assertEqual(self.update('restore'),0)
        self.assertFalse(self.w.path('/run/padd/mapping-state.json').exists())
        self.assertEqual(profile.read_bytes(),saved)

    def test_foreign_runtime_refuses_restore_and_keeps_compatibility_protection(self):
        self.assertEqual(self.update(),0)
        runtime=self.w.path('/run/padd/mapping-state.json')
        runtime.write_text(json.dumps({'version':1,'pid':123456,'output_blocked':False}))
        saved=runtime.read_bytes()
        self.assertNotEqual(self.update('restore'),0)
        self.assertEqual(runtime.read_bytes(),saved)
        self.assertTrue(self.w.path(C.COMPAT).exists())
        self.assertTrue(self.journal()['active'])

    def test_journal_cannot_choose_paths_target_hashes_or_process_arguments(self):
        self.assertEqual(self.update(),0)
        valid=self.journal()
        cases=[]
        changed=json.loads(json.dumps(valid));changed['targets'][C.PADD]['sha256']='a'*64;cases.append(changed)
        changed=json.loads(json.dumps(valid));changed['padd_args']=[C.PADD,'--socket','/tmp/foreign'];cases.append(changed)
        changed=json.loads(json.dumps(valid));changed['files'][0]['path']='/tmp/foreign';cases.append(changed)
        changed=json.loads(json.dumps(valid));changed['service_files'][0]['path']='/tmp/foreign';cases.append(changed)
        for index,value in enumerate(cases):
            with self.subTest(case=index):
                self.w.path(C.JOURNAL).write_text(json.dumps(value))
                with self.assertRaises(legacy.H.Stop):self.update('status')
        self.w.path(C.JOURNAL).write_text(json.dumps(valid))

    def test_interrupted_replacement_recovers_every_component(self):
        class PowerLoss(BaseException):pass
        original=C.BundleTransaction.install_bytes
        def die(transaction,path,*args,**kwargs):
            original(transaction,path,*args,**kwargs)
            if path==C.PADD:raise PowerLoss()
        with mock.patch.object(C.BundleTransaction,'install_bytes',die),self.assertRaises(PowerLoss):self.update()
        self.assertTrue(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual(self.update('recover'),0)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertEqual(self.final()['phase'],'restored')

    def test_status_is_not_available_when_pins_or_payload_are_incomplete(self):
        with mock.patch.object(C,'PADD_SHA256',None):
            self.assertEqual(self.update('status'),0)
            self.assertFalse(self.ctx.stdout.lines()[-1]['detail']['available'])

    def test_completed_vector_tamper_is_never_a_successful_repeat_install(self):
        self.assertEqual(self.update(),0)
        path=next(iter(C.UNITS));self.w.path(path).write_bytes(b'foreign')
        with self.assertRaises(legacy.H.Stop):self.update()

    def test_power_loss_at_first_journal_is_visible_to_old_helper_and_recoverable(self):
        class PowerLoss(BaseException):pass
        original=C.BundleTransaction.write
        def die(transaction,path,*args,**kwargs):
            if path==C.JOURNAL:raise PowerLoss()
            return original(transaction,path,*args,**kwargs)
        with mock.patch.object(C.BundleTransaction,'write',die),self.assertRaises(PowerLoss):self.update()
        with self.assertRaises(legacy.H.Stop):legacy.H.native_update_conflict(self.op)
        self.assertEqual(self.update('recover'),0)

    def test_power_loss_after_prepared_before_active_is_guarded_and_recoverable(self):
        from studio import helper
        class PowerLoss(BaseException):pass
        original=C.BundleTransaction.write
        def die(transaction,path,*args,**kwargs):
            result=original(transaction,path,*args,**kwargs)
            if path==C.PREPARED:raise PowerLoss()
            return result
        with mock.patch.object(C.BundleTransaction,'write',die),self.assertRaises(PowerLoss):self.update()
        self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())
        self.assertTrue(helper.native_update_state(root=self.tmp)['active'])
        with self.assertRaises(legacy.H.Stop):legacy.H.native_update_conflict(self.op)
        self.assertEqual(self.update('recover'),0)
        self.assertEqual(self.final()['phase'],'restored')

    def test_new_unpublished_intent_is_not_hidden_by_previous_restored_journal(self):
        self.assertEqual(self.update(),0);old_id=self.journal()['transaction_id']
        self.assertEqual(self.update('restore'),0)
        class PowerLoss(BaseException):pass
        original=C.BundleTransaction.write
        def die(transaction,path,*args,**kwargs):
            result=original(transaction,path,*args,**kwargs)
            if path==C.PREPARED:raise PowerLoss()
            return result
        with mock.patch.object(C.BundleTransaction,'write',die),self.assertRaises(PowerLoss):self.update()
        self.assertEqual(self.update('recover'),0)
        self.assertNotEqual(self.final()['transaction_id'],old_id)
        self.assertFalse(self.w.path(C.PREPARED).exists())

    def test_each_legacy_cleanup_unlink_boundary_leaves_terminal_or_recoverable_state(self):
        class PowerLoss(BaseException):pass
        paths=(legacy.N.ACTIVE,*legacy.N.Transaction.controller_guard_paths(None),legacy.N.RESTORE_PERMIT)
        for path in paths:
            fixture=BundleTransaction();fixture.setUp();remove=legacy.H.remove
            def die(ctx,target):
                result=remove(ctx,target)
                if target==path:raise PowerLoss()
                return result
            try:
                with self.subTest(path=path):
                    with mock.patch.object(legacy.H,'remove',die),self.assertRaises(PowerLoss):fixture.update()
                    state=fixture.journal()
                    self.assertFalse(state['active'] or state['restore_pending'] or state['cleanup_pending'])
                    self.assertEqual(fixture.update('recover'),0)
                    self.assertFalse(C.BundleTransaction(legacy.H,fixture.op,fixture.release,legacy.N).base.has_exclusion())
            finally:fixture.doCleanups()

    def test_unpublished_intent_needs_fresh_safety_and_exact_unchanged_preimages(self):
        class PowerLoss(BaseException):pass
        original=C.BundleTransaction.write
        def die(transaction,path,*args,**kwargs):
            result=original(transaction,path,*args,**kwargs)
            if path==C.PREPARED:raise PowerLoss()
            return result
        with mock.patch.object(C.BundleTransaction,'write',die),self.assertRaises(PowerLoss):self.update()
        original_bus=self.w.bus_mutate
        self.w.bus_mutate=lambda bus:(original_bus(bus),bus.update(policy_enabled=True))
        with self.assertRaises(legacy.H.Stop):self.update('recover')
        self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())
        self.w.bus_mutate=original_bus
        self.w.path(C.PADD).write_bytes(NEW_PAD)
        with self.assertRaises(legacy.H.Stop):self.update('recover')
        self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())
        intent=json.loads(self.w.path(C.PREPARED).read_text());intent['targets'][C.PADD]['sha256']='f'*64
        self.w.path(C.PREPARED).write_text(json.dumps(intent))
        with self.assertRaises(legacy.H.Stop):self.update('recover')

    def test_power_loss_before_terminal_commit_keeps_old_helper_exclusion(self):
        class PowerLoss(BaseException):pass
        original=C.BundleTransaction.save
        def die(transaction,m,phase,**fields):
            if phase=='completed' and fields.get('active') is False:raise PowerLoss()
            return original(transaction,m,phase,**fields)
        with mock.patch.object(C.BundleTransaction,'save',die),self.assertRaises(PowerLoss):self.update()
        self.assertTrue(self.w.path(legacy.N.ACTIVE).exists(),'old helpers cannot read v2 pending flags')
        self.assertTrue(self.journal()['active'])
        self.assertEqual(self.update('recover'),0)

    def test_power_loss_after_terminal_commit_before_cleanup_is_recoverable(self):
        class PowerLoss(BaseException):pass
        with mock.patch.object(legacy.N.Transaction,'remove_controller_exclusion',side_effect=PowerLoss),self.assertRaises(PowerLoss):self.update()
        self.assertFalse(self.journal()['active'])
        self.assertTrue(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual(self.update('recover'),0)
        self.assertEqual(self.final()['phase'],'restored')

    def test_protection_attempts_all_stops_after_robot_and_padd_fail(self):
        self.assertEqual(self.update(),0)
        transaction=C.BundleTransaction(legacy.H,self.op,self.release,legacy.N)
        original=self.w.run;stops=[]
        def fail(argv):
            if argv[:2]==['systemctl','stop']:
                stops.append(argv[2])
                if argv[2] in ('robotd','padd'):return 1,'','injected persistent stop failure'
            return original(argv)
        with mock.patch.object(self.w,'run',fail):self.assertTrue(transaction.protect(self.journal()))
        self.assertEqual(set(stops),{'robotd',*C.SERVICES})
        for unit in ('duck-echo','microduck-studio','mediad'):self.assertEqual(self.w.units[unit],'inactive')
        self.assertTrue(self.w.path(legacy.N.ACTIVE).exists())

    def test_inactive_unknown_or_absent_media_cannot_gain_network_permissions(self):
        self.w.units['mediad']='inactive'
        self.w.path(C.MEDIAD).write_bytes(b'unknown-custom-media')
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path('/etc/systemd/system/mediad.service.d/'+C.DROPIN).exists())

    def test_absent_media_service_refuses_the_fixed_bundle_layout(self):
        original=self.w.show
        def absent(unit,props):
            return 'LoadState=not-found\nActiveState=inactive\nSubState=dead\n' if unit=='mediad' else original(unit,props)
        with mock.patch.object(self.w,'show',absent),self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    def test_unknown_media_policy_and_binary_are_refused_without_overwriting_settings(self):
        original=self.w.show
        def custom(unit,props):
            result=original(unit,props)
            return result.replace('RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6','RestrictAddressFamilies=~AF_NETLINK') if unit=='mediad' else result
        with mock.patch.object(self.w,'show',custom),self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.w.path('/opt/robot/feetech-ft5-r5/mediad').write_bytes(b'unknown');self.w.publish_controller('mediad')
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    def test_published_runtime_without_actual_mapping_socket_capability_is_not_completion(self):
        with mock.patch.object(C,'mapping_status',return_value={'ok':True,'version':0}):
            self.assertNotEqual(self.update(),0)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertEqual(self.final()['phase'],'restored')

    def test_other_python_daemon_cannot_be_mistaken_for_mapping_aware_voice(self):
        self.w.path('/proc/30/cmdline').write_bytes(b'/usr/bin/python3\0/opt/duck-echo/duck_echo.py\0daemon\0')
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    def test_startup_gate_wrapper_gets_bounded_time_to_exec_padd(self):
        original=C.BundleTransaction.process;seen=[]
        def warming(transaction,unit,*args,**kwargs):
            if unit=='padd' and transaction.read(C.PADD)==NEW_PAD and len(seen)<2:
                seen.append(unit);transaction.refuse('startup gate has not execed padd yet')
            return original(transaction,unit,*args,**kwargs)
        with mock.patch.object(C.BundleTransaction,'process',warming):self.assertEqual(self.update(),0)
        self.assertEqual(len(seen),2)

    def test_first_native_operation_creates_service_lock_but_never_replaces_motion_lock(self):
        self.w.path(legacy.H.SERVICE_LOCK).unlink()
        self.assertEqual(self.update(),0)

    def test_changed_software_native_process_baseline_is_not_overwritten_on_restore(self):
        self.assertEqual(self.update(),0)
        changed=b'{"robotd":{"MainPID":"999"},"padd":{}}'
        self.w.path(legacy.N.PROTECTED).write_bytes(changed)
        self.assertNotEqual(self.update('restore'),0)
        self.assertEqual(self.w.path(legacy.N.PROTECTED).read_bytes(),changed)

    def test_each_component_write_boundary_restores_complete_preimage(self):
        class PowerLoss(BaseException):pass
        for path in C.BundleTransaction.paths(None):
            fixture=BundleTransaction();fixture.setUp()
            original=C.BundleTransaction.install_bytes
            def die(transaction,target,*args,**kwargs):
                original(transaction,target,*args,**kwargs)
                if target==path:raise PowerLoss()
            try:
                with self.subTest(path=path):
                    with mock.patch.object(C.BundleTransaction,'install_bytes',die),self.assertRaises(PowerLoss):fixture.update()
                    self.assertEqual(fixture.update('recover'),0)
                    self.assertEqual(fixture.w.path(C.PADD).read_bytes(),OLD_PAD)
                    self.assertEqual(fixture.w.path(C.MEDIAD).read_bytes(),MEDIA)
                    self.assertEqual(fixture.w.path(C.ROBOTD).read_bytes(),legacy.NEW)
                    self.assertFalse(fixture.w.path(C.COMPAT).exists())
                    self.assertEqual(fixture.final()['phase'],'restored')
            finally:fixture.doCleanups()

    def test_legacy_entry_dispatches_bundle_and_partial_v2_never_falls_back(self):
        with mock.patch.object(legacy.N,'CONTROLLER_BUNDLE',C,create=True):
            self.assertEqual(legacy.N.handle(legacy.H,self.op,{'by':'Studio','action':'install','confirmed':True},self.release),0)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),NEW_PAD)

    def test_v2_journal_is_visible_to_unprivileged_state_reader_and_old_helper_bridge(self):
        from studio import helper
        class PowerLoss(BaseException):pass
        with mock.patch.object(C.BundleTransaction,'stop_services',side_effect=PowerLoss),self.assertRaises(PowerLoss):self.update()
        result=helper.native_update_state(root=self.tmp)
        self.assertTrue(result['active']);self.assertEqual(result.get('bundle_schema'),C.PAYLOAD_SCHEMA)
        with self.assertRaises(legacy.H.Stop):legacy.H.native_update_conflict(self.op)

    # ---- 三种起点：.48 出厂无记录、.48 已完成记录、更老的 20261027 那一套 ----

    def factory48(self):
        """公版 1104 出厂卡：control.48 + padd dc1c + mediad 0417，支撑文件都已装好，没有任何记录。"""
        self.factory_vector(C48,PAD48,MEDIA)
        netpad=self.w.path('/etc/systemd/system/padd.service.d/zzzz-replica-netpad.conf')
        netpad.write_text('[Service]\nRestrictAddressFamilies=AF_INET\n')
        self.w.padd_dropins.append('/etc/systemd/system/padd.service.d/zzzz-replica-netpad.conf')
        snapshot={p:self.w.path(p).read_bytes() for p in (*C.UNITS,C.VOICE_GUARD,C.COMPAT)}
        return snapshot

    def old48_status_is_factory_current(self):
        """软件退回 2026.12.1 后，老代码看到的是不是「出厂即最新」（它自己的 .48 目标）。"""
        with mock.patch.multiple(legacy.N,REVIEWED_SHA256=SHA(C48),REVIEWED_SIZE=len(C48),IPC_API=43,
                BUILD='replica-imu-verify-control.48',DEPLOYMENT_INFO=legacy.DEPLOYMENT48),mock.patch.multiple(OLD_C,
                ROBOTD_SHA256=SHA(C48),ROBOTD_SIZE=len(C48),ROBOTD_BUILD='replica-imu-verify-control.48',
                PADD_SHA256=SHA(PAD48),PADD_SIZE=len(PAD48),PADD_SOURCE='a'*40,SUPPORTED_PADD_SHA256=(SHA(OLD_PAD),),
                MEDIAD_SHA256=SHA(MEDIA),mapping_status=mock.Mock(return_value={'ok':True,'version':1,'status':{'output_blocked':False}})):
            self.assertEqual(self.update('status',module=OLD_C),0)
        return self.ctx.stdout.lines()[-1]['detail']

    def test_factory48_without_record_installs_all_three_and_restores_to_factory(self):
        support=self.factory48()
        self.assertTrue(self.old48_status_is_factory_current()['bundle_current'],'fixture must be the real .48 factory state')
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertFalse(detail['bundle_current']);self.assertTrue(detail['running_verified']);self.assertTrue(detail['available'])
        self.assertEqual(self.update(),0)
        record=self.journal()
        self.assertEqual((record['phase'],record['layout']),('completed',2))
        self.assertEqual([r['sha256'] for r in record['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        self.assertTrue(all(r['existed'] for r in record['records'][3:]),'factory support files are recorded as present')
        for path,data in ((C.ROBOTD,legacy.NEW),(C.PADD,NEW_PAD),(C.MEDIAD,NEW_MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual(set(json.loads(self.w.path(legacy.N.PROTECTED).read_bytes())),{'robotd','padd'})
        self.assertEqual(self.w.hello_seen[-2:],[(legacy.NEW,'commissioning',62),(legacy.NEW,'motion',62)])
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['bundle_current']);self.assertTrue(detail['restorable'])
        # 用户主动恢复：三件一起回到出厂那一套，出厂就有的支撑文件原样留着，.48 padd 自己的映射运行时不删
        self.assertEqual(self.update('restore'),0)
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual({p:self.w.path(p).read_bytes() for p in support},support)
        runtime=json.loads(self.w.path(C.RUNTIME).read_text())
        self.assertEqual(runtime['pid'],self.w.generations['padd'])
        self.assertEqual(self.w.hello_seen[-2:],[(C48,'commissioning',43),(C48,'motion',43)])
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertTrue(self.old48_status_is_factory_current()['bundle_current'],'old software must see factory-current again')
        # 退回后还能再装
        self.assertEqual(self.update(),0)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),NEW_MEDIA)

    def test_factory48_failed_start_rolls_all_three_back_to_working_factory_state(self):
        support=self.factory48()
        self.w.hello_apis[legacy.NEW]=43
        self.assertEqual(self.update(),5)
        self.assertEqual(self.final()['phase'],'restored');self.assertFalse(self.final()['active'])
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual({p:self.w.path(p).read_bytes() for p in support},support)
        self.assertEqual(self.w.live_mode,'motion')
        self.assertTrue(all(self.w.units[u]=='active' for u in ('padd','duck-echo','microduck-studio','mediad')))
        self.assertFalse(legacy.N.Transaction(legacy.H,self.op,self.release).has_exclusion())
        self.assert_rollback_leaves_factory_for_published_software()

    def assert_rollback_leaves_factory_for_published_software(self):
        """退回后：记录已归档删除；把软件退回 2026.12.1，它的代码看到的是「出厂即最新」，本版也还能再装。"""
        self.assertFalse(self.w.path(C.JOURNAL).exists());self.assertFalse(self.w.path(C.PREPARED).exists())
        self.assertEqual(self.final()['phase'],'restored')
        self.assertTrue(self.old48_status_is_factory_current()['bundle_current'])
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertFalse(detail['active']);self.assertFalse(detail['bundle_current']);self.assertTrue(detail['running_verified'])
        self.w.hello_apis[legacy.NEW]=62
        self.assertEqual(self.update(),0)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),NEW_MEDIA)

    def test_factory48_interrupted_install_recovered_then_published_software_sees_factory(self):
        self.factory48()
        class PowerLoss(BaseException):pass
        original=C.BundleTransaction.install_bytes
        def die(transaction,path,*args,**kwargs):
            original(transaction,path,*args,**kwargs)
            if path==C.MEDIAD:raise PowerLoss()
        with mock.patch.object(C.BundleTransaction,'install_bytes',die),self.assertRaises(PowerLoss):self.update()
        self.assertEqual(self.update('recover'),0)
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assert_rollback_leaves_factory_for_published_software()

    def test_unfinished_retire_is_completed_by_status(self):
        self.factory48()
        self.w.hello_apis[legacy.NEW]=43
        remove=legacy.H.remove
        def cut(ctx,path):
            if path==C.JOURNAL:raise OSError('power cut before journal removal')
            return remove(ctx,path)
        with mock.patch.object(legacy.H,'remove',cut):self.assertEqual(self.update(),5)
        self.assertEqual(self.journal()['phase'],'restored')
        # 软件此时退回 2026.12.1 会报「被改动过」：本版的核对状态先把这一步补完
        with self.assertRaises(legacy.H.Stop):self.old48_status_is_factory_current()
        calls=[c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])]
        self.assertEqual(self.update('status'),0)
        self.assertEqual([c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])],calls)
        self.assert_rollback_leaves_factory_for_published_software()

    def test_status_does_not_retire_while_another_operation_holds_the_lock(self):
        self.factory48()
        self.w.hello_apis[legacy.NEW]=43
        remove=legacy.H.remove
        def cut(ctx,path):
            if path==C.JOURNAL:raise OSError('power cut before journal removal')
            return remove(ctx,path)
        with mock.patch.object(legacy.H,'remove',cut):self.assertEqual(self.update(),5)
        raw=self.w.path(C.JOURNAL).read_bytes()
        held=self.ctx.lock(legacy.H.SERVICE_LOCK)
        try:self.assertEqual(self.update('status'),0)
        finally:self.ctx.unlock(held)
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)

    def test_completed48_record_is_archived_and_upgraded_without_restoring_first(self):
        record,raw=self.old_terminal(C48,legacy.OLD)
        self.assertEqual(record['target_robotd'],SHA(C48))
        # 装好 .48 以后重新标定过：直接升级不要求参数和当时一样
        calibration=self.w.path(legacy.FILES[2]);calibration.write_bytes(calibration.read_bytes()+b'# recalibrated\n')
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['restorable']);self.assertFalse(detail['bundle_current']);self.assertNotIn('reason',detail)
        self.assertIs(detail['direct_upgrade'],True,'web page needs an explicit basis to allow direct install')
        self.assertEqual(self.update(),0)
        history=C.STATE+'/'+record['transaction_id']+'/journal.json'
        self.assertEqual(self.w.path(history).read_bytes(),raw)
        new=self.journal()
        self.assertNotEqual(new['transaction_id'],record['transaction_id'])
        self.assertEqual([r['sha256'] for r in new['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        for path,data in ((C.ROBOTD,legacy.NEW),(C.PADD,NEW_PAD),(C.MEDIAD,NEW_MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual(self.update('restore'),0)
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assert_restored_and_retired(new['transaction_id'])

    def test_completed48_record_tamper_is_never_upgraded(self):
        _,raw=self.old_terminal(C48,legacy.OLD)
        self.w.path(C.MEDIAD).write_bytes(legacy.elf(b'foreign media'));self.w.publish_controller('mediad')
        def lifecycle():return [c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'],['systemctl','daemon-reload'])]
        calls=lifecycle()
        self.assertEqual(self.update('status'),0)
        self.assertFalse(self.ctx.stdout.lines()[-1]['detail']['restorable'])
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertEqual(lifecycle(),calls);self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        self.assertFalse(self.w.path(C.PREPARED).exists())

    def test_completed48_record_power_cut_after_new_intent_recovers(self):
        for boundary in (C.PREPARED,legacy.N.ACTIVE):
            with self.subTest(boundary=boundary):
                fixture=BundleTransaction();fixture.setUp()
                try:
                    fixture.old_terminal(C48,legacy.OLD)
                    original=C.BundleTransaction.write
                    def cut(transaction,path,*args,**kwargs):
                        result=original(transaction,path,*args,**kwargs)
                        if path==boundary:raise legacy.PowerCut()
                        return result
                    with mock.patch.object(C.BundleTransaction,'write',cut),self.assertRaises(legacy.PowerCut):fixture.update()
                    self.assertEqual(fixture.update('recover'),0)
                    for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
                        self.assertEqual(fixture.w.path(path).read_bytes(),data)
                    self.assertEqual(fixture.update(),0)
                    self.assertEqual(fixture.w.path(C.MEDIAD).read_bytes(),NEW_MEDIA)
                finally:fixture.doCleanups()

    def test_restored48_record_from_published_code_is_readable_and_upgradable(self):
        record,raw=self.old_terminal(C48,legacy.OLD,'restored')
        self.assertIn('restore_origin_sha256',record);self.assertEqual(record['restore_updater_sha256'],SHA(C48))
        # 核对状态时把这条已经以 restored 结束的老记录原样归档、删掉（老代码再看就是「没有记录」）
        self.assertEqual(self.update('status'),0)
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.assertEqual(self.w.path(C.STATE+'/'+record['transaction_id']+'/journal.json').read_bytes(),raw)
        self.assertEqual(self.update(),0)
        for path,data in ((C.ROBOTD,legacy.NEW),(C.PADD,NEW_PAD),(C.MEDIAD,NEW_MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual(self.journal()['records'][0]['sha256'],SHA(legacy.OLD))

    def test_completed48_explicit_restore_still_returns_to_1027(self):
        record,_=self.old_terminal(C48,legacy.OLD)
        self.assertEqual(self.update('restore'),0)
        for path,data in ((C.ROBOTD,legacy.OLD),(C.PADD,OLD_PAD),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertFalse(self.w.path(C.COMPAT).exists())
        self.assert_restored_and_retired(record['transaction_id'])

    def test_legacy1027_without_record_installs_and_restores_exact_vector(self):
        self.w.path(C.ROBOTD).write_bytes(legacy.OLD);self.w.publish_process()
        self.assertEqual(self.update(),0)
        record=self.journal()
        self.assertEqual([r['sha256'] for r in record['records'][:3]],[SHA(legacy.OLD),SHA(OLD_PAD),SHA(MEDIA)])
        self.assertFalse(any(r['existed'] for r in record['records'][3:]))
        self.assertEqual(self.update('restore'),0)
        for path,data in ((C.ROBOTD,legacy.OLD),(C.PADD,OLD_PAD),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        for path in (*C.UNITS,C.VOICE_GUARD,C.COMPAT):self.assertFalse(self.w.path(path).exists())
        self.assertFalse(self.w.path(C.RUNTIME).exists())
        self.assertEqual(self.w.hello_seen[-2:],[(legacy.OLD,'commissioning',40),(legacy.OLD,'motion',40)])
        self.assert_restored_and_retired(record['transaction_id'])

    # ---- mediad ----

    def test_media_hello_or_signaling_failure_rolls_all_three_back(self):
        for name in ('media_hello','media_signaling'):
            fixture=BundleTransaction();fixture.setUp()
            try:
                with self.subTest(probe=name):
                    fixture.factory48()
                    with mock.patch.object(C,name,side_effect=OSError('not listening')):
                        self.assertEqual(fixture.update(),5)
                    for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
                        self.assertEqual(fixture.w.path(path).read_bytes(),data)
                    self.assertEqual(fixture.final()['phase'],'restored');self.assertFalse(fixture.final()['active'])
                    self.assertEqual(fixture.w.units['mediad'],'active')
            finally:fixture.doCleanups()

    def test_media_target_process_must_be_the_new_binary(self):
        original=self.w.publish_controller
        def stale(unit):
            original(unit)
            if unit=='mediad' and self.w.path(C.MEDIAD).read_bytes()==NEW_MEDIA:
                folder=self.w.path('/proc/'+str(self.w.generations['mediad']))
                (folder/'exe').unlink();keep=self.w.path('/tmp/stale-media');keep.parent.mkdir(parents=True,exist_ok=True)
                keep.write_bytes(MEDIA);os.link(keep,folder/'exe')
        self.w.publish_controller=stale
        self.assertEqual(self.update(),5)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)
        self.assertEqual(self.final()['phase'],'restored')

    def test_camera_turned_off_by_user_stays_off_and_is_only_hash_checked(self):
        self.w.units['mediad']='inactive'
        hello=C.media_hello
        self.assertEqual(self.update(),0)
        self.assertEqual(self.w.units['mediad'],'inactive')
        self.assertNotIn(['systemctl','start','mediad'],self.w.calls)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),NEW_MEDIA)
        hello.assert_not_called()
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.units['mediad'],'inactive')
        self.assertNotIn(['systemctl','start','mediad'],self.w.calls)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)

    def test_restore_verifies_running_old_media_by_its_recorded_hash(self):
        self.assertEqual(self.update(),0)
        backup=C.STATE+'/'+self.journal()['transaction_id']+'/component-2'
        self.assertEqual(self.w.path(backup).read_bytes(),MEDIA)
        original=C.BundleTransaction.process;seen=[]
        def record(transaction,unit,expected=None,*args,**kwargs):
            if unit=='mediad':seen.append(expected)
            return original(transaction,unit,expected,*args,**kwargs)
        with mock.patch.object(C.BundleTransaction,'process',record):self.assertEqual(self.update('restore'),0)
        self.assertIn(SHA(MEDIA),seen)

    def test_unknown_old_media_or_layout_record_tamper_refuses(self):
        self.assertEqual(self.update(),0)
        valid=self.journal()
        cases=[]
        changed=json.loads(json.dumps(valid));changed['records'][2]['sha256']='a'*64;cases.append(changed)
        changed=json.loads(json.dumps(valid));changed['layout']=1;cases.append(changed)
        changed=json.loads(json.dumps(valid));del changed['layout'];cases.append(changed)
        changed=json.loads(json.dumps(valid));changed['targets'][C.MEDIAD]['sha256']='a'*64;cases.append(changed)
        changed=json.loads(json.dumps(valid));changed['service_files'].append({'path':C.MEDIAD,'existed':True,'sha256':SHA(MEDIA),'mode':0o755,'uid':0,'gid':0});cases.append(changed)
        for index,value in enumerate(cases):
            with self.subTest(case=index):
                self.w.path(C.JOURNAL).write_text(json.dumps(value))
                with self.assertRaises(legacy.H.Stop):self.update('status')
        self.w.path(C.JOURNAL).write_text(json.dumps(valid))

    # ---- 支撑文件、覆盖配置、保护基线 ----

    def test_identical_support_files_are_accepted_but_foreign_bytes_refuse(self):
        self.factory_vector(legacy.NEW,OLD_PAD,MEDIA)
        path=next(iter(C.UNITS));self.w.path(path).write_bytes(b'[Service]\n# foreign\n')
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertIn('受控配置路径已被占用',str(error.exception))
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.w.path(path).write_bytes(C.UNITS[path])
        self.assertEqual(self.update(),0)

    def test_padd_netpad_override_is_accepted_but_unknown_overrides_still_refuse(self):
        self.factory48()
        foreign='/etc/systemd/system/padd.service.d/zzzz-foreign.conf'
        self.w.padd_dropins.append(foreign);self.w.path(foreign).write_text('[Service]\n')
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.w.padd_dropins.remove(foreign)
        self.assertEqual(self.update(),0)
        paths=[row['path'] for row in self.journal()['service_files']]
        self.assertIn('/etc/systemd/system/padd.service.d/zzzz-replica-netpad.conf',paths)

    def test_protected_baseline_keeps_only_robotd_and_padd(self):
        self.assertEqual(self.update(),0)
        self.assertEqual(set(json.loads(self.w.path(legacy.N.PROTECTED).read_bytes())),{'robotd','padd'})
        self.assertEqual(set(self.journal()['protected_next']),{'robotd','padd'})

    # ---- 用户主动恢复：用户文件和安装时不一样就拒绝（2026.12.1 的老规矩，没放宽） ----

    def test_restore_refuses_changed_user_files_before_touching_any_service(self):
        # base.config() 不是「老 .48 一定读得了」的白名单，所以不把改过的文件当新基准：
        # 参数 / 标定 / 手柄设置任何一份变了（包括多出老版不认识的段），恢复在停任何服务之前就拒绝，现场不动
        for path,extra in ((legacy.FILES[0],b'\n[laser]\nenabled = true\n'),(legacy.FILES[0],b'\n[autonomous]\nenabled = true\n'),
                           (legacy.FILES[2],b'# recalibrated\n'),(C.PAD_SETTINGS,b'{"later":true}')):
            fixture=BundleTransaction();fixture.setUp()
            try:
                with self.subTest(path=path,extra=extra):
                    self.assertEqual(fixture.update(),0)
                    raw=fixture.w.path(C.JOURNAL).read_bytes()
                    target=fixture.w.path(path);target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes((target.read_bytes() if target.exists() else b'')+extra)
                    before={p:fixture.w.path(p).read_bytes() for p in (C.ROBOTD,C.PADD,C.MEDIAD,*C.UNITS,C.VOICE_GUARD,C.COMPAT)}
                    calls=[c for c in fixture.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'],['systemctl','daemon-reload'])]
                    with self.assertRaises(legacy.H.Stop) as error:fixture.update('restore')
                    self.assertEqual(error.exception.result,'native_user_files_changed')
                    self.assertEqual(fixture.w.path(C.JOURNAL).read_bytes(),raw)
                    self.assertEqual({p:fixture.w.path(p).read_bytes() for p in before},before)
                    self.assertEqual([c for c in fixture.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'],['systemctl','daemon-reload'])],calls)
                    self.assertFalse(fixture.w.path(legacy.N.ACTIVE).exists())
            finally:fixture.doCleanups()

    # ---- 摄像头：装完以后用户关了 / 拔了 ----

    def test_camera_turned_off_after_install_keeps_status_and_restore_and_stays_off(self):
        self.assertEqual(self.update(),0)
        # 中控里的摄像头开关：systemctl disable --now mediad
        self.w.units['mediad']='inactive'
        C.media_hello.reset_mock()
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['bundle_current']);self.assertTrue(detail['restorable']);self.assertFalse(detail['active'])
        C.media_hello.assert_not_called()
        # 磁盘上的 mediad 被换掉了：只核对摘要，照样能看出来
        original=self.w.path(C.MEDIAD).read_bytes();self.w.path(C.MEDIAD).write_bytes(legacy.elf(b'foreign media'))
        self.assertEqual(self.update('status'),0)
        self.assertFalse(self.ctx.stdout.lines()[-1]['detail']['restorable'])
        self.w.path(C.MEDIAD).write_bytes(original)
        starts=len([c for c in self.w.calls if c==['systemctl','start','mediad']])
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.units['mediad'],'inactive')
        self.assertEqual(len([c for c in self.w.calls if c==['systemctl','start','mediad']]),starts)
        for path,data in ((C.ROBOTD,legacy.NEW),(C.PADD,OLD_PAD),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual(self.final()['media_at_restore'],'inactive')

    def test_camera_turned_on_after_install_is_running_after_restore(self):
        self.w.units['mediad']='inactive'
        self.assertEqual(self.update(),0)
        self.w.units['mediad']='active';self.w.generations['mediad']+=100;self.w.publish_controller('mediad')
        self.assertEqual(self.update('status'),0)
        self.assertTrue(self.ctx.stdout.lines()[-1]['detail']['bundle_current'])
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.units['mediad'],'active')
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)

    # ---- 映射运行时文件写到一半 ----

    def test_half_written_runtime_file_does_not_fail_restore(self):
        for start in ('legacy','factory48'):
            fixture=BundleTransaction();fixture.setUp()
            try:
                with self.subTest(start=start):
                    if start=='factory48':fixture.factory48()
                    self.assertEqual(fixture.update(),0)
                    transaction_id=fixture.journal()['transaction_id']
                    original=fixture.w.publish_controller
                    def torn(unit,fixture=fixture,original=original):
                        original(unit)
                        if unit=='padd':fixture.w.path(C.RUNTIME).write_bytes(b'{"version":1,"pid')
                    fixture.w.publish_controller=torn
                    fixture.w.path(C.RUNTIME).write_bytes(b'{"version":1,"pid')
                    self.assertEqual(fixture.update('restore'),0)
                    fixture.assert_restored_and_retired(transaction_id)
                    self.assertEqual(fixture.w.path(C.RUNTIME).read_bytes(),b'{"version":1,"pid')
            finally:fixture.doCleanups()

    # ---- 事务期间 mediad 也受启动保护 ----

    def test_media_start_guard_lives_only_while_transaction_is_active(self):
        transaction=lambda:legacy.N.Transaction(legacy.H,self.op,self.release)
        class PowerLoss(BaseException):pass
        with mock.patch.object(C.BundleTransaction,'stop_services',side_effect=PowerLoss),self.assertRaises(PowerLoss):self.update()
        guard=self.w.path(C.MEDIA_GUARD)
        self.assertEqual(guard.read_bytes(),transaction().controller_guard(self.journal()))
        self.assertTrue(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual(self.update('recover'),0)
        self.assertFalse(guard.exists());self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual(self.update(),0)
        self.assertFalse(guard.exists())
        # 撤保护时在 ACTIVE 之前撤 mediad 的：这一步断电，ACTIVE 还在，事务仍然可见、可恢复
        remove=legacy.H.remove
        def cut(ctx,path):
            result=remove(ctx,path)
            if path==C.MEDIA_GUARD:raise legacy.PowerCut()
            return result
        with mock.patch.object(legacy.H,'remove',cut),self.assertRaises(legacy.PowerCut):self.update('restore')
        self.assertTrue(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual(self.update('recover'),0)
        self.assertFalse(guard.exists());self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)

    def test_foreign_media_guard_refuses_before_any_change(self):
        guard=self.w.path(C.MEDIA_GUARD);guard.parent.mkdir(parents=True,exist_ok=True);guard.write_bytes(b'foreign')
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertEqual(guard.read_bytes(),b'foreign')
        self.assertFalse(self.w.path(C.JOURNAL).exists());self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)

    # ---- 老的单独 robotd 记录 + 配套驱动事务停在中途 ----

    def v1_completed(self,start,target,build,ipc,info):
        """真的用单独 robotd 更新（v1）装一次，留下它的 completed 记录。"""
        self.w.path(legacy.TARGET).write_bytes(start);self.w.publish_process()
        directory=self.release+'/studio/deploy/native/'
        with mock.patch.multiple(legacy.N,REVIEWED_SHA256=SHA(target),REVIEWED_SIZE=len(target),BUILD=build,IPC_API=ipc,DEPLOYMENT_INFO=info):
            self.w.path(directory+'robotd').write_bytes(target)
            self.w.path(directory+'manifest.json').write_text(json.dumps(legacy.N.native_manifest('2026.10.28',target)))
            op=legacy.H.Op(self.ctx,'robotd-update')
            self.assertEqual(legacy.N.Transaction(legacy.H,op,self.release).run('install'),0)
        self.publish_new_payload()
        record=json.loads(self.w.path(legacy.N.JOURNAL).read_text(encoding='utf-8'))
        self.assertEqual((record['phase'],record['target_sha256']),('completed',SHA(target)))
        return self.w.path(legacy.N.JOURNAL).read_bytes()

    def test_v1_completed_record_never_blocks_recovery_of_unfinished_bundle(self):
        cases=((legacy.PUBLISHED,C48,'replica-imu-verify-control.48',43,legacy.DEPLOYMENT48),
               (legacy.STARTUP,legacy.PUBLISHED,'0791fcd-feetech-qinmo-control.47',42,DEPLOYMENT47),
               (legacy.OLD,legacy.STARTUP,'0791fcd-feetech-qinmo-control.46',41,
                {'build':'0791fcd-feetech-qinmo-control.46','model_api':2,'official_version':'0.15.1'}),
               (legacy.OLD,legacy.PREVIOUS,'0791fcd-feetech-qinmo-control.45',40,
                {'build':'0791fcd-feetech-qinmo-control.45','model_api':2,'official_version':'0.15.1'}))
        for start,target,build,ipc,info in cases:
            fixture=BundleTransaction();fixture.setUp()
            try:
                with self.subTest(target=build):
                    raw=fixture.v1_completed(start,target,build,ipc,info)
                    # 夹具的空闲检查会断言「还没有 v1 记录」；这里本来就有一条做完的 v1 记录
                    ready=lambda path,payload:({'ready':True} if payload.get('op') in ('readiness','native-recovery-readiness')
                                               else {'ok':True,'status':{'listening':False,'music':False}})
                    idle=mock.patch.object(legacy.N,'json_socket',side_effect=ready);idle.start();fixture.addCleanup(idle.stop)
                    class PowerLoss(BaseException):pass
                    original=C.BundleTransaction.install_bytes
                    def die(transaction,path,*args,**kwargs):
                        original(transaction,path,*args,**kwargs)
                        if path==C.MEDIAD:raise PowerLoss()
                    with mock.patch.object(C.BundleTransaction,'install_bytes',die),self.assertRaises(PowerLoss):fixture.update()
                    self.assertTrue(fixture.w.path(legacy.N.ACTIVE).exists())
                    with mock.patch.object(legacy.N,'CONTROLLER_BUNDLE',C,create=True):
                        for action in ('status','recover'):
                            fixture.op=legacy.H.Op(fixture.ctx,'robotd-update')
                            self.assertEqual(legacy.N.handle(legacy.H,fixture.op,{'by':'Studio','action':action,
                                **({'confirmed':True} if action!='status' else {})},fixture.release),0)
                    for path,data in ((C.ROBOTD,target),(C.PADD,OLD_PAD),(C.MEDIAD,MEDIA)):
                        self.assertEqual(fixture.w.path(path).read_bytes(),data)
                    self.assertFalse(fixture.w.path(legacy.N.ACTIVE).exists())
                    self.assertEqual(fixture.w.path(legacy.N.JOURNAL).read_bytes(),raw)
                    self.assertEqual(fixture.final()['phase'],'restored')
            finally:fixture.doCleanups()

    # ---- 真卡（公版 1104 镜像）的服务文件和覆盖配置 ----

    def card_units(self):
        """把真卡 /etc/systemd/system 下这几个服务的单元和覆盖配置原样放进假系统，属性按文件算。"""
        source=Path(__file__).resolve().parent/'fixtures/card-1104-systemd'
        for path in source.rglob('*'):
            if path.is_file():
                target=self.w.path('/etc/systemd/system/'+path.relative_to(source).as_posix())
                target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(path.read_bytes())
        stale=self.w.path('/etc/systemd/system/padd.service.d/zzzz-r17-0151.conf')
        if stale.exists():stale.unlink()
        original=self.w.show
        def show(unit,props):
            raw=original(unit,props)
            if unit not in self.w.generations:return raw
            values=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
            fragment=self.w.path('/etc/systemd/system/'+unit+'.service')
            dropins=sorted(self.w.path('/etc/systemd/system/'+unit+'.service.d').glob('*.conf'))
            parsed={}
            for path in (fragment,*dropins):
                for line in path.read_text(encoding='utf-8').splitlines():
                    key,_,value=line.partition('=')
                    if not _ or line.startswith(('#','[')):continue
                    if key in ('RestrictAddressFamilies','SupplementaryGroups'):
                        parsed[key]=[] if not value else parsed.get(key,[])+value.split()
                    else:parsed[key]=value
            values.update(FragmentPath='/etc/systemd/system/'+unit+'.service',
                DropInPaths=' '.join('/etc/systemd/system/'+unit+'.service.d/'+p.name for p in dropins),
                User=parsed.get('User',''),StateDirectory=parsed.get('StateDirectory',''),
                SupplementaryGroups=' '.join(parsed.get('SupplementaryGroups',[])),
                RestrictAddressFamilies=' '.join(parsed.get('RestrictAddressFamilies',[])))
            return '\n'.join(key+'='+value for key,value in values.items())
        self.w.show=show

    def test_real_factory_card_units_and_overrides_are_accepted(self):
        self.factory48()
        self.card_units()
        transaction=C.BundleTransaction(legacy.H,self.op,self.release,legacy.N)
        rows=transaction.configuration()
        paths={row['path'] for row in rows}
        for name in ('microduck-studio.service.d/10-image.conf','microduck-studio.service.d/90-software-update.conf',
                     'padd.service.d/zzzz-replica-netpad.conf','padd.service.d/zzzz-replica-padd.conf',
                     'mediad.service.d/40-microduck-camera-demand.conf','duck-echo.service','microduck-studio.service'):
            self.assertIn('/etc/systemd/system/'+name,paths)
        self.assertFalse(any(p.endswith('/'+C.DROPIN) for p in paths),'owned drop-ins are records, not service files')
        self.assertEqual(self.w.path(C.VOICE_GUARD).read_bytes(),C.VOICE_GUARD_PROGRAM)
        self.assertEqual(SHA(C.VOICE_GUARD_PROGRAM),'0d8140916157f89ba9f83fe797c00becb331a66903b58e3e5492f349e40af52f')
        # 整个安装、主动恢复在真卡布局上走通
        self.assertEqual(self.update(),0)
        transaction_id=self.journal()['transaction_id']
        self.assertEqual(self.update('restore'),0)
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assert_restored_and_retired(transaction_id)


class BundleLoader(unittest.TestCase):
    def setUp(self):
        legacy.NativeTest.setUp(self)
    socket=legacy.NativeTest.socket
    fresh=legacy.NativeTest.fresh

    def test_loader_verifies_controller_dependency_and_all_v2_members_before_compile(self):
        helper=self.w.path(self.release+'/studio/deploy/microduck-helper');helper.write_bytes(Path(legacy.H.__file__).read_bytes())
        self.w.path(self.release+'/studio/deploy/native_update.py').write_bytes(legacy.MODULE.read_bytes())
        module=self.w.path(self.release+'/studio/deploy/controller_bundle.py');module.write_bytes(SOURCE.read_bytes())
        self.w.path(self.release+'/studio/deploy/native/padd').write_bytes(NEW_PAD)
        media=self.w.path(self.release+'/studio/deploy/native/mediad');media.write_bytes(NEW_MEDIA)
        manifest=self.w.path(self.release+'/studio/deploy/native/controller-manifest.json');manifest.write_text('{}')
        for name in C.VOICE_FILES:
            path=self.w.path(self.release+'/'+name);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(name.encode())
        names=('studio/deploy/microduck-helper','studio/deploy/native_update.py','studio/deploy/controller_bundle.py',
               'studio/deploy/native/robotd','studio/deploy/native/manifest.json','studio/deploy/native/padd',
               'studio/deploy/native/mediad','studio/deploy/native/controller-manifest.json',*C.VOICE_FILES)
        suite=self.w.path(self.release+'/suite-version.json')
        metadata={'version':'2026.10.28','files':{n:SHA(self.w.path(self.release+'/'+n).read_bytes()) for n in names}}
        suite.write_text(json.dumps(metadata))
        try:self.w.path('/opt/microduck/software/current').symlink_to('releases/2026.10.28',target_is_directory=True)
        except OSError:self.skipTest('requires installed-release symlink')
        with mock.patch.object(legacy.H,'__file__',str(helper)):
            with self.assertRaises(legacy.H.Stop):legacy.H.load_native_update(self.op)
            metadata['contracts']={'padd_mapping':1};suite.write_text(json.dumps(metadata))
            loaded,_=legacy.H.load_native_update(self.op)
            self.assertEqual(loaded.CONTROLLER_BUNDLE.PAYLOAD_SCHEMA,C.PAYLOAD_SCHEMA)
            module.write_bytes(b'raise RuntimeError("unverified dependency executed")')
            with self.assertRaises(legacy.H.Stop):legacy.H.load_native_update(self.op)
            module.write_bytes(SOURCE.read_bytes());media.write_bytes(NEW_MEDIA+b'tampered')
            with self.assertRaises(legacy.H.Stop):legacy.H.load_native_update(self.op)
            media.write_bytes(NEW_MEDIA);loaded,_=legacy.H.load_native_update(self.op)
            media.unlink()
            with self.assertRaises(legacy.H.Stop):legacy.H.load_native_update(self.op)
            media.write_bytes(NEW_MEDIA);manifest.unlink()
            with self.assertRaises(legacy.H.Stop):legacy.H.load_native_update(self.op)
