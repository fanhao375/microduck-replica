# Microduck 复刻

**简体中文** · [English](README.en.md) · [Русский](README.ru.md)

瑞莎 ZERO 3W 的 [Studio 2027.1.2](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2027.1.2) 默认使用中文。可在「设置 → 界面语言」切换到[英文或俄文](software/studio/docs/i18n.zh.md)。

基于 [Pollen Robotics Microduck](https://pollen-robotics.com/microduck/) 的第三方整机复刻项目。**飞特 HD-1910 + Radxa ZERO 3W 主线已完成整机复刻并通过实机验证**，提供采购、打印、装配、标定、控制和训练资料。[查看实机动作](#鸭子现在的样子) · [当前完成范围](#现在做到哪了)。

**[下载《MicroDuck 安装指导书》PDF](https://github.com/fanhao375/microduck-replica/raw/refs/heads/master/docs/MicroDuck-Installation-Guide.pdf)**（机械行者 · 2026-12-14 · 24 页，约 28 MB） · [观看 12 集装配视频](#-装配视频教程)

**[fanduck 安卓 App](https://github.com/fanhao375/microduck-replica/releases/tag/fanduck-v1.0.46)** · 感谢 [@Liangjin5437](https://github.com/Liangjin5437) 开发并开源。安装前请先看 [1.0.46 试用注意事项](software/fanduck-app/README.md#before-use)，尤其是摇杆切换、断开连接和 IMU 标定。

## 按主板下载镜像

先看主板丝印，再下载对应镜像。**Radxa ZERO 3W（瑞莎）** 和 **Orange Pi Zero 3W（香橙派 A733）** 名称相近，各用各的 SD 卡镜像。

| 主板 | 镜像下载 | 首次使用 |
|---|---|---|
| **Radxa ZERO 3W** | [ZERO 3W · 1104 镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) · [旧版正式镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261027) | [ZERO 3W 烧录与配网](software/image/烧录和第一次使用.md) · [Radxa 无线驱动与验证](software/image/radxa-zero3w/README.md) |
| **Radxa Cubie A7Z** | [下载 A7Z RC1 社区候选版（.img.xz）](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz) · [SHA-256](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz.sha256) | [RC1 烧录与配网](radxa-cubie-a7z/image/README.md) · [作者发布说明](https://github.com/qianruiluo/microduck-replica-a7z/releases/tag/a7z-duck-image-20261212-rc1) |
| **Orange Pi Zero 3W（香橙派 A733）** | [香橙派 R2 预览镜像](https://github.com/Liangjin5437/microduck-replica/releases/tag/orangepi-zero3w-20261112-r2) | [首次开机前修正 Studio 设密](software/orangepi-zero3w/image/README.md) · 主控默认只读，实板首启与运动待验证。 |
| **SigmaStar（星宸）板卡** | 适配筹备中，暂未发布镜像 | [适配协作分支](https://github.com/fanhao375/microduck-replica/tree/community/sigmastar) · 具体板型、烧录和首次启动说明待补充。 |

**瑞莎 ZERO 3W 新卡**下载上表的 1104 镜像，预装 Studio 2027.1.2 和 control.69。**已有 1104 卡**在 Studio → 设置 → 软件更新 检查并确认安装。配套驱动按需单独安装，已用 control.69 可跳过。最初的 1104 卡若从未准备过在线更新，先运行一次准备工具并重启。[原卡首次准备说明](https://github.com/fanhao375/microduck-replica/blob/microduck-software-v2026.11.20/software/updater/stock1104/README.md)

**瑞莎 ZERO 3W 旧卡查不到版本、更新按钮一直灰色**　1104 镜像自 2026.12.20 起已修复 [#74](https://github.com/fanhao375/microduck-replica/issues/74)。旧卡仅升级 Studio 仍可能保留旧的独立更新服务。请先看[适用范围和恢复步骤](software/updater/repair1104/README.md)及[验收记录](docs/1104-旧卡更新修复验收.md)。当前提供源码供备份卡验证，尚未正式发放离线 ZIP。

**飞特 HD-1910 版本已完成整机实机验证：站立、行走、前滚翻后起身均已跑通。** 主线使用 **15 颗飞特 HD-1910 舵机**，提供可烧录的**复刻镜像**和 **Microduck Studio 网页中控**，通过手机或电脑浏览器完成配网、标定和遥控。

**首次上手流程已在实机跑通：** 烧录镜像 → 热点配网 → 舵机与 IMU 标定 → 配手柄、测试急停 → 站立行走。[查看实机验证记录](docs/历史更新.md#最近更新)

**接线图（3D，可旋转，逐步高亮）：** [在线查看](https://fanhao375.github.io/microduck-replica/wiring3d/)。电池 → 香蕉板 → HUB → 腿 / 头 / IMU，摄像头、ToF、扬声器、HAT 各接口，按步骤看清每根线接哪里。

**[动作广场](https://fanhao375.github.io/microduck-replica/motion-plaza/)**　先看仿真回放，再按各动作说明选择随包安装或下载导入。13 个官方情绪随配套驱动提供。

## 鸭子现在的样子

**实机动作展示**：倒立、跳跃、前滚翻与起身、桌面行走。倒立与跳跃于 2026-12-07 补充展示。

<table>
<tr>
<th align="center" width="280">倒立</th>
<th align="center" width="280">跳跃</th>
<th align="center" width="280">前滚翻与起身</th>
<th align="center" width="280">桌面行走</th>
</tr>
<tr>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-12-07-handstand.mp4"><img src="assets/demos/2026-12-07-handstand.gif" alt="飞特版鸭子头部着地倒立，双脚抬起保持平衡" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-12-07-jumping.mp4"><img src="assets/demos/2026-12-07-jumping.gif" alt="飞特版鸭子在垫子上起跳并落地" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-10-24-roll-and-rise.mp4"><img src="assets/demos/2026-10-24-roll-and-rise.gif" alt="实机完成前滚翻后重新站起" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-10-24-walking.mp4"><img src="assets/demos/2026-10-24-walking.gif" alt="飞特版鸭子在桌面上迈步行走" width="260"></a></td>
</tr>
<tr>
<td align="center" nowrap><a href="assets/demos/2026-12-07-handstand.mp4">点击查看完整视频（MP4，约 6 秒）</a></td>
<td align="center" nowrap><a href="assets/demos/2026-12-07-jumping.mp4">点击查看完整视频（MP4，约 6 秒）</a></td>
<td align="center" nowrap><a href="assets/demos/2026-10-24-roll-and-rise.mp4">点击查看完整视频（MP4，约 8 秒）</a></td>
<td align="center" nowrap><a href="assets/demos/2026-10-24-walking.mp4">点击查看完整视频（MP4，约 6 秒）</a></td>
</tr>
</table>

左右滑动查看更多动作。动图为无声预览，点击动图或 MP4 链接查看完整画面和声音。

**[按主板下载镜像](#按主板下载镜像)** · **[首次使用指南（PDF / 网页）](docs/上手指南/README.md)** · **[CAD 与打印件（飞特 V3 · 12-29）](https://github.com/fanhao375/microduck-replica-cad#下载)** · **[装配教程](#-装配视频教程)** · **[BOM 采购清单](BOM/README.md)** · **[硬件工程](hardware/README.md)**

---

### 适用版本

- **飞特 HD-1910 + Radxa Zero 3W**：使用本仓复刻镜像和 Studio 网页中控。
- **飞特 HD-1910 + Radxa Cubie A7Z** 推荐使用[社区候选版 RC1](https://github.com/qianruiluo/microduck-replica-a7z/releases/tag/a7z-duck-image-20261212-rc1)。 [适配 PR #82](https://github.com/fanhao375/microduck-replica/pull/82) 待合并，RC1 整卡尚待本项目独立验收。
- **香橙派 Orange Pi Zero 3W（A733）**：社区移植提供热点配网和 Studio，运动能力待实板验证。[适配源码与说明](software/orangepi-zero3w/README.md) · [R2 首次开机前修正](software/orangepi-zero3w/image/README.md#r2-新卡更新)
- **星宸 SigmaStar** 目前仅有协作分支，暂无公开镜像。
- **Dynamixel XL330**：提供对应 CAD 与装配资料，需使用匹配的运行软件。

[选择打印件与采购清单](#打印件与采购清单) · [查看舵机详细对比](docs/执行器选型.md)

---

## 交流群

有人在做同样的事，凑了个微信群一起讨论复刻进度、踩过的坑、元件采购。

下面是**鸭子复刻群 20**的二维码（微信群满 200 人后无法扫码加入）。

<div align="center">
  <img src="assets/wechat-group-20-20270101.png" alt="鸭子复刻群 20 微信二维码" width="280">
  <br>
  <sub><b>鸭子复刻群 20 · 二维码在 2027-01-08 前有效</b>（微信群码 7 天自动失效）<br>
  过期了请开个 <a href="https://github.com/fanhao375/microduck-replica/issues">issue</a> 说一声，我会换上新的</sub>
</div>

---

## 📺 装配视频教程

**[下载配套安装指导书（PDF）](https://github.com/fanhao375/microduck-replica/raw/refs/heads/master/docs/MicroDuck-Installation-Guide.pdf)**。指导书收录 19 组图解，涵盖舵机准备、整机装配和头部接线。扫描图解旁的二维码即可观看对应视频。

**[B 站合集《MicroDuck 从零安装教程》](https://space.bilibili.com/312747174/lists/9279084?type=season)** · **已更新至第 12 集**（2026-12-13）。CAD 图纸和装配 BOM 的作者 **机械行者Robo** 从零件清单讲起，逐步演示整机装配、头部与躯干接线、舵机 ID 配置与零点标定，最后演示镜像烧录。

分集目录右侧是作者账号，依次为 **B 站、小红书、抖音**，可扫码或点击图片进入。

<table>
<thead>
<tr><th>集</th><th>内容</th><th nowrap>时长</th><th>B 站</th><th>小红书</th><th>抖音</th></tr>
</thead>
<tbody>
<tr>
<td nowrap><a href="https://www.bilibili.com/video/BV1RoHX68EFV/">第 1 集</a></td><td width="260"><a href="https://www.bilibili.com/video/BV1RoHX68EFV/">零件与配件清单</a></td><td nowrap>1:32</td>
<td rowspan="12" align="center" valign="middle" width="210"><a href="https://space.bilibili.com/312747174"><img src="assets/social/bilibili-qr.jpg" alt="B 站：机械行者Robo" width="200"></a><br><sub><b>机械行者Robo</b><br>UID 312747174</sub></td>
<td rowspan="12" align="center" valign="middle" width="210"><a href="https://www.xiaohongshu.com/user/profile/5ad950114eacab046016f038"><img src="assets/social/xiaohongshu-qr.jpg" alt="小红书：机械行者" width="200"></a><br><sub><b>机械行者</b><br>小红书号 270594280</sub></td>
<td rowspan="12" align="center" valign="middle" width="210"><a href="https://www.douyin.com/user/MS4wLjABAAAArLa_6yE3GE-AoRURoQnIHdbbI7yM-GHhzlgLZ-XbeYE"><img src="assets/social/douyin-qr.jpg" alt="抖音：机械行者Robo" width="200"></a><br><sub><b>机械行者Robo</b><br>抖音号 1852366168</sub></td>
</tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1Xppb6tECr/">第 2 集</a></td><td><a href="https://www.bilibili.com/video/BV1Xppb6tECr/">小腿安装</a></td><td nowrap>2:21</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1ycpb6yEwB/">第 3 集</a></td><td><a href="https://www.bilibili.com/video/BV1ycpb6yEwB/">大腿安装</a></td><td nowrap>5:13</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1Kwpg6wE9G/">第 4 集</a></td><td><a href="https://www.bilibili.com/video/BV1Kwpg6wE9G/">躯干组件安装</a></td><td nowrap>2:29</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1EEpg6nEkD/">第 5 集</a></td><td><a href="https://www.bilibili.com/video/BV1EEpg6nEkD/">颈部安装</a></td><td nowrap>0:40</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1aKpE6hEzj/">第 6 集</a></td><td><a href="https://www.bilibili.com/video/BV1aKpE6hEzj/">头部安装</a></td><td nowrap>5:50</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1qpCyz7E2p/">第 7 集</a></td><td><a href="https://www.bilibili.com/video/BV1qpCyz7E2p/">组件安装</a></td><td nowrap>2:55</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV167CyzDEyK/">第 8 集</a></td><td><a href="https://www.bilibili.com/video/BV167CyzDEyK/">整机安装</a></td><td nowrap>2:32</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV13BkSzUEjB/">第 9 集</a></td><td><a href="https://www.bilibili.com/video/BV13BkSzUEjB/">头部接线安装</a></td><td nowrap>4:06</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1YZWg62Eq8/">第 10 集</a></td><td><a href="https://www.bilibili.com/video/BV1YZWg62Eq8/">躯干接线</a></td><td nowrap>0:59</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1Eih46HE8C/">第 11 集</a></td><td><a href="https://www.bilibili.com/video/BV1Eih46HE8C/">舵机 ID 配置与零点标定</a></td><td nowrap>3:33</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1hHxe6jE16/">第 12 集</a></td><td><a href="https://www.bilibili.com/video/BV1hHxe6jE16/">镜像烧录</a></td><td nowrap>7:42</td></tr>
</tbody>
</table>

### 打印件与采购清单

先按舵机版本选择打印资料，再准备对应的外购件。

| 资料 | 适用版本 | 入口 |
|---|---|---|
| **打印件与 CAD** | **飞特 HD-1910** | [进入飞特版专区](https://github.com/fanhao375/microduck-replica-cad#飞特-hd-1910-打印资料)：打印工程、CAD 源文件和更新说明 |
| **打印件与 CAD** | **Dynamixel XL330** | [进入 XL330 版专区](https://github.com/fanhao375/microduck-replica-cad#dynamixel-xl330-打印资料)：对应版本的 CAD 源文件与打印说明 |
| **装配采购清单** | **飞特 HD-1910** | **[在线预览](BOM/README.md)** · **[下载 Excel](BOM/装配BOM-机械行者Robo-2026-11-02-带采购链接.xlsx)**　机械行者Robo 整理，2026-12-28 修订，33 项打印件、23 项外购件。调试线选同向，轮滑轴承每套 8 个。 |

两种舵机的配合件不能混用。打印文件的具体版本和更新日期在 CAD 仓库对应专区维护；这份采购清单按飞特方案整理，XL330 的舵机及配套电控需另行核对。

**接线怎么接：** **[3D 接线图在线预览](https://fanhao375.github.io/microduck-replica/wiring3d/)**（点下图也可以打开）。可旋转、缩放，按步骤高亮每一根线（电池 → 香蕉板 → HUB → 腿 / 头 / IMU，摄像头、ToF、扬声器、HAT 各接口）。

预览地址：<https://fanhao375.github.io/microduck-replica/wiring3d/>

<div align="center">
  <a href="https://fanhao375.github.io/microduck-replica/wiring3d/"><img src="docs/wiring3d/preview.png" alt="Microduck 3D 接线图" width="420"></a>
</div>

---

## 现在做到哪了

**当前状态（2027-01-01 核对）：飞特 HD-1910 + Radxa ZERO 3W 整机复刻已完成，首次上手与实机运动链路已跑通。** 本页已有行走、前滚翻起身、倒立和跳跃的[实拍视频](#鸭子现在的样子)。新组装的第三只鸭子于 2026-10-21 晚完成烧卡、配网、标定、配手柄、急停到站立行走的完整流程，见[实机记录](docs/历史更新.md#最近更新)。

**瑞莎 ZERO 3W · 正式发布**　[Studio 2027.1.2](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2027.1.2) 的「动作」页会显示实际加载的模型。[1104 整卡镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) 已预装同版 Studio、control.69 和[四个官方 v12 模型](software/image/refresh1104/policies-v12/README.md)，用于普通坐站、轮滑滑行、轮滑下蹲和手动轮滑起身。

**已有 1104 卡**　装过 2027.1.1 也需确认升级。先备份卡，切到普通行走模式并卸力。使用 control.69 且四项都匹配原厂版本时，Studio 会自动备份并更新这组模型。保留自定义模型、普通行走、标定和按键。等「动作」页提示完成后再重启。[更新与恢复步骤](software/studio/V12_UPDATE.md)。本版已通过离线检查，新卡首启、旧卡升级、故障恢复和运动仍待实机验收。

**复刻成果包括**整机机械与接线资料、装配 BOM、可烧录镜像、Studio 网页中控及手柄控制。运行时和模型的上游来源与许可见[署名说明](NOTICE.md)。自训策略、其他主板移植和新增可选功能按各自页面记录验证范围；这些是后续开发项目。

[历史更新](docs/历史更新.md)和[早期研究记录](PROGRESS.md)保留当时的故障与待办，旧日期的“未完成”描述仅代表当时版本。各次软件、镜像及硬件修订的验收结果仍需查看对应记录。

---

## 🎓 跟着小鸭子学具身智能

我们跟着 [Pollen Robotics](https://pollen-robotics.com/microduck/) 复刻了这只小鸭子，也把一路上用到的开源项目和鸭友们的实验整理在[具身智能地图](https://github.com/fanhao375/embodied-ai-atlas)里。**手边没有真机，也可以从[仿真回放](https://fanhao375.github.io/microduck-replica/motion-plaza/)开始。**

### 🗺️ 具身智能学习地图

<table>
<thead><tr><th width="118">学习阶段</th><th width="183" align="left">研究方向</th><th width="257" align="left">核心技术</th><th width="390" align="left">实践目标</th></tr></thead>
<tbody>
<tr><td align="center" valign="middle" rowspan="2"><b>🟢 入门</b></td><td>机器人硬件</td><td>CAD、PCB、嵌入式</td><td>从图纸到接线，组装第一只鸭子</td></tr>
<tr><td>机器人仿真</td><td>MuJoCo、MJCF</td><td>在电脑里加载鸭子，观察关节怎么动</td></tr>
<tr><td align="center" valign="middle" rowspan="3"><b>🔵 进阶</b></td><td>运动控制</td><td>PID、逆运动学、动力学</td><td>让鸭子迈步后能收脚站稳</td></tr>
<tr><td>强化学习</td><td>PPO、Sim2Real</td><td>训练行走模型，比较仿真和真机步态</td></tr>
<tr><td>模仿学习</td><td>ACT、动作跟踪</td><td>把人的一段舞步转成鸭子的动作</td></tr>
<tr><td align="center" valign="middle" rowspan="5"><b>🟣 探索</b></td><td>启发式学习</td><td>HL、AI 编程</td><td>让 AI 根据摔倒记录修改步态代码</td></tr>
<tr><td>世界模型</td><td>SuperMimic</td><td>比较两种训练方法要花多少时间</td></tr>
<tr><td>视觉语言动作</td><td>VLA</td><td>让鸭子根据画面和指令找到充电座</td></tr>
<tr><td>机器人智能体</td><td>Fast-RUA</td><td>把「回去充电」拆成找座、转身、入座</td></tr>
<tr><td>多机器人协作</td><td>异构机器人协作</td><td>鸭子找污渍，机械臂擦白板</td></tr>
</tbody>
</table>

### 🔬 前沿技术复现实验

<table>
<thead><tr><th width="299" align="left">实验项目</th><th width="319" align="left">开源项目与论文</th><th width="330" align="left">在小鸭子上的进展</th></tr></thead>
<tbody>
<tr><td>飞特 HD-1910 行走训练</td><td><a href="https://github.com/pollen-robotics/microduck_rl">Pollen Robotics</a> · <a href="https://github.com/Rhoban/bam">Rhoban/BAM</a></td><td>🟢 已跑通短程训练、回放与模型导出</td></tr>
<tr><td>用 AI 编写步态控制器</td><td>Jiayi Weng · <a href="https://trinkle23897.github.io/learning-beyond-gradients/#zh-section-2">HL 原文</a> · <a href="https://trinkle23897.github.io/beating-neural-nets/#zh-hl">后续实验</a></td><td>🔵 已在仿真中对比直行、倒退和转向</td></tr>
<tr><td>把人的舞步迁移到鸭子上</td><td><a href="https://arxiv.org/abs/1804.02717">DeepMimic</a> · 动作跟踪</td><td>🟠 已有参考动作，待验证真机跟踪</td></tr>
<tr><td>用世界模型缩短训练时间</td><td><a href="https://github.com/HybridRobotics/supermimic">SuperMimic</a></td><td>⚪ 计划对比训练耗时</td></tr>
<tr><td>听指令找充电座</td><td><a href="https://arxiv.org/abs/2406.09246">OpenVLA</a> · <a href="https://github.com/roboterax/Fast-RUA">Fast-RUA</a></td><td>⚪ 计划先验证充电座识别</td></tr>
</tbody>
</table>

欢迎分享你复现过的项目。带上原作者的链接，讲讲你试了什么、卡在哪一步，下一位鸭友就能接着试。

---

## 💻 软件 · 复刻镜像与 Microduck Studio

<!-- 首页各保留一行当前软件和烧卡镜像，完整版本说明按日期倒序写入历史更新。 -->
| 发布 / 刷新日期 | 瑞莎 ZERO 3W | 用途 |
|---|---|---|
| 2027-01-02 | [Studio 2027.1.2](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2027.1.2) | 已有 1104 卡在「设置 → 软件更新」确认安装。符合条件的卡会[更新四个原厂模型](software/studio/V12_UPDATE.md)，可在「动作」页恢复。 |
| 2027-01-02 | [1104 烧卡镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) | 新卡预装 Studio 2027.1.2、control.69 和四个 v12 模型。文件名保留 20261104，请核对发布页的 SHA-256。[烧录与配网](software/image/烧录和第一次使用.md) |

**升级前先核对手柄按键。** 在兼容驱动下，卸力且策略停止后，Studio 会按安装记录补装抖一抖、深蹲、跳跃、倒立。安装不会播放动作，已有的 L3 和十字键左可能分别触发跳跃和倒立。[动作恢复说明](software/studio/studio/bundled-actions/README.md) · [J6 灯控](software/studio/deploy/j6/README.md) · [驱动源码与构建说明](https://github.com/fanhao375/microduck/blob/534ae3c60e5c99e555118f84c4f90ec71ff108f5/docs/replica-builds.md)

<details>
<summary>展开旧版软件记录</summary>

- **2026-10-31** · [嘴巴 34 与偏航 32 图示修订](docs/软件修订-20261031-r1.md) · [手柄重新映射、摄像头放大与 SSH 指引](docs/功能软件升级-20261030.md)
- **2026-10-30** · [只接 IMU 时的独立诊断](docs/仅接IMU的独立诊断与软件更新-20261030.md)

[查看完整更新历史、下载链接和验证范围](docs/历史更新.md#软件与镜像发布)

</details>

<p align="center"><a href="software/studio/README.md"><img src="assets/studio-overview-20261025-demo.jpg" alt="Microduck Studio 界面示例，设备读数为模拟数据" width="920"></a><br><sub>Studio 早期界面示例（2026-10），设备读数为模拟数据</sub></p>

**[按主板下载镜像](#按主板下载镜像)** · **[首次使用指南](docs/上手指南/README.md)** · **[Studio 说明](software/studio/README.md)**

镜像免费，仅供个人非商业复刻；各部分许可见发布页。摄像头默认测试源，真实摄像头和 ToF 的验证范围见本版说明。

---

## 🕺 动作库 · 动作广场

[动作广场](https://fanhao375.github.io/microduck-replica/motion-plaza/)收录了动作预览、来源、许可和安装方式。**抖一抖、深蹲、跳跃、倒立**随软件提供。**13 个官方情绪**由配套驱动提供，在 Studio「动作」页使用，无需导入模型包。

<p align="center"><a href="https://fanhao375.github.io/microduck-replica/motion-plaza/"><img src="assets/motion-plaza-20261125.webp" alt="Microduck 动作广场：首页和全部动作，自动横滑" width="920"></a><br><sub>首页和「全部动作」自动轮换，点图进入动作广场</sub></p>

带下载入口的动作包可在 Studio「动作」页导入，再绑定手柄按键。为自己的动作投稿，请看动作广场的「投稿」。

**[打开动作广场](https://fanhao375.github.io/microduck-replica/motion-plaza/)** · [全部动作](https://fanhao375.github.io/microduck-replica/motion-plaza/#all) · [Studio 动作页说明](https://github.com/fanhao375/microduck-replica/blob/microduck-software-v2026.11.25/software/studio/MODEL_IMPORT.md)

---

## 🔧 机械 · 一站式打印与装配

**机械行者Robo持续维护飞特 HD-1910 与 Dynamixel XL330 两套资料。** 模型、打印工程和更新说明集中在 CAD 仓库，按自己的舵机版本选择。

| 需要什么 | 入口 |
|---|---|
| **飞特 HD-1910 · V3 · 2026-12-29** | [下载拓竹 3MF](https://raw.githubusercontent.com/fanhao375/microduck-replica-cad/f65e7b2afc2983e4d4d4025a8f6bc3b41f2e2ed0/%E6%89%93%E5%8D%B0/microduck-%E9%A3%9E%E7%89%B9%E7%89%88-%20%E6%9C%BA%E6%A2%B0%E8%A1%8C%E8%80%85%20%E6%8B%93%E7%AB%B9%E6%91%86%E7%9B%98V3%E7%89%88%E6%9C%AC%20%E5%A2%9E%E5%8A%A0%E8%A1%A5%E5%85%89%E7%81%AF%E8%84%B8%E6%9D%BF%E6%A8%A1%E5%9E%8B%20BambuStudio2026-12-29.3mf) · [查看各盘](https://github.com/fanhao375/microduck-replica-cad#打印)。第 6 盘新增补光灯脸板和镜头座，第 4 盘保留 HUB 开关口。SolidWorks 与 STEP 仍为 [v2.2](https://github.com/fanhao375/microduck-replica-cad/releases/tag/v2.2)。 |
| **飞特 HD-1910 轮滑件 · 2026-11-19** | 机械行者Robo 更新了打印工程。两侧共用同款滑轮支架，打印 2 个。该版第 6 盘含 4 个 TPU 合体轮胎，左右脚共需 8 个 6×12×3 mm 轴承。[下载 Bambu Studio 3MF](https://raw.githubusercontent.com/fanhao375/microduck-replica-cad/2dd453f467af0469afb10a042f3cc02accc59bf3/%E6%89%93%E5%8D%B0/microduck-%E9%A3%9E%E7%89%B9%E7%89%88-BambuStudio2026-11-19.3mf) · [MakerWorld 飞特版主页](https://makerworld.com.cn/zh/models/2963569-microduck#profileId-3478428) |
| **模型与打印资料** | **[飞特 HD-1910 专区](https://github.com/fanhao375/microduck-replica-cad#飞特-hd-1910-打印资料)** · **[XL330 专区](https://github.com/fanhao375/microduck-replica-cad#dynamixel-xl330-打印资料)** |
| **装配教程** | **[装配说明书 PDF](https://github.com/fanhao375/microduck-replica-cad/blob/master/安装说明书/microduck装配安装说明书.pdf)** · **[分集视频](#-装配视频教程)**；两版按对应结构件装配 |
| **采购清单** | **[BOM 在线预览](BOM/README.md)** · **[下载 Excel](BOM/装配BOM-机械行者Robo-2026-11-02-带采购链接.xlsx)**　2026-12-28 修订，表内配置合计约 2711.75 元，XL330 的舵机及配套电控需另行核对。 |

[CAD 仓库与最新发布](https://github.com/fanhao375/microduck-replica-cad/releases) · [构建记录](构建日志.md)

---

## 🔌 电气 · 五块电路板

本仓提供总线 IMU 板、舵机总线 HUB 和电池接口板的工程资料；主控采用瑞莎 **Radxa ZERO 3W**，扩展板使用 Pollen Robotics 官方开源的 **RPI Robot HAT**。

<table>
<tr>
<th>总线 IMU 板</th>
<th>舵机总线 HUB</th>
<th>电池接口板</th>
<th>瑞莎主控<br>Radxa ZERO 3W</th>
<th>官方 HAT<br>RPI Robot HAT</th>
</tr>
<tr>
<td align="center" valign="middle" width="170"><a href="assets/hw/imu-to-dxl-1v0a-3d.png"><img src="assets/hw/imu-to-dxl-1v0a-3d.png" alt="总线 IMU 板 3D 设计预览" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/wire-hub-1v0a-3d.png"><img src="assets/hw/wire-hub-1v0a-3d.png" alt="舵机总线 HUB 3D 设计预览" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/pogo-pin-1v0a-3d.png"><img src="assets/hw/pogo-pin-1v0a-3d.png" alt="电池接口板 3D 设计预览" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/radxa-zero3w-official.webp"><img src="assets/hw/radxa-zero3w-official.webp" alt="瑞莎官方 ZERO 3W 板卡图" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/rpi-robot-hat-official.png"><img src="assets/hw/rpi-robot-hat-official.png" alt="Pollen Robotics 官方 RPI Robot HAT 设计图" width="160"></a></td>
</tr>
<tr>
<td align="center" valign="top"><a href="assets/hw/imu-to-dxl-1v0a-pcb.png">PCB 预览</a><br><a href="hardware/新版/imu_to_dxl_1V0A/">工程文件</a></td>
<td align="center" valign="top"><a href="assets/hw/wire-hub-1v0a-pcb.png">PCB 预览</a><br><a href="hardware/新版/wire_hub_1V0A/">工程文件</a></td>
<td align="center" valign="top"><a href="assets/hw/pogo-pin-1v0a-pcb.png">PCB 预览</a><br><a href="hardware/新版/POGO_PIN_1V0A/">工程文件</a></td>
<td align="center" valign="top"><a href="https://item.taobao.com/item.htm?id=763812025816">购买（淘宝）</a><br><a href="https://docs.radxa.com/en/zero/zero3">官方资料</a> · <a href="https://docs.radxa.com/en/zero/zero3/download#hardware-design">设计文件</a></td>
<td align="center" valign="top"><a href="https://github.com/pollen-robotics/elec_RPI_Robot_HAT">KiCad 工程</a><br><a href="https://github.com/pollen-robotics/elec_RPI_Robot_HAT/tree/main/production">生产打样文件</a></td>
</tr>
</table>

前三张为自制板的 3D 设计预览，后两张瑞莎与 HAT 配图来自官方资料。点击图片可查看原图，[图片来源](assets/hw/official-board-images.md)。瑞莎设计资料含原理图、2D 尺寸与 3D 模型；三块自制板的嘉立创 EDA 工程、STEP 和实测进度见各工程说明。

[全部硬件工程](hardware/README.md) · [三块板的说明](hardware/新版/README.md) · [总线 IMU 固件](hardware/imu_to_dxl/README.md)

---

## 🧠 算法 · 飞特官方 BAM

[**飞特官方 HD-1910 BAM**](https://gitee.com/ftservo/ftservo-bam) 提供舵机动力学模型与辨识参数，供仿真训练参考。本仓提供开源[训练工程](software/training/README.md)与[网页训练工作台](software/training-studio/README.md)，具体模型配置与参数来源见[参数说明](docs/HD-1910-M6参数来源.md)。

---

## 🖥️ 开源训练平台 · Microduck Training Studio

我们还做了 **Microduck Training Studio**：在电脑上通过网页创建训练实验、查看曲线、暂停与继续、评估检查点并导出 ONNX 模型。训练工作台与鸭子上的 Studio 是两个独立服务。

<p align="center"><a href="software/training-studio/README.md"><img src="assets/training-studio-20261025-demo.jpg" alt="Microduck Training Studio 实际界面：三维模型、训练控制与合成演示曲线" width="920"></a><br><sub>训练平台演示界面：3D 为模型预览，曲线为合成演示数据</sub></p>

已完成真实 GPU 短试跑、评估回放和模型导出的链路验证；长训练与自训策略的真机验证仍待完成。

**[训练平台与使用说明](software/training-studio/README.md)** · **[动作实验室指南](software/training-studio/web/custom-actions.md)** · **[训练工程](software/training/README.md)** · [验证记录](software/training-studio/docs/verification.md)

---

## 🧰 工具 · 烧卡、调试与资料

常用软件和开发工具集中在[工具导航](tools/README.md)，按要做的事选择即可。

| 要做什么 | 工具与入口 |
|---|---|
| 烧录镜像 | **[Rufus 便携版 EXE](tools/rufus/rufus-4.15p.exe)** · [烧卡说明](tools/rufus/README.md) |
| 串口与舵机调试 | **[飞特 FD 与串口助手](tools/飞特/README.md)** · [3D 网页调试台](tools/servo-web/README.md) |
| 查飞特资料、接入 SDK | **[官方手册、型号规格书与 SDK](docs/飞特资料/README.md)**，标明官网版本和离线副本日期 |
| 测舵机、分析问题 | [HD1910M 测试工具](tools/FeeTech_HD1910M_Servo/README.md) · [STS3215 测试工具](tools/sts3215Servo_testtool/README.md) · [步态分析](tools/gait-analysis/README.md) |

---

## 🦆 鸭友贡献

这个仓库不是一个人写的。合并进来的代码、实测验证过的结论，都记在这儿。

| 谁 | 贡献了什么 |
|---|---|
| [@yoyojacky](https://github.com/yoyojacky) | **Rust 版飞特舵机测试工具**（[PR #27](https://github.com/fanhao375/microduck-replica/pull/27)，已合并）。自己实现的最小 STS/SCS 协议（帧打包、校验和、ping、读写寄存器、状态解析），命令行可以扫描总线（带进度条）、读状态、转到指定位置、单颗测试和批量测试，输出位置偏差、峰值电流、峰值负载、电压温度并判定 PASS/FAIL。台架验收一条命令出汇总表 → [`tools/sts3215Servo_testtool/`](tools/sts3215Servo_testtool/) |
| [@Abo1ish](https://github.com/Abo1ish) | **IMU 小板固件 + 调试台姿态显示**（[PR #32](https://github.com/fanhao375/microduck-replica/pull/32)，已合并）。给官方没开源的那块 imu_to_dxl 写了 STM32G031 固件底子，在实板上验证过，带主机端测试和一份写清楚边界的 [`VALIDATION.md`](hardware/imu_to_dxl/firmware/VALIDATION.md) → [`hardware/imu_to_dxl/firmware/`](hardware/imu_to_dxl/firmware/)；再用 J-Link 把 IMU 姿态实时读出来并进了网页调试台，3D 鸭子的躯干跟着真板子转（`--imu-jlink`，没板子也能用 `--imu-demo` 先看效果）→ [`tools/servo-web/`](tools/servo-web/) |
| [@yansis2026](https://github.com/yansis2026) | **手机版中控与离线语音**（[PR #52](https://github.com/fanhao375/microduck-replica/pull/52)，已合并）。在 `/m` 提供手机手柄、模型管理和摄像头画面。手机麦克风通过 HTTPS 把语音送到鸭子，由板载 Vosk 识别，连鸭子热点就能离线使用。贡献者在自己的鸭子上跑通了这套流程，合并版已通过软件回归，待实机复测。见[手机与离线使用指南](software/studio/deploy/OFFLINE.md)。 |
| [@Liangjin5437](https://github.com/Liangjin5437) | **[fanduck 安卓客户端](software/fanduck-app/README.md)**（[PR #99](https://github.com/fanhao375/microduck-replica/pull/99)）。感谢作者把蓝牙配网、相机画面、双摇杆遥控、动作和语音做进一个独立 App，并贡献了 Flutter 源码、测试和编译说明。 |
| [@Liangjin5437](https://github.com/Liangjin5437) | **两款主板适配**。为 Cubie A7Z 适配飞特 HD-1910 和总线 IMU，提供热点配网、UART 分组读取、Studio、温控和镜像工具（[#54](https://github.com/fanhao375/microduck-replica/pull/54)），并在自己的 A7Z 上验证了 [IMX219 的 4:3 画面](radxa-cubie-a7z/control/camera/README.md)（[#58](https://github.com/fanhao375/microduck-replica/pull/58)）。为[香橙派 Zero 3W（A733）](software/orangepi-zero3w/README.md)提供预装 Studio、首次网页设密和只读主控（[#55](https://github.com/fanhao375/microduck-replica/pull/55)）。 |
| [@wwwgrass](https://github.com/wwwgrass) | **Studio 语音、标定与设备维护**。为鸭子加上[豆包语音回复和浏览器试听（#61）](https://github.com/fanhao375/microduck-replica/pull/61)、[手机 AI 对话、头嘴联动和摄像头识图（#62）](https://github.com/fanhao375/microduck-replica/pull/62)。支持在配套驱动下[保持 HOME 站姿验证并保存 IMU 安装方向（#63）](https://github.com/fanhao375/microduck-replica/pull/63)，也能从 Studio [备份和恢复配置、安全关机、下载手机证书（#64）](https://github.com/fanhao375/microduck-replica/pull/64)。另贡献了[IMX219 夜间曝光补丁（#65）](https://github.com/fanhao375/microduck-replica/pull/65)，已完成编译验证，暗光画质待实机验证。 |
| 微信群的鸭友 | **Radxa Zero 3W V1.12J 的启动方案**。这批板子（WiFi 换成 AIC8800DS2）光换瑞莎引导还是起不来，他实测出设备树也得换成瑞莎 B1 的：**B1 引导 + B1 DTB + Armbian 6.1.115 内核 + Trixie 系统**，跑通了 → 写进了[踩坑记录](踩坑记录.md#软件)和[镜像使用说明](tools/radxa/镜像使用说明.md#6-如果你的板子不是这一批) |

---

## 鸭友的项目

有些鸭友是自己单独开仓库做的，不在这个仓库里，但跟鸭子直接相关、做得好的，放这儿推一下：

| 项目 | 作者 | 做什么的 |
|---|---|---|
| [microduck-color-studio](https://github.com/LathamZ/microduck-color-studio)（[在线试用](https://lathamz.github.io/microduck-color-studio/)） | [@LathamZ](https://github.com/LathamZ) | **鸭子的 3D 配色工作室，打印前先在网页里把颜色定好。** 70 个零件逐件上色，选材质（PLA / 哑光 / PETG / 金属 / 碳纤 / TPU）和灯光看效果；填上自己手里有哪些耗材，它按库存推荐配色（只用已有 / 补一色 / 丙烯点缀）。还能导入自己的 3MF（比如飞特版），导出**带颜色的多盘 3MF** 和按件拆好的 STL，拓竹 P1S / A1 mini / H2D 有预设。中英文界面，手机上也能看 |
| [MICDUCK_FTHD1901_REBUILD](https://github.com/fengj4780-sudo/MICDUCK_FTHD1901_REBUILD) | [@fengj4780-sudo](https://github.com/fengj4780-sudo) | **飞特版结构改进 + 可选 CNC 加强件。** 在我们的[可编辑 SolidWorks 图纸](https://github.com/fanhao375/microduck-replica-cad)基础上接着改：适配飞特舵机（他仓库里写作 HD1901，零件文件用的是 HD-1910-C001），加强了薄弱件，修了装配干涉和几个破损的模型。腿部 **5 个零件可以换成 CNC 件**让受力更合理（还在打样测试，他估算 5 件含运费约 45 元）；不做 CNC 直接打印也行，强度也比原版好。附一键打印的 3MF（拓竹 H2D、0.4 mm、5 盘）和改好的 SolidWorks 图纸 |
| [MicroDuck-Fan](https://github.com/redelephant2025/MicroDuck-Fan) | [@redelephant2025](https://github.com/redelephant2025) | **内置风扇头盖。** 可选 1504 轴流风扇或 2006 侧出风涡轮风扇，提供头盖和固定压条的 STL、螺丝规格及安装图。作者已离线试切，实物试装和降温效果待验证。试装时请留意主板和 HAT 上角与壳壁的间隙。 |
| [Microduck-kissqy](https://github.com/kissqy/Microduck-kissqy) | [@kissqy](https://github.com/kissqy) | **飞特 HD1910 的训练流程与控制实现参考。** 提供训练中控、训练环境准备与任务管理说明、ONNX 模型导出，以及机器人中控、固件和演示视频；算法部分的具体训练流程推荐参考这个项目 |
| [Microduck-HL](https://github.com/DesertsP/microduck_hl) | [@DesertsP](https://github.com/DesertsP) | **飞特 HD-1910 步态控制实验。** 用仿真反馈改进 C 控制器。运行时可独立执行，开发时部分反馈参考了原策略的示范。[参数来源](https://github.com/DesertsP/microduck_hl/blob/main/docs/POLICY_PROVENANCE.md) · 仿真结果与实机记录分开看。 |

做了跟鸭子有关的项目（工具、教程、改装、策略……），开 issue 贴个链接，我们加进来。

想加进来：直接开 [issue](https://github.com/fanhao375/microduck-replica/issues) 或提 PR。
硬件、固件、算法、文档、实测数据都算 —— **实测数据尤其欢迎**，这个仓库的规矩是结论如实记录，无论正反。

---

## 资料导航

路径相对于本仓库根目录；机械 CAD 在独立仓库维护。

| 项目 | 仓库位置 | 说明与入口 |
|---|---|---|
| 使用与装配 | [CAD 仓库](https://github.com/fanhao375/microduck-replica-cad) · [BOM/](BOM/README.md) | [首次使用指南](docs/上手指南/README.md) · [采购清单](BOM/README.md) · [装配视频](#-装配视频教程) |
| 软件与镜像 | [software/](software/README.md) | [Studio 中控](software/studio/README.md) · [镜像构建](software/image/README.md) |
| 训练平台与工程 | [software/training-studio/](software/training-studio/README.md)<br>[software/training/](software/training/README.md) | 网页训练工作台、仿真环境与模型导出 |
| 电气与固件 | [hardware/](hardware/README.md) | [电路板工程](hardware/README.md) · [IMU 固件](hardware/imu_to_dxl/README.md) |
| 调试与分析工具 | [tools/](tools/README.md) | [工具导航](tools/README.md) · 烧卡、串口调试、飞特资料和分析脚本 |
| 文档与记录 | [docs/](docs/README.md) | [完整文档导航](docs/README.md) · [踩坑](踩坑记录.md) · [调试](调试记录.md) · [构建](构建日志.md) |
| 历史与社区 | [docs/](docs/README.md#深入研究与归档) | [官方更新跟踪](docs/官方更新跟踪.md) · [历史更新](docs/历史更新.md) · [社区贡献](docs/社区贡献.md) |

---

## 许可与来源

代码、仿真素材和镜像内模型分别适用各自许可，详见[许可与署名](NOTICE.md)及[模型使用条款](software/image/overlay/usr/share/doc/microduck/模型说明.txt)。**复刻镜像仅供个人非商业复刻，不得随收费产品分发。**

本项目与 Pollen Robotics 无隶属关系，未获其背书。

### ❤️ 支持作者

从装配、调试到软件和文档，这个项目是靠一次次尝试积累起来的。如果这些资料和工具帮到了你，欢迎点个 Star ⭐、反馈问题或分享复刻经验；也可以自愿打赏，请作者喝杯咖啡，支持项目继续维护。感谢每一位鸭友的支持。

<p align="center"><a href="assets/alipay-support.jpg"><img src="assets/alipay-support.jpg" alt="支付宝打赏二维码，点击查看原图" width="240"></a><br><sub>支付宝扫码支持 · 点击图片查看原图</sub></p>
