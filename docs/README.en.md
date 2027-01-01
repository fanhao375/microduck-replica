# Documentation

[Home](../README.en.md) · [简体中文](README.md)

Find resources by task. Start with first use and assembly; detailed investigations and earlier progress are archived below. Some linked guides are available only in Chinese.

## First use and assembly

| Resource | Contents |
|---|---|
| [First-use guide](上手指南/README.md) | [Choose the image for your board](../README.en.md#download-the-image-for-your-board) before flashing, Wi-Fi setup, calibration and gamepad setup |
| [CAD and print files](https://github.com/fanhao375/microduck-replica-cad) | Feetech V3 Bambu Studio print project, v2.2 design files and separate XL330 resources |
| [BOM shopping list](../BOM/README.md) | Revised Dec 28, 2026. 33 printed and 23 purchased items. Use eight skate bearings and a straight-through adapter cable. |
| [Assembly videos](../README.en.md#-assembly-videos) | Bilibili episodes grouped by subassembly |

## Software and training

| Resource | Contents |
|---|---|
| [Studio web console](../software/studio/README.md) | [2026.12.28 for Radxa ZERO 3W](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.28) supports three languages, [J6 lighting](../software/studio/deploy/j6/README.md) and [bundled motion recovery](../software/studio/studio/bundled-actions/README.md). |
| [Image build and release](../software/image/README.md) | The [1104 SD image](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) includes Studio 2026.12.28 and control.69. Use the image for your specific board. |
| [Existing cards and recovery](../software/updater/stock1104/README.md) | First-time setup and troubleshooting for the updater. See also the [archived update and local voice guide](软件更新与语音使用说明-20261027.md). |
| [Release sources and drivers](../software/README.md#1104-公版源码) | Studio build revision and matching source tags for the drivers |
| [Training workbench](../software/training-studio/README.md) | Browser demo, training, evaluation and export. See the [five-iteration test](../software/training-studio/docs/verification.md). |
| [Motion plaza](motion-plaza/README.md) ([open online](https://fanhao375.github.io/microduck-replica/motion-plaza/)) | Motion library site: simulated previews, key frames and joint curves per motion, with source and how far each is verified; preview release, Chinese only |
| [Training project](../software/training/README.md) | Training environment and commands |
| [Embodied AI Atlas](https://github.com/fanhao375/embodied-ai-atlas) | Chinese learning guide, experiments, open-source projects and original papers |
| [Pre-training data checklist](HD-1910训练前数据清单.md) | Geometry, actuators, IMU and measurements |
| [Software sources and changes](软件来源与我们的改动.md) | Upstream sources and project modifications |
| [Official upstream updates (Chinese)](官方更新跟踪.md) | Stable releases, development branches, pending PRs and implications for this replica |

## Tools

The [tool index](../tools/README.en.md) groups downloads and instructions by flashing, serial debugging, references and analysis.

- [Rufus portable and flashing guide](../tools/rufus/README.md) · [Feetech FD, drivers and serial helper](../tools/飞特/README.md) · [Feetech official manuals and SDKs](飞特资料/README.md)
- [Servo web console](../tools/servo-web/README.md) · [HD1910M tester](../tools/FeeTech_HD1910M_Servo/README.md) · [STS3215 tester](../tools/sts3215Servo_testtool/README.md)
- [IMU protocol checks](../tools/imu200/imu200.py) · [Gait analysis](../tools/gait-analysis/README.md) · [Onboard analysis](../tools/radxa/onboard-analysis/README.md)

## Electronics and troubleshooting

| Resource | Contents |
|---|---|
| [Board projects](../hardware/README.md) · [IMU firmware](../hardware/imu_to_dxl/README.md) | Engineering files, wiring and validation scope |
| [Hardware primer](硬件入门.md) · [Spec sheet](硬件规格速查.md) | Modules and parameters |
| [Pitfalls log](../踩坑记录.md) | Symptoms, causes and fixes |
| [Debug log](../调试记录.md) · [Build log](../BUILD-LOG.en.md) | Physical debugging and mechanical assembly |

## Research and archives

Earlier investigations and sourcing notes retain their original dates, configurations and validation limits. Use the current guide and BOM when building today.

| Resource | Contents |
|---|---|
| [Update history](update-history.en.md) | Earlier dated entries moved from the homepage |
| [Community contributions and projects](community-contributions.en.md) | Credits, merged work and community projects |
| [Project research archive](project-research-archive.en.md) | Exploded drawings, structure, joint data, early feasibility and reproduction commands |
| [Hardware teardown](hardware-teardown.en.md) | Electronics analysis with evidence |
| [Actuator selection](actuator-selection.en.md) · [Fastener reconstruction](fastener-reconstruction.en.md) | Servo comparisons and hole-feature analysis |
| [Electronics sourcing](电控采购清单.md) · [Mechanical sourcing](机械采购清单.md) | Earlier component selection and cost records |
| [Alternative to the HAT](不打HAT.md) | Alternative hardware and wiring |
| [Ecosystem map](ecosystem.en.md) · [Community intelligence](社区动态.md) | Upstream resources, models and community information |
| [Progress notes](../PROGRESS.md) | Recorded decisions and open work |
| [Licensing and attribution](../NOTICE.md) · [Model terms](../software/image/overlay/usr/share/doc/microduck/模型说明.txt) | Sources and permitted uses |
