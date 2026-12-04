# IMX219 独立预览服务

2026-12-03 在 Cubie A7Z 上部署的 Python WebRTC 预览实现，对接 Studio 既有 8443 信令和 `media.video` 接口。采集使用厂商 VIN/ISP GStreamer 管线，输出 960×720、目标 15 fps，显示旋转 90°。服务支持一个活动预览会话，退出后释放采集。

## 文件与环境

| 文件 | 用途 |
| --- | --- |
| `camera_server.py` | WebRTC 信令、视频采集与 `/health` 状态接口 |
| `prepare.py` | 从板端 IMX219 DTBO 生成单路配置和运行时内核模块源码，再编译模块 |
| `camera-init.py` | 按 overlay → IMX219 → VIN 顺序初始化驱动 |
| `install.py` | 安装 DKMS、独立 venv 和两个 systemd 服务，修改前备份 |
| `requirements.lock` | 实机验证环境的 Python 依赖版本 |
| `verify_stream.py` | 连续建立两次本机连接，各解码 12 帧并保存末帧 |

实机内核为 `5.15.147-21-a733`，系统 GStreamer 工具为 `1.18.4-2.1`。使用板端带 `en-awisp` 支持的 v4l2src、匹配内核头文件、dtc 和 DKMS。Python 依赖在独立 venv 中准备；锁定环境包含 aiortc 1.14.0、aioice 0.10.1、pyOpenSSL 25.3.0、cryptography 46.0.3。

这些脚本保留本次实机部署路径：准备目录 `/home/radxa/imx219-repair-20261203`、服务用户 `radxa`、原始 DTBO `/boot/dtbo/cubie-a7a-radxa-camera-8m-219.dtbo.disabled`。复用时先核对这三项与板端软件版本。将文件放到准备目录，运行 `prepare.py` 生成模块输入，并在该目录准备安装了锁定依赖的 `venv` 后，再以 root 运行 `install.py`。安装脚本将 venv 移至 `/opt/a7z-camera-preview/venv`，备份写入 `/root/imx219-install-时间戳/`。

## 服务与验收

- `a7z-camera-init.service`：加载运行时 overlay，准备 `/dev/video0`。
- `a7z-camera-preview.service`：运行 `/opt/a7z-camera-preview/camera_server.py`，监听局域网 8443。
- Studio 中打开摄像头预览，检查画面、方向及重连；板端可通过服务 venv 运行 `verify_stream.py` 检查真实解码。

实机已完成两轮各 12 帧的 960×720 解码，用户确认浏览器预览正常。开机服务已启用；安装后的整机重启恢复与镜像集成待验证。服务面向可信局域网使用。

## 回退

停止并禁用两个相机服务，按安装备份恢复对应文件。移除 DKMS 使用 `dkms remove a7z-camera-runtime/1.0 --all`；运行时 overlay 在安全关机重启后清除。原 mediad 文件保留在原路径。
