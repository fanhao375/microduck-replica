# A7Z HAT 适配基准与识别

## 基准

2026-12-04 核对 Pollen 官方 `elec_RPI_Robot_HAT`：GitHub Releases 为空，
README 最新硬件修订为 **D1（2026-10-06）**。本实现固定到提交
`6de86283297e4c49a9da8312cd3395ab83c437e3`，不自动跟随未来未知硬件。

- [官方版本记录](https://github.com/pollen-robotics/elec_RPI_Robot_HAT/blob/6de86283297e4c49a9da8312cd3395ab83c437e3/README.md)
- [基准 PCB](https://github.com/pollen-robotics/elec_RPI_Robot_HAT/blob/6de86283297e4c49a9da8312cd3395ab83c437e3/elec_RPI_Robot_HAT.kicad_pcb)
- [提取的接线证据及 PCB SHA256](pollen-d1-evidence.json)
- [TLV320AIC3104 寄存器说明](https://www.ti.com/lit/ds/symlink/tlv320aic3104.pdf)
- [LSM6DSV16X WHO_AM_I](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf)

| 子系统 | 官方 D1 连接 | A7Z 配置 |
|---|---|---|
| Codec 控制 | J4 3/5，U2 TLV320AIC3104 | TWI7，`/dev/i2c-7`，0x18 |
| 音频时钟 | J4 12 BCLK、35 WCLK | I2S0 主机；codec 从机，BCLK 64fs PLL |
| 音频数据 | J4 40 → DIN，38 ← DOUT | I2S0 输出/输入 |
| 麦克风 | MK1 → C10 → U2 MIC2R | 右声道，20 dB PGA |
| 扬声器 | U2 LEFT/RIGHT_LOP → C1/C2、R1/R2 → U1 PAM8406D | 双声道 DAC，默认 −12 dB |
| 舵机 | J4 8 TX、10 RX；TX 经 R27/Q1 控制收发方向 | 沿用 `/dev/ttyS2` UART 初始化，无额外方向 GPIO |
| D1 识别辅助 | U12 LSM6DSV16X，R30 接地，SA0=0 | 只读 0x6a:0x0f，应为 0x70 |
| HAT EEPROM | U4 `DNP-CAT24C32HU4` | 默认不装配，不能依赖 EEPROM 获取板型 |

D1 使用板载 12 MHz MCLK 振荡器；本配置明确选择 BCLK 为 PLL 输入，
不依赖该晶振，也不占用 J4 36（D1 未连接）。

## 自动模式的准确含义

常规构建和快照构建默认 `A7Z_HAT_PROFILE=auto`。自动识别时只访问上述确定的 I2C 地址，
先检查 codec 页号、寄存器约束及非零 PLL J，再结合 D1 IMU WHO_AM_I 选择
`pollen-d1` 音频配置。寄存器读取包含地址指针传输；部分状态位可能读清。

**这是 D1 兼容组件组合的推断，不是对品牌、PCB 修订或接线的唯一识别。**
Codec 没有供本实现使用的唯一芯片 ID；WHO_AM_I=0x70 也不是整板唯一 ID。
状态文件始终保留 `board_identity_verified=false`。只有 I2C 地址应答不够；
未知响应、非 A7Z 主机、codec 被内核驱动占用或 I2C 故障均拒绝初始化。

D1 的 IMU 如果被硬件禁用，自动模式会拒绝选择；核对实物后可显式设为
`pollen-d1`。**已有 kissqy 用户须显式选择 `kissqy`**，不能因没有 D1 IMU
就自动把任意 0x18 设备当成 kissqy。两种显式模式仍检查 codec 寄存器约束。

```ini
# /etc/default/a7z-hat-audio
A7Z_HAT_PROFILE=auto
# 已核实的 kissqy 板改为：A7Z_HAT_PROFILE=kissqy
```

服务名称保留 `a7z-hat-mic.service`，兼容既有服务依赖；其描述与初始化已改为
Pollen 基准的 HAT 音频。`duck-echo` 必须等选定音频配置初始化成功才启动，
避免在失败后假报可用。它不是 USB 声卡或任意 HAT 的通用音频自动切换器。

```sh
# 已有 I2S0/TWI7 服务就绪时，仅探测，不写 codec 配置
sudo python3 /usr/local/sbin/a7z-hat-mic-init.py --probe
# 查看本次初始化证据（initialized 不等于真实听到声音/录到声音）
cat /var/lib/cubie-duck/hat-status.json
```

每次配置前保存 `/var/lib/a7z-hat-mic/codec-时间戳.json`，成功后读回校验；
失败尝试静音 DAC 并记录错误。并发初始化使用文件锁；不配置 IMU，不向舵机发送
探测或运动指令。失败快照用于人工诊断，不自动将任意寄存器快照回灌。

## 舵机与摄像头独立选择

- D1 UART 针脚和硬件自动收发方向与现有 A7Z 路径匹配，无须新增 D1 串口驱动。
  新镜像仍默认 `/dev/ttyS2`；USB URT-2 仍通过构建参数
  `--servo-port /dev/ttyACM0` 选择。不能根据发现 HAT 就覆盖用户的 USB 总线选择。
  TTL/RS485 连接器、舵机协议、波特率、电源、ID 和逐机标定仍须匹配；
  不能把 D1 检出当成总线通信或完整机器人运动已通过。
- 摄像头不是该 HAT 上的设备，不能通过 HAT 型号推断摄像头。
  [现有 A7Z IMX219 服务](../control/camera/runtime-preview/README.md)继续独立安装，
  本次未把它改成任意 CSI/USB 摄像头自动驱动，也未集成进整卡构建。
- D1 IMU 在本次仅用于识别特征，不代表 robotd 已支持该 IMU 的姿态融合。
  本次范围为舵机传输、扬声器、麦克风及其与摄像头适配的边界。

## 现有设备升级和回退

源码更新不会修改已经安装的机器人。升级时先备份初始化脚本、服务和
`/etc/default/a7z-hat-audio`，核对板型并保留/设置配置值，再安装对应新文件。
已有 kissqy 设备不能直接以默认 auto 替换后重启音频服务。
常规与快照构建可传入 `--hat-profile kissqy`。本项目的 preview6 定制同步构建默认选择已知的 kissqy 硬件，D1 可选 `--hat-profile auto`。显式选择 kissqy 时检查 0x18 的 codec，跳过 RevA 上未装配的 D1 IMU。安装依赖与 A7Z 内核限制见构建文档。

回退时恢复上述备份文件和配置并执行 systemd daemon-reload；音频重新初始化会
中断音频使用，应在空闲时执行。此功能不要求重启电机服务。

## 验证状态

已核对官方 D1 PCB 的上述连接，提供模拟 I2C 的成功、拒绝、重复初始化、
备份失败、写入失败与读回失败测试；这不等于 D1 实机验证。
待 D1 实物完成冷启动、听音、非零麦克风采样、双向舵机通信验收。
完整新镜像构建/首启仍待验证；本轮未远程安装、未重启机器人或触发运动。
