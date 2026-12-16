"""Resolve only the physical disk backing /, never a user-provided device name."""
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

from layout import FIRST, SECTOR, check, gpt, parts

CONFIG = Path("/etc/duck-image")
DATA = Path("/var/lib/duck-data")


def identity(compatible, kind, logical, partition, cmdline):
    check(compatible.startswith((b"radxa,zero3", b"radxa,zero-3")) and
          b"rockchip,rk3566" in compatible.split(b"\0"), "Not a ZERO 3")
    check(kind in ("MMC", "SD") and logical == 512, "Expected 512-byte eMMC or SD")
    check(re.fullmatch(r"mmcblk\d+p[23]", partition), "Not booted from a system slot")
    active = "A" if partition.endswith("2") else "B"
    check([s for s in cmdline.split() if s.startswith("duck.slot=")] == ["duck.slot=" + active],
          "Wrong boot slot")
    return active


def system():
    mm = os.stat("/").st_dev
    root = Path(f"/sys/dev/block/{os.major(mm)}:{os.minor(mm)}").resolve(strict=True)
    disk = root.parent
    active = identity(Path("/proc/device-tree/compatible").read_bytes(),
                      (disk / "device/type").read_text().strip(),
                      int((disk / "queue/logical_block_size").read_text()),
                      root.name, Path("/proc/cmdline").read_text())
    sectors = int((disk / "size").read_text())
    media = json.loads((CONFIG / "media.json").read_text())
    check(media["version"] == 1, "Unsupported OTA layout")
    return active, disk, sectors, media


def node(path):
    dev = Path("/dev") / path.name
    number = (path / "dev").read_text().strip()
    check(dev.is_block_device() and os.stat(dev).st_rdev == os.makedev(*map(int, number.split(":"))),
          "Wrong device node")
    return dev, number


def nodes(disk, expected, writable):
    mounts = {line.split()[2] for line in Path("/proc/self/mountinfo").read_text().splitlines()}
    swap = Path("/proc/swaps").read_text()
    paths = {}
    check(len(list(disk.glob(disk.name + "p[0-9]*"))) == len(expected), "Unexpected partition count")
    for i, (name, (start, size)) in enumerate(expected.items(), 1):
        p = disk / (disk.name + "p" + str(i))
        dev, number = node(p)
        check(int((p / "start").read_text()) == start and int((p / "size").read_text()) == size
              and f"PARTNAME=duck-{name}" in (p / "uevent").read_text().splitlines(), "Wrong partition layout")
        if name in writable:
            check(number not in mounts and str(dev) not in swap and not any((p / "holders").iterdir()),
                  "Partition is in use")
        paths[name] = dev
    return paths


def verify_disk(stream, sectors, media):
    stream.seek(0)
    prefix = stream.read(FIRST * SECTOR)
    front, backup = gpt(prefix, sectors, parts(sectors), uuid.UUID(media["id"]))
    check(prefix[:len(front)] == front, "Unexpected primary GPT")
    stream.seek(sectors * SECTOR - len(backup))
    check(stream.read(len(backup)) == backup, "Unexpected secondary GPT")
    check(hashlib.sha256(prefix[64 * SECTOR:]).hexdigest() == media["loader"], "Wrong bootloader")


def devices():
    active, disk, sectors, media = system()
    other = "B" if active == "A" else "A"
    with node(disk)[0].open("rb") as stream:
        verify_disk(stream, sectors, media)
    paths = nodes(disk, parts(sectors), {"boot", other})
    check(DATA.is_mount() and DATA.stat().st_dev == paths["data"].stat().st_rdev, "Wrong DATA mount")
    return active, other, paths
