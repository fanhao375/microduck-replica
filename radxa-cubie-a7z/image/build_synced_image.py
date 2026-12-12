"""Build and verify a disk image from a pinned, boot-tested raw image and local overlay."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--base-sha256", required=True)
    parser.add_argument("--overlay", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, required=True, help="new .img.xz path; the .img is also retained"
    )
    parser.add_argument(
        "--remove-file", type=Path, required=True, help="JSON array of absolute image paths"
    )
    from media_inputs import HAT_PROFILES

    parser.add_argument(
        "--hat-profile",
        choices=HAT_PROFILES,
        default="kissqy",
        help="audio HAT on the target robot (this custom preview6 uses kissqy)",
    )
    parser.add_argument("--image-tools", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.image_tools))
    import build_camera_update as update
    import build_image as image

    base = args.base.resolve()
    overlay = args.overlay.resolve()
    output = args.output.absolute()
    if not output.name.endswith(".img.xz"):
        raise ValueError("expected .img.xz output")
    rawout = Path(str(output)[:-3])
    manifestout = Path(str(output) + ".manifest.json")
    destinations = [
        output,
        rawout,
        manifestout,
        Path(str(output) + ".sha256"),
        Path(str(rawout) + ".sha256"),
    ]
    if any(p.exists() for p in destinations):
        raise ValueError("output already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="origin-sync-build-", dir=output.parent))
    print("Build work:", work, flush=True)
    raw = work / "disk.img"
    fs = work / "rootfs.ext4"
    layout = image.partitions(base)
    part = image.root_partition(layout, 3)
    size = base.stat().st_size
    start = part["offset"]
    length = part["length"]
    total = hashlib.sha256()
    outside = []
    print("Reading and pinning the boot-tested base", flush=True)
    with base.open("rb") as source, raw.open("wb") as disk, fs.open("wb") as root:
        for offset, count, target in [
            (0, start, disk),
            (start, length, root),
            (start + length, size - start - length, disk),
        ]:
            if target is disk:
                target.seek(offset)
            digest = hashlib.sha256()
            remaining = count
            while remaining:
                block = source.read(min(8 * 1024 * 1024, remaining))
                if not block:
                    raise ValueError("short base read")
                total.update(block)
                digest.update(block)
                target.write(block)
                remaining -= len(block)
            if target is disk:
                outside.append({"offset": offset, "length": count, "sha256": digest.hexdigest()})
        disk.truncate(size)
    if total.hexdigest() != args.base_sha256:
        raise ValueError("base SHA256 mismatch")
    protected = [
        "/boot/extlinux/extlinux.conf",
        "/etc/kernel/cmdline",
        "/etc/robot/robotd.toml",
        "/etc/robot/feetech-ft5/hd1910-calibration.toml",
        "/etc/robot/feetech-ft5/hd1910-calibration.saved.toml",
        "/etc/systemd/system/robotd.service",
        "/etc/systemd/system/robotd.service.d/zzzz-zz-microduck-commissioning.conf",
        "/etc/systemd/system/robotd.service.d/zzzz-studio-bus.conf",
        "/usr/local/lib/cubie-duck/audio_setup.py",
        "/etc/systemd/system/a7z-i2s0-audio.service",
        "/etc/systemd/system/a7z-hat-mic.service",
        "/etc/systemd/system/a7z-audio-session.service",
        "/opt/duck-echo/asr-deps/vosk/libvosk.so",
        "/opt/duck-echo/models/vosk-model-small-cn-0.22/am/final.mdl",
    ]
    before = update.robot_state(fs, work / "protected-before", protected)
    import hd1910_directions

    entries = hd1910_directions.synced_entries(image, overlay, work)
    removals = [image.absolute_path(path) for path in json.loads(args.remove_file.read_text())]
    import media_inputs

    entries = media_inputs.synced_entries(image, entries, work, args.hat_profile)
    import console_inputs

    entries = console_inputs.synced_entries(image, entries, overlay, work)
    import preview6_inputs

    entries, release = preview6_inputs.finalize(
        image, entries, removals, work, output.name.removesuffix(".img.xz"), args.hat_profile
    )
    if any(e["path"] in protected or e["path"].startswith("/boot/") for e in entries):
        raise ValueError("overlay changes protected boot/hardware content")
    if set(removals) & set(protected) or any(p.startswith("/boot/") for p in removals):
        raise ValueError("removes protected path")
    print("Applying and reading back", len(entries), "entries", flush=True)
    entries = image.apply_overlay(fs, entries, removals, work)
    if update.robot_state(fs, work / "protected-after", protected) != before:
        raise ValueError("protected baseline changed")
    absent = [
        "/var/lib/cubie-duck/firstboot.done",
        "/etc/ssh/ssh_host_ed25519_key",
        "/var/lib/microduck-studio/servo-session.json",
        "/var/lib/NetworkManager/secret_key",
        "/var/lib/microduck-studio/onboarding.json",
        "/var/lib/microduck-studio/commit-last.json",
        "/etc/ssh/ssh_host_rsa_key",
        "/etc/ssh/ssh_host_ecdsa_key",
    ]
    if image.image_stats(fs, absent, work):
        raise ValueError("unexpected initialized/private state")
    print("Checking ext4 and reconstructing raw disk", flush=True)
    check = subprocess.run(["e2fsck", "-fn", str(fs)], capture_output=True, text=True)
    (work / "e2fsck.txt").write_text(check.stdout + check.stderr)
    if check.returncode:
        raise ValueError("e2fsck failed: " + (check.stdout + check.stderr)[-3000:])
    rootsha = image.digest(fs)
    with fs.open("rb") as source, raw.open("r+b") as target:
        target.seek(start)
        image.copy_bytes(source, target, length)
    if image.partitions(raw) != layout:
        raise ValueError("GPT changed")
    for part_range in outside:
        if (
            update.range_sha(raw, part_range["offset"], part_range["length"])
            != part_range["sha256"]
        ):
            raise ValueError("non-rootfs bytes changed")
    if update.range_sha(raw, start, length) != rootsha:
        raise ValueError("rootfs changed during assembly")
    rawsha = image.digest(raw)
    packed = work / output.name
    print("Compressing verified raw image", flush=True)
    with packed.open("wb") as target:
        subprocess.run(["xz", "-T4", "-1", "-c", str(raw)], stdout=target, check=True)
    print("Decoding entire compressed stream and comparing SHA256", flush=True)
    with subprocess.Popen(["xz", "-T4", "-dc", str(packed)], stdout=subprocess.PIPE) as proc:
        decoded = hashlib.file_digest(proc.stdout, "sha256").hexdigest()
        if proc.wait() != 0 or decoded != rawsha:
            raise ValueError("decoded image differs from verified raw image")
    sha = image.digest(packed)
    manifest = {
        "format": 1,
        "base": {
            "file": base.name,
            "sha256": args.base_sha256,
            "boot_test": "user confirmed boot on 2026-12-10",
        },
        "output": {
            "file": output.name,
            "sha256": sha,
            "raw_file": rawout.name,
            "raw_sha256": rawsha,
            "raw_bytes": size,
            "compressed_bytes": packed.stat().st_size,
        },
        "release": release,
        "hat_profile": args.hat_profile,
        "partitions": layout,
        "rootfs_sha256": rootsha,
        "unchanged_disk_ranges": outside,
        "protected_unchanged": before,
        "removed_files": removals,
        "overlay": [{k: v for k, v in e.items() if k != "source"} for e in entries],
        "verification": {
            "gpt": "primary and backup valid; unchanged",
            "ext4": "e2fsck -fn exit 0",
            "overlay": "all contents, modes, uid/gid and symlinks read back",
            "compressed_stream": "full decoded SHA256 equals verified raw image",
            "absent_paths": absent,
            "new_card_boot_tested": False,
        },
    }
    manifestout.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    Path(str(output) + ".sha256").write_text(sha + "  " + output.name + "\n")
    Path(str(rawout) + ".sha256").write_text(rawsha + "  " + rawout.name + "\n")
    raw.rename(rawout)
    packed.rename(output)
    print(json.dumps(manifest["output"], indent=2), flush=True)


if __name__ == "__main__":
    main()
