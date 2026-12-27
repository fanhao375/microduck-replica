import 'dart:async';
import 'dart:io' show sleep;

import 'package:fanduck/robot/calib_text.dart';
import 'package:fanduck/robot/calib_zero.dart';
import 'package:fanduck/robot/errors.dart';
import 'package:fanduck/robot/robot.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_bus.dart';

const left = [20, 21, 22, 23, 24], right = [10, 11, 12, 13, 14], head = [30, 31, 32, 33, 34];
const all15 = [...left, 30, 31, 32, 33, 34, ...right];

/// 「摆好了」正常要发的四条
List<String> zeroCmds(List<int> ids) => [
  'servo.op torque on=1 ids=$ids',
  "servo.op calib_plan ids='${ids.join(',')}'",
  "servo.op calibrate ids='${ids.join(',')}'",
  "servo.op calib_plan ids='${ids.join(',')}'",
];

/// 这几颗存进去的零位都准
Matcher get zeroed => predicate<FakeServo>((s) => s.wrong.abs() < .6, '零位是准的');
Iterable<FakeServo> servos(FakeDuck d, List<int> ids) => ids.map((i) => d.servos[i]!);

/// 站着时读到的样子（官方站姿，报告里的 15 个数）：离零位几步
const stand = {21: 57, 22: 299, 23: 3, 24: -295, 30: -228, 31: -228, 11: -57, 12: -298, 13: -3, 14: 295};

/// 它不肯做时的原话（照抄 studio 的 app.py、servo.py、servo_ops.py、imu.py、commit.py、helper.py 和小助手）→ 手机上该说的
const _held = '主程序没停（策略在跑、正在回站姿，或者坐姿没放行）', _back = '；已经换回原来的文件和模式，又起了一次主程序';
const _flag = '。主程序现在被旗挡着起不来：处理好以后再点「连接」接管、用完点交还；或者重启鸭子', _nothing = '。主程序什么都没存（Nothing saved）';
const says = <String, List<String>>{
  // ---------- 点开始
  '它还在动，先点「站立锁定」停下': [
    '鸭子在走或者策略在跑：先停下或坐下，再进舵机页（现在只读）',
    '先停下模型并保持 HOME：正在起身或策略接管时不能采数',
    '请恢复 HOME 站姿并保持模型停止，再验证并保存这次精校结果',
  ],
  '正在更新软件，等它装完': ['软件更新正在进行，请等待完成；急停仍可使用', 'native_update_active：主程序更新记录读不回；先恢复主程序更新'],
  '手柄正在改键，先在电脑版做完': ['请先完成或取消手柄映射并回中；网页卸力仍可使用'],
  '电脑版上的 IMU 校准还没做完，先去那边点完或取消': [
    'IMU 标定 / 类型切换会话未结束：先验证完成或取消；卸力仍可使用',
    'imu_recalibrate_active：初次 IMU 校准正在重做：先完成或取消，再操作舵机 / 写整份标定',
    '初次 IMU 校准重做会话已经开着：继续或取消',
    '重做初次 IMU 校准的模式切换未完成：先取消或恢复会话',
    '先完成或取消当前安装方向标定会话',
    'IMU 验证期间出现另一份重做会话：未完成',
  ],
  '它的软件太旧，更新后才能做': [
    '这一版还不支持「servo.open」',
    '这只鸭子没配舵机总线',
    '这只鸭子没开 IMU 页的后端',
    '这只鸭子没开「写进主程序」',
    '没装 robotd 的保护（drop-in），不肯停主程序：保护没装好：/etc/systemd/system/robotd.service.d/zzzz-studio-bus.conf 不在',
    '当前主程序不支持 ID200 独立直立 / 前倾核验：请安装 API43 配套主程序后重新验证。未发送验证或保存请求',
    '主程序版本太旧，标定模式还不会站：要更新主程序',
    '验证写入需要新版 root 小助手和 sudoers',
    '小助手太旧，重装 deploy/install.sh',
  ],
  // 这时它多半已经软在人手里：不能说「先点「站立锁定」」
  '没接上舵机。扶好，等几秒再试一次；还不行就关机再开': [
    '$_held：策略在跑（站着、技能或身体姿态模式）：先按手柄 Start 或点「停下」，等它 2 秒平滑回站姿，再点接管',
    '$_held：等了 3 秒还没到站姿保持：正在回站姿',
    '$_held：LB 起身还没结束',
    '$_held：主程序在跑，但不回话：timed out。等几秒再试',
    '$_held：看不懂主程序现在的状态（mode=motion，phase=waiting_for_bus）',
    '$_held：主程序没报扭矩状态（torque_state_confirmed 不知道）',
    '主程序停不下来（KILL 也没停）：主程序停不下来（KILL 以后也没停）。旗留着，别开串口$_flag',
    '串口还被占着：串口 /dev/ttyS2 还被占着（pid 812 robotd）。旗留着；看是谁开着它$_flag',
  ],
  '没接上舵机，关机再开试试': [
    'TimeoutExpired',
    'RuntimeError: 主程序 robotd 还在用舵机总线。先停主程序（下一步做成网页上一键接管）',
    "SerialException: [Errno 2] could not open port /dev/ttyS2: [Errno 2] No such file or directory: '/dev/ttyS2'",
    '先选一个串口（电脑上插 USB 转 TTL）或者「演示（没接舵机）」',
  ],
  '电脑版正开着演示，先在那边点「交还主程序」': ['调舵机中不能换串口：先点「交还主程序」，再换'],
  '它可能还硬着。先扶住它，再点「开始」': ['上次 Studio 退出时可能还有舵机保持着：先去舵机页接管总线才能卸力（急的话关电源）'],
  // ---------- 调的时候
  '调舵机已经停了，再点「开始」': ['舵机总线还没接管：刷新舵机页重试', '舵机总线没打开：先点「开始调舵机」'],
  '正在退出调舵机，先扶住它': ['正在交还主程序：舵机操作不收了', '正在交还主程序：卸力锁着，不许再上力'],
  '刚才卸过力': ['刚才全部卸了力：先点「全部扭矩开」或某颗的「保持」，再让它动'],
  '有的关节没软。先扶住它，再点一次「卸力」': ['2 颗没确认：[20, 21]'],
  '没有能恢复的了': ['没有可撤销的中位校准'],
  '上一步还没做完，等几秒再点': [
    '还有舵机操作没做完（calibrate），等了 10 秒：没交还。等它做完再点「交还主程序」',
    '小助手正忙（板端脚本在跑，或者另一个总线操作没跑完）：拿不到管理锁 /run/microduck-service-management.lock：板端脚本正在跑？等它跑完再试',
    '上一项采集或标定操作还没结束：等它完成再继续',
    '安装方向正在验证：等当前操作结束，紧急时仍可卸力',
    '初次 IMU 校准正在切换：等这一步结束',
    '已经在写了，等它跑完',
  ],
  '它已经软了，但还没退出来。再点一次': ['2 颗加速度/速度没写回（#20、#21）：没交还。舵机已经松了；再点一次「交还主程序」重试'],
  // ---------- 量 IMU
  '还在调舵机，先退出来再试': [
    '舵机页占着总线：先交还主程序',
    '舵机页正占着总线：先在舵机页点「交还主程序」再写',
    '还没准备好：舵机总线：舵机页正开着总线：先在舵机页点「交还主程序」',
  ],
  '它还没停稳，扶住别动再试': ['等关节停稳后再采数，也可扶稳并卸力后采数', '双手扶稳鸭子，等站姿关节停稳或确认已卸力后再采数'],
  '等它站稳再试': ['站姿使能或标定模式切换尚未结束：等站稳后再采数', 'LB 起身还没结束：等它回站姿再写'],
  '没读到它的读数，等几秒再试': [
    'IMU 或关节读数不新鲜：等实时数据恢复再采数',
    '只采到 4 个有效 IMU 读数（至少 15 个）：检查模块接线，或者重新接好再开机',
    '主程序没有 IMU 读数：检查模块接线，确认主程序在标定模式并且读数在更新$_nothing',
    '还没读到主程序的 15 颗标定：等几秒再试',
  ],
  '刚才量的不算了，从头再来一次': [
    'IMU 验证期间上下文已改变：重新采数再验证',
    '粗校采数期间 IMU 来源 / 总线板卡 / 模式 / 会话改变：重新采数',
    '这份方向不是刚刚粗校算出来的：重新算一次再验证',
    '站姿使能或卸力状态已改变，未发送验证请求。请扶稳后重新验证。',
  ],
  '没摆正。双手托平，再来一次': ['没有摆正：双手托起鸭子，让主程序看到的倾角 ≤5°；如果怎么摆都超，安装方向可能不对$_nothing'],
  '低头的方向对不上。从头再来，往前低头': ['低头方向不对：模块装法可能反了，或者绕竖直轴转了约 90°。对照模块实际装法重做$_nothing'],
  '没看到它低头。摆正以后，20 秒里往前低头、停住': ['超时没看到往前低头：摆正以后要在 20 秒内往前低头 15–30° 并停住$_nothing'],
  '没通过。扶住它，再来一次': [
    'HOME 保持中断或反馈不再新鲜：扶稳后再验证$_nothing',
    '主程序没通过验证：something odd$_nothing',
    '主程序未返回有效的独立直立 / 前倾核验结果：来源须一致、直立残差须在 0–5°、前倾须 ≥12°、朝前误差须 ≤20°。不能确认通过，请检查 API43 配套主程序后重新核验',
  ],
  '刚才卸过力。扶好，再来一次': ['验证被卸力打断了：扶好鸭子，重新做一次$_nothing', '站起来的途中被卸力打断了'],
  '没站起来。看看有没有卡住，再试一次': ['有关节转不到站姿（左膝 差 12°）：多半是方向反了或者被卡住，已经卸力。去舵机页核对方向', '没站起来：timed out'],
  '已经取消了': ['没有可取消的初次 IMU 校准重做会话'],
  // ---------- 保存
  '先扶住它，点「卸力」，软了再试': [
    '还没准备好：鸭子姿势：鸭子在走 / 站着：先坐下或卸力再写',
    '还没准备好：鸭子姿势：鸭子在标定模式站着（站姿使能）：先在 IMU 页点「失能」或者顶上「卸力」，扶好再写；IMU 方向：标定模式：先在 IMU 页粗校一次，交给主程序验证',
    '鸭子在走 / 站着：先坐下或卸力再写',
    '先扶稳并卸力，等主程序确认全部失能、临时增益已恢复',
    '静止和前倾可以保持 HOME 采集；验证写入前先扶稳并卸力，已采结果会保留',
    '方向已保存，请扶稳并卸力，等待切回原模式',
  ],
  '它还没准备好，等几秒再试': [
    '主程序在跑，但不回话：timed out。等几秒再试',
    '没有跟主程序的连接：等它起来再试',
    '当前 IMU 来源还没读回',
    '主程序还没报用的是哪颗 IMU：等几秒再试',
    '还没准备好：主程序：主程序没在跑（或者还没连上）：等几秒；一直不好就去日志页看它为什么没起来；主程序模式：连上主程序才判得出现在是什么模式；IMU 方向：主程序还没报用的是哪颗 IMU',
    '还没准备好：主程序模式：标定模式，主程序还在启动（phase=booting）：起来以后才有舵机读数，等几秒；IMU 方向：标定模式：先在 IMU 页粗校一次，交给主程序验证',
    '还没准备好：主程序模式：运动模式，但主程序还没进控制阶段（phase=homing）。照日志页的提示处理',
  ],
  '它一直没起来，关机再开试试': ['还没准备好：主程序模式：标定模式，主程序一直报「启动中」（phase=starting，已经 75 秒了）：主程序可能其实起来了、只是状态没更新（旧版主程序的毛病），也可能卡在启动：去日志页看主程序最后说了什么'],
  '有的舵机读不到，看看插头松没松': [
    '还没准备好：主程序模式：标定模式，主程序起来了，但读舵机出错：timeout。先看舵机电源和线',
    '还没准备好：主程序模式：标定模式，但 last_sample 里只有 14 颗舵机、读数已经不新了：先开舵机电源，等几秒',
  ],
  '还有关节没调过零位，先调完再保存': ['还没准备好：舵机零位：还有 10 颗没在一键中位校过：左髋偏航、左髋横滚、左髋俯仰、左膝、左踝、脖子俯仰…；IMU 方向：还没在 IMU 页校过安装方向'],
  'IMU 要先校准，再保存': [
    '还没准备好：IMU 方向：标定模式：先在 IMU 页粗校一次，交给主程序验证',
    '还没准备好：IMU 方向：还没在 IMU 页校过安装方向',
    '还没准备好：IMU 方向：IMU 总线板卡已改变：去 IMU 页重新标定',
    '还没准备好：IMU 方向：IMU 芯片换过了（现在用 LSM6DSV16X，记下来的是 bus）：重校一次',
    '旧 IMU 草稿已失效，请重新校准并核验',
    '总线 IMU 类型与已验证方向不一致：先到 IMU 页重新标定',
    'Qinmo 安装方向还未由主程序验证，不能跳过',
  ],
  '没存上，还是原来的。再试一次': [
    '写进去了，但主程序没在 40 秒内起来（没连上 hello）$_back',
    '等 30 秒主程序还没进运动模式：mode=motion，phase=starting$_back',
    '主程序打不开舵机总线：bus timeout。舵机电源开了吗？$_back',
  ],
  '没存上。关机再开，再存一次': [
    '写进去了，但主程序没在 40 秒内起来（没连上 hello）；回滚没完全成功（文件没完全换回、主程序回滚后没起来），去日志页导出诊断包',
    '主程序已重启，但标定读回来跟写进去的不一致：left_knee；回滚结果不知道，去日志页导出诊断包',
  ],
  '没存上，它的存储满了': ['写到一半出错：OSError: [Errno 28] No space left on device$_back', '无法停用旧 IMU 草稿，未发送验证请求。请检查存储空间和写入权限。'],
  '不知道存上没有，等一会儿再看': [
    '等了 180 秒小助手还没回最终结果；它可能还在独立单元里跑。过一会儿看日志页或重新打开 Studio',
    '连接中断，未收到验证结果：重新连接后检查当前保存的方向',
    '主程序验证回包后，标定没读回确认：timed out',
    'IMU 方向已验证，但运动模式还没读回确认',
  ],
  '没做成。电脑版的日志里写着为什么': ['主程序的标定模式不是镜像设的，不敢自动切，去日志页导出诊断包'],
  // ---------- 认不出来的
  '没做成，再试一次': ["Studio 出错：KeyError: 'rows'", '不认识的指令：foo', ''],
};

void main() {
  group('它不肯做时说的话', () {
    for (final MapEntry(key: say, value: raws) in says.entries) {
      test('「$say」', () {
        for (final raw in raws) {
          expect(calibWhy(refused(raw)), say, reason: raw);
        }
      });
    }

    test('哪一句都不叫人「开始走路」，也不把它内部的说法漏出来', () {
      for (final say in says.keys) {
        expect(say, isNot(contains('开始走路')));
        expect(say.replaceAll('「交还主程序」', ''), isNot(matches(RegExp('主程序|小助手|总线|串口|扭矩|失能|回滚|robotd|Studio|HOME|phase|mode', caseSensitive: false))), reason: say);
        expect(say.length, lessThanOrEqualTo(26), reason: say);
      }
      // 遥控那一套就会这么说：所以这里另写一套
      expect(refusalText('鸭子在走或者策略在跑：先停下或坐下，再进舵机页（现在只读）'), contains('开始走路'));
    });

    test('断了、超时、没连上：做没做成不知道；它明说不做的、换了一只的不算', () {
      for (final code in ['timeout', 'cut', 'not_connected']) {
        expect(isUnsure(QError(code)), isTrue, reason: code);
        expect(calibWhy(QError(code)), isNotEmpty);
      }
      expect(isUnsure(refused('刚才全部卸了力')), isFalse);
      expect(isUnsure(QError('superseded')), isFalse);
      expect(isUnsure(StateError('')), isFalse);
      expect(calibWhy(QError('timeout')), '它没回应，等几秒再看');
      expect(calibWhy(QError('refused')), '没做成，再试一次');
    });
  });

  group('一路顺', () {
    for (final sign in [-1, 1]) {
      busTest('站着时开始，三处依次摆好、调完、交还：命令和顺序都对，零位都准（偏移是${sign < 0 ? '减' : '加'}的舵机）', duck: () => FakeDuck(sign: sign), (b) async {
        final z = b.z;
        await b.run(.3);
        expect(z.phase, DeskPhase.closed);
        expect(z.unsaved, isFalse);
        expect(await b.wait(z.open()), isTrue);
        await b.run(.2);
        expect(b.log, ['relax', 'servo.ports', 'servo.open']);
        expect((z.phase, z.mine, z.live, z.up), (DeskPhase.open, true, true, false));
        expect(z.stiff(all15), isFalse);

        for (final (n, p) in ZeroPart.values.indexed) {
          b.studio.sent.clear();
          expect(await b.zero(z.left(p)), isNull);
          expect(b.log, zeroCmds(p.ids));
          expect(z.note, isNull);
          expect(z.partDone(p), isTrue);
          expect(z.done.length, (n + 1) * 5);
          expect(z.stiff(p.ids) && p.ids.every((i) => z.holds(i) == true), isTrue, reason: '调完自己撑住');
        }
        expect(z.allDone, isTrue);
        expect(z.touched, all15.toSet());
        expect((z.unsaved, z.canRestore, z.doing), (true, true, null));
        expect(servos(b.duck, all15), everyElement(zeroed));
        expect(b.duck.writes, {for (final i in all15) i: 1});

        b.studio.sent.clear();
        final f = z.close();
        await b.run(.3);
        expect(z.phase, DeskPhase.closing);
        expect(await b.wait(f), isTrue);
        await b.until(() => z.up, what: '主程序起来');
        expect(b.log, ['servo.close']);
        expect((z.phase, z.mine, z.live, z.canRestore), (DeskPhase.closed, false, false, false));
        expect(z.unsaved, isTrue, reason: '还没保存');
        expect(z.done, all15.toSet());
        z.saved();
        expect((z.done.isEmpty, z.touched.isEmpty), (true, true));
        expect(b.notes, isEmpty);
      });
    }

    busTest('松开一处重摆：只松这几颗，再调一次以后面那次为准', (b) async {
      final z = b.z;
      await b.open();
      b.duck.pose(left, 4);
      await b.zero(left);
      expect(z.partDone(ZeroPart.left), isTrue);
      b.studio.sent.clear();
      expect(await b.wait(z.free(left)), isTrue);
      expect(b.log, ['servo.op torque on=0 ids=$left']);
      expect(z.partDone(ZeroPart.left), isFalse);
      expect(z.touched, left.toSet(), reason: '松开了，零位还是动过的');
      b.duck.pose(left, 0);
      await b.zero(left);
      expect(z.partDone(ZeroPart.left), isTrue);
      expect(servos(b.duck, left), everyElement(zeroed));
      expect(await b.wait(z.free(const [])), isFalse, reason: '空的在它那边是全部 15 颗，不发');
      expect(await b.zero(const []), isNull);
      expect(b.sent('servo.op'), 5);
    });

    busTest('已经开着（电脑上开的，或者 App 重开过）：说「接着调」就接着，撑着又在零位的算调好了', duck: () => FakeDuck(posture: 'limp'), (b) async {
      final z = b.z, d = b.duck;
      await d.pc(b, 'servo.open');
      await d.pc(b, 'servo.op', {'op': 'torque', 'on': 1, 'ids': left});
      await d.pc(b, 'servo.op', {'op': 'calibrate', 'ids': '20-24'});
      await b.run(.3);
      expect((z.phase, z.mine, z.live), (DeskPhase.open, false, false));
      z.adopt();
      expect((z.mine, z.live), (true, true));
      expect(z.done, left.toSet());
      await b.run(1.2);
      expect(z.unsaved, isTrue);
      await b.zero(right);
      expect(z.partDone(ZeroPart.right), isTrue);
      expect(b.sent('servo.open') + b.sent('relax'), 0);
    });
  });

  group('点开始', () {
    for (final p in ['holding', 'policy', 'sitting', 'homing']) {
      busTest('$p：先卸力，软了再接过来', duck: () => FakeDuck(posture: p), (b) async {
        await b.open();
        expect(b.log, ['relax', 'servo.ports', 'servo.open']);
        expect(b.duck.servos.values.every((s) => s.torque == 0), isTrue);
      });
    }

    busTest('软着：不用再卸力', duck: () => FakeDuck(posture: 'limp'), (b) async {
      await b.open();
      expect(b.log, ['servo.ports', 'servo.open']);
    });

    busTest('标定模式里站着：先卸力；没站着的不用', duck: () => FakeDuck(posture: 'commissioning')..hold = {'stage': 'holding'}, (b) async {
      await b.open();
      expect(b.log, ['relax', 'servo.ports', 'servo.open']);
      await b.wait(b.z.close());
      await b.until(() => b.z.up);
      b.duck.posture = 'commissioning';
      b.studio.sent.clear();
      await b.open();
      expect(b.log, ['servo.ports', 'servo.open']);
    });

    for (final p in ['walking']) {
      busTest('$p：什么都不发，叫人先停下，不说「开始走路」', duck: () => FakeDuck(posture: p), (b) async {
        await b.run(.3);
        expect(await b.wait(b.z.open()), isFalse);
        expect(b.log, isEmpty);
        expect(b.z.note, contains('停下'));
        expect(b.z.note, isNot(contains('开始走路')));
        expect(b.z.mine, isFalse);
      });
    }

    for (final (name, make) in [
      ('主程序没起来', () => FakeDuck(posture: 'absent')),
      ('上次没接上（servo_orphan）', () => FakeDuck(posture: 'absent')..orphan = '小助手正忙'),
      ('主程序还在启动', () => FakeDuck(posture: 'starting')),
    ]) {
      busTest('$name：卸不了力，直接接过来，再把还硬着的松开', duck: () {
        final d = make();
        for (final s in d.servos.values) {
          s.torque = 1;
        }
        return d;
      }, (b) async {
        await b.open();
        expect(b.log, ['servo.ports', 'servo.open', 'servo.op torque on=0 ids=${zeroJoints.keys.toList()}']);
        expect(b.duck.servos.values.every((s) => s.torque == 0), isTrue);
        expect(b.z.phase, DeskPhase.open);
      });
    }

    busTest('上次没接上、可主程序在跑着站着：照样先卸力再接', duck: () => FakeDuck()..orphan = '小助手正忙', (b) async {
      await b.open();
      expect(b.log, ['relax', 'servo.ports', 'servo.open']);
    });

    busTest('断线那会儿它走起来了，一连上就点开始：等新的状态来，不照断线前的卸它的力', (b) async {
      await b.run(.3);
      b.studio.drop();
      b.duck.posture = 'walking';
      b.studio.reach = true;
      expect(await b.wait(b.studio.open().then((_) => b.z.open())), isFalse);
      expect(b.log, isEmpty);
      expect(b.z.note, contains('停下'));
    });

    busTest('电脑上正在交还时点开始：等它退完，不抢着接', duck: () => FakeDuck(posture: 'limp'), (b) async {
      await b.duck.pc(b, 'servo.open');
      unawaited(b.duck.handle('servo.close'));
      await b.until(() => b.z.phase == DeskPhase.closing);
      expect(await b.wait(b.z.open()), isFalse);
      expect(b.z.note, contains('等几秒'));
      expect(b.log, isEmpty);
      await b.until(() => b.z.up);
      await b.open();
      expect((b.z.mine, b.z.phase), (true, DeskPhase.open));
    });

    busTest('没软下来：不接管，叫人扶住', duck: () => FakeDuck()..deaf = true, (b) async {
      final was = Robot.limpWait;
      Robot.limpWait = Duration.zero;
      addTearDown(() => Robot.limpWait = was);
      await b.run(.3);
      expect(await b.wait(b.z.open()), isFalse);
      expect(b.log, ['relax']);
      expect(b.z.note, contains('扶住'));
      expect((b.z.mine, b.z.phase), (false, DeskPhase.closed));
    });

    busTest('电量低：什么都不发', duck: () => FakeDuck()..pct = 12, (b) async {
      await b.run(.3);
      expect(await b.wait(b.z.open()), isFalse);
      expect(b.log, isEmpty);
      expect(b.z.note, contains('电量'));
    });

    busTest('电脑上开过演示、已经退了：把真的口写上再开', duck: () => FakeDuck(posture: 'limp')..sim = true, (b) async {
      await b.open();
      expect(b.log, ['servo.ports', 'servo.open port=\'/dev/ttyS2\'']);
      expect(b.z.phase, DeskPhase.open);
      await b.zero(left);
      expect(b.z.partDone(ZeroPart.left), isTrue);
    });

    busTest('电脑上刚好开成了演示：退出来，不往下走', duck: () => FakeDuck(posture: 'limp'), (b) async {
      await b.run(.3);
      final f = b.z.open();
      await b.run(.1);
      b.duck.sim = true; // 问完串口以后，电脑上点了演示
      expect(await b.wait(f), isFalse);
      expect(b.log, ['servo.ports', 'servo.open', 'servo.close']);
      expect(b.z.note, contains('演示'));
      expect(b.z.mine, isFalse);
      expect(b.sent('servo.op'), 0);
    });

    busTest('电脑上正开着演示：说「接着调」也不往下走', duck: () => FakeDuck(posture: 'limp')..sim = true, (b) async {
      await b.duck.pc(b, 'servo.open');
      await b.run(.3);
      b.z.adopt();
      expect(b.z.note, contains('演示'));
      expect((b.z.mine, b.z.live), (false, false));
      await b.run(.5);
      expect(b.z.note, contains('演示'));
      expect(b.log, isEmpty);
    });

    busTest('电脑上正开着演示时点开始：说清去哪退，不说「没做成，再试一次」', duck: () => FakeDuck(posture: 'limp')..sim = true, (b) async {
      await b.duck.pc(b, 'servo.open');
      await b.run(.3);
      expect(await b.wait(b.z.open()), isFalse);
      expect(b.z.note, contains('演示'));
      expect(b.sent('servo.op') + b.sent('relax'), 0);
      expect(b.z.mine, isFalse);
    });

    busTest('已经开着了又点开始：不再卸力，撑着的不会掉下来', duck: () => FakeDuck(posture: 'limp'), (b) async {
      await b.duck.pc(b, 'servo.open');
      await b.duck.pc(b, 'servo.op', {'op': 'torque', 'on': 1, 'ids': left});
      await b.run(.3);
      expect(await b.wait(b.z.open()), isTrue);
      expect(b.sent('relax'), 0);
      expect(b.duck.latched, isFalse);
      expect(servos(b.duck, left).every((s) => s.torque == 1), isTrue);
      expect((b.z.mine, b.z.phase), (true, DeskPhase.open));
    });

    for (final (why, want) in [
      ('主程序没停（策略在跑、正在回站姿，或者坐姿没放行）', '等几秒'),
      ('小助手正忙（板端脚本在跑，或者另一个总线操作没跑完）', '等'),
      ('串口还被占着', '关机再开'),
    ]) {
      busTest('接不过来（$why）：没接上，说清怎么办', duck: () => FakeDuck(posture: 'limp')..takeFails = why, (b) async {
        await b.run(.3);
        expect(await b.wait(b.z.open()), isFalse);
        expect((b.z.mine, b.z.phase), (false, DeskPhase.closed));
        expect(b.z.note, contains(want));
        expect(b.sent('servo.op'), 0);
      });
    }

    busTest('接到一半断了：不说看插头，连回来它开着就接着调', duck: () => FakeDuck(posture: 'limp'), (b) async {
      await b.run(.3);
      final f = b.z.open();
      await b.run(.3);
      b.studio.drop(reach: true);
      expect(await b.wait(f), isFalse);
      expect(b.z.note, isNot(contains('插头')));
      await b.until(() => b.z.phase == DeskPhase.open);
      expect((b.z.mine, b.z.live), (true, true));
      expect(b.sent('servo.open'), 1);
    });
  });

  group('不能写的时候不写', () {
    busTest('手一直晃：不上力、不写，叫人扶稳', (b) async {
      await b.open();
      b.duck.shake = 40;
      expect(await b.zero(left), isNull);
      expect(b.z.note, contains('扶住别动'));
      expect(b.sent('servo.op'), 0);
      expect(b.z.done, isEmpty);
      b.duck.shake = 2;
      await b.zero(left);
      expect(b.z.partDone(ZeroPart.left), isTrue, reason: '扶稳了再点就行');
    });

    busTest('有一颗一直读不到：不写，说是哪颗，别的不自己松开', (b) async {
      await b.open();
      b.duck.servos[23]!.mute = true;
      await b.run(2);
      expect(b.z.silent, [23]);
      await b.zero(left);
      expect(b.z.note, contains('左膝'));
      expect(b.sent('servo.op calibrate'), 0);
      expect(b.sent('servo.op torque on=0'), 0, reason: '人的手可能已经放了：由人扶住了再点「松开重摆」');
      expect(b.z.done, isEmpty);
    });

    busTest('有一颗时有时无（插头接触不好）：说是哪颗，不说手在晃', (b) async {
      await b.open();
      final s = b.duck.servos[13]!;
      var n = 0;
      final t = Timer.periodic(const Duration(milliseconds: 100), (_) => s.mute = ++n % 10 > 1); // 1 秒里通 0.2 秒
      await b.zero(right);
      t.cancel();
      expect(b.sent('servo.op calibrate'), 0);
      expect(b.z.note, contains('右膝'));
      expect(b.z.note, isNot(contains('晃')));
    });

    busTest('上力没成：不写，说是哪颗，别的不自己松开', (b) async {
      await b.open();
      b.duck.servos[24]!.noTorque = 'P/D/限力写不进去，没开扭矩';
      await b.zero(left);
      expect(b.z.note, contains('左踝'));
      expect(b.sent('servo.op calibrate'), 0);
      expect(b.sent('servo.op torque on=0'), 0);
      expect(b.z.stiff(left), isTrue);
    });

    busTest('点了「摆好了」以后 App 被切走、冻住了一阵：不接着写，叫人再点一次', (b) async {
      await b.open();
      final was = ZeroDesk.patience;
      addTearDown(() => ZeroDesk.patience = was);
      ZeroDesk.patience = const Duration(seconds: 1);
      final f = b.z.zero(left);
      await b.run(.3);
      sleep(const Duration(milliseconds: 1200)); // 真的停住：人早松手了
      await b.wait(f);
      expect(b.sent('servo.op'), 0);
      expect(b.z.note, contains('再点一次'));
      ZeroDesk.patience = was;
      await b.zero(left);
      expect(b.z.partDone(ZeroPart.left), isTrue);
    });

    busTest('有一颗零位写不进去：别的算调好了，这颗松开重来', (b) async {
      await b.open();
      b.duck.servos[22]!.noZero = '0x0B 和写偏移都没让偏移变（还是 12），读数 2100 不是 2048';
      await b.zero(left);
      expect(b.z.left(ZeroPart.left), [22]);
      expect(b.z.note, contains('左髋俯仰'));
      expect(b.sent('servo.op torque on=0'), 0);
      b.duck.servos[22]!.noZero = null;
      await b.wait(b.z.free([22]));
      await b.zero(b.z.left(ZeroPart.left));
      expect(b.z.partDone(ZeroPart.left), isTrue);
      expect(b.sent("servo.op calibrate ids='22'"), 1);
    });

    busTest('一颗都没写就被拒了：不算动过，也不说没保存', (b) async {
      await b.open();
      b.duck.refuseNext['calibrate'] = '还有舵机操作没做完（go_home），等了 10 秒';
      await b.zero(left);
      expect(b.z.note, contains('还没做完'));
      expect((b.z.touched.isEmpty, b.z.unsaved, b.z.canRestore), (true, false, false));
      await b.run(.2);
      expect((await SharedPreferences.getInstance()).getStringList('zero_unsaved') ?? [], isEmpty);
    });
  });

  group('先问一句', () {
    busTest('差太多：先问，不写，自己撑着；说「就这样」才写', (b) async {
      await b.open();
      b.duck.pose([22], 20);
      final ask = await b.zero(left);
      expect(ask, isNotNull);
      expect(ask!.stance, isFalse);
      expect(ask.far.keys, [22]);
      expect(ask.far[22], closeTo(15, 1)); // 原来偏 5 度，这次摆歪 20 度
      expect(b.sent('servo.op calibrate'), 0);
      expect(b.z.done, isEmpty);
      expect((b.z.doing, b.z.note), (null, null));
      expect(left.every((i) => b.z.holds(i) == true), isTrue, reason: '人要松手来点');
      await b.run(5);
      expect(b.sent('servo.op calibrate'), 0);
      expect(await b.wait(b.z.zeroAnyway(left)), isTrue);
      expect(b.sent('servo.op calibrate'), 1);
      expect(b.z.partDone(ZeroPart.left), isTrue);
    });

    for (final (name, ids) in [('左腿', left), ('右腿', right), ('头', head)]) {
      busTest('$name看着像站着的样子：先问；说不对就松开重摆', duck: () => FakeDuck(old: 0), (b) async {
        await b.open();
        for (final MapEntry(key: i, value: v) in stand.entries) {
          b.duck.hand[i] = v;
        }
        final ask = await b.zero(ids);
        expect(ask?.stance, isTrue);
        expect(b.sent('servo.op calibrate'), 0);
        await b.wait(b.z.free(ids));
        b.duck.pose(ids, 0);
        expect(await b.zero(ids), isNull);
        expect(servos(b.duck, ids), everyElement(zeroed));
      });
    }

    for (final (name, move) in [
      ('松开了、手动了', (FakeDuck d) => d.torqueOff(left)),
      ('还撑着，被电脑上转了一下', (FakeDuck d) => d.servos[24]!.phys += 60),
    ]) {
      busTest('问完以后$name：不写，叫人重新摆', (b) async {
        await b.open();
        b.duck.pose([22], 20);
        expect(await b.zero(left), isNotNull);
        move(b.duck);
        b.duck.pose([22], 40);
        await b.run(.5);
        expect(await b.wait(b.z.zeroAnyway(left)), isFalse);
        expect(b.sent('servo.op calibrate'), 0);
        expect(b.z.note, contains('重摆一次'));
        expect(b.sent('servo.op torque on=0'), 0);
      });
    }

    busTest('一问马上就点「就这样」：手上的画面还是上力以前的，等一帧新的再看，不说它动过', (b) async {
      await b.open();
      b.duck.pose([22], 20);
      expect(await b.wait(b.z.zero(left).then((ask) => ask != null ? b.z.zeroAnyway(left) : false)), isTrue, reason: b.z.note);
      expect(b.z.partDone(ZeroPart.left), isTrue);
    });

    busTest('问完以后按了卸力，又说「就这样」：不写', (b) async {
      await b.open();
      b.duck.pose([22], 20);
      expect(await b.zero(left), isNotNull);
      await b.wait(b.r.relax());
      expect(await b.wait(b.z.zeroAnyway(left)), isFalse);
      expect(b.duck.writes, isEmpty);
      expect(b.z.note, contains('卸过力'));
    });

    busTest('从来没调过的：差 20 度也正常，不问；差 40 度要问', duck: () => FakeDuck(centered: false), (b) async {
      await b.open();
      b.duck.servos[21]!.zeroAt(2048 + steps(40));
      expect(await b.zero(right), isNull);
      expect(b.z.partDone(ZeroPart.right), isTrue);
      final ask = await b.zero(left);
      expect(ask?.far.keys, [21]);
    });
  });

  group('校准时别的页面动了它', () {
    busTest('它照样回「都成功」，偏移对不上：这几颗不算调好，说清是哪几颗、松开重来', (b) async {
      await b.open();
      // 写到第三颗时，电脑上点了「站姿」：后面三颗转了 10 度才写
      b.duck.beforeZero[22] = () {
        for (final i in [22, 23, 24]) {
          b.duck.servos[i]!.phys += steps(10);
        }
      };
      await b.zero(left);
      expect(b.z.done, {20, 21});
      expect(b.z.note, allOf(contains('左髋俯仰'), contains('左膝'), contains('左踝')));
      expect(b.sent('servo.op torque on=0'), 0, reason: '不自己松开：人的手可能已经放了');
      expect(b.z.touched, left.toSet(), reason: '歪的零位也写进去了');
      expect(b.z.unsaved, isTrue);
      b.duck.beforeZero.clear();
      await b.wait(b.z.free(b.z.left(ZeroPart.left)));
      await b.zero(b.z.left(ZeroPart.left));
      expect(b.z.partDone(ZeroPart.left), isTrue);
      expect(servos(b.duck, left), everyElement(zeroed));
    });

    busTest('写歪了、还照歪的样子撑着，又点「摆好了」：不把歪的再写一遍，叫人先松开', (b) async {
      await b.open();
      b.duck.beforeZero[22] = () {
        for (final i in [22, 23, 24]) {
          b.duck.servos[i]!.phys += steps(10);
        }
      };
      await b.zero(left);
      b.duck.beforeZero.clear();
      final bad = b.z.left(ZeroPart.left);
      expect(bad, [22, 23, 24]);
      expect(servos(b.duck, bad).every((s) => s.torque == 1), isTrue);
      b.studio.sent.clear();
      await b.zero(bad);
      expect(b.log, isEmpty);
      expect(b.z.note, contains('松开重摆'));
      await b.wait(b.z.free(bad));
      await b.zero(bad);
      expect(b.z.partDone(ZeroPart.left), isTrue, reason: b.z.note);
      expect(servos(b.duck, left), everyElement(zeroed));
    });

    busTest('写完它又被转走：再读一遍发现不在零位，不算调好', (b) async {
      await b.open();
      b.duck.afterZero = () => b.duck.servos[33]!.phys += steps(8);
      await b.zero(head);
      expect(b.z.left(ZeroPart.head), [33]);
      expect(b.z.note, contains(jointName(33)));
    });

    busTest('写完以后画面卡住、看不到新的偏移：先不算调好，等看到了再说', (b) async {
      await b.open();
      b.duck.beforeZero[22] = () {
        b.duck.servos[24]!.phys += steps(10);
        b.duck.quiet = true;
      };
      await b.zero(left);
      expect(b.z.done, isNot(contains(24)));
      expect(b.z.partDone(ZeroPart.left), isFalse);
      b.duck.quiet = false;
      await b.run(3);
      expect(b.z.done, {20, 21, 22, 23});
      expect(b.z.note, contains('左踝'));
      expect(b.z.checking, isFalse);
    });
  });

  group('它自己把方向认反了，写一次歪一次', () {
    busTest('一颗都不算调好，叫人退出再进来，不让人白摆第二遍；重新进来就能调好', (b) async {
      await b.open();
      b.duck.backward = true;
      await b.zero(left);
      expect(servos(b.duck, left).map((s) => s.wrong.round()), everyElement(-10), reason: '本来偏 5 度，补反了成了 10 度');
      expect(b.z.done, isEmpty);
      expect(b.z.note, '左腿没调上。扶住它，退出这一页再进来，重新调');
      expect(b.sent('servo.op torque on=0'), 0, reason: '不自己松开：人的手可能已经放了');
      expect(b.z.touched, left.toSet());
      expect(b.z.unsaved, isTrue);

      b.studio.sent.clear();
      await b.zero(left);
      expect(b.log, isEmpty, reason: '再写一遍只会更歪');
      expect(b.z.note, '这次怎么调都会歪。扶住它，退出这一页再进来，重新调');

      expect(await b.wait(b.z.close()), isTrue);
      await b.until(() => b.z.up);
      await b.open();
      expect(await b.zero(left), isNull, reason: '上次写歪的，离它差 10 度不用问');
      expect(b.z.partDone(ZeroPart.left), isTrue, reason: b.z.note);
      expect(servos(b.duck, left), everyElement(zeroed));
    });

    busTest('写到一半又卸了力，松着的看不出在不在零位：写反的那几颗也不能算调好', (b) async {
      await b.open();
      b.duck
        ..backward = true
        ..beforeZero[23] = () => b.duck.relax();
      await b.zero(left);
      expect([for (final s in servos(b.duck, left)) s.wrong.round()], [-10, -10, -10, -5, -5]);
      expect(b.z.done, isEmpty);
      expect(b.z.touched, {20, 21, 22});
      expect(b.z.note, contains('退出这一页再进来'));
    });

    busTest('写的时候断了：连回来看出写反了，也叫人退出再进来', (b) async {
      await b.open();
      b.duck
        ..backward = true
        ..beforeZero[21] = () => b.studio.drop(reach: true);
      await b.zero(left);
      await b.until(() => b.z.phase == DeskPhase.open && !b.z.checking);
      expect(b.z.done, isEmpty);
      expect(b.z.note, '左腿没调上。扶住它，退出这一页再进来，重新调');
    });

    busTest('电脑上把它转到对面去写、又转走了：偏移看着像反的，其实不是。叫人重新摆，不叫人退出', (b) async {
      await b.open();
      void turn(num deg) {
        for (final s in servos(b.duck, left)) {
          s.phys += steps(deg);
        }
      }

      b.duck
        ..beforeZero[20] = (() => turn(10)) // 从 −5 度转到 +5 度
        ..afterZero = () => turn(8);
      await b.zero(left);
      expect(b.z.done, isEmpty);
      expect(b.z.note, '左腿没调上。扶住它，重摆一次');
      b.duck
        ..beforeZero.clear()
        ..afterZero = null;
      await b.wait(b.z.free(left)); // 它还撑着：由人扶住了松开
      await b.zero(left);
      expect(b.z.partDone(ZeroPart.left), isTrue, reason: b.z.note);
      expect(servos(b.duck, left), everyElement(zeroed));
    });

    busTest('电脑上点了站姿，有一颗刚好转到对面、停的地方也像歪了一倍：别的几颗对不上，就不是认反', (b) async {
      await b.open();
      b.duck
        ..beforeZero[20] = () {
          // 站着时的样子，左髋横滚正好也是 5 度
          for (final s in servos(b.duck, left)) {
            s.phys += steps(5) + (stand[s.id] ?? 0);
          }
        }
        ..afterZero = () {
          for (final s in servos(b.duck, left)) {
            s.phys -= steps(5) + (stand[s.id] ?? 0);
          }
        };
      await b.zero(left);
      expect(b.z.done, isEmpty);
      expect(b.z.note, '左腿没调上。扶住它，重摆一次');
    });

    busTest('写反了也能恢复：退回原来的零位', (b) async {
      await b.open();
      b.duck.backward = true;
      await b.zero(left);
      expect(await b.wait(b.z.restore()), isTrue, reason: b.z.note);
      expect(servos(b.duck, left).map((s) => s.wrong.round()), everyElement(-5));
      await b.run(1.5);
      expect((b.z.unsaved, b.z.canRestore), (false, false));
    });
  });

  group('调好以后电脑上又动了它', () {
    for (final (name, args) in [
      ('撤掉了', {'op': 'undo'}),
      ('歪着又校了一遍', {'op': 'calibrate', 'ids': '20-24'}),
    ]) {
      busTest('$name：不再算调好，说清是哪一处', (b) async {
        await b.open();
        await b.zero(right);
        await b.zero(left);
        for (final s in servos(b.duck, left)) {
          s.phys += steps(9);
        }
        await b.duck.pc(b, 'servo.op', args);
        await b.run(.3);
        expect(b.z.partDone(ZeroPart.left), isFalse);
        expect(b.z.partDone(ZeroPart.right), isTrue);
        expect(b.z.note, allOf(contains('左腿'), isNot(contains('右腿'))));
      });
    }

    busTest('只是转了转、松开了，没碰零位：还算调好', (b) async {
      await b.open();
      await b.zero(left);
      await b.duck.pc(b, 'servo.op', {'op': 'torque', 'on': 0, 'ids': left});
      b.duck.pose(left, 30);
      await b.run(1);
      expect(b.z.partDone(ZeroPart.left), isTrue);
      expect(b.z.note, isNull);
    });
  });

  group('发出去以后断了', () {
    /// 开始调 [ids]，校准一发出去就断。[lost]：命令在路上丢了；[after]：发出去几秒才断
    Future<void> cutWhile(Bench b, List<int> ids, {bool lost = false, double after = .1, bool reach = false}) async {
      if (lost) b.studio.lose = 'calibrate';
      final f = b.z.zero(ids);
      await b.until(() => b.sent('servo.op calibrate') > 0, what: '校准发出去');
      await b.run(after);
      b.studio.drop(reach: reach);
      await b.wait(f);
    }

    busTest('断着的时候写成了：不重发，连回来看读数算调好', (b) async {
      await b.open();
      await cutWhile(b, left);
      expect(b.z.checking, isTrue);
      expect(b.z.done, isEmpty);
      expect((b.z.phase, b.z.mine), (DeskPhase.unknown, true));
      expect(b.z.unsaved, isTrue, reason: '写没写上还不知道，先当写了');
      await b.run(5);
      b.studio.reach = true;
      await b.until(() => !b.z.checking, what: '看出写没写上');
      expect(b.z.done, left.toSet());
      expect(b.z.touched, left.toSet());
      expect((b.z.unsaved, b.z.canRestore, b.z.note), (true, true, null));
      expect(b.sent('servo.op calibrate'), 1);
      expect(b.duck.writes.values, everyElement(1));
      expect(b.notes, isEmpty);
    });

    busTest('命令没送到、没写成：不重发，叫人再点一次；再点就能调好', (b) async {
      await b.open();
      await cutWhile(b, left, lost: true);
      b.studio.reach = true;
      await b.until(() => !b.z.checking, what: '看出写没写上');
      expect(b.sent('servo.op calibrate'), 1);
      expect(b.duck.writes, isEmpty);
      expect(b.z.done, isEmpty);
      expect(b.z.note, contains('左腿没调上'));
      expect(b.z.canRestore, isFalse, reason: '没写成就没有备份可撤');
      await b.zero(left);
      expect(b.z.partDone(ZeroPart.left), isTrue);
    });

    busTest('刚发出去就断、马上又连上，它还在写：等它写完再看，不说没调上', (b) async {
      await b.open();
      await cutWhile(b, left, reach: true);
      await b.until(() => !b.z.checking, what: '看出写没写上');
      expect(b.z.done, left.toSet());
      expect(b.z.touched, left.toSet());
      expect((b.z.unsaved, b.z.canRestore), (true, true));
      expect(b.notes, isEmpty);
      expect(b.sent('servo.op calibrate'), 1);
    });

    busTest('断线那会儿只写成几颗：写成的算数，没写成的说清楚', (b) async {
      await b.open();
      b.duck.beforeZero[23] = () => b.duck.relax(); // 电脑上按了卸力
      await cutWhile(b, left);
      b.studio.reach = true;
      await b.until(() => !b.z.checking, what: '看出写没写上');
      expect(b.z.done, {20, 21, 22});
      expect(b.z.note, allOf(contains('左膝'), contains('左踝'), isNot(contains('左髋'))));
      expect(b.z.unsaved, isTrue);
      expect(b.duck.wrongs, isEmpty);
    });

    busTest('断线那会儿写的时候被动过：偏移对不上，不算调好，还是算动过', (b) async {
      await b.open();
      b.duck.beforeZero[24] = () => b.duck.servos[24]!.phys += steps(12);
      await cutWhile(b, left);
      b.studio.reach = true;
      await b.until(() => !b.z.checking, what: '看出写没写上');
      expect(b.z.done, {20, 21, 22, 23});
      expect(b.z.note, contains('左踝'));
      expect(b.z.touched, left.toSet());
      // 它还照歪的样子撑着：松开重新摆了再写
      b.duck.beforeZero.clear();
      await b.zero([24]);
      expect(b.sent('servo.op calibrate'), 1);
      expect(b.z.note, contains('松开重摆'));
      await b.wait(b.z.free([24]));
      await b.zero([24]);
      expect(b.z.partDone(ZeroPart.left), isTrue);
      expect(servos(b.duck, left), everyElement(zeroed));
    });

    busTest('刚连回来、它还在写的时候：不说 15 颗都没反应，也不许松开', (b) async {
      await b.open();
      b.duck.each = const Duration(milliseconds: 600);
      await cutWhile(b, left, reach: true);
      final said = <int>{};
      b.z.addListener(() => said.addAll(b.z.silent));
      await b.run(1);
      expect(b.z.checking, isTrue);
      b.studio.sent.clear();
      expect(await b.wait(b.z.free(left)), isFalse, reason: '写到一半松开，后面几颗就写歪了');
      expect(b.log, isEmpty);
      expect(b.z.note, contains('等'));
      await b.until(() => !b.z.checking, what: '看出写没写上');
      expect(said, isEmpty);
      expect(b.z.done, left.toSet());
    });

    busTest('60 秒没回话：不重发，看读数算调好', (b) async {
      await b.open();
      b.studio.muteReply = 'calibrate';
      await b.zero(left);
      expect(b.studio.sent.last.limit, const Duration(seconds: 60));
      await b.until(() => !b.z.checking, what: '看出写没写上');
      expect(b.z.done, left.toSet());
      expect(b.sent('servo.op calibrate'), 1);
    });

    busTest('连回来以后有一颗读不到了：不一直等，说是哪颗', (b) async {
      await b.open();
      await cutWhile(b, left);
      b.duck.servos[21]!.mute = true;
      await b.run(2);
      b.studio.reach = true;
      await b.until(() => !b.z.checking, max: 8, what: '看出写没写上');
      expect(b.z.done, {20, 22, 23, 24});
      expect(b.z.note, contains('左髋横滚'));
    });

    busTest('写完了、正在再读一遍时断了：连回来接着看，写好的还算数', (b) async {
      await b.open();
      b.duck.afterZero = () => Timer(const Duration(milliseconds: 10), () => b.studio.drop());
      await b.zero(left);
      expect(b.sent('servo.op calibrate'), 1);
      await b.run(3);
      b.studio.reach = true;
      await b.until(() => b.z.phase == DeskPhase.open);
      await b.run(3);
      expect(b.z.done, left.toSet());
      expect((b.z.checking, b.z.canRestore, b.z.unsaved), (false, true, true));
    });

    busTest('断了每 2 秒连一次，连上就停；不占着的时候不管', (b) async {
      await b.open();
      b.studio.drop();
      final t0 = b.duck.now;
      await b.run(9);
      final at = [for (final x in b.studio.dials) x - t0];
      expect(at.length, inInclusiveRange(4, 5));
      expect(at.first, lessThan(.2), reason: '马上先连一次');
      for (var i = 1; i < at.length; i++) {
        expect(at[i] - at[i - 1], closeTo(2, .3));
      }
      b.studio.reach = true;
      await b.until(() => b.z.phase == DeskPhase.open);
      final n = b.studio.dials.length;
      await b.run(6);
      expect(b.studio.dials.length, n);
      await b.wait(b.z.close());
      await b.until(() => b.z.up);
      b.studio.drop();
      await b.run(6);
      expect(b.studio.dials.length, n, reason: '交还以后断了，等平时的重连');
    });

    busTest('断着的时候会话没了（没人看，它自己交还）：不一直「正在看」，先当动过', (b) async {
      await b.open();
      await cutWhile(b, left);
      await b.run(1);
      unawaited(b.duck.handle('servo.close'));
      await b.run(8);
      b.studio.reach = true;
      await b.until(() => b.z.up);
      expect((b.z.checking, b.z.mine), (false, false));
      expect(b.z.touched, left.toSet());
      expect(b.z.unsaved, isTrue);
      expect(b.z.note, contains('扶住'));
      // 再开一次，不能拿上次的事乱说
      b.studio.sent.clear();
      await b.open();
      await b.run(3);
      expect((b.z.checking, b.z.note), (false, null));
    });

    busTest('正在看写没写上时又点「摆好了」「恢复」：先等看清楚', (b) async {
      await b.open();
      await cutWhile(b, left, lost: true, reach: true);
      await b.until(() => b.z.phase == DeskPhase.open);
      expect(b.z.checking, isTrue);
      await b.zero(right);
      expect(b.sent('servo.op calibrate'), 1);
      expect(b.z.note, contains('等'));
      expect(await b.wait(b.z.restore()), isFalse);
      expect(b.sent('servo.op undo'), 0);
      await b.until(() => !b.z.checking);
      await b.zero(right);
      expect(b.z.partDone(ZeroPart.right), isTrue);
    });
  });

  group('按了卸力', () {
    /// 卸了力以后，解开锁，剩下的接着调完
    Future<void> goOn(Bench b, ZeroPart p) async {
      expect(b.z.latched, isTrue);
      expect(await b.wait(b.z.unlatch()), isTrue);
      await b.run(.2);
      expect(b.z.latched, isFalse);
      expect(b.z.stiff(all15), isFalse, reason: '只解锁，不会变硬');
      b.duck.pose(all15, 0);
      await b.zero(b.z.left(p));
      expect(b.z.partDone(p), isTrue, reason: b.z.note);
      expect(servos(b.duck, p.ids), everyElement(zeroed));
    }

    for (final (name, at) in [('刚点下', .1), ('等它停稳时', .6)]) {
      busTest('$name断了一下马上又连上：什么都没写，要说没记上（数字悄悄没了，像是记好了）', (b) async {
        await b.open();
        b.duck.shake = 40;
        final f = b.z.zero(left);
        await b.run(at);
        expect(b.z.doing, 'zero');
        b.studio.drop(reach: true);
        b.duck.shake = 2;
        await b.wait(f);
        await b.run(3);
        expect(b.sent('servo.op torque on=1'), 0);
        expect(b.sent('servo.op calibrate'), 0);
        expect(b.z.phase, DeskPhase.open);
        expect(b.z.note, contains('没记上'));
        await b.zero(left);
        expect(b.z.partDone(ZeroPart.left), isTrue, reason: b.z.note);
      });
    }

    busTest('刚叫它撑住就断了一下：也要说没记上', (b) async {
      await b.open();
      b.duck.beforeTorque = () => b.duck.quiet = true;
      final f = b.z.zero(left);
      await b.until(() => b.duck.servos[20]!.torque == 1);
      await b.run(.3);
      b.studio.drop();
      b.duck
        ..beforeTorque = null
        ..quiet = false;
      await b.wait(f);
      b.studio.reach = true;
      await b.run(5);
      expect(b.sent('servo.op calibrate'), 0);
      expect(b.z.phase, DeskPhase.open);
      expect(b.z.note, contains('没记上'));
      await b.wait(b.z.free(left));
      await b.zero(left);
      expect(b.z.partDone(ZeroPart.left), isTrue, reason: b.z.note);
    });

    for (final (name, at) in [('刚点下', .1), ('等它停稳时', .6)]) {
      busTest('$name按：不再上力、不再写，解开以后能接着调', (b) async {
        await b.open();
        b.duck.shake = 40;
        final f = b.z.zero(left);
        await b.run(at);
        expect(b.z.doing, 'zero');
        final r = b.r.relax();
        await b.run(.1);
        b.duck.shake = 2; // 软下来放在桌上，反而停稳了
        await b.wait(f);
        await b.wait(r);
        await b.run(3);
        expect(b.sent('servo.op'), 0);
        expect(b.duck.servos.values.every((s) => s.torque == 0), isTrue);
        await goOn(b, ZeroPart.left);
      });
    }

    for (final (name, press) in [
      ('手机上', (Bench b) => b.r.relax()),
      ('电脑上', (Bench b) => b.duck.relax()),
    ]) {
      busTest('写到一半$name按：后面几颗不写了，不再上力；写成的算数，剩下的接着调', (b) async {
        await b.open();
        b.duck.slump = steps(16); // 一软就垂下去
        b.duck.beforeZero[22] = () => unawaited(press(b));
        await b.zero(left);
        await b.run(1);
        expect(b.duck.writes.keys, [20, 21]);
        expect(b.z.done, {20, 21});
        expect(b.z.note, isNot(contains('左髋横滚')));
        expect(b.z.unsaved, isTrue);
        expect(b.z.canRestore, isTrue);
        expect(b.duck.servos.values.every((s) => s.torque == 0), isTrue);
        b.duck
          ..slump = 0
          ..beforeZero.clear();
        await goOn(b, ZeroPart.left);
      });
    }

    busTest('全写完、正要重新上力的那一下按：它回「没做」，其实写进去了，要算动过', (b) async {
      await b.open();
      b.duck.beforeHold = () => b.duck.relax();
      await b.zero(left);
      await b.run(1.5);
      expect(b.duck.writes.length, 5);
      expect(b.duck.servos.values.every((s) => s.torque == 0), isTrue);
      expect(b.z.touched, left.toSet());
      expect(b.z.unsaved, isTrue);
      b.duck.beforeHold = null;
      await goOn(b, ZeroPart.left);
    });

    busTest('写到一半卸了力，有一颗又自己硬了（它先看锁没锁、再上力，卸力正好落在中间）：替人再卸一次，软了就不再发', (b) async {
      await b.open();
      b.studio.sent.clear(); // 开始时也卸过一次
      b.duck.beforeZero[22] = () async {
        await b.duck.relax();
        b.duck.servos[21]!.torque = 1;
      };
      await b.zero(left);
      await b.run(4);
      expect(b.duck.servos.values.every((s) => s.torque == 0), isTrue);
      expect(b.sent('relax'), 1);
      expect(b.z.done, {20, 21});
      b.duck.beforeZero.clear();
      await goOn(b, ZeroPart.left);
    });

    busTest('电脑上开的、手机只是看着：它卸了力又硬了也不管，不是这边的事', duck: () => FakeDuck(posture: 'limp'), (b) async {
      await b.duck.pc(b, 'servo.open');
      await b.duck.pc(b, 'relax');
      b.duck.servos[21]!.torque = 1;
      await b.run(4);
      expect((b.z.latched, b.z.holding), (true, 1));
      expect(b.log, isEmpty);
    });

    busTest('电脑上按卸力正好赶在上力前面一点点，它当成人自己解了锁：看出来就再卸一次，不往下写', (b) async {
      await b.open();
      b.studio.sent.clear();
      b.duck.beforeTorque = () => b.duck.relax();
      await b.zero(left);
      b.duck.beforeTorque = null;
      await b.run(1);
      expect(b.duck.servos.values.every((s) => s.torque == 0), isTrue);
      expect((b.sent('servo.op calibrate'), b.sent('relax')), (0, 1));
      expect(b.z.note, isNull);
      await goOn(b, ZeroPart.left);
    });

    busTest('没在做什么时按：调好的还算数，解开接着调', (b) async {
      await b.open();
      await b.zero(right);
      await b.wait(b.r.relax());
      await b.run(.3);
      expect(b.z.latched, isTrue);
      expect(b.z.partDone(ZeroPart.right), isTrue);
      await goOn(b, ZeroPart.left);
      expect(b.z.partDone(ZeroPart.right), isTrue);
    });
  });

  group('会话没了', () {
    for (final (name, stop) in [
      ('电脑上点了交还 / 没人看自动交还', (Bench b) => unawaited(b.duck.handle('servo.close'))),
      ('主程序被人起来了', (Bench b) => b.duck.conflict()),
    ]) {
      busTest('$name：说它软了、先扶住，调过的还记着，主程序起来就能保存', (b) async {
        await b.open();
        await b.zero(left);
        stop(b);
        await b.until(() => !b.z.mine);
        expect(b.z.note, contains('扶住'));
        expect((b.z.live, b.z.canRestore, b.z.latched), (false, false, false));
        expect(b.z.partDone(ZeroPart.left), isTrue);
        expect(b.z.unsaved, isTrue);
        await b.until(() => b.z.up);
        expect(b.z.note, contains('扶住'));
        await b.open(); // 能再开始
        expect(b.z.note, isNull);
      });

      for (final (moment, at) in [('刚点下', .1), ('等它停稳时', .6)]) {
        busTest('$moment$name：不写，也说它软了', (b) async {
          await b.open();
          b.duck.shake = 40;
          final f = b.z.zero(left);
          await b.run(at);
          stop(b);
          await b.wait(f);
          await b.until(() => !b.z.mine);
          expect(b.z.note, contains('扶住'));
          expect(b.sent('servo.op'), 0);
        });
      }
    }

    busTest('写到一半电脑上点了交还：写成的几颗算动过，说它软了', (b) async {
      await b.open();
      b.duck.beforeZero[22] = () => unawaited(b.duck.handle('servo.close'));
      await b.zero(left);
      await b.until(() => !b.z.mine);
      expect(b.duck.writes.keys, [20, 21]);
      expect(b.z.touched, containsAll([20, 21]));
      expect(b.z.unsaved, isTrue);
      expect(b.z.partDone(ZeroPart.left), isFalse);
      expect(b.z.note, contains('扶住'));
      expect(b.z.checking, isFalse);
    });

    busTest('它的 Studio 重开了，过几秒自己接了回来：不说它软了，撑着的还撑着，接着调', (b) async {
      await b.open();
      await b.zero(left);
      unawaited(b.duck.restart());
      b.studio.drop(reach: true);
      await b.until(() => b.studio.ready);
      await b.run(1);
      expect(b.z.phase, isNot(DeskPhase.open));
      expect(b.z.mine, isTrue);
      await b.until(() => b.z.phase == DeskPhase.open);
      expect(b.notes, isEmpty);
      expect((b.z.mine, b.z.live, b.z.partDone(ZeroPart.left)), (true, true, true));
      expect(servos(b.duck, left).every((s) => s.torque == 1), isTrue);
      await b.zero(right);
      expect(b.z.partDone(ZeroPart.right), isTrue);
    });

    busTest('它的 Studio 重开了、没接回来：说可能还硬着，不说软了', (b) async {
      await b.open();
      await b.zero(left);
      unawaited(b.duck.restart(why: '小助手正忙'));
      b.studio.drop(reach: true);
      await b.until(() => b.z.phase == DeskPhase.stuck);
      expect(b.z.mine, isFalse);
      expect(b.notes.join(), isNot(contains('软下来')));
      expect(b.z.note, contains('硬'));
      b.studio.sent.clear();
      await b.open();
      expect(b.log, ['servo.ports', 'servo.open', 'servo.op torque on=0 ids=${zeroJoints.keys.toList()}']);
    });
  });

  group('恢复', () {
    /// 现在的偏移
    Map<int, int> offs(Bench b) => {for (final s in b.duck.servos.values) s.id: s.off};

    busTest('调了三次（有一处调了两遍）：倒着一份一份撤，回到原样，不再说没保存', (b) async {
      await b.open();
      final was = offs(b);
      await b.zero(left);
      await b.wait(b.z.free(left));
      b.duck.pose(left, 2);
      await b.zero(left);
      await b.zero(head);
      expect(b.duck.backups.length, 3);
      b.studio.sent.clear();
      expect(await b.wait(b.z.restore()), isTrue);
      expect(b.log, List.filled(3, 'servo.op undo'));
      expect(offs(b), was);
      expect((b.z.done.isEmpty, b.z.touched.isEmpty, b.z.canRestore, b.z.note), (true, true, false, null));
      await b.run(1.5);
      expect(b.z.unsaved, isFalse);
      expect((await SharedPreferences.getInstance()).getStringList('zero_unsaved') ?? [], isEmpty);
    });

    busTest('锁着的时候：先解开再撤，撤完不会变硬', (b) async {
      await b.open();
      final was = offs(b);
      await b.zero(left);
      await b.wait(b.r.relax());
      await b.run(.3);
      b.studio.sent.clear();
      expect(await b.wait(b.z.restore()), isTrue);
      expect(b.log, ['servo.op unlatch', 'servo.op undo']);
      expect(offs(b), was);
      expect(b.z.stiff(all15), isFalse);
    });

    busTest('后来电脑上又校过别的：最近那份不是自己的了，不撤，说清', (b) async {
      await b.open();
      await b.zero(left);
      await b.zero(right);
      await b.duck.pc(b, 'servo.op', {'op': 'calibrate', 'ids': '30'});
      final now = offs(b);
      b.studio.sent.clear();
      expect(await b.wait(b.z.restore()), isFalse);
      expect(b.log, isEmpty, reason: '它只撤最近的一份，一撤就是电脑上刚校的');
      expect(offs(b), now);
      expect(b.z.note, contains('电脑上也调过'));
      expect(b.z.canRestore, isFalse);
      expect(b.z.done, {...left, ...right}, reason: '手机上调的两处没动');
      expect(b.z.touched, {...left, ...right});
      expect(b.z.unsaved, isTrue);
    });

    busTest('电脑上已经把刚调的撤了：不再往下撤，更早调好的留着', (b) async {
      await b.duck.pc(b, 'servo.open');
      await b.duck.pc(b, 'servo.op', {'op': 'torque', 'on': 1, 'ids': right});
      await b.duck.pc(b, 'servo.op', {'op': 'calibrate', 'ids': '10-14'}); // 电脑上昨天调的
      await b.duck.pc(b, 'servo.close');
      await b.until(() => b.z.up);
      await b.open();
      await b.zero(left);
      await b.duck.pc(b, 'servo.op', {'op': 'undo'});
      await b.run(.3);
      expect(await b.wait(b.z.restore()), isFalse);
      expect(b.sent('servo.op undo'), 0);
      expect(servos(b.duck, right), everyElement(zeroed));
      expect(b.z.done, isEmpty);
      expect(b.z.canRestore, isFalse);
    });

    busTest('撤到的不是自己那份（电脑上原样又校了一遍，看不出来）：停下，说清', (b) async {
      await b.open();
      b.duck.shake = 0;
      await b.zero(left);
      await b.zero(right);
      final was = offs(b);
      await b.duck.pc(b, 'servo.op', {'op': 'calibrate', 'ids': '10-14'});
      expect(offs(b), was);
      b.studio.sent.clear();
      expect(await b.wait(b.z.restore()), isFalse);
      expect(b.log, ['servo.op undo'], reason: '再撤下去，撤的就更不是要撤的了');
      expect(b.z.note, contains('没全恢复'));
      expect(b.z.canRestore, isFalse);
      expect(b.z.done, isEmpty);
      expect(b.z.touched, {...left, ...right});
      expect(b.z.unsaved, isTrue);
    });

    busTest('撤到一半断线：不重发，不再当调好了，叫人重新调', (b) async {
      await b.open();
      await b.zero(left);
      await b.zero(right);
      final f = b.z.restore();
      await b.until(() => b.sent('servo.op undo') == 2);
      await b.run(.1);
      b.studio.drop(reach: true);
      expect(await b.wait(f), isFalse);
      expect(b.z.note, allOf(contains('断'), contains('重新调')));
      await b.run(3);
      expect(b.sent('servo.op undo'), 2);
      expect(b.z.canRestore, isFalse);
      expect(b.z.done, isEmpty, reason: '左腿那份撤没撤成不知道');
      expect(b.z.touched, containsAll(left));
      expect(b.z.unsaved, isFalse, reason: '它后来撤完了，自己也说没有要保存的');
    });

    busTest('撤的时候刚好卸了力，它没撤：备份还在，解开能再撤', (b) async {
      await b.open();
      final was = offs(b);
      await b.zero(left);
      b.duck.refuseNext['undo'] = '刚才全部卸了力：先点「全部扭矩开」或某颗的「保持」，再让它动';
      expect(await b.wait(b.z.restore()), isFalse);
      expect(b.z.note, contains('卸过力'));
      expect(b.z.canRestore, isTrue);
      expect(await b.wait(b.z.restore()), isTrue);
      expect(offs(b), was);
    });

    busTest('有一颗撤不回去：说没全恢复', (b) async {
      await b.open();
      await b.zero(left);
      b.duck.servos[20]!.mute = true;
      expect(await b.wait(b.z.restore()), isFalse);
      expect(b.z.note, contains('没全恢复'));
      expect(b.z.canRestore, isFalse);
      expect(b.z.touched, contains(20));
      expect(b.z.unsaved, isTrue);
    });

    busTest('一颗都没写成的那次不留备份：恢复时不会把更早的那次撤掉', (b) async {
      // 右腿本来就正，命令又没送到：读数在零位，看着像写成了
      for (final i in right) {
        b.duck.servos[i]!.zeroAt();
      }
      await b.duck.pc(b, 'servo.open');
      await b.duck.pc(b, 'servo.op', {'op': 'torque', 'on': 1, 'ids': left});
      await b.duck.pc(b, 'servo.op', {'op': 'calibrate', 'ids': '20-24'}); // 电脑上昨天调的
      await b.duck.pc(b, 'servo.close');
      await b.until(() => b.z.up);
      await b.open();
      b.studio.lose = 'calibrate';
      final f = b.z.zero(right);
      await b.until(() => b.sent('servo.op calibrate') > 0);
      b.studio.drop(reach: true);
      await b.wait(f);
      await b.until(() => !b.z.checking);
      expect(b.z.partDone(ZeroPart.right), isTrue);
      if (b.z.canRestore) await b.wait(b.z.restore());
      expect(servos(b.duck, left), everyElement(zeroed), reason: '电脑上调好的不能被撤掉');
    });

    busTest('上一回调的还没保存，这一回又调又恢复：还是说没保存', duck: () => FakeDuck()..hasCommit = false, prefs: {
      'zero_unsaved': ['A8:42:E3:4D:3F:2A'],
    }, (b) async {
      expect(b.z.unsaved, isTrue);
      await b.open();
      await b.zero(left);
      expect(await b.wait(b.z.restore()), isTrue);
      expect(b.z.unsaved, isTrue);
    });
  });

  group('交还', () {
    busTest('它说还没做完：没交还，叫人等几秒再点，再点就行', (b) async {
      await b.open();
      b.duck.refuseNext['close'] = '还有舵机操作没做完（calibrate），等了 10 秒：没交还。等它做完再点「交还主程序」';
      expect(await b.wait(b.z.close()), isFalse);
      expect(b.z.note, contains('等几秒再点'));
      expect((b.z.phase, b.z.mine), (DeskPhase.open, true));
      expect(await b.wait(b.z.close()), isTrue);
      await b.until(() => b.z.up);
    });

    busTest('速度没写回：说已经软了，再点一次', (b) async {
      await b.open();
      await b.zero(left);
      b.duck.refuseNext['close'] = '1 颗加速度/速度没写回（#20）：没交还。舵机已经松了；再点一次「交还主程序」重试';
      expect(await b.wait(b.z.close()), isFalse);
      expect(b.z.note, allOf(contains('软了'), contains('再点一次')));
      await b.run(.2);
      expect((b.z.phase, b.z.mine, b.z.latched), (DeskPhase.open, true, true));
      expect(await b.wait(b.z.close()), isTrue);
      await b.until(() => b.z.up);
      expect(b.z.partDone(ZeroPart.left), isTrue);
    });

    busTest('回 ok 但主程序没起来：算没交还好，不说能遥控；再开始、再交还就好', (b) async {
      await b.open();
      b.duck.wontStart = '主程序 45 秒没走完启动';
      expect(await b.wait(b.z.close()), isTrue);
      await b.run(1);
      expect((b.z.phase, b.z.up, b.z.mine), (DeskPhase.stuck, false, false));
      b.duck.wontStart = null;
      b.studio.sent.clear();
      await b.open();
      expect(b.log, ['servo.ports', 'servo.open'], reason: '主程序不在，卸不了力');
      expect(await b.wait(b.z.close()), isTrue);
      await b.until(() => b.z.up);
      expect(b.z.phase, DeskPhase.closed);
    });

    busTest('主程序起得慢，它那句「没起来」一直留着：人已经起来了就不算', (b) async {
      await b.open();
      b.duck.wontStart = '主程序一直报启动阶段';
      await b.wait(b.z.close());
      await b.run(1);
      expect(b.z.phase, DeskPhase.stuck);
      b.duck.posture = 'starting';
      await b.run(.3);
      expect((b.z.phase, b.z.up), (DeskPhase.stuck, false));
      b.duck
        ..posture = 'limp'
        ..lateUp();
      await b.run(.3);
      expect((b.z.phase, b.z.up), (DeskPhase.closed, true));
    });

    busTest('交还到一半断了：连回来看它交还没有，不留「再试一次」', (b) async {
      await b.open();
      await b.zero(left);
      final f = b.z.close();
      await b.run(.5);
      b.studio.drop(reach: true);
      expect(await b.wait(f), isFalse);
      await b.until(() => b.z.up);
      expect((b.z.mine, b.z.live), (false, false));
      expect(b.z.note, isNot(contains('再试一次')));
      expect(b.sent('servo.close'), 1);
    });

    for (final (name, stiff) in [('松着', false), ('撑着', true)]) {
      busTest('没调就走开（$name）：只说一次「闲着就交还」，${stiff ? '撑着的不动' : '它自己起来'}', (b) async {
        await b.open();
        if (stiff) await b.zero(left);
        b.studio.sent.clear();
        b.z.leaveIdle();
        b.z.leaveIdle();
        await b.run(6);
        b.z.leaveIdle();
        expect(b.log, ['servo.close if_idle=true']);
        expect(b.z.mine, isFalse);
        expect(b.z.note, isNull, reason: '自己走的，不用说它停了');
        if (stiff) {
          expect(b.duck.kept, contains('保持着'));
          expect(b.z.phase, DeskPhase.open);
          expect(servos(b.duck, left).every((s) => s.torque == 1), isTrue);
        } else {
          expect(b.z.up, isTrue);
        }
      });
    }

    busTest('没接管、正在做、断着的时候走开：什么都不发', (b) async {
      await b.run(.3);
      b.z.leaveIdle();
      expect(b.log, isEmpty);
      await b.open();
      final f = b.z.zero(left);
      await b.run(1);
      b.z.leaveIdle();
      await b.wait(f);
      expect(b.sent('servo.close'), 0);
      b.studio.drop();
      b.z.leaveIdle();
      expect(b.sent('servo.close'), 0);
    });
  });

  group('换鸭子', () {
    /// 另一只，电脑上正开着它的舵机页
    Future<FakeDuck> other(Bench b) async {
      final d = FakeDuck(posture: 'limp')..start();
      await b.wait(d.handle('servo.open'));
      await b.wait(d.handle('servo.op', {'op': 'torque', 'on': 1, 'ids': right}));
      return d;
    }

    for (final (name, at) in [('刚点下', .1), ('等它停稳时', .4)]) {
      busTest('$name换了：一条都不发给新的那只，状态清干净', (b) async {
        await b.open();
        final a = b.duck, d = await other(b);
        final f = b.z.zero(left);
        await b.run(at);
        await b.swap(d);
        expect(b.z.phase, DeskPhase.open);
        expect(await b.wait(f), isNull);
        await b.run(6);
        expect(b.to(d), isEmpty);
        expect(d.writes, isEmpty);
        expect(a.writes, isEmpty);
        final z = b.z;
        expect((z.mine, z.doing, z.note, z.live, z.canRestore, z.checking), (false, null, null, false, false, false));
        expect((z.done.isEmpty, z.touched.isEmpty), (true, true));
      });
    }

    busTest('写的时候换了：原来那只记着没保存，新的这只干干净净', (b) async {
      await b.open();
      await b.zero(head);
      final a = b.duck, d = await other(b);
      final f = b.z.zero(left);
      await b.until(() => b.sent('servo.op calibrate') == 2);
      await b.run(.2);
      await b.swap(d);
      await b.wait(f);
      await b.run(4);
      expect(a.writes.length, 10);
      expect(b.to(d), isEmpty);
      expect((b.z.mine, b.z.checking, b.z.canRestore, b.z.unsaved, b.z.note), (false, false, false, false, null));
      expect((b.z.done.isEmpty, b.z.touched.isEmpty), (true, true));
      await b.swap(a, 0);
      a.hasCommit = false;
      await b.run(.3);
      expect(b.z.unsaved, isTrue);
      expect(b.z.mine, isFalse, reason: '换回来要人说一声「接着调」');
    });

    busTest('头一回写就换了：没等到回话，原来那只也记着没保存', duck: () => FakeDuck()..hasCommit = false, (b) async {
      await b.open();
      final a = b.duck, id = b.r.current!.id;
      final f = b.z.zero(left);
      await b.until(() => b.sent('servo.op calibrate') == 1);
      await b.swap(FakeDuck(posture: 'limp')..hasCommit = false);
      await b.wait(f);
      await b.run(2);
      expect(a.writes.length, 5);
      expect(b.z.unsaved, isFalse);
      expect((await SharedPreferences.getInstance()).getStringList('zero_unsaved'), [id]);
    });

    busTest('先问一句的时候换了：再说「就这样」，新的那只不动', (b) async {
      await b.open();
      b.duck.pose([22], 20);
      expect(await b.zero(left), isNotNull);
      final d = await other(b);
      await b.wait(d.handle('servo.op', {'op': 'torque', 'on': 1, 'ids': left}));
      await b.swap(d);
      expect(await b.wait(b.z.zeroAnyway(left)), isFalse);
      expect(d.writes, isEmpty);
      expect(servos(d, left).every((s) => s.torque == 1), isTrue, reason: '人家撑着的也不能给松了');
    });

    busTest('断着的时候换了：不再去连原来那只', (b) async {
      await b.open();
      b.studio.drop();
      await b.run(3);
      final d = FakeDuck(posture: 'limp');
      await b.swap(d);
      final n = b.studio.dials.length;
      b.studio.drop();
      await b.run(6);
      expect(b.studio.dials.length, n);
      expect(b.z.mine, isFalse);
    });
  });

  group('没保存', () {
    busTest('记在手机里：App 重开、它自己又说不出来时还在；保存了就忘掉', duck: () => FakeDuck()..hasCommit = false, prefs: {
      'zero_unsaved': ['另一只'],
    }, (b) async {
      await b.open();
      expect(b.z.unsaved, isFalse);
      await b.zero(left);
      expect(b.z.unsaved, isTrue);
      final p = await SharedPreferences.getInstance();
      expect(p.getStringList('zero_unsaved'), unorderedEquals(['另一只', b.r.current!.id]));
      final again = ZeroDesk(b.r);
      await b.run(.2);
      expect(again.unsaved, isTrue);
      again.dispose();
      b.z.saved();
      expect(b.z.unsaved, isFalse);
      await b.run(.2);
      expect(p.getStringList('zero_unsaved'), ['另一只'], reason: '别的那只不能一起忘了');
    });

    busTest('校准刚发出去 App 就被关掉：重开以后还知道没保存', duck: () => FakeDuck()..hasCommit = false, (b) async {
      await b.open();
      final f = b.z.zero(left);
      await b.until(() => b.sent('servo.op calibrate') == 1);
      final again = ZeroDesk(b.r); // 重开的 App，只剩手机里记的
      await b.run(.2);
      expect(again.unsaved, isTrue);
      again.dispose();
      await b.wait(f);
    });

    busTest('刚调完，它那边的记录晚 1 秒才跟上：这 1 秒里断了也不能忘', (b) async {
      await b.open();
      await b.until(() => (b.duck.now * 10).round() % 10 == 3);
      var lost = false;
      b.z.addListener(() => lost = lost || b.z.touched.isNotEmpty && !b.z.unsaved);
      await b.zero(left);
      await b.run(2);
      expect(lost, isFalse, reason: '调过以后不能有一会儿说「都保存了」');
      expect(b.z.unsaved, isTrue);
    });

    busTest('在电脑上保存了：跟着说保存了', (b) async {
      await b.open();
      await b.zero(left);
      await b.wait(b.z.close());
      await b.until(() => b.z.up);
      await b.run(1.5);
      expect(b.z.unsaved, isTrue);
      b.duck.committedAt = b.duck.now;
      await b.run(1.5);
      expect(b.z.unsaved, isFalse);
      b.duck.hasCommit = false;
      await b.run(.3);
      expect(b.z.unsaved, isFalse, reason: '手机里记的也跟着改');
    });
  });
}
