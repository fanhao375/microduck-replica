# Radxa Cubie A7Z 适配

提供 **Radxa Cubie A7Z + 飞特 HD-1910 舵机 / 总线 IMU** 的配网、控制、Studio、音频、相机、温控与镜像构建源码。

## 2026-12-12 · preview6 RC1

[RC1 发布说明与全部附件](https://github.com/qianruiluo/microduck-replica-a7z/releases/tag/a7z-duck-image-20261212-rc1) · [下载镜像](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz) · [SHA256 校验文件](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz.sha256)

本版由 [@qianruiluo](https://github.com/qianruiluo) 提供，基于 [Liangjin 的 preview6](https://github.com/Liangjin5437/microduck-replica/releases/tag/a7z-duck-image-20261127-studio-preview6)。新卡冷启动和实机标定待验收。

本次整卡候选版面向 **Radxa Cubie A7Z**，支持飞特 HD-1910 舵机、总线 IMU 和 IMX219。舵机默认使用板载 UART `/dev/ttyS2`。系统从未标定模式启动，需要按本机完成舵机和 IMU 标定。

- 首次启动支持整包电压回读，统一舵机方向表，修正站姿精校提交后的向导状态。
- Studio 支持 `duck-xxxx.local` 与 `cubie-xxxx.local`。视觉页手动启动预览，画面与摇杆相邻。保留点按转头、随乐律动和手动遥控。
- 包含 HAT 音频初始化、板载麦克风、离线中文识别和 IMX219 相机运行环境。其他 HAT 请先查看[硬件适配说明](audio/HARDWARE-PROFILES.md)。

[本版变更与验证](devlog/2026-12-12.md) · [页面导航](studio/console-integration/NAVIGATION.md) · [整卡构建](image/ORIGIN-SYNC.md) · [其他更新方式](BUILD-AND-UPDATE.md)

## 目录导航

| 目录 | 内容 |
| --- | --- |
| `provision/` | 热点配网与安装；配网页端口 80，Studio 端口 8000 |
| [control/](control/README.md) | UART、分组同步读、运行时补丁与诊断 |
| [control/camera/](control/camera/README.md) | IMX219 预览、驱动与部署归档 |
| [audio/](audio/README.md) | I2S0、HAT codec 与开机音频服务 |
| [studio/](studio/README.md) | Studio 适配、前端打包与安装工具 |
| [thermal/](thermal/README.md) | 温控策略与服务 |
| [image/](image/README.md) | 镜像准备、构建、首启与标定 |
| `devlog/` | 按日期记录成果、验证与回退方法 |

## 上游历史版本 · 2026-11-27 preview6

[下载烧录镜像](https://github.com/Liangjin5437/microduck-replica/releases/download/a7z-duck-image-20261127-studio-preview6/cubie-a7z-duck-20261127-studio-preview6.img.xz) · [SHA256 校验文件](https://github.com/Liangjin5437/microduck-replica/releases/download/a7z-duck-image-20261127-studio-preview6/cubie-a7z-duck-20261127-studio-preview6.img.xz.sha256) · [全部附件](https://github.com/Liangjin5437/microduck-replica/releases/tag/a7z-duck-image-20261127-studio-preview6)

适用于 Cubie A7Z、飞特 HD1910 和总线 IMU。烧录后用热点配网，在 Studio 完成本机标定，再使用网页手柄。预装的 9600 用于默认行走及独立恢复，9000 可在模型库中切换。[首次调试与行走](image/first-use-preview6.md) · [构建与校验](image/release-studio-preview6.md)

## 镜像与重建

[A7Z preview1 历史镜像及校验附件](https://github.com/Liangjin5437/microduck-replica/releases/tag/a7z-duck-image-20261109-preview1) 基于 2026-11-09 源码，摄像头默认关闭。本分支 RC1 的功能和验收进度见上方记录。

重建需要官方 A7Z 基础系统、固定 R17 动作/声音/推理库、A7Z robotd、Studio Python 安装归档和固定版本源码。按 [镜像说明](image/README.md) 准备版本、摘要与目录，再执行 [构建步骤](BUILD-AND-UPDATE.md)。系统镜像、模型和运行时下载归档单独管理，Git 保存源码与配置。

新装配以 commissioning 模式启动，完成舵机、IMU 标定后进行活动范围与动作验收。历史镜像的启动、联网、总线稳定性和运动验收进度见对应记录；实机功能验证见开发日志。

文档中的 `BOARD_IP`、`cubie-XXXX` 为设备地址占位符；`10.42.0.1` 为配网热点地址。
