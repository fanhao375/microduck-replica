import 'package:material_ui/material_ui.dart';

import '../robot/errors.dart';
import 'home_power.dart';
import 'me_pages.dart' show push;
import 'me_update.dart';
import 'theme.dart';
import 'widgets.dart';

/// 摄像头 / 距离传感器的开关。
/// 接口：Studio POST /api/sensors/power {kind:'camera'|'tof', on:bool}（要登录），成功 {ok:true, power:{camera, tof}}，
/// 没做成回 {ok:false, error}。会启停它身上的视频服务 / 测距服务，开和关都会记住，下次开机照样。
/// 这个接口只有新一些的软件才有（照 microduck-replica studio/app.py、sensors_auto.py 写的，真机上还没试过），
/// 所以运行时探。现在是开是关看 /api/camera、/api/tof 回的 power（on / off / absent）。

const sensorPowerPath = '/api/sensors/power';

/// 一张卡，里面只有这个开关。[power]：这一页刚读到的 on / off / absent；没读到是 null，这时不画。
/// [onDone]：开关以后叫一次（页面重新读状态）。
class SensorSwitch extends StatefulWidget {
  /// 'camera' 或 'tof'
  final String kind;
  final String? power;
  final VoidCallback onDone;

  /// 离上面多远；它是页面里第一样时用 0
  final double top;
  const SensorSwitch({
    super.key,
    required this.kind,
    required this.power,
    required this.onDone,
    this.top = 10,
  });
  @override
  State<SensorSwitch> createState() => _SensorSwitchState();
}

class _SensorSwitchState extends State<SensorSwitch> {
  /// 正在开 / 正在关；没在动是 null
  bool? _turning;

  /// 刚切成的样子，页面重新读到以前先照它画
  String? _done;

  bool get _cam => widget.kind == 'camera';
  String get _name => _cam ? '摄像头' : '距离传感器';

  DateTime? _probedAt;

  @override
  void initState() {
    super.initState();
    _probe();
  }

  @override
  void didUpdateWidget(SensorSwitch old) {
    super.didUpdateWidget(old);
    if (old.power != widget.power) _done = null;
    _probe();
  }

  /// 探一下有没有这个接口（不带登录的空请求，不会开关任何东西）。探到了就记着不再探；
  /// 网络不通没探到的，隔 5 秒以上、页面重画时再探
  void _probe() {
    final st = RobotScope.read(context).studio;
    if (st.ip == null || st.known(sensorPowerPath) != null) return;
    final at = _probedAt;
    if (at != null && DateTime.now().difference(at).inSeconds < 5) return;
    _probedAt = DateTime.now();
    st.has(sensorPowerPath).then((_) {
      if (mounted) setState(() {});
    });
  }

  /// 没开成、没关成的原话换成好懂的；认不出来的只说没做成（原话在指令记录里）
  String _why(Object e) {
    if (e is! QError || e.code != 'studio') return describe(e);
    final raw = e.detail ?? '';
    if (raw.contains('没扫到')) return _cam ? noCamera : '没找到距离传感器。插好线，再打开试试。';
    return raw.contains('正在更新') ? '正在更新软件，装完再试' : '没做成，再试一次';
  }

  Future<void> _flip(bool on) async {
    final r = RobotScope.read(context), duck = r.duckNo;
    // 只有关摄像头要先问：画面和摇杆走同一条路，会跟着断一下
    if (_cam && !on) {
      final yes = await askSheet(
        context,
        title: '关掉 ${r.duckName} 的摄像头？',
        lines: const ['先让它停稳再关。', '画面会没，摇杆也会断一下。'],
        ok: '关掉',
      );
      if (!yes || !mounted) return;
    }
    setState(() => _turning = on);
    try {
      await r.studioApi(
        sensorPowerPath,
        json: {'kind': widget.kind, 'on': on},
        timeout: const Duration(seconds: 60),
        log: true,
      );
      _done = on ? 'on' : 'off';
      // 摄像头刚打开：App 自己的画面本来就想开着的话，不等它 30 秒一次的重试，马上接一次
      if (on && _cam && r.media.want) r.media.open(r.ip);
    } catch (e) {
      if (duck == r.duckNo) r.toast(_why(e), bad: true); // 等的时候换了一只的不说
    } finally {
      if (mounted) setState(() => _turning = null);
      widget.onDone();
    }
  }

  @override
  Widget build(BuildContext context) {
    final has = robotOf(context).studio.known(sensorPowerPath);
    final power = _done ?? widget.power;
    // 说不出现在是开是关时不画，免得看起来像关着
    if (has == null || has && !const ['on', 'off', 'absent'].contains(power)) return const SizedBox.shrink();
    return Padding(
      padding: EdgeInsets.only(top: widget.top),
      child: QGroup([
        if (!has)
          QRow(title: '开关$_name', sub: '更新软件后才有', onTap: () => push(context, const UpdatePage()))
        else
          QRow(
            title: _name,
            sub: _turning == true
                ? '正在找，要等一会儿'
                : (_turning == null && power == 'off' ? '开机也不会自己打开' : null),
            trailing: _turning != null
                ? const SizedBox(
                    width: 22,
                    height: 22,
                    child: CircularProgressIndicator(strokeWidth: 2.4, color: Q.accent),
                  )
                : Switch(value: power == 'on', onChanged: _flip),
          ),
      ]),
    );
  }
}

/// 没找到摄像头：画面框里、点开关没成时都说这一句。排线要断了电再插
const noCamera = '没找到摄像头。先关机，插好排线再开机。';
