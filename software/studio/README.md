界面语言（默认中文，可选 English / Русский）：[维护说明](docs/i18n.zh.md) · Russian and English UI: [i18n — инструкция и проверка](docs/i18n.md).

# Microduck Studio

**瑞莎 Radxa ZERO 3W · 1104 公版**　[Studio 2027.1.2](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2027.1.2) 已随 [1104 镜像](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) 发布，预装驱动为 control.69。已有卡按[版本和故障情况](../README.md#1104-公版源码)选择更新方法。界面语言在「设置」中切换。

**升级前核对按键。** 在运动模式下，鸭子已卸力、策略停止、服务就绪且没有更新任务时，Studio 会尝试补装深蹲、抖一抖、跳跃和倒立。安装不会播放动作或更改按键，已有的 L3 和十字键左绑定可能生效。跳跃和倒立需要兼容的配套驱动。[了解安装条件、恢复和卸下](studio/bundled-actions/README.md)

**模型更新**　「动作」页会显示实际加载的模型。新卡预装[四个 v12 坐站与轮滑模型](../image/refresh1104/policies-v12/README.md)。已装 2027.1.1 的旧卡也要升级到 2027.1.2。只有使用 control.69 且整组匹配原厂版本的卡才会在普通行走模式、卸力后自动备份并更新模型。[升级条件和恢复步骤](V12_UPDATE.md)。本版仍待实机验收。

装在鸭子上的网页中控。电脑或手机浏览器打开 `http://<鸭子 IP>:8000/` 就能看鸭子现在的状态、一键卸力，也能站立/走路、配对蓝牙手柄（走官方 `robotctl pad pair`）、标定舵机、校准 IMU 方向、把这两样和方向一次写进主程序，按「上手清单」做装机检查。鸭子开热点等配网时，还能用手机选家里的 WiFi、填密码。

## 它做什么、不做什么

- 平时跟鸭子主程序 robotd 说话（`/run/robotd.sock`，接口 v40）；舵机页要直接调舵机，先让 robotd 交出总线，用完再交还。
- 页面上的一切状态都来自 robotd 的回读：比如「已卸力 ✓」要等 busStatus 里扭矩确认关了才显示，不是「按过了」就算。
- 停掉 Studio 不影响鸭子；停掉 robotd **不会**让舵机卸力（舵机保持最后的指令），页面会提示。
- **Studio 退出不卸力**：舵机页的总线会话开着时 Studio 退出（重启、升级），只关串口，保持着的舵机照样保持。
  开总线时在 state 目录写 `servo-session.json`（串口、开始时间、谁开的），点「交还主程序」成功才删；Studio 起来时见到它、
  robotd 又不在，就自动重新接管总线（只读打开，不改扭矩），每一页顶上的提示条照旧；接管不上，提示条写
  「上次退出时可能还有舵机保持着，去舵机页接管后才能卸力」，顶上的卸力按钮带你去舵机页。robotd 在：它起来时已经全部松开，删掉标记。
- 舵机会话期间每 5 秒看一眼 robotd 的 socket：被手动起来了（它会把舵机全部松开、跟 Studio 抢串口）就记错误、Studio 关总线（不写舵机），
  提示条变红。要回主程序，点「交还主程序」，别手动 `systemctl start robotd`。

## 目录

```
run.py              启动入口（python3 -I run.py …）：把 deps/ 放进搜索路径再进 studio
run_tests.py        跑全部测试
studio/
  log.py            日志：分类、分级、毫秒时间、去重、脱敏、按天滚动；命令记「发出 → 回执 · 耗时」
  auth.py           管理员密码（scrypt）、登录会话、失败退避、Host/Origin 校验
  rpc.py            robotd/configd 的 JSON-RPC 连接（一条连接一次一个请求）
  robotd.py         连接：轮询 / 实时状态流 / 命令 / configd 各一条常驻；卸力每次新开一条（robotd 重启后不会撞上死连接）
  estop.py          卸力状态机：ready → pending → confirmed / unavailable；只认「卸力回执之后才发出的」回读
  state.py          把原始数据汇总成推给页面的状态（姿势、电量、舵机、IMU、手柄、待办、配网）
  models.py         模型库、默认恢复、实际切换回读、手柄改键、更多动作的登记与卸下
  model_package.py  模型部署包、动作包解析与 robotd 无硬件预检
  sensors.py        摄像头来源配置与 ToF 按需快照（独立于运动控制）
  net.py            配网：读 netcheck 的 net.json、configd 的 net.status / scan / connect / forget、开关热点
  app.py            网页服务：静态文件、登录、日志、诊断包、WebSocket
web/                页面（Preact + htm，three.js 画 3D 鸭子；全部本地文件，不走 CDN；wifi.js 是连 WiFi 卡片和设置；
                    probe.svg 是连 WiFi 以后找鸭子新地址用的小图）
deps/               钉死版本的 Python 依赖（starlette、uvicorn 等，见 deps/VERSIONS.txt）
dev/
  record_robotd.py  在鸭子上只读录一份 robotd 的真实回包（给假 robotd 和测试用）
  fake_robotd.py    假 robotd + 假 configd：回放录的数据，电脑上不接鸭子也能跑
tests/              单元测试 + 真机录的数据 fixtures/now-20261018.jsonl
```

## 在电脑上跑（不接鸭子）

### TTS 语音回复与试听

「更多 → AI 对话 → 鸭子语音回复」可选择豆包语音合成 2.0 或火山 Agent Plan，保存对应的语音 API Key 和音色。两者均使用火山原生接口，不是 OpenAI 兼容语音接口。豆包语音合成 2.0 使用豆包语音控制台 Key；Agent Plan 使用套餐专属 Key。切换服务不会沿用另一服务的 Key。旧语音配置默认归入 Agent Plan。

开启「自动朗读 AI 回复」后，文字试聊成功的回复会由鸭子扬声器朗读；测试文字模型连接不会触发朗读。语音错误不影响文字回复。「鸭子试听」需要设备上的 `/usr/bin/aplay` 和 `aic3104` 声卡；「停止播放」停止鸭子端语音。

「浏览器试听」生成固定示例文字的 WAV，直接从当前电脑或手机播放，无需设备声卡。若浏览器拦截自动播放，可点音频播放器播放；暂停也使用播放器控件。每次生成会调用所选云服务并可能收费，重复播放已生成音频不再请求云端。

Key 只保存在 state 目录的 `tts-settings.json`（0600），不会回显到浏览器；试听音频仅在内存中生成，不写入文件。接口沿用 `/api/ai` 的登录、来源和 CSRF 校验。默认关闭自动朗读，配置保存不会请求云端。备份 state 目录时请将语音 Key 视作私密凭据。

参考：[豆包语音 HTTP 单向流式接口](https://docs.volcengine.com/docs/doubao-voice/unidirectional-streaming-text-to-speech-http?lang=zh)、[Agent Plan 语音接入](https://docs.volcengine.com/docs/ark/agent-plan-personal-voice-model?lang=zh)。两者使用 `seed-tts-2.0` 资源和 24kHz 单声道 PCM；浏览器试听在服务端封装 WAV。

需要 Python 3.13（跟板子一样；Windows 上是 `py -3.13`）。

```bash
py -3.13 -I dev/fake_robotd.py --fixture tests/fixtures/now-20261018.jsonl \
    --net-mode hotspot --net-state-file ./state-dev/net.json   # 假 robotd + 假热点配网，听 17001/17002
py -3.13 -I run.py --listen 127.0.0.1:18080 --robotd tcp:127.0.0.1:17001 --configd tcp:127.0.0.1:17002 \
    --net-state ./state-dev/net.json --dev-autologin --state-dir ./state-dev --log-dir ./logs-dev
```

浏览器开 `http://127.0.0.1:18080/`。`--dev-autologin` 只认本机请求、只能配 `127.0.0.1`，方便截图测试；鸭子上不要用。
假 robotd 可以用 `--mode commissioning|motion` 选主程序模式（出厂场景是 `--mode commissioning --calib factory`），用 `--posture limp|policy|commissioning|starting` 换姿势；`--net-mode hotspot|wifi|none` 写一份假 net.json。
标定模式照 fork 的真实行为：起来后先回启动报告（`phase=configuring_bus`），第一次读成功才回实时快照；`--commissioning-stuck-status` 模拟旧 fork（启动报告永远不清，Studio 一直看到「启动中」）。
不给 `--net-state` 时读 `/run/microduck/net.json`；文件不在（电脑上、老镜像）就不显示 WiFi。不给 `--duck-label` 时，界面用主机名（鸭子上是 `duck-xxxx`）。

Windows 的 Python 没有 Unix socket，所以地址写成 `tcp:主机:端口`；鸭子上是 `unix:/run/robotd.sock`（默认）。

## J6 灯光与补光（可选）

瑞莎 Radxa ZERO 3W 的 1104 公版从 Studio 2026.12.28 起提供「灯」页面，位于 ToF 下方。支持 16 种灯效、收藏、四色试灯及摄像头和手柄页白光补光。没有灯板可以直接预览。已接 HAT D1 · J6 和 RGB v1 灯板的用户可按[启用、试灯和卸载说明](deploy/j6/README.md)操作。切页后仍保持亮灯，请手动关灯，断电后再插拔。

## 摄像头和 ToF

「摄像头」「ToF」和「灯」可从左侧菜单或窄屏底栏打开。

总览和手柄页的摄像头状态来自本机 mediad 的只读 `hello`。点开摄像头页可确认实际画面。ToF 状态栏显示最近有效距离（毫米）和有效分区数，并分别标记模拟数据、服务已响应但尚无读数、帧内无有效距离。状态栏每 10 秒检查一次，距离帧满 3 秒即过期。ToF 页持续更新距离图。

1104 上，Studio 启动时检查内核绑定的 IMX219。识别到摄像头后会把测试图切到摄像头，重启 mediad 并检查进程是否稳定。启动时未识别到摄像头会使用测试图，再等最多 60 秒检查较晚出现的驱动。安装了 tofd 时，Studio 会按需启用并启动该服务。接线请先关机，再开机检查实际画面和距离。Studio 状态目录里的 `sensors-auto-off` 文件可以关闭自动设置。

总览往下滑到手柄区，左侧 3D 鸭子下面有摄像头预览，右侧保留手柄与遥控。桌面左栏整体吸顶，按可用高度安排姿态和视频，空间不足时随页面滚动；手机上按手柄图、3D、摄像头、遥控的顺序排列。只有预览卡在屏幕内、总览可见，且只读检查报告配置为摄像头、视频服务在线时，才自动接入既有 WebRTC 视频。测试源、未知来源和服务离线显示占位，每10秒重新检查，不自动播放测试图案。切页、滚出卡片或进入后台会取消读取并释放视频连接；独立摄像头页仍可主动播放测试源。该布局复用同一套视频客户端，不启动系统服务，也不等于已实现摄像头硬件热插拔自动配置。

- **摄像头**：接现有 mediad 的局域网 WebRTC 视频（默认信令端口 8443），可以开始、停止和重新连接。页面等实际画面开始更新才显示播放；切走或进入后台会释放连接。只读取视频及画面元数据，不打开电脑/手机摄像头，不发送运动指令。画面按运行端报告的安装角度显示。
- **来源标记**：镜像的 `[media] source="test"` 表示测试图案，能播放也不能代表真实摄像头接好了。配置为 camera 时也只显示「配置：摄像头」，配置文件不能证明当前运行状态；视频服务标为模拟设备时另行注明。当前版本会忽略旧的 `media.camera` 开关，Studio 不据此猜测真实来源。
- **ToF**：通过 `/run/tofd/tof.sock` 的 `tof.stream` 获取 8×8 距离分区，显示有效格数、最近/最远有效毫米值及逐格原始状态。5/9 且距离为正才计入统计；无目标（255）和测量失败分别显示。服务未连接、未接传感器、等待首帧、格式错误和过期数据均有独立说明。fake/sim 数据会标注「模拟数据」。
- 传感器读取独立于 robotd 的运动连接，只在相关页面可见时进行；没有自动避障、导航或后台录像功能，不更改系统服务和配置。

高级安装可通过 `--tof unix:/run/tofd/tof.sock`、`--camera-socket unix:/run/mediad/media.sock` 和 `--camera-signaling-port 8443` 指定本机服务；`--tof none` 或 `--camera-socket none` 明确关闭对应的只读探测。开发测试可将 socket 指向受控的 `tcp:127.0.0.1:端口`。网页不接受任意 socket 或视频服务器地址。摄像头信令使用打开 Studio 的主机名，远程仅转发 8000 端口的 SSH 隧道不会自动转发视频链路。

本地 `tests/test_sensors_e2e.py` 使用明确标记的假 ToF 和浏览器 RTC 测试实现，验证真实网页播放、导航、错误及资源释放；这些软件测试不代替摄像头、编码器和 ToF 硬件验收。

## 官方情绪

「动作」页「我的动作」下面有一段「官方情绪」：难过、委屈、好奇、疑惑、点头、爽快答应、摇头、不服气、生气、调皮、兴奋、不耐烦、大笑，共 13 个（装死不列）。这些是鸭子主程序 robotd（官方 0.23.2 自带）自己做的：点播放走 `robot.do <名字>`，跟踢腿一样要先站好、开始走；在「手柄 → 按键设置」的「情绪」一组里放到键上，存成 `do:<名字>`，网页关着手柄也照样用。做的时候主程序自己管头、身体、嘴和叫声，摇杆暂停；「委屈」会坐下、做完保持坐着。

主程序认哪些情绪看 `robot.subscribe` 回复里的名单（Studio 本来就订阅，不另外问）。情绪文件放在卡上 `/var/lib/robot/emotions/`（每个情绪一份 `.json` 和 `.wav`，来自 Pollen Robotics 的 microduck_emotions，Apache-2.0，同目录有 NOTICE.txt），随配套驱动（control.68 起）一起装、「恢复旧配套驱动」时一起拿走；缺了页面会写明缺哪个。

## 网页动作录制、回放与灵动

遥控区增加「动作录制与回放」。先按原流程站稳并准备好走，关闭实体手柄后，点击「开始录制」，操作网页摇杆、头/身体/嘴部、叫声，或点击“坐下／站起来”（网页十字下也可）。只录“坐下→站起”也能保存成一段；坐站期间等状态提示确认后再操作下一步。可以同时打开「灵动」生成随机的小幅头嘴动作，开始坐站时会先停止灵动。暂停录制不计入等待时间，结束后输入名称保存。

从列表选择一段，播放 1、3 或 5 次；支持暂停、继续、停止、改名、删除，保存内容在刷新或重启后保留。灵动也可单独开启。运动仍由 robotd 执行，网页不会接管舵机总线，也不会因为开启灵动就自动站起或上力。

记录最终获准发送的控制指令与节奏，不保证重复相同空间路线；不录摄像头视频、麦克风音频、上力/卸力、开始走/停止策略或设置修改。坐下和站起作为明确目标步骤保存，回放时读取当前姿态，不盲目重按切换键；等新鲜策略阶段和连续实际/目标关节回读确认后再执行下一步，等待时回放时间轴暂停。含坐站的记录以 v2 保存，旧 v1 记录仍可读；回退到仅支持 v1 的程序会略过 v2，恢复新程序后仍可读取，不应删除原记录。

以坐着结束的记录可播放一次；选择多次循环时，最后需要录回站姿，否则页面会解释原因，不自动补一个站起步骤。普通暂停/停止或离开网页只取消后续步骤、清除连续控制，已经交给主程序的坐站仍会完成；若需立即卸力，使用现有急停。坐站阶段/回读不明确、15 秒等待超时或回执丢失时停止后续步骤并说明原因，不自动重试切换。

踢腿、翻滚、捡取等模型技能仍不录制，普通遥控的技能不受影响。刚做过这些模型技能后，需要手动停止策略、重新开始走并等新鲜回读确认就绪，再启动录制/灵动，不能用猜测的持续时间判断技能完成。

一次只有一个页面会话。按键/摇杆手动接管会先停止自动回放；实体手柄连接、网页离开遥控区、后台、失焦、断线、急停或状态异常都会停止自动输出，重连不续播。暂停清除速度和头/身体/嘴部目标，继续时恢复暂停处的锁存姿态，速度等待后续新鲜动作帧；模型/控制配置变化后不再回放旧片段。每轮结尾回中、退出身体锁存并合嘴，迟到的连续目标会合并，避免补发一串过时动作。

每段最多 60 秒、6,000 个事件、1 MiB；最多 20 段，名称最长 32 字符。版本化 JSON 文件保存在 Studio state 目录的 `motion-recordings/`，原子写入；损坏记录跳过并在页面提示，不影响其他控制或可用记录。卸载/升级时需保留此用户数据目录。

实现拆分为 `studio/motion_store.py`（文件校验/保存）、`studio/motion_studio.py`（会话/时间轴/灵动）、`studio/motion_posture.py`（坐站目标和回读判断）、`web/motion-studio.js`（界面）与 `web/motion-heartbeat.js`（页面存活）。通过既有 `pad.op` 的 `op=motion` 接入，原 `pad.motion` 状态不改名。当前开发与验收记录见 [网页动作实现计划](../../docs/superpowers/plans/2026-10-25-web-motion-studio.md)及[坐站扩展计划](../../docs/superpowers/plans/2026-10-25-web-posture-recording.md)；本地模拟通过和实际鸭子验收分别记录。

2026-10-25：c18783c 已部署到当前鸭子的原控制网址，只重启 Studio；351 项软件检查及静态资源/用户数据/控制服务身份回读通过。该设备有网页登录保护，未为核对快照而绕过登录，实际动作效果仍待用户确认。源码冻结包、备份与回退范围见[部署验收](../../docs/superpowers/verification/2026-10-25-web-motion-studio.md)。镜像和通用在线升级未更新。

同日用户截图确认入口后，发现停止策略的技能恢复屏障错误地等待静态配置开关关闭。db970dd 已按 `bus.policy_enabled` 实时运行状态修正，并提示确认停下后点“开始走”；205 项后端及完整浏览器恢复/录放流程通过，已更新到原鸭子，仅重启 Studio。真实头嘴动作效果仍待用户确认，详见同一验收记录的后续修正。

同日后续 aa825fc 已把坐下/站起加入录制，389 项软件检查及独立审查通过并部署。用户确认“能保存，回放坐站也正常”；真机范围、状态等待和 v2 回退边界见[坐站验收](../../docs/superpowers/verification/2026-10-25-web-posture-recording.md)。

## 新舵机编号：主板当调试板用

舵机页「更多 → 新舵机编号」：「找舵机」扫 0–253，把不在 15 个编号里的标成「还没编号」，选它要装的位置写 ID。
出厂都是 1 号，一次只接一颗新的。200 号留给总线上的 IMU 小板，不改它。接线和步骤见[烧录和第一次使用](../image/烧录和第一次使用.md)。

## 台架模式：主控没烧，用飞特调试板在电脑上调舵机

把飞特调试板（或 USB 转 TTL）插到电脑上，接好舵机和电源，然后：

```bash
py -3.13 -I run.py --bench
```

它不连主程序，自动打开浏览器进「舵机」页；在页头的「串口」下拉里选 COM 口，点「连接」就能调（跟 servo-web 一样）。
没接硬件想先看看：串口选「演示（没接舵机）」，Studio 在软件里假装有 15 颗舵机。

## 装到鸭子上

1. 拷贝：把 `software/studio` 整个目录拷到鸭子的 `/home/radxa/studio-dev`（`scp -r`、U 盘解压包都行）。
2. 自检：在鸭子上运行 `python3 -I run.py --selfcheck`（只读：打印版本，对 robotd / configd / padd 各问一次）。
3. 装 root 小助手：`cd deploy && sudo sh install.sh radxa`。0.8.0 的小助手负责舵机总线交接、手柄配对、热点开关、`sensors-apply`（开机自动切摄像头的视频来源、把 ToF 设成开机启动）、`calib-read` / `calib-commit`（把标定写进主程序、切运动模式）、`ssh-status` / `ssh-password`（「更多」页的 SSH 开关），以及 `imu-recalibrate`（重新校验已保存的 IMU 安装方向）；关热点前会写 `/run/microduck/studio-connecting.json`，让 netcheck 在连接期间别插手。从舵机页交还时，标定模式的实时快照也算主程序起来了（0.5.1 只认运动模式的 `control`，标定模式下每次都等满 30 秒判「起不来」）。步骤、卸载和上机核对见 `deploy/INSTALL.md`。
4. 开机服务：照 `deploy/microduck-studio.service` 文件头的命令装：

   ```bash
   sudo install -m 644 microduck-studio.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now microduck-studio
   ```

   撤：

   ```bash
   sudo systemctl disable --now microduck-studio && sudo rm /etc/systemd/system/microduck-studio.service && sudo systemctl daemon-reload
   ```

5. 打开 `http://<鸭子 IP>:8000/`，按页面上的「上手清单」走。

手柄配对的主路是 root 小助手调官方 `/usr/local/bin/robotctl pad pair --json`：`/var/lib/robot/weird-ble` 板上它会先停 `btd`、给蓝牙适配器断电再开，配完把 `btd` 起回来。没装或旧版小助手时退回 configd → bluetoothctl；这块板这样可能配不上，向导会提示重装小助手，或者在鸭子上运行 `sudo robotctl pad pair`。

配对结果不等于按键已经就绪。helper/configd 返回已绑定后，向导在等待连接和 padd 输入时最多补做两次目标手柄的连接请求，每次最多 5 秒且不超过当前等待窗口；不清除配对、不重启蓝牙。只有同一 MAC 的 padd 输入报告才能确认就绪，其他已连接手柄不算。状态服务更新较慢、或输入刚在超时边界到达时，以实际输入为准；同一手柄稍后恢复也会清掉向导旧的“未连接／读不到按键”提示。用户已取消、padd 未运行或开始走路时，不继续补连。旧版没有输入旁路的降级说明仍明确标注“没法再核对”。

这项补连针对网页配对流程；手柄已经配过、只是休眠时，先短按 Home / Xbox 键唤醒，不必每次忘掉重配。此项修复不提供后台无限重连，也不代表断电后所有型号的回连行为已逐一验收。

出厂镜像让 robotd 跑标定模式：`/etc/systemd/system/robotd.service.d/zzzz-zz-microduck-commissioning.conf` 里 `ExecStart` 带 `--commissioning`。这样 `calibration-status` 和 `busStatus.last_sample` 马上能读，IMU 页粗校、舵机页中位都能做。上手清单第 3 步写成功后，小助手删掉这个文件、`daemon-reload`、重启 robotd，主程序回到运动模式。`systemctl show robotd -p ExecStart` 里有 `--commissioning`、但那个文件不在时，小助手拒绝自动切（`foreign_commissioning`），去日志页导出诊断包。

在 IMU 页点「重新标定方向」前先停止运动策略。1104 原配主程序和 control.69 需要在采集前切到标定模式。双手扶稳，卸力后确认切换，进入后点「站姿使能」并等站稳。支持 `home_mount_v1` 的主程序可直接在运动模式 HOME 站姿下完成全程。详见[原位验证](docs/imu-home-verification.md)。

总线 ID 200 的 IMU 由主程序启动时自动识别，支持 FT6、IMU-to-DXL（Feetech）；SFLP 124/12（Dynamixel 2.0）。标定、运动模式的 IMU 页都显示实际协议和板卡。板卡名称表示识别到的寄存器布局，不证明厂商。需要手动指定时改主程序配置 `bus.imu_protocol = "auto" / "feetech" / "dxl2"`，网页没有运行中切换协议的按钮。I²C 的 BNO085、LSM6DSV16X 流程不变。

Qinmo 的一次性网页选择、受控重连和必须完成的安装方向验证见[使用指南](../../docs/Qinmo-IMU-网页使用.md)。配置类型与实际连接分别显示；Qinmo 明确标为已配置，不能凭 ID200 或布局自动认证厂商。新版 helper 0.7.2 还保留 `imu_bus_profile`（缺省 legacy），同为 Feetech 的类型变化也会使旧方向和待写结果失效。本地软件验证不代表实物验收，未部署或更新已发布镜像。

总线安装方向的 `imu_bus_protocol` 由主程序验证成功后写入；旧标定没有这个字段时只兼容 Feetech。检测到的协议不匹配时，页面提示重新标定，跳过第 2 步也不能把旧方向当成已验证。主程序通过运动模式的失能状态保留重做入口。第 3 步与小助手 0.7.1 保留并读回该字段；重做完成可采用新绑定，取消恢复原文件。协议、板卡布局或原始身份字节改变，会作废当前采集、在途计算和旧的站姿校准结果。DXL2 板卡不提供采样序号、状态位、传感器读数年龄；主程序使用主机接收新鲜度和原始字节冻结检查，页面不填造这些诊断值。

第一次和重新标定都可以保持站姿使能，双手扶稳采静止 3 秒，再托住整个躯干前倾 15–30° 采 3 秒。**点「交给主程序验证」前先回正停稳，按提示再次前倾。验证和写入时不用卸力。** 标定模式下也可以全程卸力托住。起身中、扭矩未知、运动中或卸力待确认时禁止验证。采集不会自动使能舵机。

从运动模式切入标定模式的用户看到「方向已保存」后，扶稳并点「失能（卸力）」。Studio 确认卸力后才重启主程序，切回原模式，无需再摆角度。验证前要取消并恢复原参数，也需要先卸力。

重标定会话保留原始标定和启动配置，刷新网页后可继续。若在等待卸力时重启了 Studio，重标定会话仍在，但需重新采集验证或取消并恢复原参数。验证通过后逐项读回当前芯片和新方向，只恢复原来的运动许可及运行模式，舵机零位（包括非 2048 的零位）、方向、限位、其他 IMU 和未知配置均保留；恢复成功仍保持卸力。失败会保留恢复入口，不会把未读回的方向报成完成。此流程需要同时更新 Studio、root 小助手和 sudoers；不会调用上手清单第 3 步来重写舵机标定。

**标定模式的状态要新版 fork**：fork robotd 一起来先写一份启动报告（`{"mode":"commissioning","phase":"configuring_bus",...}`），`robot.busStatus` 只要它的 phase 还是启动阶段就一直回它；第一次读成功以后才回标定模式的实时快照（phase 是 `ready` / `moving` / `read_error` / `stop_unconfirmed` / `power_pending`，带 `last_sample`）。旧版 fork 的标定模式从来不清启动报告，Studio 会永远看到「启动中」、拿不到 `last_sample`（10-20 真机验收就是这样）；fork 已经改成第一次读成功以后清掉，用 20261020 之后的镜像（或重装那份 robotd）。Studio 这边：实时快照的这几个 phase 都算「主程序起来了」（`read_error` 是起来了、只是读舵机出错，照原样写主程序的原话）；连续报启动阶段超过 30 秒（从这次连上算），总览头图改成「主程序一直报『启动中』」、给「去日志页」，顶栏、待办、上手清单头上也不再说「通常 10 秒」。

电池用台架电源供电时，在「设置 → 电池」里把型号选成「台架电源」：只显示电压，不算电量、也不报电量。
Studio 默认没有密码，同一网络里谁都能打开。在「设置 → 网页登录密码」里可以直接设置；设过以后要先登录才能改，也可以清掉。命令行 `python3 -I run.py set-password` 仍然可用，但要用 radxa 用户运行，别加 `sudo`（root 写的密码文件 Studio 读不了）。

### 让电脑上的 AI 助手通过 SSH 连接

总览仪表带下方、设置页顶部都有「让 AI 连接鸭子（SSH）」入口，点击后到 `#/settings/ssh` 并定位到三步指引。无需连接显示器；电脑需先能访问鸭子的网页／主板地址。

1. **网页登录密码**：用于浏览器控制页面，至少 6 位。已经设过就显示「已设置」，只在需要修改时展开。
2. **SSH 系统登录密码**：用于电脑终端或 AI 编程助手登录主板系统账号（通常为 `radxa`），8–64 位。先设网页登录密码，再按需开启；日常网页控制可以跳过。已经开启或已有公钥时无需重新设密码，公钥登记／删除在可展开的区域中保留。
3. **复制给 AI 的连接说明**：显示主板地址、用户名、标准 SSH 端口 22 和登录命令。仅在读到 SSH 服务正在运行且已有密码／公钥登录方式时显示。复制内容包含连接方式，不包含密码；系统密码在连接的终端提示时由本人输入。浏览器不允许自动复制时，会显示可选择的完整文字供手动复制。

两种密码分别保存、独立修改；「确认密码」是把当前设置的同一个密码再输一次，防止输错，正常登录只输入一次。首次保存网页密码后，前端会刷新当前浏览器会话和 CSRF，再进入 SSH 设置。SSH 状态显示已配置不代表电脑已成功连入，应先只读检查连接。状态未知或服务未运行时，页面提供刷新和原因提示。

这部分是电脑上的 AI 编程助手远程调试入口。开发浏览器测试使用隔离的 SSH helper fixture，不实际修改电脑系统密码、SSH 服务或用户钥匙；不替代真机端到端验收。

## 上手清单：去做、已完成、跳过

每一行任何时候都有三个按钮（用户 10-20：「可能有人之前做过重新走一遍」「允许人家直接跳过」）：

- **去做**：去那一步的页面；测出了问题的行写「重新做」。
- **已完成**：我以前做过（比如二号鸭零位早用 Studio 的舵机页校过），这一行 ✓、写「你标了已完成（时间）」。以前的「已经校过，核对一下」就是它。
- **跳过**：先不做，这一行 ↷。

标过的行给「重新做」和「取消」（跳过的是「取消跳过」）。标记绑这一步的指纹（舵机零位、IMU 方向、标定、手柄……），指纹变了就不算、回到「该做」；标的时候读不到指纹，等读到了再绑上。
以前锁着的情况——主程序说没做完、读不到（?）、测出了问题、测急停、调舵机时——现在都能点，但「已完成」「跳过」要点两次，第二下按钮上写后果（「确定跳过？主程序说标定没做完：跳过了鸭子也站不起来」这种），后端没收到确认也拒。
第 1 步点「已完成」或「跳过」，第 3 步会沿用主程序文件里每颗舵机已保存的中位和方向。鸭子躺着开机也一样。要重新定中位，在舵机页选中对应舵机，摆好姿势后执行「中位校准」。第 3 步的预览可以逐颗核对即将写入的中位。单独导入 IMU 方向时只更新该 IMU 的安装方向。
第 2 步标了已完成或跳过、主程序里正在用的那颗 IMU 方向没确认、IMU 页也没站着校过（没有 `imu-pending.json`）时，第 3 步**按默认装法写这颗 IMU 并标成已确认**（10-21 真机验收：全点跳过以后 fork 要 IMU 方向已确认才肯进运动模式，鸭子一直停在标定模式）：

- 总线小板（`bus`）：文件里现有的 `imu_mount_quat`（出厂就是官方装法 `[0.7071067811865476, 0, 0.7071067811865476, 0]`）；
- BNO085（`bno08x`）：`[0.5, 0.5, 0.5, 0.5]`，fork `duck-control/src/trunk_imu.rs` 的 `BNO08X_DEFAULT_MOUNT`；
- LSM6DSV16X（`lsm6dsv16x`）：`[0.7071067811865476, 0, 0.7071067811865476, 0]`，复刻推荐装法（模块 x 朝下、z 朝前，二号鸭 10-17 实测）。fork 自己给的默认是单位四元数（「小板没有公认的朝上方向」），不用它。

准备情况里写「你标了第 2 步已完成：IMU 按默认装法写（芯片：哪种装法）。装得不一样的，站起来会往一边倒——写完以后在 IMU 页站着校一次，再写一次主程序」；点「写进主程序」的第二下写「确定？IMU 按默认装法写」。IMU 页站着校过（有 `imu-pending.json`）就照旧用它，主程序里方向已确认就照旧用主程序的；IMU 页记下的是另一颗芯片的、或者主程序还没报用的是哪颗，不猜，照旧挡住。小助手 `calib-commit` 照旧只收 `imu: {source, quat}`。这样**跳过第 1、2 步 → 第 3 步写进主程序 → 运动模式**一路能通。

## 打开 Studio 的地址怎么选

开着 Clash 系统代理的 Windows 电脑打不开 `duck-xxxx.local`（走了代理，502）；不带点的 `duck-xxxx` 能开（Windows 用 LLMNR 问到鸭子，代理按 `<local>` 绕过）。所以页面上按设备写：

- Windows 电脑：`http://duck-xxxx:8000/`（开着代理也能打开）；
- 苹果手机、Mac：`http://duck-xxxx.local:8000/`；
- 安卓手机，或者都打不开：去路由器的设备列表找 `duck-xxxx`，用它的 IP；
- 电脑开着 Clash 的 TUN 模式还打不开：在 Clash 里把局域网（192.168.0.0/16）设成直连。

「更多」页有一块「这只鸭子的地址」，列出现在能用的 IP（configd `net.status` 的 `ip4`，热点模式是 10.42.0.1）、`duck-xxxx`、`duck-xxxx.local`，每个能复制；总览顶栏鼠标停在鸭子名字上也看得到 IP。连 WiFi 的列表里滤掉了鸭子自己的热点（按 net.json 的 `hotspot_ssid`；没有就滤「`Microduck-` 开头、已保存」的）。

**连 WiFi 以后自动跳到鸭子的新地址**（10-21 用户：「连 WiFi 弄了三下」）：点了连接，页面记下要找的 `http://duck-xxxx:8000/` 和 `http://duck-xxxx.local:8000/`（主机名来自 net.json，端口跟 `--listen` 一致）。
页面跟鸭子的连接断了（WebSocket 断了，或者 5 秒没收到消息）以后，卡片换成「鸭子正在连『家里 WiFi』……请把这台设备连回『家里 WiFi』（电脑插着网线的不用管），找到鸭子会自动打开」，列出这两个地址（能点）和「找不到时：去路由器设备列表找 duck-xxxx 的 IP」。
每 2 秒用 `new Image()` 加载 `<地址>probe.svg?t=<时间>`（`web/probe.svg`，跟别的静态文件一样不用登录、不缓存；跨域加载图片不要 CORS），哪个先加载成功就跳过去；一次探测最多等 6 秒，没回话之前不重复探同一个地址。
最多找 3 分钟，找不到就换回原来那段按设备打开的说明。页面重新连上原来的地址（热点回来了，说明没连上）时停止探测，照旧显示失败原因。

**没有 WiFi 的时候**（户外、展会）：鸭子自己开热点，手机连 `Microduck-xxxx` 后打开 `https://10.42.0.1:8000/m` 用「手机说话」，板载 Vosk 本地识别；实体手柄走蓝牙直连，跟 WiFi 无关。1104 更新后首次启动 Studio 会在 `/etc/microduck/tls/` 生成本机证书。8000 端口同时接受 HTTP 和 HTTPS。手机装 CA、从热点切回家里 WiFi、排障的完整步骤见 [deploy/OFFLINE.md](deploy/OFFLINE.md)。

## 镜像里 vs 手动装

「连 WiFi」卡片依赖复刻镜像里的几样东西，不是 Studio 自己带的：

- netcheck 写的配网状态 `/run/microduck/net.json`；
- NetworkManager 里的 `Microduck-Hotspot` 热点配置；
- configd 以 `--allow-user btd,radxa` 运行，Studio 才有权限调 `net.scan` / `net.connect` / `net.forget`；
- mDNS 配置，手机才能用 `duck-xxxx.local` 找到鸭子。

按 `deploy/INSTALL.md` 手动装 Studio 和 root 小助手、但没有复刻镜像 overlay 的鸭子，没有这几样，页面就不显示「连 WiFi」卡片；总览、手柄、舵机、IMU、日志这些照常使用。

## 页面和 Studio 之间的约定（WebSocket `/ws`）

握手时检查 Host 和 Origin，不对就拒绝握手（浏览器只看到 1006，日志里写原因）；没登录的先接受再用 4401 关掉，页面看到 4401 就跳登录页。

| 方向 | 消息 | 说明 |
|---|---|---|
| Studio → 页面 | `{"t":"hello","version","duck"}` | 连上先发一次 |
| | `{"t":"state", …}` | 页面可见时 10 Hz；字段见 `studio/state.py` 的 `summarize` |
| | `{"t":"hb"}` | 页面在后台时 1 Hz（这时不订阅 robotd 的实时状态，省 CPU） |
| | `{"t":"log","entry":{…}}` | 新日志 |
| | `{"t":"result","id","ok","reason","data"}` | 命令回执；扫 WiFi 的网络列表等数据放在 `data` |
| | `{"t":"pad", …}` | 手柄快照：手柄那一块在屏幕上时 10 Hz，不在 1 Hz（总览的手柄格要用）；长列表没变时带 `lists_same`、不带列表 |
| 页面 → Studio | `{"t":"hb","seq","visible","route","pad_visible"}` | 每秒一次；进出手柄区那一刻马上再发一次。`pad_visible` = 手柄那一块在屏幕上（#/pad 只是总览上的锚点） |
| | `{"t":"cmd","id","name","args"}` | relax、servo.*、imu.op、calib.op（`preview` / `commit`：上手清单第 3 步）、pad.op、onboard.op（上手清单的 `done` 已完成、`skip` 跳过、`undone` / `unskip` 取消，`{step, confirmed}`：要点两次的第二下才带 `confirmed: true`；老的 `confirm_servo` 还认）、net.op（`scan` / `connect` / `forget`） |

舵机会话在 `state` 里的几个字段（每一页顶上的提示条用）：`servo_session`（开着才有：`holding` 几颗保持着、`unknown` 几颗读不到扭矩、
`restored` 是不是 Studio 重启后接着管的）、`servo_handback_s`（交还以后、主程序连上以前一直有）、`servo_orphan`（上次退出时开着、这次没接管上）、
`servo_conflict_s`（会话期间 robotd 被手动起来了，10 分钟内）。`servo.close {if_idle:true}`（离开舵机页）只在 15 颗扭矩当场读到都是 0、
没有别的页面在舵机页、没在校准 / 运动时才交还；`servo.close {}`（点「交还主程序」）先等在路上的舵机操作做完再卸力交还。

`state.starting_s` / `state.starting_long`：主程序从这次连上起连续报启动阶段多少秒、超没超过 30 秒（总览头图、顶栏、待办改口「一直报启动中」用）。

`state.net` 是配网状态：`known=false` 表示没有 net.json（整块 WiFi 隐藏）；否则有 `mode`（wifi / hotspot / none）、当前 `ssid` / `signal` / `ip4`、`hostname`、
`url_local`（`duck-xxxx.local`，端口跟 `--listen` 一致）、`url_host`（不带点的 `duck-xxxx`）、`ip_now`（现在能用的 IP：热点模式是热点地址）、
`urls`（「这只鸭子的地址」那几行：`{kind: ip / host / local, url, note}`）、鸭子热点 `hotspot {ssid, ip, psk}`、上次结果 `last_try`、`busy`。`net.op scan` 滤掉鸭子自己的热点。`net.op connect` 先回「开始切换」（页面拿 `url_host` / `url_local` 当以后要找的地址），真正关热点、调 configd 在后台做；
结果写到 state 目录的 `net-last-try.json`（不含密码）。家里的 WiFi 密码只从页面传到 configd 一次，不进日志、state 或诊断包。

已保存的加密网络也要每次填密码：官方 configd 遇到加密网络、没给密码就回 `unsupported`。密码错了会先 `net.forget` 掉这次写坏的配置，再马上开回热点；
`timeout`、`other`、Studio 自己等 configd 超时，也会马上开回热点。Studio 等 60 秒没回话单独记「鸭子的配网程序 60 秒没回话」，不跟 configd 的 `timeout` 混在一起。
小助手关热点前写 `/run/microduck/studio-connecting.json`（90 秒内 netcheck 不插手），开热点成功后删掉。

页面判断「连不上」只看收到消息的间隔（1 秒变灰、3 秒报警），不看两边的钟（鸭子的钟可能是 1970 年）。

## 日志

`logs/studio-YYYY-MM-DD.log`，留 14 天、总共不超过 50 MB。一行一件事：

```
2026-10-18T00:41:56.194+09:00 [命令] → 卸力（电脑 127.0.0.1） · 步骤：robot.relax
2026-10-18T00:41:56.197+09:00 [命令] ← 卸力 成功 · 3 ms · 已发出，等回读确认 · 步骤：robot.relax · 原文：{"accepted": true}
```

出错时写明「卡在：哪一步 · 原文：… · 建议：… · 现场：{…}」。密码、令牌自动打码。同一句话 1 分钟内重复只记一次，并注明合并了几次。
页面「日志」页能看最近 500 条，也能导出诊断包（日志 + 当时的状态 + robotd 原始回包 + 版本 + robotd 的系统日志），发群里求助用。

日志里每条命令都记发出和回执、带耗时和现场，代码是我们自己写的。

## 测试

```bash
py -3.13 -I run_tests.py               # 电脑
python3 -I run_tests.py                # 鸭子
```

总线 IMU 集成的定向回归（含无头 Edge 页面；无 Edge / Node >=22 时浏览器项跳过）：

```bash
py -3.13 -I -c "import sys;sys.path[:0]=['deps','.','dev'];import unittest;unittest.main(module=None,argv=['x','tests.test_imu_backend','tests.test_commit','tests.test_helper_calib','tests.test_helper_imu_redo','tests.test_imu_bus_ui','tests.test_imu_wizard_e2e'])"
```

覆盖：
- 登录：会话、密码错 5 次退避、退出要 CSRF；Host 421、Origin 矩阵；没登录的 WebSocket 收到 4401；
- 日志：格式、脱敏、去重、按天清理（钟停在 1970 也能清）；
- JSON-RPC：半行、超长行、乱码和非对象 JSON、超时重连；
- 卸力：不被慢查询挡住、回读确认、hd1910 标志没清不算确认、标定模式、robotd 重启后第一次就成功、确认后别人再上力不会自动补发；
- 轮询：一项出错不挡别的项；只在有人看时订阅，没心跳当没人看；robotd 掉线又回来；
- 姿势判定（用真机录的数据）；通过 WebSocket 发卸力的完整来回；
- 手柄配对：小助手 `pad-pair` / `pad-forget` 的参数校验、robotctl 成功 / 失败 / 超时解析；向导的主路、旧小助手回退、bluetoothctl 代理注册失败重试、padd 30 秒等待、配对后有限补连、实际输入先于状态服务、超时边界和取消、迟到的同一手柄输入恢复状态。
- 配网：小助手热点动词、连接窗口文件；net.json 缺失 / 损坏 / 各模式；扫描缓存；连接顺序、失败原因（bad_key 先 forget 再开热点）、热点恢复、同时只连一个；密码不进日志 / state / last-try / 诊断包。
- 登录密码：网页首次设置、登录后才改、清掉；改密码保留当前浏览器会话；root 运行 `set-password` 被拒；热点模式且没密码时的卡片提示。
- 标定模式的状态：假 robotd 先回启动报告（四个键）、读成功后回 fork 字段的实时快照、`--commissioning-stuck-status` 永远回启动报告；实时快照算主程序起来了（总览、准备情况、小助手交还都是），旧 fork 一直 `configuring_bus` 时交还照旧判没起来、话照实说；连续 30 秒报启动阶段改口「一直报启动中」。
- 上手清单的三个按钮：每种原来锁着的情况都能「已完成」/「跳过」（两步确认、第二下的话对、后端没确认也拒）、「已完成」的记录和作废、指纹读不到先记再绑、第 1 步标了 → 第 3 步舵机零位满足、第 2 步标了但方向没确认 → 按默认装法写 IMU（总线小板 / BNO085 / LSM6DSV16X 各一条：准备情况满足、交给小助手的四元数对、读回过得了运动模式校验）、有 `imu-pending.json` 用它、主程序已确认用主程序的、芯片对不上照旧挡住。
- IMU 页的「站姿使能 / 失能」：标定模式下点了弹确认、发 `imu.op hold`，主程序收到的是 15 个方向 + 3000 ms 的 `hold-home`，站住以后写「标定模式（站着）」，失能走 `relax` 回软着；运动模式下发的命令跟遥控卡「站起来」、顶上「卸力」一模一样（浏览器端到端）。
- 地址：热点 / WiFi 模式的地址列表、扫描结果滤掉鸭子自己的热点、切换提示里三种地址。
- 连 WiFi 以后找鸭子：`probe.svg` 不用登录、两种主机名都给、不缓存；探测逻辑（Node 跑 `web/wifi.js` 的真代码，假时钟）每 2 秒探两个地址、先通的就跳、3 分钟放弃、热点回来就停、挂着不回的不重复探；浏览器端到端看断线后的卡片、热点回来停下、探到了跳过去。
- 写进主程序：小助手 `calib-read` 只读 / 不拿锁、`calib-commit` 先拿锁再查旗、标定模式删 drop-in 后切运动模式、`mode=motion` + `phase=control` + `calibration-status` 逐项读回一致才算成功、`waiting_for_bus` 的标定错误 / 总线错误分开报、读回不一致 / `.saved.toml` 写失败 / 重启失败都回滚（文件和模式分开报，回滚后起不来如实写）、策略在跑拒绝、`ExecStart` 里有 `--commissioning` 但 drop-in 不在拒绝、备份按序号留 10 组；Studio 两种模式的准备情况、`calib-read` 兜底、超时读 `last-result.json`、pending / centered 变化让第 3 步变「该做」、撤销中位校准删记录；两份组 TOML 代码输出一致。

## 现状（第一版）

能用的：
- **总览**：实时状态、3D 鸭子、电池、主板温度、一键卸力（空格也行）。
- **舵机页**：扫描、单颗或全部中位校准（直接写进舵机）、方向、姿势、P/D/限力。
- **IMU 页**：出厂标定模式下粗校（托起摆正 + 往前低头，交给主程序 `verify-imu` 自己验），能站以后站着精校。
  「站着校准」上面有「站姿使能」和「失能（卸力）」（走顶上「卸力」同一条路：`relax`），旁边一行写现在站着 / 软着 / 正在站起来。
  运动模式下「站姿使能」走遥控卡「站起来」同一条路（`pad.op stand`，后端按姿势再判一遍）；
  **标定模式下也能站**（10-21 用户：「咱标定也能站姿不就好了吗？非要切到运动模式」）：发 `imu.op hold` → fork 标定模式的 `hold-home`，
  15 颗从现在的位置一起 3 秒转到 HOME 锁住，IMU 照常读；方向跟第 3 步写进主程序的同一套，零位用主程序文件里的（出厂 2048）。
  标定模式下 Studio 每 0.1 秒读一次 `busStatus`，`last_sample.imu` 当实时读数：「现在」那块的倾角、站着校准都能用，方向没确认过也能站着校（算出整份新方向，第 3 步写进去）。
  站着的时候第 3 步挡住（「先点失能」），因为写进主程序要重启主程序，鸭子会直接塌。软着时开始站着校准，提示先点「站姿使能」。
- **SSH 远程登录**（「更多」页，10-21 用户：「出了问题他们 SSH 自己修，不用重新烧卡」）：镜像出厂只认钥匙、不带任何人的钥匙，也没有能远程登录的默认密码。用户先设网页登录密码（没设时后端拒绝：不然连上热点的人都能打开网页、顺手打开 SSH），再自己定一个 SSH 密码（8–64 位，不能是 microduck 这类大家都猜得到的），`POST /api/ssh {action: on}` → 小助手 `ssh-password`：`chpasswd` 从 stdin 设 radxa 的密码，写 `/etc/ssh/sshd_config.d/05-microduck-ssh-password.conf`（排在镜像的 `10-microduck.conf` 前面），`sshd -t`、`sshd -T` 读回密码登录真开了才 `reload`，哪一步不对就删掉文件退回去。关掉 = 删这个文件再 reload。**密码只走小助手的 stdin，不进命令行、日志、结果文件**（测试逐项核对）。卡片上给出 `ssh radxa@<现在这个地址>` 的登录命令。
  「办法二：登记钥匙」（`studio/sshkeys.py`）：Studio 本来就以 radxa 身份跑，`~/.ssh/authorized_keys` 是它自己的文件，不经过小助手。只收一整行公钥（ed25519 / rsa / ecdsa / sk-*），base64 里的类型要跟开头写的一致，前面不能带 `command=` 这类选项；贴私钥会被认出来拦下。同一把（按 SHA256 指纹，跟 `ssh-keygen -l` 一样）不重复写；删掉按指纹删。目录 700、文件 600，`~/.ssh` 或文件是软链接就拒绝。跟打开密码登录一样，要先设网页登录密码。
- **写进主程序**：上手清单第 3 步把舵机零位、方向、IMU 方向一次写进 robotd 的标定。出厂镜像是标定模式；写成功后小助手删掉 commissioning drop-in、重启主程序切运动模式。成功不只看重启：还要 `mode=motion`、`phase=control`，并且 `calibration-status` 读回逐项一致；不成就把文件和模式换回去。Studio 重启后会读 `last-result.json` 把上次结果放回第 3 步卡片。
- **手柄**：配对（走官方 `robotctl pad pair`）、网页手柄、测急停，以及下面的实体手柄重新映射／校准。
- **遥控**：站起来 / 开始走 / 坐下、技能、动作和组合动作。
- **调手感**：只看。**模型管理**：导入部署包、改名、选择模型、恢复内置、设置动作键和删除导入模型；侧栏的「动作」页把出厂动作、走路和导入的新动作放在一起：点播放让鸭子做、点键帽换手柄键、导入并装上镜像之外的新动作（原来的模型页从动作页最下面进去）。具体格式见 [模型导入说明](MODEL_IMPORT.md)。
- **日志**：日志页和诊断包；手机底栏从「更多」也能进日志、导出诊断包。
- **连 WiFi**：鸭子开热点时用手机选家里的 WiFi、填密码；切过去以后页面自己找鸭子的新地址、找到就跳过去；设置里能看当前网络、换网、忘掉已保存的网络。
- **登录密码**：在「更多 → 登录密码」设置、修改或清掉；热点模式又没密码时，总览的连 WiFi 卡片会提示先设密码。

还不能的（下一版）：
- 在网页上**改**调手感参数（走路幅度、平滑、P/D/限力）。

## 实体手柄重新映射／校准

在「手柄」标题旁点「重新映射／校准」。先停策略并站稳，结束网页遥控、配对、录制／回放、舵机和标定会话；驱动确认暂停后才开始学习。学习和测试期间禁止运动输出，顶上的网页卸力仍可用。

图使用标准位置：A 在下、B 在右、X 在左、Y 在上，和实体按键的印字可不同。点目标键后按一下实体输入；可以按顺序学习，也能随时选择任一项重录。四方向支持按钮或帽轴，LT／RT 支持数字按钮或模拟轴。Select、Start 和四根摇杆轴必需，其余项可以跳过或清除，未设置的键不触发对应动作。

摇杆先向提示的正方向（右／下）推到底，再推另一端，最后回中确认；扳机按到底后完全释放确认。每根轴可分别反向、调死区。图上的实时测试来自 padd 回读的预览值。点「保存」后必须得到驱动保存回读，才算应用成功；所有键释放、摇杆回中稳定后才恢复控制。「取消」保留原配置；「恢复默认」删除当前设备的自定义配置并使用原有默认识别。USB／蓝牙模式分别保存，重连自动加载。

交换两个已经占用的必需输入时，可以先清除这两项草稿，再分别重录。清除不会改动已保存配置；必需项没有补齐时不能保存，取消仍保留原映射。

同一时刻只有发起学习的页面拥有会话，其他标签页只能查看。切换页面、转到后台、关闭页面时取消，断网后驱动的五秒租期也会自动失效；页面不会在重连后自动接着学习。输入中断或手柄更换需要重新开始。丢失开始回执时网页保守暂停，直到新鲜驱动状态确认。

本功能需要配套新版 padd 和 duck-echo，旧 padd 会提示更新，网页不会假保存。padd 提供 `/run/padd/mapping.sock` v1 控制接口，原 `/run/padd/pad.sock` 仍只读；配置原子保存到 `/var/lib/padd/mappings.json`，服务需要 `StateDirectory=padd`。duck-echo 读取无会话 token 的 `/run/padd/mapping-state.json`，按同一原始绑定处理 R3／Select，并遵守暂停状态；独立安装和软件套件 bootstrap 的服务配置需要 `robot` 附加组才能读取 0640 状态文件。具体协议和验收见 [设计](../../docs/superpowers/specs/2026-10-30-pad-remap-design.md) 与 [验证记录](../../docs/superpowers/verification/2026-10-30-pad-remap-studio.md)。本地实现没有部署到实体主板。

软件验证（从 `software/studio` 目录运行）：

```powershell
py -3.13 -X utf8 -I -c "import sys;sys.path[:0]=['deps','.'];import unittest;unittest.main(module=None,argv=['x','tests.test_pad_mapping','tests.test_pad_mapping_integration','tests.test_pad_mapping_e2e'])"
```

浏览器使用真实 Studio／认证／WebSocket 与隔离的原始输入 fixture，截图覆盖 1440、390、320 像素。Linux 下 `tests/pad_mapping_native_contract.py --fixture <Rust测试可执行文件> --dir <新临时目录>` 使用生产 Unix socket handler，验证 Python 学习器与真实 Rust 映射／存储／租期；均不代表不同型号实体手柄已经验收。

## 参考

本项目基于官方开源的 Microduck，开发中参考了社区多个开源项目的思路；代码由我们自己编写，开发中使用了 AI 辅助编程。

## 许可

Apache-2.0（跟仓库一致）。`web/vendor/` 下的 Preact、htm、three.js 都是 MIT，许可证在 `web/vendor/licenses/`；3D 模型的来源见 `web/model/NOTICE.md`；`deps/` 下各包的许可证在各自的 dist-info 里。
