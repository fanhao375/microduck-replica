import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../robot/robot.dart';

/// 有现成图片的动作（assets/img/ 里的文件名）；没有的不配图，不拿别的图顶替。
const actionPics = {
  'crouch': 'crouch',
  'idle_chest': 'idle_chest',
  'roulade': 'roulade',
  'ground_pick': 'ground_pick',
  'kick_left': 'kick_left',
  'kick_right': 'kick_right',
  'sit_toggle': 'sitstand',
};

/// 收藏的动作：在功能页点动作右上角的星标，遥控页的「动作」菜单里就把它排在最前面。
/// 只记在这台手机上，不发给 microduck。存的是动作的英文名（robot.do 认的那个）。
class FavService extends ChangeNotifier {
  /// 1.0.31 以前的 'pins' 默认放着深蹲、抖一抖；现在默认不放，换个名字从空的开始
  static const _key = 'pins2';

  final Robot robot;
  List<String> _ids = const [];
  bool _loaded = false, _dead = false;

  FavService(this.robot) {
    _load();
  }

  static FavService of(Robot r) => r.ext<FavService>((r) => FavService(r));

  /// 读完手机上存的了吗（没读完时星标先画空的、点了不算）
  bool get loaded => _loaded;
  List<String> get ids => List.unmodifiable(_ids);
  bool has(String id) => _ids.contains(id);

  /// 收藏过的排最前（先收藏的在前），其余照原来的先后
  List<T> first<T>(Iterable<T> all, String Function(T) id) => [
    for (final f in _ids) ...all.where((e) => id(e) == f),
    ...all.where((e) => !has(id(e))),
  ];

  Future<void> _load() async {
    var ids = <String>[];
    try {
      final p = await SharedPreferences.getInstance();
      ids = List.of(p.getStringList(_key) ?? const <String>[]);
    } catch (_) {}
    if (_dead) return;
    _ids = ids;
    _loaded = true;
    notifyListeners();
  }

  /// 点星标：收藏 / 取消，马上存。没存上就变回去，可以再点一次
  Future<void> toggle(String id) async {
    if (!_loaded) return;
    final old = _ids, on = !old.contains(id);
    _ids = on ? [...old, id] : old.where((x) => x != id).toList();
    notifyListeners();
    try {
      final p = await SharedPreferences.getInstance();
      await p.setStringList(_key, _ids);
      if (on) robot.toast('放到遥控页「动作」最前面了');
    } catch (_) {
      _ids = old;
      if (!_dead) notifyListeners();
      robot.toast('没存上，再点一次', bad: true);
    }
  }

  @override
  void dispose() {
    _dead = true;
    super.dispose();
  }
}
