"""Stage the reviewed HD-1910 directions for a fresh A7Z Studio installation."""
import json
from pathlib import Path

STATE_FILE = Path("var/lib/microduck-studio/servo-directions.json")
SOURCE = Path(__file__).resolve().parents[2] / "tools/servo-web/directions.json"


def stage(root):
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    directions = {k: v for k, v in source.items() if k != "_note"}
    ids = {str(base + offset) for base in (10, 20, 30) for offset in range(5)}
    if set(directions) != ids or any(type(v) is not int or v not in (-1, 1) for v in directions.values()):
        raise ValueError("invalid HD-1910 factory directions")
    path = root / STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(directions, indent=1) + "\n")
    path.chmod(0o644)


def synced_entries(image, overlay, work):
    """Add the defaults to older sync overlays without modifying the pinned input."""
    root = work / "studio-defaults"
    stage(root)
    entries = {item["path"]: item for item in image.overlay_entries(overlay)}
    for item in image.overlay_entries(root):
        previous = entries.setdefault(item["path"], item)
        if previous["kind"] != item["kind"] or previous.get("sha256") != item.get("sha256"):
            raise ValueError("conflicting Studio factory overlay entry: " + item["path"])
    return sorted(entries.values(), key=lambda item: (item["path"].count("/"), item["path"]))
