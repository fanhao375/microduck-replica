# 蓝牙录音组件（BlueALSA）离线安装包

蓝牙耳机当鸭子的麦克风用，要 BlueALSA 守护进程以 HFP 通话网关（`bluealsa -S -p hfp-ag`）运行，再加 ALSA 蓝牙插件。公版卡上没有这几样，所以随软件升级包带上这三个包，由中控离线安装，不联网、不调 apt。

| 包 | 版本 | 是什么 | sha256 |
|---|---|---|---|
| `libldacbt-abr2` | 2.0.2.3+git20200429+ed310a0-5 | LDAC 自适应码率库（`bluez-alsa-utils` 的依赖） | `a92ee0393921c1694ffae70fa7c328a6bbd33941447cead62759a6a07ac2a184` |
| `libasound2-plugin-bluez` | 4.3.1-3 | ALSA 蓝牙插件（`libasound_module_pcm_bluealsa.so` 等） | `99a3018d52b1f7491dd74b7b2737788dfe6698ece268ad0d078de486b80f5618` |
| `bluez-alsa-utils` | 4.3.1-3 | `bluealsa` 守护进程、`bluealsa-cli`、`bluealsa.service` | `1ec66fb1d410a70b76679b87650b2f73ec0b5192845e08a4397d4f885f2eec6c` |

文件名就是 Debian 的原名（`<包名>_<版本>_arm64.deb`），三个包按上表顺序一次装。其余依赖公版卡上都有。

## 来源

Debian 13（trixie）arm64 官方仓库，原样下载，没有改过：

- `bluez-alsa-utils`、`libasound2-plugin-bluez`：<http://deb.debian.org/debian/pool/main/b/bluez-alsa/>
- `libldacbt-abr2`：<http://deb.debian.org/debian/pool/main/libl/libldac/>

## 许可

- bluez-alsa（`bluez-alsa-utils`、`libasound2-plugin-bluez`）：MIT
- libldac（`libldacbt-abr2`）：Apache-2.0

许可原文在本目录的 `licenses/` 下（从这几个包里的 `usr/share/doc/<包名>/copyright` 原样取出）：`bluez-alsa.copyright`、`libldac.copyright`。

## 由谁安装

`../voice_components.py`（root 小助手的 `voice-components` 动词）。它装之前逐个核对上表的 sha256（必须是普通文件，不能是符号链接），对不上就不装；已经装了同版本或更新版本的包会跳过；已经有带 `hfp-ag` 的 `bluealsa` 进程（包括以前手动装好的）就什么都不动。

换包时要同时改 `voice_components.py` 里的 `PACKAGES`（包名、版本、文件名、sha256）和这份说明；`tests/test_voice_components_helper.py` 会核对写死的 sha256 和这里的文件是否一致。

本目录在 `.gitattributes` 里标成二进制：上面那条 `software/studio/deploy/** text eol=lf` 会把 `.deb` 当文本改换行，包就坏了。

## AirPods 录不到声音

这几个包里的 BlueALSA 只录音时不往耳机发包，AirPods 收不到包就不回传麦克风的声音。源码补丁和编译、替换方法见 [`software/firmware-overrides/bluez-alsa/`](../../../firmware-overrides/bluez-alsa/airpods-microphone.md)。上面这几个包没有改。
