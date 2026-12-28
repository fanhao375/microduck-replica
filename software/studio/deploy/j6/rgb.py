"""GPIO and software PWM for the Microduck RGB v1 board on HAT D1 J6."""
import colorsys
import contextlib
import ctypes
import glob
import math
import os
from pathlib import Path
import re
import struct
import sys
import time

if __package__:
    from .protocol import check_board
else:
    from protocol import check_board

ORDER = os.environ.get("MICRODUCK_J6_ORDER", "RGB")
BANK = 3
OFFSETS = (20, 11)
SCENES = {
    "aurora": ((0, 255, 155), (0, 186, 255), (119, 20, 255), (21, 255, 213)),
    "sunset": ((255, 76, 37), (255, 182, 54), (255, 49, 117), (100, 24, 167)),
    "tide": ((0, 72, 255), (0, 145, 209)),
    "neon": ((255, 0, 140), (116, 35, 255), (0, 234, 250), (255, 48, 235)),
    "prism": ((255, 0, 0), (255, 104, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 61, 255), (176, 0, 255)),
}


def shift(set_pins, value):
    """Set DATA while CLK is low; the rising edge shifts it into QA."""
    if not 0 <= value <= 7:
        raise ValueError("RGB mask must be 0..7")
    for bit in range(7, -1, -1):
        data_bit = (value >> bit) & 1
        set_pins(data_bit, 0)
        set_pins(data_bit, 1)
        set_pins(data_bit, 0)
    if value & 1:
        set_pins(0, 0)


@contextlib.contextmanager
def session(send):
    """Allow the RC reset to finish. Always try to clear before releasing lines."""
    try:
        time.sleep(.10)
        send(0)
        yield send
    finally:
        send(0)


def board_channels(values):
    """Map logical RGB to the selected J6 board wiring."""
    red, green, blue = values
    if ORDER == "RGB":
        return red, green, blue
    if ORDER != "RBG":
        raise RuntimeError("灯板色序必须是 RBG 或 RGB。")
    return red, blue, green


def phases(values, level):
    """Ordered (output mask, fraction of one period) for leading-edge PWM."""
    if len(values) != 3 or any(not 0 <= value <= 255 for value in values) or not 0 <= level <= 100:
        raise ValueError("RGB 0..255, level 0..100")
    duties = [value * level / 25500 for value in board_channels(values)]
    start, parts = 0., []
    for end in sorted(set(duties + [1.])):
        if end > start:
            mask = sum(1 << index for index,data_bit in enumerate(duties) if data_bit >= end)
            parts.append((mask, end-start))
            start = end
    return parts


def color_at(mode, primary, secondary, phase):
    wave = (1 - math.cos(2 * math.pi * phase)) / 2
    if mode == "rainbow":
        return tuple(round(value * 255) for value in colorsys.hsv_to_rgb(phase, 1, 1))
    if mode in SCENES:
        palette = SCENES[mode]
        position = phase * len(palette)
        index = int(position)
        primary = palette[index % len(palette)]
        secondary = palette[(index + 1) % len(palette)]
        fraction = position - index
        wave = fraction * fraction * (3 - 2 * fraction)
        if mode == "neon":
            wave = wave ** 3
    if mode == "fade" or mode in SCENES:
        return tuple(round(start * (1 - wave) + end * wave) for start, end in zip(primary, secondary))
    if mode == "alternate":
        return tuple(primary if phase < .5 else secondary)
    if mode == "breathe":
        intensity = 0.04 + 0.96 * wave ** 1.5
    elif mode == "double":
        intensity = 1 if phase < 0.14 or 0.32 <= phase < 0.46 else 0
    elif mode == "heartbeat":
        first = math.exp(-((phase - 0.16) / 0.075) ** 2)
        second = math.exp(-((phase - 0.5) / 0.095) ** 2)
        intensity = 0.04 + 0.96 * max(first, 0.6 * second)
    elif mode == "comet":
        intensity = min(phase / .06, 1) * math.exp(-5 * max(phase - .06, 0))
    elif mode == "firefly":
        intensity = 0.02 + 0.98 * wave ** 4
        return (round(210 * intensity), round(255 * intensity), round(26 * intensity))
    elif mode == "candle":
        angle = phase * math.tau
        heat = 0.72 + 0.15 * math.sin(angle) + 0.08 * math.sin(3 * angle) + 0.05 * math.sin(7 * angle)
        return (round(255 * heat), round(117 * heat ** 2), round(21 * heat ** 3))
    else:
        raise ValueError("Unknown light effect")
    return tuple(round(value * intensity) for value in primary)


def load_pwm():
    library = Path(__file__).with_name("j6_pwm.so")
    if sys.platform != "linux" or not library.is_file():
        return None
    function = ctypes.CDLL(str(library)).j6_pwm_step
    function.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_double,
                         ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_uint64))
    function.restype = ctypes.c_int
    return function


PWM = load_pwm()


def waveform(command):
    """Prepare a single repeating cycle before requesting the GPIO lines."""
    mode = command["action"]
    if mode == "test":
        frames = ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255))
    elif mode == "solid":
        frames = (command["rgb"],)
    elif mode == "blink":
        frames = (command["rgb"], (0, 0, 0))
    else:
        # Divisible by 2, 4, 6 and 7 so all alternating and palette stops line up.
        count = 840
        primary = command["rgb"]
        second = command.get("secondary")
        frames = (color_at(mode, primary, second, frame / count) for frame in range(count))
    samples = bytes(value for color in frames for value in board_channels(color))
    return samples, .25 if mode == "test" else command.get("hz", 0)


# Same layout as pwm.c. Keep the register mask, phase and last blended
# intensities across commands, including when waking up from constant light.
PwmState = ctypes.c_uint64 * 15


def drive(fd, program, level, changed, ready, state, level_only=False):
    samples, hz = program
    change = 2 if level_only else 1
    while not changed.is_set():
        result = PWM(fd, samples, len(samples) // 3, hz, level, change, state)
        if result < 0:
            raise OSError(-result, os.strerror(-result))
        change = 0
        ready.set()
        if result == 1:
            # Fully on binary colors need no PWM until the next command.
            changed.wait()
    if state[6]:
        print(f"J6 PWM frames={state[6]} skipped={state[3]} late_edges={state[4]} "
              f"max_delay_us={state[7] // 1000}", flush=True)
        for index in (3, 4, 5, 6, 7):
            state[index] = 0


def play(write, parts, seconds, pwm_hz=120, blink_hz=0,
         clock=time.perf_counter, sleep=time.sleep, effect=None):
    """Run RGB until cancelled when seconds is None. Skip expired intervals instead of replaying a backlog."""
    start = clock()
    stop = math.inf if seconds is None else start + seconds
    last = None
    period = 1. / pwm_hz
    half = .5 / blink_hz if blink_hz else math.inf
    late = 0
    frame = -1
    while True:
        now = clock()
        if now >= stop:
            break
        elapsed = now - start
        count = int(elapsed / period)
        if now >= start + (count + 1) * period:
            count += 1
        if effect is not None and frame != count:
            frame = count
            parts = effect(count * period)
        interval = int(elapsed / half)
        if now >= start + (interval + 1) * half:
            interval += 1
        target = min(stop, start + (interval+1)*half)
        if effect is not None:
            target = min(target, start + (count + 1) * period)
        if interval % 2:
            mask = 0
        elif len(parts) == 1:
            mask = parts[0][0]
        else:
            end = 0.
            for mask, frac in parts:
                end += frac
                boundary = start + (count + end) * period
                if now < boundary:
                    break
            target = min(target, boundary)
        if mask != last:
            write(mask)
            last = mask
        remaining = target - clock()
        if remaining > 0:
            sleep(remaining)
        elif target < stop:
            late += 1
    if late:
        print("Warning: missed %d deadlines. Reduce PWM rate or use stable solid color." % late,
              file=sys.stderr)
    return late


def bank_path(chips, bank):

    labels = {f"gpio{bank}", "fe760000.gpio"}
    matches = [path for path,label,size in chips if label.lower() in labels and size == 32]
    if len(matches) != 1:
        raise RuntimeError("无法确定 GPIO 组 3。")
    return matches[0]


def check_line(flags, owner, pin):
    if flags & 1 or owner:
        raise RuntimeError("J6 引脚已被其他程序占用。")
    if pin and not ("(MUX UNCLAIMED)" in pin and "(GPIO UNCLAIMED)" in pin):
        raise RuntimeError("J6 已复用为其他功能，请先检查接口。")


def read_pinmux(bank, offsets):
    pins = ["",""]
    for filename in glob.glob("/sys/kernel/debug/pinctrl/*/pinmux-pins"):
        try:
            rows = Path(filename).read_text(errors="replace").splitlines()
        except OSError:
            continue
        for index,off in enumerate(offsets):
            for row in rows:
                pattern = rf"^pin\s+{bank * 32 + off}\s+\(gpio{bank}[-_]{off}\):"
                if re.match(pattern, row.strip(), re.I):
                    pins[index] = row.strip()
                    break
    return pins


def ioc(number, size, direction=3):
    return (direction << 30) | (size << 16) | 0xb400 | number


def device_info(fd):
    import fcntl
    buf=bytearray(68)
    fcntl.ioctl(fd, ioc(1,68,2), buf)
    _,label,count=struct.unpack("=32s32sI",buf)
    return label.split(b"\0")[0].decode(errors="replace"),count


def line_info(fd, offset):
    import errno, fcntl
    buf = bytearray(256)
    struct.pack_into("=I",buf,64,offset)
    try:
        fcntl.ioctl(fd,ioc(5,256),buf)
    except OSError as error:
        if error.errno != errno.ENOTTY:
            raise
        buf = bytearray(72)
        struct.pack_into("=I",buf,0,offset)
        fcntl.ioctl(fd,ioc(2,72),buf)
        _,flags,_,owner = struct.unpack("=II32s32s",buf)
        api = 1
    else:
        flags = struct.unpack_from("=Q",buf,72)[0]
        owner,api = buf[32:64],2
    return api,flags,owner.split(b"\0")[0].decode(errors="replace")


def request_gpio(fd, offsets, api):
    import fcntl
    line_fd = struct.Struct("=i")
    if api == 2:
        req = bytearray(592)
        struct.pack_into("=32sQ", req, 256, b"microduck-rgb", 8)
        struct.pack_into("=I", req, 560, 2)
        op = 7
    else:
        req = bytearray(364)
        struct.pack_into("=I64x32sI", req, 256, 2, b"microduck-rgb", 2)
        op = 3
    struct.pack_into("=II", req, 0, *offsets)
    fcntl.ioctl(fd, ioc(op,len(req)), req)
    return line_fd.unpack_from(req, len(req) - line_fd.size)[0]


@contextlib.contextmanager
def gpio_writer(bank, offsets, pins, check):
    import fcntl
    chips = []
    for path in sorted(glob.glob("/dev/gpiochip[0-9]*")):
        with open(path,"rb",buffering=0) as dev:
            label,size = device_info(dev.fileno())
            chips.append((path,label,size))

    path = bank_path(chips, bank)
    with open(path,"rb",buffering=0) as dev:
        fd=dev.fileno()
        for offset, pin in zip(offsets, pins):
            api,flags,owner = line_info(fd,offset)
            check_line(flags,owner,pin)
        if check:
            yield None
            return
        handle=request_gpio(fd,offsets,api)
        try:

            if api == 2:
                cmd=ioc(15,16)
                words=[struct.pack("=QQ",value,3) for value in range(4)]
            else:
                cmd=ioc(9,64)
                words=[struct.pack("=BB62x",value&1,value>>1) for value in range(4)]
            def set_pins(data,clk):
                fcntl.ioctl(handle,cmd,words[data | (clk << 1)])
            def send(value):
                shift(set_pins, value)
            if api == 2:
                send.pwm_fd = handle
            yield send
        finally:
            os.close(handle)


@contextlib.contextmanager
def light(check=False):
    root = Path("/proc/device-tree")
    model = (root / "model").read_text().rstrip("\0")
    check_board(model, (root / "compatible").read_text())
    pins = read_pinmux(BANK, OFFSETS)
    if not all(pins):
        raise RuntimeError("无法核实 J6 引脚复用状态，请检查系统。")
    with gpio_writer(BANK, OFFSETS, pins, check) as writer:
        if check:
            yield None
        else:
            with session(writer) as send:
                yield send
