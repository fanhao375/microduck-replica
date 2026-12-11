"""Publisher injection is optional, fixed and part of signed suite provenance."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import build_package as B


class NativePackage(unittest.TestCase):
    def frozen(self,native_source=None,*,bundle_source=None,extra=None,voice_source=None,reader=True):
        if native_source is None:
            native_source=(Path(__file__).resolve().parents[2]/'studio/deploy/native_update.py').read_bytes()
        buffer=io.BytesIO()
        members={'software/studio/deploy/microduck-helper':b'helper','software/studio/deploy/native_update.py':native_source}
        if bundle_source is not None:members['software/studio/deploy/controller_bundle.py']=bundle_source
        if bundle_source is not None or voice_source is not None:
            members['software/duck-echo/duck_echo.py']=voice_source if voice_source is not None else b'PADD_MAPPING_CONTRACT = 1\n'
            if reader:members['software/duck-echo/pad_mapping.py']=b'# synthetic reader boundary\n'
        members.update(extra or {})
        with tarfile.open(fileobj=buffer,mode='w') as archive:
            for name,data in members.items():
                info=tarfile.TarInfo(name);info.size=len(data);archive.addfile(info,io.BytesIO(data))
        return buffer.getvalue()

    def build(self,native=None,*,native_source=None,padd=None,mediad=None,bundle_source=None,extra=None,voice_source=None,reader=True,
              detectors=None,services=None):
        self.assertIn('native_robotd',__import__('inspect').signature(B.build).parameters,'missing optional native publisher input')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);binary=root/'native';binary.write_bytes(native or b'')
            kwargs={}
            if padd is not None:
                self.assertIn('native_padd',__import__('inspect').signature(B.build).parameters,'missing explicit reviewed padd input')
                padd_file=root/'padd';padd_file.write_bytes(padd);kwargs['native_padd']=padd_file
            if mediad is not None:
                media_file=root/'mediad';media_file.write_bytes(mediad);kwargs['native_mediad']=media_file
            if isinstance(detectors,Path):kwargs['native_detectors']=detectors
            elif detectors is not None:
                folder=root/'detectors';folder.mkdir()
                for name,data in detectors.items():(folder/name.rsplit('/',1)[1]).write_bytes(data)
                kwargs['native_detectors']=folder
            if isinstance(services,Path):kwargs['native_services']=services
            elif services is not None:
                folder=root/'services';folder.mkdir()
                for name,data in services.items():(folder/name.rsplit('/',1)[1]).write_bytes(data)
                kwargs['native_services']=folder
            def run(argv,**kwargs):
                if argv[0]=='fake-zstd': kwargs['stdout'].write(kwargs['input'])
                if '-S' in argv: Path(argv[argv.index('-x')+1]).write_bytes(b'signature')
            with mock.patch.object(B.subprocess,'check_output',side_effect=['a'*40,self.frozen(native_source,bundle_source=bundle_source,extra=extra,voice_source=voice_source,reader=reader)]), mock.patch.object(B.subprocess,'run',side_effect=run), mock.patch.object(B.shutil,'which',return_value='fake-zstd'):
                B.build(root,'HEAD','2026.10.30',root,'secret','public',zstd='fake-zstd',native_robotd=binary if native else None,**kwargs)
            with tarfile.open(root/'2026.10.30.tar.zst') as archive:
                return {item.name:archive.extractfile(item).read() for item in archive}

    def test_no_native_input_retains_no_payload(self):
        files=self.build()
        self.assertNotIn('studio/deploy/native/robotd',files)
        self.assertNotIn('studio/deploy/native/manifest.json',files)

    # 合成的 AArch64 ELF 替身：测试只验发布边界，不依赖待冻结块里的占位值
    ROBOT=b'\x7fELF\x02\x01\x01'+b'\0'*9+b'\x03\0\xb7\0'+b'package robot fixture'*8
    PAD=b'\x7fELF\x02\x01\x01'+b'\0'*9+b'\x03\0\xb7\0'+b'package padd fixture'*8
    MEDIA=b'\x7fELF\x02\x01\x01'+b'\0'*9+b'\x03\0\xb7\0'+b'package mediad fixture'*8
    DEPLOYMENT={'build':'replica-0211-feetech-control.60','model_api':2,'official_version':'0.21.1','daemon_version':'fixture'}
    # 跟随识别模型的替身（真表里是 Hugging Face 上的四个文件，约 29 MB）
    MODELS={'detector/duck_detect.rknn':b'duck rknn fixture','detector/duck_detect.onnx':b'duck onnx fixture',
            'detector/person_detect.rknn':b'person rknn fixture','detector/person_detect.onnx':b'person onnx fixture'}
    # 本版四个服务的替身（AArch64 ELF 头）
    SERVICES={'service/'+name:b'\x7fELF\x02\x01\x01'+b'\0'*9+b'\x03\0\xb7\0'+('package '+name+' fixture').encode()*8
              for name in ('autod','mapd','tofd','btd')}

    def native_source(self,robot=None,source='b'*40):
        """真实的 native_update.py 原样，只在末尾补上测试替身的审核身份。"""
        robot=self.ROBOT if robot is None else robot
        return (Path(__file__).resolve().parents[2]/'studio/deploy/native_update.py').read_bytes()+(
            '\n# Synthetic package test pins only.\nREVIEWED_SHA256 = '+repr(hashlib.sha256(robot).hexdigest())+
            '\nREVIEWED_SIZE = '+repr(len(robot))+'\nSOURCE = '+repr(source)+'\nDEPLOYMENT_INFO = '+repr(self.DEPLOYMENT)+'\n').encode()

    def real_bundle_source(self,pinned=True):
        source=(Path(__file__).resolve().parents[2]/'studio/deploy/controller_bundle.py').read_bytes()
        if not pinned:return source
        pins={'ROBOTD':self.ROBOT,'PADD':self.PAD,'MEDIAD':self.MEDIA,
              **{name.split('/')[1].upper():data for name,data in self.SERVICES.items()}}
        models={name:{'sha256':hashlib.sha256(data).hexdigest(),'size':len(data)} for name,data in self.MODELS.items()}
        return source+('\n# Synthetic package test pins only.\n'+''.join(
            f'{name}_SHA256 = {hashlib.sha256(data).hexdigest()!r}\n{name}_SIZE = {len(data)!r}\n{name}_SOURCE = {"b"*40!r}\n'
            for name,data in pins.items())+
            f'DETECTOR_FILES = {{name: {{**DETECTOR_FILES[name], **pin}} for name, pin in {models!r}.items()}}\n').encode()

    # 把冻结源码里的审核身份临时换回占位值（以后出下一版时的样子），不依赖当前填的真值
    NATIVE_PLACEHOLDER=("\n# Placeholder (待冻结) pins only.\nREVIEWED_SHA256 = PENDING_SHA256\nREVIEWED_SIZE = 0\n"
                        "SOURCE = PENDING_SOURCE\nDEPLOYMENT_INFO = {'build': BUILD, '待冻结': True}\n").encode()
    BUNDLE_PLACEHOLDER=("\n# Placeholder (待冻结) pins only.\nMEDIAD_SHA256 = PENDING_SHA256\nMEDIAD_SIZE = 0\n").encode()

    def placeholder_native(self):
        return (Path(__file__).resolve().parents[2]/'studio/deploy/native_update.py').read_bytes()+self.NATIVE_PLACEHOLDER

    def test_placeholder_native_pins_refuse_packaging_with_reason(self):
        # 待冻结块还是占位值：拿什么二进制来都明确拒绝，并说明原因
        with self.assertRaisesRegex(ValueError,'待冻结'):self.build(self.ROBOT,native_source=self.placeholder_native())

    def test_placeholder_bundle_pins_refuse_packaging_with_reason(self):
        with self.assertRaisesRegex(ValueError,'待冻结'):
            self.build(self.ROBOT,native_source=self.native_source(),padd=self.PAD,mediad=self.MEDIA,
                       bundle_source=self.real_bundle_source()+self.BUNDLE_PLACEHOLDER)

    def test_any_placeholder_refuses_even_software_only_package(self):
        # 不带原生程序的软件包也不打：占位值不能随任何发布包装到鸭子上
        with self.assertRaisesRegex(ValueError,'待冻结.*REVIEWED_SHA256'):
            self.build(native_source=self.placeholder_native())
        with self.assertRaisesRegex(ValueError,'待冻结.*MEDIAD_SHA256'):
            self.build(bundle_source=self.real_bundle_source(pinned=False)+self.BUNDLE_PLACEHOLDER)
        # 真值填好的冻结源码：只带软件的包照常能打
        files=self.build(bundle_source=self.real_bundle_source(pinned=False))
        self.assertNotIn('studio/deploy/native/robotd',files)

    def frozen_artifact(self,name):
        for root in (Path('F:/chengshenzhilu/Robot/Microduck'),Path('/mnt/f/chengshenzhilu/Robot/Microduck')):
            # control.69：robotd、padd、mediad 取 79e1cb80 那一份，四个服务取 control.62 那一套（7eb719bd，逐字节相同）
            path=root/('artifacts/natives-0232-public-control69-20261211/arm64-79e1cb80' if name in ('robotd','padd-feetech','mediad')
                       else 'artifacts/runtime-0232-auto-20261204/arm64-7eb719bd')/name
            if path.is_file():return path.read_bytes()
        self.skipTest('frozen 0232 auto release artifacts not present')

    def frozen_services(self):
        for root in (Path('F:/chengshenzhilu/Robot/Microduck'),Path('/mnt/f/chengshenzhilu/Robot/Microduck')):
            folder=root/'artifacts/runtime-0232-auto-20261204/arm64-7eb719bd'
            if folder.is_dir():return folder
        self.skipTest('frozen 0232 auto release artifacts not present')

    def frozen_detectors(self):
        for root in (Path('F:/chengshenzhilu/Robot/Microduck'),Path('/mnt/f/chengshenzhilu/Robot/Microduck')):
            folder=root/'artifacts/natives-0232-test-20261204/detectors'
            if folder.is_dir():return folder
        self.skipTest('downloaded follow detector models not present')

    def test_actual_frozen_three_members_build_with_real_sources(self):
        robot,pad,media=(self.frozen_artifact(n) for n in ('robotd','padd-feetech','mediad'))
        models=self.frozen_detectors();services=self.frozen_services()
        files=self.build(robot,padd=pad,mediad=media,bundle_source=self.real_bundle_source(pinned=False),detectors=models,services=services)
        native=json.loads(files['studio/deploy/native/manifest.json'])
        bundle=json.loads(files['studio/deploy/native/controller-manifest.json'])
        self.assertEqual(native['sha256'],'7112f291fb9f3ae12704803ec0dcb868abcbe666e78866c3cb7df4f671d65d9b')
        self.assertEqual((native['size'],native['source_revision'],native['build'],native['ipc_api'],
                          native['official_version'],native['model_api']),
                         (8954608,'79e1cb804a18683d3c34d9648b591c65b9d5aa72','replica-0232-feetech-control.69',73,'0.23.2',2))
        self.assertEqual(bundle['components']['padd']['sha256'],'cf896e3e879ed00cb771d2cfd6347645856bb0e22d1921e52f8c0d58ec9281e7')
        self.assertEqual(bundle['components']['mediad']['sha256'],'50038b7aa63958f0b325390581049ae5846ead16bd86797450ecec416a7bd539')
        self.assertEqual(bundle['components']['mediad']['source_revision'],'79e1cb804a18683d3c34d9648b591c65b9d5aa72')
        # 官方情绪：随软件树走（不是发布者输入，这里的合成源码树里没有），清单里按摘要列出 26 个，就是仓库里那几份
        self.assertEqual(len(bundle['emotions']),26)
        folder=Path(__file__).resolve().parents[2]/'studio/deploy/emotions'
        for name,row in bundle['emotions'].items():
            self.assertEqual(hashlib.sha256((folder/name.split('/',1)[1]).read_bytes()).hexdigest(),row['sha256'],name)
        expected_services={'autod':'b953ad8102ff1e6b8b1073b67aaa05e177f484d25de2697143a1b025cadcc33b',
                           'mapd':'6aca9b1ee08fba1380d5daeb9a3e93fca00f41fbf96aae0a518113b0fed2b581',
                           'tofd':'2dc784905b6209f55bed94f0fc9cabd24f89552d36e7b1d859425b00eae91f8f',
                           'btd':'b007d5d36dc63398a456eb573b196849212cb4f325f62fbd12a494c7a2e1d993'}
        self.assertEqual({name:row['sha256'] for name,row in bundle['services'].items()},expected_services)
        for name,digest in expected_services.items():
            self.assertEqual(hashlib.sha256(files['studio/deploy/native/service/'+name]).hexdigest(),digest)
            self.assertEqual(bundle['services'][name]['source_revision'],'7eb719bde9520b80b6d58bcd35ba103717db5986')
        for field in ('sha256','size','source_revision','build','ipc_api'):
            self.assertEqual(bundle['components']['robotd'][field],native[field])
        self.assertEqual((files['studio/deploy/native/padd'],files['studio/deploy/native/mediad']),(pad,media))
        expected={'detector/duck_detect.rknn':'e8eb813a5c2dd8e9e1ca918190f5741b09a52b3ae7ac89cc3f1f07b97662eef4',
                  'detector/duck_detect.onnx':'ffc95dd1c4faa19e3330bf0782c0784e883b9bc81eff97d5b5eefd021ef74933',
                  'detector/person_detect.rknn':'c8f049b2a3ce1e94c9c5d114fe14b52fe7ca68c7cbdf04de3e69b4338f449e5e',
                  'detector/person_detect.onnx':'d283904872a05b7b05c7dc9af8e4bd9f7f6668e29778487b487e19295f3a177b'}
        self.assertEqual({name:row['sha256'] for name,row in bundle['detectors'].items()},expected)
        for name,digest in expected.items():
            self.assertEqual(hashlib.sha256(files['studio/deploy/native/'+name]).hexdigest(),digest)
        flip=lambda data:data[:-1]+bytes([data[-1]^1])
        for args in ((flip(robot),pad,media),(robot,flip(pad),media),(robot,pad,flip(media)),(robot,media,pad)):
            with self.subTest(),self.assertRaises(ValueError):
                self.build(args[0],padd=args[1],mediad=args[2],bundle_source=self.real_bundle_source(pinned=False),detectors=models,
                           services=services)

    def test_control48_artifact_is_a_predecessor_and_cannot_be_new_payload(self):
        artifact=Path('F:/chengshenzhilu/Robot/Microduck/artifacts/image-release-20261104/robotd-control48-aarch64')
        if not artifact.exists():
            artifact=Path('/mnt/f/chengshenzhilu/Robot/Microduck/artifacts/image-release-20261104/robotd-control48-aarch64')
        if not artifact.exists(): self.skipTest('reviewed local release input not present')
        self.assertEqual(hashlib.sha256(artifact.read_bytes()).hexdigest(),'e5ff7fb429fd0dfb762eb4da1bcc5a26b48b6d2dfdae4bb4904213e37e022ed0')
        with self.assertRaises(ValueError):self.build(artifact.read_bytes())

    def test_frozen_robotd_is_injected_with_hash_bound_manifest(self):
        files=self.build(self.ROBOT,native_source=self.native_source())
        suite=json.loads(files['suite-version.json']);manifest=json.loads(files['studio/deploy/native/manifest.json'])
        for name in ('studio/deploy/native/robotd','studio/deploy/native/manifest.json'):
            self.assertEqual(suite['files'][name],hashlib.sha256(files[name]).hexdigest())
        self.assertEqual(manifest['sha256'],hashlib.sha256(self.ROBOT).hexdigest())
        self.assertEqual(manifest['schema'],'microduck-native-payload/1')
        self.assertEqual(manifest['build'],'replica-0232-feetech-control.69')
        self.assertEqual((manifest['official_version'],manifest['model_api'],manifest['ipc_api']),('0.21.1',2,73))
        self.assertEqual(manifest['architecture'],'aarch64')
        self.assertEqual(manifest['software_version'],'2026.10.30')
        self.assertEqual(manifest['size'],len(self.ROBOT))
        self.assertEqual(manifest['supported_installed_sha256'],[
            'edf182edb7bf11aeeeedfdab98170ab2ec48a9ec18417f9b68c744b0a60c6d16',
            'febf44e2e5d4e573f4513f25a1ae6480b976c3988dd3d5e7cdfcf84d2a2d5063',
            '3dbbf1723c0315afc15fd9f28787c0cfc194622a67802adcd1f5aa397ea47422',
            '725b74cd93660a312970a44879abe5b75e8becf108499a1b8798961e48ca5f00',
            'e5ff7fb429fd0dfb762eb4da1bcc5a26b48b6d2dfdae4bb4904213e37e022ed0',
            '659436e21fb386275b35ebf9649a1f061be793b0af7b15b9c619e5933b9c5f35',
            '90bc044542296fd0e9292146c974d3303dfbcc17e3155d134e0b20552dc03f53',
            '490e477f667d3ded6afd4fe24fedbd339cbe9fda175cb67c4a754c3524361d8f',   # control.62（测试包 rt0232.2 / .3）
            '2bd923060b588fc8c9e0bdb9e7fedbc704b89aa9c6ac108e4f960ec86ba5e75c',   # control.66（2026.12.8）
            '8a789d597678766f71bb2aa2ee9674b56e16a1e2a2e1c21283299fc7646ef9d5'])  # control.68（2026.12.9 候选版）

    def test_unreviewed_bytes_are_refused(self):
        with self.assertRaises(ValueError): self.build(b'foreign binary',native_source=self.native_source())
        with self.assertRaises(ValueError): self.build(self.ROBOT+b'x',native_source=self.native_source())

    def test_published47_is_a_predecessor_and_cannot_be_new_payload(self):
        for root in (Path('F:/chengshenzhilu/Robot/Microduck'),Path('/mnt/f/chengshenzhilu/Robot/Microduck')):
            artifact=root/'artifacts/imu-independent-20261030/robotd-independent-imu-arm64'
            if artifact.is_file():break
        else:self.skipTest('published predecessor release input not present')
        self.assertEqual(hashlib.sha256(artifact.read_bytes()).hexdigest(),
            '725b74cd93660a312970a44879abe5b75e8becf108499a1b8798961e48ca5f00')
        with self.assertRaises(ValueError):self.build(artifact.read_bytes())

    def test_real_frozen_three_members_are_injected_with_consistent_api73(self):
        files=self.build(self.ROBOT,native_source=self.native_source(),padd=self.PAD,mediad=self.MEDIA,
                         bundle_source=self.real_bundle_source(),detectors=self.MODELS,services=self.SERVICES)
        native=json.loads(files['studio/deploy/native/manifest.json'])
        bundle=json.loads(files['studio/deploy/native/controller-manifest.json'])
        for field in ('sha256','size','source_revision','build','ipc_api'):
            self.assertEqual(bundle['components']['robotd'][field],native[field])
        self.assertEqual(native['ipc_api'],73)
        for name,data in self.MODELS.items():
            self.assertEqual(files['studio/deploy/native/'+name],data)
            self.assertEqual(bundle['detectors'][name]['sha256'],hashlib.sha256(data).hexdigest())
        self.assertEqual(set(bundle['components']),{'robotd','padd','mediad'})
        self.assertEqual(bundle['components']['mediad']['sha256'],hashlib.sha256(self.MEDIA).hexdigest())
        self.assertEqual(files['studio/deploy/native/mediad'],self.MEDIA)
        suite=json.loads(files['suite-version.json'])
        for name in ('robotd','manifest.json','padd','mediad','controller-manifest.json',*self.MODELS,*self.SERVICES):
            path='studio/deploy/native/'+name
            self.assertEqual(suite['files'][path],hashlib.sha256(files[path]).hexdigest())
        for name,data in self.SERVICES.items():
            self.assertEqual(files['studio/deploy/native/'+name],data)
            self.assertEqual(bundle['services'][name.split('/')[1]]['sha256'],hashlib.sha256(data).hexdigest())

    def test_follow_models_are_required_exact_and_only_from_explicit_input(self):
        native,bundle=self.native_source(),self.real_bundle_source()
        common=dict(native_source=native,padd=self.PAD,mediad=self.MEDIA,bundle_source=bundle,services=self.SERVICES)
        with self.assertRaisesRegex(ValueError,'--native-detectors'):self.build(self.ROBOT,**common)
        for models in ({**self.MODELS,'detector/person_detect.onnx':b'tampered'},
                       {k:v for k,v in self.MODELS.items() if 'person' not in k}):
            with self.subTest(),self.assertRaises(ValueError):self.build(self.ROBOT,detectors=models,**common)
        with self.assertRaises(ValueError):self.build(self.ROBOT,native_source=native,detectors=self.MODELS)
        # 冻结源码里自己带的 native/detector/ 文件不许进包
        with self.assertRaisesRegex(ValueError,'explicit publisher input'):
            self.build(self.ROBOT,detectors=self.MODELS,extra={'software/studio/deploy/native/detector/duck_detect.onnx':b'x'},**common)

    def test_real_frozen_members_reject_tampered_or_missing_bytes(self):
        bundle=self.real_bundle_source();native=self.native_source()
        flip=lambda data:data[:-1]+bytes([data[-1]^1])
        for robot,pad,media in ((flip(self.ROBOT),self.PAD,self.MEDIA),(self.ROBOT,flip(self.PAD),self.MEDIA),
                                (self.ROBOT,self.PAD,flip(self.MEDIA)),(self.ROBOT,self.PAD,None)):
            with self.subTest(robot=robot!=self.ROBOT,pad=pad!=self.PAD,media=media),self.assertRaises(ValueError):
                self.build(robot,native_source=native,padd=pad,mediad=media,bundle_source=bundle,detectors=self.MODELS,
                           services=self.SERVICES)

    def test_companion_services_are_required_exact_and_only_from_explicit_input(self):
        native,bundle=self.native_source(),self.real_bundle_source()
        common=dict(native_source=native,padd=self.PAD,mediad=self.MEDIA,bundle_source=bundle,detectors=self.MODELS)
        with self.assertRaisesRegex(ValueError,'--native-services'):self.build(self.ROBOT,**common)
        flip=lambda data:data[:-1]+bytes([data[-1]^1])
        for services in ({**self.SERVICES,'service/btd':flip(self.SERVICES['service/btd'])},
                         {**self.SERVICES,'service/tofd':self.SERVICES['service/autod']},
                         {k:v for k,v in self.SERVICES.items() if k!='service/mapd'}):
            with self.subTest(),self.assertRaises(ValueError):self.build(self.ROBOT,services=services,**common)
        # 只给服务、不给配套 padd：拒绝
        with self.assertRaises(ValueError):self.build(self.ROBOT,native_source=native,services=self.SERVICES)
        # 冻结源码里自己带的 native/service/ 文件不许进包
        with self.assertRaisesRegex(ValueError,'explicit publisher input'):
            self.build(self.ROBOT,services=self.SERVICES,extra={'software/studio/deploy/native/service/btd':b'x'},**common)
        # 服务的占位值（下一版出版前的样子）：明确拒绝打包
        with self.assertRaisesRegex(ValueError,'待冻结'):
            self.build(self.ROBOT,services=self.SERVICES,**{**common,'bundle_source':bundle+b'\nBTD_SHA256 = PENDING_SHA256\n'})
        files=self.build(self.ROBOT,services=self.SERVICES,**common)
        self.assertEqual(sorted(n for n in files if n.startswith('studio/deploy/native/service/')),
                         ['studio/deploy/native/service/'+n for n in ('autod','btd','mapd','tofd')])

    def test_native_manifest_comes_from_frozen_revision_not_builder_worktree(self):
        files=self.build(self.ROBOT,native_source=self.native_source(source='c'*40))
        self.assertEqual(json.loads(files['studio/deploy/native/manifest.json'])['source_revision'],'c'*40)

    def test_frozen_validator_cannot_be_bypassed_by_valid_builder_worktree(self):
        other=self.ROBOT+b'other build'
        with self.assertRaises(ValueError):self.build(self.ROBOT,native_source=self.native_source(other))

    def bundle_fixture(self,mediad=False):
        # Synthetic bytes test the publisher boundary, not production ELF acceptance.
        padd=b'publisher-contract-fixture'
        media=b'publisher-media-fixture'
        robot=hashlib.sha256(self.ROBOT).hexdigest()
        if not mediad:
            source=f'''import hashlib
def bundle_manifest(version,robotd,padd):
    return {{'schema':'synthetic-controller-contract/1','software_version':version,
             'padd_sha256':hashlib.sha256(padd).hexdigest(),
             'robotd_sha256':hashlib.sha256(robotd).hexdigest(),'frozen_marker':'fixture-only'}}
def validate_bundle(robotd,padd,manifest,version):
    if padd!={padd!r} or hashlib.sha256(robotd).hexdigest()!={robot!r} or manifest!=bundle_manifest(version,robotd,padd):
        raise ValueError('not the reviewed fixture inputs')
'''.encode()
            return padd,source
        source=f'''import hashlib
MEMBERS=('robotd','padd','mediad')
def bundle_manifest(version,robotd,padd,mediad):
    return {{'schema':'synthetic-controller-contract/1','software_version':version,
             'padd_sha256':hashlib.sha256(padd).hexdigest(),'mediad_sha256':hashlib.sha256(mediad).hexdigest(),
             'robotd_sha256':hashlib.sha256(robotd).hexdigest(),'frozen_marker':'fixture-only'}}
def validate_bundle(robotd,padd,manifest,version,mediad):
    if (padd!={padd!r} or mediad!={media!r} or hashlib.sha256(robotd).hexdigest()!={robot!r}
            or manifest!=bundle_manifest(version,robotd,padd,mediad)):
        raise ValueError('not the reviewed fixture inputs')
'''.encode()
        return padd,media,source

    def test_companion_requires_matching_explicit_robotd_input(self):
        padd,source=self.bundle_fixture()
        with self.assertRaises(ValueError):self.build(padd=padd,bundle_source=source)

    def test_companion_and_manifest_are_bound_to_signed_suite(self):
        padd,source=self.bundle_fixture()
        files=self.build(self.ROBOT,native_source=self.native_source(),padd=padd,bundle_source=source)
        manifest=json.loads(files['studio/deploy/native/controller-manifest.json'])
        suite=json.loads(files['suite-version.json'])
        self.assertEqual(manifest['frozen_marker'],'fixture-only')
        self.assertEqual(suite.get('contracts'),{'padd_mapping':1})
        self.assertEqual(files['studio/deploy/native/padd'],padd)
        self.assertNotIn('studio/deploy/native/mediad',files)
        for name in ('robotd','manifest.json','padd','controller-manifest.json'):
            path='studio/deploy/native/'+name
            self.assertEqual(suite['files'][path],hashlib.sha256(files[path]).hexdigest())

    def test_declared_mediad_is_required_bound_and_executable(self):
        padd,media,source=self.bundle_fixture(mediad=True)
        with self.assertRaisesRegex(ValueError,'mediad'):
            self.build(self.ROBOT,native_source=self.native_source(),padd=padd,bundle_source=source)
        files=self.build(self.ROBOT,native_source=self.native_source(),padd=padd,mediad=media,bundle_source=source)
        self.assertEqual(files['studio/deploy/native/mediad'],media)
        suite=json.loads(files['suite-version.json'])
        self.assertEqual(suite['files']['studio/deploy/native/mediad'],hashlib.sha256(media).hexdigest())
        self.assertEqual(json.loads(files['studio/deploy/native/controller-manifest.json'])['mediad_sha256'],hashlib.sha256(media).hexdigest())
        with self.assertRaises(ValueError):
            self.build(self.ROBOT,native_source=self.native_source(),padd=padd,mediad=media+b'tamper',bundle_source=source)

    def test_undeclared_or_orphan_mediad_is_refused(self):
        padd,source=self.bundle_fixture()
        with self.assertRaisesRegex(ValueError,'mediad'):
            self.build(self.ROBOT,native_source=self.native_source(),padd=padd,mediad=b'media',bundle_source=source)
        with self.assertRaisesRegex(ValueError,'mediad'):
            self.build(self.ROBOT,native_source=self.native_source(),mediad=b'media')

    def test_unreviewed_companion_is_refused_by_frozen_validator(self):
        padd,source=self.bundle_fixture()
        with self.assertRaises(ValueError):self.build(self.ROBOT,native_source=self.native_source(),padd=padd+b'tamper',bundle_source=source)

    def test_mediad_cannot_be_injected_by_git_archive_without_explicit_input(self):
        with self.assertRaises(ValueError):
            self.build(extra={'software/studio/deploy/native/mediad':b'foreign'})

    def test_companion_cannot_be_injected_by_git_archive_without_explicit_input(self):
        with self.assertRaises(ValueError):
            self.build(extra={'software/studio/deploy/native/padd':b'foreign'})

    def test_new_voice_contract_survives_future_software_only_update(self):
        files=self.build(voice_source=b'PADD_MAPPING_CONTRACT = 1\n')
        self.assertEqual(json.loads(files['suite-version.json']).get('contracts'),{'padd_mapping':1})

    def test_companion_requires_explicit_voice_contract_and_reader(self):
        padd,source=self.bundle_fixture()
        for kwargs in ({'voice_source':b'# legacy voice\n'},{'reader':False}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                self.build(self.ROBOT,native_source=self.native_source(),padd=padd,bundle_source=source,**kwargs)

    def test_voice_contract_is_strict_and_never_executes_voice_module(self):
        files=self.build(voice_source=b'PADD_MAPPING_CONTRACT = 1\nraise RuntimeError("must not execute voice")\n')
        self.assertEqual(json.loads(files['suite-version.json']).get('contracts'),{'padd_mapping':1})
        for declaration in (b'True',b'2',b'get_contract()'):
            with self.subTest(value=declaration),self.assertRaises(ValueError):
                self.build(voice_source=b'PADD_MAPPING_CONTRACT = '+declaration+b'\n')

    def test_nested_legacy_voice_cannot_replace_declared_root_consumer(self):
        voice=b'PADD_MAPPING_CONTRACT = 1\n'
        files=self.build(voice_source=voice,extra={
            'software/duck-echo/legacy/duck_echo.py':b'LEGACY = True\n',
            'software/duck-echo/legacy/pad_mapping.py':b'# legacy reader\n'})
        self.assertEqual(files['duck-echo/duck_echo.py'],voice)
        self.assertEqual(files['duck-echo/pad_mapping.py'],b'# synthetic reader boundary\n')

    def test_duplicate_runtime_target_is_refused_before_signing(self):
        buffer=io.BytesIO(self.frozen(extra={'software/studio/web/app.js':b'first'}))
        with tarfile.open(fileobj=buffer,mode='a') as archive:
            info=tarfile.TarInfo('software/studio/web/app.js');info.size=6
            archive.addfile(info,io.BytesIO(b'second'))
        with mock.patch.object(self,'frozen',return_value=buffer.getvalue()),self.assertRaises(ValueError):
            self.build()


if __name__=='__main__':unittest.main()
