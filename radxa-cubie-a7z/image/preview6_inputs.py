"""Stage the pinned preview6 overlay and verify every customized application file."""
import hashlib
import json
import subprocess

from prepare_audio import stage_media, write
from prepare_image import (APP, AUTH, AUTH_BASELINE, BOARD, ENTRY, STUDIO_SOURCE,
                           stage_console, stage_directions)

INTEGRATION = BOARD / 'studio/console-integration'
ECHO_INSTALL = 'opt/duck-echo/install.py'
PREVIEW6_ECHO_SHA = '7ecfcfe16c24c5ce8f48192fa232ca60d307f3715983fb828ddbad44b998aae9'
SCRIPT = APP + 'web/sensors.js'
STYLE = APP + 'web/sensors.css'
WEB = APP + 'web/'
PREVIEW6 = {
    ENTRY: 'e9953ca8530bf4b0a16cccd368ec3462150fa65d49fe377833af9a43938275e5',
    AUTH: AUTH_BASELINE,
    SCRIPT: '82578fba3e415631103d047310efb127cba7e5039a7107a9b07fd2ec490eaf77',
    STYLE: 'a15a342ff322ae2d9c1dc96f7386162530d0e2968c4b784094b2bc046f0124f6',
    WEB + 'app.js': '57c670555927237cd66fb70fe8ffbee61da3e11f679c198fd424ca6200575165',
    WEB + 'audio-interaction.js': '78fc9173db759ac0cbd5bcdcfdedb5ca1ed8f4fe3574c816cf297d67a7f2175e',
    WEB + 'console-devices.css': 'aade5427f0dc5ae8455a9e2c246bf631112408140753259f75c1d888bff6f6d1',
    WEB + 'console-devices.js': '1bd27d67cc42b45335b23970dda5617fa26e98e81b5643761441623d87eb6331',
    WEB + 'console-experience.css': '79b194b70752b8eb35d7cb07c1ec1a172c80e14b49d4174256e07a5b6637a189',
    WEB + 'console-experience.js': '28bcd331e5e8b7b751deb256723e017508de65fb8a839fadaafddecd7b240fd2',
    WEB + 'console-icons.js': 'ad7fa006a123032778c1aca44e90c92f2163cf785acb09858fd21a8da6cb0ec4',
    WEB + 'console-layout.js': '4e79edc89c8001ae27ca328282c181507a50c6e13852ae0a17a1c4bb4eab085d',
    WEB + 'console-overview.js': '7129a04975ce58a3a9bfb6008c5b2db39a1391729ad1d694973bc982a626443e',
    WEB + 'console-routes.js': '68f2d5bb0f07812e2a905aaff9754035ef6e583a8510c7a5f68586ffbfb22453',
    WEB + 'console-startup.js': 'a48ff8c1d517f53010528c572b25882384adf1d117b1f2770c26ead5faab68e7',
    WEB + 'console-system.css': 'eaa8c3ba9ce61701e14e5363a769c8c97a9794080542b1b7784afee45c8c9265',
    WEB + 'console-system.js': '41eac0772f75882243af9f427f179c6ae8e816706301a06ef6fb7cea96803da9',
    WEB + 'console.css': 'c4cbf701d3342141fce2d73c726105633ebac7782ecd9e3b77bd7cfdb77f6e93',
    WEB + 'motion-studio.js': 'b02f6d287c052ac781ffdf27417eeadefa1a700d25bc27c0d6a3a01724b515b6',
    WEB + 'pad.js': 'd2fd026337361ae625949761e3e9f60eeb39889685f85318aac1fa92f350d082',
    WEB + 'tune.js': 'c73d964e7314080b2525ef8f46cd3068e7cfa57ac4c4b53ee89ce780123477c4',
    WEB + 'voice.js': '4917e46e82db929d57b13084f39ccccb10d5aa74ede30a99a84675fa90b4d4d3',
}
SHARED = (
    'console-experience.css',
    'console-icons.js',
    'console-layout.js',
    'console-routes.js',
    'console-startup.js',
    'console-system.css',
    'console-system.js',
    'console.css',
    'tune.js',
    'voice.js',
)
GROUPED_CAMERA = 'f2a1b4f1ef79f6ee39150a1f689c700e8c8cafd5c944eb0695490a7d949782d9'
PATCHED = {
    'sensors.js': '2a413f352b3b99475c292f12e26825f7ade45a8a38934b2d858019f122dff5b5',
    'app.js': '2de51f03c2f6801986d1d4a77c2da07619d0a0d49dfe28a102eacf65ebf2f189',
    'audio-interaction.js': 'd8444cb2c12ee148ebbe58809769c0c617e3d05299cec0501d6a8d4640c51a72',
    'console-devices.css': '7c2f369f70177a30b464d3fb195ba0e529179d3c286d3930e96833e049983b26',
    'console-devices.js': '6ca27a7ad67fa288bc435501645756926239f0be778d44a650f2eb4e9dd73f5c',
    'console-experience.js': '899c3d1c98dfb62c73c0ac931f412fc7d64f7d8526690d778e3b978d7236c670',
    'console-overview.js': '7824242c341b6241e18aba571feac47dbd92aa0e4d3b52108e6d6ab931a881b8',
    'motion-studio.js': '45619b6bdf22d909d4e1fff5ecc9c66b8ab6c273ce539fcb74c541ade8ced8be',
    'pad.js': '464135767eb6616c14c2a5f89516316f43e1adb88da25b12d7b171450416881d',
}


META = "usr/share/cubie-duck/"
FIRSTBOOT = "usr/local/lib/cubie-duck/firstboot.py"
FIXES = {
    "studio/battery.py": "d982eb88e670c09cdbac352cd70b39f0beb626e1e51745d45cea2fe2752a6c40",
    "studio/battery_svc.py": "c6742b59f1100fc3ea779be06cdeab43fb490675d6066ef83a59878fa62e42d2",
    "studio/imu.py": "0e1bb2ce025255939a8cb95b406e1c2352c9a672119268b33d9f4e2a858d5aef",
    "studio/onboard.py": "8b4e46ded90994c50878cd9fd5d69da4c217c113727adf45a636dd03f4037974",
    "web/startup-state.js": "a3c994e463bc3ff9c45706f39762d793adb20106f38b1d706b6cb9e32d306be7",
}


def group_camera(source):
    script = (source / SCRIPT).read_text(encoding='utf-8')
    if 'class="camera-workspace"' not in script:
        lines = script.splitlines(keepends=True)
        index = lines.index('    ${controls || null}\n') - 1
        screen, inspection, controls = lines[index-1:index+2]
        if '<${CameraScreen} ' not in screen or '<${CameraInspection} ' not in inspection:
            raise ValueError('review camera workspace order')
        lines[index-1:index+2] = ['    <div class="camera-workspace">\n', '  ' + screen,
                                 '  ' + controls, '    </div>\n', inspection]
        script = ''.join(lines)
    return script.encode()


def apply_patch(app, names):
    if names:
        subprocess.run(
            ['git', '-c', 'core.autocrlf=false', 'apply', '--no-index', '--whitespace=nowarn',
             *('--include=' + name for name in names), '-'],
            input=(INTEGRATION / 'preview6.patch').read_bytes(), cwd=app, check=True)


def apply_fixes(image, files, root):
    changed = []
    for name, expected in FIXES.items():
        entry = files['/' + APP + name]
        if entry['kind'] != 'file':
            raise ValueError('expected regular Studio file: ' + name)
        write(root, APP + name, entry['source'].read_bytes(), entry['mode'])
        if entry['sha256'] != expected:
            changed.append(name)
    apply_patch(root / APP, changed)
    for name, expected in FIXES.items():
        if image.digest(root / APP / name) != expected:
            raise ValueError('unexpected commissioning patch output: ' + name)


def stage_hardware(image, entries, work, profile):
    root = work / 'hardware'
    stage_directions(root)
    stage_media(root, profile)
    write(root, ECHO_INSTALL, (BOARD.parent / 'software/duck-echo/install.py')
          .read_text(encoding='utf-8').encode())
    files = {item['path']: item for item in entries}
    for item in image.overlay_entries(root):
        path = item['path']
        prev = files.get(path)
        if prev is not None:
            if prev['kind'] == item['kind'] == 'directory':
                continue
            allowed = {item.get('sha256')}
            if path == '/' + ECHO_INSTALL:
                allowed.add(PREVIEW6_ECHO_SHA)
            if prev['kind'] != 'file' or prev.get('sha256') not in allowed:
                raise ValueError('conflicting hardware overlay: ' + path)
        files[path] = item
    # Preserve the published inventory order, including newly staged files.
    return sorted(files.values(), key=lambda item: (item['path'].count('/'), item['path']))


def stage_navigation(root, source):
    """Keep the preview6-only controls and use the shared console shell."""
    web = root / WEB
    for name in SHARED:
        text = (INTEGRATION / 'web' / name).read_text(encoding='utf-8')
        write(root, WEB + name, text.encode())
    # The patched modules contain device-specific versions of the pad,
    # servo feedback and audio features. Never replace them with older ones.
    before = []
    for name, expected in PATCHED.items():
        path = WEB + name
        content = group_camera(source) if path == SCRIPT else (source / path).read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if digest != expected:
            if digest != (GROUPED_CAMERA if path == SCRIPT else PREVIEW6[path]):
                raise ValueError('review changed preview6 module: ' + name)
            before.append(name)
        write(root, path, content)
    apply_patch(root / APP, ['web/' + name for name in before])
    for name, expected in PATCHED.items():
        if hashlib.sha256((web / name).read_bytes()).hexdigest() != expected:
            raise ValueError('unexpected navigation patch output: ' + name)


def stage_application(image, entries, source, work):
    files = {item['path']: item for item in entries}
    root = work / 'console-inputs'
    stage_console(root, source)
    css = (source / STYLE).read_text(encoding='utf-8')
    layout = (STUDIO_SOURCE / 'web/sensors.css').read_text(encoding='utf-8')
    start = '.camera-page { container-type: inline-size; }'
    marker = start if start in css else '.camera-controls { padding: 18px;'
    write(root, STYLE, (css[:css.index(marker)] + layout[layout.index(start):]).encode())
    stage_navigation(root, source)
    for item in image.overlay_entries(root):
        if item['kind'] != 'file':
            continue
        path = item['path']
        original = files[path]
        allowed = {PREVIEW6[path[1:]], item['sha256']}
        if path == '/' + SCRIPT:
            allowed.add(GROUPED_CAMERA)
        if original.get('sha256') not in allowed:
            raise ValueError('review changed preview6 console file: ' + path)
        files[path] = item
    return list(files.values())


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


def prepare(image, overlay, work, removals, release, profile):
    entries = stage_hardware(image, image.overlay_entries(overlay), work, profile)
    entries = stage_application(image, entries, overlay, work)
    return finalize(image, entries, removals, work, release, profile)
