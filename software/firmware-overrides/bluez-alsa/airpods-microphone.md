# BlueALSA 补丁：AirPods 当语音麦克风

在 Radxa ZERO 3W（AIC8800D80，蓝牙走串口）上，AirPods 能配对、能连上，麦克风页也显示「通话服务就绪」，但点「连接并使用」后试录一直失败，提示「耳机没有回应通话声道」，录不到声音。这个补丁改 BlueALSA 源码，改完要自己编译并替换鸭子上的 `/usr/bin/bluealsa`。只更新 Studio 不会生效。

基线是 [bluez-alsa v4.3.1](https://github.com/arkq/bluez-alsa/tree/v4.3.1)。Debian 的 `bluez-alsa 4.3.1-3`（`bluetooth-audio/` 里带的就是它）没有给上游源码打补丁，这个补丁也能直接用在 Debian 源码包上。

## 原因

AirPods 要先收到网关（鸭子）发来的语音包，才开始回传麦克风的声音。BlueALSA 只在有程序往耳机放声音时才发包。鸭子的语音只录音、不往耳机放声音，所以一个包都不发，两边一直互相等。手机通话时没人说话也会一直发静音包，所以碰不到这个问题。

用 btmon 抓包看到的情况：

- 通话通道（eSCO）用 mSBC 建立成功，每个包 60 字节。耳机每 7.5 毫秒发来一个包，但芯片把每一个都标成「没收到数据」（`SCO Data RX … flags 0x02`）。鸭子发出去的包是 0 个。
- 绕开 BlueALSA，自己开同一条通道做对照：前 3 秒只收，每秒收到 131–134 个包，全部没数据。后 6 秒每收到一个包就回一个 mSBC 静音帧，第 1 秒有 117/133 个包带数据，之后每秒 131–134 个包几乎全部带数据，解出来就是说话的声音（-24～-30 dBFS）。

还有一处相关问题：`hci_sco_get_mtu()` 只修正 USB 蓝牙的 SCO 包长，串口芯片返回的是芯片缓冲区大小 255。mSBC 编码线程要凑够 255 字节才往外写，可它的缓冲区只放得下 3 帧（180 字节），永远凑不够；缓冲区满了以后编码函数又不再取声音数据，线程就在 `sco_msbc_enc_thread` 的循环里一直空转。补丁前试过往耳机放静音，现象正是这样：鸭子一个包都没发出去，bluealsa 不再响应 D-Bus，`systemctl restart` 也卡住，只能 `kill -9`。

## 补丁改了什么

[airpods-msbc-silence.patch](airpods-msbc-silence.patch) 只改两个文件，一共加了 36 行：

| 文件 | 改动 |
|---|---|
| `src/sco-msbc.c` | mSBC 解码线程每收到耳机一个包，如果对面的放音端没有客户端在用，就回一个 mSBC 静音帧（60 字节，带 H2 头和序号）。有程序往耳机放声音时不发，交给原来的编码线程 |
| `src/hci.c` | 不是 USB 的蓝牙适配器、通话走透明模式（mSBC）时，SCO 包长按 60 字节算（PipeWire 也是一次写一个 60 字节的包） |

CVSD（窄带通话）的代码没改。

## 编译和替换

在鸭子上编译（Debian 13 arm64）：

```sh
sudo apt install build-essential autoconf automake libtool pkg-config \
  libasound2-dev libbluetooth-dev libdbus-1-dev libglib2.0-dev libsbc-dev libspandsp-dev
patch_file="$(pwd)/software/firmware-overrides/bluez-alsa/airpods-msbc-silence.patch"   # 在本仓库根目录运行
cd /tmp && wget https://github.com/arkq/bluez-alsa/archive/refs/tags/v4.3.1.tar.gz
tar xzf v4.3.1.tar.gz && cd bluez-alsa-4.3.1
patch -p1 < "$patch_file"
autoreconf --install
./configure --prefix=/usr --sysconfdir=/etc --localstatedir=/var --enable-msbc
make -j2
```

替换系统里的程序。`dpkg-divert` 把原版改名为 `/usr/bin/bluealsa.distrib` 留着，以后升级软件包也不会覆盖换进去的程序：

```sh
sudo dpkg-divert --local --rename --divert /usr/bin/bluealsa.distrib --add /usr/bin/bluealsa
sudo install -m 0755 src/bluealsa /usr/bin/bluealsa
sudo systemctl restart bluealsa
```

换回原版：

```sh
sudo rm /usr/bin/bluealsa
sudo dpkg-divert --local --rename --remove /usr/bin/bluealsa
sudo systemctl restart bluealsa
```

`voice_components.py` 看到已经有带 `hfp-ag` 的 bluealsa 进程就不会再动它，所以中控不会把换进去的程序装回原版。

## 实测

在一台 Radxa ZERO 3W（AIC8800D80，蓝牙补丁 2023-11-06 git 1f5d13b，Armbian 26.2.1，软件 2026.12.8）上：

| 耳机 | 编码 | 补丁前 | 补丁后 |
|---|---|---|---|
| AirPods 第 2 代 | mSBC | 「连接并使用」试录 4 次都失败 | 「连接并使用」成功（试开通话声道 0.9 秒），复读自测有回放，口令能认出 |
| AirPods Pro | mSBC | 没测 | 「连接并使用」试录通过 |
| JBL E25BT（只支持 CVSD） | CVSD | 没测 | 能收音（391/397 个包带数据），口令能认出（把握度 0.67–0.95） |

## 已知限制

- 只给 mSBC 补了静音包。只支持 CVSD 又要先收到包才回传的耳机，这个补丁管不了（JBL E25BT 不用补）。LC3-SWB 也没改，上面那样编译时也没开它。
- 上面的编译方式只开了 mSBC，跟 `bluetooth-audio/` 里的 Debian 包比，少了 LC3-SWB、aptX、aptX-HD、FastStream、LDAC、MP3、Opus、oFono、MIDI 和调试日志。鸭子只用 `hfp-ag`，不受影响。要随软件包发给大家，应该按 Debian 的 `debian/rules` 重新打 `bluez-alsa-utils` 包，并改 `voice_components.py` 让已经装好原版的鸭子也能升上去。这两件这次都没做。
- 第二处改动（60 字节包长）就是为了修上面那个往耳机放声音时的空转。鸭子的语音不往耳机放声音，补丁后这条路没有再实测过。
- 只测了上面这一种板子和芯片。USB 蓝牙走的是 BlueALSA 原来的 USB 分支，不受第二处改动影响。
