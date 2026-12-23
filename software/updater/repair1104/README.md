# 1104 公版旧卡更新修复工具（#74）

适用于 Radxa ZERO 3W 的 1104 公版卡，已启用公版在线更新组件，网页提示“版本尚未登记”、更新按钮一直灰色。无需重刷，不依赖鸭子访问 GitHub。瑞莎 Cubie A7Z、香橙派 Orange Pi Zero 3W、星宸和其他主板、从未开通过在线更新的原始卡和自行改过更新服务的卡不在适用范围内。

本包是本地验证候选，尚未经过实体卡验收。先在备份卡试用。只使用可信来源的完整压缩包，运行前对照维护者另行给出的 ZIP SHA-256。内附校验清单只检查文件完整性。不要运行陌生人单独发来的脚本。

## Windows 使用方法

1. 保持供电，等软件、驱动更新结束。停止动作、录制、运动模型和标定，关闭所有 Studio 页面。电脑和鸭子连同一个局域网。
2. 将压缩包完整解压到本机，双击 Microduck-1104.cmd。输入鸭子当前的 IPv4 地址，例如 192.168.1.23。系统需要自带的 Windows OpenSSH 客户端。
3. 按 1 只检查或按 2 检查并修复。选 2 也会先识别旧脚本。首次 SSH 连接先核对主机指纹。输入 radxa 的 SSH 系统密码，可能需要输入多次，屏幕不会显示密码。工具不收集密码。
4. 等待约 1 到 3 分钟，期间不要断电。只有看到“修复完成”或“已有修复”才表示版本查询和本机健康检查通过。重新打开 Studio → 设置 → 软件更新，确认版本号，再点“检查更新”。本工具不会下载或安装新版本。

## 修完后怎么升级

- 如果网页刚查过版本，工具可能提示正在等待上次查询结束。保持所有 Studio 页面关闭，不要重复启动工具。超时仍无法确认空闲时先停止，检查是否有更新任务在进行。
- 能联网时，在 Studio → 设置 → 软件更新中检查更新，确认目标版本和安装提示。下载受阻时，可用电脑从项目正式发布页 https://github.com/fanhao375/microduck-replica/releases 取得对应的 .software-update.tar 文件。使用完整原包，无需解压。
- 打开“离线更新与缓存”，点“上传离线包”。只选正式软件包，例如 2026.12.20.software-update.tar。不要上传修复 ZIP、pyz、源码包或镜像。
- 等页面显示目标版本和“已验证”，核对后点“安装已验证的软件包”。安装期间保持供电。网页可能暂时断开，恢复后重新登录，确认软件版本和任务结果。验签失败或版本未变时保留报错，不要强制安装。
- 软件更新只升级网页和语音。配套驱动另行安装。回退网页和语音不会撤销本次主机修复。

## macOS、Linux 或手工操作

如在源码仓库阅读，请先运行 `python3 software/updater/repair1104/build.py dist`。以下命令仅从解压后的《使用说明.txt》复制，确保校验值已经填入。

在解压目录打开终端，将示例 IP 换成鸭子的 IP，逐行执行。

    scp repair-1104-health.pyz radxa@192.168.1.23:repair-1104-health.pyz
    ssh radxa@192.168.1.23

登录后先核对复制到 root 目录的文件并检查。下方命令整行复制。

    @COMMAND@--check

提示“命中旧版”时执行以下一行。

    @COMMAND@--apply

修复程序的 SHA-256 为 @SHA@ 。此值只针对 pyz 文件。默认执行 --check。Windows 菜单 1 和手工检查都会复制工具到卡上，检查模式不替换服务文件或重启服务。

## 结果和回退

- 命中旧版说明卡上还有 #74 的风险。修复时仅替换 /usr/local/lib/microduck-stock1104-online/health.py，保留严格的安装中身份检查。只重启 microduck-updater-engine 和 microduck-update-control。不会修改校准、密码、网络、模型、驱动或 Studio 软件。
- 显示“忙”或“状态未知”请等任务结束，退出动作和标定后再查。安装期间真正出现进程变化时应查安装日志，不要删 installing、伪造身份记录、强制重启服务或跳过健康检查。
- 组件不匹配、摘要异常、已修复但仍报错、SSH 连不上时请停止，把脱敏后的报错、镜像来源和软件版本交给维护者。不要发送密码、密钥或整份系统配置。
- 若写入后中断，保留自动备份 /var/lib/microduck-updater/health-before-74.py.bak。确认没有更新任务、两项服务在运行后，再选 2 可继续检查并完成挂载。结果未确认时不要接着升级。
- 只有在维护者建议恢复本工具留存的原文件时，才在 SSH 中执行下行。恢复会带回旧版的超时风险，不能降级 Studio。

    @COMMAND@--restore

本机检查通过后，如下载仍提示 curl (35) 或连接被重置，另查下载网络。这个工具不修复外网、Wi-Fi 或 SSH。不要关闭 TLS 或签名验证。

## 核对来源

- 问题记录 https://github.com/fanhao375/microduck-replica/issues/74
- 随包健康脚本来自公版 https://github.com/fanhao375/microduck-replica/blob/d0ab9f0b34fd9284665e60a330541cffdbedee73/software/updater/health.py
- source 目录含程序、构建脚本和测试。进入 source，运行 python3 software/updater/repair1104/build.py dist 可重建。授权说明见 source/LICENSE。
