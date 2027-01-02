# Microduck Replica

**English** · [简体中文](README.md) · [Русский](README.ru.md)

**[fanduck for Android](https://github.com/fanhao375/microduck-replica/releases/tag/fanduck-v1.0.46)** · Developed and shared by [@Liangjin5437](https://github.com/Liangjin5437). Read the [1.0.46 usage notes](software/fanduck-app/README.md#before-use) before using the joysticks, disconnecting or calibrating the IMU.

## Using Studio in English

The [Studio 2026.12.28 release](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.28) and the [1104 image for Radxa ZERO 3W](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) include English and Russian. Check the version in Studio if you flashed the card earlier.

Studio opens in Chinese by default. If your browser prefers English, accept **Switch Studio to English?** on the first visit. You can also choose **English** under **Settings (设置) → Interface language (界面语言)**. On a phone, open **More (更多) → Settings** first. Save any unfinished edits before switching. The page reloads and the browser remembers your choice.

To open the sign-in page in English, use `/?lang=en` or `/m.html?lang=en` on your Studio host. The URL overrides your saved choice for that visit. Russian is also available. The built-in voice commands remain in Chinese. Device names, saved pose names and Wi-Fi network names stay as entered.

### Optional hardware support

The 2026.12.28 optional driver bundle uses [control.69](https://github.com/fanhao375/microduck/tree/4d60c300c6d271feaafe75aa9b342cae42b4b9fe) for `robotd`, `padd-feetech` (installed as `padd`) and `mediad`. It reuses `autod`, `mapd`, `tofd` and `btd` from [control.62](https://github.com/fanhao375/microduck/tree/f7ff66ad83be8d29156f8e468d05d3857cb06c77). The [build notes](https://github.com/fanhao375/microduck/blob/534ae3c60e5c99e555118f84c4f90ec71ff108f5/docs/replica-builds.md) list all seven programs.

- [Wii Remote](software/wii-remote/README.md) requires a separate Linux adapter. Hold B and press + for Start. Use Home for emergency stop with the default input map. Minus sends Select on the original adapter and LT on v2.
- [Xbox Bluetooth troubleshooting](docs/Xbox手柄蓝牙反复断线-20261208.md) is a guide in Chinese.
- The [IMX219 indoor patch](software/firmware-overrides/mediad/camera-indoor-low-gain.md) targets daemon 0.15.2. Do not apply it to control.69. The [AirPods microphone patch](software/firmware-overrides/bluez-alsa/airpods-microphone.md) requires rebuilding BlueALSA. Installing Studio alone enables neither patch.

A third-party full-robot replica project based on [Pollen Robotics' Microduck](https://pollen-robotics.com/microduck/). **The main Feetech HD-1910 + Radxa ZERO 3W build is assembled and operational, with real hardware validation.** Resources cover sourcing, printing, assembly, calibration, control and training. [Hardware demos](#the-ducks-in-action) · [Current completion scope](#where-things-stand).

## Download the image for your board

Match the full model printed on the board before downloading. **Radxa ZERO 3W** and **Orange Pi Zero 3W (A733)** use different SD card images.

| Board | Image download | First use |
|---|---|---|
| **Radxa ZERO 3W** | [ZERO 3W · 1104 image](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) · [Previous stable image](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261027) | [ZERO 3W flashing and setup](software/image/烧录和第一次使用.md) · [Radxa Wi-Fi driver and checks](software/image/radxa-zero3w/README.en.md) |
| **Radxa Cubie A7Z** | [A7Z RC1 community pre-release (.img.xz)](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz) · [SHA-256](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz.sha256) | [RC1 setup (Chinese)](radxa-cubie-a7z/image/README.md) · [Release notes](https://github.com/qianruiluo/microduck-replica-a7z/releases/tag/a7z-duck-image-20261212-rc1) |
| **Orange Pi Zero 3W (Allwinner A733)** | [Orange Pi R2 preview image](https://github.com/Liangjin5437/microduck-replica/releases/tag/orangepi-zero3w-20261112-r2) | [Apply the Studio password fix before first boot](software/orangepi-zero3w/image/README.md) · Controller starts read-only. SD card boot on the A733 board awaits verification. |
| **SigmaStar board** | Planned community port; no image published yet | [Integration branch](https://github.com/fanhao375/microduck-replica/tree/community/sigmastar) · Exact board model, flashing and first-boot guide are pending. |

**Radxa ZERO 3W only.** For a new card, flash the 1104 image above. It boots with the stable software version shown on its release page. **Existing card:** Open **Studio → Settings → Software Update** to check for and install the next release. Original 1104 cards need the one-time preparation and a reboot before their first online update. [One-time setup for original cards (Chinese)](https://github.com/fanhao375/microduck-replica/blob/microduck-software-v2026.11.20/software/updater/stock1104/README.md)

If the version is missing or the update button stays disabled, check the [host updater](software/updater/stock1104/README.md) first. A Studio update keeps the running driver. Install the matching driver separately if needed.

**The Feetech HD-1910 build has passed real hardware validation: standing, walking, a forward roll and standing back up.** Our main build uses **15 Feetech HD-1910 servos**. We provide a **ready-to-flash system image** and the **Microduck Studio web console** for Wi-Fi setup, calibration, and remote control from a phone or computer browser.

**The first-use workflow has also been completed on real hardware:** flash the image → hotspot and Wi-Fi setup → servo and IMU calibration → gamepad pairing and e-stop test → stand and walk. [Real hardware validation records](docs/update-history.en.md#latest)

**Wiring diagram (3D, rotatable, step-by-step highlight):** [open online](https://fanhao375.github.io/microduck-replica/wiring3d/). Battery → banana board → HUB → legs / head / IMU, plus the camera, ToF, speaker and every HAT connector, so you can see exactly where each wire goes.

**[Motion Plaza](https://fanhao375.github.io/microduck-replica/motion-plaza/)** offers simulation previews and installation notes in Chinese. Motion packages and the 13 bundled emotions use different installation paths.

## The ducks in action

**Real hardware motion demos**: a handstand, jumping, a forward roll and recovery, and tabletop walking. The handstand and jumping demos were added on 2026-12-07.

<table>
<tr>
<th align="center" width="280">Handstand</th>
<th align="center" width="280">Jumping</th>
<th align="center" width="280">Forward roll and recovery</th>
<th align="center" width="280">Tabletop walking</th>
</tr>
<tr>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-12-07-handstand.mp4"><img src="assets/demos/2026-12-07-handstand.gif" alt="A Feetech duck balances upside down on its head with both feet raised" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-12-07-jumping.mp4"><img src="assets/demos/2026-12-07-jumping.gif" alt="A Feetech duck jumps and lands on a mat" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-10-24-roll-and-rise.mp4"><img src="assets/demos/2026-10-24-roll-and-rise.gif" alt="A real duck performs a forward roll and stands back up" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-10-24-walking.mp4"><img src="assets/demos/2026-10-24-walking.gif" alt="A Feetech duck walks on a tabletop" width="260"></a></td>
</tr>
<tr>
<td align="center" nowrap><a href="assets/demos/2026-12-07-handstand.mp4">Watch the full video (MP4, about 6 seconds)</a></td>
<td align="center" nowrap><a href="assets/demos/2026-12-07-jumping.mp4">Watch the full video (MP4, about 6 seconds)</a></td>
<td align="center" nowrap><a href="assets/demos/2026-10-24-roll-and-rise.mp4">Watch the full video (MP4, about 8 seconds)</a></td>
<td align="center" nowrap><a href="assets/demos/2026-10-24-walking.mp4">Watch the full video (MP4, about 6 seconds)</a></td>
</tr>
</table>

Scroll horizontally to see more motions. The GIFs are silent previews; click a GIF or MP4 link for the complete video and audio.

**[Download the image for your board](#download-the-image-for-your-board)** · **[First-use guide (PDF / web)](docs/上手指南/README.md)** · **[CAD and print files (Feetech V3, Dec 29)](https://github.com/fanhao375/microduck-replica-cad#下载)** · **[Assembly tutorials](#-assembly-videos)** · **[BOM shopping list](BOM/README.md)** · **[Hardware projects](hardware/README.md)**

---

### Supported builds

- **Feetech HD-1910 + Radxa Zero 3W**: use this repository's system image and Studio web console.
- **Feetech HD-1910 + Radxa Cubie A7Z** users should start with the [community release candidate RC1](https://github.com/qianruiluo/microduck-replica-a7z/releases/tag/a7z-duck-image-20261212-rc1). [PR #82](https://github.com/fanhao375/microduck-replica/pull/82) is open. Independent testing of the RC1 image is pending.
- **Orange Pi Zero 3W (A733)**: [community port](software/orangepi-zero3w/README.md) with Wi-Fi provisioning and Studio. Motion still needs hardware validation. [Apply the R2 fix before first boot](software/orangepi-zero3w/image/README.md#r2-新卡更新).
- **SigmaStar** has a collaboration branch only. No public image is available.
- **Dynamixel XL330**: matching CAD and assembly resources are available; use compatible runtime software.

[Choose print files and shopping list](#print-files-and-shopping-list) · [Detailed servo comparison](docs/actuator-selection.en.md)

---

## Community

A WeChat group for people working on the same thing — build progress, pitfalls, sourcing.

The code below is for **Duck Replica Group 20** (WeChat disables QR joins once a group reaches 200 members).

<div align="center">
  <img src="assets/wechat-group-20-20270101.png" alt="Duck Replica Group 20 WeChat QR code" width="280">
  <br>
  <sub><b>Duck Replica Group 20 · QR code valid before 2027-01-08</b> — WeChat group codes are valid for 7 days<br>
  If it has expired, open an <a href="https://github.com/fanhao375/microduck-replica/issues">issue</a> and I will post a fresh one</sub>
</div>

---

## 📺 Assembly videos

**[MicroDuck assembly series on Bilibili](https://space.bilibili.com/312747174/lists/9279084?type=season)** · **12 episodes available as of 2026-12-13**. The series is narrated in Chinese by **机械行者Robo**, who designed the CAD models and prepared the assembly BOM. It covers parts, assembly, wiring, servo calibration and flashing the system image.

The creator's accounts sit beside the episode list: **Bilibili, Xiaohongshu (RED), then Douyin**. Scan a code or click its image to open the account.

<table>
<thead>
<tr><th>Episode</th><th>Content</th><th nowrap>Length</th><th>Bilibili</th><th>Xiaohongshu</th><th>Douyin</th></tr>
</thead>
<tbody>
<tr>
<td nowrap><a href="https://www.bilibili.com/video/BV1RoHX68EFV/">1</a></td><td width="260"><a href="https://www.bilibili.com/video/BV1RoHX68EFV/">Parts and hardware list</a></td><td nowrap>1:32</td>
<td rowspan="12" align="center" valign="middle" width="210"><a href="https://space.bilibili.com/312747174"><img src="assets/social/bilibili-qr.jpg" alt="Bilibili: 机械行者Robo" width="200"></a><br><sub><b>机械行者Robo</b><br>UID 312747174</sub></td>
<td rowspan="12" align="center" valign="middle" width="210"><a href="https://www.xiaohongshu.com/user/profile/5ad950114eacab046016f038"><img src="assets/social/xiaohongshu-qr.jpg" alt="Xiaohongshu: 机械行者" width="200"></a><br><sub><b>机械行者</b><br>ID 270594280</sub></td>
<td rowspan="12" align="center" valign="middle" width="210"><a href="https://www.douyin.com/user/MS4wLjABAAAArLa_6yE3GE-AoRURoQnIHdbbI7yM-GHhzlgLZ-XbeYE"><img src="assets/social/douyin-qr.jpg" alt="Douyin: 机械行者Robo" width="200"></a><br><sub><b>机械行者Robo</b><br>ID 1852366168</sub></td>
</tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1Xppb6tECr/">2</a></td><td><a href="https://www.bilibili.com/video/BV1Xppb6tECr/">Lower legs</a></td><td nowrap>2:21</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1ycpb6yEwB/">3</a></td><td><a href="https://www.bilibili.com/video/BV1ycpb6yEwB/">Thighs</a></td><td nowrap>5:13</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1Kwpg6wE9G/">4</a></td><td><a href="https://www.bilibili.com/video/BV1Kwpg6wE9G/">Torso</a></td><td nowrap>2:29</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1EEpg6nEkD/">5</a></td><td><a href="https://www.bilibili.com/video/BV1EEpg6nEkD/">Neck</a></td><td nowrap>0:40</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1aKpE6hEzj/">6</a></td><td><a href="https://www.bilibili.com/video/BV1aKpE6hEzj/">Head</a></td><td nowrap>5:50</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1qpCyz7E2p/">7</a></td><td><a href="https://www.bilibili.com/video/BV1qpCyz7E2p/">Assembling the modules</a></td><td nowrap>2:55</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV167CyzDEyK/">8</a></td><td><a href="https://www.bilibili.com/video/BV167CyzDEyK/">Putting the robot together</a></td><td nowrap>2:32</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV13BkSzUEjB/">9</a></td><td><a href="https://www.bilibili.com/video/BV13BkSzUEjB/">Head wiring</a></td><td nowrap>4:06</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1YZWg62Eq8/">10</a></td><td><a href="https://www.bilibili.com/video/BV1YZWg62Eq8/">Torso wiring</a></td><td nowrap>0:59</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1Eih46HE8C/">11</a></td><td><a href="https://www.bilibili.com/video/BV1Eih46HE8C/">Servo ID setup and zero calibration</a></td><td nowrap>3:33</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1hHxe6jE16/">12</a></td><td><a href="https://www.bilibili.com/video/BV1hHxe6jE16/">Flashing the system image</a></td><td nowrap>7:42</td></tr>
</tbody>
</table>

### Print files and shopping list

Choose print resources for your servo version, then prepare the matching purchased parts.

| Resource | Servo version | Where to find it |
|---|---|---|
| **Print files and CAD** | **Feetech HD-1910** | [Feetech section](https://github.com/fanhao375/microduck-replica-cad#飞特-hd-1910-打印资料): print project, CAD sources and update notes |
| **Print files and CAD** | **Dynamixel XL330** | [XL330 section](https://github.com/fanhao375/microduck-replica-cad#dynamixel-xl330-打印资料): matching CAD sources and printing instructions |
| **Assembly shopping list** | **Feetech HD-1910** | **[Online preview](BOM/README.md)** · **[Download Excel](BOM/装配BOM-机械行者Robo-2026-11-02-带采购链接.xlsx)**　Revised by 机械行者Robo on 2026-12-28. 33 printed and 23 purchased items. Use a straight-through cable and eight skate bearings. |

**Ordering part of the Feetech build.** The November 2 [shopping list](BOM/README.md) includes the banana PCB in row 5, `hub 分线板 （含bamana PCB）`. Ask for that board once. For a set with `HAT拓展板`, `imu_to_dxl姿态模块电路板` and `结构金属件`, confirm how many hubs and metal parts come with it. The sheet leaves both quantities blank.

A complete leg uses five `飞特HD1910M舵机`, including [hip yaw](software/image/calib/hd1910-calibration.option-a.toml). For the URT2 adapter and debug cable, search for `飞特舵机URT2调试板` and `AMP2.0转5264 同向 microduck 舵机线`.

Mating parts from the two servo versions are not interchangeable. File versions and update dates are maintained in the respective CAD sections. This shopping list follows the Feetech build; XL330 servos and associated electronics need separate checks.

**How it is wired:** **[3D wiring diagram, live preview](https://fanhao375.github.io/microduck-replica/wiring3d/)** (the picture below opens it too). Rotate and zoom it, and step through every wire (battery → banana board → HUB → legs / head / IMU, plus the camera, ToF, speaker and each HAT connector).

Preview address: <https://fanhao375.github.io/microduck-replica/wiring3d/>

<div align="center">
  <a href="https://fanhao375.github.io/microduck-replica/wiring3d/"><img src="docs/wiring3d/preview.png" alt="Microduck 3D wiring diagram" width="420"></a>
</div>

---

## Where things stand

**Current status (reviewed 2027-01-01): the Feetech HD-1910 + Radxa ZERO 3W full-robot replica is assembled and operational; the first-use and motion workflows have passed real hardware validation.** [Recorded demos](#the-ducks-in-action) show walking, a forward roll and recovery, a handstand and jumping. On the evening of 2026-10-21, a newly assembled third duck completed the full sequence from flashing, Wi-Fi setup and calibration through gamepad pairing, e-stop testing, standing and walking. See the [hardware record](docs/update-history.en.md#latest).

**Released for Radxa ZERO 3W**　[Studio 2026.12.28](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.28) includes English, Russian and Chinese, optional J6 lighting and motion recovery. The [1104 image](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) ships with this release and control.69. This release passed offline checks. First boot, upgrades and recovery on existing cards, lighting and the four bundled motions still need hardware tests.

**Merged, awaiting release**　The Motions page identifies loaded policies. The next 1104 build targets [four upstream v12 policies](software/image/refresh1104/policies-v12/README.md) for sitting and standing, skating, crouching on skates and manually triggered recovery on skates. A regular software update keeps existing models and bindings. Offline checks are complete. First boot, upgrades, recovery, rollback and motion on hardware still need testing.

**Completed replica resources include** mechanical and wiring documentation, the assembly BOM, a flashable image, Studio and gamepad control. Upstream runtime and model sources and licenses are listed in [NOTICE](NOTICE.md). Independently trained policies, other board ports and new optional features have their own validation scopes and remain ongoing development.

[Update history](docs/update-history.en.md) and [early research notes](PROGRESS.md) preserve issues and unfinished work as they stood at those dates. Check the corresponding record for the validation scope of each software release, image or board revision.

---

## 🎓 Learn embodied AI with Microduck

Start with a [simulation replay](https://fanhao375.github.io/microduck-replica/motion-plaza/) or try a [short training run](software/training-studio/README.md). Five iterations check the training and export workflow. A policy still needs separate testing on the robot.

The [Embodied AI Atlas](https://github.com/fanhao375/embodied-ai-atlas) collects Chinese guides, papers and source links. Compare PPO with [Jiayi Weng’s heuristic learning](https://trinkle23897.github.io/beating-neural-nets/#zh) to see how simulation feedback can guide changes to controller code.

---

## 💻 Software · system image and Microduck Studio

<!-- Keep one row each for the current software and disk image. Put full release notes in the history, newest first. -->
| Published / refreshed | Radxa ZERO 3W | When to use it |
|---|---|---|
| 2026-12-30 | [Studio 2026.12.28](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2026.12.28) | Use Settings → Software Update on an existing 1104 card. This release adds optional J6 lighting, camera fill light and recovery for four bundled motions. |
| 2026-12-30 | [1104 SD image](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) | For new cards, Studio 2026.12.28 and control.69 are preinstalled. The filename keeps 20261104. Check the SHA-256 before [flashing](software/image/烧录和第一次使用.md). |

**Check bindings before updating.** With a compatible driver, Studio can install Shake, Squat, Jump and Headstand when torque is off and the policy has stopped. Installation does not play motions. Existing L3 and D-pad Left bindings may trigger Jump and Headstand respectively. [Motion recovery](software/studio/studio/bundled-actions/README.md) · [J6 lighting](software/studio/deploy/j6/README.md) · [Driver sources and builds](https://github.com/fanhao375/microduck/blob/534ae3c60e5c99e555118f84c4f90ec71ff108f5/docs/replica-builds.md)

<details>
<summary>Earlier software releases</summary>

- **2026-10-31** · [Mouth 34 and yaw 32 diagram correction](docs/软件修订-20261031-r1.md) · [Gamepad remapping, camera zoom and SSH guide](docs/功能软件升级-20261030.md) (Chinese)
- **2026-10-30** · [IMU diagnostics with no servos connected](docs/仅接IMU的独立诊断与软件更新-20261030.md) (Chinese)

[Full update history, downloads and verification notes](docs/update-history.en.md#software-and-image-releases)

</details>

<p align="center"><a href="software/studio/README.md"><img src="assets/studio-overview-20261025-demo.jpg" alt="Current Microduck Studio interface with simulated device readings" width="920"></a><br><sub>October 2026 · Studio interface demonstration with simulated device readings</sub></p>

**[Download the image for your board](#download-the-image-for-your-board)** · **[First-use guide](docs/上手指南/README.md)** · **[Studio documentation](software/studio/README.md)**

The image is free for personal non-commercial builds; see the release for component licences. Camera input defaults to a test source; see the release notes for physical camera and ToF verification limits.

---

## 🕺 Motion library · Motion plaza

[Motion Plaza](https://fanhao375.github.io/microduck-replica/motion-plaza/) lists simulations, sources, licences and download options. Shake, Squat, Jump and Headstand ship with Studio. The 13 official emotions come with the matching driver and need no model import.

<p align="center"><a href="https://fanhao375.github.io/microduck-replica/motion-plaza/"><img src="assets/motion-plaza-20261125.webp" alt="Microduck motion plaza: home page and all motions, sliding" width="920"></a><br><sub>The home page and the full motion list slide in turn; click to open the plaza</sub></p>

Import a downloaded package on the duck in **Studio → Motions** (software 2026.11.25 or later): play it once, or click a keycap to bind it to a gamepad button. You can also submit your own trained motions; see the plaza's submission section.

**[Open the motion plaza](https://fanhao375.github.io/microduck-replica/motion-plaza/)** · [All motions](https://fanhao375.github.io/microduck-replica/motion-plaza/#all) · [Studio motion import notes (Chinese)](https://github.com/fanhao375/microduck-replica/blob/microduck-software-v2026.11.25/software/studio/MODEL_IMPORT.md)

---

## 🔧 Mechanics · one-stop printing and assembly

**机械行者Robo maintains separate Feetech HD-1910 and Dynamixel XL330 resources.** Models, print projects and update notes live in the CAD repository; choose the files matching your servos.

| What you need | Where to find it |
|---|---|
| **Feetech HD-1910 · V3 · 2026-12-29** | [Bambu Studio 3MF](https://raw.githubusercontent.com/fanhao375/microduck-replica-cad/f65e7b2afc2983e4d4d4025a8f6bc3b41f2e2ed0/%E6%89%93%E5%8D%B0/microduck-%E9%A3%9E%E7%89%B9%E7%89%88-%20%E6%9C%BA%E6%A2%B0%E8%A1%8C%E8%80%85%20%E6%8B%93%E7%AB%B9%E6%91%86%E7%9B%98V3%E7%89%88%E6%9C%AC%20%E5%A2%9E%E5%8A%A0%E8%A1%A5%E5%85%89%E7%81%AF%E8%84%B8%E6%9D%BF%E6%A8%A1%E5%9E%8B%20BambuStudio2026-12-29.3mf) · [Plate guide](https://github.com/fanhao375/microduck-replica-cad#打印). Plate 6 holds the light-ready faceplate and lens mount. Plate 4 retains the HUB switch opening. [SolidWorks and STEP remain at v2.2](https://github.com/fanhao375/microduck-replica-cad/releases/tag/v2.2). |
| **Feetech HD-1910 roller skates · 2026-11-19** | 机械行者Robo updated the print project. Print two identical brackets, one for each side. Plate 6 holds four one-piece tires and uses TPU. [Download the Bambu Studio 3MF](https://raw.githubusercontent.com/fanhao375/microduck-replica-cad/2dd453f467af0469afb10a042f3cc02accc59bf3/%E6%89%93%E5%8D%B0/microduck-%E9%A3%9E%E7%89%B9%E7%89%88-BambuStudio2026-11-19.3mf) · [Feetech project on MakerWorld](https://makerworld.com.cn/zh/models/2963569-microduck#profileId-3478428) |
| **Models and print resources** | **[Feetech HD-1910 section](https://github.com/fanhao375/microduck-replica-cad#飞特-hd-1910-打印资料)** · **[XL330 section](https://github.com/fanhao375/microduck-replica-cad#dynamixel-xl330-打印资料)** |
| **Assembly tutorials** | **[Assembly manual PDF](https://github.com/fanhao375/microduck-replica-cad/blob/master/安装说明书/microduck装配安装说明书.pdf)** · **[Episode videos](#-assembly-videos)**; use the matching structural parts for each build |
| **Shopping list** | **[Online BOM preview](BOM/README.md)** · **[Download Excel](BOM/装配BOM-机械行者Robo-2026-11-02-带采购链接.xlsx)**　Feetech list revised 2026-12-28. The listed parts total about CNY 2,711.75. Check XL330 servos and electronics separately. |

[CAD repository releases](https://github.com/fanhao375/microduck-replica-cad/releases) · [Build log](BUILD-LOG.en.md)

---

## 🔌 Electronics · five circuit boards

This repository provides projects for the bus IMU board, servo bus hub and battery terminal board. The main board is a **Radxa ZERO 3W**, paired with Pollen Robotics' open-source **RPI Robot HAT**.

<table>
<tr>
<th>Bus IMU board</th>
<th>Servo bus hub</th>
<th>Battery terminal board</th>
<th>Main board<br>Radxa ZERO 3W</th>
<th>Official HAT<br>RPI Robot HAT</th>
</tr>
<tr>
<td align="center" valign="middle" width="170"><a href="assets/hw/imu-to-dxl-1v0a-3d.png"><img src="assets/hw/imu-to-dxl-1v0a-3d.png" alt="Bus IMU board 3D design preview" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/wire-hub-1v0a-3d.png"><img src="assets/hw/wire-hub-1v0a-3d.png" alt="Servo bus hub 3D design preview" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/pogo-pin-1v0a-3d.png"><img src="assets/hw/pogo-pin-1v0a-3d.png" alt="Battery terminal board 3D design preview" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/radxa-zero3w-official.webp"><img src="assets/hw/radxa-zero3w-official.webp" alt="Official Radxa ZERO 3W board overview" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/rpi-robot-hat-official.png"><img src="assets/hw/rpi-robot-hat-official.png" alt="Official Pollen Robotics RPI Robot HAT rendering" width="160"></a></td>
</tr>
<tr>
<td align="center" valign="top"><a href="assets/hw/imu-to-dxl-1v0a-pcb.png">PCB preview</a><br><a href="hardware/新版/imu_to_dxl_1V0A/">Project files</a></td>
<td align="center" valign="top"><a href="assets/hw/wire-hub-1v0a-pcb.png">PCB preview</a><br><a href="hardware/新版/wire_hub_1V0A/">Project files</a></td>
<td align="center" valign="top"><a href="assets/hw/pogo-pin-1v0a-pcb.png">PCB preview</a><br><a href="hardware/新版/POGO_PIN_1V0A/">Project files</a></td>
<td align="center" valign="top"><a href="https://item.taobao.com/item.htm?id=763812025816">Buy on Taobao</a><br><a href="https://docs.radxa.com/en/zero/zero3">Documentation</a> · <a href="https://docs.radxa.com/en/zero/zero3/download#hardware-design">Design files</a></td>
<td align="center" valign="top"><a href="https://github.com/pollen-robotics/elec_RPI_Robot_HAT">KiCad sources</a><br><a href="https://github.com/pollen-robotics/elec_RPI_Robot_HAT/tree/main/production">Production files</a></td>
</tr>
</table>

The first three images are custom-board design previews; the Radxa and HAT images come from official resources. Click an image for full size; see [image credits](assets/hw/official-board-images.md). Radxa provides schematics, 2D dimensions and 3D models. See the custom projects for EasyEDA Pro files, STEP models and physical validation status.

[All hardware projects](hardware/README.md) · [Three-board notes](hardware/新版/README.md) · [Bus IMU firmware](hardware/imu_to_dxl/README.md)

---

## 🧠 Actuator modelling · Feetech's official BAM

[**Feetech's official HD-1910 BAM**](https://gitee.com/ftservo/ftservo-bam) provides actuator models and identified parameters as a reference for simulation training. This repository includes an open-source [training project](software/training/README.md) and [web training workbench](software/training-studio/README.md); see the [parameter notes](docs/HD-1910-M6参数来源.md) for the model configuration and parameter sources used here.

---

## 🖥️ Open-source training workbench · Microduck Training Studio

We also built **Microduck Training Studio**: create training experiments on a computer, view curves, pause and resume, evaluate checkpoints and export ONNX models through a browser. It runs separately from Studio on the duck.

<p align="center"><a href="software/training-studio/README.md"><img src="assets/training-studio-20261025-demo.jpg" alt="Actual Microduck Training Studio interface showing a 3D model, training controls and synthetic demo metrics" width="920"></a><br><sub>Training workbench in demo mode: the 3D view is a model preview and the curves use synthetic data</sub></p>

The real-GPU short-run, evaluation-video and model-export pipeline has been verified. Long training and physical validation of our own trained policies remain pending.

**[Training workbench and usage](software/training-studio/README.md)** · **[Action Lab guide](software/training-studio/web/custom-actions.md)** · **[Training engine](software/training/README.md)** · [Verification record](software/training-studio/docs/verification.md)

---

## 🧰 Tools · flashing, debugging and references

The [tool index](tools/README.en.md) groups utilities by the task you want to perform.

| Task | Tools and links |
|---|---|
| Flash an image | **[Rufus portable EXE](tools/rufus/rufus-4.15p.exe)** · [Flashing guide](tools/rufus/README.md) |
| Serial and servo debugging | **[Feetech FD and serial utilities](tools/飞特/README.md)** · [3D servo web console](tools/servo-web/README.md) |
| Read Feetech references or use an SDK | **[Official manuals, model specifications and SDKs](docs/飞特资料/README.md)**, with official version checks and separate offline snapshot dates |
| Test servos and investigate motion | [HD1910M tester](tools/FeeTech_HD1910M_Servo/README.md) · [STS3215 tester](tools/sts3215Servo_testtool/README.md) · [Gait analysis](tools/gait-analysis/README.md) |

---

## 🦆 Contributions from the flock

This repo is not one person's work. Merged code and bench-verified findings are credited here.

| Who | What they contributed |
|---|---|
| [@yoyojacky](https://github.com/yoyojacky) | **A Rust test tool for Feetech servos** ([PR #27](https://github.com/fanhao375/microduck-replica/pull/27), merged). A minimal STS/SCS protocol implementation of his own (framing, checksum, ping, register read/write, status parsing). The CLI scans the bus with a progress bar, reads status, moves a servo to a position, and runs single or batch tests that report position error, peak current, peak load, voltage and temperature, with a PASS/FAIL verdict — one command gives you a bench acceptance table → [`tools/sts3215Servo_testtool/`](tools/sts3215Servo_testtool/) |
| [@Abo1ish](https://github.com/Abo1ish) | **IMU board firmware + attitude view in the debug console** ([PR #32](https://github.com/fanhao375/microduck-replica/pull/32), merged). A base STM32G031 firmware for the imu_to_dxl board that Pollen never open-sourced, verified on real hardware, with host-side tests and a [`VALIDATION.md`](hardware/imu_to_dxl/firmware/VALIDATION.md) that is clear about its limits → [`hardware/imu_to_dxl/firmware/`](hardware/imu_to_dxl/firmware/). He also streams the IMU attitude over J-Link into the web debug console, so the 3D duck's body turns with the real board (`--imu-jlink`, or `--imu-demo` with no hardware) → [`tools/servo-web/`](tools/servo-web/) |
| [@yansis2026](https://github.com/yansis2026) | **Mobile console and offline voice control** ([PR #52](https://github.com/fanhao375/microduck-replica/pull/52), merged). The `/m` console provides a phone gamepad, model management, and a camera view. The phone sends microphone audio to the duck over HTTPS for onboard Vosk recognition, which works offline over the duck's hotspot. The contributor tested the workflow on their own duck. The merged revision passed software regression tests and awaits another hardware run. See the [mobile and offline guide](software/studio/deploy/OFFLINE.md). |
| [@Liangjin5437](https://github.com/Liangjin5437) | **[fanduck for Android](software/fanduck-app/README.md)** ([PR #99](https://github.com/fanhao375/microduck-replica/pull/99)). Thank you for bringing Bluetooth setup, live video, dual joysticks, motions and voice controls to a standalone app, and for sharing the Flutter source, tests and build guide. |
| [@Liangjin5437](https://github.com/Liangjin5437) | **Two board ports.** Cubie A7Z provisioning, grouped UART reads for Feetech HD-1910 and bus IMU, Studio, thermal control and image tooling ([#54](https://github.com/fanhao375/microduck-replica/pull/54)), followed by a [4:3 IMX219 preview](radxa-cubie-a7z/control/camera/README.md) tested on the contributor’s A7Z ([#58](https://github.com/fanhao375/microduck-replica/pull/58)). [Orange Pi Zero 3W (A733)](software/orangepi-zero3w/README.md) adds a preinstalled Studio, first-use password setup and a read-only controller ([#55](https://github.com/fanhao375/microduck-replica/pull/55)). |
| [@wwwgrass](https://github.com/wwwgrass) | **Studio voice, calibration and device maintenance.** Added [Doubao speech replies and browser audio previews (#61)](https://github.com/fanhao375/microduck-replica/pull/61), [mobile AI chat with head and beak movement and camera input (#62)](https://github.com/fanhao375/microduck-replica/pull/62), and [IMU mounting checks and saving in the HOME stance (#63)](https://github.com/fanhao375/microduck-replica/pull/63) with a compatible driver. Studio also gained [configuration backup and restore, safe shutdown and phone certificate download (#64)](https://github.com/fanhao375/microduck-replica/pull/64). The optional [IMX219 low-light exposure patch (#65)](https://github.com/fanhao375/microduck-replica/pull/65) has been compiled. Low-light image quality still needs a hardware check. |
| A member of the WeChat group | **Boot recipe for the Radxa Zero 3W V1.12J.** On this batch (WiFi changed to AIC8800DS2), swapping in Radxa's bootloader is not enough. He found by testing that the device tree has to come from Radxa too: **B1 bootloader + B1 DTB + Armbian 6.1.115 kernel + Trixie userland**, and got it booting → written up in the [pitfalls log](踩坑记录.md#软件) and the [image guide](tools/radxa/镜像使用说明.md) (both Chinese) |

---

## Projects from the flock

Some people build duck-related things in their own repos. The good ones get a shout-out here:

| Project | Author | What it does |
|---|---|---|
| [microduck-color-studio](https://github.com/LathamZ/microduck-color-studio) ([live demo](https://lathamz.github.io/microduck-color-studio/)) | [@LathamZ](https://github.com/LathamZ) | **A 3D color studio for the duck: settle the colors in your browser before you print.** Color each of the 70 parts, pick a material (PLA / matte / PETG / metallic / carbon fiber / TPU) and lighting to preview. Enter the filaments you already own and it recommends palettes from your stock (use what you have / add one color / acrylic accents). You can also import your own 3MF (e.g. the Feetech version) and export a **colored multi-plate 3MF** plus per-part STLs, with presets for Bambu P1S / A1 mini / H2D. Chinese and English UI, works on mobile |
| [MICDUCK_FTHD1901_REBUILD](https://github.com/fengj4780-sudo/MICDUCK_FTHD1901_REBUILD) | [@fengj4780-sudo](https://github.com/fengj4780-sudo) | **Feetech-build structural rework with optional CNC reinforcement.** Builds on our [editable SolidWorks drawings](https://github.com/fanhao375/microduck-replica-cad): adapted to the Feetech servo (written as HD1901 in that repo; the part files are HD-1910-C001), weak parts reinforced, assembly interferences fixed and some broken models repaired. **Five leg parts can be made as CNC parts** for better load paths (still being prototyped; the author estimates about ¥45 for all five including shipping); printing them instead also works and is stronger than the original. Includes a one-click 3MF (Bambu H2D, 0.4 mm, 5 plates) and the reworked SolidWorks drawings (Chinese) |
| [MicroDuck-Fan](https://github.com/redelephant2025/MicroDuck-Fan) | [@redelephant2025](https://github.com/redelephant2025) | **Head cover with an integrated fan mount.** Choose a 1504 axial fan or a 2006 side-discharge blower. Includes STL files for the cover and retaining strips, screw sizes and installation diagrams. The author has test-sliced both versions. Physical fit and cooling performance remain unverified. Check clearance at the upper corners of the main board and HAT. |
| [Microduck-kissqy](https://github.com/kissqy/Microduck-kissqy) | [@kissqy](https://github.com/kissqy) | **A reference for Feetech HD1910 training workflows and robot control.** Includes a training console, environment setup and job management guides, ONNX model export, a robot control console, firmware and demo videos. Recommended in the algorithms section for the practical training workflow |
| [Microduck-HL](https://github.com/DesertsP/microduck_hl) | [@DesertsP](https://github.com/DesertsP) | **HD-1910 walking controller in C.** Runs without a neural network. Some feedback terms were fitted from policy demonstrations during development. [Provenance](https://github.com/DesertsP/microduck_hl/blob/main/docs/POLICY_PROVENANCE.md). |

Built something for the duck (a tool, tutorial, mod, policy…)? Open an issue with the link and we'll add it.

Want to join in: open an [issue](https://github.com/fanhao375/microduck-replica/issues) or send a PR.
Hardware, firmware, algorithms, documentation, measured data — all of it counts. **Measured data especially**: the rule in this repo is that results get recorded honestly, positive or negative.

---

## Documentation

Paths are relative to this repository's root. Mechanical CAD is maintained in a separate repository.

| Project | Repository location | Description and links |
|---|---|---|
| First use and assembly | [CAD repository](https://github.com/fanhao375/microduck-replica-cad) · [BOM/](BOM/README.md) | [First-use guide](docs/上手指南/README.md) · [Shopping list](BOM/README.md) · [Assembly videos](#-assembly-videos) |
| Software and image | [software/](software/README.md) | [Studio](software/studio/README.md) · [Image build](software/image/README.md) |
| Training workbench and project | [software/training-studio/](software/training-studio/README.md)<br>[software/training/](software/training/README.md) | Browser workbench, simulation environment and model export |
| Electronics and firmware | [hardware/](hardware/README.md) | [Board projects](hardware/README.md) · [IMU firmware](hardware/imu_to_dxl/README.md) |
| Debug and analysis tools | [tools/](tools/README.en.md) | [Tool index](tools/README.en.md) · Flashing, serial debugging, Feetech references and analysis |
| Documentation and records | [docs/](docs/README.en.md) | [All documentation](docs/README.en.md) · [Pitfalls](踩坑记录.md) · [Debug log](调试记录.md) · [Build log](BUILD-LOG.en.md) |
| History and community | [docs/](docs/README.en.md#research-and-archives) | [Upstream updates (Chinese)](docs/官方更新跟踪.md) · [Update history](docs/update-history.en.md) · [Community contributions](docs/community-contributions.en.md) |

---

## Licence and sources

Code, simulation assets and bundled models have separate licences. See [licensing and attribution](NOTICE.md) and the [model terms](software/image/overlay/usr/share/doc/microduck/模型说明.txt); **the replica image is for personal non-commercial builds and must not be distributed with paid products**.

This third-party project is not affiliated with or endorsed by Pollen Robotics.

### ❤️ Support the author

This project has grown through hands-on assembly, debugging, software development and documentation. If the resources and tools have helped you, a Star ⭐, bug report or build story is always welcome. You can also leave a voluntary tip to buy the author a coffee and support continued maintenance. Thank you to everyone helping the duck along.

<p align="center"><a href="assets/wechat-support.jpg"><img src="assets/wechat-support.jpg" alt="WeChat tip QR code; click to view the original image" width="240"></a><br><sub>Optional support via WeChat · Click the image for full size</sub></p>
