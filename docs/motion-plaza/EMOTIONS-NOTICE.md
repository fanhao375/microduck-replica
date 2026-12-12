# 官方情绪的来源和许可

动作广场「官方情绪」一段里的 13 个情绪，作者是 **Pollen Robotics**。

- 来源：[pollen-robotics/microduck_emotions](https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd)，固定在提交 `431c73df8a9d3cb6b6067d09ced6c169fdfa59fd`。
- 许可：Apache-2.0，全文见同目录 [emotions-LICENSE.txt](emotions-LICENSE.txt)（和上游 `LICENSE` 逐字节相同）。上游没有 NOTICE 文件。
- 上游有 14 个情绪，这里收 13 个。装死（`play_dead`）没收：鸭子主程序没有它要的分关节姿态和卸力。

## 本站改了什么

- `motions/emotion-*/preview.mp4`：上游 `previews/<名字>.mp4`（官方在仿真里按关键帧做的演示），按鸭子的上下范围裁成正方形、缩到 540×540、重新编码。画面和声音没有别的改动。
- `motions/emotion-*/poster.webp`：同一段视频里取的一帧，同样裁剪。
- 每个文件的裁剪位置、取帧时间、上游视频和成品的 SHA-256 记在 [data/emotions-sources.json](data/emotions-sources.json)。重新生成：`python tools/import_emotions.py`。
- 中文名、说明文字、在复刻版上的用法是本项目写的。详情页里「官方原始文件」的链接直接指向上游那个提交。

视频里的鸭子是官方 Microduck 的外形。Apache-2.0 管的是上游发布的这些文件，不等于鸭子的机械设计也按 Apache-2.0 授权。

本站不是 Pollen Robotics 的官方站点。
