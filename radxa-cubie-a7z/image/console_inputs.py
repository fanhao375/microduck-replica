"""Apply the A7Z console fixes to staged files, keeping the input overlay intact."""
import hashlib
import subprocess
from pathlib import Path

from prepare_audio import write

BOARD = Path(__file__).resolve().parents[1]
STUDIO = BOARD.parent / 'software/studio'
APP = 'opt/microduck-studio/app/'
ENTRY = 'usr/local/lib/cubie-provision/console_entry.py'
AUTH = APP + 'studio/auth.py'
SCRIPT = APP + 'web/sensors.js'
STYLE = APP + 'web/sensors.css'
INTEGRATION = BOARD / 'studio/console-integration'
WEB = APP + 'web/'
PREVIEW6 = {
    ENTRY: 'e9953ca8530bf4b0a16cccd368ec3462150fa65d49fe377833af9a43938275e5',
    AUTH: '4548d999251fd80349bbb49ca2c01793dc18b3fc0042b9749993e392c16dbde7',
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


def stage(root, source=None):
    source = source or root
    write(root, ENTRY, (BOARD / 'provision/console_entry.py').read_bytes())
    original = (source / AUTH).read_text(encoding='utf-8').encode()
    auth = (STUDIO / 'studio/auth.py').read_text(encoding='utf-8').encode()
    if original != auth and hashlib.sha256(original).hexdigest() != PREVIEW6[AUTH]:
        raise ValueError('review changed Studio host handling before replacing auth.py')
    write(root, AUTH, auth)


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
    if before:
        patch = (INTEGRATION / 'preview6-navigation.patch').read_text(encoding='utf-8')
        subprocess.run(['git', '-c', 'core.autocrlf=false', 'apply', '--no-index', '--whitespace=nowarn',
                        *('--include=' + name for name in before), '-'],
                       input=patch.encode(), cwd=web, check=True)
    for name, expected in PATCHED.items():
        if hashlib.sha256((web / name).read_bytes()).hexdigest() != expected:
            raise ValueError('unexpected navigation patch output: ' + name)


def synced_entries(image, entries, source, work):
    files = {item['path']: item for item in entries}
    root = work / 'console-inputs'
    stage(root, source)
    css = (source / STYLE).read_text(encoding='utf-8')
    layout = (STUDIO / 'web/sensors.css').read_text(encoding='utf-8')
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
