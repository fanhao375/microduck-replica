# Microduck 动作广场

[返回文档导航](../README.md) · [软件总览](../../software/README.md)

复刻版（飞特 HD-1910）的动作库网站：看预览、挑动作、点进去看细节。纯静态页面，没有构建步骤，也不依赖后端。

**在线看：<https://fanhao375.github.io/microduck-replica/motion-plaza/>**

**现在是预览版。** 能看、能筛选、能下载已经放出来的模型文件。下载的包在 Studio「动作」页导入（2026.11.25 起的软件）；在 Studio 里直接从这里一键装的功能还没做。

## 官方情绪

首页「全部动作」下面单独一段，放 Pollen Robotics 的 13 个官方情绪（难过、委屈、好奇、疑惑、点头、爽快答应、摇头、不服气、生气、调皮、兴奋、不耐烦、大笑）。官方一共 14 个，装死没收：鸭子主程序没有它要的分关节姿态和卸力。

- 情绪不是动作模型，是一段头、身体、嘴的关键帧加一段叫声，由鸭子主程序自己播放，平衡还是走路模型在管。
- [Studio 2026.12.9](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.9) 起支持 13 个官方情绪。瑞莎 ZERO 3W 的 [1104 正式镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) 预装 Studio 2026.12.28 和 control.69。情绪文件随驱动安装到 `/var/lib/robot/emotions/`。在「动作」页选择「官方情绪」，无需下载动作包。
- 预览视频就是官方仓库里的演示（官方在仿真里按关键帧做的），这里只裁成正方形、缩小、重新编码，不是飞特鸭子的实拍。
- 来源、许可和改了什么见 [EMOTIONS-NOTICE.md](EMOTIONS-NOTICE.md)。重新生成：`python tools/import_emotions.py`（要 ffmpeg 和 numpy）。

## 怎么看

- 打开上面的在线地址；
- 把仓库拿到本地，直接双击 `index.html`；
- 或者双击 `本地预览.bat`，浏览器会打开 <http://127.0.0.1:8780/>（关掉那个黑窗口就停）。

三种方式效果一样。本目录在 `docs/` 下面，是因为这个仓库的 GitHub Pages 只发布 `docs/`，放在这里推上去就能在线看。

> 如果滚动字条不动、首屏的鸭子不自己转头、详情页的视频不自动播：那是系统里关了「动画效果」，页面按系统的意思保持静止。  
> Windows 在 设置 → 辅助功能 → 视觉效果 → 动画效果 里打开。鼠标放到卡片上播放预览不受这个影响。

## 目录

| 位置 | 是什么 |
|---|---|
| `index.html` | 首页 |
| `motion.html` | 详情页，地址后面带 `?id=动作名`，比如 `motion.html?id=crouch` |
| `data/motions.js` | **动作目录**。首页的卡片、数字、筛选、「还在路上的」，详情页的文字，都从这里来 |
| `data/emotions.js` | 官方情绪那一段的 13 个情绪，`tools/import_emotions.py` 生成，不要手改 |
| `data/curves.js` | 详情页的关节曲线和分解图的时间点，`tools/make_data.py` 生成，不要手改 |
| `motions/<动作名>/` | 每个动作的封面 `poster.webp`、预览 `preview.mp4`、分解图 `keys/`，有的还有实拍 `real.jpg` 和可下载的文件 |
| `assets/` | 样式、脚本、首屏鸭子和连拍的图 |
| `tools/make_data.py` | 从预览视频截分解图、从仿真轨迹算关节曲线 |

## 加一个动作

1. 准备封面 `poster.webp`（560×560）和预览 `preview.mp4`，放进 `motions/<动作名>/`。预览要么是模型在仿真里真跑出来的，要么是实拍，不要手摆关键帧。
2. 在 `data/motions.js` 的 `motions` 里照着现有的加一项。刷新页面就有了，数字和筛选会自己跟着变。
3. 跑一次 `python tools/make_data.py`，详情页就有「八个瞬间」。
4. 想要关节曲线：在 `tools/make_data.py` 的 `CLIP` 里加上这个动作对应轨迹的起止帧，再带 `--traj <放轨迹的目录>` 跑一次。轨迹格式写在脚本开头。

卡片上的两个标签要如实写：来源是内置、群友投稿还是开源仓库；验证到了哪一步（只有仿真、作者实机、我们实机验过）。没上过真机的动作不要写成能用。

## 「还在路上的」

在 `data/motions.js` 的 `plan` 里，一行一个。`stage` 三选一：`idea`（想好了还没训）、`training`（训练中）、`await`（等上真机）。练成一个，就把它从 `plan` 里删掉、加进 `motions`。

## 现在的边界

- 「怎么装」那一段写的是现在的装法：在这里下载，再到 Studio「动作」页导入。Studio 里直接从动作广场一键装还没做。
- [2026.12.28](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.28) 支持补装抖一抖、深蹲、跳跃、倒立。运动模式下卸力、策略停止且服务就绪后按安装记录处理，安装不会播放动作。跳跃与倒立需兼容驱动。升级前先检查 L3 和十字键左的绑定。[补装条件与恢复办法](../../software/studio/studio/bundled-actions/README.md)
- 能下载的：深蹲（Apache-2.0）、抖一抖、倒立（作者都同意公开）。抖一抖、倒立下载的就是软件更新里带的同一个文件，删掉了想要回来，下载后到 Studio「动作」页导入。跳跃只随软件更新装到鸭子上，不单独放下载。
- 深蹲的模型作者和我们都没上过真机。倒立、跳跃有实拍（仓库首页的动图），但还没在真鸭子上全面验过，容易摔。
- 预览用的是简化舵机的仿真回放，只能看出动作长什么样，不等于实机效果。跳跃的预览按训练时的设置（腿不滤波）跑；鸭子上的主程序给动作加的腿滤波是 0.7，仿真里这样跳落地会往前翻。
- 旧卡仅升级 Studio 会保留原驱动。情绪缺失时请先核对驱动和文件。预览由 Pollen Robotics 在仿真中录制，飞特实机的幅度和快慢可能不同。
- 字体用的是 Google Fonts。打不开的地方会退回系统自带的黑体，能看，但大标题没那么粗。

## 素材和模型的来历

| 内容 | 来历 | 许可 |
|---|---|---|
| 网页代码（`index.html`、`motion.html`、`assets/*.css`、`assets/*.js`、`data/`、`tools/`） | 本项目原创 | Apache-2.0 |
| 预览图和预览视频（`assets/img/`、除官方情绪以外各动作的 `poster.webp`、`preview.mp4`、`keys/`） | 用 Studio 网页里的那只 3D 鸭子渲染的仿真回放；鸭子的外形来自上游公开的仿真模型 | CC BY-NC-SA 4.0 |
| 官方情绪的预览和封面（`motions/emotion-*/`） | [Pollen Robotics / microduck_emotions](https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd) 提交 `431c73d` 的 `previews/`，裁剪、缩小、重新编码；详情页的关键帧和叫声直接链到上游 | Apache-2.0，许可全文 `emotions-LICENSE.txt`，来源和改动见 [EMOTIONS-NOTICE.md](EMOTIONS-NOTICE.md) |
| 实拍小图（`motions/roulade/real.jpg`、`motions/walk/real.jpg`） | 本项目参与者拍摄 | CC BY-NC-SA 4.0 |
| 实拍小图（`motions/handstand/real.jpg`、`motions/hop_stable/real.jpg`） | 从仓库首页的实拍视频 `assets/demos/2026-12-07-handstand.mp4`、`2026-12-07-jumping.mp4` 截的一帧 | CC BY-NC-SA 4.0 |
| 抖一抖、倒立的模型包（`motions/idle_chest/idle_chest.zip`、`motions/handstand/handstand.zip`） | 跟软件更新里带的同一个文件，逐字节相同（`software/studio/studio/bundled-actions/idle_chest.zip`、`more-motions/handstand.zip`） | 作者同意公开 |
| 深蹲模型（`motions/crouch/files/` 和 `crouch-leywl.zip`） | 原样取自 [Ley-WL/microduck-rl](https://github.com/Ley-WL/microduck-rl) 的 `models/crouch_hd1910_823g_3000`，提交 `4a4a34a5`；`policy.onnx` 的 SHA-256 与作者公布的一致 | Apache-2.0，许可全文和来源记录在同目录 |

内置的 6 个动作（走路、坐下 / 站起、捡东西、前滚翻、左右踢）是复刻镜像里自带的模型，这里只放了它们的仿真预览，没有放模型文件。跳跃也一样，模型只随 Studio 装到鸭子上；抖一抖、倒立随 Studio 装，也能在这里下载（见 [2026.11.27](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.11.27) 和 [2026.12.8](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.8) 的发布说明）。它们的作者和许可见[镜像里的模型说明](../../software/image/overlay/usr/share/doc/microduck/模型说明.txt)。
