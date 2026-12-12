# A7Z 镜像默认 I2S0 音频

> 2026-12-04：新构建改为以 Pollen 官方 D1 为基准的自动音频识别；已有 kissqy 设备需显式配置。硬件识别边界、版本依据及待验证项见 [HAT 适配说明](HARDWARE-PROFILES.md)。下文 kissqy 默认配置描述为历史记录。

## 12 月 3 日更新：HAT 扬声器

`a7z-hat-mic-init.py` 已同步实机修复：启用 TLV320AIC3104 DAC 与 LOP 输出至 PAM8406D，默认音量 −12 dB，保留 MIC2R 采集设置。用户确认扬声器有声音，持久化初始化与寄存器读回通过。整机重启和修复后的麦克风采样列入下一轮验证。[成果与回退记录](../devlog/2026-12-03.md)

本目录将 2026-11-27 在 A7Z 上使用的精简 runtime overlay 纳入镜像构建。
目标为 Radxa Cubie A7Z、Debian 11、内核 `5.15.147-21-a733`。
MAX98357A 使用 I2S0 输出；当前默认输入改为 kissqy HAT 的模拟 MEMS，经 TLV320AIC3104 MIC2R 接入右声道，详见 [2026-12-01 更新](HAT-20261201.md)。独立 INMP441 不属于本配置。

## 实现与构建

- `module/i2s0-runtime-minimal.dts` 与板端验证过的 DTS 一致。
- `module/i2s0_runtime.c` 调用 `of_overlay_fdt_apply()`，不提供卸载回调。
  不要 `rmmod`；禁用相关服务后重启才能清除 overlay。
- DKMS 版本 `1.1` 增加从 DTS 生成 DTBO / C 头文件的构建步骤；不提交设备上的 `.ko`。
- `image/prepare_audio.py` 检查基础镜像的软件包、内核、头文件与启动配置，
  再复制源码、开机服务和清单。检查失败时停止构建，不生成貌似可用的镜像。
- `image/prepare_runtime.py` 同步将主配置和备用配置的 `[audio] device` 设为 `robot_i2s`。
- `image/firstboot.py` 在新机初始化期间执行 `audio_setup.py install`：
  按实际 radxa UID 生成配置，离线 DKMS 构建/安装，再执行 depmod。
  此步骤失败不写 `firstboot.done`，修复依赖后可以重试。
- 首次启动完成后，每次开机依次运行 `a7z-i2s0-audio.service`（加载模块、检查声卡）
  和 `a7z-audio-session.service`（linger、用户 PulseAudio、sink 和 root 认证检查）。
  robotd / Studio 使用 Wants 和 After 等待音频准备结束；音频故障不会单独禁止控制台启动。

首次启动不联网安装软件。基础镜像必须已经包含：

```text
dkms gcc make binutils device-tree-compiler python3
alsa-utils libasound2-plugins pulseaudio pulseaudio-utils
linux-headers-5.15.147-21-a733
```

现有构建器通过 debugfs 离线写入镜像，不能执行 apt。
若基础镜像缺包，应先在用于制镜像的 A7Z 系统或正确配置的 ARM64 chroot 中安装上述包，
得到包含依赖的基础镜像后再运行 `image/create_image.py`。
不要为通过检查而伪造 dpkg 状态，也不要在 x86 主机直接运行目标 ARM64 程序。
内核升级需要重新审查版本约束、DTS 及模块编译；DKMS 的 AUTOINSTALL 不代表所有新内核均已验证。

完整镜像命令保持不变，见 [构建说明](../BUILD-AND-UPDATE.md)。
仅运行 `prepare_runtime.py` 生成的运行时 overlay 依赖这里的音频系统配置；它不是独立音频安装包。

## 配置与启动边界

ALSA `robot_i2s` 固定指向
`alsa_output.platform-i2s0_audio_test.stereo-fallback`，不依赖声卡编号。
`/etc/asound.conf` 中只管理带 BEGIN/END 标记的块；保留其他 PCM，遇到同名未知配置则拒绝覆盖。
首次启动按 radxa 实际 UID 生成 `/etc/cubie-duck/audio.env` 和 root PulseAudio client.conf。
cookie 由新机的用户 PulseAudio 自行生成，镜像不复制原设备 cookie，也不关闭认证。
不设置 root 的默认 PCM；robotd 直接使用 `robot_i2s`。

镜像清理清单移除 `/boot/dtbo/sun60iw2p1-i2s0-2ch.dtbo`，避免再次被配置工具选中。
构建拒绝已在 extlinux 中配置 I2S0 的基础镜像；不添加官方 `fdtoverlays`。
软件包升级可能恢复官方 DTBO，升级后应检查启动配置。
以上只改变输出镜像，不改写输入基础镜像或当前设备。

## 验证

在 Linux / WSL、Python 3.13 下执行：

```bash
cd radxa-cubie-a7z/image
python3.13 -m unittest discover -v
```

测试检查缺失依赖/错误内核拒绝、非 1000 UID、配置重复执行、PCM 冲突、DKMS 失败与重试、
默认配置和串口/标定边界；GPT/ext4 测试需要 `debugfs`、`mke2fs`、`e2fsck`、`xz`。
真实运行时产物缺失时，对应测试会明确跳过。

在目标 A7Z 上，可将 `module/` 复制到新建的临时目录后，以普通用户进行编译检查：

```bash
make -C /lib/modules/5.15.147-21-a733/build M="$PWD" modules
modinfo ./i2s0_runtime.ko
```

这只编译，不安装、不加载。实际新镜像验收还需：

1. 确认机器人稳定支撑后启动新镜像，检查 firstboot 与两个音频服务。
2. 检查 `dkms status`、`aplay -l` 和 `/var/lib/cubie-duck/audio-ready.json`。
3. 网页调用 `robot.sound`，分别记录 RPC 接受、音频进入 sink 和实际听到声音。
4. 单独验证 INMP441 录音；不能用存在 ALSA capture 设备或内部 loopback 代替。

`audio-install.json` 只证明模块安装步骤完成；`audio-ready.json` 只证明路由检查结果。
清单中的 `speaker_verified` / `microphone_verified` 始终为 false，不自动宣称硬件通过。
2026-11-27 板端旧方案已有直接播放听感和 RPC 音频流证据；新镜像首次启动、
新版本 DKMS 安装及外部麦克风仍须独立验收。

本次收尾验证：Windows Python 3.13 的配置/归档测试运行 27 项，26 项通过、1 项因缺少
固定运行时产物跳过；另有两个 Linux 工具测试类在 Windows 跳过。
WSL Python 3.8 + debugfs 1.45.5 的 8 项实际 ext4 测试为 5 项通过、3 项失败，
失败涉及写入后的文件查找，其中两项属于原有构建器测试；原因尚未确认。
因此不能宣称完整镜像构建检查通过。板端临时验证因连接中断未取得结果，用户随后重启主控，
并要求留待下次测试；本次不再连接主控。仓库集成完成不等于硬件或镜像验收完成。

## 停用与回退

新镜像中如需停用，先支撑好机器人，并备份需要修改的配置：

1. 禁用 `a7z-audio-session.service`、`a7z-i2s0-audio.service`，
   同时移除 robotd / Studio 的 `95-i2s0-audio.conf`，否则 Wants 仍可拉起服务。
2. 按实际替代音频设备修改主/备用 robotd 配置，恢复备份的 ALSA 与 root PulseAudio 配置。
3. 执行 `dkms remove -m a7z-i2s0-runtime -v 1.1 --all`，daemon-reload 后在安全状态下重启。
4. 不恢复曾导致启动失败的官方 fdtoverlays，不在线卸载模块。

本目录是新镜像集成，不是对已运行机器的无条件升级脚本。
