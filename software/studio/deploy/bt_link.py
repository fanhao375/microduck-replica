"""耳机的通话声道（eSCO）什么时候能开：等链路安静下来再开。

为什么不能马上开、也不能失败了再重试（2026-12-02/03 btmon 抓包，新旧固件都一样）：
耳机刚连上的几秒里（刚谈完编码、还在查服务、要 A2DP），建 eSCO 要 1.4–5.3 秒；bluealsa 等 5 秒就放弃，
可芯片随后照样把 eSCO 建好了、没人接管，成了孤儿，之后再建都被拒（0x0f），直到耳机断开整条链路。
所以第一次就要开在「快」的时候——链路上已经安静了 1.7 秒以上的 6 次，建立都只要 4–13 毫秒。

链路忙不忙看内核里的 ACL 收发计数：bluealsa 服务里那个 root 小循环（关 sniff 的那个）每 0.5 秒读一次
`hciconfig hci0`，写进 COUNTERS：「<开机秒数> <RX acl> <TX acl> <计数最后一次变化时的开机秒数>」，谁都能读——
语音服务（duck-echo）的沙箱不让开蓝牙套接字，自己读不了。有了「最后一次变化」，早就安静的链路马上就能开，不用现等。

小助手（deploy/voice_bluetooth.py，按路径加载本文件）和语音服务 duck-echo 用同一套规则。duck-echo 那边是
continuous_audio.py 里的一份精简实现（它的安装 / 更新清单是固定的文件列表，加新文件要动更新流程），
两边的常数由 studio/tests/test_bt_link.py 核对一致。
"""
import time

COUNTERS = '/run/microduck-bt/acl'
QUIET_SECONDS = 2.0      # 计数连续这么久不变，算安静下来
POLL_SECONDS = 0.25
STALE_SECONDS = 3.0      # 文件这么久没更新：写的循环没在跑，当作读不到
FALLBACK_SECONDS = 15.0  # 读不到计数时（小助手）：固定等这么久（以前的做法）
MAX_WAIT = 15.0          # 一直不安静也最多等这么久


def uptime():
    """开机秒数（和循环写的时间同一个钟：/proc/uptime）。"""
    with open('/proc/uptime', 'rb') as stream:
        return float(stream.read(64).split()[0])


def read_state(path=COUNTERS, now=None):
    """链路已经安静了几秒；读不到（文件不在、格式不对、太久没更新）回 None。"""
    try:
        with open(path, 'rb') as stream:
            fields = stream.read(160).split()
        stamp, changed = float(fields[0]), float(fields[3])
        int(fields[1]), int(fields[2])
        now = uptime() if now is None else now
    except (OSError, ValueError, IndexError):
        return None
    if not 0 <= now - stamp <= STALE_SECONDS or changed > stamp:
        return None
    return now - changed


def wait_quiet(max_wait=MAX_WAIT, quiet=QUIET_SECONDS, path=COUNTERS, clock=None, sleep=time.sleep, stop=None,
               fallback=FALLBACK_SECONDS):
    """等到链路已经安静 quiet 秒，或者 max_wait 秒到了。

    返回 (原因, 等了几秒)。原因：
      'quiet'    链路已经安静够久，可以开（早就安静的话马上返回）；
      'busy'     一直在收发，到上限了（照样开，但可能慢）；
      'fallback' 读不到计数，按固定时间 fallback 秒等完了（0 = 不等）；
      'stopped'  stop() 为真，调用方不要了。
    clock：和计数文件同一个钟（默认 /proc/uptime）。"""
    clock = clock or uptime
    start = clock()
    while True:
        now = clock()
        if stop is not None and stop():
            return 'stopped', now - start
        quiet_for = read_state(path, now)
        if quiet_for is None:
            if now - start >= min(max_wait, fallback):
                return 'fallback', now - start
        elif quiet_for >= quiet:
            return 'quiet', now - start
        elif now - start >= max_wait:
            return 'busy', now - start
        sleep(POLL_SECONDS)
