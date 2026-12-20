// 界面语言。默认永远是中文；只有用户自己选过英文 / 俄文（设置页「界面语言」、或者首次打开时的提示），
// 才按需下载对应的词典（ru.js / en.js），中文用户一个字节都不多下。
// Source-language keys keep Chinese usable when a translation is missing.
export const locales = Object.freeze({ 'zh-CN': '中文', ru: 'Русский', en: 'English' });
const catalogs = {};
export const storageKey = 'microduck.locale';
const normalize = (value) => /^ru(?:-|$)/i.test(value || '') ? 'ru' : /^en(?:-|$)/i.test(value || '') ? 'en' : /^zh(?:-|$)/i.test(value || '') ? 'zh-CN' : null;
function savedLocale(storage) {
  try { const saved = storage?.getItem(storageKey); if (Object.hasOwn(locales, saved)) return saved; } catch { /* private browsing */ }
  return null;
}
/** 用户选过的语言；没选过就是中文。浏览器 / 系统语言不会自动切换界面。 */
export function detectLocale(storage) {
  return savedLocale(storage) || 'zh-CN';
}
/**
 * 用户从没选过语言、而浏览器语言里排在最前的受支持语言是英文或俄文时，返回 'en' / 'ru'，
 * 界面据此弹一次「要不要切换」的提示（选了就记住，以后不再问）；其他情况返回 null。
 * 中文浏览器常常在 zh 后面也列着 en，所以看的是排在最前的那一个受支持语言，不是「有没有 en」。
 */
export function suggestLocale(storage, languages = [], search = '') {
  if (savedLocale(storage)) return null;
  try { if (Object.hasOwn(locales, new URLSearchParams(search).get('lang'))) return null; } catch { /* no query */ }
  const first = languages.map(normalize).find(Boolean);
  return first === 'en' || first === 'ru' ? first : null;
}
function storage() {
  try { return globalThis.localStorage; } catch { return null; /* blocked storage */ }
}
function initialLocale() {
  const requested = globalThis.location && new URLSearchParams(location.search).get('lang');
  return Object.hasOwn(locales, requested) ? requested : detectLocale(storage());
}
/** 词典按需加载（动态 import）：只有选了英文 / 俄文才会去下载。 */
export async function loadCatalog(code) {
  if (code === 'zh-CN' || !Object.hasOwn(locales, code) || catalogs[code]) return;
  const module = code === 'ru' ? await import('./ru.js') : await import('./en.js');
  catalogs[code] = module.default;
  patternCache.delete(code);
  messageCache.clear();
}
let locale = initialLocale();
export const getLocale = () => locale;
// A full reload only loads the active catalog. Keep exact saved pose names
// available across languages without fetching another dictionary.
const poseNames = new Map([
  ['缩起来', ['Curl up', 'Свернуться']],
  ['站姿', ['Standing pose', 'Стойка']],
]);
export function translatedNames(source) {
  return [...new Set([t(source), source, ...(poseNames.get(source) || [])].filter(Boolean))];
}
// Older servers send human-readable Chinese messages instead of message IDs.
// Match only complete catalogued sentences at explicitly marked display sites.
// Only these messages embed other Studio messages. Keep all other arguments
// (addresses, names, measurements and user input) verbatim.
const embeddedMessages = new Map([
  ['{0} 已识别，可继续选择下一项', [0]],
  ['这个输入已用于 {0}，请先重录或清除原绑定', [0]],
  ['{0}：沿用主程序里每颗舵机原有的中位（方向照舵机页的写）', [0]],
  ['IMU 页校过了（{0}），写的时候用这份新方向', [0]],
  ['IMU 方向是导入的（{0}），写的时候用这份', [0]],
  ['主程序里的 IMU 方向已经确认过（{0}）', [0]],
  ['IMU 芯片换过了（现在用 {0}，记下来的是 {1}）：重校一次', [0]],
  ['文件里是「{0}」的方向，这只鸭子现在用的是「{1}」：不能导入', [0, 1]],
  ['{0}：IMU 按默认装法写（{1}：{2}）。装得不一样的，站起来会往一边倒——写完以后在 IMU 页站着校一次，再写一次主程序', [0, 1, 2]],
  ['{0}，但没法按默认装法写：{1}', [0, 1]],
  ['IMU 按默认装法写（{0}：{1}）：第 2 步标了已完成 / 跳过，主程序里方向没确认、IMU 页也没校过', [0, 1]],
  ['现在{0}：先站起来、点「开始走」', [0]],
  ['现在{0}，坐不了', [0]],
  ['现在{0}，没在走', [0]],
  ['现在{0}，「开始走」用不了', [0]],
  ['策略停了（现在{0}）', [0]],
  ['读不出它现在的姿势（{0}）', [0]],
  ['芯片 x {0}，芯片 y {1}，芯片 z {2}', [0, 1, 2]],
  ['芯片 x {0}，芯片 y {1}，芯片 z {2}（再偏 {3}°）', [0, 1, 2]],
  ['粗校算出来：{0}。对照模块实际怎么装的，对得上再写（做反了主程序验不出左右）', [0]],
  ['新方向离最近的标准装法（{0}）也差 {1}°：模块是斜着装的？', [0]],
  ['读不到走路模型（{0}）：P 按主程序的默认 5，D0、限力 1000', [0]],
  ['舵机参数文件 {0} 不合法（{1}）：主程序遇到它会停在「等总线」、不上力；Studio 先按主程序默认上力。改好或删掉这个文件', [1]],
  ['→ {0}', [0]],
  ['→ {0}（手机 {1}）', [0]],
  ['→ {0}（电脑 {1}）', [0]],
  ['← {0} 成功 · {1} ms', [0]],
  ['← {0} 成功 · {1} ms · {2}', [0, 2]],
  ['← {0} 没成功：{1} · {2} ms', [0, 1]],
  ['导出诊断包（{0}）', [0]],
  ['页面 {0} 秒没消息且连接未确认，当作断了（{1}）', [1]],
  ['（上一条「{0}」在 1 分钟内又出现了 {1} 次，已合并）', [0]],
  ['尚未实际站稳：{0}', [0]],
  ['语音蓝牙操作未完成：{0}', [0]],
  ['蓝牙录音组件操作未完成：{0}', [0]],
  ['蓝牙操作失败：{0}', [0]],
  ['安装组件出错：{0}', [0]],
  ['技能：{0}', [0]],
  ['停了：{0}', [0]],
  ['没做完：{0}', [0]],
  ['动作「{0}」：{1}', [1]],
  ['没改成：{0}', [0]],
  ['没改成（{0}）', [0]],
  ['主程序还在启动，{0}', [0]],
  ['主程序不在，{0}', [0]],
  ['{0}，只能关电源', [0]],
  ['{0}，按手柄 Select（Wii 默认 Home）或关电源', [0]],
  ['按了 8 秒还没确认卸力（后来那次{0}）', [0]],
  ['主程序没接受卸力：{0}', [0]],
  ['还差{0}：{1}', [1]],
  ['标定模式，{0}', [0]],
  ['运动模式，{0}', [0]],
  ['标定模式，{0}（phase={1}）', [0]],
  ['运动模式，{0}（phase={1}）', [0]],
  ['标定模式，{0}（phase={1}）：{2}', [0, 2]],
  ['运动模式，{0}（phase={1}）：{2}', [0, 2]],
  ['标定模式，主程序一直报「启动中」（phase={0}，已经 {1} 秒了）：{2}', [2]],
  ['第 {0}/4 步（{1}）：{2}', [1, 2]],
  ['第 {0}/4 步（{1}）：{2}　原文：{3}', [1, 2]],
  ['该充电了；{0}', [0]],
  ['该充电了。{0}', [0]],
  ['{0}要是数字（收到 {1}）', [0]],
  ['{0}要是整数（收到 {1}）', [0]],
  ['{0}要在 {1}–{2} 之间（收到 {3}）', [0]],
  ['连续 {0} 秒低于 {1} V；先停下、坐下，准备充电。{2}', [2]],
  ['电量约 {0}%{1}', [1]],
  ['现在：{0} V（{1}）', [1]],
  ['主程序报的电池电压（{0}，{1}）：{2} V（{3}）→ 每芯 {4} V → 约 {5}%', [0, 1, 3]],
  ['最近 5 分钟最轻松的那会儿（{0}，{1}）：{2} V（15 颗去掉最高最低各 3 颗的平均，{3}）→ 每芯 {4} V → 约 {5}%', [0, 1, 3]],
  ['最近 5 分钟一直没停下来：按走路时的电压 {0} V（{1}）粗估约 {2}%。走路会把电压拉低，所以偏低；停下站一会儿（30 秒）就会按站着的电压重估', [1]],
  ['{0} 颗电压：最低 {1} V（{2}）· 最高 {3} V（{4}）', [2, 4]],
  ['确定标成已完成？{0}', [0]],
  ['确定跳过？{0}', [0]],
  ['这一步现在读不到（{0}）：Studio 核对不了，就按你说的算', [0]],
  ['有新改动还没写进主程序：{0}', [0]],
  ['还没真按一次 Select 测过（现在测不了：{0}）。只用网页的话：空格就是急停，跟顶上红按钮同一条路，不用测；可以跳过这步', [0]],
  ['还没真按一次 Select 测过（现在测不了：{0}）', [0]],
  ['测过，但现在急停不管用：{0}', [0]],
  ['现在测不了：{0} 这一条没通过（{1}）', [0, 1]],
  ['手柄连着：{0}', [0]],
  ['主程序在跑（运动模式）：{0}', [0]],
  ['padd 在跑（它把手柄的键转给主程序）：{0}', [0]],
  ['没开 UDP 手柄（netpad）：{0}', [0]],
  ['padd 打开了这个手柄（读得到按键）：{0}', [0]],
]);
// 后端 studio/*.py 拼句子时夹进去的中文参数（模式名、姿势名、键名、技能名、步骤名，或者另一句完整的提示）。
// 由后端 f-string 逐条扫出来：参数来自 *_CN 表、label / does / why / reason / text 这类字段的才列在这里；
// 用户自己起的名字（动作名、组合动作名、姿态名、WiFi 名）、文件名、设备名、数字和异常原文不翻。
for (const [key, indexes] of [
  ["IMU 按默认装法写（{0}：{1}）：第 2 步标了已完成 / 跳过，主程序里方向没确认、IMU 页也没校过", [0]],
  ["IMU 方向是导入的（{0}），写的时候用这份", [0]],
  ["IMU 方向这次没算「核对过」：{0}", [0]],
  ["IMU 校准没过：{0}（要补做：{1}）", [0, 1]],
  ["IMU 粗校采到「{0}」{1} 个读数", [0]],
  ["IMU 粗校验证没通过：{0}", [0]],
  ["IMU 芯片换过了（现在用 {0}，记下来的是 {1}）：重校一次", [0]],
  ["IMU 页校过了（{0}），写的时候用这份新方向", [0]],
  ["SSH 密码登录{0}了（{1}）", [0]],
  ["SSH 密码登录没{0}：{1}", [0, 1]],
  ["Studio 判这一步时出错：{0}", [0]],
  ["configd 读不到，按键也读不到（{0}）", [0]],
  ["motion_enabled = true 时正在用的 {0} IMU 方向要 verified", [0]],
  ["padd 拒绝了订阅：{0}", [0]],
  ["{0} 做到目标的", [0]],
  ["{0} 已识别，可继续选择下一项", [0]],
  ["{0} 当了修饰键，它自己的功能只能是按一下就做的（「{1}」要按住）", [0, 1]],
  ["{0} 当前用于「{1}」，请确认替换后再修改", [1]],
  ["{0} 是语音键（duck-echo 按一下开 / 关听你说话），不能再放别的", [0]],
  ["{0} 是锁定的键（Start 进出模型接管、Select 卸力 / 关机），不能设置", [0]],
  ["{0} 测过，现在核对不了：{1}", [1]],
  ["{0} 的{1}要在 {2}–{3} 之间", [0, 1]],
  ["{0} 的「反向」要是开 / 关", [0]],
  ["{0} 的安装方向四元数不是单位长度（误差要 ≤ 1e-6，现在是 {1}）", [0]],
  ["{0} 的用途不对", [0]],
  ["{0} 的设置认不出来", [0]],
  ["{0} 秒里 padd 旁路没出现 attached（{1}：{2}）", [2]],
  ["{0} 要是 [w, x, y, z] 四个有限数", [0]],
  ["{0} 要是 ±1000 以内的数（厘米）", [0]],
  ["{0} 锁定了，不能当修饰键", [0]],
  ["{0}。主程序现在被旗挡着起不来：处理好以后再点「连接」接管、用完点交还；或者重启鸭子", [0]],
  ["{0}以后{1}改过了：{2}", [0, 1, 2]],
  ["{0}和{1}的方向对不上（差了 {2}°，应该正好相反）：是不是两次往同一边倾了？", [0, 1]],
  ["{0}接管了遥控（原来是 {1}）", [0]],
  ["{0}最多 {1} 个字、不能有换行", [0]],
  ["{0}没成：{1}", [0, 1]],
  ["{0}的后台任务出错", [0]],
  ["{0}的摇杆 {1} 秒没有新的一帧（页面卡住了？）：{2}", [0, 2]],
  ["{0}离开了手柄区：{1}", [0, 1]],
  ["{0}算不出来", [0]],
  ["{0}脚蹬得短：每步{1} {2} mm，另一只 {3} mm", [0, 1]],
  ["{0}要在 {1}–{2} 之间", [0]],
  ["{0}要是数字", [0]],
  ["{0}超时了（{1}）", [0]],
  ["{0}（走路体检）", [0]],
  ["{0}，但没法按默认装法写：{1}", [0, 1]],
  ["{0}，没抓到蓝牙和手柄日志（{1}），Studio 这边知道的已存：{2}", [0, 1, 2]],
  ["{0}，蓝牙和手柄日志已存：{1}", [0, 1]],
  ["{0}：IMU 按默认装法写（{1}：{2}）。装得不一样的，站起来会往一边倒——写完以后在 IMU 页站着校一次，再写一次主程序", [0, 1]],
  ["{0}：netpad 没核对。开着的话蓝牙手柄和它的急停都不管用", [0]],
  ["{0}：{1} 没有设成修饰键", [0, 1]],
  ["{0}：{1}（忘掉：sudo robotctl pad forget {2}）", [0, 1]],
  ["{0}：修饰键不能和自己组合", [0]],
  ["{0}：读上着力的舵机的 P/D/限力出错：{1}: {2}", [0]],
  ["{0}；能站不能走，看总览下面「运行和调参」", [0]],
  ["「{0}」倾了 {1}°，太多了（最多 {2}°）：脚会滑，读数也不稳", [0]],
  ["「{0}」倾到位以后没停住（停住的读数只有 {1} 个）：倾到位停 1 秒", [0]],
  ["「{0}」倾的方向算不出来：重做这一步", [0]],
  ["「{0}」做的时候姿态偏了（重力 z={1}，主程序摔倒判断={2}）：只记下，没有叫停", [0]],
  ["「{0}」只倾了 {1}°，至少要 {2}°", [0]],
  ["「{0}」已经装在鸭子上，改舵机 P 要重新登记：先卸力再改（{1}）", [0]],
  ["「{0}」放在了两个键上（{1} 和 {2}）", [0]],
  ["「{0}」斜了 {1}°（应该正{2}方）：照 3D 上箭头指的方向倾，手别拧", [0, 2]],
  ["「{0}」没有读数", [0]],
  ["「我量了电池电压」：{0}（还没存，等确认）", [0]],
  ["上力前写 P/D/限力出错：{0}；这几颗不上力 {1}", [0]],
  ["上手清单{0}没记：{1}", [0, 1]],
  ["上手清单：{0} {1}（{2}）", [0, 1, 2]],
  ["上手清单：{0}的{1}标的时候读不到指纹，现在读到了、绑上", [1]],
  ["上手清单：已核对并沿用 15 颗舵机原有的中位（{0}）", [0]],
  ["上手清单：记下 IMU 核对（差 {0}°，{1}近）", [1]],
  ["上着力，软硬是 {0}，就地改成主程序的（{1}）没成", [0]],
  ["不认识的一步：{0}（只能是 {1}）", [1]],
  ["不认识的键：{0}", [0]],
  ["两个摇杆轴都管「{0}」", [0]],
  ["两只脚{0}差不多（左 {1} mm、右 {2} mm）", [0]],
  ["两只脚撑地时身体都没怎么往撑地那边压（左撑 {0}、右撑 {1}）", [0, 1]],
  ["主程序{0}，这时不报温度", [0]],
  ["主程序不给实时数据：{0}（标定模式下录不了，要在运动模式）", [0]],
  ["主程序收下了，但没真的执行：{0}", [0]],
  ["主程序没接受：{0}", [0]],
  ["主程序没认到「{0}」：卡上 {1}/ 缺 {2}.json。到「设置 → 配套驱动更新」装新版配套驱动（control.69），会一起装上情绪文件", [0, 2]],
  ["主程序没起来：{0}", [0]],
  ["主程序没通过验证：{0}", [0]],
  ["主程序里的 IMU 方向已经确认过（{0}）", [0]],
  ["主程序验证回包后，标定没读回确认：{0}", [0]],
  ["之前{0}，但现在主程序明说这一步不行：{1}不管用", [0, 1]],
  ["之前{0}；测出了问题以后{1}不算了", [0, 1]],
  ["交还主程序：{0}", [0]],
  ["偏移方向由这次校准推出：读数 = 原始 {0} 偏移", [0]],
  ["偏移符号探针：#{0} 偏移 +1 → 读数 {1}→{2}，即「读数 = 原始 {3} 偏移」", [3]],
  ["允许合唱：{0}", [0]],
  ["先在上面设网页登录密码，再{0}：不然连上热点的人都能打开网页、顺手把 SSH 打开", [0]],
  ["关热点没成：{0}", [0]],
  ["写 P/D/限力时总线出错（{0}）", [0]],
  ["写进主程序没开始：{0}", [0]],
  ["写进主程序没成：{0}", [0]],
  ["出厂动作「{0}」已放进动作库（还没装到鸭子上）", [0]],
  ["出厂动作「{0}」没放进动作库：{1}", [0]],
  ["出厂动作「{0}」读不出来，旧记录这次不补：{1}", [0]],
  ["出厂动作「{0}」还在动作库里：没登记的话，鸭子卸力停在运动模式时自动装上一次", [0]],
  ["初次 IMU 校准会话读不回：{0}", [0]],
  ["动作「{0}」出错", [0]],
  ["动作「{0}」已放进动作库（还没装到鸭子上）", [0]],
  ["动作「{0}」没放进动作库：{1}", [0]],
  ["动作叫停：{0}（{1}）", [0]],
  ["动作库里有 {0} 条「{1}」的同一个模型，不自动装，需要的话在动作页手动「装上」", [1]],
  ["去官方姿势「{0}」（{1} 秒，{2}）", [0, 2]],
  ["叫一声：{0}", [0]],
  ["后端已经退出了{0}", [0]],
  ["后端已经退出了{0}（{1}）：先回到走路，再按一次", [0, 1]],
  ["坐站执行结果未知（{0}）：已取消后续动作，不会重试切换", [0]],
  ["已经是{0}了", [0]],
  ["开始做动作「{0}」（{1}）", [1]],
  ["开机没扫到{0}，{1}服务已停、开机不启动", [0, 1]],
  ["当前主程序不支持{0}", [0]],
  ["忘掉手柄 {0}：{1}（经 {2}）", [1]],
  ["急停测试没通过：{0}", [0]],
  ["手柄从 padd 那边断开了：{0}", [0]],
  ["手柄开关：{0}", [0]],
  ["手柄开关：{0} → {1}", [0, 1]],
  ["手柄按键绑定：{0}", [0]],
  ["手柄按键绑定：{0} → {1}", [0]],
  ["手柄断开了（连了 {0}）", [0]],
  ["手柄还连着，但手柄服务 padd 掉了 {0}（{1}）", [0]],
  ["手柄配对没成功（{0}）", [0]],
  ["手柄配对没成功：{0}", [0]],
  ["打开舵机总线：{0}", [0]],
  ["扭矩原来{0}", [0]],
  ["按住 3 秒：切到{0}", [0]],
  ["撑地时身体两边都压过去了（左撑 {0}、右撑 {1}）", [0, 1]],
  ["文件里是「{0}」的方向，这只鸭子现在用的是「{1}」：不能导入", [0, 1]],
  ["新方向离最近的标准装法（{0}）也差 {1}°：模块是斜着装的？", [0]],
  ["方向对不上：指令是「{0}」，标的是「{1}」", [0, 1]],
  ["暂时无法读取{0}状态，请稍后重试或查看日志", [0]],
  ["有关节转不到站姿（{0}）：多半是方向反了或者被卡住，已经卸力。去舵机页核对方向", [0]],
  ["标定模式站姿使能没成：{0}", [0]],
  ["模式对不上：后端现在是「{0}」", [0]],
  ["正在做「{0}」（{1}）：等它做完或者先松开", [0]],
  ["正在做「{0}」（也在动嘴）：等它做完", [0]],
  ["正在做「{0}」（也在动嘴）：等它做完或者先松开", [0]],
  ["正在做「{0}」（也在动头）：等它做完或者先松开", [0]],
  ["正在录「{0}」：先点结束", [0]],
  ["没扫到{0}，服务也没关掉", [0]],
  ["没扫到{0}，服务也没关掉（{1}）", [0]],
  ["没站起来：{0}", [0]],
  ["点了打开，没扫到{0}：服务停着，下次开机再扫", [0]],
  ["状态刚变了，再按一次（现在按 Start 会「{0}」）", [0]],
  ["状态刚变了，再按住一次（现在会{0}）", [0]],
  ["现在{0}，坐不了", [0]],
  ["现在{0}：先站起来、点「开始走」", [0]],
  ["现在不能遥控：{0}", [0]],
  ["目标写 {0} 读回 {1}，没开扭矩", [1]],
  ["看手柄的后台线程出错了（{0}），刷新手柄页会重来", [0]],
  ["策略停了（现在{0}）", [0]],
  ["管理员密码已{0}（{1}）", [0]],
  ["粗校算出来：{0}", [0]],
  ["组合键 {0} 只能放按一下就做的功能（「{1}」要按住）", [1]],
  ["组合键只能是「修饰键+键」：{0}", [0]],
  ["给「{0}」设了舵机 P {1}，这个主程序（{2}）不认；先把 P 改回「跟走路一样」，或装新版配套驱动（control.69）", [0]],
  ["网页手柄 Start → {0}", [0]],
  ["网页手柄 Start → {0}（{1}）", [0, 1]],
  ["网页手柄 Start：不能按（{0}）", [0]],
  ["网页手柄 Start：页面以为是「{0}」，后端判的是「{1}」，没发", [0, 1]],
  ["网页手柄 {0} → {1}", [0, 1]],
  ["网页手柄 {0} → {1}（{2}）", [0, 1, 2]],
  ["网页手柄 {0} 停了：{1}", [0, 1]],
  ["网页手柄 {0} 按下（{1}）", [0, 1]],
  ["网页手柄 {0} 松开了", [0]],
  ["网页手柄 {0}：不能按（{1}）", [0, 1]],
  ["网页手柄 十字上（按住 3 秒）→ 切到{0}", [0]],
  ["网页手柄 十字上：不能切（{0}）", [0]],
  ["网页手柄 十字右：不能按（{0}）", [0]],
  ["网页遥控开始开（{0}，robot.move）", [0]],
  ["网页遥控换人：{0}（原来的 {1} {2} 秒没动静，已自动松开）", [0]],
  ["网页遥控松开了（{0}）", [0]],
  ["被 {0} 接管了", [0]],
  ["要模型接管、鸭子站着不动才能点（现在：{0}）", [0]],
  ["识别没跑起来：{0}", [0]],
  ["语音蓝牙{0}成功（{1}用时 {2} 秒）", [0, 1]],
  ["语音蓝牙{0}没成功（{1}用时 {2} 秒）：{3}", [0, 1]],
  ["语音蓝牙：搜索中选中耳机 {0}，已停止搜索，接着{1}", [1]],
  ["读不了手柄服务的按键设置回执（{0}）", [0]],
  ["读不出它现在的姿势（{0}）", [0]],
  ["读不到手柄按键（padd 旁路）：{0}", [0]],
  ["读不到走路模型（{0}）：P 按主程序的默认 5，D0、限力 1000", [0]],
  ["读取{0}状态失败", [0]],
  ["走路体检：「{0}」没存：{1}", [0, 1]],
  ["走路体检：存了「{0}」{1} 秒、{2} 帧", [0]],
  ["走路体检：开始录「{0}」", [0]],
  ["走路体检：按固定指令走「{0}」{1}%、保持 {2} 秒（{3}）", [0]],
  ["走路体检：按固定指令走中途停了：{0}", [0]],
  ["走路槽加载失败：{0}", [0]],
  ["这个输入已用于 {0}，请先重录或清除原绑定", [0]],
  ["这只鸭子没有「{0}」", [0]],
  ["随软件带的动作「{0}」已自动装上（动作名 {1}）", [0]],
  ["页面 {0} 秒没报还在{1}", [1]],
  ["页面断了（{0}）：网页遥控松开、发一次「停」", [0]],
  ["鸭子上登记着「{0}」，但动作库里找不到它的包，没改", [0]],
  ["鸭子不在模型接管的状态了（现在：{0}）", [0]],
  ["（后来那次{0}）", [0]],
  ["（现在测不了：{0}）", [0]],
  ["，没成：{0}", [0]],
]) embeddedMessages.set(key, [...new Set([...(embeddedMessages.get(key) || []), ...indexes])].sort());
// Only these backend fields are lists of checklist items, controls or joints.
// The final ellipsis means the board sent a shortened list.
const messageLists = new Map([
  ['先完成必需项：{0}', 0],
  ['要写成 +1 的有 {0}：核对一下方向对不对（舵机页设过的用舵机页的，其余沿用主程序文件里的）', 0],
  ['要写成 +1 的有 {0}：核对一下方向对不对（舵机页没改过方向，沿用主程序文件里的）', 0],
  ['舵机页改过方向的会写进去：{0}；其余沿用主程序文件里的', 0],
  ['还差{0}：{1}', 0],
  ['{0} 读数没更新', 0],
  ['主程序说 {0} 颗还没标：{1}', 1],
  ['主程序文件里 {0} 颗没标：{1}', 1],
  ['还有 {0} 颗没在一键中位校过：{1}', 1],
]);
function translateList(value) {
  const suffix = value.endsWith('…') ? '…' : '';
  return value.slice(0, value.length - suffix.length).split('、').map(item => {
    const direction = item.match(/ → [−+]1$/)?.[0] || '';
    return t(item.slice(0, item.length - direction.length)) + direction;
  }).join(', ') + suffix;
}
const escapeRegex = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const patternCache = new Map();
function patternsOf(code, catalog) {
  if (patternCache.has(code)) return patternCache.get(code);
  const list = Object.keys(catalog).filter(key => /\{\d+\}/.test(key)).map(key => {
    const indexes = [...key.matchAll(/\{(\d+)\}/g)].map(match => Number(match[1]));
    const parts = key.split(/\{\d+\}/);
    // The command can contain an SSID with parentheses. Match the final client suffix.
    const capture = key.startsWith('→ ') ? '([\\s\\S]*)' : '([\\s\\S]*?)';
    return { key, prefix: parts[0], regex: new RegExp('^' + parts.map(escapeRegex).join(capture) + '$'), indexes };
  }).sort((a, b) => b.prefix.length - a.prefix.length || b.key.length - a.key.length);
  patternCache.set(code, list);
  return list;
}
const messageCache = new Map();
function legacyMessage(source, catalog) {
  if (source.length > 4096 || (!/[\u3400-\u9fff]/u.test(source) && !source.startsWith('bus transaction failed:'))) return source;
  if (messageCache.has(source)) return messageCache.get(source);
  let result = source;
  for (const pattern of patternsOf(locale, catalog)) {
    if (!Object.hasOwn(catalog, pattern.key)) continue;
    if (!source.startsWith(pattern.prefix)) continue;
    const match = pattern.regex.exec(source);
    if (!match) continue;
    const args = {};
    const embedded = embeddedMessages.get(pattern.key);
    pattern.indexes.forEach((index, i) => {
      const value = match[i + 1];
      args[index] = messageLists.get(pattern.key) === index ? translateList(value)
        : embedded?.includes(index) ? t(value) : value;
    });
    result = catalog[pattern.key].replace(/\{(\d+)\}/g, (all, index) => args[index] ?? all);
    break;
  }
  if (messageCache.size >= 256) messageCache.delete(messageCache.keys().next().value);
  messageCache.set(source, result);
  return result;
}
export function setLocale(next) {
  if (!Object.hasOwn(locales, next)) throw new RangeError(`Unsupported locale: ${next}`);
  locale = next;
  messageCache.clear();
  try { globalThis.localStorage?.setItem(storageKey, next); } catch { /* selection still works this session */ }
  if (globalThis.document) document.documentElement.lang = next;
}
// Only text explicitly marked by the caller is translated. Never walk the DOM,
// modify server payloads, or translate arbitrary props (SSID, passwords, IDs).
export function t(source, ...values) {
  if (Array.isArray(source) && Object.hasOwn(source, 'raw')) {
    source = source.reduce((out, part, index) => out + part + (index < values.length ? `{${index}}` : ''), '');
  }
  if (typeof source !== 'string') return source;
  const key = source.trim();
  const catalog = catalogs[locale];
  const target = catalog ? (Object.hasOwn(catalog, key) ? catalog[key] : values.length ? key : legacyMessage(key, catalog)) : key;
  const translated = source.slice(0, source.indexOf(key)) + target + source.slice(source.indexOf(key) + key.length);
  return values.length ? translated.replace(/\{(\d+)\}/g, (all, index) => index < values.length ? String(values[index]) : all) : translated;
}
if (globalThis.document) document.documentElement.lang = locale;
// 选了英文 / 俄文：先把词典下好再让页面模块开始渲染（顶层 await 只在这时发生，中文不等）。
// 词典下载失败就退回中文显示，不让整个页面打不开。
if (locale !== 'zh-CN') {
  try { await loadCatalog(locale); } catch { /* fall back to the Chinese source text */ }
}
