# ZERO 3W 的 1104 出厂镜像刷新

发布前先完成[公版发布与旧卡升级检查清单](../../../docs/公版发布与旧卡升级检查清单.md)。同时核对最终压缩镜像、实际挂载的更新脚本和旧卡原地升级，尤其是重启后仍能读取版本的 #74 回归。

### 预装与读回

构建器只扩展从固定摘要底图解出的工作副本。原卡的 GPT 根分区只剩约 101 MiB，公版签名包预检需要约 151 MiB。副本尾部增加 320 MiB，保留分区起点和标识，迁移 GPT 备份并扩展 ext4。任何检查失败都丢弃本轮临时成品，不能关闭升级器的空间检查。构建环境需提供 `fdisk` 包中的 `sfdisk`。

安装软件后，按同一公版源码的 [驱动清单](../../studio/deploy/controller_bundle.py) 核对原厂 control.48，再从签名套件预装 control.69。包含七个程序和服务、模型、情绪文件等共 58 项。为 autod 和 mapd 建立系统账户，写入出厂标记。只读复查最终压缩镜像中的每一项、文件权限、出厂标记、四个随包动作和可选 J6 资源。镜像不启用灯控，也不在构建时驱动舵机。首次进入兼容的空闲状态后，Studio 在设备上补装动作。已有卡的软件更新仍保留正在使用的驱动和独立服务。

新卡始终从 [1104 镜像发布页](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104)下载。页面显示镜像内的正式软件版本、镜像 SHA-256，以及原版 1104 卡首次升级的方法。烧录文件名固定为 [microduck-replica-20261104.img.xz](https://github.com/fanhao375/microduck-replica/releases/download/microduck-replica-image-20261104/microduck-replica-20261104.img.xz)。1104 表示 Radxa ZERO 3W + 飞特 HD-1910 的整卡底图。已经烧好的卡继续由用户在 Studio 中确认软件更新。

每次刷新整卡镜像时，构建器自动安装 [Radxa ZERO 3W 的 AIC8800D80 SDIO 驱动与固件](../radxa-zero3w/README.md)。普通 Studio 软件更新不包含这个内核驱动。镜像构建记录中的 `radxa_sdio_sha256` 可用于核对三个模块及 D80 U02 固件。

### 坐站与轮滑模型

> 这里记录下一版的构建要求。[1104 正式镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104)目前预装 Studio 2026.12.28 和 control.69，仍使用原来的坐站与轮滑模型。新方案仅完成离线验证，普通软件更新保留旧卡的模型和按键。

瑞莎 Radxa ZERO 3W + 飞特 HD-1910 的新卡构建使用 [Pollen Robotics v12 的四个模型](policies-v12/README.md)。构建前核对底图配置和原模型摘要，构建后读回压缩镜像，检查模型、部署文件、配置与清单。签名软件内的动作页、语言文件和模型查询代码必须与构建源码一致。若定时任务选中旧软件，构建会停止，请先检查软件版本。

旧卡升级到 2027.1.2 时，使用 control.69 且整组匹配原厂版本的卡可在普通行走模式、卸力后[自动备份和更新四个模型](../../studio/V12_UPDATE.md)。自定义模型和手柄设置保持原样。动作页按主程序实际加载的完整 SHA-256 显示「官方 v12」。普通捡东西和轮滑下蹲共用运行槽，动作页按模式显示。轮滑起身仅在确认倒地后通过手柄触发，请在手柄设置中查看或绑定该功能。

## 触发与选择版本

维护者正常发布公开的 `microduck-software-vX.Y.Z` 正式软件及完整的 `X.Y.Z.software-update.tar` 后，发布事件会唤醒默认分支上的 **Refresh public 1104 factory image**。它检查所有发布页，按三个整数比较软件版本，只选择最新的已公开正式版。草稿、预发布、RC 和镜像标签均会跳过。GitHub 的 Latest 徽标可以继续指向烧卡页。

默认分支每六小时复查一次，可补上旧标签缺少通知工作流、GitHub 抑制同一令牌触发后续工作流等情况。如果镜像已经是该正式版且附件摘要一致，流程会在下载底图之前结束。也可以从 Actions 选择该工作流，在 `master` 上点 **Run workflow**。CI 在同一时间只发布一份镜像。发版期间请让当前流程完成，再手工修改该发布页或附件。

## 输入和验收

| 输入 | 来源和校验 |
| --- | --- |
| `factory-1104-source.xz` | 固定放在 1104 发布页的原始底图。SHA-256 为 `f9970ec551bcddbeeae9748b0ce38f36450fa1497618c07920723849f975aa78`。每次从这份底图开始。 |
| `prepare-stock-1104-online.pyz` 和 `.minisig` | 来自 [2026.11.20 正式软件发布页](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.11.20)。构建器核对固定工具摘要，用底图内置公钥验签。 |
| `X.Y.Z.software-update.tar` | 来自当次正式软件发布。构建器验证签名清单、软件负载和版本，发布器将实际包摘要与 GitHub Release 附件摘要比对。 |

构建在只读仓库权限的独立 Linux runner 上执行。它在离线底图副本上运行原 ARM 升级引擎，再重新解压最终镜像，检查文件系统、运行文件和 ARM Studio 服务。`1104-build.json` 记录实际执行的检查、软件源码提交，以及各输入和镜像的 SHA-256。实物烧卡、首启、热点切换及运动测试需另行记录。

具有仓库写权限的作业仅调用默认分支同一提交中的发布器。它从本次构建按 artifact ID 取回镜像、镜像 SHA-256 文件及构建记录，把这些文件作为数据读取。标签提交、软件包和准备工具中的代码都在读权限的构建阶段处理。

## 旧卡更新故障 #74

1. 继续使用原签名准备工具。核对公钥、签名、工具摘要和完整暂存目录。准备清单中的 `health.py` 记录的是 11.20 的输入，保留原值。
2. 在离线镜像副本中，使用[原卡准备代码](../../updater/stock1104/install.py)把已知旧脚本原子替换为[公版健康检查](../../updater/health.py)。只接受[已审核的摘要](../../../docs/公版发布与旧卡升级检查清单.md)。将实际文件摘要写入镜像内的 `factory-preload.json`。
3. 重新解压交付镜像，只读检查原准备工具的其余文件、活动链接、服务配置和脚本原始字节。核对旧卡修复工具能识别出相同软件版本和已修复状态。读回失败时不输出成品。上传前再次核对 `1104-build.json` 的 `updater_health_sha256`。同版本远端记录缺少或不符合该项时停止，保留当前下载供人工核查。

普通 Studio 升级保留卡上独立更新服务。遇到版本查不到、更新按钮变灰，先看[旧卡恢复说明](../../updater/repair1104/README.md)和[验收范围](../../../docs/1104-旧卡更新修复验收.md)。不要在 A7Z 上运行此工具。

**驱动预装与回读。** 12.20 镜像曾另做 control.69 预装。现在 [构建器](build.py)调用 [出厂预装程序](factory_control.py)安装配套驱动，并在最终镜像上再次核对。请将 `1104-build.json` 中的 `factory_controller`、出厂标记、程序摘要和[公开源码版本](../../README.md#1104-公版源码)逐一对照。发布器无法识别源码组合时会停止上传，公开下载、旧卡升级和实机结果仍需分别验收。

## 首次启动的 journald 检查

在已发布的 2026.12.9 ZERO 3W 1104 镜像中，`/etc/systemd/journald.conf` 含有 1,431 个 `0xff` 字节。systemd 可能因此在读取 drop-in 之前停止解析。构建时仅把这一已知损坏内容替换为有效的 `[Journal]` 空节，保留有效的主配置和现有 drop-in。构建器重新解压并只读挂载交付镜像，逐字节核对主配置。其他损坏内容需要人工检查。

默认继续把内核日志写入 journal。若要单独排查内核日志洪泛，可在实验卡的 `/etc/systemd/journald.conf.d/90-microduck-read-kmsg-test.conf` 中加入 `[Journal]` 下的 `ReadKMsg=no`，然后重启。此设置只停止 journald 读取内核消息，`dmesg` 在本次启动仍可读取内核环形缓冲区。删除该文件并重启即可恢复。对照测试应使用同一份已修复的主配置，仅改变此 drop-in。此设置未作为出厂默认项。

## 本地复现与发布

在有 loop、ext4、overlayfs 和网络命名空间支持的 Linux 上运行。安装 `python3`（3.10 或更高）、`gh`、`qemu-user-static`、`minisign`、`xz-utils`、`zstd`、`e2fsprogs`、`util-linux`、`iproute2`、`build-essential`、`gcc-aarch64-linux-gnu`、`binutils-aarch64-linux-gnu`、`kmod`、`curl`、`ca-certificates` 和 GNU tar。工作目录需容纳两份展开的底图、输入和输出，放在 Linux 本地文件系统中。下面从已审核的默认分支检出目录运行，使用已登录的 `gh`。

```bash
set -euo pipefail
repo=fanhao375/microduck-replica
image_tag=microduck-replica-image-20261104
tool=software/image/refresh1104
version=$(python3 -I "$tool/publish.py" candidate)
if [ -z "$version" ]; then echo '1104 镜像已是最新正式版'; exit 0; fi
job=$(mktemp -d)
mkdir "$job/input"
gh release download "$image_tag" -R "$repo" -D "$job/input" -p factory-1104-source.xz
gh release download microduck-software-v2026.11.20 -R "$repo" -D "$job/input" \
  -p prepare-stock-1104-online.pyz -p prepare-stock-1104-online.pyz.minisig
gh release download "microduck-software-v$version" -R "$repo" -D "$job/input" -p "$version.software-update.tar"
sudo python3 -I "$tool/build.py" \
  --base "$job/input/factory-1104-source.xz" --package "$job/input/$version.software-update.tar" \
  --prepare "$job/input/prepare-stock-1104-online.pyz" --version "$version" \
  --out "$job/out" --work "$job/work"
python3 -I "$tool/publish.py" check --version "$version" --out "$job/out"
```

`check` 只读远端信息。确认本地结果后，使用对该仓库有 Contents 写权限的账号执行发布操作。

```bash
python3 -I "$tool/publish.py" promote --version "$version" --out "$job/out"
```

## 发布中断的恢复

发布器先上传临时附件，在 GitHub 核对所有新文件摘要，并重新确认这仍是最新正式软件版本。然后将旧附件暂存，逐一换入固定文件名，核对公开附件后更新页面并清理临时文件。GitHub 逐个修改附件名称，切换的短时间内自动下载者可能需要重试。页面显示的镜像摘要和同名校验文件都应与下载文件相符。

`SHA256SUMS.txt` 覆盖当前镜像、构建记录、镜像校验文件、固定底图及保留的许可和历史附件。校验清单自身的摘要记在发布页的 HTML 注释中。首次迁移时先上传固定底图并归档原版说明、旧 manifest 和验收文件，再执行发布。

上传或改名中断时，使用同一份输出重新运行 `promote`，或在 Actions 中重新运行失败的作业。发布器按摘要复用已上传的文件，核对全部固定名称后再移除暂存附件。若更新的软件版本已经公开，重新运行完整工作流以构建新版本。如果同一正式软件版本的软件包摘要发生变化，需以新版本正式发布。
