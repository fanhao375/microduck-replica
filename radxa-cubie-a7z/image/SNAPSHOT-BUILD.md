# A7Z 实例快照构建

此入口用于已有 A7Z 实例的程序、模型及 Studio Python 环境。它是独立的输入模式，不将重新打包的快照视为原始 R17/Studio 发布归档；不需要原外部 Studio Git 工作区。应用使用快照中的部署版本，当前源码中尚未部署的 Studio 修改不会自动进入镜像。

原固定发布归档入口保持不变。快照模式必须同时提供四个参数，缺少或校验失败会在解压底图前停止：

```bash
python3.13 create_image.py \
  --base /path/to/radxa-a733_bullseye_kde_r6.output_512.img.xz \
  --output /path/on/linux/cubie-a7z-duck-snapshot.img.xz \
  --release a7z-duck-snapshot \
  --servo-port /dev/ttyS2 \
  --device-snapshot /path/to/device-resources.tar.gz \
  --snapshot-sha256 <已核验的快照SHA256> \
  --voice-resources /path/to/resources \
  --voice-manifest-sha256 <已核验的resources-manifest.json的SHA256>
```

快照内顶层为 `runtime/`、`studio/` 和 `snapshot-manifest.json`。清单记录每个普通文件的路径、大小、SHA256，或符号链接目标。构建拒绝重复成员、路径越界、符号链接父目录和哈希/清单不一致；普通文件权限规范为 0644/0755。robotd 仍须符合 A7Z 固定摘要，原生程序须为 AArch64。通用 `robotd-profile.toml` 和未标定的 `hd1910-calibration.template.toml` 必须包含在快照中。

语音资源由 `software/image/voice_resources.py` 准备，完整清单、cp313/ARM64 目标及原生库均校验。资源进入 `/opt/duck-echo/`，镜像内语音服务和首启导入检查使用 Studio 的 Python 3.13，避免系统 Python ABI 不一致。基础系统内核、头文件及音频依赖检查保持启用。

新镜像重新生成未标定配置、commissioning 服务和设备身份初始化，不采集现有设备 `/etc`、`/var`、网络凭据、标定授权、SSH 密钥或 PulseAudio cookie。启动不自动授权运动。镜像内 `device-snapshot-manifest.json`、`voice-resources-manifest.json`、`image-release.json` 和最终镜像 sidecar 保存输入来源和摘要。快照构建不等同于从源码重建二进制。

历史快照是 preview6 同步构建的底座。当前整卡候选版请按照[同步构建说明](ORIGIN-SYNC.md)重建，快照入口本身不会自动升级到 preview6。
