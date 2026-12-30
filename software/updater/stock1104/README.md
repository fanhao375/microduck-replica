# 原版 1104 开通 Studio 在线更新

本页仅适用于瑞莎 Radxa ZERO 3W 的 1104 公版卡。

- 如果**从未开通过在线更新**，且当前软件为 `2026.11.4`、`2026.11.20-rc.1` 或 `2026.11.20`，先核对卡的来源，再按下方步骤首次准备。
- 如果**已开通但按钮持续灰色或版本未登记**，直接看[旧卡更新故障排查](#旧卡更新故障排查)。不要重跑首次准备工具。它也不接受 `2026.12.8`、`2026.12.9` 等后续版本。

## 验签并复制到板上

> 11 月 20 日发布的准备工具包含旧版 `health.py`。首次准备后即使看到“主机修复已生效”，也只说明当时的准备配置已经加载。重启或更新驱动后仍可能遇到 [#74](https://github.com/fanhao375/microduck-replica/issues/74)。

从 [2026.11.20 正式发布页](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.11.20) 取得首次准备工具 `prepare-stock-1104-online.pyz` 和同名 `.minisig` 签名，放在电脑的同一目录。通过 SSH/SCP 从这张 1104 卡复制 `/etc/microduck-updater/trusted_keys/release.pub` 到该目录。

在装有 minisign 的电脑终端或 WSL 中执行：

```sh
minisign -Vm prepare-stock-1104-online.pyz -p release.pub
sha256sum prepare-stock-1104-online.pyz
```

验签成功后，将 `.pyz` 复制到板上，在文件所在目录执行：

```sh
sudo install -d -m 0700 /root/stock1104
sudo install -m 0600 prepare-stock-1104-online.pyz /root/stock1104/
sudo sha256sum /root/stock1104/prepare-stock-1104-online.pyz
```

## 准备、重启并更新

1. 确认板上与电脑显示的 SHA-256 一致。让鸭子退出运动模型，结束舵机调试、IMU 标定和现有更新。
2. 在板上检查主机并暂存准备工具：

   ```sh
   sudo /usr/bin/python3 -I /root/stock1104/prepare-stock-1104-online.pyz --check &&
   sudo /usr/bin/python3 -I /root/stock1104/prepare-stock-1104-online.pyz
   ```

3. 看到“主机准备已暂存”后，将鸭子放稳，确认运动停止，再执行 `sudo systemctl reboot`。重连后再执行一次上述 `--check` 命令，确认出现“主机修复已生效”。
4. 打开 Studio → 设置 → 软件更新。在线检查发现正式版后，点击该版本的更新按钮。安装期间网页会短暂断开，重连后核对当前版本。也可在同一页面手动上传已签名的软件包。

**尚未开通、当前为 `2026.11.20-rc.1` 或正式版 `2026.11.20` 的卡**也可以按上述步骤首次开通。工具会核对当前签名发布包的套件清单、其中各文件与原版主机更新器。若系统已自动清理原版 `2026.11.4` 软件目录，工具通过板上保留的原版镜像清单识别这张卡。rc.1 用户在原有页面依次检查更新、下载并安装正式版。已经安装正式版的用户重启后即可通过该版本自带的按钮获取后续正式更新。

**撤销**需要先回到原版 `2026.11.4`。运行以下命令并正常重启，三个服务将恢复原版配置：

```sh
sudo /usr/bin/python3 -I /root/stock1104/prepare-stock-1104-online.pyz --restore-stock
```

若工具报告文件或配置摘要不符，请保留提示并核对卡的来源。曾在另一张卡上准备成功也需要在本卡独立验签、检查。

## 构建与生效范围

以下供维护者核对构建来源。先验签正式版套件，从 `2026.11.20.tar.zst` 读取 `suite-version.json` 的 SHA-256。复现 11 月 20 日发布的准备工具时，构建器和 `--ref` 都要使用该次正式软件的[源码提交](https://github.com/fanhao375/microduck-replica/commit/1549c752ea38e6b42aff31b4f1be9f7a3408d4b5)。在该提交的独立工作目录里执行以下命令。

```sh
tar --zstd -xOf 2026.11.20.tar.zst suite-version.json > stable-suite-version.json &&
suite_sha=$(sha256sum stable-suite-version.json | cut -d' ' -f1) &&
python3 software/updater/stock1104/build.py --ref "$(git rev-parse HEAD)" \
  --suite-manifest-sha256 "$suite_sha" prepare-stock-1104-online.pyz
```

原发布工具的 SHA-256 为 `41c5988ea4f711b106743b9538ff6fea221841aae06105ade00853c194279f07`。工厂原版来源是 `f215b658a4f24b669cf664b6381a559c61472009`。该版工具从 `a9ef4020a610fb7f4948ec49845e8d23c9fbb432` 取出 Studio 就绪检查函数和旧版 `health.py`。

当前[构建器](build.py)从指定提交读取 `health.py`。即使套件清单的摘要相同，换用其他源码提交也会改变准备工具的清单。请保留[安装器](install.py)的两项检查。

- `check_stock` 会核对已安装正式版的来源。如果工具引用的提交与原软件包的 `source_revision` 不同，检查会报“2026.11.20 来源与发布包不符”。
- `stage` 会核对既有准备目录。若 `manifest.json` 或其他配套文件不同，程序会拒绝覆盖。不要手工改写清单。

复查旧卡兼容性时，使用原发布工具的完整文件和原软件包的套件清单，分别验证上述两项检查。仅把测试样本中的 `health.py` 换成旧文件，无法覆盖真实旧包的差异。

准备目录位于 `/usr/local/lib/microduck-stock1104-online`。三个 systemd 配置链接先映射到各服务原有的配置，全部就绪后统一切换。迁移首版时核对其原始签名工具所安装的六个文件及三个服务配置。Studio 以普通服务用户启动，按原版物理目录和摘要选取准备好的应用模块、更新接口与两个静态文件。后续软件版本直接启动自身的 `run.py`，已安装签名引擎继续负责软件包验签、切换与回滚。

## 旧卡更新故障排查

仅适用于已经开通在线更新的瑞莎 Radxa ZERO 3W 1104 公版卡。安装时网页短暂断开属正常现象。若重连后仍显示“版本尚未登记”、更新按钮持续灰色，且 SSH 可连接，请检查更新服务是否报过以下错误。

```text
software health failed: robotd/padd process identities changed or were not recorded
```

即使只有按钮灰色、没有看到完整报错，也可以先做下面的只读检查。下载时的 `curl (35)` 连接重置要单独排查，不能据此判定脚本过旧。

普通 Studio 更新不会替换主机更新服务的 `health.py`。重启后进程记录可能丢失，驱动重启后记录也可能过期，旧脚本会因此卡在版本查询。若安装期间进程身份变化，更新服务仍须拦截本次安装。不要绕过检查，也不要在安装或回滚期间替换文件、重启服务或断电。

### 只读核对两份脚本

确认没有进行中的更新或回滚后，通过 SSH 在这张卡上执行。第一行摘要对应磁盘上的准备目录，第二行对应运行中引擎的挂载视图。

```sh
pid=$(systemctl show microduck-updater-engine.service -p MainPID --value) &&
  [ "${pid:-0}" -gt 0 ] &&
  sudo sha256sum /usr/local/lib/microduck-stock1104-online/health.py "/proc/$pid/root/usr/local/lib/microduck-updater/health.py"
```

| 两行 SHA-256 均匹配 | 下一步 |
| --- | --- |
| 旧版 `d2c08e3a74db6d658dfeb86e161f923513e1764dd5247ea706832c06c2378f97` | 保留两行输出，联系维护者确认适配的恢复方案。不要运行 11 月 20 日的准备工具或单独替换脚本。 |
| 修复版 `c818c91380c81f4a1abb2c8c03c49eb09a561af21b86ffffedf73a97a43d528f` | 无需重复替换。回到 Studio 核对当前版本并检查更新。若仍失败，保留报错和任务状态。 |

如果没有有效的 `MainPID`、读不到两行摘要、两者不同或摘要未知，请停止操作。两行不同可能表示引擎仍挂载着另一份文件。将板型、软件版本、命令输出及脱敏后的更新日志交给维护者核查，不要发送密码或密钥。

按维护者提供的方案恢复后，重新核对两行摘要。确认 Studio 能读出当前版本、“检查更新”能返回结果，再由用户决定是否安装。

### 社区单机记录

[PR #93 的贡献者](https://github.com/fanhao375/microduck-replica/pull/93)报告，2026-12-19 在一台瑞莎 Radxa ZERO 3W（1 GB）上，从 `2026.12.8` 升级到 `2026.12.9` 时遇到上述故障。该用户备份并替换旧版 `health.py`、重启更新服务后，软件包验证返回 `dry_run_passed`，安装返回 `completed / applied`，最终版本为 `2026.12.9`。

该记录仅说明这张卡的手工恢复结果，不能作为离线修复工具的实卡验收依据。相关问题见 [#74](https://github.com/fanhao375/microduck-replica/issues/74)。
