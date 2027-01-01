"""Provision the pinned controller into an offline, verified 1104 copy only."""
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

# Import the workflow checkout, never execute Python modules from the image.
DEPLOY = Path(__file__).resolve().parents[2] / 'studio/deploy'
sys.path.insert(0, str(DEPLOY))
import controller_bundle as bundle
import native_update as legacy

BUILD = 'replica-0232-feetech-control.69'
ACCOUNTS = ('/etc/passwd', '/etc/group', '/etc/shadow', '/etc/gshadow')
ACTIONS = ('bundled-actions/idle_chest', 'bundled-actions/crouch',
           'more-motions/hop_stable', 'more-motions/handstand')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def local(root, name):
    path = Path(name)
    require(path.anchor == '/' and '..' not in path.parts, 'unsafe image path')
    target = root / path.relative_to('/')
    require(target.resolve() == target, 'unexpected image link: ' + name)
    return target


def check_file(path, digest, mode, gid):
    require(path.is_file() and not path.is_symlink(), 'missing regular file: ' + str(path))
    info = path.stat()
    require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, gid, mode)
            and bundle.sha(path.read_bytes()) == digest, 'unexpected image file: ' + str(path))


def check_accounts(before, after):
    added = sorted(row.split(':')[0] for row in after if row not in before)
    require(added == sorted(bundle.NEW_ACCOUNTS) and [x for x in after if x in before] == before,
            'unexpected service account changes')


class Preload(bundle.BundleTransaction):
    """Use only the shared, pinned payload decoder and target manifest, without live transactions."""
    legacy = legacy

    def __init__(self, root, version):
        self.root = root.resolve()
        require(self.root != Path('/') and re.fullmatch(r'[1-9]\d*\.\d+\.\d+', version), 'not an offline suite')
        self.version = version
        self.release = '/opt/microduck/software/releases/' + version

    def read(self, path, limit=32 * 1024 * 1024):
        require(path.startswith(self.release + '/'), 'outside signed release')
        file = local(self.root, path)
        require(file.is_file() and file.stat().st_size <= limit, 'missing or oversized payload: ' + path)
        return file.read_bytes()

    def refuse(self, reason, code='controller_refused'):
        raise ValueError(code + ': ' + reason)

    def accounts(self):
        before = {name: local(self.root, name).read_text().splitlines() for name in ACCOUNTS}
        qemu = shutil.which('qemu-aarch64') or shutil.which('qemu-aarch64-static')
        require(qemu, 'qemu-user is required')
        subprocess.run([qemu, '-L', self.root, local(self.root, '/usr/bin/systemd-sysusers'),
                        '--root=' + str(self.root), *bundle.SYSUSERS], check=True, timeout=30,
                       env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LANG': 'C.UTF-8'})
        for name, rows in before.items():
            check_accounts(rows, local(self.root, name).read_text().splitlines())

    def install(self, files, targets, gid, marker):
        old = {path: bundle.VECTOR_48[Path(path).name] for path in (bundle.ROBOTD, bundle.PADD, bundle.MEDIAD)}
        require(not os.path.lexists(self.root / 'var/lib/microduck-helper'), 'existing controller state')
        for name, digest in old.items():
            check_file(local(self.root, name), digest, 0o755, 0)
        for name, data in files.items():
            path, mode = local(self.root, name), targets[name]['mode']
            if name not in old and path.exists():
                check_file(path, targets[name]['sha256'], mode, gid(name))
                continue
            path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            if path.parent == self.root / bundle.EMOTIONS_DIR.lstrip('/'):
                os.chown(path.parent, 0, gid(name))
            if name in old:
                path.unlink()
            with path.open('xb') as stream:
                stream.write(data)
                os.fchown(stream.fileno(), 0, gid(name))
                os.fchmod(stream.fileno(), mode)
        self.accounts()
        state = local(self.root, bundle.FACTORY)
        state.parent.mkdir(parents=True)
        with state.open('xb') as stream:
            stream.write(marker)
            os.fchmod(stream.fileno(), 0o644)

    def check_action_sources(self):
        # A scheduled refresh may still select the last stable Studio package.
        for name in ('studio/models.py', 'web/actions.js', 'web/i18n/en.js', 'web/i18n/ru.js'):
            require(self.read(self.release + '/studio/' + name) == (DEPLOY.parent / name).read_bytes(),
                    'workflow and signed action sources differ: ' + name)

    def provision(self, *, install=False):
        root = self.root
        require(os.path.ismount(root) and bundle.ROBOTD_BUILD == BUILD and bundle.LAYOUT == 6,
                'expected the audited offline controller layout')
        for name in ('native_update.py', 'controller_bundle.py'):
            require(self.read(self.release + '/studio/deploy/' + name) == (DEPLOY / name).read_bytes(),
                    'workflow and signed controller contract differ')
        self.check_action_sources()
        files, targets = self.payload(), self.targets()
        require(len(files) == 58 and files.keys() == targets.keys() and
                all(bundle.sha(data) == targets[name]['sha256'] for name, data in files.items()),
                'incomplete controller payload')
        marker = bundle.factory_marker(self.version, targets)
        groups = local(root, '/etc/group').read_text().splitlines()
        robot, = [int(row.split(':')[2]) for row in groups if row.startswith('robot:')]
        emotions = set(self.emotion_paths(bundle.LAYOUT)) | {bundle.EMOTION_NOTICE_PATH}

        def gid(name):
            return robot if name in emotions else 0

        if install:
            self.install(files, targets, gid, marker)
        for name, meta in targets.items():
            check_file(local(root, name), meta['sha256'], meta['mode'], gid(name))
        check_file(local(root, bundle.FACTORY), bundle.sha(marker), 0o644, 0)
        emotion_dir = local(root, bundle.EMOTIONS_DIR).stat()
        require((emotion_dir.st_uid, emotion_dir.st_gid, stat.S_IMODE(emotion_dir.st_mode)) == (0, robot, 0o755),
                'incorrect emotion directory ownership or mode')
        for name in ACCOUNTS:
            rows = local(root, name).read_text().splitlines()
            require(all(sum(row.startswith(user + ':') for row in rows) == 1 for user in bundle.NEW_ACCOUNTS),
                    'missing controller service account')
        studio = self.release + '/studio/'
        for rel in [*('studio/' + a + '.zip' for a in ACTIONS), 'studio/light.py', 'web/light.js',
                    'deploy/j6/install.py', 'deploy/j6/pwm.c', 'deploy/j6/microduck-j6.socket']:
            require(self.read(studio + rel), 'missing actions or J6 resource: ' + rel)
        for path in ('usr/local/lib/microduck-j6', 'etc/systemd/system/microduck-j6.socket',
                     'etc/systemd/system/microduck-j6.service', 'etc/systemd/system/sockets.target.wants/microduck-j6.socket'):
            require(not os.path.lexists(root / path), 'unexpected active factory J6 service')
        return {'build': BUILD, 'targets': len(targets), 'marker_sha256': bundle.sha(marker)}
