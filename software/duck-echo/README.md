# 鸭子本地语音与听音乐

新版默认单击手柄右摇杆按钮 **R3** 开启监听，短“嘎”一声；松手说话，再次单击关闭，低“咕”一声。网页开关采用同样提示，只在实际切换时叫一次；Select、断开和服务退出等自动取消保持安静。默认 `ECHO_REPLY_MODE=duck`：已启用声控时执行明确坐站口令，音乐模式回答明确音乐问题；普通或未识别的话语保持安静，不复读人的声音，也不提供自由聊天。关闭会取消待处理的识别并停止录音/复读，再播放关闭提示。

提示声使用安装音效库的 WAV 时长，再加 100 毫秒启动余量和 350 毫秒尾音，期间暂停收音；提示声结束后稍停再说话。每次服务启动仍默认关闭监听和听音乐。

录音回放保留为单独的 `record` 命令，暂不绑定新按钮。明确需要旧复读行为时，可设置 `ECHO_REPLY_MODE=echo` 或传 `--reply-mode echo`；此时默认音调和语速提高到 1.25 倍，设为 1.0 可恢复原声。网页遥控页语音卡上有「复读」开关，可以随时切换：开着时没认出口令的话用鸭子声复读一遍，口令照常执行；开机按网页上存的选择，没在网页上选过才按 `ECHO_REPLY_MODE`。

本轮语音和网页音乐面板已通过SSH上机，分句问题经真人复测恢复。外放音乐声学和身体动作效果仍待真人验收，软件测试不代替这两项。详见 [本轮验证](../../docs/superpowers/verification/2026-10-25-audio-interaction.md)。下文初版历史验收对应按住说话的版本。

这是独立服务，通过 SSH 安装，沿用主程序的坐立动作接口，不重新烧录或重启 robotd/padd。只读旁听实体手柄，不独占输入设备。声音只放在内存，不保存对话录音文件。

**初版历史验收：2026-10-25 通过 SSH 部署到 duck-0de6（192.168.0.102），设为开机自启动。真实麦克风采集、变调回放、实体手柄 R3 按住/松开跑通。45项软件测试通过；用户随后明确确认真人语音“站起来和坐下都成功”。**

实际手柄为 Nintendo Switch Pro Controller，输入设备 /dev/input/event4。安装前后 robotd PID 1090、padd PID 1128 及启动时间均未变化，控制环保持 50 Hz。已设置服务 enabled，未为此重启整机；已配对手柄开机回连后，复读服务会自动检测。

适用硬件：64 位 Linux、TLV320AIC3104 HAT、已有正常的喇叭播放通路、支持 BTN_THUMBR 的实体手柄。默认使用板载 Mic3R。外接 J2 使用 Line1L、J9 使用 Line1R，在 Studio「麦克风」页可选仅 J2、仅 J9 或 J2＋J9，未选中的端口关闭，重启后恢复所选输入；信号混入右 ADC（`--channel 1`）。原有 `external` 设置仍表示双口，`both` 仍表示板载加双口。仅 J2 需要 `Right PGA Mixer Line1L Switch`，仅 J9 需要 `Right PGA Mixer Line1R Switch`；选择缺失的接口会报错且不写声卡。旧的双口选项在没有 J9 开关的声卡上仍只接 J2。HAT 的外接输入各自带约 20 mV 直流，放大太高会削顶出滋啦声，所以用到外接口时采集放大降下来：仅打开 J2 或 J9 时 25 dB，J2、J9 都打开时 20 dB，只用板载回到 30 dB。持续监听时录音先过 GStreamer 的 webrtcdsp 降噪：左声道保留原始声音给听音乐，右声道是降噪后的声音给口令和复读；档位在遥控页语音卡上选（关 / 低 / 中 / 高 / 最高），没选过按 `ECHO_DENOISE`（默认 high）；系统里没有 webrtcdsp 时不降噪，页面上也不出档位。不支持网页模拟手柄的 R3。

降噪模式下，开启监听或切换麦克风 / 降噪档位后，会用最初约 0.6 秒的有效录音估计背景声。提示声后先安静约 1 秒，再说口令；这段录音会在估计后重新判断，避免直接丢掉第一句短口令。普通回放结束沿用已学习的背景声，不反复校准。这样可避免较高底噪一直被判作人声、每次拖满 10 秒才送识别。噪声估计不改变口令执行条件，也不能修复模拟输入已经削顶的录音。

## 听音乐与明确提问（已上机，外放与动作效果待验收）

网页可分别控制监听和听音乐；打开听音乐会同时打开麦克风，关闭监听会一起关闭音乐模式。R3 和网页读取同一个实际监听状态。实体手柄关闭时仍可从网页开始收音；真正的手柄断开、Select、输入溢出和服务退出会取消当前输入。

音乐模式复用这一条麦克风流，按短时能量起音及包络重复证据估计节奏和粗略感觉。轻快、舒缓、摇摆只是节奏反馈，不代表准确曲风或情绪识别。音乐不会送去普通复读或坐站口令识别。说“感觉怎么样”“喜欢这种歌吗”等明确问题时，单独的本地流式识别器复用已有 Vosk Model，按近期可靠节奏调用原生 chirp、coo、greet 音效；没有可靠节奏用 inquire。完整问题的逐词置信度至少 0.8；稳定完整 partial 保持 0.5 秒可以在音乐持续时回答，回应间隔至少 4 秒。提示声和尾音期间抑制自身收音。

连续采集请求 20 毫秒 period、80 毫秒 buffer；节拍时间按样本推进，避免驱动成批送达造成节奏失真。重复性估计只保留有限数值包络，每秒最多计算五次，状态读取复用缓存。平滑音乐通常需要数秒重复证据；没有清晰重复、声音停止或采集过期时不生成节拍。稳定读数只是音量包络的周期估计，强弱拍、倍速及混合节奏仍可能存在歧义；不同证据冲突时优先较强支持，不能保证唯一的音乐拍点。

仅 toggle 模式提供私有 `/run/duck-echo/control.sock`（目录 0700、socket 0600）。每连接一条 UTF-8 JSON 行，最多 8192 字节。`{"method":"status"}` 读取状态，`{"method":"set","listening":true,"music":true}` 调整开关，布尔值必须是 JSON true/false。hold 保留旧的按住说话行为。

`{"method":"microphone","source":"external"}` 切换实际输入，source 可选 `onboard`、`external_j2`、`external_j9`、`external`、`both`、`bluetooth`。切换保留监听及音乐开关，丢弃旧输入的待处理语音。状态中的 `microphone_source` 表示已确认的路由，`microphone_level_dbfs` 表示右 ADC 当前窗口去直流后的 RMS 电平，显示下限为 −96 dBFS。无法确认路由、没有新鲜电平时，对应字段为 null。Studio 把用户选择保存在 `/var/lib/microduck-studio/microphone-source.json`。服务启动后按该选择恢复路由，监听初始为关闭。

音乐问答需要已安装本地识别模型。模型未就绪会在状态里显示音乐识别故障；单独的录音回放及显式 echo 模式仍可使用。软件假 ALSA/UNIX socket 测试不等于真实外放音乐、混响和提问识别已通过验收。

## 中文口令模式

本地声控模式：说“坐下”“坐下来”“站起来”“起立”等明确短口令时执行对应动作；普通话语默认不回放。“不要坐下”、多个动作混在一句里、低置信度识别不会触发动作。按 Select、手柄断线或输入溢出会取消未执行的旧口令并关闭持续监听。

已经在鸭子 CPU 上通过 14 条合成测试语音，覆盖正向口令、否定、引用、混合动作和普通话语，识别约 0.26–0.51 秒，峰值内存约 144 MB。使用含未知语音及否定形式的小词表，避免完整听写的 6–7 秒延迟。用户随后使用实际麦克风与 R3 测试，并确认站起和坐下均成功。

验收后曾出现 SSH 与网页均不可达。后续经蓝牙配网恢复连接，将这台鸭子固定到 TP-LINK_5G_6494（5240 MHz），关闭其他已保存网络的自动连接及 Wi-Fi 省电。网页连续 20 次访问均成功。语音关闭约 160 秒、开启约 180 秒的蓝牙记录均无断链，手柄数据最大间隔均不足 49 毫秒；开启期间完成真人复读、坐下与站起，已取得两次动作 accepted=true 的日志。用户确认复读和摇杆均正常；另一次看到灯闪时，动作也正常，记录中没有对应断链。此前日志确有真实掉线，尚未确定其原因，短时复测不能证明长期间歇问题彻底消失。详见 docs/network-20261025.md 与本地 artifacts/duck-network-20261025/final-verification.json。

使用 Vosk small-cn-0.22，模型和依赖放在 /opt/duck-echo 内，不上传语音。完整录音不写入文件，日志只记口令类别、置信度和动作回执，不记普通对话文本。每次会先读当前坐立状态，重复“坐下”不会反向站起；主程序拒绝姿态请求时不绕过。坐着卸力后的恢复仍遵循现有固件要求。

单击模式在说话停顿后处理一句，最长 10 秒；识别结果超过 6 秒不再执行。自己复读和动作提示声期间会抑制收音，尾音结束后继续监听。普通自动分句适合安静环境，持续外放音乐时应开启音乐模式。

需要恢复旧版按住说话时，在 `/etc/default/duck-echo` 中设置 `ECHO_TRIGGER_MODE=hold`，然后只重启 `duck-echo` 服务。hold 模式仍在松开 R3 后处理；声控录满 10 秒时取消这一句。

```bash
# 先更新运行文件，再准备本地识别依赖和模型。离线安装可提供 ARM64/cp313 wheels。
sudo python3 /home/radxa/duck-echo/install.py
sudo python3 /opt/duck-echo/install_speech.py --mode actions \
  --archive /home/radxa/duck-echo/vosk-model-small-cn-0.22.zip \
  --wheels /home/radxa/duck-echo/arm64-wheels

# 观察识别，暂不执行动作：
sudo python3 /opt/duck-echo/install_speech.py --mode shadow

# 关闭口令识别（需要复读时另设 ECHO_REPLY_MODE=echo）：
sudo python3 /opt/duck-echo/install_speech.py --mode off
```

来源：[Vosk 官方模型](https://alphacephei.com/vosk/models)、[ARM64 安装支持](https://alphacephei.com/vosk/install)。

## SSH 上机

将本文件夹上传到鸭子的 `/home/radxa/duck-echo`。在鸭子上执行：

```bash
cd /home/radxa/duck-echo
arecord -l
python3 duck_echo.py devices
sudo python3 install.py prepare-mic
python3 duck_echo.py probe --seconds 3
python3 duck_echo.py record --seconds 4
sudo python3 install.py
journalctl -u duck-echo -n 30 --no-pager
```

`probe` 的 3 秒内在麦克风旁说话，输出包含 peak、rms、dbfs；静音/过短/采集失败时退出码为 2。`record` 命令在 4 秒内录音，然后播放；播放进程退出成功才会输出 `playback_ok: true`。进程成功仍需耳朵确认实际音质和喇叭响度。

安装需要 sudo；服务以 radxa 用户运行，并加入 audio/input/robot 附加组。依赖系统 Python 3、alsa-utils 和 systemd，无需下载 Python 包。

## 原声与设备设置

```bash
sudo nano /etc/default/duck-echo
# ECHO_PITCH=1.0 为原声，1.25 为较高较快的声音。
# ECHO_CHANNEL=1 为 Mic3R 右声道；仅硬件确实接左路时改成 0。
# ECHO_DENOISE=off|low|moderate|high|very-high 为降噪档位；遥控页上选过的优先。
sudo systemctl restart duck-echo
```

仅重启复读服务。声卡名不同则修改 ECHO_CAPTURE/ECHO_PLAYBACK；本安装脚本的麦克风设置专用于 aic3104，其他声卡须另按其硬件确认采集通路。

## 诊断与撤回

- 配套新版 padd 存在时，服务读取 `/run/padd/mapping-state.json`，选择 padd 的实际 evdev 节点，即使该手柄没有 Linux 默认 BTN_THUMBR（318）也支持。自定义 R3／Select 按原始按钮或帽轴绑定处理；自定义配置省略 R3 时不回退 318。旧安装从未提供该状态文件时，才沿用第一个支持默认 R3 的手柄。
- 校准暂停会取消现有监听、识别、待执行动作和回放，期间按键只更新基线；配置、设备、进程或暂停状态变化都会重新建立按键基线。启动或恢复时已按住 R3，需要先释放再按。已经读过新版状态后，状态消失／损坏／进程退出时保守停用，直到有效状态恢复。
- 录不到声音：查看 `arecord -l`、probe 电平和 Mic3R 焊接/线路；尚未验证本机硬件，不把静音归因为软件或焊接。
- 播放提示 Device busy：松开原有发声扳机后再试。原生音效与复读可能竞争硬件播放通路；本版会报错，不会停止 robotd 或篡改全局 ALSA 播放配置。
- 变调同时改变语速；本版支持按键后识别坐立短口令，不含连续唤醒、自由对话和保持语速的变声。

```bash
sudo systemctl stop duck-echo
sudo python3 /opt/duck-echo/install.py uninstall
```

卸载会关闭复读服务并恢复安装前的麦克风采集设置。程序和备份留在 /opt/duck-echo、/var/lib/duck-echo；喇叭音量不受该安装脚本修改。安装或升级失败时会尝试恢复本次修改的文件、采集设置和此前的复读服务状态；恢复失败会明确输出错误。

## 离线验证

```bash
python3 -m unittest discover -v
python3 duck_echo.py --help
```

Linux 集成测试用临时假 arecord/aplay/amixer 程序运行真实子进程，覆盖录放、限时、断线、声卡忙碌、麦克风设置恢复；不代表真机声音已经验收。


### 可选 RNNoise 实时降噪

安装 RNNoise 资源后，遥控页的“最高”降噪档使用 RNNoise 0.2；其他档位保持原来的 WebRTC 处理。资源未安装或本机无法加载时，“最高”仍使用原来的 WebRTC，关闭降噪仍保留原始采集。处理结果保持左声道为所选麦克风原声、右声道为降噪语音，音乐分析继续使用原声。

在鸭子上构建可选资源（需要 gcc、网络；已有输出目录不会被覆盖）：

```sh
sudo python3 build_rnnoise.py
```

构建器固定上游代码提交 `904a876dce1f9ab8860c0a5000ed151f9f6eef58` 和模型 `0b50c45`，校验两份下载的 SHA256，保留上游 BSD 许可、作者和构建记录。也可用 `--source`、`--model` 提供校验一致的离线压缩包。模型在本机以原生 CPU 指令构建，资源目录不可直接复制到不同 CPU。v0.2 的两个 ARM 头文件按上游修复切换到 `common.h` / `RNN_CLEAR`。

默认资源目录为 `/opt/microduck/resources/denoise/rnnoise-0.2`，可用 `ECHO_RNNOISE_LIBRARY` 指定同目录含 `rnnoise-stream` 的其他库。新增的原生适配器每次处理 10 ms 音频，保持双声道长度、输入选择和有界内存，不等待录音结束。仅改变语音处理，不提高麦克风模拟增益。

本机鸭子测试：32 秒录音处理约 19 秒；同一段安静录音经原 WebRTC 高档约 -46 dBFS，RNNoise 完整版约 -88 dBFS。这些数字是该次录音的离线测量，不代表所有环境的降噪效果，也不证明一米口令识别已解决。真人录音和噪声样本仅保存在维护备份目录，不随代码提交。


### 蓝牙通话麦克风输入

中控导航中有独立的“麦克风”页面（`/#/microphone`），不加入主线六步调试。页面提供板载、外接 J2/J9 和蓝牙耳机输入选择，以及专用语音蓝牙搜索、配对、连接、断开和忘记耳机。点击“配对并使用”或“连接并使用”后会切换并保存蓝牙输入。断开保留配对；忘记只移除指定耳机的配对和当前保存的音频配置，不影响手柄。操作当前蓝牙输入前会先停止自测并切回板载。复读自测暂时停用语音识别和动作执行，使用原声从鸭子喇叭回放；停止、离开或隐藏页面后恢复原来的语音设置，浏览器失联时约 30 秒自动恢复。

蓝牙录音组件（BlueALSA 守护进程、`bluealsa-cli` 和 ALSA 蓝牙插件）随软件包一起带：`software/studio/deploy/bluetooth-audio/` 下三个 Debian 13 arm64 包，离线安装，不联网、不调 apt。软件升级后中控自动安装一次（鸭子在走路、软件更新进行中或其他蓝牙操作进行中时等条件满足再装；同一版本真失败最多自动试 3 次），也可以在“麦克风”页点“安装蓝牙录音组件”。已经装好（有带 `hfp-ag` 参数的 `bluealsa` 进程，包括以前手动装的）就什么都不动。安装由 root 小助手的 `voice-components` 动词（`deploy/voice_components.py`）完成：先写 `bluealsa.service` 的覆盖文件 `/etc/systemd/system/bluealsa.service.d/50-microduck-headset.conf`，只启用 HFP Audio Gateway（`bluealsa -S -p hfp-ag`），再装包；这次新装的话停用 `bluealsa-aplay`（把手机音乐放到鸭子喇叭的服务）。不重启 Bluetooth 服务，不动手柄配对。连接成功后固定 root 小助手自动写入 ALSA 采集 PCM `microduck_bt_microphone`（`type plug`，从指定耳机 SCO source 采集）和 `/etc/microduck/bluetooth-microphone.json`，格式为 `{"address":"AA:BB:CC:DD:EE:FF","name":"耳机名称"}`。搜索和新配对前需要停止动作并卸力；已连接的通话麦克风可直接选用。此流程不重启 Bluetooth 服务，不清除手柄或其他设备的配对。

只改变录音输入；播放继续使用原来的鸭子声卡。切换时先取消旧语音和播放，再重开采集。连接检查仅接受配置中指定耳机的 HFP source；断开的耳机不会被误报为已切换成功。保存的蓝牙输入在启动时未就绪，会临时改用板载采集并给出提示（不算错误），保存的蓝牙偏好仍保留；之后每次开启监听（R3、页面开监听、复读自测）先试一次换回耳机，耳机就绪就自动换回并清掉提示。状态里 `microphone_source` 报实际在用的输入，`microphone_fallback` 表示是否处于这种临时板载，`notice` 是给页面显示的提示。在页面上明确选一次输入会结束临时状态，之后以这次选的为准。

蓝牙近嘴通话输入使用独立的最低噪声估计 -46 dBFS（关闭额外降噪时），保留短而轻的口令；模拟声卡的门槛不变，命令置信度、否定句和动作条件不变。FreeBuds 4i 的本次一米录音在此配置下，分开说的“叫一声 / 坐下 / 站起来”两轮共六条均正确识别，单条识别约 0.25–0.35 秒；这次是离线重放验收，未执行坐站动作，不代表长期稳定性已验收。真人录音不进入代码仓库。

蓝牙服务连接与实际采集分别报告：`capture_state` 区分关闭、等待数据、正在采集、恢复中和失败。蓝牙采集使用 40 ms 周期、480 ms 缓冲；意外 EOF 或连续 5 秒没有 PCM 数据时关闭旧进程（「5 秒没数据」只对蓝牙生效，板载和外接麦不会因此被关闭），取消旧口令与回放，最多按 0.5 / 1 / 2 秒间隔重试三次。三次都不行就切到板载麦克风继续监听（混音器、门槛和底噪按板载重来，复读自测不中断），并提示耳机已断开；下次开启监听时如果耳机已连回会自动换回。只有切板载本身失败才停监听并报录音中断，此时自测退出，保留人工重试入口。用户停止、切源和软件更新会取消恢复（更新中只停监听，不切板载、不算失败）；连续收到五秒音频后恢复重试额度。页面不会仅凭蓝牙服务存在就显示“可收音”。录音错误日志只保留末尾 2 KiB。
