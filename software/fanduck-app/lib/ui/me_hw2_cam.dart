import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import '../robot/media_link.dart';
import '../robot/robot.dart';
import 'me_hw2_power.dart';
import 'me_hw_common.dart';
import 'me_pages.dart' show fixBar, studioBlocker;
import 'me_sys_misc.dart';
import 'theme.dart';
import 'widgets.dart';

/// 标定 › 摄像头：看它眼睛看到的、把画面转正、开关摄像头。
/// 画面就是遥控页那一路（WebRTC，ws://IP:8443），这一页不另开一路，所以离开这页不会关画面。
/// 开没开、来源、视频服务读 Studio GET /api/camera（要登录，只读）：
///   {ok, data:{source(camera|test|unknown), source_label, error, signaling_port,
///              新一些的软件还有 power(on|off|absent)、service_state(online|offline|unknown)、service_reason、auto{note}}}
/// 字段照 microduck-replica studio/sensors.py、app.py 写的，真机上还没对过；没有的字段就没有那一行。
class MeHw2CamPage extends StatefulWidget {
  const MeHw2CamPage({super.key});
  @override
  State<MeHw2CamPage> createState() => _MeHw2CamPageState();
}

class _MeHw2CamPageState extends State<MeHw2CamPage> {
  static const _path = '/api/camera';
  late final Robot _robot;
  Map<String, dynamic>? _info;
  String? _err;
  bool _loading = false, _wasReady = false;

  @override
  void initState() {
    super.initState();
    _robot = RobotScope.read(context);
    _wasReady = _ready;
    _robot.addListener(_onRobot);
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _robot.removeListener(_onRobot);
    super.dispose();
  }

  bool get _ready => _robot.studioReady && _robot.studio.known(_path) != false;

  /// 刚连上、刚登录好、或者更新完软件才有了这个接口：读一次。断开了，上次读的不算
  void _onRobot() {
    final ready = _ready;
    if (ready == _wasReady) return;
    _wasReady = ready;
    if (ready) {
      _load();
    } else {
      _info = null;
      _err = null;
    }
  }

  Future<void> _load() async {
    final st = _robot.studio, duck = _robot.duckNo;
    if (!mounted || _loading || !_robot.studioReady) return;
    _loading = true;
    try {
      if (st.known(_path) != true) await st.has(_path);
      if (!mounted || duck != _robot.duckNo || st.known(_path) == false) return;
      final b = await st.api(_path, timeout: const Duration(seconds: 6));
      final d = b is Map && b['data'] is Map ? b['data'] : b;
      if (!mounted) return;
      setState(() {
        _info = mapOf(d);
        _err = null;
      });
    } catch (e) {
      if (mounted && duck == _robot.duckNo) setState(() => _err = describe(e));
    } finally {
      _loading = false;
      // 读到一半换了一只：读现在这只的
      if (duck != _robot.duckNo) _load();
    }
  }

  /// 转 90°。它自己也转了、还是只转了手机上的，[Robot.rotateCamera] 会说
  Future<void> _rotate() async {
    final duck = _robot.duckNo;
    try {
      _robot.toast(await _robot.rotateCamera());
    } catch (e) {
      if (duck == _robot.duckNo) _robot.toast('没转成：${describe(e)}', bad: true);
    }
  }

  /// 关着的打开；断了的从头再接一次
  Future<void> _open() async {
    final m = _robot.media;
    try {
      await m.close(keepWant: true);
      await m.open(_robot.ip);
    } catch (e) {
      _robot.toast(describe(e), bad: true);
    }
    _load();
  }

  /// 放的是测试画面时说一声。摄像头认到了、画面起不来，它会自己退回测试画面，多半是排线没插好
  String? _testNote(bool live) {
    if (_info?['source'] != 'test') return null;
    if ('${mapOf(_info?['auto'])?['note']}'.contains('退回测试画面')) {
      return '摄像头没接好，只能放测试画面。先关机，插好排线再开机。';
    }
    return live ? '这是测试画面，不是摄像头拍的' : null;
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final m = r.media;
    final blk = studioBlocker(context);
    final power = _info?['power']?.toString();
    final reading = _info == null && _err == null && r.studio.known(_path) != false;
    final test = _testNote(_live(m));
    return SubPage(
      title: '摄像头',
      children: [
        if (blk != null) ...[blk, const SizedBox(height: 10)],
        // 没登录也有画面：照样能看、能转正（只转手机上的）
        if (blk == null || _live(m)) ...[
          ClipRRect(
            borderRadius: BorderRadius.circular(20),
            child: SizedBox(height: 228, child: _Screen(power: power, reading: reading, onOpen: _open)),
          ),
          if (test != null) footNote(test, color: Q.accentInk),
          const SizedBox(height: 10),
          QButton.light(
            '转正画面',
            icon: Icons.rotate_90_degrees_cw_outlined,
            busy: r.camMountBusy,
            onTap: _live(m) ? _rotate : null,
          ),
        ],
        if (blk == null) ...[
          if (_err != null && _info == null)
            fixBar('没读到摄像头开没开', '再试', _load)
          else
            SensorSwitch(key: const ValueKey('switch'), kind: 'camera', power: power, onDone: _load),
          ValueListenableBuilder<RTCVideoValue>(
            key: const ValueKey('detail'),
            valueListenable: m.renderer,
            builder: (context, v, _) => MoreInfo(_details(r, v)),
          ),
        ],
      ],
    );
  }

  /// 画面多大看手机这边真的收到了什么；来源是它设置里写的，不代表摄像头一定接好了
  List<Widget> _details(Robot r, RTCVideoValue v) {
    final live = _live(r.media), got = live && v.width > 0 && v.height > 0;
    final said = [
      for (final s in [_info?['service_reason'], _info?['error'], mapOf(_info?['auto'])?['note']])
        if ('${s ?? ''}'.isNotEmpty) '$s',
    ];
    return [
      infoRow('收到的画面', got ? '${v.width.round()} × ${v.height.round()}' : (live ? '接上了，等第一帧' : '没有')),
      if (r.camMountOnRobot != null) infoRow('转正画面时', r.camMountOnRobot! ? '它自己也转' : '只转手机上的'),
      if (r.camRotate != 0) infoRow('手机上多转了', '${r.camRotate}°'),
      if (r.studio.known(_path) == false) infoRow('设置的来源', '更新软件后才有'),
      if (_info?['source'] == 'camera' || _info?['source'] == 'test')
        infoRow('设置的来源', _info!['source'] == 'camera' ? '摄像头' : '测试画面'),
      // 新一些的软件才报
      if (_info?['service_state'] != null)
        infoRow(
          '视频服务',
          switch (_info!['service_state']) {
            'online' => '正常',
            'offline' => '没回应',
            _ => '不确定',
          },
        ),
      if (said.isNotEmpty) infoRow('它的原话', said.join('\n')),
      if (_err != null) infoRow('没读到的原因', _err!),
    ];
  }
}

bool _live(MediaLink m) => m.hasVideo && m.state == 'live';

/// 画面框：有画面放画面；没有就说一句为什么，正在开的只转圈（不放假画面）。
class _Screen extends StatelessWidget {
  /// /api/camera 报的 power；没读到是 null
  final String? power;

  /// 开没开还在读
  final bool reading;
  final VoidCallback onOpen;
  const _Screen({this.power, required this.reading, required this.onOpen});

  /// 没有画面时说什么、给不给键；(null, null) 是只转圈
  (String?, String?) _say(MediaLink m) {
    if (power == 'off') return ('摄像头关着', null);
    if (power == 'absent') return (noCamera, null);
    if (!m.want && m.state == 'off') return ('画面关着', '开画面');
    return switch (m.state) {
      'noservice' when reading => (null, null),
      'noservice' => (power == 'on' ? '摄像头没反应' : '摄像头没开，或者没接好', '再试'),
      'noproducer' => ('摄像头在启动，稍等', null),
      'lost' => ('画面断开了，正在重连…', '再试'),
      _ => (null, null),
    };
  }

  @override
  Widget build(BuildContext context) {
    final r = robotOf(context);
    final m = r.media;
    final (text, button) = _say(m);
    return Container(
      color: Q.video,
      child: _live(m)
          ? RotatedBox(
              quarterTurns: r.videoTurns,
              child: RTCVideoView(
                m.renderer,
                objectFit: RTCVideoViewObjectFit.RTCVideoViewObjectFitContain,
              ),
            )
          : Center(
              child: text == null
                  ? const CircularProgressIndicator(strokeWidth: 2.6, color: Colors.white70)
                  : Padding(
                      padding: const EdgeInsets.all(20),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            text.replaceFirst('。', '。\n'), // 一句一行
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: Colors.white, fontSize: 14.5, height: 1.5),
                          ),
                          if (button != null) ...[
                            const SizedBox(height: 12),
                            IntrinsicWidth(child: QButton.light(button, height: 42, onTap: onOpen)),
                          ],
                        ],
                      ),
                    ),
            ),
    );
  }
}
