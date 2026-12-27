# fanduck App（Flutter，安卓）

用手机控制 microduck 复刻版（飞特舵机）的安卓 App：蓝牙找鸭子和配网、看画面、摇杆遥控、动作、语音、标定、软件更新。
功能和接口照本仓库的 [Studio](../studio/)，蓝牙和摇杆的做法参考 [DuckBuddy](https://github.com/jackwuwei/DuckBuddy)。

- 包名：`com.qiact.fanduck`（Dart 包名 `fanduck`）　App 名：fanduck　版本：见 `pubspec.yaml`
- 最低安卓 7.0（API 24），编译 API 37；安装包只带 64 位 ARM 的库

这是社区作品，与 Pollen Robotics 无隶属关系，未获其背书。

感谢 [@Liangjin5437](https://github.com/Liangjin5437) 在 [PR #99](https://github.com/fanhao375/microduck-replica/pull/99) 中贡献安卓客户端、测试和编译文档。开场时小鸭子会画一颗心送给你，设备页也可以直接断开连接。

[下载 1.0.46 安卓安装包](https://github.com/fanhao375/microduck-replica/releases/tag/fanduck-v1.0.46) · [作者提交的 1.0.46 源码](https://github.com/fanhao375/microduck-replica/commit/97404a286df88a4624869d0b65a114095cb5f1de)

<a id="before-use"></a>

## 1.0.46 试用注意事项 / Before use

这是社区提供的独立安卓客户端。安装到手机即可，鸭子的镜像、Studio 网页和配套驱动仍各自更新。请在可信的局域网中使用，Studio 登录和控制连接使用 HTTP 和 WS。

- **切换头部和走路前先松开两个摇杆。** 按住摇杆切换会把旧输入带入新模式，可能发出前进指令。
- **断开、换设备或更新 App 前先确认鸭子停稳。** 先关闭跟随和自主玩法。状态读取失败时，断开提示无法证明鸭子已经停下。已缓存的 APK 仍可能在行走时打开安装界面。
- **建议暂用 Studio 校准 IMU。** 手机保存时可能带入另一份待写方向。若已在手机上计算过方向，保存舵机前请先在 Studio 核对待写内容。
- 本次提供作者原包，证书名称为 Android Debug。正式签名与跨版本覆盖安装仍待验证。请核对包名 `com.qiact.fanduck` 和下列指纹。

Before switching between head and walking modes, release both sticks. Stop follow and autonomous modes and confirm the duck has stopped before disconnecting, switching devices or installing an update. Use Studio for IMU calibration and check pending settings before saving servo changes. Use a trusted local network. The supplied APK carries the author's Android Debug certificate.

| 1.0.46 · arm64-v8a | SHA-256 |
|---|---|
| APK | `37e4235de0359a17e03fa6da4ed634e46b8619cfb8b2657e995cef408d9d13de` |
| 签名证书 / Signing certificate | `8d56a3aa72b47c90352c1ad0c76543914c1d1df7fa61d8e5b243f5cf3a38c4bc` |

## 怎么编

需要 Flutter 3.50.2、JDK 17 和 Android SDK：

```bash
cd software/fanduck-app
flutter pub get
flutter run                          # 插上手机或开着模拟器
flutter build apk --release          # 输出 build/app/outputs/flutter-apk/app-release.apk
```

发布签名的密钥不在仓库里。用环境变量 `QQM_KEY_PROPERTIES` 指到自己的 `key.properties`
（`storeFile`、`storePassword`、`keyAlias`、`keyPassword`）；没有这个文件时自动用 debug 签名，拿源码就能编。

## 发一个新版 App

App 在「我的 › App 更新」里查 `github.com/fanhao375/microduck-replica` 的 Releases。每次发版：

1. `pubspec.yaml` 的版本号两处都加一（如 `1.0.47+48`）。加号后面的不加大，手机不让装。
2. 用**和上一版相同的签名**打包。换了签名，已经装过的手机只能卸载重装。
3. 在 Releases 新建一个：标签 `fanduck-v1.0.47`，只放一个安装包 `fanduck-1.0.47.apk`（名字别用中文，GitHub 会去掉），
   说明写「改了什么」，一行一条，会原样显示在 App 里。
4. **不要勾** Pre-release（App 不认），也**不要勾** Set as the latest release（那个留给鸭子的镜像和软件）。

鸭子只认 `microduck-software-v` 开头的，App 只认 `fanduck-v` 开头的，放在一起不会认错。

## 代码结构

```
lib/
  main.dart                启动：读设置、第一次走开箱，之后直接进首页并自动连上次那只；提示条放哪儿
  robot/                   数据层（只管跟 microduck 说话，不画界面）
    ble_link.dart          蓝牙 btd：扫描、连 GATT、加密读触发配对、20 字节分块写、换行分帧的 JSON-RPC
    media_link.dart        WiFi 视频 mediad：ws://IP:8443 信令、WebRTC 画面、control 数据通道（摇杆 / 指令 / robot.state）
    studio_link.dart       Studio：http://IP:8000，自带 Host/Origin、登录 cookie、X-CSRF、/ws 状态和命令
    drive.dart             摇杆映射（DuckBuddy drive.rs：死区 0.1，最大 0.3 m/s / 1.0 rad/s，站走切换防抖）
    robot.dart             总的数据和动作：连接、记着的几只、换一只、状态、动作、配网、玩法、语音（录音 → /api/asr）、AI（/api/ai）
    errors.dart            错误 → 给人看的一句中文（英文原话只进指令记录）
    app_update.dart        App 自己的更新：查 GitHub 发布页、下载、核对、交给系统安装
    calib_zero.dart        在手机上调舵机零位（舵机会话，servo.*）
    imu_run.dart imu_wizard.dart  在手机上校准 IMU：流程；读数怎么算「停稳了」「歪对了」
    calib_save.dart        把标定存进主程序（calib.op commit），存没存上只看它自己报的
    calib_flow.dart calib_text.dart  上面几样共用的：等它变成什么样、断线、报错换成人话
  ui/                      页面
    home_shell.dart        底栏五页的外框（横屏换成左边一列）
    nav.dart               去哪一页都从这里走：换底栏、停在标定页某一项、设备页、登录、加一只
    ducks.dart             「现在是哪一只」的样子（名字、状态点、标题旁边的小牌子），连它、换一只
    todo.dart              要处理的事：它自己报的换成好懂的话，头像红点、设备页的橙色卡片都从这里拿
    home.dart home_states.dart home_power.dart  遥控页（竖屏、横屏）、提醒条、电源键和卸力 / 关机的确认
    calib_page.dart        标定页：左边一列选，右边换成 总览（setup_list）、舵机（calib_servo）、IMU（calib_imu）、
                           摄像头（me_hw2_cam）、测距（me_hw2_tof）、麦克风（calib_mic）；
                           点进去的三页：调零位（calib_zero）、校准 IMU（calib_imu_run）、保存（calib_save），样子共用 calib_step
    voice_page.dart me_ai.dart  语音：对它说、文字对话、AI 设置
    actions_page.dart func_*.dart  功能：动作、头、声音、情绪、玩法、录一段动作、倒立和跳跃
    me_page.dart           我的：我有哪几只、加一只、忘记、反馈问题、App 更新（app_update）、关于
    duck_page.dart duck_settings.dart  点头像进的设备页（电池、WiFi、手柄、软件更新）和它的「设置」
    pair*.dart net_warn.dart  加一只、连 WiFi、热点、输入 IP；打开 App 那一页；手机和它不在同一个 WiFi 的卡片
    me_*.dart              上面这些页点进去的小页面
    widgets.dart theme.dart  颜色、按钮、卡片、摇杆、确认卡片
    fit_screen.dart        整个界面按屏幕等比缩放（见下面「屏幕自适应」）
assets/                    原型里的 microduck 图片、字体
```

## 哪一页管什么（1.0.34 起）

| 从哪进 | 管什么 |
|---|---|
| 遥控页左上角（头像、名字） | **连着的这一只**：换一只、电池、WiFi、手柄、软件更新、要处理的事；「设置」里是登录密码、走路和站立模型、远程连接、电脑版 |
| 底栏「标定」 | **它身上的零件**：总览（还差几步）、舵机、IMU、摄像头、测距、麦克风 |
| 底栏「我的」 | **我有哪几只**：换过去、加一只、忘记；反馈问题（日志、诊断包、指令记录）、关于 |
| 遥控、语音、功能 | 天天玩的。遥控页上的深蹲、抖一抖、前滚翻都收在「动作 ▾」里，摇杆只分「走路」「头」两档；AI 设置在 语音 › 文字对话；关机只在遥控页右上角的电源键里 |

- **名字**：每只都写 `microduck-3F2A`，后 4 位是蓝牙地址的尾号（`KnownRobot.tail`），一直不变、没连上也有。它的热点名 `Microduck-xxxx` 和主机名
  `duck-xxxx` 是另一组（主板序列号），对不上，所以平时不显示。只用 IP 连过的不知道尾号，写 `microduck` 加 IP；以后用蓝牙连到同一只就并成一条。
- **IP**：名字下面单独一行（`DuckIp` + `Robot.ipLine`）：连着写现在的，没连着写「上次 …」，它开着热点写「10.42.0.1 · 它的热点」，它自己说没连上就写
  「还没连 WiFi」，不知道就不写。地址上那只还没认准是它时，也写「上次 …」。「加一只」里的来自蓝牙广播（`BleAdvert`）。画面上的牌子和小标签只写名字。
- **子页面**：记着两只以上时，最上面那一行写着后 4 位（`SubPage` 自己加的，不能点）；说的不是现在这只的几页写 `who: false`。
- **断开连接**：设备页最上面，名字和 IP 下面，和「叫一声」并排；点了先问一句。`Robot.hangUp()`：先让它停下，三条路都断；还记着它，后台不自己连回去，点「连接」（或重开 App）才连。
- **换一只**：`Robot.use(k)` 先和原来那只断干净（蓝牙、画面、Studio 都断），再连新的；旧连接晚到的回音按 `duckNo` 丢掉。
  屏幕上写着谁，指令就只能到谁那里（`test/switch_duck_test.dart`、`test/which_duck_test.dart` 用几只假鸭子验这件事）。原来那只开着会自己走的玩法时先问一句。
- **认是不是它**：每只的热点地址都是 10.42.0.1，路由器也会把地址换给别的鸭子，所以不能只看地址。登录好的看 Studio 报的主机名；要登录的问
  `/healthz`（带上记着的主机名，是它回 200，不是它回 421，不用登录）。认出来是另一只就断开，不写着甲去指挥乙。它开着自己的热点时蓝牙也报「连着」，那不算连着 WiFi。
- **红色「卸力」** 点了先问一句，只放在会让它动的页面（`SubPage(relax: true)`、标定 / 语音 / 功能三页的 `TabHead`）。
  只有一种时候不问、马上软：人正双手扶着它（调零位正在写的时候、抱着它校准 IMU 的时候），见 `StepPage(relaxNow:)`。
- **提示语**：只写「现在怎么了、点哪里」。做成了不说话，没做成才说；不写 Studio、控制通道、主程序这些词；读不到的行不摆「—」；
  不写「我的 › 手柄」这种路径，换成能点的键。安全提醒（会摔、会软下来、会自己走、别断电）只能写短，不能删。

## 在手机上标定（1.0.35 起）

标定 › 总览 里还没做的一步，点一下直接去做；舵机页有「调零位」，IMU 页有「校准」。都走 Studio 现成的命令，机器人那边不用改。
照 `microduck-replica` 2026.12.20 的 `studio/servo.py`、`imu.py`、`commit.py` 写的，**只用假鸭子测过，真机上还没试**。

| 做什么 | 人要做的 | 走哪条命令 |
|---|---|---|
| 照着图一步步调 | 列表最下面点进去：左腿、右腿、头和嘴，一处一处摆直，点「摆好了」 | `servo.open` → `servo.op` torque / calib_plan / calibrate / undo → `servo.close` |
| 调零位的列表 | 点「标定 › 舵机」就是它；平时只看读数，点「回零位」「保持」「中位」才接手，接好接着做；都不倒数：「中位」马上撑住、弹框，确认才写；「摆好了」看它没在晃就写，照 Studio 舵机页搬的（`lib/ui/calib_board.dart`）：每颗「保持」「中位」，点开有滑块、− ＋；上面是全部保持、全部回零位、一键校准、撤销上一次 | 保持 torque；滑块、回零位 move；− ＋ goal；停 stop；中位 calib_plan → calibrate；撤销 undo |
| 校准 IMU | 点「开始」，站好 3 秒，双手托着前后左右各歪一次（圆盘上打勾），算出四元数，点「保存」 | 读数看 state 帧的 gravity → `imu.op` solve（full，发两次，见下面）；出厂状态先 `imu.op` hold |
| 保存 | 扶住，点「保存」，等约 20 秒 | `calib.op` preview → commit |

改这几页之前先看这几条：

- **断线不重发**：校准、恢复、保存发出去以后断了，先看它自己报的状态判断做没做成（姿势可能已经变了，重发会把歪的写成零位）。
- **一直扶得住**：每一页都有红色「卸力」；它会软下来、会站起来的每一步，都先叫人扶住再发。调零位时松关节用 torque 0，不用卸力（卸力会锁住校准）。
- **没写准也不替人松开**：人的手可能已经放了。只说「扶住它，重摆一次」，由人点「松开重摆」。
- **没保存不让悄悄站**：调过零位没保存，叫它站起来之前先问（`okToStand`）；没存好、原来的也没换回来的，不让站。没保存的记在手机里，App 重开也在。
- **IMU 方向做反了，走起来会往反方向冲**：头一下一定是「前」，读到的不是就不收，后面三边照读数认、先做哪边都行；
  出厂、重新装过 IMU 的，头一下往哪边低哪边就是前，算完一定问一句做反没有。和原来差得多也要问过人；没在手机上确认过的草稿，不会跟着一起存。
- **头一下圆盘只画倾了多少，不画往哪边**：画出来人会盯着点去拨，IMU 装转了 90° 也会被拨成「前」，错的方向就当成准的了。
- **出厂时和平常的装法比**（`ImuRun.usual`，照 `studio/commit.py` 的 `DEFAULT_MOUNTS`，那边改了要跟着改）：
  LSM6DSV16X 出厂存的是芯片自己的轴，站着就差 90°，拿它比，做对了也像做反了。
- **先算，人点了「保存」才叫它记**：solve 带着现在用的方向（`basis_mount_wxyz`）只算不记；点了「保存」再不带着它发一次，机器人那边才留下草稿，跟着 commit 一起存。
  别用 `import-mount` 代替：那样存的时候只存 IMU，这次调好的零位不会写进去。
- **圆盘是照 Studio 网页的「站着校准」搬的**（`web/imu.js` 的 `feed`、`DirPad`）：那边改了判法，`lib/robot/imu_wizard.dart` 的 `ImuRules` 要跟着改。
- **它自己动的时候**（回零位、滑块、微调）：滑块松手才转，一秒最多 45 度（Studio 是跟着手指走，手机上滑页面容易碰到）；没调过零位的、离零位 120° 以上的、有一颗没反应的，都不动它；先原地撑住再走；断线不重发；
  到不了位就发 stop，不硬顶。微调从「叫它去的位置」接着加，不从读数加：腿会坠几度，从读数加会倒着走。
- 正在调、正在存的时候不让换鸭子。App 切到后台时它不报状态：那段不算时间，回来只认新报的。
- 页面还在往里滑的时候点了不算（`settled`）：连点两下，第二下会跳过「先扶住它」。确认的卡片刚跳出来的 0.45 秒里点了也不算（`askSheet3`），
  零位「和原来差得多」那张等 1 秒：它刚突然变硬，人多半正伸手去点「卸力」，「就这样」正好滑到那个位置。

相关测试：`test/calib_zero_test.dart`、`test/calib_look_test.dart`、`test/imu_wizard_test.dart`、`test/imu_run_test.dart`、`test/calib_save_test.dart`；样子在 `test/pages/cases_wizard.dart`（`AREA=wizard`）。

## 屏幕自适应（1.0.33 起）

所有页面都按宽 411 的手机（模拟器）来排，`FitScreen`（`lib/ui/fit_screen.dart`，套在 `main.dart` 的最外面）按屏幕短边整体放大或缩小，
所以各种手机上看起来一样。里面的页面读到的 `MediaQuery` 是缩放前的尺寸，**写页面时照 411 宽来排就行，不用自己算比例**。
太小（分屏、小折叠屏外屏）和太大（平板）时缩放有上下限，剩下的由页面自己按宽高排。

遥控页竖屏的高度由 `home.dart` 的 `_RemoteSplit` 分：提醒条多了先封顶（在里面滑），画面让给摇杆；两个摇杆在手机上始终贴着两边。

改了界面要跑一遍（用假的鸭子状态，把遥控页在 11 种手机、折叠屏、平板的横竖屏上都排一遍，查溢出、摇杆间距和大小）：

```bash
flutter test test/layout_test.dart
```

其他页面用页面目录（`test/pages_test.dart`，样例在 `test/pages/`）：每一页的每一种样子（没连上、要登录、只连了蓝牙、出错、有弹窗……）都打开一遍，
在 7 种屏幕和大字号下查截断、溢出、叠字、点不到的键。加了页面、改了按钮上的字，对应的样例也要改：

```bash
flutter test test/pages_test.dart                               # 全部量一遍
AREA=calib ONLY='舵机|IMU' flutter test test/pages_test.dart      # 只量标定页的这两项
SHOTS=1 LAND=1 AREA=me flutter test test/pages_test.dart         # 出图（竖屏整页 + 横屏），在 out/pages/
```

新写的页面测试用 `test/support/harness.dart` 里的 `appTest` 和 `pumpApp`；要看图就调 `shot(t, '路径.png')`。

## 打开 App 时去哪一页（1.0.1 起）

连过 microduck 的手机，打开时先显示「正在找 microduck-3F2A…」（至少 1 秒、最多 6 秒；蓝牙、WiFi 有一条通了就进去，另一条在后台接着连），同时做三件事：
用蓝牙悄悄重连上次那只（不弹选择框、不问 PIN）；试着从手机连它上次的 IP（8000 / 8443 端口）；读手机现在是 WiFi 还是流量。

| 情况 | 去哪 |
|---|---|
| 蓝牙连上，它连着 WiFi，手机也连得到它（同一个网络） | 直接进首页 |
| 蓝牙连上，它**没连** WiFi | 配网页 |
| 蓝牙连上，它连着 WiFi，但手机连不到它（手机连的是别的 WiFi / 在用流量 / 访客网络或路由器隔离设备） | 进首页，顶上一张卡片：手机也要连它那个 WiFi。三个键：去手机 WiFi 设置、让它换 WiFi、先不管 |
| 蓝牙没连上，但手机能连到它上次的 IP | 进首页（WiFi 能控制），蓝牙在后台接着连 |
| 都不行 | 也进首页，写没连上，给「连接」和「换一只」（后台接着连） |
| 从后台切回来 | 停在离开时那一页，画面、Studio、蓝牙马上各重连一次 |
| 用着用着它断电了、WiFi 断了 | 这头不会报错，所以 6 秒没收到它一个字就当断了（`StudioLink.quietLimit`；它平时一秒至少来一条），写「断开了」，后台接着重连 |
| 从没连过 | 蓝牙连接页（开箱第 1 步） |

手机连的 WiFi 名，安卓要「位置信息」权限才给；没给时点一下可以授权显示名字。

## 连接和配网的各种情况

| 情况 | App 怎么做 |
|---|---|
| 鸭子的固件比较老，不认识某个参数（如 `unknown field client`） | hello 只发 `api_version`（和 DuckBuddy 一样）；任何指令被说「unknown field xxx」就去掉这个参数自动重发；版本不对时按它要的版本重发 hello |
| 手机蓝牙关着 | 提示 + 「打开蓝牙」按钮（系统蓝牙设置） |
| 没给「附近的设备」权限 / 选了「不再询问」 | 提示 + 「去设置」按钮（App 权限页） |
| 安卓 11 及以下，「位置信息」开关关着 | 提示 + 「打开位置信息」按钮 |
| 找了 15 秒没找到 | 提示开电源、靠近，以及「它可能正连着别的手机」 |
| 附近好几只 | 全部列出：名字（带蓝牙尾号 4 位）、信号，手机贴着哪只哪只排最上面；连着的那只写「已连上」 |
| PIN 不对 | 先试记住的、再试 000000，然后弹框问，写明还能试几次；3 次都不对说明被锁住、要断开重连 |
| 配网：密码不对 | 提示再输，WiFi 选择保留 |
| 配网：找不到这个 WiFi | 说明只能连 2.4 GHz、可能是 5 GHz 或隐藏网络；可以手动输入 WiFi 名 |
| 配网：企业网络 / WEP | 说明连不了，换家用 WiFi 或手机热点 |
| 配网：不用密码的网络 / 它存过的网络 | 不显示密码框 / 也要再输一次密码（官方配网程序的规矩，它不会用自己记着的） |
| 配网：没拿到地址 | 提示再试 |
| 配网成功，但手机连不到它（访客网络、设备隔离） | 配网页上直接出提醒卡片，可以去设置或换网络，也可以「知道了，下一步」 |
| 发 WiFi 密码时蓝牙断了 | 自动重连蓝牙读 net.status：已经连上这个 WiFi 就算成功，没连上再提示 |
| 路由器给它换了 IP | 蓝牙连着时每 30 秒读一次 net.status，自动换成新 IP；连不到时每 10 秒再测 |
| Studio 要登录 | 名字下面写「要登录」，黑条上有「去登录」 |

## 第二条控制路：Studio 网页手柄（1.0.4 起）

真机排查发现：microduck 没检测到摄像头时，视频服务 mediad 不开，8443 不通，
视频里的 control 通道也就没有。这时动作走 Studio 的网页手柄 `pad.op`（要先登录管理员密码）：

| App | Studio `pad.op` |
|---|---|
| 站立锁定（还没站着） | `stand`（Studio 按姿势选 robot.init 或 sit_toggle） |
| 开始走路 | `walk`（robot.enable on，并回读确认） |
| 站立锁定（正在走） | `walk_stop`（robot.stop → 等速度归零 → 回站姿） |
| 坐下 / 站起 | `sit` / `stand` |
| 动作 | `skill {name}` |
| 叫声 | `sound {tag}` |
| 摇杆 | `drive {open}` → `drive {on}`（拿方向盘）→ 10 Hz `sticks {mode, lx, ly, rx, ry, seq}` → 松手 `stop` |
| 摇杆管头 | `mode {mode:"head"}`，每秒 `mode {hb:true}` |
| 卸力 | 命令 `relax` |

路由顺序：**视频 control 通道 → Studio pad.op → 蓝牙**。Studio 要登录时遥控页出「去登录」（登录记住 30 天）；
走的是哪条路只写在指令记录里，不给用户看。按机器人能力显示按钮：接口版本 < 49 不显示情绪动作，< 52 不显示玩法；
Studio 没有 /api/asr 时语音页说明不支持，没有 /api/maintenance 时「关机」不可点；视频服务没开时画面写「摄像头没开 ›」，点了去标定页的摄像头。

## 头和嘴（1.0.6 起）

视频控制通道开着：点头 / 摇头 / 歪头 / 张嘴 / 回正直接发 `robot.head` / `robot.mouth` 通知。
没有视频通道（这台没检测到摄像头时）：走 Studio 网页手柄的「动作」`pad.op action_start {id: nod|shake|tilt|mouth, press}`，
之后每 0.15 秒 `action_hold {press}`（Studio 0.45 秒没收到就停），回正 = `mode {mode:"drive"}`（清掉头的锁存）。
头摇杆走 Studio 时，第一次推摇杆先 `mode {mode:"head", seq}` 进头模式（心跳 `hb:true` 只续命、不进模式），之后每秒一次心跳。
头的动作要策略在跑（先点「开始走路」）；张嘴站好了就能动。

## 每条指令走哪条路（1.0.2 起）

依据：官方 microduck `btd/src/route.rs` 的 `permits()`（2026-11-18 的版本）。老固件放行的更少，比如用户这台不收 `robot.sound`。
App 的规则：**robot.\* 先走 WiFi 视频的 control 通道，没开时才试蓝牙**；system.\* / net.\* 先走蓝牙。
蓝牙回「xxx is not available over Bluetooth」时，这次连接里记住这条不走蓝牙；WiFi 通道正在连就等最多 8 秒再发，
连不上就提示「手机和它要连同一个 WiFi」并带「怎么连」按钮（打开 WiFi 页）。指令记录里列出这次被蓝牙拒过的指令。

| 指令 | App 里哪里用 | 新固件蓝牙 | 老固件蓝牙 | App 走法 |
|---|---|---|---|---|
| hello、system.authenticate | 连接 | 收 | 收 | 只走蓝牙；hello 只发 api_version |
| net.status / net.scan / net.connect | 加一只、设备页 › WiFi | 收 | 收 | 蓝牙优先 |
| robot.health | 电量、温度 | 收 | 收 | WiFi 优先，蓝牙兜底（也给蓝牙续约） |
| robot.enable {on} | 站立锁定、开始走路 | 收 | 可能不收 | WiFi 优先 → 蓝牙 → 等 WiFi |
| robot.do {skill} | 动作、情绪、坐下 / 站起 | 收 | 可能不收 | 同上 |
| robot.sound {tag} | 叫一声（设备页、「动作」菜单、功能页） | 收 | **不收（已在真机确认）** | 同上 |
| robot.policies、robot.skills、robot.mode | 站起来前判断、技能列表、玩法状态 | 收 | 可能不收 | 同上 |
| robot.laserTrack / soccer / autonomous | 玩法开关 | 收（API 67 起） | 不收 | 同上；自由活动在 Studio 开着时也可走 Studio |
| robot.rebootMotors | 重启舵机 | 收 | 可能不收 | 同上 |
| robot.relax | 卸力 | **不收** | 不收 | Studio 登录了走 Studio 的 relax（等回读确认）；否则走 WiFi control；都没有就提示要 WiFi |
| robot.stop | 站立锁定 | 不收 | 不收 | 只走 WiFi；只剩蓝牙时不等它，直接发 robot.enable {on:false} 让它站住 |
| robot.move / head / mouth | 摇杆、歪头、张嘴、回正 | 不收 | 不收 | 只走 WiFi（摇杆推了没 WiFi 会提示） |
| robot.subscribe、media.video | 关节角、画面旋转、情绪列表 | 不收 | 不收 | 只走 WiFi |
| Studio /api/*、/ws 命令 | 登录、语音、AI、日志、模型、关机、舵机数、IMU | — | — | 只走 Studio（WiFi + 登录） |

叫声的 tag 用官方 `SoundTag`（DuckBuddy 同一套）：chirp、greet、inquire、coo、wheee、alarm、peck。
技能名用 DuckBuddy 的（sit_toggle、ground_pick、kick_left、kick_right、roulade、idle_chest）；原型里的「深蹲 crouch」DuckBuddy 里没有，不一定每台都有；
App 连上后会问 `robot.skills`，这只没有的动作变灰。13 个情绪动作在 API 49 起才有；视频通道打开后用 `robot.subscribe` 回复里的列表。

## 遥控页「站立锁定」「开始走路」键（1.0.5 起，照机器人上 Studio pad_drive.py）

真机排查还发现：这台复刻版 robotd（v43）开机扭矩关着，**必须先 `robot.init` 回 HOME** 才能 enable；
而且 `robot.enable` 不带 `toggle:false` 时是「切换」。所以：

- **登录了 Studio**：站立锁定 / 开始走路 / 坐下都走 Studio `pad.op`（stand / walk / walk_stop / sit），不管视频通道通没通；
  Studio 按姿势选 robot.init 或 sit_toggle，并回读确认。摇杆、头、嘴照样走视频通道。
- **没登录 Studio**：App 自己照同样的规则发：

| 它现在 | 点哪个键 | 发什么 |
|---|---|---|
| 卸了力 / 没回 HOME（刚开机、卸力后） | 站立锁定 | `robot.init`（回 HOME） |
| 坐着（已回 HOME） | 站立锁定 | `robot.do {skill:sit_toggle}` |
| 站好了 | 开始走路 | `robot.enable {on:true, toggle:false}` |
| 在走 / 不知道 | 站立锁定 | `robot.stop`，再 `robot.enable {on:false, toggle:false}` |
| 已经站好（holding） | 站立锁定 | 不发 |

`toggle` 遇到不认识它的固件会被「unknown field 自动去掉重发」兜住。主程序拒绝时按 `errors.dart` 的 `refusalText` 换成一句「该怎么做」，认不出的才露原话。

按钮按下时变灰 / 转圈，做成了不说话，没做成才弹原因（1.0.34 起；卸力、关机、保存这几样看不出结果的照样说一声）。
「我的 › 反馈问题 › 指令记录」：最近 50 条指令的时间、参数（密码打码）、走哪条路（蓝牙 / WiFi / Studio）、结果、耗时，可以「复制全部」发给开发。
画面上只留必要的字：走不了时一句该怎么办（1.0.32 起）。

## 三条通道

| 通道 | 什么时候用 |
|---|---|
| 蓝牙 | 找鸭子、PIN 认证（记住的 → 000000 → 弹框问）、配网、读 IP、动作和叫声（WiFi 没通时） |
| WiFi 视频（8443） | 画面、摇杆（10 次 / 秒）、动作指令、robot.state（关节角）。蓝牙读到 IP 后自动打开 |
| Studio（8000） | 电量估算、舵机在线、IMU、姿势、待办、卸力确认、语音识别、AI、日志、模型、关机。要登录（管理员密码） |

手机和 microduck 要在**同一个 WiFi**，画面、摇杆、语音、AI 才能用；只连蓝牙时能配网、做动作、看电量。

## 做了什么、没做什么（1.0.0）

做了：开箱 2 步（含 WiFi 直连）、竖屏 / 横屏遥控、画面、摇杆（走路 / 头）、站立锁定 / 开始走路、
动作和 13 个情绪、玩法开关（追激光 / 踢球 / 自由活动）、卸力、语音口令、AI 文字对话和 AI 设置、
设备页（电池 / WiFi / 手柄和改按键 / 模型 / 登录 / 远程连接）、标定页（清单、舵机、IMU、摄像头、测距、麦克风：看读数、重启舵机、转正画面；1.0.35 起能调舵机零位、校准 IMU、保存）、录一段动作、日志和诊断包、关机。

软件更新（`me_update.dart`、`robot/updates.dart`）：检查、在线更新、退回上一版、装 / 恢复玩法组件（Studio 里叫「配套驱动」），走 Studio `/api/updates`，
规则照 `fanhao375/microduck-replica` 2026.12.20；上传离线包没做，用电脑版。只用假 Studio 测过。
连到装着奇奇萌软件的鸭子（版本号最后一段是 901–999）时，不提示新版、不让装，只写「要更新请用电脑版」；装到一半的恢复照常能点。

没做：换舵机、改舵机号和方向（用电脑版）、动作包导入、
Hugging Face 下载模型、录像、换肤、英文界面、设置码（md1）连接。

没在真机器人上测过：蓝牙配对和认证、配网、画面、摇杆、Studio 登录、语音、AI（模拟器没有蓝牙，也连不到 microduck）。
模拟器上测过：首次打开、启动页、WiFi 直连（用一个只回「要登录」的假 Studio）、WiFi 通时直接进首页、都连不上时去蓝牙页、提醒卡片（调试版里的预览，正式版没有预览）、去手机 WiFi 设置按钮能打开系统 WiFi 设置。

## 界面上的几处说明

### 没画面的框、功能页、动作名（1.0.44）

- **遥控页没有画面时**放一张按姿势选的鸭子图（`NoPicture`，`home_states.dart`），原因和「开画面」写在图下面；画面出来了才是黑底视频。
- **「功能」页分三块**：玩法、动作、表情。停在哪一块记在 `NavState.play`，关了 App 才忘。
- **动作代号换中文名**（`lib/robot/act_names.dart`）：认得的才翻；不认得的不猜，写「导入的动作」「电脑上加的动作」，代号写在下面。「改手柄按键」里认得的也用中文。

### 开场和退出（`lib/ui/hello.dart`）

- **打招呼**：每次重新打开 App 放一段约 8.7 秒的动画：microduck 升上来看着你，在玻璃上哈口气、画一颗心，眯眼笑着捧给你，写着「你好呀！」；心变大、炸成一片小爱心，慢慢散掉再露出首页。盖在 App 上面放，下面照常连鸭子；点一下跳过；手机关了动画就不放；从后台回来不放。鸭子是官方 3D 模型换上 App 配色拍的 190 帧透明底图（`assets/img/hello.webp`），雾、线和爱心由 App 现画，时间点都在 `HelloCover` 的常量里，前几个要和拍的画面对上。
- **滑两次才退出**：根页面都套 `ExitTwice`，两秒内滑第二次才退出。里面的页面照常滑一次返回。
- **第一次用**：等动画放完才开连接页，免得蓝牙权限弹窗盖住它。

## 许可证和来源

- 代码：Apache-2.0，全文见 [LICENSE](LICENSE)。蓝牙、摇杆、姿势和玩法的部分做法参考 DuckBuddy
  （Copyright 2026 DuckBuddy contributors，Apache-2.0）；Studio 相关的规则照本仓库 `software/studio/`（Apache-2.0）。
- `assets/img/` 里的鸭子渲染图：由 Microduck 3D 模型渲染，CC BY-NC-SA 4.0。
- `assets/fonts/` 的 Rubik 字体：SIL Open Font License 1.1，见 [OFL-Rubik.txt](assets/fonts/OFL-Rubik.txt)。
