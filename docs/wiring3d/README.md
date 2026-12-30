# Microduck 接线图（3D）

可旋转、逐步高亮的接线图：电池 → 香蕉板 → HUB → 腿 / 头 / IMU，摄像头、ToF、扬声器、HAT 各接口。

在线查看：<https://fanhao375.github.io/microduck-replica/wiring3d/>

本地打开（页面要加载模型，不能直接双击 `index.html`）：

```bash
cd docs/wiring3d
python -m http.server 8765
# 浏览器打开 http://127.0.0.1:8765/
```

## 说明

- 鸭子身体是站姿；线的颜色只用来区分；HUB 的前后位置、摄像头和 ToF 小板的外形为示意。
- 舵机接口位置取自 HD-1910 的 STEP 模型；HAT 接口位置取自 HAT 的 PCB 模型；香蕉板、HUB 的板面取自生产文件，外形和接口位置取自 PCB 工程。

## 对照实物接线

第 3、4、5、7、8 步有配图。点步骤标题旁的「看配图」即可翻看大图，点「打开原图」可在新标签页放大细节。电脑也可用左右方向键切图，按 Esc 返回。

第 5 步先看 [HAT D1 接口位置示意](figures/hat-d1.svg)，再看 [C1 实物标注](figures/hat-c1.png)。请先关机并断开电池和 USB 供电，按板上版本号和丝印找接口。J14 接 33 号舵机，J5 接 ToF。图中位置和线色仅供辨认，接线时逐一核对针号和信号名。可选 J6 灯板的适用范围见[灯控说明](../../software/studio/deploy/j6/README.md)。

感谢 [@qiwei-ma](https://github.com/qiwei-ma) 在 [PR #95](https://github.com/fanhao375/microduck-replica/pull/95) 中为这 5 步补充 8 张中文配图和接线说明。

- 作者根据装配照片制作了 HUB、舵机位置和摄像头锁扣图，并使用 AI 辅助标注和简体中文转换。C1 接口图基于商品照片标注。
- CSI 图中的两处实拍局部来自机械行者 Robo 的[《MicroDuck 安装指导书》](../MicroDuck-Installation-Guide.pdf)第 20 页图 05 和第 21 页图 06。
- 本次另绘 D1 接口示意图，位置和位号依据 Pollen Robotics 的 [D1 PCB](https://github.com/pollen-robotics/elec_RPI_Robot_HAT/blob/4478fdfb0d6c6766110776bfed44316884e94e52/elec_RPI_Robot_HAT.kicad_pcb)，并对照 [C1 PCB](https://github.com/pollen-robotics/elec_RPI_Robot_HAT/blob/23eab11927f95ceca0dfa35bf182caeb7db39ea0/elec_RPI_Robot_HAT.kicad_pcb)。示意图只标接口位置，未画针脚顺序。

## 模型和资料来源

| 内容 | 来源 |
|---|---|
| 鸭子机械模型 | Pollen Robotics Microduck 开源仿真模型（Apache-2.0），转成网页可用的格式 |
| HAT | Pollen Robotics 开源设计（Apache-2.0） |
| 主控 | Radxa ZERO 3W 官方 3D 模型 |
| 舵机 | 飞特 HD-1910-C001 官方 STEP |
| IMU 小板 | 本项目自研 |
| HUB、香蕉板 | 社区开源设计（Apache-2.0） |
| 三维引擎 | three.js（MIT） |
