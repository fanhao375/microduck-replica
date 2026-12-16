"""Only the portal can request signed stages, activation and guarded restart."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import subprocess

from device import CONFIG, devices
from install import atomic, boot_menu, mounted, stage
from layout import MAX_UPLOAD, MIB, check


def receive(stream, request, tmp):
    size = request["size"]
    check(isinstance(size, int) and 0 < size <= MAX_UPLOAD, "Invalid archive size")
    check(shutil.disk_usage(tmp.fileno()).free > size + 512*MIB, "Insufficient staging space")
    h = hashlib.sha256()
    while size:
        chunk = stream.read(min(size, MIB))
        check(chunk, "Upload interrupted")
        size -= len(chunk)
        tmp.write(chunk)
        h.update(chunk)
    check(h.hexdigest() == request["sha256"], "Upload checksum mismatch")
    tmp.seek(0)


def idle():
    # Use Studio's shipped maintenance checks for commissioning, motion and
    # robot.state-only daemons. Never import from the user's working tree.
    try:
        from maintenance import off
        return off() is True
    except (ImportError, OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        return False


def command(req, stream):
    op = req["op"]
    active, slot, paths = devices()
    bootdev = paths["boot"]
    if op in ("stage", "stage-clean"):
        cache = Path("/var/lib/duck-image")
        cache.mkdir(mode=0o700, exist_ok=True)
        with tempfile.TemporaryFile(dir=cache) as tmp:
            receive(stream, req, tmp)
            return stage(tmp, slot, paths[slot], bootdev, clean=op == "stage-clean")
    with mounted(bootdev) as boot:
        config = boot / "boot/extlinux/extlinux.conf"
        default = config.read_text().splitlines()[0].split()[1]
        path = boot / "pending.json"
        pending = json.loads(path.read_text()) if path.exists() else None
        if pending and pending["slot"] == active:
            pending = None
        if op == "status":
            return {"active": active, "default": default, "pending": pending, "clean_install": True}
        check(pending and pending["slot"] == slot
              and req.get("digest") == pending["digest"], "No matching staged update")
        entry = (boot / ("entry-" + slot)).read_text()
        check("root=UUID=" + pending["uuid"] in entry, "Stale boot entry")
        if op == "restart":
            check(default == slot and entry in config.read_text(), "No matching staged update")
            check(idle(), "Not idle")
            subprocess.run(["systemd-run", "--on-active=5", "--unit=duck-ota-reboot", "--quiet",
                            "/usr/bin/systemctl", "reboot"], check=True, timeout=10)
            return {"rebooting": True}
        # The same signed payload can be staged in either mode. A stale
        # browser must not authorize a different mode with the same digest.
        activation = "activate-clean" if pending.get("clean") else "activate"
        check(op == activation and default == active, "No matching staged update")
        previous = (boot / ("entry-" + active)).read_text()
        atomic(config, boot_menu(slot, entry, previous), 0o644)
        return {"active": active, "default": slot, "pending": pending}
