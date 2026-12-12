"""Explicit, hash-pinned device snapshots; never impersonate upstream releases."""
import hashlib
import json
import posixpath
from pathlib import Path, PurePosixPath
import tarfile

import prepare_runtime as runtime


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked_path(name):
    path = PurePosixPath(name)
    if (not name or path.is_absolute() or '..' in path.parts or '\\' in name
            or ':' in name or path.as_posix() != name):
        raise ValueError('unsafe resource path: ' + name)
    return path


def check_hash(path, expected):
    if not expected or len(expected) != 64 or digest(path) != expected:
        raise ValueError('input SHA256 mismatch: ' + str(path))


def verify_snapshot(archive, expected):
    check_hash(archive, expected)
    with tarfile.open(archive) as source:
        members = source.getmembers()
        names = [m.name for m in members]
        if len(names) != len(set(names)) or len(names) > 20000:
            raise ValueError('duplicate or excessive snapshot entries')
        manifest = json.load(source.extractfile('snapshot-manifest.json'))
        records = manifest['files']
        if len({r['path'] for r in records}) != len(records):
            raise ValueError('duplicate manifest entries')
        if set(names) != {r['path'] for r in records} | {'snapshot-manifest.json'}:
            raise ValueError('snapshot inventory mismatch')
        links = {r['path'] for r in records if 'link' in r}
        total = 0
        for entry in records:
            name = entry['path']
            path = checked_path(name)
            if path.parts[0] not in ('runtime', 'studio') or len(path.parts) < 2:
                raise ValueError('invalid snapshot root')
            if any(p.as_posix() in links for p in path.parents):
                raise ValueError('snapshot symlink ancestor')
            member = source.getmember(name)
            if 'link' in entry:
                target = entry['link']
                resolved = posixpath.normpath(posixpath.join(str(path.parent), target))
                if (not member.issym() or member.linkname != target or target.startswith('/')
                        or not resolved.startswith(path.parts[0] + '/')):
                    raise ValueError('invalid snapshot symlink')
            else:
                total += member.size
                if total > 1024**3 or not member.isfile() or member.size != entry['size']:
                    raise ValueError('invalid snapshot size/type')
                if hashlib.file_digest(source.extractfile(member), 'sha256').hexdigest() != entry['sha256']:
                    raise ValueError('snapshot content mismatch: ' + name)
    return manifest


def verify_voice(directory, expected):
    directory = Path(directory)
    check_hash(directory / 'resources-manifest.json', expected)
    manifest = json.loads((directory / 'resources-manifest.json').read_text())
    if manifest['target'] != 'linux-aarch64-cp313':
        raise ValueError('wrong voice target')
    listed = {r['path'] for r in manifest['files']}
    if len(listed) != len(manifest['files']):
        raise ValueError('duplicate voice paths')
    found = set()
    for path in directory.rglob('*'):
        if path.is_symlink():
            raise ValueError('voice symlink forbidden')
        if path.is_file():
            found.add(path.relative_to(directory).as_posix())
    if found != listed | {'resources-manifest.json'}:
        raise ValueError('voice inventory mismatch')
    for entry in manifest['files']:
        relative = checked_path(entry['path'])
        if relative.parts[0] not in ('models', 'asr-deps'):
            raise ValueError('invalid voice root')
        path = directory / relative
        if path.stat().st_size != entry['size']:
            raise ValueError('voice size mismatch')
        check_hash(path, entry['sha256'])
        if path.suffix == '.so':
            runtime.require_aarch64(path)
    for path in ('asr-deps/vosk/__init__.py', 'asr-deps/vosk/libvosk.so',
                 'models/vosk-model-small-cn-0.22/am/final.mdl'):
        if path not in listed:
            raise ValueError('voice asset missing: ' + path)
    return manifest


def stage(args, root, servo_port):
    snapshot = verify_snapshot(args.device_snapshot, args.snapshot_sha256)
    voice = verify_voice(args.voice_resources, args.voice_manifest_sha256)
    roots = {'runtime': root / runtime.RUNTIME, 'studio': root / 'opt/microduck-studio'}
    with tarfile.open(args.device_snapshot) as source:
        for entry in snapshot['files']:
            relative = PurePosixPath(entry['path'])
            target = roots[relative.parts[0]].joinpath(*relative.parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            member = source.getmember(entry['path'])
            if member.issym():
                target.symlink_to(member.linkname)
            else:
                target.write_bytes(source.extractfile(member).read())
                target.chmod(0o755 if member.mode & 0o111 else 0o644)
    for name in ('robotd', 'robotctl', 'padd', 'sounds'):
        runtime.require_aarch64(root / runtime.RUNTIME / name)
    check_hash(root / runtime.RUNTIME / 'robotd', runtime.ROBOTD_SHA256)
    runtime.configure_new_unit(root, servo_port)
    uart = runtime.HERE.parent / 'control/cubie-servo-uart.py'
    build = json.loads((runtime.HERE.parent / 'control/runtime-build.json').read_text())
    check_hash(uart, build['sha256']['cubie-servo-uart.py'])
    runtime.write(root, 'usr/local/sbin/cubie-servo-uart.py', uart.read_text(), 0o755)
    for entry in voice['files']:
        target = root / 'opt/duck-echo' / entry['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((args.voice_resources / entry['path']).read_bytes())
        target.chmod(0o644)
    provenance = {'schema': 'cubie-device-snapshot/v1',
                  'snapshot_sha256': args.snapshot_sha256,
                  'voice_manifest_sha256': args.voice_manifest_sha256,
                  'studio_source': 'captured-deployed-application',
                  'boot_mode': 'commissioning', 'autostart_motion': False,
                  'servo_port': servo_port, 'physical_validation': 'pending'}
    for name, content in [('runtime-manifest.json', provenance),
                          ('device-snapshot-manifest.json', snapshot),
                          ('voice-resources-manifest.json', voice)]:
        runtime.write(root, 'usr/share/cubie-duck/' + name, json.dumps(content, indent=2) + '\n')
    return provenance


def finalize(root):
    """Keep cp313 speech wheels paired with the captured cp313 interpreter."""
    python = '/opt/microduck-studio/python/bin/python3.13'
    firstboot = root / 'usr/local/lib/cubie-duck/firstboot.py'
    source = firstboot.read_text()
    old = "run('/usr/bin/python3', '-c', \"import sys; sys.path.insert(0, '/opt/duck-echo/asr-deps'); from vosk import Model\")"
    if source.count(old) != 1:
        raise ValueError('unrecognized firstboot voice import')
    source = source.replace(old, old.replace('/usr/bin/python3', python))
    compile(source, str(firstboot), 'exec')
    firstboot.write_text(source)
    service = root / 'etc/systemd/system/duck-echo.service'
    source = service.read_text()
    old = 'ExecStart=/usr/bin/python3 /opt/duck-echo/duck_echo.py'
    if source.count(old) != 1:
        raise ValueError('unrecognized voice service interpreter')
    service.write_text(source.replace(old, 'ExecStart=' + python + ' /opt/duck-echo/duck_echo.py'))
