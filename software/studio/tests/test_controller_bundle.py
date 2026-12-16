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
# 2026.12.3 发布的配套驱动代码原样（git 9b4accc9 = 82a74b1d，control.60，第 2 种布局）。同样拿它真的装一遍，
# 得到老代码写出的 .60 记录，再交给本版代码。
PUBLISHED60_SOURCE=Path(__file__).resolve().parent/'fixtures/controller_bundle_20261203.py'
spec=importlib.util.spec_from_file_location('controller_bundle_20261203',PUBLISHED60_SOURCE)
OLD60_C=importlib.util.module_from_spec(spec);spec.loader.exec_module(OLD60_C)
# 2026.12.4-rt0232.1 测试包的配套驱动代码原样（git 1c7a61fa，control.61，第 3 种布局）。同样拿它真的装一遍，
# 得到老代码写出的 .61 记录，再交给本版代码。
PUBLISHED61_SOURCE=Path(__file__).resolve().parent/'fixtures/controller_bundle_20261204.py'
spec=importlib.util.spec_from_file_location('controller_bundle_20261204',PUBLISHED61_SOURCE)
OLD61_C=importlib.util.module_from_spec(spec);spec.loader.exec_module(OLD61_C)
# 2026.12.4-rt0232.2 / .3 测试包的配套驱动代码原样（git 68707fee，control.62，第 4 种布局）。同样拿它真的装一遍，
# 得到老代码写出的 .62 记录，再交给本版代码。
PUBLISHED62_SOURCE=Path(__file__).resolve().parent/'fixtures/controller_bundle_20261205.py'
spec=importlib.util.spec_from_file_location('controller_bundle_20261205',PUBLISHED62_SOURCE)
OLD62_C=importlib.util.module_from_spec(spec);spec.loader.exec_module(OLD62_C)

OLD_PAD,NEW_PAD,MEDIA=legacy.elf(b'pad-old'),legacy.elf(b'pad-new'),legacy.elf(b'media-preserved')
# .48 那一套的替身：padd dc1c（自己也写映射运行时）、mediad 0417 就是 MEDIA
PAD48,NEW_MEDIA,C48=legacy.elf(b'pad-control48'),legacy.elf(b'media-new'),legacy.CONTROL48
# .60 那一套的替身（2026.12.3 装的：robotd、padd 也写映射运行时、mediad 也换了）
C60,PAD60,MEDIA60=legacy.elf(b'control60'),legacy.elf(b'pad-control60'),legacy.elf(b'media-control60')
DEPLOYMENT60_FIXTURE={'build':'replica-0211-feetech-control.60','model_api':2,'official_version':'0.21.1'}
# .61 那一套的替身（2026.12.4-rt0232.1 测试包装的：robotd、padd、mediad，外加跟随模型）
C61,PAD61,MEDIA61=legacy.elf(b'control61'),legacy.elf(b'pad-control61'),legacy.elf(b'media-control61')
DEPLOYMENT61_FIXTURE={'build':'replica-0232-feetech-control.61','model_api':2,'official_version':'0.23.2'}
# .62 那一套的替身（测试包 2026.12.4-rt0232.2 / .3 装的）：padd 和四个服务跟本版同一份，robotd、mediad 是老的
C62,MEDIA62=legacy.elf(b'control62'),legacy.elf(b'media-control62')
DEPLOYMENT62_FIXTURE={'build':'replica-0232-feetech-control.62','model_api':2,'official_version':'0.23.2'}
# .66 那一套的替身（2026.12.8 装的 / 2026.12.8 镜像出厂带的）：robotd、padd（真卡上是 .62 那份，也写映射运行时）、mediad
# 都跟本版不是同一份；四个服务跟本版同一份（tests/test_controller_bundle_control68.py 用）
C66,PAD66,MEDIA66=legacy.elf(b'control66'),legacy.elf(b'pad-control66'),legacy.elf(b'media-control66')
DEPLOYMENT66_FIXTURE={'build':'replica-0232-feetech-control.66','model_api':2,'official_version':'0.23.2'}
# .68 那一套的替身（2026.12.9 候选版装的；第 6 种布局，情绪文件跟本版同一份）：robotd、padd（也写映射运行时）、mediad 都跟本版
# 不是同一份；四个服务跟本版同一份（tests/test_controller_bundle_control69.py 用）
C68,PAD68,MEDIA68=legacy.elf(b'control68'),legacy.elf(b'pad-control68'),legacy.elf(b'media-control68')
DEPLOYMENT68_FIXTURE={'build':'replica-0232-feetech-control.68','model_api':2,'official_version':'0.23.2'}
# 本版四个服务的替身（AArch64 ELF 头 + 名字）
SERVICES={name:legacy.elf(('service-'+name).encode()) for name in ('autod','mapd','tofd','btd')}
# 卡上 0.15.1 原来的 tofd / btd（官方发布目录里，事务不碰）
OFFICIAL_BIN={'tofd':'/opt/robot/daemon/current/bin/tofd','btd':'/opt/robot/daemon/current/bin/btd'}
# 跟随识别模型的替身：小文件，路径和真表一样的布局
MODELS={'detector/duck_detect.rknn':b'duck-rknn','detector/duck_detect.onnx':b'duck-onnx',
        'detector/person_detect.rknn':b'person-rknn','detector/person_detect.onnx':b'person-onnx'}
# 官方情绪文件的替身（第 6 种布局）：名字和真表一样，内容是小字节
EMOTION_DATA={name:('emotion fixture '+name).encode() for name in (C.EMOTION_FILES if C else ())}
SHA=lambda data:hashlib.sha256(data).hexdigest()
DEPLOYMENT47={'build':'0791fcd-feetech-qinmo-control.47','model_api':2,'official_version':'0.15.1'}


@unittest.skipUnless(hasattr(__import__('socket'),'AF_UNIX') and os.name=='posix','needs AF_UNIX')
class MediaHelloWire(unittest.TestCase):
    """media_hello 发出去的那一行：协议要求的 api_version 要在（真 mediad 的回答见 tests/test_real_daemons.py）。"""
    def test_hello_line_carries_api_version_and_any_positive_api_is_accepted(self):
        import socket,threading
        folder=tempfile.mkdtemp(prefix='media-hello-');self.addCleanup(__import__('shutil').rmtree,folder,True)
        path=os.path.join(folder,'media.sock');seen=[]
        server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);server.bind(path);server.listen(1);self.addCleanup(server.close)
        def answer(api):
            connection,_=server.accept()
            with connection:
                data=b''
                while b'\n' not in data:data+=connection.recv(4096)
                seen.append(json.loads(data))
                connection.sendall(json.dumps({'jsonrpc':'2.0','id':1,'result':{'api_version':api}}).encode()+b'\n')
        for api in (40,62,73):
            thread=threading.Thread(target=answer,args=(api,));thread.start()
            self.assertEqual(C.media_hello(path),api);thread.join(5)
        self.assertEqual(seen[0],{'jsonrpc':'2.0','id':1,'method':'hello','params':{'api_version':C.ROBOTD_IPC_API}})


class PublishedContract(unittest.TestCase):
    def test_target_robotd_identity_matches_native_update_and_api73(self):
        self.assertEqual((C.ROBOTD_SHA256,C.ROBOTD_SIZE,C.ROBOTD_SOURCE,C.ROBOTD_BUILD),
                         (legacy.N.REVIEWED_SHA256,legacy.N.REVIEWED_SIZE,legacy.N.SOURCE,legacy.N.BUILD))
        self.assertEqual(C.ROBOTD_BUILD,'replica-0232-feetech-control.69')
        self.assertEqual((C.ROBOTD_IPC_API,legacy.N.IPC_API),(73,73))
        self.assertEqual(C.bundle_manifest('2026.12.4',b'',b'',b'')['components']['robotd']['ipc_api'],73)

    def test_pending_block_is_obvious_and_refused_with_reason(self):
        # 以后出下一版时先换回占位值：任何校验都明确说「待冻结」，不靠占位值本身碰巧对不上
        self.assertEqual(C.pending_pins(),[])
        placeholders={p+s:v for p in ('ROBOTD','PADD','MEDIAD') for s,v in (('_SHA256',C.PENDING_SHA256),('_SIZE',0),('_SOURCE',C.PENDING_SOURCE))}
        with mock.patch.multiple(C,**placeholders):
            self.assertEqual(set(C.pending_pins()),set(placeholders))
        with mock.patch.multiple(C,MEDIAD_SHA256='0'*64,MEDIAD_SIZE=0),self.assertRaisesRegex(ValueError,'待冻结.*MEDIAD_SHA256'):
            C.validate_bundle(C48,PAD48,{},'2026.12.2',MEDIA)
        self.assertEqual(C.MEMBERS,('robotd','padd','mediad'))
        # 四个服务也在待冻结块里：任何一项是占位值都不能打包
        service_placeholders={c['pin']+'_SHA256':C.PENDING_SHA256 for c in C.SERVICE_COMPONENTS}
        with mock.patch.multiple(C,**service_placeholders):
            self.assertEqual(set(C.pending_pins()),set(service_placeholders))
            with self.assertRaisesRegex(ValueError,'待冻结'):C.validate_services({})
        self.assertEqual(C.SERVICE_MEMBERS,('autod','mapd','tofd','btd'))

    def test_published48_vector_and_accepted_predecessors_are_exact(self):
        self.assertEqual(C.VECTOR_48,{'robotd':'e5ff7fb429fd0dfb762eb4da1bcc5a26b48b6d2dfdae4bb4904213e37e022ed0',
            'padd':'dc1c7043a108964583fc09a11e3d6f87a25e259c346f7ce9154e77500a0881ec',
            'mediad':'0417c8c2dc5a63dd2e1c2a65d652f31609c232abab95d50e4acbd1faab0f742b'})
        # .60 那一套就是 2026.12.3 定版的三件（artifacts/runtime-0211-laser-auto-20261130/arm64-4334c533）
        self.assertEqual(C.VECTOR_60,{'robotd':'659436e21fb386275b35ebf9649a1f061be793b0af7b15b9c619e5933b9c5f35',
            'padd':'b125c9faab6b0f5784a76a466e7042a33101e2c62c950b51235a6fa254bee7ce',
            'mediad':'d0f19e99f443f01ea1553c6a3877d59481db4cd2b65bf83d865fc7419fa3165f'})
        self.assertEqual((OLD60_C.ROBOTD_SHA256,OLD60_C.PADD_SHA256,OLD60_C.MEDIAD_SHA256),
                         (C.VECTOR_60['robotd'],C.VECTOR_60['padd'],C.VECTOR_60['mediad']))
        # .61 那一套就是 2026.12.4-rt0232.1 测试包的三件（artifacts/runtime-0232-feetech-20261204/arm64-2136e50b）
        self.assertEqual(C.VECTOR_61,{'robotd':'90bc044542296fd0e9292146c974d3303dfbcc17e3155d134e0b20552dc03f53',
            'padd':'550828c3906be3cd0907d53fb8948806fcf5d4ff46451066a570c61139207f62',
            'mediad':'ff09fda7a593606ef26705c3263eddf5e9729ea7888ce5ab0d0b8b8e88bd89c3'})
        self.assertEqual((OLD61_C.ROBOTD_SHA256,OLD61_C.PADD_SHA256,OLD61_C.MEDIAD_SHA256),
                         (C.VECTOR_61['robotd'],C.VECTOR_61['padd'],C.VECTOR_61['mediad']))
        # .62 那一套就是测试包 2026.12.4-rt0232.2 / .3 的（artifacts/runtime-0232-auto-20261204/arm64-7eb719bd）：
        # padd 和四个服务跟本版逐字节相同，robotd、mediad 是老的
        self.assertEqual(C.VECTOR_62,{'robotd':'490e477f667d3ded6afd4fe24fedbd339cbe9fda175cb67c4a754c3524361d8f',
            'padd':'78b8e4ae63420e76a63c39e99955cffbe5350526a4e0c741f41997f4b0128e71',
            'mediad':'ef03eb21de92ed9a337b4be76e17ca272f3dff4611057dbab3c1779056900f23'})
        self.assertEqual((OLD62_C.ROBOTD_SHA256,OLD62_C.PADD_SHA256,OLD62_C.MEDIAD_SHA256),
                         (C.VECTOR_62['robotd'],C.VECTOR_62['padd'],C.VECTOR_62['mediad']))
        # .62 的 padd 就是 .66 那份（.68 起的 padd 是新的：按键设置）
        self.assertEqual(C.VECTOR_62['padd'],C.VECTOR_66['padd']);self.assertNotEqual(C.VECTOR_62['padd'],C.PADD_SHA256)
        self.assertNotEqual(C.VECTOR_62['mediad'],C.MEDIAD_SHA256)
        self.assertEqual(C.vectors()[C.VECTOR_62['robotd']]['services'],OLD62_C.vectors()[C.VECTOR_62['robotd']]['services'])
        self.assertEqual(C.SUPPORTED_PADD_SHA256,('85fc8051df2ce496abf32bbb5eba3c94c44d875365a8f33a2f53f90facba90db',
                                                  'dc1c7043a108964583fc09a11e3d6f87a25e259c346f7ce9154e77500a0881ec',
                                                  'b125c9faab6b0f5784a76a466e7042a33101e2c62c950b51235a6fa254bee7ce',
                                                  '550828c3906be3cd0907d53fb8948806fcf5d4ff46451066a570c61139207f62'))
        self.assertEqual(C.SUPPORTED_MEDIAD_SHA256,('0417c8c2dc5a63dd2e1c2a65d652f31609c232abab95d50e4acbd1faab0f742b',
                                                    'd0f19e99f443f01ea1553c6a3877d59481db4cd2b65bf83d865fc7419fa3165f',
                                                    'ff09fda7a593606ef26705c3263eddf5e9729ea7888ce5ab0d0b8b8e88bd89c3',
                                                    'ef03eb21de92ed9a337b4be76e17ca272f3dff4611057dbab3c1779056900f23',
                                                    '6e33b3fe1072a7bc694990c708b918593fb5ba8c987a448850b5f54c4cb7276b',
                                                    '439245029ce625f89902db323b251394ceac92fedca214b37b2f218ec62099b8'))
        self.assertEqual(C.RUNTIME_WRITING_PADD_SHA256,(C.VECTOR_48['padd'],C.VECTOR_60['padd'],C.VECTOR_61['padd'],C.VECTOR_66['padd'],
                                                        C.VECTOR_68['padd']))
        self.assertEqual(C.PAIRED_PADD_SHA256,{C.VECTOR_66['robotd']:C.VECTOR_66['padd'],C.VECTOR_68['robotd']:C.VECTOR_68['padd']})
        for vector,api in ((C.VECTOR_48,43),(C.VECTOR_60,62),(C.VECTOR_61,73),(C.VECTOR_62,73),(C.VECTOR_66,73),(C.VECTOR_68,73)):
            self.assertIn(vector['robotd'],legacy.N.SUPPORTED_SHA256)
            self.assertEqual(legacy.N.PREDECESSOR_IPC_API[vector['robotd']],api)
        # .48 是直接升级的前一版；.47、.60、.61、.62 要先恢复（这样本版恢复时回到的是原来的驱动）
        vectors=C.vectors()
        self.assertTrue(vectors[C.VECTOR_48['robotd']]['direct']);self.assertFalse(vectors[C.LEGACY_ROBOTD_SHA256]['direct'])
        self.assertFalse(vectors[C.VECTOR_60['robotd']]['direct']);self.assertFalse(vectors[C.VECTOR_61['robotd']]['direct'])
        self.assertFalse(vectors[C.VECTOR_62['robotd']]['direct']);self.assertTrue(vectors[C.VECTOR_66['robotd']]['direct'])
        self.assertTrue(vectors[C.VECTOR_68['robotd']]['direct'])
        self.assertEqual({k:v['layout'] for k,v in vectors.items()},{C.LEGACY_ROBOTD_SHA256:1,C.VECTOR_48['robotd']:1,
                                                                    C.VECTOR_60['robotd']:2,C.VECTOR_61['robotd']:3,
                                                                    C.VECTOR_62['robotd']:4,C.VECTOR_66['robotd']:5,
                                                                    C.VECTOR_68['robotd']:6,C.ROBOTD_SHA256:6})
        self.assertEqual(C.BundleTransaction.restore_updaters(),
                         (C.ROBOTD_SHA256,C.VECTOR_68['robotd'],C.VECTOR_66['robotd'],C.VECTOR_62['robotd'],C.VECTOR_61['robotd'],C.VECTOR_60['robotd'],
                          C.VECTOR_48['robotd']))
        self.assertIn('.61',C.PREDECESSOR_PROCEDURE);self.assertIn('.62',C.PREDECESSOR_PROCEDURE)

    def test_component_table_declares_every_field_for_the_next_step(self):
        fields={'name','path','pin','mode','uid','gid','service','user','unit','sysusers','enable','absent_ok','health'}
        for component in C.COMPONENTS:
            self.assertEqual(set(component),fields)
            self.assertEqual((component['mode'],component['uid'],component['gid']),(0o755,0,0))
        self.assertEqual([c['path'] for c in C.COMPONENTS],[C.ROBOTD,C.PADD,C.MEDIAD])
        self.assertEqual(C.BundleTransaction.paths(None)[:3],(C.ROBOTD,C.PADD,C.MEDIAD))
        self.assertEqual(C.BundleTransaction.paths(None,1),(C.ROBOTD,C.PADD,*C.UNITS,C.VOICE_GUARD,C.COMPAT))
        # 第 2 种布局（2026.12.3 写的 .60 记录）必须和那一版逐项相同；第 3 种只在后面接新东西
        self.assertEqual(C.BundleTransaction.paths(None,2),OLD60_C.BundleTransaction.paths(None))
        self.assertEqual(C.BundleTransaction.paths(None)[:len(C.BundleTransaction.paths(None,2))],C.BundleTransaction.paths(None,2))
        self.assertEqual(C.BundleTransaction.support(2),OLD60_C.BundleTransaction.support())
        # 第 3 种布局（测试包 2026.12.4-rt0232.1 写的 .61 记录）同样逐项相同；第 4 种只在后面接新东西
        self.assertEqual(C.BundleTransaction.paths(None,3),OLD61_C.BundleTransaction.paths(None))
        self.assertEqual(C.BundleTransaction.support(3),OLD61_C.BundleTransaction.support())
        self.assertEqual(C.BundleTransaction.paths(None)[:len(C.BundleTransaction.paths(None,3))],C.BundleTransaction.paths(None,3))
        self.assertEqual(C.BundleTransaction.paths(None,5)[len(C.BundleTransaction.paths(None,3)):],
            (C.AUTOD,C.MAPD,C.TOFD,C.BTD,'/etc/systemd/system/autod.service','/etc/systemd/system/mapd.service',
             '/usr/lib/sysusers.d/autod.conf','/usr/lib/sysusers.d/mapd.conf',
             *('/etc/systemd/system/'+u+'.service.d/'+C.DROPIN for u in ('autod','mapd','tofd','btd')),
             '/etc/systemd/system/multi-user.target.d/'+C.DROPIN,
             '/opt/robot/detector/duck/current/NOTICE.txt','/opt/robot/detector/person/current/NOTICE.txt'))
        # 第 4 种布局（测试包 rt0232.2 / .3 写的 .62 记录）逐项相同；第 5 种（2026.12.8）只在最后接两份许可说明；
        # 第 6 种（control.68 起，本版也是）再接情绪文件和它们的许可说明（和 2026.12.8 的逐项对照在 tests/test_controller_bundle_control68.py，
        # 和 2026.12.9 候选版 .68 的在 tests/test_controller_bundle_control69.py）
        self.assertEqual(C.LAYOUT,6)
        self.assertEqual(C.BundleTransaction.paths(None,4),OLD62_C.BundleTransaction.paths(None))
        self.assertEqual(C.BundleTransaction.support(4),OLD62_C.BundleTransaction.support())
        self.assertEqual(C.BundleTransaction.paths(None,5),(*C.BundleTransaction.paths(None,4),*C.DETECTOR_NOTICES))
        self.assertEqual(C.BundleTransaction.support(5),{**C.BundleTransaction.support(4),**C.DETECTOR_NOTICES})
        self.assertEqual(C.BundleTransaction.paths(None),(*C.BundleTransaction.paths(None,5),
                         *(row['path'] for row in C.EMOTION_FILES.values()),C.EMOTION_NOTICE_PATH))
        self.assertEqual(C.BundleTransaction.support(),{**C.BundleTransaction.support(5),C.EMOTION_NOTICE_PATH:C.EMOTION_NOTICE})
        self.assertEqual(C.services_of(3),C.SERVICES);self.assertEqual(C.services_of(4),(*C.SERVICES,'autod','mapd','tofd','btd'))
        self.assertEqual(C.services_of(5),C.services_of(4));self.assertEqual(C.services_of(6),C.services_of(4))
        self.assertIn('zzzz-replica-netpad.conf',C.KNOWN_OVERRIDES['padd'])

    def test_frozen_identities_match_the_actual_release_artifacts(self):
        source='7eb719bde9520b80b6d58bcd35ba103717db5986'
        # control.69：robotd、padd、mediad 三件来自源码提交 79e1cb80（robotd / mediad 仍是一对）；四个服务跟 control.62 同一份
        pair='79e1cb804a18683d3c34d9648b591c65b9d5aa72'
        self.assertEqual((C.ROBOTD_SHA256,C.ROBOTD_SIZE,C.ROBOTD_SOURCE),
            ('7112f291fb9f3ae12704803ec0dcb868abcbe666e78866c3cb7df4f671d65d9b',8954608,pair))
        self.assertEqual((C.PADD_SHA256,C.PADD_SIZE,C.PADD_SOURCE),
            ('cf896e3e879ed00cb771d2cfd6347645856bb0e22d1921e52f8c0d58ec9281e7',5192712,pair))
        self.assertEqual((C.MEDIAD_SHA256,C.MEDIAD_SIZE,C.MEDIAD_SOURCE),
            ('50038b7aa63958f0b325390581049ae5846ead16bd86797450ecec416a7bd539',12523784,pair))
        self.assertEqual({c['name']:C.pin(c) for c in C.SERVICE_COMPONENTS},{
            'autod':('b953ad8102ff1e6b8b1073b67aaa05e177f484d25de2697143a1b025cadcc33b',3811616,source),
            'mapd':('6aca9b1ee08fba1380d5daeb9a3e93fca00f41fbf96aae0a518113b0fed2b581',4635984,source),
            'tofd':('2dc784905b6209f55bed94f0fc9cabd24f89552d36e7b1d859425b00eae91f8f',4349232,source),
            'btd':('b007d5d36dc63398a456eb573b196849212cb4f325f62fbd12a494c7a2e1d993',8165544,source)})
        # 官方单元 / sysusers 逐字节就是定版产物 systemd/ 下那几份（SHA256SUMS.extra）
        self.assertEqual({path:SHA(body) for path,body in C.NEW_UNITS.items()},{
            '/etc/systemd/system/autod.service':'29f086bf50dc3edb168c9119758f61873a9c92f555dfa1f2461e9777794d80f7',
            '/etc/systemd/system/mapd.service':'9b507cbf7302e0fdc72499fa6be0959483116291c12625875bb203579d802a24',
            '/usr/lib/sysusers.d/autod.conf':'4458ce660ea804cb58c194c1e8d2bc619b2abdc58a22ac9df7e7ce688e42faee',
            '/usr/lib/sysusers.d/mapd.conf':'4ce211629f3c5ba376bbb2ae475749cee48edf4579a5ee2171c32cf9d76d65a1'})
        for root in (Path('F:/chengshenzhilu/Robot/Microduck'),Path('/mnt/f/chengshenzhilu/Robot/Microduck')):
            folder=root/'artifacts/runtime-0232-auto-20261204/arm64-7eb719bd'
            if folder.is_dir():break
        else:self.skipTest('frozen 0232 auto release artifacts not present')
        public=root/'artifacts/natives-0232-public-control69-20261211/arm64-79e1cb80'
        if not public.is_dir():self.skipTest('frozen control.69 release artifacts not present')
        robot,pad,media=((public/name).read_bytes() for name in ('robotd','padd-feetech','mediad'))
        # 2026.12.9 候选版的 .68 那一套（artifacts/natives-0232-public-control68-20261209/arm64-19116235）现在是可以被替换下来的旧程序
        old68=root/'artifacts/natives-0232-public-control68-20261209/arm64-19116235'
        if old68.is_dir():
            self.assertEqual([SHA((old68/name).read_bytes()) for name in ('robotd','padd-feetech','mediad')],
                             [C.VECTOR_68['robotd'],C.VECTOR_68['padd'],C.VECTOR_68['mediad']])
        # 2026.12.8 的 .66 那一套（artifacts/runtime-0232-public-20261207/arm64-898e996f）现在是可以被替换下来的旧程序
        old66=root/'artifacts/runtime-0232-public-20261207/arm64-898e996f'
        if old66.is_dir():
            self.assertEqual([SHA((old66/name).read_bytes()) for name in ('robotd','padd-feetech','mediad')],
                             [C.VECTOR_66['robotd'],C.VECTOR_66['padd'],C.VECTOR_66['mediad']])
        self.assertEqual([SHA((folder/name).read_bytes()) for name in ('robotd','mediad')],[C.VECTOR_62['robotd'],C.VECTOR_62['mediad']])
        manifest=C.bundle_manifest('2026.12.4',robot,pad,media)
        C.validate_bundle(robot,pad,manifest,'2026.12.4',media)
        legacy.N.validate_payload(robot,legacy.N.native_manifest('2026.12.4',robot),'2026.12.4')
        for name,value in manifest['components'].items():
            self.assertEqual(value['source_revision'],pair,name)
        # robotd 和 mediad 只能成对：老 mediad 配新 robotd 不行
        with self.assertRaises(ValueError):C.validate_bundle(robot,pad,manifest,'2026.12.4',(folder/'mediad').read_bytes())
        with self.assertRaises(ValueError):C.validate_bundle(robot,media,manifest,'2026.12.4',pad)
        services={'service/'+name:(folder/name).read_bytes() for name in C.SERVICE_MEMBERS}
        C.validate_services(services)
        with self.assertRaises(ValueError):C.validate_services({**services,'service/tofd':services['service/btd']})
        with self.assertRaises(ValueError):C.validate_services({k:v for k,v in services.items() if k!='service/mapd'})
        self.assertEqual({path:SHA((folder/'systemd'/name).read_bytes()) for path,name in (
            ('/etc/systemd/system/autod.service','autod.service'),('/etc/systemd/system/mapd.service','mapd.service'),
            ('/usr/lib/sysusers.d/autod.conf','autod.sysusers.conf'),('/usr/lib/sysusers.d/mapd.conf','mapd.sysusers.conf'))},
            {path:SHA(body) for path,body in C.NEW_UNITS.items()})
        self.assertEqual(json.loads((public/'deployment-info.json').read_text(encoding='utf-8')),legacy.N.DEPLOYMENT_INFO)
        # .61 和 .60 的三件现在是可以被替换下来的旧程序，不是本版
        for directory,vector in (('artifacts/runtime-0232-feetech-20261204/arm64-2136e50b',C.VECTOR_61),
                                 ('artifacts/runtime-0211-laser-auto-20261130/arm64-4334c533',C.VECTOR_60)):
            old=root/directory
            if old.is_dir():
                self.assertEqual([SHA((old/name).read_bytes()) for name in ('robotd','padd-feetech','mediad')],
                                 [vector['robotd'],vector['padd'],vector['mediad']])

    def test_follow_detector_models_are_the_pinned_hub_files(self):
        self.assertEqual(sorted(C.DETECTOR_FILES),['detector/duck_detect.onnx','detector/duck_detect.rknn',
                                                   'detector/person_detect.onnx','detector/person_detect.rknn'])
        self.assertEqual({row['path'] for row in C.DETECTOR_FILES.values()},
            {'/opt/robot/detector/duck/current/duck_detect.rknn','/opt/robot/detector/duck/current/duck_detect.onnx',
             '/opt/robot/detector/person/current/person_detect.rknn','/opt/robot/detector/person/current/person_detect.onnx'})
        self.assertLess(sum(row['size'] for row in C.DETECTOR_FILES.values()),30*1000*1000)
        self.assertEqual({row['name']:row['license'] for row in C.DETECTORS},{'duck':'apache-2.0','person':'agpl-3.0'})
        for path,body in C.DETECTOR_SOURCES.items():
            self.assertTrue(path.endswith('/current/.source'));self.assertIn(b'license=',body);self.assertIn(b'repo=pollen-robotics/',body)

    def test_follow_detector_models_ship_a_license_notice_on_the_card_and_in_the_package(self):
        # 发布前定的：两个模型都按 AGPL-3.0（person 是 Ultralytics YOLO11 权重；duck 从 YOLO11n 派生），卡上模型目录里有 NOTICE.txt，
        # 写明许可、来源（按提交固定的 Hugging Face 地址）和每个文件的 sha256；升级包里另有一份同样的文字
        self.assertEqual(set(C.DETECTOR_NOTICES),{'/opt/robot/detector/duck/current/NOTICE.txt','/opt/robot/detector/person/current/NOTICE.txt'})
        for row in C.DETECTORS:
            body=C.DETECTOR_NOTICES[C.DETECTOR_ROOT+'/'+row['name']+'/current/NOTICE.txt'].decode('utf-8')
            self.assertIn('AGPL-3.0',body)
            self.assertIn('https://huggingface.co/'+row['repo']+'/tree/'+row['revision'],body)
            for name,digest,size in row['files']:
                self.assertIn(name+'  '+digest,body)
                self.assertIn('https://huggingface.co/'+row['repo']+'/resolve/'+row['revision']+'/'+name,body)
        self.assertIn('YOLO11n',C.DETECTOR_NOTICES['/opt/robot/detector/duck/current/NOTICE.txt'].decode('utf-8'))
        document=(Path(__file__).resolve().parents[1]/'deploy/detector-models-NOTICE.txt').read_text(encoding='utf-8')
        for body in C.DETECTOR_NOTICES.values():self.assertIn(body.decode('utf-8'),document)
        self.assertIn(b'ORT_DYLIB_PATH=/opt/robot/feetech-ft5-r5/onnxruntime/libonnxruntime.so.1.28.0',C.ORT_DROPIN_BYTES)
        self.assertTrue(C.ORT_DROPIN.startswith('/etc/systemd/system/mediad.service.d/'))
        self.assertNotIn(C.ORT_DROPIN,C.UNITS)
        for root in (Path('F:/chengshenzhilu/Robot/Microduck'),Path('/mnt/f/chengshenzhilu/Robot/Microduck')):
            folder=root/'artifacts/natives-0232-test-20261204/detectors'
            if folder.is_dir():break
        else:self.skipTest('downloaded detector models not present')
        models={name:(folder/name.rsplit('/',1)[1]).read_bytes() for name in C.DETECTOR_FILES}
        C.validate_detectors(models)
        with self.assertRaises(ValueError):C.validate_detectors({**models,'detector/duck_detect.onnx':models['detector/person_detect.onnx']})
        with self.assertRaises(ValueError):C.validate_detectors({k:v for k,v in models.items() if 'person' not in k})

    def test_published_fixture_is_the_exact_released_module(self):
        # Windows 检出可能把换行改成 CRLF：按 LF 算摘要，和发布包里的那份逐字节对照
        self.assertEqual(SHA(PUBLISHED_SOURCE.read_bytes().replace(b'\r\n',b'\n')),
                         '08788373ac7b253d4b32503aef16e5f13f38862f61bdc125a5af00d59833b060')
        # 2026.12.3（git 9b4accc9 / 82a74b1d 的 software/studio/deploy/controller_bundle.py）
        self.assertEqual(SHA(PUBLISHED60_SOURCE.read_bytes().replace(b'\r\n',b'\n')),
                         'be12e492682504b867a7879acbf9827c6b61ad803fe01422d79c02f59d7208df')
        # 2026.12.4-rt0232.1 测试包（git 1c7a61fa 的 software/studio/deploy/controller_bundle.py，blob fa7b4210）
        self.assertEqual(SHA(PUBLISHED61_SOURCE.read_bytes().replace(b'\r\n',b'\n')),
                         'f26c7c45cafa068e5972074f5cf9336ec754da5b3fe116568e22550bdf27984a')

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
        SUPPORTED_PADD_SHA256=(SHA(OLD_PAD),SHA(PAD48),SHA(PAD60),SHA(PAD61)),
        SUPPORTED_MEDIAD_SHA256=(SHA(MEDIA),SHA(MEDIA60),SHA(MEDIA61)),
        RUNTIME_WRITING_PADD_SHA256=(SHA(PAD48),SHA(PAD60),SHA(PAD61)),
        VECTOR_48={'robotd':SHA(C48),'padd':SHA(PAD48),'mediad':SHA(MEDIA)},
        VECTOR_60={'robotd':SHA(C60),'padd':SHA(PAD60),'mediad':SHA(MEDIA60)},
        VECTOR_61={'robotd':SHA(C61),'padd':SHA(PAD61),'mediad':SHA(MEDIA61)},
        **{name.upper()+suffix:value for name,data in SERVICES.items()
           for suffix,value in (('_SHA256',SHA(data)),('_SIZE',len(data)),('_SOURCE','e'*40))},
        DETECTOR_FILES={name:{**C.DETECTOR_FILES[name],'sha256':SHA(data),'size':len(data)} for name,data in MODELS.items()},
        EMOTION_FILES={name:{**C.EMOTION_FILES[name],'sha256':SHA(data),'size':len(data)} for name,data in EMOTION_DATA.items()})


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
        self.assertEqual(manifest['components']['mediad']['supported_installed_sha256'],[SHA(MEDIA),SHA(MEDIA60),SHA(MEDIA61)])
        self.assertEqual(manifest['components']['robotd']['ipc_api'],73)
        self.assertEqual(set(manifest['units']),{*C.UNITS,C.ORT_DROPIN,*C.NEW_UNITS,C.WANTS,
                                                 *(C.service_dropin_path(c) for c in C.SERVICE_COMPONENTS)})
        self.assertEqual(manifest['services'],{name:{'sha256':SHA(data),'size':len(data),'source_revision':'e'*40,
                                                     'path':'/opt/robot/feetech-ft5-r5/'+name} for name,data in SERVICES.items()})
        self.assertEqual(manifest['detectors'],{name:{'path':row['path'],'sha256':row['sha256'],'size':row['size'],'url':row['url']}
                                                for name,row in C.DETECTOR_FILES.items()})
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
        self.units.update({'microduck-studio':'active','mediad':'active','tofd':'active','btd':'active',
                           'autod':'inactive','mapd':'inactive'})
        self.generations={'padd':20,'duck-echo':30,'microduck-studio':40,'mediad':50,'tofd':60,'btd':70,'autod':80,'mapd':90}
        self.fail_service=None
        self.crash_service=None          # 这个服务一起来就崩、systemd 隔几秒再拉起（Restart=always 的崩溃循环）
        # robot.health / robot.policies 的回答：None = 真 robotd 带起了走路模型时的样子；测试改成带不起来的样子
        self.health_answer=None
        self.policies_answer=None
        self.padd_dropins=['/etc/systemd/system/padd.service.d/zzzz-r17-0151.conf']
        self.pad_args=[C.PADD,'--socket','/run/robotd.sock','--config',legacy.H.IMU_CONFIG,
                       '--max-head','2.5','--input-settings','/etc/robot/feetech-ft5/pad-settings.json']
        path=self.path(C.PADD);path.write_bytes(OLD_PAD);path.chmod(0o755)
        self.path('/etc/group').write_text('root:x:0:\nrobot:x:1001:padd,radxa\n')
        self.path('/etc/passwd').write_text('root:x:0:0::/root:/bin/sh\npadd:x:999:1001::/:/bin/false\nradxa:x:1000:1000::/:/bin/sh\n')
        with self.path('/etc/passwd').open('a') as source:
            source.write('mediad:x:998:998::/:/bin/false\nbtd:x:987:987::/:/usr/sbin/nologin\ntofd:x:984:984::/:/usr/sbin/nologin\n')
        with self.path('/etc/group').open('a') as source:source.write('btd:x:987:\ntofd:x:984:\n')
        for unit in self.generations:self.publish_controller(unit)

    def _rpc(self,method,params=None):
        if method=='robot.health' and self.health_answer is not None:return {**super()._rpc(method,params),**self.health_answer}
        if method=='robot.policies':
            if self.policies_answer is not None:return json.loads(json.dumps(self.policies_answer))
            return {'mode':'walk','enabled':True,'skills':[],'homed':False,'sitting':False,
                    'slots':[{'slot':'walk','path':'/opt/robot/policies/walk/policy.onnx','origin':'local','overridden':True,'error':None},
                             {'slot':'stand','path':None,'origin':None,'overridden':False,'error':None}]}
        return super()._rpc(method,params)

    def user_id(self,name):
        for line in self.path('/etc/passwd').read_text().splitlines():
            if line.split(':')[0]==name:return int(line.split(':')[2])
        return None

    def unit_file(self,unit):return self.path('/etc/systemd/system/'+unit+'.service')

    def service_component(self,unit):return next((c for c in C.SERVICE_COMPONENTS if c['service']==unit),None)

    def publish_controller(self,unit):
        component=self.service_component(unit)
        service_args=None
        if component is not None:
            # 覆盖配置在（本版装上了）：跑 feetech-ft5-r5 下的新程序和固定参数；不在：tofd / btd 跑官方发布目录里原来的
            if self.path(C.service_dropin_path(component)).exists() and self.path(component['path']).exists():
                service_args=list(C.service_args(component))
            elif unit in OFFICIAL_BIN:service_args=[OFFICIAL_BIN[unit]]
            else:return                  # autod / mapd 没装：没有进程可发布
        pid=self.generations[unit];folder=self.path('/proc/'+str(pid));folder.mkdir(parents=True,exist_ok=True)
        target=(service_args[0] if service_args else C.PADD if unit=='padd' else '/opt/robot/feetech-ft5-r5/mediad' if unit=='mediad'
                else '/usr/bin/python3')
        binary=self.path(target);binary.parent.mkdir(parents=True,exist_ok=True)
        if not binary.exists():binary.write_bytes(MEDIA if unit=='mediad' else b'official 0.15.1 '+unit.encode() if unit in OFFICIAL_BIN
                                                  else b'fixture python')
        if (folder/'exe').exists():(folder/'exe').unlink()
        os.link(binary,folder/'exe')
        args=(service_args if service_args else self.pad_args if unit=='padd' else [target,'/opt/microduck/software/current/duck-echo/duck_echo.py','daemon','--control-socket','/run/duck-echo/control.sock']
              if unit=='duck-echo' else [target,'-I','run.py','--listen','0.0.0.0:8000','--state-dir','/var/lib/microduck-studio','--log-dir','/var/log/microduck-studio']
              if unit=='microduck-studio' else [target])
        if unit=='microduck-studio':
            cwd=folder/'cwd'
            if not cwd.is_symlink():cwd.symlink_to(self.path('/opt/microduck/software/releases/2026.10.28/studio'),target_is_directory=True)
        (folder/'cmdline').write_bytes(b'\0'.join(a.encode() for a in args)+b'\0')
        (folder/'stat').write_text(str(pid)+' ('+unit+') S '+' '.join(['0']*18+[str(pid)]))
        owned='/etc/systemd/system/'+unit+'.service.d/'+C.DROPIN
        groups='1001' if unit=='padd' or self.path(owned).exists() else '1000'
        uid=999 if unit=='padd' else 998 if unit=='mediad' else self.user_id(C.SERVICE_USERS[unit]) if component else 1000
        (folder/'status').write_text(f'Uid:\t{uid}\t{uid}\t{uid}\t{uid}\nGroups:\t{groups}\n')
        if unit=='padd':
            runtime=self.path('/run/padd/mapping-state.json');runtime.parent.mkdir(parents=True,exist_ok=True)
            # RuntimeDirectoryPreserve may retain new state after restoring old
            # padd, which never publishes this file. Do not let the fixture
            # accidentally make old padd implement the new protocol.
            if binary.read_bytes() in (NEW_PAD,PAD48,PAD60,PAD61,PAD66,PAD68):
                runtime.write_text(json.dumps({'version':1,'pid':pid,'output_blocked':False,'device':None,'profile':None}));runtime.chmod(0o640)

    def show(self,unit,props):
        raw=super().show(unit,props)
        if unit not in getattr(self,'generations',{}):return raw
        values=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
        pid=self.generations[unit];active=self.units[unit]=='active'
        if unit in C.NEW_SERVICES and not self.unit_file(unit).exists():
            values.update(LoadState='not-found',ActiveState='inactive',SubState='dead',MainPID='0',InvocationID='',
                          ExecMainStartTimestampMonotonic='0',FragmentPath='',DropInPaths='',User='',StateDirectory='')
            return '\n'.join(key+'='+value for key,value in values.items())
        if unit==self.crash_service and active and self.path(C.service_dropin_path(self.service_component(unit))).exists():
            values.update(LoadState='loaded',ActiveState='activating',SubState='auto-restart',MainPID='0')
            return '\n'.join(key+'='+value for key,value in values.items())
        values.update(LoadState='loaded',ActiveState=self.units[unit],SubState='running' if active else 'dead',
            MainPID=str(pid if active else 0),InvocationID='controller-'+str(pid),ExecMainStartTimestampMonotonic=str(pid),
            FragmentPath='/etc/systemd/system/'+unit+'.service',DropInPaths='',StateDirectory='',SupplementaryGroups='',
            RestrictAddressFamilies='AF_UNIX AF_INET AF_INET6')
        if unit=='padd':
            values['ExecStart']='{ path='+C.PADD+' ; argv[]='+' '.join(self.pad_args)+' ; ignore_errors=no ; }'
            values['User']='padd';values['Group']='robot';values['SupplementaryGroups']='input robot'
            values['DropInPaths']=' '.join(self.padd_dropins)
        else:values['User']='mediad' if unit=='mediad' else C.SERVICE_USERS[unit] if self.service_component(unit) else 'radxa'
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
            missing=unit in C.NEW_SERVICES and not self.unit_file(unit).exists()
            if argv[1]=='stop':
                self.units[unit]='inactive'
                return (5,'','Unit '+unit+'.service not loaded.') if missing else (0,'','')
            if missing:return 5,'','Unit '+unit+'.service not found.'
            if self.fail_service==unit:self.fail_service=None;return 1,'','injected service start failure'
            component=self.service_component(unit)
            if component and self.user_id(component['user']) is None:return 1,'','Failed to determine user credentials'
            self.generations[unit]+=100;self.units[unit]='active';self.publish_controller(unit)
            if unit in C.NEW_SERVICES:
                state=self.path('/var/lib/'+unit);state.mkdir(parents=True,exist_ok=True);(state/'started').write_text('boot')
            return 0,'',''
        if argv and argv[0]=='systemd-sysusers':
            self.calls.append(argv)
            for conf in argv[1:]:
                for line in self.path(conf).read_text().splitlines():
                    if not line.startswith('u '):continue
                    name=line.split()[1]
                    if self.user_id(name) is None:
                        uid=983 if name=='autod' else 982
                        with self.path('/etc/passwd').open('a') as source:source.write(f'{name}:x:{uid}:{uid}::/:/usr/sbin/nologin\n')
                        with self.path('/etc/group').open('a') as source:source.write(f'{name}:x:{uid}:\n')
            return 0,'',''
        if argv and argv[0] in ('userdel','groupdel') and len(argv)==2:
            self.calls.append(argv)
            files=('/etc/passwd','/etc/group') if argv[0]=='userdel' else ('/etc/group',)
            found=False
            for name in files:
                lines=self.path(name).read_text().splitlines(keepends=True)
                kept=[line for line in lines if line.split(':')[0]!=argv[1]]
                found=found or len(kept)!=len(lines)
                self.path(name).write_text(''.join(kept))
            return (0,'','') if found else (6,'','does not exist')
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
            if unit in C.NEW_SERVICES:continue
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
        for name,data in MODELS.items():
            path=self.w.path(directory+name);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        for name,data in SERVICES.items():
            path=self.w.path(directory+'service/'+name);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        # 官方情绪随软件包走（release 的 studio/deploy/emotions/），不在 native/ 里
        for name,data in EMOTION_DATA.items():
            path=self.w.path(self.release+'/'+C.EMOTION_RELEASE+name.split('/',1)[1]);path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)

    def update(self,action='install',module=None):
        self.op=legacy.H.Op(self.ctx,'robotd-update')
        # 原样冻结的旧版代码（2026.12.1 / 12.3 / 12.4）发 hello 不带 api_version：只为造它们真实写出的旧记录放行
        self.w.lenient_hello=module not in (None,C)
        try:return (module or C).handle(legacy.H,self.op,{'by':'Studio','action':action,**({'confirmed':True} if action!='status' else {})},self.release,legacy.N)
        finally:self.w.lenient_hello=False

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
        self.assertEqual(self.journal()['layout'],6)
        for path,body in C.UNITS.items():self.assertEqual(self.w.path(path).read_bytes(),body)
        self.assertTrue(self.w.path(C.COMPAT).exists())
        # 跟随：模型、来源记录、摄像头服务的 ONNX Runtime 覆盖配置也一起装上
        for name,data in MODELS.items():self.assertEqual(self.w.path(C.DETECTOR_FILES[name]['path']).read_bytes(),data)
        for path,body in {**C.DETECTOR_SOURCES,**C.DETECTOR_NOTICES}.items():self.assertEqual(self.w.path(path).read_bytes(),body)
        self.assertEqual(self.w.path(C.ORT_DROPIN).read_bytes(),C.ORT_DROPIN_BYTES)
        self.assertFalse(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual({p:self.w.path(p).read_bytes() for p in legacy.FILES},self.saved)
        transaction_id=self.journal()['transaction_id']
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertEqual(self.w.path(C.MEDIAD).read_bytes(),MEDIA)
        self.assertFalse(self.w.path(C.COMPAT).exists())
        for path in C.UNITS:self.assertFalse(self.w.path(path).exists())
        for path in (C.ORT_DROPIN,*C.DETECTOR_SOURCES,*C.DETECTOR_NOTICES,*(row['path'] for row in C.DETECTOR_FILES.values())):
            self.assertFalse(self.w.path(path).exists(),path)
        self.assert_no_services()
        self.assert_restored_and_retired(transaction_id)

    def assert_no_services(self):
        """四个服务的东西都不在了：程序、单元、sysusers、覆盖配置、开机自启、账户、状态目录；ToF / 蓝牙跑回官方原来的程序。"""
        for component in C.SERVICE_COMPONENTS:
            self.assertFalse(self.w.path(component['path']).exists(),component['path'])
            self.assertFalse(self.w.path(C.service_dropin_path(component)).parent.exists(),component['name'])
        for path in (*C.NEW_UNITS,C.WANTS,*C.NEW_STATE_DIRS):self.assertFalse(self.w.path(path).exists(),path)
        self.assertFalse(self.w.path(C.WANTS).parent.exists())
        for name in C.NEW_ACCOUNTS:
            self.assertIsNone(self.w.user_id(name),name)
            self.assertNotIn(name+':',self.w.path('/etc/group').read_text())
        for unit in C.NEW_SERVICES:self.assertNotEqual(self.w.units[unit],'active')
        for unit,binary in OFFICIAL_BIN.items():
            if self.w.units[unit]=='active':
                cmdline=self.w.path('/proc/'+str(self.w.generations[unit])+'/cmdline').read_bytes()
                self.assertEqual(cmdline,binary.encode()+b'\0',unit)

    def assert_services_installed(self,tof=True,bt=True):
        for component in C.SERVICE_COMPONENTS:
            self.assertEqual(self.w.path(component['path']).read_bytes(),SERVICES[component['name']])
            self.assertEqual(self.w.path(C.service_dropin_path(component)).read_bytes(),C.service_dropin(component))
        for path,body in C.NEW_UNITS.items():self.assertEqual(self.w.path(path).read_bytes(),body)
        self.assertEqual(self.w.path(C.WANTS).read_bytes(),C.WANTS_BYTES)
        for name in C.NEW_ACCOUNTS:self.assertIsNotNone(self.w.user_id(name),name)
        for component in C.SERVICE_COMPONENTS:
            unit=component['service']
            running=unit in C.NEW_SERVICES or (tof if unit=='tofd' else bt)
            self.assertEqual(self.w.units[unit],'active' if running else 'inactive',unit)
            if running:
                cmdline=self.w.path('/proc/'+str(self.w.generations[unit])+'/cmdline').read_bytes()
                self.assertEqual(cmdline,b'\0'.join(a.encode() for a in C.service_args(component))+b'\0',unit)

    def factory_vector(self,robot=None,pad=NEW_PAD,media=NEW_MEDIA,follow=True,services=None,emotions=None):
        """没有记录、磁盘上已经是某一套。follow=False：公版 1104 卡那样，没有跟随用的模型和覆盖配置。
        services（默认跟 follow 一样）：本版四个服务也已经装好、账户建好、在跑。
        emotions（默认跟 services 一样）：本版的官方情绪文件和许可说明也在（2026.12.8 那样的 .66 卡上没有）。"""
        services=follow if services is None else services
        emotions=services if emotions is None else emotions
        if robot is not None:self.w.path(C.ROBOTD).write_bytes(robot);self.w.publish_process()
        self.w.path(C.PADD).write_bytes(pad);self.w.path(C.MEDIAD).write_bytes(media)
        for path in (C.ROBOTD,C.PADD,C.MEDIAD):self.w.path(path).chmod(0o755)
        extra={C.ORT_DROPIN:C.ORT_DROPIN_BYTES,**C.DETECTOR_SOURCES,
               **{C.DETECTOR_FILES[name]['path']:data for name,data in MODELS.items()}} if follow else {}
        if services:
            extra.update({**C.NEW_UNITS,**{C.service_dropin_path(c):C.service_dropin(c) for c in C.SERVICE_COMPONENTS},C.WANTS:C.WANTS_BYTES,
                          **C.DETECTOR_NOTICES})
            for component in C.SERVICE_COMPONENTS:
                target=self.w.path(component['path']);target.write_bytes(SERVICES[component['name']]);target.chmod(0o755)
        if emotions:
            extra.update({**{C.EMOTION_FILES[name]['path']:data for name,data in EMOTION_DATA.items()},C.EMOTION_NOTICE_PATH:C.EMOTION_NOTICE})
        for path,body in {**C.UNITS,C.VOICE_GUARD:C.VOICE_GUARD_PROGRAM,C.COMPAT:C.COMPAT_BYTES,**extra}.items():
            target=self.w.path(path);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body);target.chmod(0o644)
        if services:
            self.w.run(['systemd-sysusers',*C.SYSUSERS])
            for unit in C.NEW_SERVICES:self.w.units[unit]='active'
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
        self.assertEqual(set(stops),{'robotd',*C.SERVICES4})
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

    # ---- 2026-12-05 duck-3369 的三个安装器问题 -----------------------------------------------------------------

    def live_identities(self):
        """软件升级器（updater/health.py identities）会写进基线文件的东西：robotd / padd 现在的六项进程代次。"""
        transaction=C.BundleTransaction(legacy.H,legacy.H.Op(self.ctx,'robotd-update'),self.release,legacy.N)
        return {unit:transaction.unit(unit) for unit in ('robotd','padd')}

    def updater_rewrites_baseline(self,identities=None):
        path=self.w.path(legacy.N.PROTECTED);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(identities or self.live_identities()))

    def lifecycle(self):
        return [c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])]

    def assert_refused_without_touching_anything(self,raw):
        calls=list(self.lifecycle())
        with self.assertRaises(legacy.H.Stop):self.update('restore')
        self.assertEqual(self.lifecycle(),calls,'一个服务都没停 / 没起')
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw,'记录没动')
        self.assertFalse(legacy.N.Transaction(legacy.H,self.op,self.release).has_exclusion(),'没写保护')
        self.assertFalse(self.w.path(C.MEDIA_GUARD).exists())
        self.assertTrue(all(self.w.units[u]=='active' for u in ('padd','duck-echo','microduck-studio','mediad')))

    def test_restore_after_reboot_when_a_software_update_rewrote_the_baseline(self):
        """问题 1：装好 → 重启 → 网页软件更新按新开机的进程重写了基线 → 「恢复旧配套驱动」要能恢复。"""
        self.assertEqual(self.update(),0)
        before=self.journal()['baseline_boot_id']
        self.w.reboot()
        self.updater_rewrites_baseline()
        self.assertEqual(self.update('restore'),0)
        record=self.final()
        self.assertEqual(record['phase'],'restored')
        self.assertNotEqual(before,self.w.boot)
        self.assertEqual(self.w.path(C.PADD).read_bytes(),OLD_PAD)
        self.assertTrue(all(self.w.units[u]=='active' for u in ('padd','duck-echo','microduck-studio')))

    def test_same_boot_baseline_change_is_refused_before_anything_is_stopped(self):
        """问题 1 + 2：同一次开机里基线被改成别的进程，照旧拒绝——但在停任何服务、写任何保护之前就拒。"""
        self.assertEqual(self.update(),0)
        identities=self.live_identities();identities['robotd']=dict(identities['robotd'],MainPID='999')
        self.updater_rewrites_baseline(identities)
        self.assert_refused_without_touching_anything(self.w.path(C.JOURNAL).read_bytes())
        self.assertEqual(self.journal()['phase'],'completed')

    def test_rebooted_baseline_that_names_other_processes_is_refused_before_anything_is_stopped(self):
        self.assertEqual(self.update(),0)
        self.w.reboot()
        identities=self.live_identities();identities['padd']=dict(identities['padd'],InvocationID='someone-else')
        self.updater_rewrites_baseline(identities)
        raw=self.w.path(C.JOURNAL).read_bytes()
        self.assert_refused_without_touching_anything(raw)

    def test_changed_component_is_refused_before_anything_is_stopped(self):
        """问题 2：别的纯核对（组件被外部改了）也在动手之前。"""
        self.assertEqual(self.update(),0)
        self.w.path(C.MEDIAD).write_bytes(legacy.elf(b'somebody else'))
        self.assert_refused_without_touching_anything(self.w.path(C.JOURNAL).read_bytes())

    def test_new_driver_that_cannot_load_the_policy_set_is_rolled_back(self):
        """问题 3：新主程序起来了、hello / 构建 / 模式都对，但带不起模型（control.62 那次）——算安装失败，自动退回。"""
        support=self.factory48()
        self.w.health_answer={'healthy':False,'reason':'policy unavailable: skill hop_stable has no deployment contract'}
        self.assertEqual(self.update(),5)
        done=self.ctx.stdout.lines()[-1]['detail']
        self.assertEqual(done['result'],'controller_failed')
        self.assertIn('policy unavailable',done['reason'])
        self.assertEqual(self.final()['phase'],'restored')
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
            self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual({p:self.w.path(p).read_bytes() for p in support},support)

    def test_new_driver_with_the_walk_slot_failing_or_empty_is_rolled_back(self):
        for answer,why in (({'mode':'walk','enabled':True,'slots':[{'slot':'walk','path':'/opt/robot/policies/default.onnx',
                                'origin':'official','overridden':True,'error':'walk policy /x.onnx: no such file'}]},'walk'),
                           ({'mode':'walk','enabled':True,'slots':[{'slot':'walk','path':None,'error':None}]},'空'),
                           ({'mode':'walk','enabled':False,'slots':[]},'没有开')):
            with self.subTest(why=why):
                fixture=BundleTransaction(self._testMethodName);fixture.setUp()
                try:
                    fixture.factory48();fixture.w.policies_answer=answer
                    self.assertEqual(fixture.update(),5)
                    self.assertIn(why,fixture.ctx.stdout.lines()[-1]['detail']['reason'])
                    self.assertEqual(fixture.w.path(C.ROBOTD).read_bytes(),C48)
                finally:fixture.doCleanups()

    def test_a_healthy_policy_set_installs_and_the_old_driver_is_not_asked(self):
        """检查只对新装的主程序：退回 / 恢复回去的老主程序（出厂 .48、control.49 一类）不问 robot.policies。"""
        self.factory48()
        self.assertEqual(self.update(),0)
        self.w.policies_answer={'mode':'walk','enabled':False,'slots':[]}
        self.w.health_answer={'healthy':False,'reason':'policy unavailable: whatever the old one says'}
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),C48)

    def test_changed_software_native_process_baseline_is_not_overwritten_on_restore(self):
        self.assertEqual(self.update(),0)
        changed=b'{"robotd":{"MainPID":"999"},"padd":{}}'
        self.w.path(legacy.N.PROTECTED).write_bytes(changed)
        # 在动手之前就拒（不再先保护、停服务再拒）
        with self.assertRaises(legacy.H.Stop):self.update('restore')
        self.assertEqual(self.w.path(legacy.N.PROTECTED).read_bytes(),changed)
        self.assertEqual(self.journal()['phase'],'completed')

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
        self.factory_vector(C48,PAD48,MEDIA,follow=False)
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
        self.assertEqual((record['phase'],record['layout']),('completed',6))
        self.assertEqual([r['sha256'] for r in record['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        old_support=3+len(C.UNITS)+2
        self.assertTrue(all(r['existed'] for r in record['records'][3:old_support]),'factory support files are recorded as present')
        # 跟随用的东西、四个服务的东西出厂卡上都没有：记成「原来不存在」，恢复时删掉
        self.assertEqual([r['path'] for r in record['records'][old_support:]],
                         [C.ORT_DROPIN,*(row['path'] for row in C.DETECTOR_FILES.values()),*C.DETECTOR_SOURCES,
                          *C.BundleTransaction.paths(None)[len(C.BundleTransaction.paths(None,3)):]])
        self.assertFalse(any(r['existed'] for r in record['records'][old_support:]))
        self.assertEqual((record['accounts'],record['state_dirs']),({'autod':False,'mapd':False},
                                                                    {'/var/lib/autod':False,'/var/lib/mapd':False}))
        self.assert_services_installed()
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
        for path in (C.ORT_DROPIN,*C.DETECTOR_SOURCES,*C.DETECTOR_NOTICES,*(row['path'] for row in C.DETECTOR_FILES.values())):
            self.assertFalse(self.w.path(path).exists(),path)
        self.assert_no_services()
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

    def test_fake_robotd_rejects_hello_without_api_version_like_the_real_one(self):
        # 守住假 robotd 本身：它要像真 robotd 一样拒绝不带 api_version 的 hello（2026-12-05 真机原文）
        with self.assertRaisesRegex(legacy.H.RpcError,'missing field `api_version`'):self.ctx.rpc('hello')
        with self.assertRaisesRegex(legacy.H.RpcError,'missing field `api_version`'):self.ctx.rpc('hello',{})

    def test_hello_carries_the_reviewed_api_of_the_robotd_being_verified(self):
        self.factory48()
        self.w.hello_params.clear()
        self.assertEqual(self.update(),0)
        # 新主程序在标定模式和运动模式各核验一次，每次都带它审核过的接口号
        self.assertEqual(self.w.hello_params[-2:],[legacy.N.IPC_API]*2)
        # 安装失败退回 .48：核验原来的主程序时带 .48 的接口号 43
        fixture=BundleTransaction();fixture.setUp()
        try:
            fixture.factory48();fixture.w.hello_params.clear()
            with mock.patch.object(C,'media_signaling',side_effect=OSError('not listening')):self.assertEqual(fixture.update(),5)
            self.assertEqual(fixture.final()['phase'],'restored')
            self.assertEqual(fixture.w.hello_params[-2:],[legacy.N.PREDECESSOR_IPC_API[SHA(C48)]]*2)
            self.assertNotIn(None,fixture.w.hello_params)
        finally:fixture.doCleanups()

    def test_failed_rollback_records_its_own_step_and_the_install_reason(self):
        # 2026-12-05 duck-3369：安装核验失败、自动退回也在核验原来的主程序时失败，journal 里只有一句 hello 错误。
        # 现在：先写退回卡在哪一步和原因，再接安装失败的原因
        self.factory48()
        self.w.hello_apis[C48]=999          # 退回后原来的主程序答出不对的接口号：退回核验必失败
        with mock.patch.object(C,'media_signaling',side_effect=OSError('not listening')):self.assertEqual(self.update(),5)
        record=self.journal()
        self.assertEqual(record['phase'],'recovery_required');self.assertTrue(record['active'])
        self.assertTrue(record['reason'].startswith('恢复失败（核验原来的主程序）：原来的主程序 '+SHA(C48)[:12]+'（标定模式）40 秒内没核验通过：'),
                        record['reason'])
        self.assertIn('主程序 IPC 不匹配',record['reason'])
        self.assertTrue(record['reason'].endswith('｜安装失败原因：not listening'),record['reason'])
        self.assertLessEqual(len(record['reason']),300)
        # 主动恢复同样失败时，记的是这一次恢复自己的原因
        self.assertEqual(self.update('recover'),5)
        self.assertTrue(self.journal()['reason'].startswith('恢复失败（核验原来的主程序）：'),self.journal()['reason'])
        self.assertNotIn('安装失败原因',self.journal()['reason'])
        # 原来的主程序恢复正常后，恢复能完成
        self.w.hello_apis[C48]=43
        self.assertEqual(self.update('recover'),0)
        self.assertEqual(self.final()['phase'],'restored')
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):self.assertEqual(self.w.path(path).read_bytes(),data)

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

    # ---- 2026.12.3 装的 .60（第 2 种布局）：先恢复到原来的驱动再装本版；本版恢复回到原来的驱动 ----

    def accept60(self):
        """本版代码认得 .60 那份 robotd（可以被替换 / 恢复回去，接口 62）。"""
        patch=mock.patch.multiple(legacy.N,SUPPORTED_SHA256=(*legacy.N.SUPPORTED_SHA256,SHA(C60)),
                                  PREDECESSOR_IPC_API={**legacy.N.PREDECESSOR_IPC_API,SHA(C60):62})
        patch.start();self.addCleanup(patch.stop)
        self.w.hello_apis[C60]=62
        original=self.w.run
        def run(argv):
            if argv==[legacy.TARGET,'deployment-info'] and self.w.path(legacy.TARGET).read_bytes()==C60:
                return 0,json.dumps(DEPLOYMENT60_FIXTURE),''
            return original(argv)
        self.w.run=run

    def old60(self,interrupt_restore=False):
        """用 2026.12.3 发布的代码原样从公版 1104 出厂卡装一套 .60，得到它真实写出的第 2 种布局记录。
        interrupt_restore：再用它开始「恢复旧配套驱动」，刚写下恢复起点就断电。"""
        support=self.factory48()
        self.accept60()
        directory=self.release+'/studio/deploy/native/'
        class PowerLoss(BaseException):pass
        with mock.patch.multiple(legacy.N,REVIEWED_SHA256=SHA(C60),REVIEWED_SIZE=len(C60),
                BUILD='replica-0211-feetech-control.60',IPC_API=62,DEPLOYMENT_INFO=DEPLOYMENT60_FIXTURE),mock.patch.multiple(OLD60_C,
                ROBOTD_SHA256=SHA(C60),ROBOTD_SIZE=len(C60),ROBOTD_SOURCE='d'*40,
                PADD_SHA256=SHA(PAD60),PADD_SIZE=len(PAD60),PADD_SOURCE='d'*40,
                MEDIAD_SHA256=SHA(MEDIA60),MEDIAD_SIZE=len(MEDIA60),MEDIAD_SOURCE='d'*40,
                SUPPORTED_PADD_SHA256=(SHA(OLD_PAD),SHA(PAD48)),SUPPORTED_MEDIAD_SHA256=(SHA(MEDIA),),
                VECTOR_48={'robotd':SHA(C48),'padd':SHA(PAD48),'mediad':SHA(MEDIA)},LEGACY_ROBOTD_SHA256=SHA(legacy.PUBLISHED),
                mapping_status=mock.Mock(return_value={'ok':True,'version':1,'status':{'output_blocked':False}}),
                media_hello=mock.Mock(return_value=3),media_signaling=mock.Mock(return_value=True)):
            self.w.path(directory+'robotd').write_bytes(C60)
            self.w.path(directory+'manifest.json').write_text(json.dumps(legacy.N.native_manifest('2026.10.28',C60)))
            self.w.path(directory+'padd').write_bytes(PAD60)
            self.w.path(directory+'mediad').write_bytes(MEDIA60)
            self.w.path(directory+'controller-manifest.json').write_text(
                json.dumps(OLD60_C.bundle_manifest('2026.10.28',C60,PAD60,MEDIA60)))
            self.assertEqual(self.update(module=OLD60_C),0)
            if interrupt_restore:
                with mock.patch.object(OLD60_C.BundleTransaction,'restore',side_effect=PowerLoss),self.assertRaises(PowerLoss):
                    self.update('restore',module=OLD60_C)
        for name in MODELS:self.w.path(directory+name).unlink(missing_ok=True)
        self.publish_new_payload()
        record=self.journal()
        self.assertEqual((record['layout'],record['target_robotd']),(2,SHA(C60)))
        self.assertEqual([r['sha256'] for r in record['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        for path,data in ((C.ROBOTD,C60),(C.PADD,PAD60),(C.MEDIAD,MEDIA60)):self.assertEqual(self.w.path(path).read_bytes(),data)
        return support,record

    def assert_original48(self,support):
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual({p:self.w.path(p).read_bytes() for p in support},support)
        for path in (C.ORT_DROPIN,*C.DETECTOR_SOURCES,*C.DETECTOR_NOTICES,*(row['path'] for row in C.DETECTOR_FILES.values()),
                     *(row['path'] for row in C.EMOTION_FILES.values()),C.EMOTION_NOTICE_PATH,C.EMOTIONS_DIR):
            self.assertFalse(self.w.path(path).exists(),path)
        self.assert_no_services()

    def test_completed60_restores_to_original_first_then_installs_and_restores_to_original(self):
        support,record=self.old60()
        raw=self.w.path(C.JOURNAL).read_bytes()
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['running_verified']);self.assertTrue(detail['restorable'])
        self.assertFalse(detail['bundle_current']);self.assertIs(detail['direct_upgrade'],False)
        self.assertIn('.60',detail['reason']);self.assertIn('恢复旧配套驱动',detail['reason'])
        # 不直接接着装：本版恢复时只能回到 .60，回不到原来的驱动
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertEqual(error.exception.result,'controller_predecessor_restore_required')
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        # 恢复：三件回到装 .60 之前（出厂 .48），出厂的支撑文件原样
        self.assertEqual(self.update('restore'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertEqual(self.w.hello_seen[-2:],[(C48,'commissioning',43),(C48,'motion',43)])
        # 再装本版：起点是原来的 .48
        self.assertEqual(self.update(),0)
        installed=self.journal()
        self.assertEqual((installed['phase'],installed['layout']),('completed',6))
        self.assertEqual([r['sha256'] for r in installed['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        for name,data in MODELS.items():self.assertEqual(self.w.path(C.DETECTOR_FILES[name]['path']).read_bytes(),data)
        # 本版恢复：回到原来的 .48，不是 .60
        self.assertEqual(self.update('restore'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(installed['transaction_id'])

    def test_restore60_interrupted_under_published_software_is_finished_by_this_version(self):
        support,record=self.old60(interrupt_restore=True)
        self.assertEqual((record['phase'],record['active']),('restoring',True))
        self.assertEqual(record['restore_updater_sha256'],SHA(C60))
        self.assertEqual(self.update('status'),0)
        self.assertTrue(self.ctx.stdout.lines()[-1]['detail']['active'])
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertEqual(self.update('recover'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertEqual(self.update(),0)
        self.assertEqual(self.journal()['records'][0]['sha256'],SHA(C48))

    def test_disk60_without_record_installs_and_restores_to_that_60(self):
        # 没有记录、磁盘上就是 .60 的卡（例如出厂就带 .60）：.60 就是它原来的驱动
        self.accept60();self.publish_new_payload()
        self.factory_vector(C60,PAD60,MEDIA60,follow=False)
        self.assertEqual(self.update(),0)
        record=self.journal()
        self.assertEqual([r['sha256'] for r in record['records'][:3]],[SHA(C60),SHA(PAD60),SHA(MEDIA60)])
        self.assertEqual(self.update('restore'),0)
        for path,data in ((C.ROBOTD,C60),(C.PADD,PAD60),(C.MEDIAD,MEDIA60)):self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assertEqual(self.w.hello_seen[-2:],[(C60,'commissioning',62),(C60,'motion',62)])
        # .60 padd 自己也写映射运行时：属于恢复后核验过的进程就留着
        self.assertEqual(json.loads(self.w.path(C.RUNTIME).read_text())['pid'],self.w.generations['padd'])
        self.assert_restored_and_retired(record['transaction_id'])

    def test_follow_models_already_present_identical_are_accepted_but_foreign_refuse(self):
        self.factory48()
        model=next(iter(C.DETECTOR_FILES.values()))['path']
        target=self.w.path(model);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(b'someone else model')
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertIn(model,str(error.exception))
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        name=next(n for n,row in C.DETECTOR_FILES.items() if row['path']==model)
        target.write_bytes(MODELS[name])
        self.assertEqual(self.update(),0)
        row=next(r for r in self.journal()['records'] if r['path']==model)
        self.assertTrue(row['existed'])
        # 原来就有、内容一样的那份，恢复时原样留着
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(target.read_bytes(),MODELS[name])

    def test_missing_or_wrong_follow_model_in_package_refuses_before_any_change(self):
        self.factory48()
        directory=self.release+'/studio/deploy/native/'
        self.w.path(directory+'detector/person_detect.onnx').write_bytes(b'tampered')
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertEqual(error.exception.result,'controller_payload_invalid')
        self.w.path(directory+'detector/person_detect.onnx').unlink()
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertEqual(error.exception.result,'controller_payload_invalid')
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),C48)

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

    # ---- 测试包 2026.12.4-rt0232.1 装的 .61（第 3 种布局）：和 .60 一样先恢复到原来的驱动再装本版 ----

    def accept61(self):
        """本版代码认得 .61 那份 robotd（可以被替换 / 恢复回去，接口 73）。"""
        patch=mock.patch.multiple(legacy.N,SUPPORTED_SHA256=(*legacy.N.SUPPORTED_SHA256,SHA(C61)),
                                  PREDECESSOR_IPC_API={**legacy.N.PREDECESSOR_IPC_API,SHA(C61):73})
        patch.start();self.addCleanup(patch.stop)
        self.w.hello_apis[C61]=73
        original=self.w.run
        def run(argv):
            if argv==[legacy.TARGET,'deployment-info'] and self.w.path(legacy.TARGET).read_bytes()==C61:
                return 0,json.dumps(DEPLOYMENT61_FIXTURE),''
            return original(argv)
        self.w.run=run

    def old61(self,interrupt_restore=False):
        """用测试包 2026.12.4-rt0232.1 的代码原样（1c7a61fa）从公版 1104 出厂卡装一套 .61，得到它真实写出的第 3 种布局记录。"""
        support=self.factory48()
        self.accept61()
        directory=self.release+'/studio/deploy/native/'
        class PowerLoss(BaseException):pass
        with mock.patch.multiple(legacy.N,REVIEWED_SHA256=SHA(C61),REVIEWED_SIZE=len(C61),
                BUILD='replica-0232-feetech-control.61',IPC_API=73,DEPLOYMENT_INFO=DEPLOYMENT61_FIXTURE),mock.patch.multiple(OLD61_C,
                ROBOTD_SHA256=SHA(C61),ROBOTD_SIZE=len(C61),ROBOTD_SOURCE='f'*40,
                PADD_SHA256=SHA(PAD61),PADD_SIZE=len(PAD61),PADD_SOURCE='f'*40,
                MEDIAD_SHA256=SHA(MEDIA61),MEDIAD_SIZE=len(MEDIA61),MEDIAD_SOURCE='f'*40,
                SUPPORTED_PADD_SHA256=(SHA(OLD_PAD),SHA(PAD48),SHA(PAD60)),SUPPORTED_MEDIAD_SHA256=(SHA(MEDIA),SHA(MEDIA60)),
                RUNTIME_WRITING_PADD_SHA256=(SHA(PAD48),SHA(PAD60)),
                VECTOR_48={'robotd':SHA(C48),'padd':SHA(PAD48),'mediad':SHA(MEDIA)},
                VECTOR_60={'robotd':SHA(C60),'padd':SHA(PAD60),'mediad':SHA(MEDIA60)},LEGACY_ROBOTD_SHA256=SHA(legacy.PUBLISHED),
                DETECTOR_FILES={name:{**OLD61_C.DETECTOR_FILES[name],'sha256':SHA(data),'size':len(data)} for name,data in MODELS.items()},
                mapping_status=mock.Mock(return_value={'ok':True,'version':1,'status':{'output_blocked':False}}),
                media_hello=mock.Mock(return_value=3),media_signaling=mock.Mock(return_value=True)):
            self.w.path(directory+'robotd').write_bytes(C61)
            self.w.path(directory+'manifest.json').write_text(json.dumps(legacy.N.native_manifest('2026.10.28',C61)))
            self.w.path(directory+'padd').write_bytes(PAD61)
            self.w.path(directory+'mediad').write_bytes(MEDIA61)
            self.w.path(directory+'controller-manifest.json').write_text(
                json.dumps(OLD61_C.bundle_manifest('2026.10.28',C61,PAD61,MEDIA61)))
            self.assertEqual(self.update(module=OLD61_C),0)
            if interrupt_restore:
                with mock.patch.object(OLD61_C.BundleTransaction,'restore',side_effect=PowerLoss),self.assertRaises(PowerLoss):
                    self.update('restore',module=OLD61_C)
        self.publish_new_payload()
        record=self.journal()
        self.assertEqual((record['layout'],record['target_robotd']),(3,SHA(C61)))
        self.assertEqual([r['sha256'] for r in record['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        for path,data in ((C.ROBOTD,C61),(C.PADD,PAD61),(C.MEDIAD,MEDIA61)):self.assertEqual(self.w.path(path).read_bytes(),data)
        for name,data in MODELS.items():self.assertEqual(self.w.path(C.DETECTOR_FILES[name]['path']).read_bytes(),data)
        return support,record

    def test_completed61_restores_to_original_first_then_installs_and_restores_to_original(self):
        support,record=self.old61()
        raw=self.w.path(C.JOURNAL).read_bytes()
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['running_verified']);self.assertTrue(detail['restorable'])
        self.assertFalse(detail['bundle_current']);self.assertIs(detail['direct_upgrade'],False)
        self.assertIn('.61',detail['reason']);self.assertIn('恢复旧配套驱动',detail['reason'])
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertEqual(error.exception.result,'controller_predecessor_restore_required')
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        # 恢复：回到装 .61 之前（出厂 .48），跟随模型也删掉；ToF / 蓝牙一直是官方原来的
        self.assertEqual(self.update('restore'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertEqual(self.w.hello_seen[-2:],[(C48,'commissioning',43),(C48,'motion',43)])
        # 再装本版：起点是原来的 .48，四个服务都装上
        self.assertEqual(self.update(),0)
        installed=self.journal()
        self.assertEqual((installed['phase'],installed['layout']),('completed',6))
        self.assertEqual([r['sha256'] for r in installed['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        self.assert_services_installed()
        # 本版恢复：回到原来的 .48，不是 .61
        self.assertEqual(self.update('restore'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(installed['transaction_id'])

    def test_restore61_interrupted_under_published_software_is_finished_by_this_version(self):
        support,record=self.old61(interrupt_restore=True)
        self.assertEqual((record['phase'],record['active']),('restoring',True))
        self.assertEqual(record['restore_updater_sha256'],SHA(C61))
        self.assertEqual(self.update('status'),0)
        self.assertTrue(self.ctx.stdout.lines()[-1]['detail']['active'])
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertEqual(self.update('recover'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertEqual(self.update(),0)
        self.assertEqual(self.journal()['records'][0]['sha256'],SHA(C48))

    def test_disk61_without_record_installs_and_restores_to_that_61(self):
        # 没有记录、磁盘上就是 .61（带跟随模型）的卡：.61 就是它原来的驱动，模型原样留着
        self.accept61();self.publish_new_payload()
        self.factory_vector(C61,PAD61,MEDIA61,follow=True,services=False)
        self.assertEqual(self.update(),0)
        record=self.journal()
        self.assertEqual([r['sha256'] for r in record['records'][:3]],[SHA(C61),SHA(PAD61),SHA(MEDIA61)])
        self.assert_services_installed()
        self.assertEqual(self.update('restore'),0)
        for path,data in ((C.ROBOTD,C61),(C.PADD,PAD61),(C.MEDIAD,MEDIA61)):self.assertEqual(self.w.path(path).read_bytes(),data)
        for name,data in MODELS.items():self.assertEqual(self.w.path(C.DETECTOR_FILES[name]['path']).read_bytes(),data)
        self.assertEqual(self.w.hello_seen[-2:],[(C61,'commissioning',73),(C61,'motion',73)])
        self.assertEqual(json.loads(self.w.path(C.RUNTIME).read_text())['pid'],self.w.generations['padd'])
        self.assert_no_services()
        self.assert_restored_and_retired(record['transaction_id'])

    # ---- 测试包 2026.12.4-rt0232.2 / .3 装的 .62（第 4 种布局）：跟 .61 一样先恢复到原来的驱动再装本版 ----

    def accept62(self):
        """本版代码认得 .62 那份 robotd（可以被替换 / 恢复回去，接口 73）；.62 那一套的 mediad 是老的那份。"""
        patch=mock.patch.multiple(legacy.N,SUPPORTED_SHA256=(*legacy.N.SUPPORTED_SHA256,SHA(C62)),
                                  PREDECESSOR_IPC_API={**legacy.N.PREDECESSOR_IPC_API,SHA(C62):73})
        patch.start();self.addCleanup(patch.stop)
        vector=mock.patch.multiple(C,VECTOR_62={'robotd':SHA(C62),'padd':SHA(NEW_PAD),'mediad':SHA(MEDIA62)},
                                   SUPPORTED_MEDIAD_SHA256=(*C.SUPPORTED_MEDIAD_SHA256,SHA(MEDIA62)))
        vector.start();self.addCleanup(vector.stop)
        self.w.hello_apis[C62]=73
        original=self.w.run
        def run(argv):
            if argv==[legacy.TARGET,'deployment-info'] and self.w.path(legacy.TARGET).read_bytes()==C62:
                return 0,json.dumps(DEPLOYMENT62_FIXTURE),''
            return original(argv)
        self.w.run=run

    def old62(self):
        """用测试包 2026.12.4-rt0232.3 的代码原样（68707fee）从公版 1104 出厂卡装一套 .62，得到它真实写出的第 4 种布局记录。"""
        support=self.factory48()
        self.accept62()
        directory=self.release+'/studio/deploy/native/'
        pins={k:v for k,v in frozen_pins().items() if hasattr(OLD62_C,k)}
        pins.update(ROBOTD_SHA256=SHA(C62),ROBOTD_SIZE=len(C62),ROBOTD_SOURCE='f'*40,
                    MEDIAD_SHA256=SHA(MEDIA62),MEDIAD_SIZE=len(MEDIA62),MEDIAD_SOURCE='f'*40,
                    LEGACY_ROBOTD_SHA256=SHA(legacy.PUBLISHED),
                    DETECTOR_FILES={name:{**OLD62_C.DETECTOR_FILES[name],'sha256':SHA(data),'size':len(data)} for name,data in MODELS.items()})
        with mock.patch.multiple(legacy.N,REVIEWED_SHA256=SHA(C62),REVIEWED_SIZE=len(C62),
                BUILD='replica-0232-feetech-control.62',IPC_API=73,DEPLOYMENT_INFO=DEPLOYMENT62_FIXTURE),mock.patch.multiple(OLD62_C,
                **pins,mapping_status=mock.Mock(return_value={'ok':True,'version':1,'status':{'output_blocked':False}}),
                media_hello=mock.Mock(return_value=3),media_signaling=mock.Mock(return_value=True)):
            self.w.path(directory+'robotd').write_bytes(C62)
            self.w.path(directory+'manifest.json').write_text(json.dumps(legacy.N.native_manifest('2026.10.28',C62)))
            self.w.path(directory+'mediad').write_bytes(MEDIA62)
            self.w.path(directory+'controller-manifest.json').write_text(
                json.dumps(OLD62_C.bundle_manifest('2026.10.28',C62,NEW_PAD,MEDIA62)))
            self.assertEqual(self.update(module=OLD62_C),0)
        self.publish_new_payload()
        record=self.journal()
        self.assertEqual((record['phase'],record['layout'],record['target_robotd']),('completed',4,SHA(C62)))
        self.assertEqual([r['sha256'] for r in record['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        for path,data in ((C.ROBOTD,C62),(C.PADD,NEW_PAD),(C.MEDIAD,MEDIA62)):self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assert_services_installed()
        return support,record

    def test_completed62_restores_to_original_first_then_installs_and_restores_to_original(self):
        support,record=self.old62()
        raw=self.w.path(C.JOURNAL).read_bytes()
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['running_verified']);self.assertTrue(detail['restorable'])
        self.assertFalse(detail['bundle_current']);self.assertIs(detail['direct_upgrade'],False)
        self.assertIn('.62',detail['reason']);self.assertIn('恢复旧配套驱动',detail['reason'])
        calls=[c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])]
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertEqual(error.exception.result,'controller_predecessor_restore_required')
        self.assertEqual(self.w.path(C.JOURNAL).read_bytes(),raw)
        self.assertEqual([c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])],calls,'拒的时候什么都没停')
        # 恢复：回到装 .62 之前（出厂 .48），四个服务、跟随模型都删掉
        self.assertEqual(self.update('restore'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(record['transaction_id'])
        self.assertEqual(self.w.hello_seen[-2:],[(C48,'commissioning',43),(C48,'motion',43)])
        # 再装本版：起点是原来的 .48；robotd、mediad 换成本版那一对
        self.assertEqual(self.update(),0)
        installed=self.journal()
        self.assertEqual((installed['phase'],installed['layout']),('completed',6))
        self.assertEqual([r['sha256'] for r in installed['records'][:3]],[SHA(C48),SHA(PAD48),SHA(MEDIA)])
        for path,data in ((C.ROBOTD,legacy.NEW),(C.PADD,NEW_PAD),(C.MEDIAD,NEW_MEDIA)):self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assert_services_installed()
        # 本版恢复：回到原来的 .48，不是 .62
        self.assertEqual(self.update('restore'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(installed['transaction_id'])

    def test_completed62_restore_after_reboot_and_software_update_rewrote_the_baseline(self):
        """装了 .62 的卡重启过、又网页升级过软件（升级器按新开机的进程重写了基线）：本版的「恢复」照样能回到 .48。"""
        support,record=self.old62()
        self.w.reboot()
        transaction=C.BundleTransaction(legacy.H,legacy.H.Op(self.ctx,'robotd-update'),self.release,legacy.N)
        path=self.w.path(legacy.N.PROTECTED);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({unit:transaction.unit(unit) for unit in ('robotd','padd')}))
        self.assertEqual(self.update('restore'),0)
        self.assert_original48(support)
        self.assert_restored_and_retired(record['transaction_id'])

    def test_disk62_without_record_is_refused_untouched(self):
        # 没有记录、磁盘上就是 .62 的卡（只有记录丢了才会这样：.62 只随测试包装过）：.62 的 padd 就是本版的那份，
        # 不在「可以被替换下来的旧 padd」里，安装在动手之前拒绝，什么都不改（要装就先把记录找回来或者重刷卡）
        self.accept62();self.publish_new_payload()
        self.factory_vector(C62,NEW_PAD,MEDIA62,follow=True,services=True)
        before={p:self.w.path(p).read_bytes() for p in (C.ROBOTD,C.PADD,C.MEDIAD)}
        calls=[c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])]
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertEqual({p:self.w.path(p).read_bytes() for p in before},before)
        self.assertEqual([c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])],calls)
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    # ---- 本版的四个服务：账户、开机自启、断电、崩溃循环、ToF 开关 ----

    def test_services_install_order_accounts_and_boot_wants(self):
        self.factory48()
        self.assertEqual(self.update(),0)
        self.assert_services_installed()
        calls=self.w.calls
        sysusers=calls.index(['systemd-sysusers',*C.SYSUSERS])
        self.assertLess(sysusers,calls.index(['systemctl','start','autod']))
        self.assertLess(sysusers,calls.index(['systemctl','start','mapd']))
        # 开机自启是最后写下的一个文件；覆盖配置写下时它指的程序已经整份在
        written=[path for path in C.BundleTransaction.paths(None) if path in C.BundleTransaction(legacy.H,self.op,self.release,legacy.N).payload()]
        payload=list(C.BundleTransaction(legacy.H,self.op,self.release,legacy.N).payload())
        self.assertEqual(payload[-1],C.WANTS)
        for component in C.SERVICE_COMPONENTS:
            self.assertLess(payload.index(component['path']),payload.index(C.service_dropin_path(component)))
        self.assertEqual(set(written),set(payload))
        # 状态核对：四个服务都在跑新程序也算「最新」；可以恢复
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['bundle_current']);self.assertTrue(detail['restorable'])
        self.assertTrue(self.w.path('/var/lib/autod/started').exists())

    def test_power_loss_after_accounts_before_verify_recovers_and_removes_accounts(self):
        self.factory48()
        class PowerLoss(BaseException):pass
        original=C.BundleTransaction.create_accounts
        def die(transaction):
            original(transaction);raise PowerLoss()
        with mock.patch.object(C.BundleTransaction,'create_accounts',die),self.assertRaises(PowerLoss):self.update()
        self.assertIsNotNone(self.w.user_id('autod'))
        self.assertTrue(self.w.path(legacy.N.ACTIVE).exists())
        self.assertEqual(self.update('recover'),0)
        self.assertEqual(self.final()['phase'],'restored')
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assert_no_services()

    def test_power_loss_inside_restore_after_accounts_removed_recovers(self):
        self.factory48()
        self.assertEqual(self.update(),0)
        transaction_id=self.journal()['transaction_id']
        original=C.BundleTransaction.remove_accounts
        def die(transaction,m):
            original(transaction,m);raise legacy.PowerCut()
        with mock.patch.object(C.BundleTransaction,'remove_accounts',die),self.assertRaises(legacy.PowerCut):self.update('restore')
        self.assertIsNone(self.w.user_id('autod'))
        self.assertTrue(self.w.path(legacy.N.ACTIVE).exists())
        # 开机自启第一个撤掉：断在这里，下次开机也不会去拉起已经删掉的新服务
        self.assertFalse(self.w.path(C.WANTS).exists())
        self.assertEqual(self.update('recover'),0)
        self.assert_no_services()
        self.assert_restored_and_retired(transaction_id)

    def test_each_new_service_write_boundary_recovers_without_leftovers(self):
        class PowerLoss(BaseException):pass
        for path in C.BundleTransaction.paths(None)[len(C.BundleTransaction.paths(None,3)):]:
            fixture=BundleTransaction();fixture.setUp()
            original=C.BundleTransaction.install_bytes
            def die(transaction,target,*args,**kwargs):
                original(transaction,target,*args,**kwargs)
                if target==path:raise PowerLoss()
            try:
                with self.subTest(path=path):
                    fixture.factory48()
                    with mock.patch.object(C.BundleTransaction,'install_bytes',die),self.assertRaises(PowerLoss):fixture.update()
                    # 断电重启：systemd-sysusers.service 开机时按已经写下的 sysusers 文件建账户，恢复也要删掉
                    for conf in C.SYSUSERS:
                        if fixture.w.path(conf).exists():fixture.w.run(['systemd-sysusers',conf])
                    self.assertEqual(fixture.update('recover'),0)
                    for target,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
                        self.assertEqual(fixture.w.path(target).read_bytes(),data)
                    fixture.assert_no_services()
                    self.assertEqual(fixture.final()['phase'],'restored')
            finally:fixture.doCleanups()

    def test_crash_looping_new_service_is_never_installed(self):
        for unit in ('btd','autod','tofd'):
            fixture=BundleTransaction();fixture.setUp()
            try:
                with self.subTest(unit=unit):
                    fixture.factory48()
                    # 新程序一起来就崩（例如蓝牙的 D-Bus 权限不对）：核验等不到稳定运行 → 整体退回
                    fixture.w.crash_service=unit
                    self.assertEqual(fixture.update(),5)
                    self.assertEqual(fixture.final()['phase'],'restored')
                    for target,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):
                        self.assertEqual(fixture.w.path(target).read_bytes(),data)
                    fixture.assert_no_services()
                    if unit in OFFICIAL_BIN:self.assertEqual(fixture.w.units[unit],'active')
            finally:fixture.doCleanups()

    def test_new_service_restarting_during_settle_rolls_back(self):
        self.factory48()
        original=self.ctx.sleep
        def sleep(seconds):
            if seconds==C.SERVICE_SETTLE_S and self.w.path(C.BTD).exists():
                # 第一次核验时在跑，过一会儿 systemd 已经拉起了新的一代（中间崩过）
                self.w.generations['btd']+=100;self.w.publish_controller('btd')
            return original(seconds)
        with mock.patch.object(self.ctx,'sleep',sleep):self.assertEqual(self.update(),5)
        self.assertEqual(self.final()['phase'],'restored')
        self.assert_no_services()

    def test_crash_looping_service_after_install_keeps_restore_available(self):
        self.factory48()
        self.assertEqual(self.update(),0)
        self.w.crash_service='btd'
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['restorable']);self.assertFalse(detail['active'])
        self.assertEqual(self.update('restore'),0)
        # 恢复那一刻新蓝牙在崩溃循环：记成 failed；装之前蓝牙是开着的，恢复后照样把官方原来的 btd 开起来
        self.assertEqual(self.final()['services_at_restore']['btd'],'failed')
        self.assertEqual(self.w.units['btd'],'active')
        self.assert_no_services()

    def test_tof_off_before_install_stays_off_and_is_only_hash_checked(self):
        self.factory48()
        # 中控开机没扫到 ToF：tofd 停着、不开机启动（sensors_auto.py）。事务不替它开
        self.w.units['tofd']='inactive'
        self.assertEqual(self.update(),0)
        self.assertEqual(self.journal()['services']['tofd'],'inactive')
        self.assert_services_installed(tof=False)
        self.assertNotIn(['systemctl','start','tofd'],self.w.calls)
        self.assertEqual(self.update('status'),0)
        self.assertTrue(self.ctx.stdout.lines()[-1]['detail']['bundle_current'])
        # 装完以后中控扫到了 ToF、打开了：跑的是新程序；恢复后跑官方原来的程序
        self.w.units['tofd']='active';self.w.generations['tofd']+=100;self.w.publish_controller('tofd')
        self.assertEqual(self.update('status'),0)
        self.assertTrue(self.ctx.stdout.lines()[-1]['detail']['bundle_current'])
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.units['tofd'],'active')
        self.assert_no_services()

    def test_foreign_autod_unit_refuses_and_existing_account_is_kept(self):
        self.factory48()
        unit=self.w.unit_file('autod');unit.write_bytes(b'[Service]\nExecStart=/usr/bin/false\n')
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertIn('受控配置路径已被占用',str(error.exception))
        self.assertFalse(self.w.path(C.JOURNAL).exists());self.assertFalse(self.w.path(C.AUTOD).exists())
        unit.unlink()
        # 原来就有 autod 账户（不是本事务建的）：恢复时不删
        with self.w.path('/etc/passwd').open('a') as source:source.write('autod:x:970:970::/:/usr/sbin/nologin\n')
        with self.w.path('/etc/group').open('a') as source:source.write('autod:x:970:\n')
        self.assertEqual(self.update(),0)
        self.assertEqual(self.journal()['accounts'],{'autod':True,'mapd':False})
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(self.w.user_id('autod'),970);self.assertIsNone(self.w.user_id('mapd'))

    def test_layout4_record_fields_cannot_be_dropped_or_moved_to_old_layouts(self):
        self.assertEqual(self.update(),0)
        valid=self.journal()
        cases=[]
        changed=json.loads(json.dumps(valid));changed['accounts']={};cases.append(changed)
        changed=json.loads(json.dumps(valid));del changed['state_dirs'];cases.append(changed)
        changed=json.loads(json.dumps(valid));del changed['services']['btd'];cases.append(changed)
        changed=json.loads(json.dumps(valid));changed['services_at_restore']={'tofd':'active'};cases.append(changed)
        changed=json.loads(json.dumps(valid));changed['targets'][C.BTD]['sha256']='a'*64;cases.append(changed)
        for index,value in enumerate(cases):
            with self.subTest(case=index):
                self.w.path(C.JOURNAL).write_text(json.dumps(value))
                with self.assertRaises(legacy.H.Stop):self.update('status')
        self.w.path(C.JOURNAL).write_text(json.dumps(valid))
        self.assertEqual(self.update('status'),0)

    def test_bluetooth_pairing_is_one_switch(self):
        btd=next(c for c in C.SERVICE_COMPONENTS if c['name']=='btd')
        self.assertIs(C.BTD_NO_PAIRING,True)
        self.assertEqual(C.service_dropin(btd),b'[Unit]\nAfter=configd.service\n[Service]\nExecStart=\n'
                         b'ExecStart=/opt/robot/feetech-ft5-r5/btd --insecure-no-pairing\n')
        with mock.patch.object(C,'BTD_NO_PAIRING',False):
            self.assertEqual(C.service_args(btd),(C.BTD,))
            self.assertNotIn(b'pairing',C.service_dropin(btd))
        for component in C.SERVICE_COMPONENTS:
            if component['name']!='btd':
                self.assertEqual(C.service_args(component),(component['path'],'--config','/etc/robot/feetech-ft5/robotd.toml'))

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
            fragment=self.w.path('/etc/systemd/system/'+unit+'.service')
            if unit not in self.w.generations or not fragment.exists():return raw
            values=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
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
                     'mediad.service.d/40-microduck-camera-demand.conf','duck-echo.service','microduck-studio.service',
                     'btd.service','tofd.service'):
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
        self.assert_no_services()
        self.assert_restored_and_retired(transaction_id)
        # 真卡上 tofd.service 和 0.23.2 的逐字节相同（官方没改这个单元），覆盖配置以外不用动它
        self.assertEqual(SHA((Path(__file__).resolve().parent/'fixtures/card-1104-systemd/tofd.service').read_bytes()),
                         '17082237e9394e64d0b79f3d6f97d84a2c0f2300bccd014c25d0e25b5f93b718')

    # ---- 开通过在线更新的 1104 卡：准备工具 prepare-stock-1104-online.pyz 留下的网页覆盖配置是符号链接 ----
    # 2026-12-07 在公版 1104 镜像 + rt0232.4 上离线跑安装事务，被拒「存在未审核的服务覆盖：microduck-studio」。

    PREPARED_LINK='/etc/systemd/system/microduck-studio.service.d/99-stock1104-software-preparation.conf'
    PREPARED_TARGET='../../../../usr/local/lib/microduck-stock1104-online/active/microduck-studio.conf'
    PREPARED_BODY=(b'[Service]\nExecStart=\nExecStart=/usr/bin/python3 -I /usr/local/lib/microduck-stock1104-online/launch.py '
                   b'--listen 0.0.0.0:8000 --state-dir /var/lib/microduck-studio --log-dir /var/log/microduck-studio\n')

    def prepared_card(self):
        """真卡布局 + 准备工具的布局（和卡上一样）：assets/active -> prepared（选择链接），覆盖配置是指向 assets/active/… 的相对链接。"""
        self.factory48();self.card_units()
        assets=self.w.path('/usr/local/lib/microduck-stock1104-online')
        (assets/'prepared').mkdir(parents=True,exist_ok=True)
        (assets/'prepared/microduck-studio.conf').write_bytes(self.PREPARED_BODY)
        (assets/'active').symlink_to('prepared')
        link=self.w.path(self.PREPARED_LINK);link.symlink_to(self.PREPARED_TARGET)
        return link

    def test_prepared_1104_card_studio_symlink_dropin_was_refused_before_the_fix(self):
        self.prepared_card()
        names=C.KNOWN_OVERRIDES['microduck-studio']-{C.PREPARED_STUDIO_DROPIN}
        with mock.patch.dict(C.KNOWN_OVERRIDES,{'microduck-studio':names}):
            with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertEqual(error.exception.reason,'存在未审核的服务覆盖：microduck-studio')
        # 名单放开、但仍按普通文件读（rt0232.4 的 snapshot）：符号链接被当成不安全文件拒绝
        with mock.patch.object(C.BundleTransaction,'service_snapshot',C.BundleTransaction.snapshot):
            with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists());self.assertFalse(self.w.path(C.PREPARED).exists())
        self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),C48)

    def test_prepared_1104_card_installs_and_restores_with_the_preparation_symlink_untouched(self):
        link=self.prepared_card()
        self.assertEqual(self.update(),0)
        row=next(r for r in self.journal()['service_files'] if r['path']==self.PREPARED_LINK)
        self.assertEqual((row['link'],row['resolved'],row['sha256'],row['mode']),
                         (self.PREPARED_TARGET,'/usr/local/lib/microduck-stock1104-online/prepared/microduck-studio.conf',
                          SHA(self.PREPARED_BODY),None))
        self.assertTrue(link.is_symlink());self.assertEqual(os.readlink(link),self.PREPARED_TARGET)
        transaction_id=self.journal()['transaction_id']
        self.assertEqual(self.update('status'),0)
        self.assertTrue(self.ctx.stdout.lines()[-1]['detail']['restorable'])
        self.assertEqual(self.update('restore'),0)
        self.assertTrue(link.is_symlink());self.assertEqual(os.readlink(link),self.PREPARED_TARGET)
        self.assertEqual(link.read_bytes(),self.PREPARED_BODY)
        for path,data in ((C.ROBOTD,C48),(C.PADD,PAD48),(C.MEDIAD,MEDIA)):self.assertEqual(self.w.path(path).read_bytes(),data)
        self.assert_no_services()
        self.assert_restored_and_retired(transaction_id)

    def test_preparation_symlink_changes_after_install_keep_the_scene(self):
        link=self.prepared_card()
        self.assertEqual(self.update(),0)
        prepared=self.w.path('/usr/local/lib/microduck-stock1104-online/prepared/microduck-studio.conf')
        prepared.write_bytes(self.PREPARED_BODY+b'# changed\n')
        with self.assertRaises(legacy.H.Stop) as error:self.update('restore')
        self.assertEqual(error.exception.reason,'服务安装文件已被外部改变，保留现场')
        prepared.write_bytes(self.PREPARED_BODY)
        # 链接换成内容相同的普通文件：也算变了
        link.unlink();link.write_bytes(self.PREPARED_BODY)
        with self.assertRaises(legacy.H.Stop):self.update('restore')
        link.unlink();link.symlink_to(self.PREPARED_TARGET)
        self.assertEqual(self.journal()['phase'],'completed')
        self.assertEqual(self.update('restore'),0)
        self.assertEqual(os.readlink(link),self.PREPARED_TARGET)

    def test_preparation_symlink_pointing_outside_the_assets_is_refused(self):
        link=self.prepared_card();link.unlink()
        self.w.path('/etc/elsewhere.conf').write_bytes(self.PREPARED_BODY)
        link.symlink_to('../../../elsewhere.conf')
        with self.assertRaises(legacy.H.Stop) as error:self.update()
        self.assertIn('允许的目录以外',error.exception.reason)
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        # 别的覆盖配置不许是链接（只认准备工具那一个）
        link.unlink();link.symlink_to(self.PREPARED_TARGET)
        image=self.w.path('/etc/systemd/system/microduck-studio.service.d/10-image.conf')
        body=image.read_bytes();image.unlink()
        self.w.path('/usr/local/lib/microduck-stock1104-online/prepared/10-image.conf').write_bytes(body)
        image.symlink_to('../../../../usr/local/lib/microduck-stock1104-online/prepared/10-image.conf')
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())

    # ---- 镜像出厂就预装好一整套配套驱动（没有安装记录）+ 出厂标记 ----

    def write_marker(self,body):
        path=self.w.path(C.FACTORY);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body);path.chmod(0o644)
        return path

    def test_image_preinstalled_current_vector_with_marker_is_current_and_nothing_to_do(self):
        self.factory_vector()
        transaction=C.BundleTransaction(legacy.H,self.op,self.release,legacy.N)
        body=C.factory_marker('2026.12.7-rt0232.5',transaction.targets())
        self.assertEqual(body,C.factory_marker('2026.12.7-rt0232.5',transaction.targets()),'内容固定')
        value=json.loads(body)
        self.assertEqual((value['schema'],value['robotd'],value['padd'],value['mediad'],value['installed_by']),
                         (C.FACTORY_SCHEMA,C.ROBOTD_SHA256,C.PADD_SHA256,C.MEDIAD_SHA256,'image'))
        self.assertEqual(set(value['targets']),set(transaction.targets()))
        marker=self.write_marker(body)
        self.assertIsNone(transaction.factory_origin(),'本版自己的那一套不是前驱，照旧走「出厂即最新」')
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertTrue(detail['bundle_current']);self.assertTrue(detail['running_verified'])
        self.assertFalse(detail['restorable']);self.assertFalse(detail['active']);self.assertEqual(detail['phase'],'idle')
        self.assertNotIn('reason',detail)
        calls=[c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])]
        self.assertEqual(self.update(),0)
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        self.assertEqual([c for c in self.w.calls if c[:2] in (['systemctl','start'],['systemctl','stop'])],calls)
        with self.assertRaises(legacy.H.Stop):self.update('restore')
        self.assertEqual(marker.read_bytes(),body)

    def marker_card(self):
        """以后的版本遇到镜像预装的那一套（这里用本版代码模拟「以后的版本」）：主程序是审核过的前驱（.48），padd 就是本版
        那份（不在可替换名单里，和 .62 / .66 那种情况一样），一份识别模型说明是旧字节；出厂标记和磁盘逐字节一致。"""
        self.factory_vector(C48,NEW_PAD,MEDIA,emotions=False)
        # 在跑的 autod / mapd 在真卡上一定有 systemd 按 StateDirectory 建的状态目录
        for path in C.NEW_STATE_DIRS:
            state=self.w.path(path);state.mkdir(parents=True,exist_ok=True);(state/'started').write_text('boot')
        notice=next(iter(C.DETECTOR_NOTICES));old=b'older notice from the image\n'
        self.w.path(notice).write_bytes(old)
        targets=C.BundleTransaction(legacy.H,self.op,self.release,legacy.N).targets()
        # 那一版镜像还没有情绪文件
        targets={p:r for p,r in targets.items() if not p.startswith(C.EMOTIONS_DIR+'/')}
        targets={**targets,C.ROBOTD:{'sha256':SHA(C48),'mode':0o755},C.MEDIAD:{'sha256':SHA(MEDIA),'mode':0o755},
                 notice:{'sha256':SHA(old),'mode':0o644}}
        return notice,old,C.factory_marker('2026.12.7-rt0232.5',targets,'replica-imu-verify-control.48')

    def test_without_marker_the_image_vector_is_refused_before_any_change(self):
        notice,old,body=self.marker_card()
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists());self.assertFalse(self.w.path(C.PREPARED).exists())
        self.assertEqual(self.w.path(notice).read_bytes(),old);self.assertEqual(self.w.path(C.ROBOTD).read_bytes(),C48)

    def test_factory_marker_lets_a_later_version_take_over_and_restore_the_image_vector(self):
        notice,old,body=self.marker_card()
        marker=self.write_marker(body)
        self.assertEqual(self.update('status'),0)
        detail=self.ctx.stdout.lines()[-1]['detail']
        self.assertFalse(detail['bundle_current']);self.assertTrue(detail['running_verified']);self.assertTrue(detail['available'])
        self.assertEqual(self.update(),0)
        m=self.journal()
        self.assertEqual(m['factory_origin'],json.loads(body));self.assertEqual(m['old_sha256'],SHA(C48))
        self.assertLess(len(self.w.path(C.JOURNAL).read_bytes()),48*1024,'journal 读取上限 64 KiB')
        self.assertEqual(self.w.path(notice).read_bytes(),C.DETECTOR_NOTICES[notice])
        self.assert_services_installed()
        transaction_id=m['transaction_id']
        self.assertEqual(self.update('restore'),0,self.ctx.stdout.lines()[-1])
        for path,data in ((C.ROBOTD,C48),(C.PADD,NEW_PAD),(C.MEDIAD,MEDIA),(notice,old)):
            self.assertEqual(self.w.path(path).read_bytes(),data,path)
        self.assertEqual(self.archived(transaction_id)['phase'],'restored')
        self.assertEqual(marker.read_bytes(),body)
        # 退回以后磁盘还是标记里那一套：可以再装
        self.assertEqual(self.update(),0)

    def test_marker_that_does_not_match_the_disk_or_names_an_unreviewed_robotd_grants_nothing(self):
        notice,old,body=self.marker_card()
        value=json.loads(body)
        self.write_marker(C.factory_marker('x',{**{p:r for p,r in value['targets'].items()},notice:{'sha256':'0'*64,'mode':0o644}},'x'))
        with self.assertRaises(legacy.H.Stop):self.update()
        self.assertFalse(self.w.path(C.JOURNAL).exists())
        unreviewed={**value['targets'],C.ROBOTD:{'sha256':SHA(b'unreviewed robotd'),'mode':0o755}}
        self.w.path(C.ROBOTD).write_bytes(b'unreviewed robotd')
        self.write_marker(C.factory_marker('x',unreviewed,'x'))
        transaction=C.BundleTransaction(legacy.H,self.op,self.release,legacy.N)
        self.assertIsNone(transaction.factory_origin())
        self.write_marker(b'{"schema":"microduck-controller-factory/1"}\n')
        self.assertIsNone(transaction.factory_origin())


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
