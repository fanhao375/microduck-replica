"""Local, socket-activated J6 controller. The only hardware output is RGB v1."""
import json
import math
from pathlib import Path
import signal
import socket
import sys
import threading
import time
from typing import NamedTuple

if __package__:
    from . import rgb
    from .protocol import validate
else:  # systemd runs this script with Python isolated mode.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import rgb
    from protocol import validate


class Cancelled(Exception):
    pass


class Request(NamedTuple):
    command: dict
    program: tuple | None
    ready: threading.Event


class Output(threading.Thread):
    """One GPIO session per on/off interval. The socket loop submits serially."""

    def __init__(self, command):
        super().__init__()
        self.changed = threading.Event()
        self.error = None
        self.request = None
        self.submit(command)

    def submit(self, command):
        # Prepare samples before interrupting the old wave. Each request gets
        # its own acknowledgement; the previous wave cannot acknowledge it.
        previous = self.request
        if previous and dict(previous.command, level=command["level"]) == command:
            program = previous.program
        else:
            program = rgb.waveform(command) if rgb.PWM is not None else None
        self.request = Request(command, program, threading.Event())
        self.changed.set()

    def wait(self, seconds):
        if self.changed.wait(None if math.isinf(seconds) else seconds):
            raise Cancelled

    def run(self):
        try:
            with rgb.light() as send:
                state = rgb.PwmState()
                previous = None
                while True:
                    self.changed.clear()
                    request = self.request
                    if request is None:
                        break
                    command, program, ready = request
                    if program is not None and hasattr(send, "pwm_fd"):
                        level = command["level"]
                        same = previous and dict(previous, level=level) == command
                        rgb.drive(send.pwm_fd, program, level, self.changed, ready, state,
                                  level_only=bool(same))
                    else:
                        try:
                            self.play(send, command, ready)
                        except Cancelled:
                            pass
                    previous = command
        except Exception as error:
            print(f"J6 output: {error}", file=sys.stderr)
            self.error = str(error) if isinstance(error, RuntimeError) else "J6 输出失败，请检查接口。"
        finally:
            request = self.request
            if request is not None:
                request.ready.set()

    def play(self, send, command, ready):
        """Fallback for older GPIO interfaces without the native PWM worker."""
        level = command["level"]
        mode = command["action"]

        def write(mask):
            if self.changed.is_set():
                raise Cancelled
            send(mask)
            ready.set()

        if mode == "test":
            while True:
                for color in ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)):
                    rgb.play(write, rgb.phases(color, level), 1, sleep=self.wait)
        primary = command["rgb"]
        secondary = command.get("secondary")
        frequency = command.get("hz", 0)

        def frame(elapsed):
            color = rgb.color_at(mode, primary, secondary, (elapsed * frequency) % 1)
            return rgb.phases(color, level)

        rgb.play(write, rgb.phases(primary, level), None, sleep=self.wait,
                 blink_hz=frequency if mode == "blink" else 0,
                 effect=None if mode in ("solid", "blink") else frame)


class Controller:
    def __init__(self):
        self.output = None

    def stop(self):
        if self.output is not None:
            self.output.request = None
            self.output.changed.set()
            self.output.join()
            self.output = None

    def handle(self, command):
        validate(command)
        action = command["action"]
        if action == "off":
            output = self.output
            was_running = output is not None and output.is_alive()
            self.stop()
            if not was_running or output.error:
                # Retry once if the session failed to clear the register.
                with rgb.light():
                    pass
            return {"ok": True, "active": False}

        if self.output is not None and not self.output.is_alive():
            error = self.output.error
            self.stop()
            if error and action == "status":
                raise RuntimeError(error)

        if action == "status":
            if self.output is None:
                with rgb.light(check=True):
                    return {"ok": True, "active": False}
        elif self.output is None or self.output.request.command != command:
            if self.output is None:
                self.output = Output(command)
                self.output.start()
            else:
                self.output.submit(command)
            if not self.output.request.ready.wait(2):
                self.stop()
                raise RuntimeError("J6 启动超时，请重新检查。")
            if self.output.error:
                error = self.output.error
                self.stop()
                raise RuntimeError(error)
            print(f"J6 started {command}", flush=True)
        return {"ok": True, "active": True, **self.output.request.command}


def serve():
    # While the socket thread prepares a new palette, the native loop must
    # reacquire the GIL every six periods. The usual 5 ms slice spans two
    # entire PWM periods. Change only this dedicated service process.
    sys.setswitchinterval(.0005)
    controller = Controller()
    shutdown = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: shutdown.set())
    with socket.socket(fileno=3) as listener:
        listener.settimeout(0.5)
        idle_since = time.monotonic()
        try:
            while not shutdown.is_set():
                try:
                    connection, _ = listener.accept()
                except socket.timeout:
                    if time.monotonic() - idle_since > 30 and not (
                            controller.output and controller.output.is_alive()):
                        return
                    continue
                with connection:
                    connection.settimeout(0.5)
                    try:
                        with connection.makefile("rb") as stream:
                            line = stream.readline(513)
                        if len(line) > 512 or not line.endswith(b"\n"):
                            raise ValueError
                        result = controller.handle(json.loads(line))
                    except (ValueError, RecursionError):
                        result = {"ok": False, "error": "请检查颜色、亮度和频率。"}
                    except (RuntimeError, OSError) as error:
                        print(f"J6: {error}", file=sys.stderr)
                        result = {"ok": False, "error": str(error) if isinstance(error, RuntimeError)
                                  else "无法访问 J6，请检查接口。"}
                    try:
                        connection.sendall(json.dumps(result).encode() + b"\n")
                    except OSError:
                        pass
                idle_since = time.monotonic()
        finally:
            controller.stop()


if __name__ == "__main__":
    serve()
