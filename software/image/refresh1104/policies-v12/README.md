# Pollen Robotics v12 运动模型

[上游固定版本](https://huggingface.co/pollen-robotics/microduck-policies/tree/9a27b7ae49d1d1fadfaeb8e0a4a783514319d8dc)由 Pollen Robotics 发布。四个 ONNX 保持上游字节，适用 [Apache License 2.0](LICENSE.txt)。其余模型沿用各自的许可。用于瑞莎 Radxa ZERO 3W 的 1104 出厂镜像和[旧卡四项模型升级](../../../studio/V12_UPDATE.md)。

| 动作 | 文件 | SHA-256 |
| --- | --- | --- |
| 普通坐下／站起 | alpha_sitstand.onnx | a6f102d9fd655782ba85bfffe18175c34621da719cffcdd673be7982a06fc254 |
| 轮滑滑行 | roller.onnx | 7b581097a9bc4782a695fd7654edb0c565649ad593ae439563ddf4b2b2e8a8c7 |
| 轮滑下蹲 | roller_crouch.onnx | a1a084be240469c76ac9d3fa44d4792f16d4b1da60398b3ecd3cfc5e2244d990 |
| 手动轮滑起身 | roller_stand_up.onnx | ce894d30b3343036d499bfac1102bdaa58d59a21c1b58401ecb70fb6a2f63e0a |

[metadata.json](metadata.json) 摘录上游策略清单和 ONNX 元数据。[构建逻辑](../factory_policies.py) 沿用 HD-1910 部署接口，轮滑滑行幅度为 0.8，头部和腿部低通系数分别为 0.5 和 0.7。轮滑起身保留手动触发限制。2027.1.1 及之前的普通软件更新保留原模型。带有四项权重的新版签名包可在卸力后更新匹配的原厂模型。发布前须按[检查清单](../../../../docs/公版发布与旧卡升级检查清单.md)验收实机。
