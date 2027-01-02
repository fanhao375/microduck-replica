# software · 软件

> 本目录保留训练所需的上游仿真模型，**不是最新实物结构件的打印来源**。模型下载统一到 [microduck-replica-cad](https://github.com/fanhao375/microduck-replica-cad)；引入飞特舵机参数不等于已更新 CAD 几何、质量和惯量。

官方运行时 [`pollen-robotics/microduck`](https://github.com/pollen-robotics/microduck) 是照 Dynamixel XL330 写的，本仓库主线用飞特 HD-1910，所以主程序要改。

## 1104 公版源码

**瑞莎 Radxa ZERO 3W + 飞特 HD-1910**　[Studio 2027.1.2](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2027.1.2) 已发布，支持中文、英文、俄文和可选的 [J6 灯控](studio/deploy/j6/README.md)。[1104 整卡镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) 预装同版 Studio 和 control.69。其他主板请[按板型选镜像](../README.md#按主板下载镜像)。

| 你的卡 | 更新方法 |
|---|---|
| 已开通在线更新 | 先备份卡，检查手柄映射，切到普通行走模式并卸力，再到「设置 → 软件更新」确认安装。本版更新 Studio 和语音，并在匹配的 control.69 卡上[备份和更新四个原厂模型](studio/V12_UPDATE.md)。保留主机更新服务、系统驱动及在用的配套驱动。需要换驱动时另进「配套驱动更新」，已使用 control.69 可跳过。 |
| 原始 1104 卡从未开通更新 | 核对适用版本，按[首次准备说明](updater/stock1104/README.md)操作一次并重启。 |
| 更新按钮一直灰色或查不到版本 | 先排查[独立更新服务](updater/stock1104/README.md#旧卡更新故障排查)。[#74 恢复工具](updater/repair1104/README.md)目前提供源码供备份卡验证。 |
| 2026.11.27 至 2026.12.1 卡在「检查运动模型接管状态」 | 按 [2026.12.2 修复说明](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.2)处理后再升级。 |

升级后可能自动补装[四个随包动作](studio/studio/bundled-actions/README.md)。补装不会播放动作或修改按键，但已有绑定可能生效，尤其是 L3 跳跃和十字键左倒立。

**对应源码**　[正式版构建提交](https://github.com/fanhao375/microduck-replica/tree/361cf4ffffc112acce3ce677fbc131492086864a) 沿用官方 daemon 0.23.2 的适配构建。`robotd`、`padd-feetech`（安装名 `padd`）、`mediad` 见 [replica-control.69](https://github.com/fanhao375/microduck/tree/replica-control.69)，`autod`、`mapd`、`tofd`、`btd` 见 [replica-control.62](https://github.com/fanhao375/microduck/tree/replica-control.62)。[Rust 构建说明和提交对照](https://github.com/fanhao375/microduck/blob/534ae3c60e5c99e555118f84c4f90ec71ff108f5/docs/replica-builds.md)

## 可选适配与补丁

- [Xbox 蓝牙断线排查](../docs/Xbox手柄蓝牙反复断线-20261208.md)是操作说明。[Wii 适配器](wii-remote/README.md)需单独安装，默认用 Home 急停。旧版减号也会急停，v2 单按减号对应 LT。更新前请先核对适配器版本和手柄映射。
- [IMX219 室内低噪补丁](firmware-overrides/mediad/camera-indoor-low-gain.md)针对 0.15.2，不可直接用于 control.69。[AirPods 麦克风补丁](firmware-overrides/bluez-alsa/airpods-microphone.md)需另编译 BlueALSA。更新 Studio 不会自动启用这两项。

核对驱动时，可将 `MICRODUCK_RELEASE_ROOT` 指向包含 `artifacts/` 的目录，将 `MICRODUCK_CONTROL_SOURCE` 指向已检出的配套驱动源码根目录。两者只用于测试。

## 现在用的软件一览

| 软件 | 干什么 | 在哪、怎么用 | 许可 |
|---|---|---|---|
| **复刻镜像** | 烧卡开机就能用的整套系统：主程序、模型、Studio、首次开机和配网 | [`image/`](image/)：用户看[烧录和第一次使用](image/烧录和第一次使用.md)，做镜像的人看 [image/README.md](image/README.md)。已发布版本见 [Releases](https://github.com/fanhao375/microduck-replica/releases/latest) | 构建脚本 Apache-2.0；镜像里各部分的许可见镜像内 `/usr/share/doc/microduck/` |
| **Microduck Studio** | 装在鸭子上的网页中控：状态、卸力、舵机零位、IMU 方向、写进主程序、手柄、遥控、日志 | [`studio/`](studio/)。用复刻镜像的不用另装 | 代码 Apache-2.0 |
| **fanduck App（安卓）** | [@Liangjin5437](https://github.com/Liangjin5437) 贡献（[PR #99](https://github.com/fanhao375/microduck-replica/pull/99)）。[试用注意事项](fanduck-app/README.md#before-use) ·  手机控制：蓝牙配网、画面、摇杆、动作、语音、标定、软件更新 | 源码和编译方法见 [`fanduck-app/`](fanduck-app/README.md) | 代码 Apache-2.0；鸭子渲染图 CC BY-NC-SA |
| **Wii Remote（可选，实验性）** | 用 Studio 原有的蓝牙配对，连接后自动把方向键和 B 组合键转换为标准手柄的摇杆、按键和扳机输入 | [单独安装](wii-remote/) | 代码 Apache-2.0 |
| **网页软件更新** | 签名软件包、离线上传、安装与回退 | [更新服务](updater/) · [1104 原卡准备与故障排查](updater/stock1104/README.md) | Apache-2.0 |
| **本地坐站语音** | 单击 R3 切换监听，用中文说「坐下」「站起来」 | [语音服务](duck-echo/) · [早期版本操作记录](../docs/软件更新与语音使用说明-20261027.md) | 代码 Apache-2.0，模型与依赖按各自许可 |
| **主程序与配套驱动** | 舵机总线、IMU、手柄和多媒体等 | [1104 公版源码](#1104-公版源码) · [构建清单](studio/deploy/controller_bundle.py) | Apache-2.0 |
| **走路和动作模型** | 行走、坐站、低头捡、前滚翻、左右踢和轮滑等 | [出厂模型说明](image/overlay/usr/share/doc/microduck/模型说明.txt) · [1104 新卡预装的四个 v12 模型](image/refresh1104/policies-v12/README.md) · [旧卡更新与恢复](studio/V12_UPDATE.md) | 原个人非商业许可模型不得随收费产品分发。四个 v12 模型为 Apache-2.0，其余按作者许可 |
| **训练工程** | HD-1910 仿真训练 | [`training/`](training/) | 代码 Apache-2.0，3D 网格 CC BY-NC-SA |
| **Microduck Training Studio** | 电脑上的网页训练工作台：实验管理、曲线、评估与模型导出 | [`training-studio/`](training-studio/README.md)，与鸭子上的 Studio 分开运行 | 代码 Apache-2.0；依赖与素材许可见该目录说明 |
| **动作广场**（预览版） | 动作库网站：每个动作的仿真预览、分解图、关节曲线，标清来源和验证到哪一步；还没练成的列在「还在路上的」 | [在线看](https://fanhao375.github.io/microduck-replica/motion-plaza/)；网页放在 [`docs/motion-plaza/`](../docs/motion-plaza/README.md)，拿到本地双击 `index.html` 也能看。在 Studio 里一键安装动作还没做 | 代码 Apache-2.0；预览图和视频 CC BY-NC-SA；收录的第三方模型按各自许可 |
| servo-web（旧） | 9 月的网页舵机调试台，Studio 出来以前用 | [`tools/servo-web/`](../tools/servo-web/) | Apache-2.0 |

独立的舵机测试、IMU 检查和步态分析入口见[工具导航](../tools/README.md)；电路板与固件入口见[硬件工程](../hardware/README.md)。

## 其他主控的进度

- **瑞莎 Radxa Cubie A7Z**　[社区 RC1 与 preview6 回退说明](../radxa-cubie-a7z/README.md)。下载入口已指向社区镜像，[PR #82](https://github.com/fanhao375/microduck-replica/pull/82) 仍待合并，本仓尚未独立完成 RC1 整卡实机验收。
- **星宸 SigmaStar**　目前有[协作分支](https://github.com/fanhao375/microduck-replica/tree/community/sigmastar)，尚无本仓可下载的公开整卡镜像。请勿套用其他主板的镜像或更新工具。

## Orange Pi Zero 3W 移植

[香橙派 Zero 3W（Allwinner A733）](orangepi-zero3w/)有独立的 R2 预览镜像，预装 Studio、只读主控和热点配网。使用这款板子请看[烧录、首次设密修正与配网](orangepi-zero3w/image/README.md)。贡献者已在 ARM64 环境验证 Studio，A733 实板烧卡首启和运动待验。

## HD1910 仿真训练

**[`training/`](training/)** 包含完整 Python 训练工程：模型、LuwuDynamics 的 1910 M6 参数、
HD1910 任务配置、飞特控制器初始化适配、依赖锁文件和测试。克隆本仓库即可取得，
不需要再下载 `microduck_rl` 分支。

[快速开始](training/README.md) · [运行说明与初始化问题解释](training/docs/hd1910-baseline.md) ·
[来源和许可证](training/UPSTREAM.md)。HD-1910 平地任务已跑通 64 个并行环境、5 轮训练、视频评估和 ONNX 导出。[短训练记录](training-studio/docs/verification.md)只验证流程，长训练和真机步态另行验收。

## IMU 裸板调试

STM32G031 + LSM6DSV16X 固件与硬件资料放在 [`hardware/imu_to_dxl/firmware/`](../hardware/imu_to_dxl/firmware/)。姿态显示并入 [`tools/servo-web/`](../tools/servo-web/)：使用 `python server.py --port COM5 --imu-jlink imu-jlink.json`，同一个模型同时接收舵机关节角和 J-Link 的躯干姿态；只有裸板时可用 `--fake` 代替串口参数。

**范围：固件与模拟验证、SWD 台架观察。** 附带 0.2.0 源码已实现飞特 SCS/STS 协议、ID 200、地址 56 的 15 字节块及同步读排队；主机测试与模拟总线验收记录见 [`VALIDATION.md`](../hardware/imu_to_dxl/firmware/VALIDATION.md)。实板已有烧录及 IMU 观察记录，但真实混合总线、响应/释放时序和整机运行时验收仍未完成。此前“仍是 Dynamixel 基线、尚未实现契约”的说明已过时，不能与“真总线尚未验收”混为一谈。

## 历史：9 月的第一版飞特后端（已不用）

> 现在用的主程序是上面一览表里的 fork。下面是 9 月基于官方 0.14.1 写的第一版飞特后端，没上过板，留作参考。
>
> [`fanhao375/microduck` · `feetech` 分支](https://github.com/fanhao375/microduck/tree/feetech)：已跟上官方 **0.14.1**，三个 crate 的测试全过（duck-control 80 / robotd-params 151 / robotd 93）。

| 文件 | 行数 | 做了什么 |
|---|---|---|
| [`duck-control/src/bus_feetech.rs`](https://github.com/fanhao375/microduck/blob/feetech/duck-control/src/bus_feetech.rs) | 744（新） | **`FeetechIo` 主体**：每 tick 一次 `sync_read` 地址 56 长 15；位置换算带方向表；写目标带钳位；`set_gain` 只写 P（飞特没有 I/D 同构）；`reboot` 先关扭矩再 0x08；开机检查 END 字节序 / 应答级别 / 运行模式 / 波特率 / 相位；`imu_ready()` 恒 false。含 11 个单元测试 |
| [`duck-control/src/bus_select.rs`](https://github.com/fanhao375/microduck/blob/feetech/duck-control/src/bus_select.rs) | 149（新） | `AnyBus` 枚举，两种后端二选一（`Box<dyn RobotIo>` 编不过，原因见[架构文档](飞特适配架构.md) §3.1） |
| `robotd-params/` | +50 | `[bus] protocol = "dynamixel2" \| "feetech-sts"`、`[bus.feetech] p_scale / directions`，登记进参数表 |
| `robotd/src/main.rs` | +63 | `BusIo` 换成 `AnyBus`，开总线时带协议；参数不合法直接报错不重试 |
| `duck-control/src/model.rs` | +8 | HD-1910 出厂运行模式 4 的期望值 |
| `deploy/robotd.toml` | — | 两个新键，带注释 |

编译（需要 Rust）：

```bash
git clone -b feetech https://github.com/fanhao375/microduck.git
cd microduck && cargo test -p duck-control -p robotd-params -p robotd
```

**为什么放 fork 不放这个仓库**：`FeetechIo` 是官方 Rust 工作区里 `duck-control` 这个 crate 的一个文件，
用的是官方的 `RobotIo` trait、`Safety<T>` 泛型和参数系统 —— 单独拷出来编译不了。
放在 fork 分支上，官方更新时 `git rebase` 就能跟上（2026-09-20 跟了 55 个提交，零冲突），
将来也能直接向官方提 PR。官方是 Apache-2.0，改动留在 fork 里出处也清楚。

| 文件 | 内容 |
|---|---|
| [`飞特适配架构.md`](飞特适配架构.md) | 官方运行时现有架构（接缝在哪、每个 tick 干什么、开机序列）、两家舵机逐项差别、适配方案、**`imu_to_dxl` 小板固件架构（§4）**、台架验收、待查清单、构建部署 / 策略关系 / 失败模式、评审记录 |

小板固件的接口契约（15 字节块、时序、排队规则、验收）单独成文：[`hardware/imu_to_dxl/总线协议.md`](../hardware/imu_to_dxl/总线协议.md)，配套工具 [`tools/imu200/`](../tools/imu200/)（假小板 + 测试向量 + 真板子验收）。

板子怎么烧、怎么装官方运行时，在 [不打 HAT](../docs/不打HAT.md) 和 [`tools/radxa/`](../tools/radxa/)。

飞特协议和内存表的官方原文（2026 年版快照）在 [`docs/飞特资料/`](../docs/飞特资料/)。

动代码前先把舵机点通：[`tools/servo-web/`](../tools/servo-web/) 是接串口的网页调试台，拖滑块、看回读、导寄存器底账、3D 鸭子跟着动，架构文档台架清单 0–8 项都用它。
