"""Build a local, reproducible offline repair bundle. No network or signing keys."""
import argparse
import hashlib
import io
from pathlib import Path
import zipfile

HERE = Path(__file__).resolve().parent
APP = 'repair-1104-health.pyz'
ZIP = 'Microduck-1104-repair-74.zip'
FIXED = 'c818c91380c81f4a1abb2c8c03c49eb09a561af21b86ffffedf73a97a43d528f'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lf(path):
    return path.read_bytes().replace(b'\r\n', b'\n')


def archive(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    return out.getvalue()


def bundle():
    health = lf(HERE.parent / 'health.py')
    if sha(health) != FIXED:
        raise ValueError('Expected the unmodified public 2026.12.20 health.py')
    program = lf(HERE / 'repair.py')
    app = archive({'__main__.py': program, 'health.py': health})
    checksum = sha(app)
    # The unprivileged user transfers the file. Verify the root-owned copy,
    # then run only that copy with isolated imports. Never pipe code to sudo.
    command = (
        f"sudo /usr/bin/install -m 600 -o root -g root ~/{APP} /root/{APP} && "
        f"echo '{checksum}  /root/{APP}' | sudo /usr/bin/sha256sum -c - && "
        f"sudo /usr/bin/python3 -I -B /root/{APP} ")
    windows = (lf(HERE / 'windows.cmd.in').decode().replace('@SHA@', checksum)
               .replace('@COMMAND@', command).replace('\n', '\r\n').encode())
    readme = (lf(HERE / 'README.md').decode().replace('@SHA@', checksum)
              .replace('@COMMAND@', command).replace('\n', '\r\n').encode('utf-8-sig'))
    files = {APP: app, 'Microduck-1104.cmd': windows, '使用说明.txt': readme,
             'source/software/updater/health.py': health,
             'source/software/updater/tests/test_repair_1104.py': lf(HERE.parent / 'tests/test_repair_1104.py'),
             'source/LICENSE': lf(HERE.parents[2] / 'LICENSE')}
    for name in ['build.py', 'repair.py', 'windows.cmd.in', 'README.md']:
        files['source/software/updater/repair1104/' + name] = lf(HERE / name)
    files['SHA256SUMS.txt'] = ''.join(f'{sha(data)}  {name}\n' for name, data in sorted(files.items())).encode()
    return archive(files)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    dest = parser.parse_args().destination
    data = bundle()
    dest.mkdir(parents=True, exist_ok=True)
    (dest / ZIP).write_bytes(data)
    line = f'{sha(data)}  {ZIP}\n'
    (dest / (ZIP + '.sha256')).write_bytes(line.encode())
    print(line, end='')
