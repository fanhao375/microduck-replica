/// 原始的错误文字（英文异常等）不给人看，交给这里记进指令记录；Robot 启动时接上。
void Function(String raw)? onRawError;

/// 安卓 11 及以下找蓝牙设备要的是「位置信息」权限，12 以上是「附近的设备」。Robot 读到系统版本后改。
bool permIsLocation = false;
String get _perm => permIsLocation ? '位置信息' : '附近的设备';

RegExp _re(String s) => RegExp(s, caseSensitive: false);

/// 它不肯做时给的原因 → 一句「该怎么做」。从上往下找，先对上的算数。
/// 原话来自 robotd（英文）和 Studio 的 pad.py（写的是电脑网页上的按钮名，App 里没有）。
final _refusals = <(RegExp, String)>[
  (_re('not driving'), '先站起来，再点「开始走路」'),
  (_re('is walking'), '它正在走，先松开摇杆，停稳了再试'),
  (_re('实体手柄'), '先把手柄关掉'),
  (_re('刚卸'), '刚卸了力，等几秒再试'),
  (_re('更新保护|正在更新'), '正在更新软件，等它装完'),
  (_re('正在遥控|先接管|拥有这次会话'), '另一台设备正在遥控它'),
  (_re('调舵机'), '正在调舵机，先别动它'),
  (_re('标定|调试模式|主程序只读'), '标定还没做完，先不能动'),
  // 坐着时卸了力：主程序站不起来，点多少次「站立锁定」都没用，得先用手摆好
  (_re('坐着、但策略没在跑'), '它坐着时卸了力。先扶起来放平，再点「站立锁定」'),
  (_re('录制不支持'), '正在录，这个动作录不进去'),
  (_re('可验证的完成状态|手动停下策略'), '先「站立锁定」，再「开始走路」'),
  (_re('还在回站姿|还在站起来|坐站尚未|坐站仍会|回 ?HOME|站好不动|先站稳'), '等它站稳再试'),
  (_re('(软着|坐着|站起来).*(开始走|策略在跑)'), '先站起来，再点「开始走路」'),
  (_re('软着|坐着|先站起来|先点「站起来」'), '先点「站立锁定」，让它站起来'),
  (_re('没装走路的策略'), '它还没装走路的模型'),
  (_re('先按 Start'), '先点「开始走路」'),
  (_re('要在走路模型上'), '等它站稳再试'),
  (_re('已经「准备好走」'), '已经能走了，推摇杆就走'),
  (_re('没把走路策略开起来'), '没走起来。把它扶正、站稳，再点一次'),
  (_re('搜索 / 配对'), '正在找手柄，等它找完再试'),
  (_re('策略|准备好走|开始走|扭矩确认'), '先点「开始走路」'),
  (_re('配套驱动|部署合同'), '要先装「玩法组件」'),
  (_re('不支持|没有提供|没装'), '更新软件后才有'),
  (_re('会话已经改变|会话已经结束|旧的|旧指令|旧按键|旧命令|旧动作|不在手柄|页面已|页面已经|还没回话，等一下'), '没点上，再点一次'),
  (_re('正在做「'), '上一个动作还没做完'),
  (_re('No space left|Errno 28'), '没存上，它的存储满了'),
  (_re('配网状态'), '它现在改不了 WiFi，关机再开试试'),
  (_re('主程序|读不到|连接不到|卡住|已过期|not running|no answer|unreachable'), '它还没准备好，等一会儿再试'),
];
final _cn = RegExp('[\u4e00-\u9fff]');

/// 它不肯做的原因，换成给人看的一句。认不出来的：中文照原话，英文记进指令记录、只说没做成。
String refusalText(String raw) {
  for (final (re, say) in _refusals) {
    if (re.hasMatch(raw)) return say;
  }
  if (_cn.hasMatch(raw)) return raw;
  onRawError?.call(raw);
  return '没做成，再试一次';
}

/// 和 microduck 说话时出的错：code 给程序判断，message 给人看。
class QError implements Exception {
  final String code;
  final String? detail;
  QError(this.code, [this.detail]);

  @override
  String toString() => describe(this);
}

/// 用户自己取消的、或者已经改连另一只的：不用再说「没成」
bool isMoot(Object? e) => e is QError && (e.code == 'cancel' || e.code == 'superseded');

/// 把错误变成一句给用户看的话（中文）。只写「怎么了、怎么办」，不写走的哪条路。
String describe(Object? e) {
  if (e == null) return '';
  if (e is! QError) {
    final s = e.toString();
    if (s.contains('SocketException') ||
        s.contains('Connection refused') ||
        s.contains('timed out')) {
      return '连不上它，看看手机和它是不是同一个 WiFi';
    }
    onRawError?.call(s);
    if (s.contains('HttpException') ||
        s.contains('Connection closed') ||
        s.contains('Connection reset')) {
      return '刚断了一下，再试一次';
    }
    return '没做成，再试一次';
  }
  switch (e.code) {
    case 'no_ble':
      return '打开手机蓝牙，再允许 fanduck 用「$_perm」';
    case 'permission':
      return '要允许 fanduck 用「$_perm」，才能连上它';
    case 'not_found':
      return '没找到它。看看它开机没有，手机靠近点；别的手机连着它也会找不到';
    case 'ble_off':
      return '手机蓝牙没开，打开再试';
    case 'location_off':
      return '打开手机的「位置信息」，才能找到它';
    case 'permission_forever':
      return '没有蓝牙权限。去手机设置 › 应用 › fanduck › 权限，允许「$_perm」';
    case 'pin_locked':
      return 'PIN 错了 3 次，锁住了。重新连接再输';
    case 'gatt':
      return '没连上，靠近点再试。它连着别的手机的话，先关掉那台的蓝牙';
    case 'bond':
      return '没配对上。再连一次，手机弹出「配对」时点「配对」';
    case 'pin':
      return '要输对 6 位 PIN 才能连';
    case 'cancel':
      return '没连上';
    case 'superseded':
      return '已经改连另一只了';
    case 'secure':
      return '它没回应，靠近点再试。一直这样，可能是 App 还不支持的新款';
    case 'old':
      return '它的软件太旧了，先更新';
    case 'not_connected':
      return '还没连上它';
    case 'timeout':
      return '它没回应，靠近点、等几秒再试';
    case 'refused':
      return e.detail != null ? refusalText(e.detail!) : '没做成，再试一次';
    case 'wifi':
      return e.detail ?? '没连上。看看手机和它是不是同一个 WiFi，IP 对不对';
    case 'wifi_only':
    case 'no_wifi_link':
      return '手机和它要连同一个 WiFi';
    case 'no_wifi_link_hold': // 卸力发不出去：先扶住要紧
      return '手机和它要连同一个 WiFi，先扶住它';
    case 'hold': // 没卸成力，或者看不出卸没卸成
      return '先扶住它，再点一次。还不行就关电源';
    case 'login_hold':
      return '登录后才能卸力，先扶住它';
    case 'no_picture':
      return '画面还没出来，等几秒再点';
    case 'no_camera':
      return '摄像头没开，这个用不了';
    case 'cut':
      return '刚断了一下，再试一次';
    case 'studio':
      return e.detail ?? '它没回应，等几秒再试';
    case 'missing':
      return '更新软件后才有';
    case 'login':
      return '要先登录';
    default:
      onRawError?.call('${e.code} ${e.detail ?? ''}');
      return '没做成，再试一次';
  }
}

/// 老固件不认识的参数：「unknown field `client`, expected `api_version`」→ client
String? unknownField(Object e) {
  if (e is! QError || e.code != 'refused') return null;
  final m = RegExp(r"unknown field\W{0,2}([A-Za-z_][A-Za-z0-9_]*)")
      .firstMatch(e.detail ?? '');
  return m?.group(1);
}

/// 版本不对时，从错误里找 microduck 要的 api_version（比如「expected 44」「api_version 44」）
int? expectedApiVersion(Object e) {
  if (e is! QError) return null;
  final d = e.detail ?? '';
  if (!d.contains('version')) return null;
  final m = RegExp(r'(?:expected|need|requires?|api_version)\D{0,12}(\d{1,3})')
      .firstMatch(d);
  return m == null ? null : int.tryParse(m.group(1)!);
}
