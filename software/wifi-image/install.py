"""Install a verified Microduck filesystem into the inactive slot."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid

from device import CONFIG
from layout import check, write_root

HERE = Path(__file__).resolve().parent
MODULES = ("receiver.py", "install.py", "layout.py", "device.py", "portal.py", "bundle.py",
           "firstboot.py", "duck-data.service", "duck-image.service")


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, timeout=900)


@contextlib.contextmanager
def mounted(dev):
    with tempfile.TemporaryDirectory() as tmp:
        run("mount", "-t", "ext4", "-o", "nosuid,nodev,noexec", dev, tmp)
        try:
            yield Path(tmp)
        finally:
            run("umount", tmp)


def atomic(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        os.fchmod(f.fileno(), mode)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def boot_menu(name, entry, previous=""):
    return ("default " + name + "\ntimeout 20\nmenu title Microduck ZERO 3W\n\n"
            + entry + "\n" + previous).encode()


def boot_entry(root, boot, slot, fsid, source_uuid):
    text = (root / "boot/extlinux/extlinux.conf").read_text()
    check(text.count("label ") == 1, "Expected one extlinux entry")
    lines = ["label " + slot]
    found = set()
    for line in text.splitlines():
        if not line.startswith("  "):
            continue
        key, *values = line.split()
        check(key in {"linux", "initrd", "fdt", "fdtoverlays", "append"} and key not in found,
              "Unsupported extlinux directive")
        found.add(key)
        if key == "append":
            check(values.count("root=UUID=" + source_uuid) == 1 and
                  sum(s.startswith("root=") for s in values) == 1, "Unexpected kernel root")
            values[values.index("root=UUID=" + source_uuid)] = "root=UUID=" + fsid
            values.append("duck.slot=" + slot)
        else:
            check(values and (key == "fdtoverlays" or len(values) == 1), "Invalid boot files")
            if key == "fdt":
                check(values == ["/boot/dtb/rockchip/rk3566-radxa-zero3.dtb"], "Wrong board")
            for i, path in enumerate(values):
                check(re.fullmatch(r"/boot/[\w./-]+", path) and ".." not in path, "Bad boot path")
                src = (root / path[1:]).resolve()
                check(src.is_relative_to(root / "boot") and src.is_file(), "Missing boot file")
                values[i] = "/boot/" + slot + "/" + path[6:]
                dest = boot / values[i][1:]
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
                with src.open("rb") as a, dest.open("rb") as b:
                    check(hashlib.file_digest(a, "sha256").digest() ==
                          hashlib.file_digest(b, "sha256").digest(), "Boot file mismatch")
        lines.append("  " + key + " " + " ".join(values))
    check(len(found) == 5, "Incomplete extlinux entry")
    return "\n".join(lines) + "\n"


def compatibility(root):
    # Reject incompatible factory settings rather than overlaying a new robot
    # or actuator schema with state from another build.
    h = hashlib.sha256()
    base = root / "etc/robot/feetech-ft5"
    for name in ("robotd.toml", "robotd.saved.toml", "hd1910-calibration.toml", "pad-settings.json"):
        h.update(hashlib.sha256((base / name).read_bytes()).digest())
    h.update(next(line.split(":")[2].encode() for line in
                  (root / "etc/passwd").read_text().splitlines() if line.startswith("radxa:")))
    return h.hexdigest()


def install(root, boot, slot, fsid, source_uuid, config):
    check('BOARD=radxa-zero3\n' in (root / "etc/armbian-release").read_text()
          and (root / "usr/local/sbin/microduck-firstboot").is_file()
          and (root / "usr/bin/python3.13").is_file(), "Expected a Microduck ZERO 3W image")
    check((root / "usr/share/duck-ota/version").read_text().strip() == "1", "Not an OTA payload")
    media = json.loads((config / "media.json").read_text())
    check(media["factory"] == compatibility(root), "Incompatible calibration defaults")
    fstab = root / "etc/fstab"
    text = fstab.read_text()
    check(text.count("UUID=" + source_uuid + " / ext4") == 1, "Unexpected fstab")
    atomic(fstab, text.replace(source_uuid, fsid).encode(), 0o644)
    # The unprivileged Studio process needs to traverse the TLS parent.
    (root / "etc/microduck").mkdir(exist_ok=True)
    (root / "etc/microduck").chmod(0o755)
    unit = root / "etc/systemd/system"
    resize = "armbian-resize-filesystem.service"
    (unit / "basic.target.wants" / resize).unlink(missing_ok=True)
    (unit / resize).unlink(missing_ok=True)
    (unit / resize).symlink_to("/dev/null")
    check(not (root / "etc/duck-image").exists(), "Expected an unpersonalized payload")
    for file in MODULES:
        atomic(root / "usr/local/lib/duck-image" / file, (HERE / file).read_bytes(), 0o644)
    for file in ("client.pem", "media.json"):
        atomic(root / "etc/duck-image" / file, (config / file).read_bytes())
    for name, target in (("duck-data.service", "sysinit"), ("duck-image.service", "multi-user")):
        atomic(unit / name, (HERE / name).read_bytes(), 0o644)
        link = unit / (target + ".target.wants") / name
        link.parent.mkdir(exist_ok=True)
        link.unlink(missing_ok=True)
        link.symlink_to("../" + name)
    for name in ("microduck-firstboot", "microduck-netcheck", "NetworkManager", "bluetooth",
                 "microduck-studio", "padd", "configd", "robotd"):
        atomic(unit / (name + ".service.d/duck-data.conf"),
               b"[Unit]\nRequires=duck-data.service\nAfter=duck-data.service\n", 0o644)
    atomic(unit / "microduck-studio.service.d/duck-state.conf",
           b"[Service]\nStateDirectory=microduck-studio\nStateDirectoryMode=0700\n", 0o644)
    entry = boot_entry(root, boot, slot, fsid, source_uuid)
    atomic(boot / ("entry-" + slot), entry.encode())
    os.sync()
    return entry


def device_uuid(dev):
    text = subprocess.check_output(["blkid", "-p", "-s", "UUID", "-o", "value", dev], text=True)
    return str(uuid.UUID(text.strip()))


def configure_state(root, running, clean, fsid):
    config = root / "etc/duck-image"
    if clean:
        for path in ("var/lib/microduck-studio/password.json", "var/lib/microduck-studio/sessions.json",
                     "var/lib/microduck/firstboot.done"):
            check(not os.path.lexists(root / path), "Expected factory settings")
        profiles = root / "etc/NetworkManager/system-connections"
        check(not profiles.exists() or not any(profiles.iterdir()), "Expected factory Wi-Fi settings")
        # Only the new root selects the fresh DATA directory. The running
        # system and its rollback profile remain untouched during staging.
        media = json.loads((config / "media.json").read_text())
        media["profile"] = fsid
        atomic(config / "media.json", json.dumps(media).encode())
        atomic(config / "new-profile", fsid.encode())
    else:
        # install() already copied media.json, including the active profile.
        # Skip factory detection so it cannot overwrite shared calibration.
        for rel in ("etc/hostname", "etc/hosts", "var/lib/microduck/firstboot.done",
                    "var/lib/microduck/imu-detect.json"):
            src = running / rel
            if src.is_file():
                atomic(root / rel, src.read_bytes(), 0o644)
        atomic(config / "expire-sessions", b"1\n")


def stage(file, slot, target, bootdev, config=CONFIG, running=Path("/"), *, clean=False):
    media = json.loads((config / "media.json").read_text())
    capacity = int(subprocess.check_output(["blockdev", "--getsize64", target]))
    with mounted(bootdev) as boot:
        check((boot / "boot/extlinux/extlinux.conf").read_text().startswith(
            "default " + ("A" if slot == "B" else "B") + "\n"), "Restart before another update")
        (boot / "pending.json").unlink(missing_ok=True)
        (boot / ("entry-" + slot)).unlink(missing_ok=True)
        # Do not let a previous fallback point to a partition being overwritten.
        current = "B" if slot == "A" else "A"
        atomic(boot / "boot/extlinux/extlinux.conf",
               boot_menu(current, (boot / ("entry-" + current)).read_text()), 0o644)
    fd = os.open(target, os.O_RDWR | os.O_EXCL)
    with os.fdopen(fd, "r+b") as output:
        root_hash = write_root(file, output, media["loader"], capacity)
    source_uuid = device_uuid(target)
    fsid = str(uuid.uuid4())
    run("e2fsck", "-fn", target)
    run("e2fsck", "-pf", target)
    run("tune2fs", "-U", fsid, target)
    run("resize2fs", target)
    run("e2fsck", "-fn", target)
    with mounted(target) as root, mounted(bootdev) as boot:
        install(root, boot, slot, fsid, source_uuid, config)
        configure_state(root, running, clean, fsid)
    run("e2fsck", "-fn", target)
    pending = {"slot": slot, "digest": root_hash, "uuid": fsid, "clean": clean}
    with mounted(bootdev) as boot:
        atomic(boot / "pending.json", json.dumps(pending).encode())
    return pending
