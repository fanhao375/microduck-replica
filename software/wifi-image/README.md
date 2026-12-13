# ZERO 3W 通过 Wi-Fi 更新系统

[Русский](README.ru.md) · [基础镜像构建](../image/README.md)

实验性选项，供 Radxa ZERO 3W 使用。系统可以装在 microSD 或 eMMC 上，不需要同时安装两种存储。普通镜像和早期没有 DATA 的固定 A/B 镜像都需要**先备份再整盘重刷一次**。首次安装会重建分区，不会迁移旧卡上的设置和标定。此后可以在 Studio 上传压缩包。

## 选择构建方式

| 放在四个路径参数前的选项 | 产物 |
| --- | --- |
| 不传或 `--standard` | 原来的单分区镜像，没有 OTA 服务和刷机入口 |
| `--ota KEY_DIR` | 首次安装镜像 `*-ota-install.img.xz` 和签名更新包 `*.img.duck` |
| `--ota-update KEY_DIR` | 只额外生成签名更新包，跳过安装镜像 |

三种方式都保留工作镜像和普通的 `microduck-replica-<标签>.img.xz`。首次启用 OTA 要烧带 **-ota-install** 的文件。网页刷机只收 **.img.duck**。原有的网页和语音软件更新仍然使用独立的 `.tar` 包。

## 构建

按照[镜像构建说明](../image/README.md)准备可信的 ZERO 3W 底图和已清理的 payload。使用支持 loop 设备的隔离 Linux 环境，安装 Python 3.11+、OpenSSL、util-linux、fdisk、e2fsprogs、xz-utils。脚本需要 root 权限挂载镜像。以下命令在仓库根目录执行。

```sh
BASE=/path/to/zero3w-base.img
PAYLOAD=/path/to/payload.tgz
STUDIO="$PWD/software/studio"
KEYS="$HOME/.local/share/duck-ota"
python3 software/wifi-image/keys.py "$KEYS"
sudo sh software/image/build-image.sh --ota "$KEYS" "$BASE" "$PAYLOAD" "$STUDIO" "$PWD/out-install"
(cd out-install && sha256sum -c *-ota-install.img.xz.sha256)
```

只在首次构建时生成密钥。选择仓库、Studio 和产物目录以外的新目录，离线保管并备份 `client.key`。板上只放证书 `client.pem`。使用同一证书的板会接受同一密钥签发的包，包括旧版本。换密钥或引导程序需要重新完整安装。

下次构建沿用原密钥，换一个空输出目录。`IMAGE_TAG` 可选，只允许小写英文字母和数字。若启用 `SOFTWARE_UPDATE_PACKAGE`，请按基础镜像说明同时传入整套组件参数，并用本分支的 Studio 制作该软件包。单独降级 Studio 可能会丢失刷机入口。

```sh
sudo IMAGE_TAG=v2 sh software/image/build-image.sh --ota-update "$KEYS" "$BASE" "$PAYLOAD" "$STUDIO" "$PWD/out-v2"
# 也可以显式要求普通单分区构建
sudo sh software/image/build-image.sh --standard "$BASE" "$PAYLOAD" "$STUDIO" "$PWD/out-standard"
```

## 选择更新模式

| 模式 | 结果 |
| --- | --- |
| Studio 默认更新 | 继续使用当前 DATA 配置，保留家庭 Wi-Fi、Studio 密码、蓝牙配对和兼容的标定。新系统首次启动会清除旧会话，需要重新登录。 |
| Studio 全新安装 | 首次启动在 DATA 中创建独立的出厂配置。原系统及其配置仍可用于手动回退。 |
| USB 或读卡器整盘覆盖 | 覆盖两个系统和 DATA。安装镜像在首次启动时重新创建分区。 |

写入前请先备份。全新安装后请连接 `Microduck-xxxx` 热点，设置 Studio 密码、配置网络、重新配对并检查标定。此后的普通更新会沿用新配置。两种网页更新均保留验签证书，不迁移 SSH 密钥和系统密码。旧配置仍占用 DATA 空间，全新安装不适合在转让设备前清除隐私数据。只有支持该选项的接收端才显示复选框。

## 整盘覆盖

先校验 `*-ota-install.img.xz`。通过 Linux 的 `blockdev --getsz`（整盘）或 RockUSB 的 `rkdeveloptool rfi` 获取目标介质的实际 512 字节扇区数并设为 `SECTORS`。同一标称容量的卡也可能不同。

```sh
(cd out-install && sha256sum -c *-ota-install.img.xz.sha256) &&
xz -dk out-install/*-ota-install.img.xz &&
seed=$(find out-install -name '*-ota-install.img' -type f) &&
python3 software/wifi-image/full_reset.py "$seed" full-reset.img \
  --sha256 "$(sha256sum "$seed" | cut -d' ' -f1)" --sectors "${SECTORS:?}"
```

脚本只生成新文件。稀疏镜像保留首次启动所需的原始分区表，后部补零至整盘长度。**写入将清除两套系统及全部设置。** 请核对目标设备和文件长度，保持供电。eMMC 在 Maskrom 模式加载匹配的 loader 后用 `rkdeveloptool wl 0 full-reset.img`；microSD 用读卡器逐扇区写入。不要跳过全零区域。覆盖逻辑扇区不能保证清除闪存保留区中的数据。

## 首次安装与网页刷机

1. microSD 按[烧录和第一次使用](../image/烧录和第一次使用.md)用读卡器和 balenaEtcher 写入校验过的 `*-ota-install.img.xz`。eMMC 先用 `xz -dk out-install/*-ota-install.img.xz` 解压，使用 ZERO 3W 对应的 loader，通过 USB-C 在 Maskrom 模式下整盘写入解压出的镜像。确认目标盘，不要手动改分区或同时插入同一镜像的另一个副本。
2. 从目标盘启动，保持供电。自动重启一次后系统会扩展 A，准备 B 和 DATA。连接 `Microduck-xxxx`，打开 http://10.42.0.1:8000/ 并配置家庭 Wi-Fi。设置 Studio 登录密码并登录。
3. 在受信任的局域网内打开 `http://duck-xxxx.local:8000/#/settings/updates`，替换为实际主机名或 IPv4 地址。优先使用已信任板上证书的 HTTPS。HTTP 不加密会话。局域网需允许 8000 和 8445 端口，请勿暴露到公网。
4. 停止动作并卸力，保证稳定供电。打开 **设置 → 软件更新 → 通过 Wi-Fi 刷机**。如需出厂设置，上传前勾选 **全新安装，不沿用当前设置**。点 **选择 .duck 固件包**，选 `out-v2/microduck-replica-v2.img.duck`，点 **上传并校验**。备用分区将被覆盖。上传到 100% 后仍需等待解压、写入和回读校验，完成后会显示 SHA-256。
5. 点 **选择新系统**，确认目标分区，再单独点 **重启鸭子**。无法确认运动已停止且已卸力时拒绝重启，排查后可以重试。一分钟后刷新，确认当前分区、家庭网络、手柄配对和标定，再恢复运动。

## 限制与恢复

- 只支持本项目的 RK3566 ZERO 3W 底图，GPT 单 ext4 分区从 16 MiB 开始，使用 extlinux 和 512 字节逻辑扇区。在线更新保留引导程序与 OTA 格式。其他主板未验证。
- BOOT 为 256 MiB，DATA 约占容量的 1/16，至少 1 GiB。剩下平分给 A 和 B，每个至少 6 GiB。建议 32 或 64 GB。16 GB 取决于实际容量和系统大小，安装时需要额外预留 256 MiB，更新前当前系统还要有压缩包大小加 512 MiB 的可用空间。压缩镜像上限 6 GiB。容量不足会导致初装失败。
- 两套系统共用 DATA，保存 NetworkManager 配置和状态、蓝牙配对、Studio 设置和密码、本地证书、机器人配置和标定。备份时保护这些私密数据。激活前检查出厂文件和用户 UID，无法保证所有未来版本的数据格式兼容。家中网络不可用时仍可能自动开启热点。
- 网络中断后先刷新分区状态。激活前仍从当前系统启动。激活后**不会自动回退**。新系统无法启动时，如引导控制台提供 extlinux 菜单，可选旧系统。也可在断电后通过 Linux 挂载 BOOT，把其 `/boot/extlinux/extlinux.conf` 第一行改为可用条目对应的 `default A` 或 `default B`。普通更新使用共享配置。全新安装后，旧系统仍使用旧配置。若 BOOT 或分区表损坏，请恢复备份。
- 找不到入口时，确认 Studio 版本，检查 `lsblk -f`、`systemctl status duck-data duck-image` 和 `journalctl -b -u duck-data -u duck-image`。不要手动格式化 DATA。

## 验证

```sh
python3 -m unittest discover -s software/wifi-image
# 需要 Playwright 和 Chromium
node software/wifi-image/test_studio.mjs
# 仅在有 loop 设备且 /var/tmp 空间充足的隔离 Linux 虚拟机执行
sudo TMPDIR=/var/tmp unshare -m --propagation private python3 software/wifi-image/verify_pair.py \
  out-install/*-ota-install.img.xz out-v2/*.img.duck --sectors 61194240
```

最后一项只写临时稀疏文件，验证扩容、DATA、写入 B 和切换启动项。引导、服务启动和重新连网仍需实机验收。
