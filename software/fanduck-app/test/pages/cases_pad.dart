// 手柄（急停、改按键）、走路和站立模型
import 'dart:async';

import 'package:fanduck/robot/studio_link.dart';
import 'package:fanduck/ui/me_hw2_models.dart';
import 'package:fanduck/ui/me_hw_pad.dart';
import 'package:fanduck/ui/me_pad_keys.dart';
import 'package:fanduck/ui/me_pages.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/harness.dart';
import 'case.dart';
import 'data.dart';

/// 上手清单里「测急停」那一步写成 [state]：ok 是真按过
void estopRow(FakeRobot r, String state) {
  final o = onboarding(false);
  r.studio.state = {
    ...?r.studio.state,
    'onboarding': {
      ...o,
      'rows': [
        for (final e in o['rows'] as List)
          if (e['key'] == 'estop') {'key': 'estop', 'n': 5, 'title': '测急停', 'state': state, 'text': 'DualSense Wireless Controller 测过：松开 Select 到卸力 184 ms'} else e,
      ],
    },
  };
}

/// 快照里的急停检查换掉一条
Map<String, dynamic> badCheck(String key, bool? ok, String why, [Map<String, dynamic>? test]) {
  final s = padSnap(estop: ok == false ? 'bad' : 'unknown', connected: key != 'pad');
  final estop = {...s['estop'] as Map};
  estop['checks'] = [
    for (final c in padSnap()['estop']['checks'] as List)
      if (c['key'] == key) {...c as Map, 'ok': ok, 'why': why} else c,
  ];
  return {...s, 'estop': estop, 'estop_test': ?test};
}

Map<String, dynamic> testing(String state, [Map<String, dynamic> more = const {}]) => padSnap(test: {'state': state, ...more});

/// 模型那份数据改一改
Map<String, dynamic> models(void Function(Map<String, dynamic> d) edit) {
  final v = modelsView();
  edit(v['data'] as Map<String, dynamic>);
  return v;
}

List<Case> padCases() => [
  Case('手柄-没测过', page: () => const PadPage(), tweak: fullRobot),
  Case('手柄-急停管用', page: () => const PadPage(), tweak: (r) {
    fullRobot(r);
    estopRow(r, 'ok');
  }),
  Case('手柄-急停不管用', page: () => const PadPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', badCheck('padd', false, 'padd 现在是 inactive'));
  }),
  Case('手柄-急停不确定', page: () => const PadPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', padSnap(estop: 'unknown'));
  }),
  Case('手柄-没连上', page: () => const PadPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', badCheck('pad', false, '配过的手柄都没开'));
  }),
  Case('手柄-没配过', page: () => const PadPage(), tweak: (r) {
    fullRobot(r);
    final s = badCheck('pad', false, '还没配手柄');
    putFrame(r, 'pad', {...s, 'status': {...s['status'] as Map, 'pads': <Map>[]}});
  }),
  Case('手柄-读不到', page: () => const PadPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', padSnap(known: false, connected: false, estop: 'unknown'));
  }),
  Case('手柄-老软件没快照', page: () => const PadPage(), tweak: (r) {
    fullRobot(r);
    r.studio.padSnapshot = null;
  }),
  Case('手柄-离线', page: () => const PadPage(), tweak: offline),
  Case('按键表-我的', page: () => const PadKeyTablePage(), tweak: fullRobot),
  Case('按键表-老软件', page: () => const PadKeyTablePage(), tweak: (r) {
    fullRobot(r);
    r.studio.knowns['/api/pad-keys'] = false;
  }),
  Case('按键表-老软件详细', page: () => const PadKeyTablePage(), tweak: (r) {
    fullRobot(r);
    r.studio.knowns['/api/pad-keys'] = false;
  }, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('按键表-没读到', page: () => const PadKeyTablePage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models'] = StudioResponse(500, {'ok': false, 'error': '主程序连接或回读失败，暂时无法确认运行配置'});
  }),
  Case('按键表-离线', page: () => const PadKeyTablePage(), tweak: offline),
  Case('配过的手柄', page: () => const PadKnownPage(), tweak: fullRobot),
  Case('配过的手柄-详细', page: () => const PadKnownPage(), tweak: fullRobot, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('改按键-我的', page: () => const PadKeysPage(), tweak: fullRobot),
  Case('改按键-整理提示', page: () => const PadKeysPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/pad-keys'] = padKeysView(multi: false);
  }),
  Case('改按键-试按键', page: () => const PadKeysPage(), tweak: fullRobot, act: (t, r) async {
    await tapOn(t, find.byType(Switch));
  }),
  Case('改按键-试按键没手柄', page: () => const PadKeysPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', padSnap(connected: false));
  }, act: (t, r) async {
    await tapOn(t, find.byType(Switch));
  }),
  Case('改按键-改完一句', page: () => const PadKeysPage(), tweak: fullRobot, act: (t, r) async {
    await tapOn(t, has('左摇杆 左右'));
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: has('不用')), last: false);
    await tapOn(t, find.descendant(of: find.byType(BottomSheet), matching: tx('保存')));
  }),
  Case('改按键-选键', page: () => const PadKeysPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, has('摇杆管头'), last: false)),
  Case('改按键-选键无手柄', page: () => const PadKeysPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', padSnap(connected: false));
  }, modal: 'sheet', act: (t, r) => tapOn(t, tx('慢走'), last: false)),
  Case('改按键-摇杆', page: () => const PadKeysPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, has('左摇杆 上下'))),
  Case('改按键-恢复确认', page: () => const PadKeysPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, tx('恢复出厂按键'))),
  Case('改按键-没装组件', page: () => const PadKeysPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/pad-keys'] = {
      'ok': true,
      'data': {'supported': false, 'why': '手柄服务（padd）还不认按键设置：先到「设置 → 配套驱动更新」装新版配套驱动（control.69）'},
    };
  }),
  Case('改按键-太旧', page: () => const PadKeysPage(), tweak: (r) {
    fullRobot(r);
    r.studio.knowns['/api/pad-keys'] = false;
    r.studio.replies['/api/pad-keys'] = StudioResponse(404, {'ok': false, 'error': 'not found'});
  }),
  Case('改按键-存坏了', page: () => const PadKeysPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/pad-keys'] = {
      'ok': true,
      'data': {
        ...padKeysView(mine: false)['data'] as Map,
        'effective': {'source': 'fallback', 'error': 'keys.lb+south: unknown function "do:abc"', 'config': padFactory()},
      },
    };
  }),
  Case('改按键-离线', page: () => const PadKeysPage(), tweak: offline),
  Case('急停-没测', page: () => const PadEstopPage(), tweak: fullRobot),
  Case('急停-检查没过', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', padSnap(estop: 'bad'));
  }),
  Case('急停-标定没做完', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', badCheck('robotd', false, '调试模式：Select 不经过主程序'));
  }),
  Case('急停-没连手柄', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', badCheck('pad', false, '配过的手柄都没开'));
  }),
  Case('急停-开始确认', page: () => const PadEstopPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, tx('开始测'))),
  Case('急停-第1步', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', testing('need_torque', {'why': '还在确认它上着力：等第 2 步亮了再按 Select'}));
  }),
  Case('急停-第2步', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', testing('armed'));
  }),
  Case('急停-按太久', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', testing('pressed', {'held_long': true, 'held_s': 1.7}));
  }),
  Case('急停-过了', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', testing('passed', {'ms': 184}));
  }),
  Case('急停-没卸力', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', testing('failed', {
      'failed_at': 'readback',
      'why': '松开 Select 3 秒了，回读扭矩还没关',
      'fix': 'padd 可能没把卸力转给主程序（看日志里 padd 那几行）。先用顶上的「卸力」或者关电源',
    }));
  }),
  Case('急停-没过', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', testing('failed', {
      'failed_at': 'long',
      'why': 'Select 按住满 2 秒了：padd 发的是「坐下、卸力、关机」（robot.shutdown），不是急停。这次不算',
      'fix': '鸭子可能正在坐下关机：等它停稳（关机了就重新开机），再测一次，这回短按一下就松开',
    }));
  }),
  Case('急停-没过又没准备好', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', badCheck('robotd', false, '主程序还在启动', {'state': 'failed', 'failed_at': 'long', 'why': 'Select 按住满 2 秒了'}));
  }),
  Case('急停-测着手柄关了', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', badCheck('pad', false, '配过的手柄都没开', {'state': 'armed'}));
  }),
  Case('急停-过了又关手柄', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', badCheck('pad', false, '配过的手柄都没开', {'state': 'passed', 'ms': 184}));
  }),
  Case('急停-详细', page: () => const PadEstopPage(), tweak: (r) {
    fullRobot(r);
    putFrame(r, 'pad', testing('passed', {'ms': 184}));
  }, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('急停-离线', page: () => const PadEstopPage(), tweak: offline),
  Case('模型-有导入的', page: () => const ModelsPage(), tweak: fullRobot),
  Case('模型-只有内置', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models'] = models((d) {
      d['items'] = [for (final it in d['items'] as List) if (it['source'] == 'builtin') it];
      for (final s in d['slots'] as List) {
        s['error'] = null;
        s['model_id'] = s['default_id'];
        s['is_default'] = true;
      }
      // 「站立（独立）」出厂就没装
      final stand = (d['slots'] as List).last as Map;
      (d['items'] as List).removeLast();
      stand
        ..['model_id'] = null
        ..['path'] = null
        ..['default_disabled'] = true;
    });
  }),
  Case('模型-要卸力', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models'] = models((d) => d['capabilities'] = {
      ...d['capabilities'] as Map, 'select': false, 'reason': '请先卸力，等待主程序确认已卸力后再修改模型或按键', //
    });
  }),
  Case('模型-没装组件', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models'] = modelsView(blocked: true);
  }),
  Case('模型-换过独立站立', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models'] = models((d) {
      (d['items'] as List)
        ..removeWhere((it) => it['id'] == 'builtin-stand')
        ..add({'id': 'm4', 'name': '站得稳', 'source': 'imported', 'allowed_slots': ['stand'], 'slots': ['stand'], 'installed': true, 'can_delete': false, 'reason': '模型仍被运行槽、技能或持久化配置引用，请先切换或恢复默认'});
      ((d['slots'] as List).last as Map)
        ..['model_id'] = 'm4'
        ..['default_disabled'] = true
        ..['is_default'] = false;
    });
  }),
  Case('模型-别的模型', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models'] = models((d) => ((d['slots'] as List).first as Map)
      ..['model_id'] = null
      ..['path'] = '/home/pi/try/walk_new.onnx');
  }, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('模型-换的确认', page: () => const ModelsPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, tx('用这个'), last: false)),
  Case('模型-恢复确认', page: () => const ModelsPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, tx('恢复内置'), last: false)),
  Case('模型-换不成', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models/op'] = StudioResponse(503, {'ok': false, 'error': '模型切换失败：模型加载未确认：技能模型或槽回读尚不一致；已回退到原来的模型'});
  }, act: (t, r) async {
    await tapOn(t, tx('用这个'), last: false);
    await tapOn(t, tx('换上'));
    await tapOn(t, tx('详细信息'));
  }),
  Case('模型-正在换', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models/op'] = (_) => Completer<void>().future;
  }, act: (t, r) async {
    await tapOn(t, tx('用这个'), last: false);
    await tapOn(t, tx('换上'));
  }),
  Case('模型-换好了', page: () => const ModelsPage(), tweak: fullRobot, act: (t, r) async {
    await tapOn(t, tx('用这个'), last: false);
    await tapOn(t, tx('换上'));
  }),
  Case('模型-改名删除', page: () => const ModelsPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, find.byIcon(Icons.more_vert_rounded))),
  Case('模型-在用的删不了', page: () => const ModelsPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) => tapOn(t, find.byIcon(Icons.more_vert_rounded), last: false)),
  Case('模型-删除确认', page: () => const ModelsPage(), tweak: fullRobot, modal: 'sheet', act: (t, r) async {
    await tapOn(t, find.byIcon(Icons.more_vert_rounded));
    await tapOn(t, tx('删除'));
  }),
  Case('模型-导入的名字', page: () => const ModelSheetProbe(), tweak: fullRobot),
  Case('模型-没读到', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    r.studio.replies['/api/models'] = StudioResponse(500, {'ok': false, 'error': '主程序连接或回读失败，暂时无法确认运行配置'});
  }),
  Case('模型-它没回话', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    const why = '主程序连接或回读失败，暂时无法确认运行配置';
    r.studio.replies['/api/models'] = models((d) {
      for (final s in d['slots'] as List) {
        s
          ..['model_id'] = null
          ..['path'] = null
          ..['error'] = null
          ..['is_default'] = false;
      }
      d['error'] = why;
      d['capabilities'] = {...d['capabilities'] as Map, 'select': false, 'delete': false, 'reason': why};
    });
  }),
  Case('模型-模型库坏了', page: () => const ModelsPage(), tweak: (r) {
    fullRobot(r);
    const why = '模型库无法读取：Expecting value: line 1 column 1 (char 0)';
    r.studio.replies['/api/models'] = models((d) => d
      ..['items'] = <Map>[]
      ..['error'] = why
      ..['capabilities'] = {'import': false, 'select': false, 'rename': false, 'delete': false, 'reason': why, 'import_reason': why});
  }, act: (t, r) => tapOn(t, tx('详细信息'))),
  Case('模型-离线', page: () => const ModelsPage(), tweak: offline),
];

/// 选文件的界面在这里打不开：导入前问的那张卡片单独看一眼
class ModelSheetProbe extends StatelessWidget {
  const ModelSheetProbe({super.key});
  @override
  Widget build(BuildContext context) => const Scaffold(
    backgroundColor: Color(0xFFA8A49E),
    body: Align(
      alignment: Alignment.bottomCenter,
      child: ModelNameSheet(
        title: '导入到 microduck-98D6？',
        body: 'walk_flat_terrain_v24_feetech_hd1910.tar.gz\n要一两分钟，导入后不会自动换上',
        label: '名字（可以不填）',
        ok: '导入',
        allowEmpty: true,
      ),
    ),
  );
}
