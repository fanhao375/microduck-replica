# 文档导航

[返回首页](../README.md) · [English](README.en.md)

按要做的事找资料。初次装机从「使用与装配」开始，研究推导和旧进展放在后面的归档里。

## 使用与装配

| 资料 | 内容 |
|---|---|
| [首次使用指南](上手指南/README.md) | [先按主板选镜像](../README.md#按主板下载镜像)，再看烧录、配网、标定和手柄设置 |
| [CAD 与打印件](https://github.com/fanhao375/microduck-replica-cad) | 飞特版 V3 拓竹打印工程、v2.2 设计源文件及 XL330 资料 |
| [BOM 采购清单](../BOM/README.md) | 2026-12-28 修订，33 项打印件、23 项外购件。轮滑轴承每套 8 个，调试线选同向 |
| [装配视频教程](../README.md#-装配视频教程) | 按部件分集的 B 站视频 |

## 软件与训练

| 资料 | 内容 |
|---|---|
| [Studio 网页中控](../software/studio/README.md) | 瑞莎 ZERO 3W [2026.12.28 正式版](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.28)，含三语界面、[J6 灯控](../software/studio/deploy/j6/README.md)和[随包动作恢复](../software/studio/studio/bundled-actions/README.md) |
| [镜像构建与发布](../software/image/README.md) | [1104 新卡镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104)预装 Studio 2026.12.28 和 control.69。其他主控使用各自的镜像 |
| [旧卡更新与恢复](../software/updater/stock1104/README.md) | 区分原卡首次准备和已开通后无法查询版本。另见[早期更新与语音说明](软件更新与语音使用说明-20261027.md) |
| [公版源码与驱动](../software/README.md#1104-公版源码) | 正式软件的构建提交、配套驱动的源码标签和版本对照 |
| [训练平台](../software/training-studio/README.md) | 浏览器演示、真实训练、评估和导出。查看[5 轮短训练验证记录](../software/training-studio/docs/verification.md) |
| [动作广场](motion-plaza/README.md)（[在线看](https://fanhao375.github.io/microduck-replica/motion-plaza/)） | 动作库网站：各动作的仿真预览、分解图、关节曲线，来源和验证到哪一步；预览版 |
| [训练工程](../software/training/README.md) | 训练环境与运行方法 |
| [跟着小鸭子学具身智能](https://github.com/fanhao375/embodied-ai-atlas) | 中文学习地图、复现实验、开源项目和原始论文 |
| [训练前数据清单](HD-1910训练前数据清单.md) | 几何、舵机、IMU 与实测项 |
| [软件来源与改动](软件来源与我们的改动.md) | 上游来源和本项目的修改 |
| [官方更新跟踪](官方更新跟踪.md) | 正式版、开发分支、待合并 PR、摄像头与情绪动作等更新，以及本项目适配建议 |

## 工具

[工具导航](../tools/README.md)：按烧卡、串口调试、资料和分析查找软件下载及使用说明。

- [Rufus 便携版与烧卡说明](../tools/rufus/README.md) · [飞特 FD、驱动与串口助手](../tools/飞特/README.md) · [飞特官方手册与 SDK](飞特资料/README.md)
- [网页舵机调试台](../tools/servo-web/README.md) · [HD1910M 测试工具](../tools/FeeTech_HD1910M_Servo/README.md) · [STS3215 测试工具](../tools/sts3215Servo_testtool/README.md)
- [IMU 协议检查](../tools/imu200/imu200.py) · [步态分析](../tools/gait-analysis/README.md) · [主板分析脚本](../tools/radxa/onboard-analysis/README.md)

## 电气与排障

| 资料 | 内容 |
|---|---|
| [电路板工程](../hardware/README.md) · [IMU 固件](../hardware/imu_to_dxl/README.md) | 工程文件、接线与固件验证范围 |
| [硬件入门](硬件入门.md) · [规格速查](硬件规格速查.md) | 各模块作用与参数 |
| [踩坑记录](../踩坑记录.md) | 现象、原因与解决方法 |
| [调试记录](../调试记录.md) · [构建日志](../构建日志.md) | 实机调试和机械装配过程 |

## 深入研究与归档

早期分析和采购记录保留原日期、方案及验证范围，装机时优先看当前指南与 BOM。

| 资料 | 内容 |
|---|---|
| [历史更新](历史更新.md) | 从首页移出的逐日更新 |
| [社区贡献与鸭友项目](社区贡献.md) | 贡献者署名、合并记录与社区项目 |
| [项目研究归档](项目研究归档.md) | 爆炸图、装配结构、关节参数、早期可行性与重现命令 |
| [硬件方案逆向](硬件方案逆向.md) | 电控推导及证据出处 |
| [执行器选型](执行器选型.md) · [紧固件反推](紧固件反推.md) | 舵机比较与孔位分析 |
| [电控采购分析](电控采购清单.md) · [机械采购分析](机械采购清单.md) | 早期选型、采购与成本记录 |
| [不打 HAT 的方案](不打HAT.md) | 替代方案与接线说明 |
| [生态导航](生态导航.md) · [社区动态](社区动态.md) | 上游资源、模型和社区信息 |
| [许可与署名](../NOTICE.md) · [模型使用条款](../software/image/overlay/usr/share/doc/microduck/模型说明.txt) | 各部分来源和使用范围 |
