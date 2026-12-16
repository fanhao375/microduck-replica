"""Destructive test on a fresh temporary sparse file only. Run inside a disposable Linux VM."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from unittest.mock import patch

import bundle
import device
import firstboot
import install
import layout
import receiver


@contextmanager
def loop(image, geometry):
    dev = subprocess.check_output(["losetup", "--find", "--show", "--partscan", image],
                                  text=True).strip()
    try:
        disk = (Path("/sys/class/block") / Path(dev).name).resolve(strict=True)
        for _ in range(50):
            if Path(dev + "p" + str(len(geometry))).is_block_device():
                break
            time.sleep(.1)
        yield device.nodes(disk, geometry, set(geometry))
    finally:
        install.run("losetup", "-d", dev)


def verify(seed, package, sectors, folder):
    geometry = layout.parts(sectors)
    image = folder / "test.img"
    config = folder / "config"
    config.mkdir()
    with seed.open("rb") as src, image.open("xb") as out:
        for chunk in layout.unpack(src):
            layout.check(out.tell() + len(chunk) <= sectors * 512, "Installer exceeds medium")
            out.write(chunk)
        size = out.tell()
    # Read the actual root length recorded by bootstrap, independently of media.json.
    with image.open("rb") as src:
        src.seek(1024 + layout.ENTRY.size)
        _, _, start, end, *_ = layout.ENTRY.unpack(src.read(layout.ENTRY.size))
    initial = {"boot": (layout.FIRST, layout.BOOT), "A": (start, end-start+1)}
    with loop(image, initial) as paths, install.mounted(paths["A"]) as root:
        base = root / "etc/duck-image"
        for name in ("media.json", "client.pem"):
            (config / name).write_bytes((base / name).read_bytes())
        media = json.loads((config / "media.json").read_text())
        layout.check((base / "expand-once").read_text() == media["id"] and
                     not (base / "client.key").exists(), "Wrong seed")
        layout.check(size == media["seed_sectors"] * 512 and
                     initial == layout.seed_parts(media["length"]), "Wrong seed geometry")
    with image.open("r+b") as stream:
        stream.truncate(sectors * 512)
        layout.check(firstboot.expand(stream, sectors, media), "Expected initial expansion")
        layout.check(not firstboot.expand(stream, sectors, media), "Repeated expansion")
    with loop(image, geometry) as paths, patch.object(receiver, "devices", return_value=("A", "B", paths)):
        install.run("resize2fs", paths["A"])
        install.run("mkfs.ext4", "-F", "-U", media["data_uuid"], paths["data"])
        with install.mounted(paths["A"]) as root, install.mounted(paths["data"]) as data:
            firstboot.prepare_data(root, data, True)
            marker = data / "var/lib/microduck-studio/.test"
            marker.write_bytes(b"kept")
            with package.open("rb") as src, tempfile.TemporaryFile(dir=folder) as tmp:
                req = bundle.verify(src.read(bundle.HEADER), package.stat().st_size, config / "client.pem")
                receiver.receive(src, req, tmp)
                pending = install.stage(tmp, "B", paths["B"], paths["boot"], config, running=root)
            layout.check(receiver.command({"op": "status"}, None)["default"] == "A", "Early switch")
            with install.mounted(paths["B"]) as new:
                firstboot.prepare_data(new, data, False)
                layout.check(marker.read_bytes() == b"kept" and not (new / "etc/duck-image/expand-once").exists(),
                             "Invalid update state")
            receiver.command(dict(op="activate", digest=pending["digest"]), None)
            with install.mounted(paths["boot"]) as boot:
                text = (boot / "boot/extlinux/extlinux.conf").read_text()
                layout.check(text.startswith("default B\n") and "label A\n" in text and "label B\n" in text,
                             "Invalid boot menu")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("--sectors", type=int, default=61194240)
    args = parser.parse_args()
    layout.check(os.geteuid() == 0 and args.seed.is_file() and args.package.is_file(),
                 "Run as root with two regular files")
    with tempfile.TemporaryDirectory() as tmp:
        verify(args.seed, args.package, args.sectors, Path(tmp).resolve())
    print("Verified installer, expansion, DATA, A -> B and fallback menu")
