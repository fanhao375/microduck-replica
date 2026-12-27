import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:package_info_plus/package_info_plus.dart';

import 'robot/app_update.dart';
import 'robot/calib_zero.dart';
import 'robot/robot.dart';
import 'ui/ducks.dart';
import 'ui/fit_screen.dart';
import 'ui/hello.dart';
import 'ui/me_hw_battery.dart';
import 'ui/me_pages.dart';
import 'ui/net_warn.dart';
import 'ui/pair.dart';
import 'ui/theme.dart';
import 'ui/widgets.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // 画面铺满整个屏幕，状态栏和底部那条手势栏都透明，不留灰条、黑边
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  SystemChrome.setSystemUIOverlayStyle(_bars);
  final robot = Robot();
  final hello = HelloCover.warm();
  var version = '';
  try {
    final info = await PackageInfo.fromPlatform();
    version = '${info.version}（${info.buildNumber}）';
  } catch (_) {}
  await robot.init(version);
  // 电池过红线的提醒（只在手机上震一下、提示一句，不给 microduck 发东西）从打开 App 起就生效
  BatteryRedAlert.of(robot);
  // 调过零位还没保存的，手机里记着：一打开就读，叫它站起来之前要先问
  ZeroDesk.of(robot);
  // App 有没有新版：悄悄查，最多半天一次，有了只在「我的」里说
  unawaited(AppUpdate.of(robot).start());
  await hello;
  runApp(MicroduckApp(robot: robot));
}

const _bars = SystemUiOverlayStyle(
  statusBarColor: Colors.transparent,
  statusBarIconBrightness: Brightness.dark,
  statusBarBrightness: Brightness.light,
  systemNavigationBarColor: Colors.transparent,
  systemNavigationBarIconBrightness: Brightness.dark,
  systemNavigationBarContrastEnforced: false,
);

class MicroduckApp extends StatefulWidget {
  final Robot robot;
  const MicroduckApp({super.key, required this.robot});
  @override
  State<MicroduckApp> createState() => _MicroduckAppState();
}

class _MicroduckAppState extends State<MicroduckApp> {
  final _messenger = GlobalKey<ScaffoldMessengerState>();
  final _nav = GlobalKey<NavigatorState>();
  StreamSubscription<Toast>? _sub;

  /// 打过招呼了。第一次用时等它放完再开连接页：那一页一打开就要弹蓝牙权限，会盖住它
  bool _greeted = false;

  /// 正在显示的提示条
  ScaffoldFeatureController<SnackBar, SnackBarClosedReason>? _bar;

  @override
  void initState() {
    super.initState();
    _sub = widget.robot.toasts.listen((t) async {
      if (t.quiet) return;
      // 等这一帧画完再放：「登录好了」「开始录了」都是先出提示、再回遥控页，早了会当成不在遥控页，正好盖住摇杆
      await WidgetsBinding.instance.endOfFrame;
      if (mounted) _show(t);
    });
  }

  void _show(Toast t) {
    final m = _messenger.currentState;
    if (m == null) return;
    m.clearSnackBars(); // 只留最新这条：连着点几个动作时不排队，不然早过去的事要放上好几秒
    final wide = _wide, margin = _toastMargin();
    final bar = _bar = m.showSnackBar(
      SnackBar(
        content: Text(
          t.text,
          style: TextStyle(
            color: t.bad ? Q.warnInk : Colors.white,
            fontWeight: FontWeight.w600,
          ),
        ),
        backgroundColor: t.bad ? Q.warnSoft : Q.ink,
        duration: Duration(milliseconds: t.bad ? 3200 : 1600),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
        ),
        margin: margin,
        persist: false, // 带按钮的提示也要自己消失，不能挡住页面
        action: t.action == 'net'
            ? SnackBarAction(
                label: '怎么连',
                textColor: Q.accentInk,
                onPressed: () => _nav.currentState?.push(
                  MaterialPageRoute(builder: (_) => const NetPage()),
                ),
              )
            : t.action == 'login'
            ? SnackBarAction(
                label: '去登录',
                textColor: Q.accentInk,
                onPressed: () => _nav.currentState?.push(
                  MaterialPageRoute(builder: (_) => const LoginPage()),
                ),
              )
            : t.action == 'connect'
            ? SnackBarAction(
                label: '去连接',
                textColor: Q.accentInk,
                onPressed: () {
                  final c = _nav.currentContext;
                  if (c != null) connectDuck(c);
                },
              )
            : null,
      ),
    );
    bar.closed.then((_) {
      if (_bar == bar) _bar = null;
    });
    // 还没消失时每画完一帧看一眼：转了屏，或者回到了遥控页，就按新的位置重新放一次，
    // 不然会盖住摇杆、压住按键，或者窄得看不见
    void watch(Duration _) {
      if (!mounted || _bar != bar) return; // 消失了，或者换了一条
      if ((_onRemote || _wide != wide) && _toastMargin() != margin) {
        m.removeCurrentSnackBar();
        _show(t);
      } else {
        WidgetsBinding.instance.addPostFrameCallback(watch);
      }
    }

    WidgetsBinding.instance.addPostFrameCallback(watch);
  }

  /// 屏幕多大。导航里面读到的才是缩放前的尺寸
  Size get _screen => MediaQuery.sizeOf(_nav.currentContext ?? context);
  bool get _wide => _screen.width > _screen.height;

  /// 现在看得见遥控页的摇杆
  bool get _onRemote => Joystick.shown > 0 && !(_nav.currentState?.canPop() ?? false);

  /// 提示条放哪儿。遥控页上不能盖住摇杆，不然提示没消失就推不动：
  /// 竖屏贴着底栏，只挡住摇杆下面那行字；横屏放到两个摇杆中间，正好在那两排键（一共高 110）的上面
  EdgeInsets _toastMargin() {
    if (!_onRemote) return const EdgeInsets.fromLTRB(16, 0, 16, 90);
    if (!_wide) return const EdgeInsets.fromLTRB(16, 0, 16, 8);
    final side = math.max(16.0, (_screen.width - 480) / 2);
    return EdgeInsets.fromLTRB(side, 0, side, 118);
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return RobotScope(
      robot: widget.robot,
      child: MaterialApp(
        title: 'fanduck',
        debugShowCheckedModeBanner: false,
        theme: Q.theme(),
        builder: (_, child) => AnnotatedRegion<SystemUiOverlayStyle>(
          value: _bars,
          child: FitScreen(
          child: HelloCover(
            onDone: () {
              if (mounted) setState(() => _greeted = true);
            },
            child: child!,
          ),
          ),
        ),
        scaffoldMessengerKey: _messenger,
        navigatorKey: _nav,
        navigatorObservers: [routeObserver],
        // 连过 microduck：先「正在找 microduck…」（最多 6 秒）再决定去哪；没连过：直接蓝牙连接页
        home: ExitTwice(
          say: widget.robot.toast,
          child: widget.robot.current != null
              ? const LaunchPage()
              : _greeted
              ? const PairBle()
              : const Scaffold(),
        ),
      ),
    );
  }
}
