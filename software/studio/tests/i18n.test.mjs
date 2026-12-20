import test from 'node:test';
import assert from 'node:assert/strict';
import { t, translatedNames, getLocale, setLocale, detectLocale, suggestLocale, loadCatalog, storageKey } from '../web/i18n/core.js';
import { html } from '../web/i18n/ui.js';
import ru from '../web/i18n/ru.js';
import en from '../web/i18n/en.js';

test('Chinese is the default until the user picks a language', () => {
  assert.equal(getLocale(), 'zh-CN');
  assert.equal(detectLocale(null), 'zh-CN');
  assert.equal(detectLocale({getItem:key=>key===storageKey?'zh-CN':null}), 'zh-CN');
  assert.equal(detectLocale({getItem:()=>{throw Error('blocked');}}), 'zh-CN');
  assert.equal(detectLocale({getItem:()=>'__proto__'}), 'zh-CN');
  assert.equal(detectLocale({getItem:()=> 'en'}), 'en');
  assert.equal(detectLocale({getItem:()=> 'ru'}), 'ru');
  assert.throws(()=>setLocale('xx'), RangeError);
});
test('an English or Russian browser only gets a prompt, never an automatic switch', () => {
  assert.equal(suggestLocale(null, ['en-US']), 'en');
  assert.equal(suggestLocale(null, ['en-GB', 'ru-RU']), 'en');
  assert.equal(suggestLocale(null, ['ru-BY', 'en-US']), 'ru');
  assert.equal(suggestLocale(null, ['de-DE', 'ru']), 'ru');
  // Chinese browsers often list English after Chinese: no prompt.
  assert.equal(suggestLocale(null, ['zh-CN', 'zh', 'en']), null);
  assert.equal(suggestLocale(null, ['zh-TW', 'en-US']), null);
  assert.equal(suggestLocale(null, ['de-DE']), null);
  assert.equal(suggestLocale(null, []), null);
  // Once the user has chosen (including "keep Chinese"), never ask again.
  assert.equal(suggestLocale({getItem:()=> 'zh-CN'}, ['en-US']), null);
  assert.equal(suggestLocale({getItem:()=> 'en'}, ['ru-RU']), null);
  assert.equal(suggestLocale({getItem:()=>{throw Error('blocked');}}, ['en-US']), 'en');
  assert.equal(suggestLocale(null, ['en-US'], '?lang=zh-CN'), null);
});
test('saved pose shortcuts work before either optional catalog has loaded', () => {
  for (const name of ['缩起来', '站姿']) {
    assert.deepEqual(new Set(translatedNames(name)), new Set([name, en[name], ru[name]]));
  }
});

test('catalogs load on demand only', async () => {
  await loadCatalog('zh-CN');
  setLocale('ru');
  assert.equal(t('设置'), '设置', 'before the catalog arrives the Chinese source is shown');
  setLocale('zh-CN');
  await loadCatalog('ru');
  await loadCatalog('en');
});
test('catalog preserves every interpolation and source fallback', () => {
  assert.deepEqual(Object.keys(en).sort(), Object.keys(ru).sort());
  for (const [source, target] of [...Object.entries(ru), ...Object.entries(en)]) {
    assert.ok(target.trim(), source);
    assert.deepEqual([...source.matchAll(/\{\d+\}/g)].map(x=>x[0]).sort(), [...target.matchAll(/\{\d+\}/g)].map(x=>x[0]).sort(), source);
  }
  setLocale('ru');
  assert.equal(t('设置'), 'Настройки');
  assert.equal(t('  设置\n'), '  Настройки\n');
  assert.equal(t('new unknown message'), 'new unknown message');
  assert.equal(t('未知的新消息'), '未知的新消息');
  assert.equal(t(null), null);
  assert.equal(t`危险：${'test'}\n确定把 ${10} 的寄存器 ${31} 写成 ${2048}？`, 'Опасно: test\nЗаписать 2048 в регистр 31 привода 10?');
  setLocale('zh-CN');
  assert.equal(t`ID ${10} 已经有舵机在用，会撞号`, 'ID 10 已经有舵机在用，会撞号');
});

test('English text, interpolation, fallback and server-message caches stay language-specific', () => {
  const source='ID 10 已经有舵机在用，会撞号';
  setLocale('en');
  assert.equal(t('设置'), 'Settings');
  assert.equal(t('  设置\n'), '  Settings\n');
  assert.equal(t('未知的新消息'), '未知的新消息');
  assert.equal(t`危险：${'test'}\n确定把 ${10} 的寄存器 ${31} 写成 ${2048}？`, 'Danger: test\nWrite 2048 to register 31 of servo 10?');
  assert.equal(t(source), 'ID 10 is already used by a servo; this would cause an ID conflict');
  assert.equal(t('删除「设置」？'), 'Delete “设置”?');
  setLocale('ru');
  assert.equal(t(source), 'ID 10 уже занят приводом, возникнет конфликт');
  setLocale('en');
  assert.equal(t(source), 'ID 10 is already used by a servo; this would cause an ID conflict');
  const saved=en['设置'];
  try { delete en['设置']; assert.equal(t('设置'), '设置'); }
  finally { en['设置']=saved; setLocale('zh-CN'); }
});
test('static HTM text and accessibility labels translate, user data and handlers do not', () => {
  const ssid='设置', password='关闭', userText='<img src=x onerror=alert(1)>', onClick=()=>{};
  const view=()=>html`<button title="重新连接" aria-label="设置" value=${password} data-ssid=${ssid} onClick=${onClick}>设置 ${ssid} ${userText}</button>`;
  setLocale('ru');
  const ruNode=view();
  assert.equal(ruNode.props.title,'Подключиться снова');
  assert.equal(ruNode.props['aria-label'],'Настройки');
  assert.equal(ruNode.props.value,password);
  assert.equal(ruNode.props['data-ssid'],ssid);
  assert.equal(ruNode.props.onClick,onClick);
  assert.ok(ruNode.props.children.includes(ssid));
  assert.ok(ruNode.props.children.includes(userText));
  assert.ok(ruNode.props.children.some(x=>x==='Настройки'));
  setLocale('zh-CN');
  assert.equal(view().props.title,'重新连接');
  setLocale('ru');
  assert.equal(view().props.title,'Подключиться снова');
  assert.equal(getLocale(),'ru');
  setLocale('en');
  const enNode=view();
  assert.equal(enNode.props.title,'Reconnect');
  assert.equal(enNode.props['aria-label'],'Settings');
  assert.equal(enNode.props.value,password);
  assert.equal(enNode.props['data-ssid'],ssid);
  assert.equal(enNode.props.onClick,onClick);
  assert.ok(enNode.props.children.includes(ssid));
  assert.ok(enNode.props.children.includes(userText));
  assert.ok(enNode.props.children.includes('Settings'));
  setLocale('zh-CN');
});
test('legacy server messages preserve inserted values and do not mutate payloads', () => {
  setLocale('ru');
  const payload={reason:'ID 10 已经有舵机在用，会撞号',name:'设置',op:'stand'};
  const original=JSON.stringify(payload);
  assert.equal(t(payload.reason),'ID 10 уже занят приводом, возникнет конфликт');
  assert.equal(t('删除「设置」？'),'Удалить «设置»?');
  assert.equal(JSON.stringify(payload),original);
  setLocale('zh-CN');
});

test('emergency stop checks explain why robotd is unavailable and preserve the mode name', () => {
  const reasons = [
    '在调舵机：主程序按计划停着', '主程序 robotd 没在跑', 'Studio 没收到主程序的回读',
    '读不到主程序的状态', '主程序还在启动', '调试模式：Select 不经过主程序',
  ];
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    for (const reason of reasons) assert.doesNotMatch(t(reason), /\p{Script=Han}/u);
    assert.match(t('调试模式：Select 不经过主程序'), /Select/);
    assert.match(t('主程序在 idle 模式'), /idle/);
    assert.doesNotMatch(t('主程序在 idle 模式'), /\p{Script=Han}/u);
  }
  setLocale('zh-CN');
  for (const reason of reasons) assert.equal(t(reason), reason);
});

test('catalog punctuation is text rather than HTM markup', () => {
  setLocale('ru');
  const saved=ru['设置'];
  try {
    ru['设置']='" onClick="bad"><img src=x>';
    const node=html`<span title="设置">设置</span>`;
    assert.equal(node.type,'span');
    assert.equal(node.props.title,ru['设置']);
    assert.equal(node.props.children,ru['设置']);
    assert.equal(node.props.onClick,undefined);
  } finally { ru['设置']=saved; setLocale('zh-CN'); }
});

test('onboarding translates nested checks without interpreting names as messages', () => {
  const sources = [
    '还没真按一次 Select 测过（现在测不了：手柄连着：还没配手柄）。只用网页的话：空格就是急停，跟顶上红按钮同一条路，不用测；可以跳过这步',
    '还没真按一次 Select 测过（现在测不了：主程序在跑（运动模式）：主程序在 idle 模式）',
    '测过，但现在急停不管用：padd 在跑（它把手柄的键转给主程序）：padd 现在是 inactive',
    '现在测不了：手柄连着 这一条没通过（配过的手柄都没开）',
  ];
  try {
    for (const locale of ['ru', 'en']) {
      setLocale(locale);
      for (const source of sources) assert.doesNotMatch(t(source), /\p{Script=Han}/u);
      assert.match(t(sources[0]), /Select/);
      assert.match(t(sources[1]), /idle/);
      assert.match(t(sources[2]), /inactive/);
      assert.ok(t('删除「手柄连着：还没配手柄」？').includes('手柄连着：还没配手柄'));
    }
  } finally { setLocale('zh-CN'); }
  for (const source of sources) assert.equal(t(source), source);
});

test('both catalogs cover system messages and keep hardware parameters intact', () => {
  const messages = [
    ['ToF 服务未在线：[Errno 2] No such file or directory', '[Errno 2]'],
    ['语音蓝牙操作未完成：org.bluez.Error.Failed', 'org.bluez.Error.Failed'],
    ['Studio 0.1.0-dev 启动 · Python 3.13.7 · duck-demo', 'duck-demo'],
    ['电量估算起步：走路中 7.54 V（负载电压，偏低） → 约 41%', '41%'],
    ['页面连上（手机 192.0.2.12，现在 2 个）', '192.0.2.12'],
    ['现在的配套驱动（control.43）上东张西望一直开着、关不掉：在「设置 → 配套驱动」装新版（control.69）后默认关', 'control.43'],
  ];
  try {
    for (const locale of ['ru', 'en']) {
      setLocale(locale);
      for (const [source, detail] of messages) {
        assert.doesNotMatch(t(source), /\p{Script=Han}/u);
        assert.ok(t(source).includes(detail), source);
      }
    }
  } finally { setLocale('zh-CN'); }
});

test('maintenance and battery messages localize nested labels but preserve filenames and readings', () => {
  const examples = [
    ['维护操作失败，请检查备份格式或服务日志', 'журнал службы', 'service log'],
    ['2s 锂电（NP-F550 等）', 'аккумулятор 2S', '2S Li-ion battery'],
    ['台架电源，不算电量', 'заряд не рассчитывается', 'no charge estimate'],
    ['主程序报的电池电压（站着 / 坐着，2 分钟前）：7.62 V（校准 +0.10 V）→ 每芯 3.81 V → 约 60%', '2 мин назад', '2 min ago'],
    ['负载电压线要在 6.6–7.4 之间（收到 7.8）', '7.8', '7.8'],
    ['连续 30 秒低于 6.9 V；先停下、坐下，准备充电。主程序配置里开着「没电自动坐下关机」：10 秒平均降到 6.6 V 它会坐下关机', 'к зарядке', 'charge the battery'],
  ];
  try {
    for (const locale of ['ru', 'en', 'zh-CN']) {
      setLocale(locale);
      for (const [source, russian, english] of examples) {
        const text = t(source);
        if (locale === 'zh-CN') assert.equal(text, source);
        else {
          assert.doesNotMatch(text, /\p{Script=Han}/u);
          assert.ok(text.includes(locale === 'ru' ? russian : english), text);
        }
      }
      assert.ok(t('备份校验失败：config/设置.toml').includes('config/设置.toml'));
    }
  } finally { setLocale('zh-CN'); }
});

test('startup, servo and IMU messages render on the checklist and in the header', async () => {
  const { startupStageCopy } = await import('../web/startup-status.js');
  const start = '主程序还在启动，只能关电源';
  const checks = '还差主程序模式、舵机零位、IMU 方向：标定模式，等待总线设备响应';
  const raw = 'bus transaction failed: torque readback at register 40: bus transaction failed: Feetech Sync Read timeout; missing IDs [10, 21]; rx_bytes=0';
  const messages = [
    start, checks, checks + '（phase=waiting_for_bus）：' + raw,
    '第 2/4 步（舵机总线和 IMU）：' + raw + '　原文：' + raw,
    '标定模式，等待 IMU 数据（来源：bno08x）（phase=waiting_for_imu）',
    '主程序说 15 颗还没标：左髋转向、左髋横滚、左髋俯仰、左膝…',
    '还有 15 颗没在一键中位校过：左髋转向、左髋横滚、左髋俯仰、左膝、左踝、脖子…',
    '左髋转向、头俯仰、右髋转向 读数没更新',
    '15 颗都是 −1（舵机页没改过方向，沿用主程序文件里的）',
    '总线 IMU 协议与安装方向标定不匹配：去 IMU 页重新标定，并交给主程序验证',
    '确定标成已完成？主程序说标定没做完：标成已完成鸭子也站不起来',
    '确定跳过？主程序没确认 IMU 方向：跳过了鸭子也站不起来',
    '确定跳过？只用网页的话急停是空格 / 顶上红按钮，以后配了手柄要再测',
    '按了 8 秒还没确认卸力，只能关电源',
    '扶稳鸭子，紧急时关电源',
    '没有确认卸力。扶稳鸭子，紧急时关电源。',
    '舵机可能仍在用力。扶稳鸭子，紧急时关电源。请提供诊断包。',
    'Studio 处理卸力时出错。扶稳鸭子，紧急时关电源。请提供诊断包。',
    '读不到舵机电压：舵机没电（没接电池？）或者主程序没在跑',
    '检查 IMU 模块的接线', '主程序在线', '去看日志页', '舵机页没开着总线',
    '苹果手机、Mac 用这个', 'Windows 电脑用这个：开着代理也能打开',
  ];
  const state = { posture: 'starting', start_wait: { text: '等待总线设备响应' } };
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    for (const source of messages) assert.doesNotMatch(t(source), /\p{Script=Han}/u, source);
    assert.equal(startupStageCopy(state).h, t('等待总线设备响应'));
    assert.match(t(messages[2]), /phase=waiting_for_bus/);
    assert.match(t(messages[2]), /\[10, 21\].*rx_bytes=0/);
    assert.ok(t(messages[3]).endsWith(raw));
    assert.ok(t(messages[5]).endsWith('…'));
    assert.ok(t('等待 IMU 数据（来源：设置）').includes('设置'));
    assert.ok(t('删除「设置」？').includes('设置'));
  }
  setLocale('ru');
  assert.equal(t(start), 'Основная программа ещё запускается. Пока можно только отключить питание.');
  assert.match(t(checks), /Режим основной программы.*Нулевые положения приводов.*Ориентация IMU.*Ожидание ответа устройств на шине/);
  setLocale('zh-CN');
  for (const source of messages) assert.equal(t(source), source);
  assert.equal(startupStageCopy(state).h, state.start_wait.text);
});

test('stock model labels show rounds once and leave user text intact', async () => {
  const { modelLabel } = await import('../web/i18n/model-label.js');
  const walk = '行走＋倒地联合 9600 轮';
  const kick = '左脚踢球 10000 轮 · 无缩放滤波';
  const reason = '读不到这只鸭子有哪些技能（robot.policies 只在运动模式下问）';
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    for (const text of [modelLabel(walk), modelLabel(kick, 10000), t(reason)]) {
      assert.doesNotMatch(text, /\p{Script=Han}/u);
    }
    assert.equal(modelLabel(walk, 9600), modelLabel(walk));
    assert.equal(modelLabel(kick, 10000).match(/10000/g)?.length, 1);
    assert.equal(modelLabel('设置'), '设置');
    assert.equal(modelLabel('行走＋倒地联合 custom'), '行走＋倒地联合 custom');
    assert.match(t(reason), /robot\.policies/);
  }
  setLocale('zh-CN');
  assert.equal(t(reason), reason);
  // Chinese stays exactly as before: the stored name, rounds appended only where the page always did.
  assert.equal(modelLabel(walk), walk);
  assert.equal(modelLabel('行走＋倒地联合', 9600), '行走＋倒地联合 · 9600 轮');
  assert.equal(modelLabel(undefined), undefined);
});

test('headset pairing errors preserve the idle requirement and command name', () => {
  const reason = '请先停止动作并卸力，再搜索或配对语音蓝牙';
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    assert.doesNotMatch(t(reason), /\p{Script=Han}/u);
    assert.match(t(reason), locale === 'ru' ? /снимите усилие/ : /release servo torque/);
    assert.match(t('系统缺少蓝牙命令 bluetoothctl'), /bluetoothctl/);
  }
  setLocale('zh-CN');
  assert.equal(t(reason), reason);
});

test('command logs localize the action, result and client while preserving network names', () => {
  const events = [
    '→ 扫 WiFi', '← 扫 WiFi 成功 · 3017 ms',
    '→ 关热点（手机 10.42.0.202）', '← 开热点 成功 · 3010 ms',
    '→ 忘掉密码不对的 WiFi「GUS」（电脑 10.42.0.3）',
    '← 连 WiFi「GUS」 没成功：密码不对 · 26844 ms',
    '导出诊断包（手机 10.42.0.202）',
    '页面 30 秒没消息且连接未确认，当作断了（手机 10.42.0.202）',
    '← 扫 WiFi 成功 · 47 ms · 没人在看了，停止订阅',
  ];
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    for (const event of events) assert.doesNotMatch(t(event), /\p{Script=Han}/u);
    assert.ok(t(events[5]).includes(t('密码不对')));
    assert.match(t(events[5]), /GUS.*26844/);
    assert.match(t(events[2]), /10\.42\.0\.202/);
    for (const ssid of ['设置', '测试（手机 1）', 'a$&{1}']) {
      assert.ok(t(`→ 连 WiFi「${ssid}」（手机 10.42.0.202）`).includes(ssid));
    }
  }
  setLocale('zh-CN');
  for (const event of events) assert.equal(t(event), event);
});

test('AI, motion and Bluetooth errors include localized reasons', () => {
  const errors = ['API Key 无效或尚未开通', '尚未实际站稳：HOME 未就绪',
    'IMU读数不再更新，转圈已停止', '语音蓝牙操作未完成：蓝牙设备地址不正确',
    '安装组件出错：安装包校验没通过', '连接已更改，请重新读取设置'];
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    for (const message of errors) assert.doesNotMatch(t(message), /\p{Script=Han}/u);
  }
  setLocale('zh-CN');
  for (const message of errors) assert.equal(t(message), message);
});

test('Chinese labels the gamepad backend puts inside its sentences are translated too', () => {
  // pad_drive.py builds these with SKILL_CN / DRIVE_MODE_CN / MODE_CN / POSTURE_CN values.
  const messages = ['这只鸭子没有「前滚翻」', '按住 3 秒：切到轮滑', '已经是轮滑了', '模式对不上：后端现在是「头模式」',
    '正在做「前滚翻」（也在动嘴）：等它做完', '现在不能遥控：读不到主程序的状态', '网页手柄 十字上（按住 3 秒）→ 切到轮滑'];
  try {
    for (const locale of ['ru', 'en']) {
      setLocale(locale);
      for (const message of messages) assert.doesNotMatch(t(message), /\p{Script=Han}/u, message);
      // User-named things stay verbatim.
      assert.ok(t('这只鸭子没有「我的舞」').includes('我的舞'));
    }
  } finally { setLocale('zh-CN'); }
  for (const message of messages) assert.equal(t(message), message);
});

test('IMU calibration localizes chip axes, offsets, notes and confirmation without changing measurements', () => {
  const axes = '芯片 x 朝下，芯片 y 朝左，芯片 z 朝前';
  const reverse = '芯片 x 朝上，芯片 y 朝右，芯片 z 朝后';
  const confirm = offset => `粗校算出来：${axes}${offset}。对照模块实际怎么装的，对得上再写（做反了主程序验不出左右）`;
  const note = '粗校：只用了静止和前倾，左右没验；托着做的，站姿补偿不准。能站以后再站着精校一次';
  const skew = `新方向离最近的标准装法（${axes}）也差 23°：模块是斜着装的？`;
  for (const [locale, normal, inverted] of [
    ['ru', 'оси чипа: X — вниз, Y — влево, Z — вперёд', 'оси чипа: X — вверх, Y — вправо, Z — назад'],
    ['en', 'chip axes: X down, Y left, Z forward', 'chip axes: X up, Y right, Z backward'],
  ]) {
    setLocale(locale);
    assert.equal(t(axes), normal);
    assert.equal(t(reverse), inverted);
    for (const text of [confirm(''), confirm('（再偏 2°）'), skew]) {
      assert.ok(t(text).includes(normal));
      assert.doesNotMatch(t(text), /\p{Script=Han}/u);
    }
    assert.doesNotMatch(t(note), /\p{Script=Han}/u);
    assert.doesNotMatch(t(confirm('')), /°/);
    assert.match(t(confirm('（再偏 2°）')), /2°/);
    assert.match(t(skew), /23°/);
    assert.match(t`（再偏 ${'1.9'}°）`, /1\.9°/);
  }
  setLocale('zh-CN');
  for (const text of [axes, reverse, confirm('（再偏 2°）'), note, skew]) assert.equal(t(text), text);
});

test('commit checklist translates step status, joint directions and IMU module labels', () => {
  const servo = '你标了第 1 步已完成：沿用主程序里每颗舵机原有的中位（方向照舵机页的写）';
  const directions = '舵机页改过方向的会写进去：左膝 → +1、右膝 → −1；其余沿用主程序文件里的';
  const imu = 'IMU 页校过了（总线小板（ID 200）），写的时候用这份新方向';
  const preset = '你跳过了第 2 步：IMU 按默认装法写（总线小板（ID 200）：官方装法）。装得不一样的，站起来会往一边倒——写完以后在 IMU 页站着校一次，再写一次主程序';
  const messages = [servo, servo.replace('你标了第 1 步已完成', '你跳过了第 1 步'), directions, imu, preset,
    '你标了第 2 步已完成，但没法按默认装法写：主程序还没报用的是哪颗 IMU',
    '要写成 +1 的有 左膝、右膝：核对一下方向对不对（舵机页没改过方向，沿用主程序文件里的）',
    '主程序里的 IMU 方向已经确认过（LSM6DSV16X（I²C））', 'IMU 方向是导入的（BNO085（I²C）），写的时候用这份'];
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    for (const message of messages) assert.doesNotMatch(t(message), /\p{Script=Han}/u, message);
    assert.ok(t(servo).startsWith(t('你标了第 1 步已完成')));
    assert.ok(t(directions).includes(t('左膝') + ' → +1, ' + t('右膝') + ' → −1'));
    for (const message of [imu, preset]) assert.ok(t(message).includes(t('总线小板（ID 200）')));
  }
  setLocale('zh-CN');
  for (const message of messages) assert.equal(t(message), message);
});

test('motion prompts translate the reported posture and use the actual button labels', () => {
  const hint = '现在软着：先站起来、点「开始走」';
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    for (const label of ['软着', '站起来', '开始走']) assert.ok(t(hint).includes(t(label)));
    for (const posture of ['软着', '坐着', '站着（保持）', '在站起来']) {
      assert.ok(t(`现在${posture}，坐不了`).includes(t(posture)));
      assert.ok(t(`读不出它现在的姿势（${posture}）`).includes(t(posture)));
    }
  }
  setLocale('zh-CN');
  assert.equal(t(hint), hint);
});

test('Wii Remote legend localizes movement, Start and emergency stop', () => {
  const start = () => html`<dd>站起来 / 开始走</dd>`.props.children;
  const previous = getLocale();
  try {
    for (const [locale, label] of [
      ['ru', 'Встать / Начать ходьбу'],
      ['en', 'Stand up / Start walking'],
      ['zh-CN', '站起来 / 开始走'],
    ]) {
      setLocale(locale);
      assert.equal(start(), label);
      assert.ok(t('Wii 的摇杆轴已固定。请保留默认映射，到「按键设置」调整按键功能。').includes(t('按键设置')));
      for (const key of ['核对手柄和 Select 映射', '手柄身份或映射无法确认，请重新连接并核对 Select', 'Select 映射已改变，请重新测试急停。']) {
        assert.match(t(key), /Select/);
        assert.equal(/\p{Script=Han}/u.test(t(key)), locale === 'zh-CN', key);
      }
      for (const key of ['走路', '转弯', '卸力（急停）']) {
        assert.equal(t(key) === key, locale === 'zh-CN', key);
      }
    }
  } finally {
    setLocale(previous);
  }
});

test('voice commands are not passwords and hardware prompts identify the robot', () => {
  for (const dict of [en, ru]) {
    for (const [key, value] of Object.entries(dict)) {
      if (key.includes('口令')) assert.doesNotMatch(value, /password|парол/i, key);
      if (/开机没扫到摄像头|关机.*排线|排线.*关机|Select：卸力（按住 2 秒坐下关机）/.test(key))
        assert.doesNotMatch(value, /phone|телефон/i, key);
    }
    assert.match(dict['走一小步 · {0}'], /走一小步/);
  }
  assert.match(en['按住对着手机说口令，说完松手就发过去。'], /voice command/);
  assert.match(en['Select：卸力（按住 2 秒坐下关机）'], /2 seconds.*robot/);
});

test('damaged login record explains recovery in the selected language', () => {
  const message = '鸭子上存的密码文件坏了（多半是改密码后马上断电），不是你输错。用 radxa 用户在鸭子上运行 python3 -I run.py set-password 重设（别用 sudo）';
  try {
    for (const code of ['ru', 'en']) {
      setLocale(code);
      assert.doesNotMatch(t(message), /\p{Script=Han}/u);
      assert.match(t(message), /python3 -I run\.py set-password/);
      assert.match(t(message), /radxa/);
    }
  } finally { setLocale('zh-CN'); }
  assert.equal(t(message), message);
});

test('gamepad mapping messages translate status and control names', () => {
  const ended = '映射会话已结束；所有按键松开、摇杆回中后恢复控制';
  const required = '先完成必需项：Select／返回、左摇杆上下';
  const messages = [ended, required, '映射已保存；松开所有键、摇杆回中后恢复控制',
    '已恢复默认映射，请松开所有键并让摇杆回中', '已取消，保留原映射；松开所有键并让摇杆回中',
    '手柄动作输出已暂停；先松开所有按键，摇杆回中', '十字上 已识别，可继续选择下一项',
    '这个输入已用于 A（下），请先重录或清除原绑定'];
  for (const locale of ['ru', 'en']) {
    setLocale(locale);
    for (const message of messages) assert.doesNotMatch(t(message), /\p{Script=Han}/u, message);
    assert.ok(t(required).includes(t('Select／返回') + ', ' + t('左摇杆上下')));
    assert.ok(t(messages[6]).includes(t('十字上')));
    assert.ok(t(messages[7]).includes(t('A（下）')));
  }
  setLocale('zh-CN');
  for (const message of messages) assert.equal(t(message), message);
});
