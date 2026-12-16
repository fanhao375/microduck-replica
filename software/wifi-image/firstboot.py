"""Provision only a personalized OTA seed. Normal boots never rewrite GPT or format DATA."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from device import CONFIG, DATA, node, nodes, system, verify_disk
from install import atomic, run
from layout import FIRST, HEADER, SECTOR, check, gpt, parts, seed_parts

# Do not share executables, updater trust stores, /etc as a whole, or SSH keys.
SHARED = ("etc/NetworkManager/system-connections", "var/lib/NetworkManager",
          "var/lib/bluetooth", "var/lib/padd", "var/lib/robot/config",
          "var/lib/microduck-studio", "etc/microduck/tls", "etc/robot/feetech-ft5")


def expand(stream, sectors, media):
    seed = seed_parts(media["length"])
    target = parts(sectors)
    check(seed["A"][1] <= target["A"][1], "Card too small for initial system")
    disk_id = uuid.UUID(media["id"])
    stream.seek(0)
    prefix = stream.read(FIRST * SECTOR)
    initial, old_backup = gpt(prefix, media["seed_sectors"], seed, disk_id)
    front, backup = gpt(prefix, sectors, target, disk_id)
    check(hashlib.sha256(prefix[64 * SECTOR:]).hexdigest() == media["loader"], "Wrong bootloader")
    if prefix[:len(front)] == front:
        verify_disk(stream, sectors, media)
        return False
    check(prefix[:len(initial)] == initial and hashlib.sha256(prefix).hexdigest() == media["seed_hash"],
          "Refusing to expand a modified or foreign partition table")
    stream.seek(media["seed_sectors"] * SECTOR - len(old_backup))
    check(stream.read(len(old_backup)) == old_backup, "Damaged seed GPT")
    # Keep both the bootloader (sector 64 onwards) and root start intact.
    for offset, block in ((sectors * SECTOR - len(backup), backup), (0, front)):
        stream.seek(offset)
        check(stream.write(block) == len(block), "Short GPT write")
        stream.flush()
        os.fsync(stream.fileno())
    verify_disk(stream, sectors, media)
    return True


def provision(disk, sectors, media):
    dev = node(disk)[0]
    with dev.open("r+b", buffering=0) as stream:
        stream.seek(512)
        header = stream.read(512)
        if HEADER.unpack_from(header)[6] == media["seed_sectors"] - 1:
            nodes(disk, seed_parts(media["length"]), {"boot"})
        changed = expand(stream, sectors, media)
    if changed:
        # The running root was mounted with the short seed geometry. Do not
        # resize it or touch the other partitions until the kernel re-reads GPT.
        os.sync()
        run("systemctl", "--no-block", "reboot")
        time.sleep(60)
        raise RuntimeError("Reboot did not start. Restart the board manually.")
    devices = nodes(disk, parts(sectors), {"boot", "B", "data"})
    run("resize2fs", devices["A"])
    data = devices["data"]
    if not (CONFIG / "formatted").exists():
        # This token exists only on the newly flashed seed, never in OTA updates.
        run("mkfs.ext4", "-F", "-L", "duck-data", "-U", media["data_uuid"], data)
        atomic(CONFIG / "formatted", b"1\n")
    return data


def prepare_data(root, data, initialize):
    for rel in SHARED:
        src, dst = root / rel, data / rel
        check(src.resolve() == src and dst.resolve() == dst, "Unexpected data symlink")
        src.mkdir(mode=0o700, parents=True, exist_ok=True)
        if initialize and not dst.exists():
            tmp = dst.with_name(dst.name + ".initial")
            if tmp.exists():
                shutil.rmtree(tmp)
            tmp.parent.mkdir(parents=True, exist_ok=True)
            run("cp", "-a", src, tmp)
            tmp.rename(dst)
        check(dst.is_dir(), "DATA directory missing")


def prepare_profile(root, data, media, first):
    config = root / "etc/duck-image"
    create = config / "new-profile"
    expire = config / "expire-sessions"
    profile = data
    name = media.get("profile")
    if "profile" in media:
        check(not first and isinstance(name, str) and str(uuid.UUID(name)) == name, "Invalid DATA profile")
        profile = data / "profiles" / name
        check(profile.resolve() == profile, "Invalid DATA profile path")
    if create.exists():
        check(profile != data and create.read_text() == name, "Wrong clean install profile")
    prepare_data(root, profile, first or create.exists())
    if expire.exists():
        # Studio must require a fresh login after a slot update, even though
        # the password remains shared. Ordinary reboots keep remembered logins.
        (profile / "var/lib/microduck-studio/sessions.json").unlink(missing_ok=True)
    for marker in (create, expire):
        if marker.exists():
            os.sync()
            marker.unlink()
            os.sync()
    return profile


def main():
    active, disk, sectors, media = system()
    token = CONFIG / "expand-once"
    first = token.exists()
    if first:
        check(active == "A" and token.read_text() == media["id"], "Wrong seed")
        data = provision(disk, sectors, media)
    else:
        with node(disk)[0].open("rb") as stream:
            verify_disk(stream, sectors, media)
        data = nodes(disk, parts(sectors), {"data"})["data"]
    actual = subprocess.check_output(["blkid", "-p", "-s", "UUID", "-o", "value", data], text=True)
    check(actual.strip() == media["data_uuid"], "Wrong DATA filesystem")
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    run("mount", "-t", "ext4", "-o", "nodev,nosuid,noexec", data, DATA)
    DATA.chmod(0o700)
    profile = prepare_profile(Path("/"), DATA, media, first)
    for rel in SHARED:
        run("mount", "--bind", profile / rel, Path("/") / rel)
    if first:
        os.sync()
        token.unlink()
        os.sync()
    atomic(Path("/run/duck-ota-ready"), b"1\n", 0o644)


if __name__ == "__main__":
    main()
