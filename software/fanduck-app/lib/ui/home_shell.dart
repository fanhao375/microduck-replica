import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import '../robot/motion.dart';
import '../robot/robot.dart';
import 'actions_page.dart';
import 'calib_page.dart';
import 'hello.dart';
import 'home.dart';
import 'me_page.dart';
import 'nav.dart';
import 'theme.dart';
import 'voice_page.dart';
import 'widgets.dart';

/// 首页的外框：底栏五页（遥控、标定、语音、功能、我的）。横屏时遥控页全屏，其他页底栏换到左边。
class HomeShell extends StatefulWidget {
  const HomeShell({super.key});
  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> with RouteAware {
  HomeTab _tab = HomeTab.remote;
  bool _railOpen = false;

  /// 遥控以外各页的钥匙：横竖屏的外框不一样，靠它转屏后还是原来那一页，打的字、滑到哪儿都在
  final _pages = {for (final t in HomeTab.values) t: GlobalKey()};

  late final Robot _robot;
  late final NavState _nav;
  late final TabJump _jump;
  PageRoute<dynamic>? _route;
  late final AppLifecycleListener _life;

  /// 还在的首页个数。「全部忘记」会先建新首页、动画走完才拆旧的：
  /// 屏幕常亮是全局的一个开关，只在最后一个首页拆掉时才关
  static int _alive = 0;

  @override
  void initState() {
    super.initState();
    _alive++;
    WakelockPlus.enable();
    _robot = RobotScope.read(context);
    // 新开的首页从遥控页开始（不通知：旧的那个可能还在做退场动画）
    _nav = NavState.of(_robot)
      ..tab = HomeTab.remote
      ..addListener(_onNav);
    // 录一段动作页点了「开始录制」要回到遥控页（lib/robot/motion.dart 的 TabJump）
    _jump = MotionService.of(_robot).goRemote..addListener(_toRemote);
    // App 退到后台也算离开遥控页
    _life = AppLifecycleListener(
      onPause: () {
        if (_tab == HomeTab.remote) _leaveRemote(_robot);
      },
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final route = ModalRoute.of(context);
    if (route is PageRoute && !identical(route, _route)) {
      if (_route != null) routeObserver.unsubscribe(this);
      _route = route;
      routeObserver.subscribe(this, route);
    }
  }

  /// 点底栏换页：手上有一下轻轻的反馈
  void _pick(HomeTab t) {
    if (t != _tab) HapticFeedback.selectionClick();
    _nav.go(t);
  }

  void _toRemote() => _nav.go(HomeTab.remote);

  void _onNav() {
    if (!mounted) return;
    if (_tab == HomeTab.remote && _nav.tab != HomeTab.remote) _leaveRemote(_robot);
    setState(() {
      _tab = _nav.tab;
      _railOpen = false;
    });
  }

  /// 有一整页盖到首页上面了（设备页、登录、录制页…）：遥控页看不见了，也算离开
  @override
  void didPushNext() {
    if (_tab == HomeTab.remote) _leaveRemote(_robot);
  }

  @override
  void dispose() {
    routeObserver.unsubscribe(this);
    _nav.removeListener(_onNav);
    _jump.removeListener(_toRemote);
    _life.dispose();
    if (--_alive == 0) WakelockPlus.disable();
    // 横屏 / 竖屏键锁住的方向，离开首页时放开
    SystemChrome.setPreferredOrientations([]);
    // 这时候界面正在拆，不能马上通知重画，晚一拍再收尾
    if (_tab == HomeTab.remote) {
      final r = _robot;
      scheduleMicrotask(() {
        try {
          _leaveRemote(r);
        } catch (_) {
          // 整个 App 在退出、Robot 已经销毁了：不用收尾
        }
      });
    }
    super.dispose();
  }

  /// 离开遥控页（换到别的页、退到后台）：摇杆归零
  static void _leaveRemote(Robot r) => r.setSticks(lx: 0, ly: 0, rx: 0, ry: 0);

  Widget _body(bool landscape) => switch (_tab) {
    HomeTab.remote =>
      landscape ? LandscapeRemote(onMenu: () => setState(() => _railOpen = true)) : const PortraitRemote(),
    HomeTab.calib => CalibPage(key: _pages[_tab]),
    HomeTab.voice => VoicePage(key: _pages[_tab]),
    HomeTab.play => ActionsPage(key: _pages[_tab]),
    HomeTab.mine => MePage(key: _pages[_tab]),
  };

  /// 横屏左边那一列。矮屏、大字放不下五项时在里面滑
  Widget get _rail => NavigationRail(
    selectedIndex: _tab.index,
    backgroundColor: Q.card,
    labelType: NavigationRailLabelType.all,
    indicatorColor: Q.navOnBg,
    scrollable: true,
    onDestinationSelected: (i) => _pick(HomeTab.values[i]),
    destinations: [
      for (final t in HomeTab.values) NavigationRailDestination(icon: Icon(t.icon), label: Text(t.label)),
    ],
  );

  @override
  Widget build(BuildContext context) {
    return ExitTwice(
      say: _robot.toast,
      onBack: () {
        if (!_railOpen) return false;
        setState(() => _railOpen = false);
        return true;
      },
      child: OrientationBuilder(
      builder: (context, o) {
        final screen = MediaQuery.sizeOf(context);
        final landscape = screen.width > screen.height;
        if (landscape) {
          SystemChrome.setEnabledSystemUIMode(
            _tab == HomeTab.remote ? SystemUiMode.immersiveSticky : SystemUiMode.edgeToEdge,
          );
          if (_tab == HomeTab.remote) {
            return Scaffold(
              backgroundColor: Colors.black,
              body: Stack(
                children: [
                  Positioned.fill(child: _body(true)),
                  if (_railOpen) ...[
                    Positioned.fill(
                      child: GestureDetector(
                        onTap: () => setState(() => _railOpen = false),
                        child: Container(color: Colors.black38),
                      ),
                    ),
                    Positioned(
                      left: 0,
                      top: 0,
                      bottom: 0,
                      child: ColoredBox(color: Q.card, child: SafeArea(right: false, child: _rail)),
                    ),
                  ],
                ],
              ),
            );
          }
          return Scaffold(
            body: Row(
              children: [
                ColoredBox(color: Q.card, child: SafeArea(right: false, child: _rail)),
                const VerticalDivider(width: 1, color: Q.line),
                Expanded(child: _body(true)),
              ],
            ),
          );
        }
        SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
        _railOpen = false; // 转回竖屏：侧边菜单收起来，再横过来时不会自己又开着、盖住摇杆
        return Scaffold(
          extendBody: true,
          body: _FadeIn(key: ValueKey(_tab), child: _body(false)),
          bottomNavigationBar: SafeArea(
            minimum: const EdgeInsets.fromLTRB(14, 0, 14, 10),
            child: Container(
              height: 64,
              padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 6),
              decoration: BoxDecoration(
                color: Q.navBg,
                borderRadius: BorderRadius.circular(32),
                boxShadow: [
                  BoxShadow(color: Q.ink.withValues(alpha: 0.12), blurRadius: 28, offset: const Offset(0, 8)),
                ],
              ),
              child: Row(
                children: [
                  for (final t in HomeTab.values)
                    Expanded(
                      child: Semantics(
                        button: true,
                        selected: _tab == t,
                        child: GestureDetector(
                          behavior: HitTestBehavior.opaque,
                          onTap: () => _pick(t),
                          child: AnimatedContainer(
                            duration: const Duration(milliseconds: 180),
                            decoration: BoxDecoration(
                              color: _tab == t ? Q.navOnBg : Q.navOnBg.withValues(alpha: 0),
                              borderRadius: BorderRadius.circular(26),
                            ),
                            alignment: Alignment.center,
                            // 字调得很大时整个缩一点，不挤出去
                            child: FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Icon(t.icon, size: 22, color: _tab == t ? Q.ink : Q.navOff),
                                  Text(
                                    t.label,
                                    maxLines: 1,
                                    style: TextStyle(
                                      fontSize: 12.5,
                                      height: 1.35,
                                      fontWeight: _tab == t ? FontWeight.w800 : FontWeight.w500,
                                      color: _tab == t ? Q.ink : Q.navOff,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ),
        );
      },
      ),
    );
  }
}

/// 换页时新的一页淡入，不硬切。旧的那页马上就没了：遥控页离开时摇杆要立刻归零，不能多留一会儿
class _FadeIn extends StatelessWidget {
  final Widget child;
  const _FadeIn({super.key, required this.child});
  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
    tween: Tween(begin: 0, end: 1),
    duration: const Duration(milliseconds: 200),
    curve: Curves.easeOut,
    builder: (_, v, page) => Opacity(
      opacity: v,
      child: Transform.translate(offset: Offset(0, 10 * (1 - v)), child: page),
    ),
    child: child,
  );
}
