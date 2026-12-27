// ignore_for_file: avoid_print
// 每一页、每种样子都打开看一遍。平时跑它就是量版面：不溢出、不截断、不叠字、都点得到。
//
// 出图：SHOTS=1（再加 LAND=1 连横屏一起出），图在 out/pages/，看得见的字在 out/pages/<组>.txt
// 只看一部分：AREA=calib（remote calib wizard pad voice play me kit pair），ONLY='舵机|IMU'
// 多量几种屏幕：FULL=1
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

import 'pages/case.dart';
import 'pages/cases_calib.dart';
import 'pages/cases_kit.dart';
import 'pages/cases_me.dart';
import 'pages/cases_pad.dart';
import 'pages/cases_pair.dart';
import 'pages/cases_play.dart';
import 'pages/cases_remote.dart';
import 'pages/cases_voice.dart';
import 'pages/cases_wizard.dart';
import 'pages/runner.dart';
import 'support/harness.dart';

void main() {
  final env = Platform.environment;
  final areas = <String, List<Case>>{
    'remote': remoteCases(),
    'calib': calibCases(),
    'wizard': wizardCases(),
    'voice': voiceCases(),
    'play': playCases(),
    'me': meCases(),
    'kit': kitCases(),
    'pad': padCases(),
    'pair': pairCases(),
  };
  final only = env['ONLY'] == null ? null : RegExp(env['ONLY']!);
  final shots = env['SHOTS'] == '1';
  for (final MapEntry(key: area, value: list) in areas.entries) {
    if (env['AREA'] != null && !env['AREA']!.split(',').contains(area)) continue;
    final texts = StringBuffer();
    final dir = '${Directory.current.path}/out/pages';
    for (final c in list) {
      if (only != null && !only.hasMatch(c.name)) continue;
      appTest('$area ${c.name}', (t) async {
        if (shots) {
          await pictures(t, c, '$dir/$area', texts, land: env['LAND'] == '1');
          if (actError != null) fail('打不开：$actError');
          return;
        }
        final found = await measure(t, c, full: env['FULL'] == '1');
        if (found.isEmpty) return;
        print('✗ ${c.name}');
        found.forEach((k, v) => print('✗     $k   ← ${v.take(4).join('；')}${v.length > 4 ? ' …共 ${v.length}' : ''}'));
        fail('${c.name}：${found.length} 处');
      });
    }
    tearDownAll(() {
      if (texts.isEmpty) return;
      File('$dir/$area.txt')
        ..parent.createSync(recursive: true)
        ..writeAsStringSync(texts.toString());
    });
  }
}
