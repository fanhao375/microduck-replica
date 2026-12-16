# IMX219 室内低增益补丁

> 只适用于下文指定的 0.15.2 源码。1104 公版可选驱动 control.69 基于 0.23.2，请勿用此补丁或旧版 mediad 覆盖。

适用于 Radxa ZERO 3W 上的单颗 IMX219，传感器模式为 1920×1080、30 fps，预览为 1280×720。适合静止或缓慢移动的场景。更长的曝光可能增加走动和转头时的拖影。未验证其他传感器、帧率或多摄像头版本。

## 工作原理

保留原有亮度目标 90、自动测光周期和曝光预算。仅当原算法请求 1200 行曝光、模拟增益寄存器 2816，且数字增益寄存器在 3300–4096 之间时，输出 1589 行曝光，并将数字增益换算为 `round(1200 × gain / 1589)`。此模式下曝光从约 23 ms 延长到约 30 ms。换算保持曝光行数与数字增益的乘积近似不变，实际亮度还受 ISP 处理影响。

| 原始数字增益 | 换算后 | 曝光行数 |
| ---: | ---: | ---: |
| 3299 | 3299 | 1200 |
| 3300 | 2492 | 1589 |
| 3540 | 2673 | 1589 |
| 4096 | 3093 | 1589 |

同一换算用于常规写入、定期重写和测光日志。日志显示目标值，硬件是否接受需要另行回读。驱动已报告缺少数字增益控制时跳过换算。原算法退出上述区间后直接使用原值。边界没有额外滞回，需观察临界照度下的快门切换。

## 应用与撤销

使用 [daemon-v0.15.2 的 exposure.rs](https://github.com/pollen-robotics/microduck/blob/8904b65d3628247069f8650d9dada12c67d77fee/mediad/src/exposure.rs)。与 [夜间曝光补丁](camera-night-exposure.md) 二选一，不叠加板端增益脚本或其他写入曝光的服务。只更新 Studio 不会启用补丁。

从复刻仓库根目录运行以下命令。需要 [夜间曝光说明](camera-night-exposure.md#应用与测试) 中列出的 Linux 构建依赖。

```sh
set -eu
patch_file="$PWD/software/firmware-overrides/mediad/indoor-low-gain.patch"
git clone --depth 1 --branch daemon-v0.15.2 https://github.com/pollen-robotics/microduck.git mediad-indoor-build
cd mediad-indoor-build
test "$(git rev-parse HEAD)" = 8904b65d3628247069f8650d9dada12c67d77fee
test "$(git hash-object mediad/src/exposure.rs)" = 0a0b7f4597941d1d2670176f11483a5f5d6f2255
git apply --check "$patch_file"
git apply "$patch_file"
git diff --check
cargo test --locked -p mediad --lib exposure::tests
```

按原项目流程编译并部署匹配的 `mediad`。在同一源码目录执行 `git apply -R "$patch_file"` 可撤销源码改动。已部署的设备需要还原原二进制文件或重新构建并部署。

## 验证记录与复测方法

- 在 ZERO 3W 1 GB 上，通过原厂媒体服务专用的 V4L2 调用脚本验证了同一换算。原请求为 1200 行、增益 3540，连续约 12 秒的 60 次回读均为 1589 行、增益 2673，预览约 30 fps。另一次 4096 → 3093 对比中，使用者主观观察到暗部颗粒减少。未测量信噪比。
- Rust 补丁已在固定基线上验证应用与撤销。独立编译曝光模块，用桩替代媒体管线和日志依赖，原有 15 项和新增 3 项测试均通过。完整 Cargo 构建、板端 Rust 二进制和运动场景仍待验证。
- 复测时固定机位和照明，分别记录暗部细节、高光、运动拖影、帧率及 `v4l2-ctl -d /dev/video0 -C exposure,analogue_gain,gain` 的回读。逐步增加和降低照度，确认能离开和重新进入低增益区间。保持画面静止至少 30 秒，覆盖定期重写。
- 关闭并重新打开预览后，若同一场景突然变暗，先在开流状态检查 `/proc/rkisp*` 的 `GAMMA_OUT`。测试板曾在重开时出现 Gamma 关闭。此补丁不处理 ISP 重初始化或浏览器滤镜。
