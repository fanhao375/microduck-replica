"""Apply reviewed commissioning fixes and refresh the preview6 image inventory."""

import json
import subprocess

from console_inputs import APP, INTEGRATION
from prepare_audio import write

META = "usr/share/cubie-duck/"
FIRSTBOOT = "usr/local/lib/cubie-duck/firstboot.py"
PATCHES = {
    "preview6-power.patch": {
        "studio/battery.py": "d982eb88e670c09cdbac352cd70b39f0beb626e1e51745d45cea2fe2752a6c40",
        "studio/battery_svc.py": "c6742b59f1100fc3ea779be06cdeab43fb490675d6066ef83a59878fa62e42d2",
    },
    "standing-check.patch": {
        "studio/imu.py": "0e1bb2ce025255939a8cb95b406e1c2352c9a672119268b33d9f4e2a858d5aef",
        "studio/onboard.py": "8b4e46ded90994c50878cd9fd5d69da4c217c113727adf45a636dd03f4037974",
        "web/startup-state.js": "a3c994e463bc3ff9c45706f39762d793adb20106f38b1d706b6cb9e32d306be7",
    },
}


def apply_fixes(image, files, root):
    for patch, targets in PATCHES.items():
        changed = []
        for name, expected in targets.items():
            entry = files["/" + APP + name]
            if entry["kind"] != "file":
                raise ValueError("expected regular Studio file: " + name)
            write(root, APP + name, entry["source"].read_bytes(), entry["mode"])
            if entry["sha256"] != expected:
                changed.append(name)
        if changed:
            subprocess.run(
                [
                    "git",
                    "-c",
                    "core.autocrlf=false",
                    "apply",
                    "--no-index",
                    *("--include=" + name for name in changed),
                    "-",
                ],
                input=(INTEGRATION / patch).read_text(encoding="utf-8").encode(),
                cwd=root / APP,
                check=True,
            )
        for name, expected in targets.items():
            if image.digest(root / APP / name) != expected:
                raise ValueError("unexpected commissioning patch output: " + name)


def finalize(image, entries, removals, work, release, profile):
    files = {entry["path"]: entry for entry in entries}
    root = work / "preview6-final"
    apply_fixes(image, files, root)

    def read_json(name):
        return json.loads(files["/" + META + name]["source"].read_bytes())

    def save_json(name, obj):
        write(root, META + name, (json.dumps(obj, indent=2) + "\n").encode())

    info = read_json("image-release.json")
    info["source_release"] = info["release"]
    info["release"] = release
    info["studio_release"] = info["studio_release"].split("+")[0] + "+" + release
    info["audio"]["profile"] = profile
    info["audio"]["pending_validation"] = [
        "fresh-image boot",
        "audible robot.sound",
        "HAT microphone capture",
        "music rhythm on hardware",
    ]
    save_json("image-release.json", info)
    save_json("audio-manifest.json", info["audio"])
    # Keep the snapshot's Python 3.13 ASR check and IMX219 setup.
    boot = files["/" + FIRSTBOOT]["source"].read_text(encoding="utf-8")
    boot = boot.replace(
        "'audio_profile': 'auto-pollen-d1'", "'audio_profile': release['audio']['profile']"
    )
    if "'audio_profile': release['audio']['profile']" not in boot:
        raise ValueError("review preview6 firstboot audio report")
    write(root, FIRSTBOOT, boot.encode(), 0o755)

    def update_files():
        for entry in image.overlay_entries(root):
            if entry["kind"] == "file":
                files[entry["path"]] = entry

    update_files()
    merged = {record["path"]: record for record in read_json("local-studio-merge.json")}
    for path, item in files.items():
        if item["kind"] != "file" or not path.startswith("/" + APP):
            continue
        name = path.removeprefix("/" + APP)
        if name in merged:
            merged[name]["merged_sha256"] = item["sha256"]
        elif item["source"].is_relative_to(work):
            merged[name] = {"path": name, "merged_sha256": item["sha256"]}
    save_json("local-studio-merge.json", list(merged.values()))
    update_files()
    inventories = ("image-files.json", "origin-sync-files.json")
    hashes = {
        path[1:]: item["sha256"]
        for path, item in files.items()
        if item["kind"] == "file" and path[1:] not in {META + name for name in inventories}
    }
    baseline = read_json("image-files.json")
    for path in removals:
        baseline.pop(path.lstrip("/"), None)
    save_json("origin-sync-files.json", hashes)
    save_json("image-files.json", {**baseline, **hashes})
    update_files()
    return sorted(files.values(), key=lambda item: (item["path"].count("/"), item["path"])), info
