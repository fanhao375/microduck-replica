# 舵机参数文件

| 文件 | 来源 | 许可 |
|---|---|---|
| `feetech_hd1910_7_4V_m6.json` | 飞特 [ftservo/ftservo-bam](https://gitee.com/ftservo/ftservo-bam) `bam/params/feetech_hd1910_7_4V/m6.json`，提交 `79eff6d`（2026-09-26），原样保存 | Apache-2.0 |

SHA-256：`81a441fb921130bcc9bcfbd9ee0c77e3c38d9ab758bc7e0559fb029c436355ba`（与
[docs/HD-1910-M6参数来源.md](../../../docs/HD-1910-M6参数来源.md#飞特官方-hd-1910-bam) 记录一致，
`tests/test_constants.py` 会检查）。

这份参数配飞特自己的 `HD1910Actuator`（`bam/feetech/actuator.py`）：
`duty = clip((q* - q) × kp × 0.163, ±0.97)`，没有限流、没有目标限速。它和 Isaac Lab 的 BAM
驱动一一对应（`error_gain=0.163`、`max_pwm=0.97`、`max_current=0`），不需要像陆吾那份一样
折算 STS3215 的增益比。`q_offset` 和 `command_delay` 训练时不用（延迟由任务配置的 3–6 步另设）。

陆吾那份（`1910_m6.json`）在 mjlab 训练工程里：`../training/src/mjlab_microduck/robot/hd1910/`。
两份哪份更接近真机**还没在台架上验证**。
