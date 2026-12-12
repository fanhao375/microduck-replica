# A7Z 更新包与镜像构建

## 选择构建方式

- **preview6 RC1** 使用[同步构建](image/ORIGIN-SYNC.md)，基于已验证的底座和覆盖包。默认 kissqy HAT 与板载 UART，包含电压、精校、音视频和新版 Studio。使用全新输出路径。
- **设备程序快照** 见[快照构建](image/SNAPSHOT-BUILD.md)，适合保留指定软件环境。快照和常规 `create_image.py` 默认 `--hat-profile auto`，kissqy 需显式传入 `--hat-profile kissqy`。请核对[硬件识别边界](audio/HARDWARE-PROFILES.md)。
- **仅更新网页** 见下文。通用网页包与 preview6 的后端及定制模块版本不同，请避免直接覆盖 RC1 的应用目录。

在电脑的 **Linux / WSL** 中构建，建议使用 Python 3.13。以下路径按当前仓库填写，版本号每次发布时更换。

## 1. 构建 Studio 网页更新包

```bash
cd /mnt/d/ws/microduck/microduck-replica/radxa-cubie-a7z/studio/console-integration
python3.13 package_console.py --release 20261120 --artifacts artifacts/20261120
```

默认打包本目录已保存的 `web/`。如果改的是 `workspace/studio/web/`，先测试，再加 `--export` 导出并打包；该选项会重建仓库中的前端差异文件，完成后检查 Git diff。

输出目录 `artifacts/20261120/` 中有四个发布文件：

- `console-web-20261120.tar.gz`
- `console-web-20261120.tar.gz.sha256`
- `install_console.py`
- `install_console.py.sha256`

**此包只更新网页，不包含 Studio 后端、robotd 或串口配置。** 后端更新需另行制作对应更新包。

### 安装到 A7Z

用 SCP / SFTP 将四个文件传到板端 `/tmp/`，然后在 Termius 执行：

```bash
cd /tmp
sha256sum -c console-web-20261120.tar.gz.sha256
sha256sum -c install_console.py.sha256
mkdir console-web-20261120
tar -xzf console-web-20261120.tar.gz -C console-web-20261120
/opt/microduck-studio/python/bin/python3.13 install_console.py \
  /tmp/console-web-20261120/bundle --base /opt/microduck-studio/app
```

校验失败就停止，解包请使用新目录。最后一条仅预览；确认版本匹配、在 Studio 中卸力并交还控制后，再安装：

```bash
sudo /opt/microduck-studio/python/bin/python3.13 install_console.py \
  /tmp/console-web-20261120/bundle --base /opt/microduck-studio/app --apply
```

安装器会备份并输出回滚命令。若因舵机不齐或设备状态不满足而拒绝安装，不要绕过检查。

## 2. 构建默认使用 HAT UART 的完整镜像

先准备 **Python 3.13、xz、debugfs、e2fsck**，以及 [镜像构建说明](image/README.md) 要求的基础系统镜像、固定 Studio 归档、robotd 产物、外部源码和 R17 运行时包。

```bash
cd /mnt/d/ws/microduck/microduck-replica/radxa-cubie-a7z/image
python3.13 create_image.py \
  --base ../os/radxa-a733_bullseye_kde_r6.output_512.img.xz \
  --output artifacts/cubie-a7z-duck-20261201-hat.img.xz \
  --release a7z-duck-20261201-hat \
  --servo-port /dev/ttyS2
```

- **HAT / 板载 UART：** `/dev/ttyS2` 是默认值，同步设置 robotd、Studio 和总线助手。
- **URT-2 USB：** 显式传入 `--servo-port /dev/ttyACM0`。
- 新镜像不包含旧设备的舵机会话文件；仍需完成本机标定。
- **I2S0 音频默认启用：** robotd 使用 `robot_i2s`，首次启动离线 DKMS 构建模块；
  随后加载声卡并准备 radxa 的 PulseAudio。UID 自动读取，不复制旧设备 cookie。
- 基础镜像须包含内核 `5.15.147-21-a733` 及匹配头文件、DKMS、编译器和音频依赖；
  缺失时构建会提前报错。具体包名、启动顺序、验证和回退见 [I2S0 音频说明](audio/README.md)。

产物为指定的 `.img.xz` 镜像。构建不会修改 A7Z；**烧录会替换系统卡内容**，先备份配置、标定和网络设置。

## 3. 常见区别

- `git commit / push`：保存和推送代码，不会更新设备。
- 网页更新包：仅替换前端，保留设备串口配置和标定。
- 完整镜像：按仓库中的默认配置生成系统，不会自动保留板端手工改动。
- 已有设备改用 ACM0：按 [URT-2 配置说明](studio/USB-URT2.md) 操作，无需为此安装网页包。

截至 2026-11-20：前端包已成功构建；ACM0 镜像配置已通过离线测试，但本机缺少完整构建输入，尚未生成新镜像。

2026-11-27：新增 I2S0 音频镜像集成。仓库默认配置与当前板端手工配置分别保留验证记录；
完整新镜像尚未构建和启动验收，不能据此认定开机音频或 INMP441 麦克风已通过。

1-2
1-3
2-4
3-5

11-12
11-13
12-14
13-15

5-15
14-0
## 2026-12-01：两天修复同步

见 [HAT 音频与手柄状态](audio/HAT-20261201.md)。新镜像默认 UART、kissqy HAT 麦克风、48 kHz PulseAudio、duck-echo 与只读手柄状态服务。基础镜像须预装 Vosk 依赖与中文模型，构建检查缺失就停止，首次开机不下载。

固定 A7Z 后端也已补上独立语音页面入口，前端包的后端校验值随之更新；旧后端应先补上此修复，不能跳过校验。网页包本身仍不携带后端、DKMS 或服务。没有生成或发布新镜像。
