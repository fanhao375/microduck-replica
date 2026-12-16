"""Build a short SD/eMMC installer in an isolated Linux builder. Never write a real device."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
from install import atomic, boot_menu, compatibility, device_uuid, install, mounted, run
from layout import FIRST, MIB, check, gpt, seed_parts, source_layout, sha


def bootstrap(source, expected, output, keys):
    with source.open("rb") as src, output.open("xb") as dst:
        check(sha(src, source.stat().st_size) == expected, "Source digest mismatch")
        src.seek(0)
        prefix = src.read(FIRST*512)
        length, total, _ = source_layout(prefix)
        check(total == source.stat().st_size, "Source size mismatch")
        partitions = seed_parts(length)
        sectors = sum(count for _, count in partitions.values()) + FIRST + 2048
        ident = uuid.uuid4()
        front, backup = gpt(prefix, sectors, partitions, ident)
        prefix = front + prefix[len(front):]
        dst.write(prefix)
        dst.seek(sectors*512-len(backup))
        dst.write(backup)
        dst.flush()
        os.fsync(dst.fileno())
        dev = subprocess.check_output(["losetup", "--find", "--show", "--partscan", output], text=True).strip()
        try:
            bootdev, target = dev + "p1", dev + "p2"
            for _ in range(50):
                if Path(target).is_block_device() and Path(bootdev).is_block_device():
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("Missing loop partitions")
            with open(target, "r+b") as part:
                remaining = length
                while remaining:
                    block = src.read(min(MIB, remaining))
                    check(block, "Truncated source")
                    check(part.write(block) == len(block), "Short copy")
                    remaining -= len(block)
                part.flush()
                os.fsync(part.fileno())
            run("mkfs.ext4", "-F", "-L", "duck-boot", "-O",
                "^64bit,^metadata_csum,^orphan_file,^has_journal", bootdev)
            source_uuid = device_uuid(target)
            fsid = str(uuid.uuid4())
            run("e2fsck", "-fn", target)
            run("e2fsck", "-pf", target)
            run("tune2fs", "-U", fsid, target)
            run("resize2fs", target)
            with mounted(target) as root, mounted(bootdev) as boot, tempfile.TemporaryDirectory() as d:
                config = Path(d)
                # Serialize just the public certificate, even if a PEM contains extra blocks.
                run("openssl", "x509", "-in", keys / "client.pem", "-out", config / "client.pem")
                media = dict(version=1, id=str(ident), data_uuid=str(uuid.uuid4()), length=length,
                             seed_sectors=sectors, seed_hash=hashlib.sha256(prefix).hexdigest(),
                             loader=hashlib.sha256(prefix[64*512:]).hexdigest(), factory=compatibility(root))
                atomic(config / "media.json", json.dumps(media).encode())
                entry = install(root, boot, "A", fsid, source_uuid, config)
                atomic(root / "etc/duck-image/expand-once", str(ident).encode())
                atomic(boot / "boot/extlinux/extlinux.conf", boot_menu("A", entry), 0o644)
            run("e2fsck", "-fn", target)
            run("e2fsck", "-fn", bootdev)
        finally:
            run("losetup", "-d", dev)


if __name__ == "__main__":
    source, expected, dest, keys = sys.argv[1:]
    os.umask(0o077)
    temp = Path(dest + ".partial")
    check(not Path(dest).exists(), "Destination exists")
    bootstrap(Path(source), expected, temp, Path(keys))
    temp.rename(dest)
    print("Verified", dest)
