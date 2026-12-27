import 'dart:math' as math;

/// 摇杆映射：照 DuckBuddy core/src/drive.rs（HD-1910 复刻镜像的上限），网页版 qiqimeng-link.js 同一套。
const deadzone = 0.1;
const maxVx = 0.3, maxVy = 0.3, maxVyaw = 1.0;
const walkEnter = 0.08, walkExit = 0.03;
const d2r = math.pi / 180;
const headYawMax = 60 * d2r, headPitchMax = 30 * d2r, headRollMax = 25 * d2r;

double dz(double v) {
  v = v.clamp(-1.0, 1.0);
  if (!v.isFinite || v.abs() < deadzone) return 0;
  return v;
}

/// 避开 robotd 站立 / 行走切换阈值附近：要么 0，要么模长不小于 walkEnter。
List<double> shape(List<double> t, bool wasMoving) {
  final m = math.sqrt(t[0] * t[0] + t[1] * t[1] + t[2] * t[2]);
  final floor = wasMoving ? walkExit : walkEnter;
  if (m < floor) return [0, 0, 0];
  if (m < walkEnter) return t.map((v) => v * walkEnter / m).toList();
  return t;
}

enum StickMode { walk, head }

class DriveCall {
  final String method;
  final Map<String, dynamic> params;
  DriveCall(this.method, this.params);
}

class DriveOut {
  final List<DriveCall> calls;
  final bool moving;
  final String readA, readB;
  DriveOut(this.calls, this.moving, this.readA, this.readB);
}

/// 摇杆位置：x 向右、y 向下（屏幕坐标），范围 -1..1。
DriveOut mapSticks(
  StickMode mode,
  double lx0,
  double ly0,
  double rx0,
  double ry0,
  bool wasMoving,
) {
  final lx = dz(lx0), ly = dz(ly0), rx = dz(rx0), ry = dz(ry0);
  if (mode == StickMode.walk) {
    final v = shape([-ly * maxVx, -lx * maxVy, -rx * maxVyaw], wasMoving);
    final moving = v[0] != 0 || v[1] != 0 || v[2] != 0;
    return DriveOut(
      [
        DriveCall('robot.move', {'vx': v[0], 'vy': v[1], 'vyaw': v[2]}),
      ],
      moving,
      '${math.sqrt(v[0] * v[0] + v[1] * v[1]).toStringAsFixed(2)} m/s',
      '${v[2].toStringAsFixed(2)} rad/s',
    );
  }
  // 头模式（照 Studio pad_drive.py sticks_to_intent）：左摇杆 = 转头 / 抬低头，右摇杆左右 = 歪头，上下 = 脖子俯仰
  final yaw = -lx * headYawMax,
      pitch = ly * headPitchMax,
      roll = rx * headRollMax,
      neck = -ry * headPitchMax + 0.0;
  return DriveOut(
    [
      DriveCall('robot.move', {'vx': 0.0, 'vy': 0.0, 'vyaw': 0.0}),
      DriveCall('robot.head', {
        'neck_pitch': neck,
        'head_pitch': pitch,
        'head_yaw': yaw,
        'head_roll': roll,
      }),
    ],
    false,
    '转头 ${(yaw / d2r).round()}°',
    '点头 ${(pitch / d2r).round()}°',
  );
}
