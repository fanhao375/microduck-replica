// Keep existing hashes as the transport contract. Navigation follows the task,
// independent of which legacy module owns the controls or receives snapshots.
export const PAGES = {
  overview: {
    title:'设备总览', icon:'home', mobile:'总览',
    items:[['/overview', '设备总览', 'home', '首页 首次启动 向导 姿态 3D 状态']],
  },
  remote: {
    title:'遥控与动作', icon:'remote', mobile:'遥控',
    items:[
      ['/remote/control', '网页遥控', 'move', '摇杆 行走 站起来 坐下 灵动 看人 动作 叫声 随乐律动 音乐 跳舞'],
      ['/remote/recording', '录制与回放', 'record', '录制与动作库 保存 播放'],
    ],
  },
  vision: {
    title:'视觉与测距', icon:'camera', mobile:'视觉',
    items:[
      ['/sensing/camera', '摄像头', 'camera', '相机 预览 画面 视频 图像 识别 检测 摇杆 转头 图传'],
      ['/sensing/tof', 'ToF 测距', 'range', '距离 深度 传感器'],
    ],
  },
  speech: {
    title:'语音与音乐', icon:'mic', mobile:'语音',
    items:[
      ['/sensing/voice', '按住说话', 'mic', '网页语音 手机 电脑 浏览器 麦克风 口令 语音遥控'],
      ['/sensing/audio', '机身麦克风', 'volume', '监听与音乐 收音 板载 复读 降噪 R3 节拍'],
    ],
  },
  gamepad: {
    title:'实体手柄', icon:'gamepad',
    items:[
      ['/remote/gamepad', '配对与测试', 'gamepad', '蓝牙 连接 急停 按键测试'],
      ['/models/bindings', '按键映射', 'keys', '手柄按键 绑定 键位 改键 分配'],
    ],
  },
  models: {
    title:'运动模型', icon:'layers',
    items:[['/models/library', '模型库', 'layers', '模型中心 行走 动作 导入 选用 恢复默认 ONNX']],
  },
  hardware: {
    title:'硬件与标定', icon:'device',
    items:[
      ['/models/profile', '机器档案', 'device', '设备管理 参数 重量 脚底 训练 导出 JSON'],
      ['/devices/servos', '舵机与关节', 'settings', '设备管理 维护 标定 零位 方向 中位 跟踪'],
      ['/devices/imu', 'IMU 与站姿', 'imu', '姿态 陀螺仪 安装方向 校准 精校'],
      ['/settings/battery', '电池与供电', 'battery', '电量 电压 校准'],
    ],
  },
  health: {
    title:'诊断与日志', icon:'activity',
    items:[
      ['/devices/diagnostics', '运行诊断', 'activity', '通信 故障 总线 丢帧 回读'],
      ['/logs', '运行日志', 'log', '警告 错误 导出 诊断包 记录'],
    ],
  },
  settings: {
    title:'系统设置', icon:'settings',
    items:[
      ['/settings/network', '网络连接', 'wifi', 'WiFi 无线 热点 配网 IP 地址'],
      ['/settings/account', '账号与 SSH', 'shield', '登录 密码 安全 管理员'],
      ['/settings/ai', 'AI 连接', 'message', '对话 文字 试聊 大模型'],
      ['/settings/updates', '软件更新', 'download', '升级 回退 恢复 版本'],
      ['/settings/display', '显示与关于', 'settings', '偏好 3D 舞台 背景 主题'],
    ],
  },
};

const LEGACY = {
  '/':'/overview', '/pad':'/remote/control', '/servos':'/devices/servos',
  '/imu':'/devices/imu', '/camera':'/sensing/camera', '/tof':'/sensing/tof',
  '/voice':'/sensing/voice', '/devices':'/devices/servos', '/sensing':'/sensing/camera',
};
const targets = new Map();
for (const [area, page] of Object.entries(PAGES)) {
  for (const [path, label, icon, keywords] of page.items) {
    targets.set(path, {area, title:page.title, label, icon, keywords});
  }
}
export const SEARCH = [...targets].map(([path, item]) => ({path, ...item}));

export function normalizeRoute(raw = '/') {
  const path = '/' + String(raw).replace(/^#?\/?/, '').split('?')[0].replace(/\/$/, '');
  if (targets.has(path)) return path;
  if (Object.hasOwn(LEGACY, path)) return LEGACY[path];
  const base = '/' + path.split('/')[1];
  const fallback = Object.hasOwn(LEGACY, base) ? LEGACY[base] : '/overview';
  return Object.hasOwn(PAGES, base.slice(1)) ? PAGES[base.slice(1)].items[0][0] : fallback;
}

export function routeInfo(raw) {
  const route = normalizeRoute(raw);
  const [page, section] = route.slice(1).split('/');
  return {route, page, section, ...targets.get(route)};
}

export function serverRoute(raw) {
  const {page, section} = routeInfo(raw);
  if (page === 'overview') return '/';
  if (page === 'remote') return '/pad';
  if (page === 'devices') return section === 'servos' ? '/servos' : section === 'imu' ? '/imu' : '/logs';
  if (page === 'sensing') return section === 'audio' ? '/pad' : '/' + section;
  if (page === 'models') return '/settings';
  return '/' + page;
}
