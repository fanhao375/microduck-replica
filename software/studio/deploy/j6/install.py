"""Optional host service for a Studio release that already includes the J6 UI.

Run from a trusted, verified copy of this source directory. Never patch Studio,
its manifest or another J6 installation. Installation does not request output.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

CC = Path("/usr/bin/cc")
HERE = Path(__file__).resolve().parent
CURRENT = Path("/opt/microduck/software/current/studio")
LIB = Path("/usr/local/lib/microduck-j6")
SYSTEM = Path("/etc/systemd/system")
SOCKET = Path("/run/microduck-j6.sock")
SERVICE = "microduck-j6.service"
UNIT = "microduck-j6.socket"
SOURCES = ("rgb.py", "controller.py", "protocol.py", "pwm.c")
RECEIPT = "j6-studio-files.json"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def ctl(*args):
    return subprocess.run(["/usr/bin/systemctl", *args], timeout=25, check=True,
                          text=True, stdout=subprocess.PIPE).stdout.strip()


def status():
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(4)
        client.connect(str(SOCKET))
        client.sendall(b'{"action":"status"}\n')
        with client.makefile("rb") as stream:
            return json.loads(stream.readline(2048))


def check():
    require((CURRENT / "web/light.js").is_file() and (CURRENT / "studio/light.py").is_file()
            and (CURRENT / "deploy/j6/protocol.py").read_bytes() == (HERE / "protocol.py").read_bytes(),
            "请先安装已集成同版 J6 接口的 Studio。")
    for path in (LIB, SOCKET, SYSTEM / SERVICE, SYSTEM / UNIT, SYSTEM / "sockets.target.wants" / UNIT):
        require(not os.path.lexists(path), f"检测到已有灯控文件或服务，保留原状。请先核对 {path}")
    for unit in (UNIT, SERVICE):
        require(ctl("show", "-p", "LoadState", "--value", unit) == "not-found", f"已有 {unit}")
    require(CC.is_file(), "缺少板载编译器，未安装。")
    require(not os.path.lexists(HERE / "j6_pwm.so"), "安装源目录中不应有预编译的灯控库。")
    if __package__:
        from . import rgb
    else:
        sys.path.insert(0, str(HERE))
        import rgb
    with rgb.light(check=True):
        pass


def compile_pwm(target):
    subprocess.run([str(CC), "-std=c11", "-O3", "-Wall", "-Wextra", "-Werror",
                    "-shared", "-fPIC", "-Wl,-z,relro,-z,now", str(HERE / "pwm.c"), "-o", str(target)],
                   check=True, timeout=45)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(order):
    require(order in ("RBG", "RGB"), "不支持该色序。")
    check()
    with tempfile.TemporaryDirectory() as staging:
        library = Path(staging) / "j6_pwm.so"
        compile_pwm(library)
        files = {LIB / name: (HERE / name).read_bytes() for name in SOURCES}
        files[LIB / library.name] = library.read_bytes()
        for unit in (SERVICE, UNIT):
            files[SYSTEM / unit] = (HERE / unit).read_bytes().replace(b"\r\n", b"\n")
        files[SYSTEM / SERVICE] = files[SYSTEM / SERVICE].replace(
            b"[Service]\n", b"[Service]\nEnvironment=MICRODUCK_J6_ORDER=" + order.encode() + b"\n")
    check()
    written = []
    enabled = False
    LIB.mkdir(mode=0o755)
    try:
        hashes = {str(path): hashlib.sha256(data).hexdigest() for path, data in files.items()}
        files[LIB / RECEIPT] = json.dumps(hashes, sort_keys=True).encode()
        for path, data in files.items():
            with path.open("xb") as out:
                written.append(path)
                out.write(data)
            path.chmod(0o644)
        ctl("daemon-reload")
        enabled = True
        ctl("enable", "--now", UNIT)
        require(ctl("is-active", UNIT) == "active" and ctl("is-enabled", UNIT) == "enabled",
                "J6 监听未就绪。")
        require(status() == {"ok": True, "active": False}, "J6 服务只读检查失败。")
    except BaseException:
        if enabled:
            stop()
        for path in reversed(written):
            path.unlink(missing_ok=True)
        LIB.rmdir()
        ctl("daemon-reload")
        raise


def stop():
    ctl("disable", "--now", UNIT)
    ctl("stop", SERVICE)


def remove():
    paths = [LIB / name for name in (*SOURCES, "j6_pwm.so")] + [SYSTEM / UNIT, SYSTEM / SERVICE]
    receipt = LIB / RECEIPT
    require(not LIB.is_symlink() and not receipt.is_symlink() and receipt.is_file(),
            "没有本安装器的记录，保留原状。")
    require({p.name for p in LIB.iterdir()} == {*SOURCES, "j6_pwm.so", RECEIPT}
            and all(not p.is_symlink() and p.is_file() for p in paths)
            and json.loads(receipt.read_bytes()) == {str(p): digest(p) for p in paths},
            "灯控文件已变化，保留原状。")
    if SOCKET.exists():
        require(status() == {"ok": True, "active": False}, "请先确认已关灯。")
    stop()
    for path in paths:
        path.unlink()
    receipt.unlink()
    LIB.rmdir()
    ctl("daemon-reload")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "install", "remove"))
    parser.add_argument("--order", choices=("RGB", "RBG"), default="RGB")
    args = parser.parse_args()
    require(sys.platform == "linux" and os.geteuid() == 0, "请在目标主控使用 sudo 运行。")
    os.umask(0o022)
    if args.action == "check":
        check()
        print("主控和引脚预检通过，不能据此确认已接灯板。")
    elif args.action == "install":
        install(args.order)
        print("J6 服务已安装，未点灯。色序", args.order)
    else:
        remove()
        print("已移除独立 J6 服务，Studio 文件未改变。")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
