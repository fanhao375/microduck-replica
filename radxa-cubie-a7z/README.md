# Radxa Cubie A7Z 适配（预览）

本目录提供 **Radxa Cubie A7Z + 飞特 HD-1910 舵机/总线 IMU 装配** 的配网、控制、Studio、温控与整机镜像准备源码。主仓库默认镜像仍面向 Zero 3W；A7Z 使用独立镜像和硬件适配。

## 2026-12-12 · 社区 RC1

[RC1 发布说明与全部附件](https://github.com/qianruiluo/microduck-replica-a7z/releases/tag/a7z-duck-image-20261212-rc1) · [下载镜像](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz) · [SHA256 校验文件](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz.sha256)

本版基于下方 preview6，使用板载 UART、kissqy HAT 和 IMX219。配网后可用 `cubie-xxxx.local:8000` 或 `duck-xxxx.local:8000` 访问同一台鸭子。Studio 支持分组导航、搜索和手机菜单。视觉页手动开启预览，支持摇杆和点按转头，离开时释放预览。随乐律动自动管理监听，可在同页遥控。新卡仍需逐机标定，向导在缺少逐颗电压时使用有效的整包电压，精校提交后核对 IMU 读回。

### 同步构建 RC1

先按[镜像说明](image/README.md#hat-音频与新卡构建)准备 GStreamer 离线包。还需单独保存的 20261209 原始底座和 20261210 定制覆盖包。覆盖包已包含相机、音频交互和动作定制，不能用上游增量包代替。在 `image/` 下运行，使用新的输出路径。

```sh
echo '6994a3c8251c1a01f8a93bc3334f3e4f26c571a82dae1a67182dd137c7f0d135  origin-preview6-custom-overlay.tar.gz' | sha256sum -c - &&
mkdir verified-overlay &&
tar -xzf origin-preview6-custom-overlay.tar.gz -C verified-overlay &&
python3.13 build_synced_image.py --base cubie-a7z-duck-20261209-snapshot.img \
  --base-sha256 45373af9b5c2595d33e54a83e94350c0f2596ceec9c76cd139e6a907df8aad0f \
  --overlay verified-overlay --hat-profile kissqy --output cubie-a7z-duck-local.img.xz
```

同步构建默认使用 `kissqy`。`image/preview6_inputs.py` 复用通用网页，并对版本不同的文件应用 `studio/console-integration/preview6.patch`，校验结果摘要，保留启动配置和未标定状态。

## 2026-11-27 · A7Z Studio 与行走模型 preview6

[下载烧录镜像](https://github.com/Liangjin5437/microduck-replica/releases/download/a7z-duck-image-20261127-studio-preview6/cubie-a7z-duck-20261127-studio-preview6.img.xz) · [SHA256 校验文件](https://github.com/Liangjin5437/microduck-replica/releases/download/a7z-duck-image-20261127-studio-preview6/cubie-a7z-duck-20261127-studio-preview6.img.xz.sha256) · [全部附件](https://github.com/Liangjin5437/microduck-replica/releases/tag/a7z-duck-image-20261127-studio-preview6)

适用于 Cubie A7Z、飞特 HD1910 和总线 IMU。烧录后用热点配网，在 Studio 完成本机标定，再使用网页手柄。预装的 9600 用于默认行走及独立恢复，9000 可在模型库中切换。[首次调试与行走](image/first-use-preview6.md) · [构建与校验](image/release-studio-preview6.md)

## 历史版本与适配源码

[下载 A7Z preview1 历史镜像及校验附件](https://github.com/Liangjin5437/microduck-replica/releases/tag/a7z-duck-image-20261109-preview1) · [镜像烧录、首次使用与构建说明](image/README.md) · [维护分支源码](https://github.com/Liangjin5437/microduck-replica/tree/codex/cubie-a7z-preview/radxa-cubie-a7z)

Release 的 `cubie-a7z-duck-20261109-preview1.img.xz` 是修复前发布的历史预览版。当前源码中的只读安装器、镜像目录权限和 Wi-Fi 配网修复仍待重新打包和实机验证。历史镜像已有文件结构、摘要、文件系统和压缩校验记录，尚未完成烧录后的实机启动、联网、完整动作或声音验收。既有总线偶发读取失败仍待排查。

IMX219 摄像头适配以源码提供，在准备好板端运行库后可选启用 960×720、15 fps 的 WebRTC 预览。公开的 preview1 整卡默认关闭摄像头。摄像头版 preview2 整卡尚未发布。[IMX219 适配与启用步骤](control/camera/README.md)

## 源码目录

- `provision/`：独立热点配网服务、安装脚本及决策测试；配网页使用 80 端口，Studio 使用 8000 端口。
- [control/](control/README.md)：A7Z UART 与分组同步读适配、固定版本运行时补丁、只读安装/监测工具、诊断与测试。
- [studio/](studio/README.md)：A7Z Studio 补丁、安装工具和跟踪调试源码；[console-integration/](studio/console-integration/README.md) 包含中控前端变化文件、打包与安装器及验证记录。
- [thermal/](thermal/README.md)：温控策略、systemd 服务和测试。
- [image/](image/README.md)：新装配配置、首启、清理和镜像准备/构建工具，以及本地契约测试。

源码不包含完整系统镜像、外部上游 checkout、模型/运行时安装归档、完整 Python 发行版或本机运行状态。下载文件放在 Release 附件中；`artifacts/`、`workspace/` 和板端 `evidence/` 不作为 PR 源码提交。

## 维护者重建边界

这些工具记录了本次镜像的构建步骤和固定摘要，但普通源码检出不能一键完整重建。须另外准备官方 A7Z 基础系统、固定 R17 动作/声音/推理库归档、A7Z `robotd`、Studio 独立 Python 安装归档和固定提交的 Studio 源码；具体名称、提交、SHA256、工具版本及默认目录布局见 [镜像说明](image/README.md)。部分脚本仍使用原构建布局的相邻外部项目默认路径；重建前应核对实际输入，不能用未知版本替代后跳过摘要检查。

文档中的 `BOARD_IP` 和 `cubie-XXXX` 是板卡局域网地址与设备名占位符，请替换为实际值；`10.42.0.1` 为配网热点固定地址。

## 使用与验证范围

镜像以新装配 commissioning 标定模式首次启动，不沿用原设备的运动授权；应先完成本机舵机和 IMU 标定，再由现场操作者验证活动范围与动作。preview1 未启用相机、ToF、实体手柄、持续语音和关节跟踪后端。

各子目录保留源码测试、安装和浏览器验证的实际范围与待验收项。中控前端验证见 [console-integration/VERIFICATION.md](studio/console-integration/VERIFICATION.md)，镜像构建校验见 [image/README.md](image/README.md)；这些记录不替代本镜像的实机启动、总线稳定性和运动验收。
