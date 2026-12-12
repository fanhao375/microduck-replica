# A7Z preview6 同步构建（2026-12-12 RC1）

基于用户已确认能启动的 20261209 镜像，同步 origin 推荐的 A7Z preview6 运行组件，并保留本地音乐、相机和 HAT 适配。新镜像仍以未标定模式启动。

## 版本与来源

- origin/master：`6a3809b200ffe4a3ffd6b91e50ae04afff74b886`。相对已合并的 `a84491a`，后续 34 个提交未修改 A7Z、Studio、duck-echo；三个目录 Git tree 均相同。
- [A7Z 上游发布](https://github.com/Liangjin5437/microduck-replica/releases/tag/a7z-duck-image-20261127-studio-preview6)：Studio `20261122-console5`，preview6 浏览器修复，robotd `4734cbb-feetech-imu-auto-control.44-a7z-sync3.1-walk-recovery1`，Python 3.13.14。
- 完整发布镜像 SHA256：`fd6fc808bfc6c5165f93e5719310bf8a358acb2c4480e2a5a49c8298410a2604`。
- 已启动底座 raw SHA256：`45373af9b5c2595d33e54a83e94350c0f2596ceec9c76cd139e6a907df8aad0f`。

增量发布包依赖旧版 Studio 文件，因此本次从完整上游镜像提取应用、独立 Python、robotd、模型、GStreamer、视觉运行环境和配网组件。`studio/console-integration/preview6-local-custom.patch` 记录相对完整发布版的 13 个应用文件改动。

## 保留内容

- 自动监听、跟拍鸭叫、头嘴动作、随乐期间手动行走及停止清理；复读与降噪接口。
- 相机摇杆、点击转头、离开/断线停止；相机画面维持 90°。
- 抖一抖模型和相应保护逻辑。
- 底座的启动参数、HAT I2S0/TWI7 DKMS 音频、离线中文 ASR、UART 和未标定保护。

相机媒体和视觉组件同步为上游版本；IMX219 使用本地已部署过的运行时 overlay 方案，首次启动离线编译 DKMS。原启动 `fdtoverlays` 配置不变。

## 构建与复查

需要保留的两个外部输入是 20261209 的未压缩底座和 20261210 的 `origin-preview6-custom-overlay.tar.gz`，两者均独立于 Git 仓库。上游原版整卡不能直接代替这两个输入。请先校验底座和覆盖包，再在 Linux 文件系统内解包，保留权限和符号链接。

```sh
echo "6994a3c8251c1a01f8a93bc3334f3e4f26c571a82dae1a67182dd137c7f0d135  origin-preview6-custom-overlay.tar.gz" | sha256sum -c -
mkdir verified-overlay
tar -xzf origin-preview6-custom-overlay.tar.gz -C verified-overlay
```

`build_synced_image.py` 接收已解包的覆盖目录和已启动的 raw 底座；构建时固定底座 SHA256，验证所有覆盖条目的内容/权限/链接、受保护文件、ext4、GPT、根分区外字节以及完整解压 SHA256，同时保留 `.img` 和 `.img.xz`。

在含 Git、xz 和 e2fsprogs 的 Linux 或 WSL 中，从本目录运行以下命令。输出文件名去掉 `.img.xz` 后写入 `image-release.json`。

```sh
python3.13 build_synced_image.py \
  --base /path/to/cubie-a7z-duck-20261209-snapshot.img \
  --base-sha256 45373af9b5c2595d33e54a83e94350c0f2596ceec9c76cd139e6a907df8aad0f \
  --overlay ./verified-overlay \
  --remove-file ./preview6-removals.json \
  --output ./cubie-a7z-duck-20261212-preview6-kissqy-rc1.img.xz
```

使用新输出路径，脚本拒绝覆盖现有产物。文件系统时间戳会影响整包摘要，重建后以新生成的 sidecar 为准。

## 构建验证

构建器核对底座 SHA256、GPT 和根分区以外的字节，检查受保护文件、出厂状态、ext4 和完整解压摘要。同步构建会更新 `image-release.json`、音频档案、Studio 合并记录、文件摘要和首启报告。以本次产物的 `.manifest.json` 和[验证记录](../devlog/2026-12-12.md)为准。

## 供电和站姿向导

`preview6_inputs.py` 在临时目录自动应用 `preview6-power.patch` 和 `standing-check.patch`，检查 5 个结果文件的 SHA256。已修正的文件跳过补丁，其他不兼容改动会中止构建。供电页在缺少逐颗电压时使用仍有效的整包电压，并保留低压和过期判断。站姿精校比对本次解算与实际读回，保留来源、方向与质量检查。不要复制其他机器的标定和向导记录。

## 2026-12-11 标定站姿方向

普通构建、设备快照构建和 preview6 同步构建都从仓库 `tools/servo-web/directions.json` 取出 HD-1910 的 15 个方向，写入新镜像 `/var/lib/microduck-studio/servo-directions.json`。首次站姿使能和标定提交因此使用同一组方向。出厂值为全 −1，此后可在舵机页逐关节修改。该文件仅含方向，零位操作、IMU 验证和运动授权仍需在新机上完成。

同步构建可直接使用 12 月 10 日的固定覆盖目录，构建器会在临时目录补入方向表并校验镜像回读。运行 `python3 -m unittest test_hd1910_directions` 可检查两条打包路径。

## 2026-12-11 板载麦克风和相机

使用仓库内的 `build_synced_image.py` 读取固定覆盖目录时，构建器自动补入音视频工具、监听服务的插件缓存配置、HAT 初始化程序和 duck-echo 的板载输入路由。此定制镜像默认为本机的 `kissqy`。Pollen D1 可传 `--hat-profile auto`。常规和快照构建走 `create_image.py`，为这台机器构建时需传 `--hat-profile kissqy`。

系统 GStreamer 工具随仓库提供，构建时校验 SHA256。ARM64 工具来自 Debian Bullseye 的 `gstreamer1.0-tools_1.18.4-2.1_arm64.deb`，整包 SHA256 为 `fa89287bf3acc6953ee7e8e21d9fbe5d0777a4c743333977a913bb5c2cd7d4e6`。从包中取 `usr/bin/gst-launch-1.0`、`usr/bin/gst-inspect-1.0` 和包的 copyright 可复现 `media-tools/`。launcher 也与已校验的上游 preview6 完整镜像逐字节一致。mediad 的 VIN 子进程调用系统 launcher，duck-echo 调用系统 inspect 检查降噪插件。[Debian 构建包](https://deb.debian.org/debian/pool/main/g/gstreamer1.0/gstreamer1.0-tools_1.18.4-2.1_arm64.deb)

在现有设备上，Studio 的麦克风自测读到了板载电平，Edge 两次通过实机的 CameraLink 解码 960×720 画面。固定覆盖目录经构建器合并后，7 个音视频文件在临时 ext4 中的回读摘要与实机一致。

## 2026-12-12 摄像头遥控与中控双域名

从 12 月 10 日的固定覆盖目录构建时，`console_inputs.py` 自动将摄像头画面和双摇杆放在同一布局内，并更新 Studio 主机名校验和配网程序的 `console_entry.py`。从上游重新合并应用时，仓库中的 `preview6-local-custom.patch` 已包含对应的三个 Studio 文件变更。

在局域网中可用 `http://cubie-xxxx.local:8000/` 和 `http://duck-xxxx.local:8000/`。四位编号随设备生成。配网程序通过 Avahi D-Bus 仅发布别名的正向地址，原主机名持有反向记录。地址变化时配网程序重新注册，依赖系统的 avahi-daemon 和 python3-dbus。两个名称的 80 端口都能跳转到本机 IP 的 8000 端口。

## 2026-12-12 Studio 导航

使用 12 月 10 日的固定覆盖树时，运行原有的 `build_synced_image.py`。`console_inputs.py` 核对原始文件摘要，在暂存目录写入通用界面并用 Git 应用 `preview6-navigation.patch`。版本相关的 9 个模块保留了 preview6 特有的相机遥控、舵机回读和音乐交互。重复构建可识别已更新的文件。源覆盖树不会被修改。常规构建直接使用 `console-integration/web/`，旧版设备快照保持原样。

新导航及旧链接映射见 [Studio 页面说明](../studio/console-integration/NAVIGATION.md)。若重新合并上游，应在完成 preview6 本地定制之后执行 `console_inputs.stage_navigation(暂存根目录, 原覆盖根目录)`。不要把整个常规版 web 目录复制到 preview6。
