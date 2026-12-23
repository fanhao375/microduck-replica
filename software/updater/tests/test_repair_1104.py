"""Run only against temporary files and simulated systemd/IPC."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

if not sys.platform.startswith('linux'):
    raise unittest.SkipTest('The 1104 service repair requires Linux flock and file permissions')

import fcntl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repair1104 import repair as r


class Card(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.version = '2026.12.8'
        self.host = r.Host(self.root)
        self.old, self.new = b'old\n', b'fixed\n'
        self.target = self.file(r.HEALTH, self.old)
        self.backup = self.host.path(r.BACKUP)
        self.backup.parent.mkdir(parents=True, exist_ok=True)
        self.lock = self.file(r.LOCK)
        self.job = self.file(r.JOB, b'{"phase":"failed"}')
        self.marker = self.host.path(r.MARKER)
        self.baseline = self.file(r.RUN + '/protected-services.json', b'stale')
        self.file('/etc/armbian-release', b'BOARD=radxa-zero3\n')
        self.file(r.SUITE + '/releases/' + self.version + '/suite-version.json',
                  json.dumps({'version': self.version}).encode())
        self.link(r.SUITE + '/current', 'releases/' + self.version)
        for path, dest in r.LINKS.items():
            self.link(path, dest)
        fingerprints = {}
        for path in r.FILES:
            sample = self.file(path, path.encode())
            if path in (r.STABLE + '/updaterd', r.STABLE + '/engine-bin/systemctl',
                        r.STABLE + '/engine-bin/systemd-run'):
                sample.chmod(0o755)
            fingerprints[path] = r.digest(path.encode())
        stack.enter_context(patch.multiple(r, OLD=r.digest(self.old), FIXED=r.digest(self.new),
                                           FILES=fingerprints, OWNER=os.geteuid()))
        self.live = self.old
        self.restarts = 0
        self.busy = False
        self.ready = True
        self.enabled = False
        self.phase = 'idle'
        self.healthy = True
        self.bad_version = False
        self.host.mounted = self.mounted
        self.host.restart = self.restart
        self.host.request = self.request
        self.host.wait_live = self.wait_live
        stack.enter_context(patch.object(r, 'payload', return_value=self.new))

    def file(self, path, data=b''):
        p = self.host.path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        p.chmod(0o644)
        return p

    def link(self, path, dest):
        p = self.host.path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.symlink_to(dest)

    def mounted(self):
        return r.digest(self.live)

    def restart(self):
        self.restarts += 1
        self.live = self.target.read_bytes()

    def wait_live(self, expected):
        self.assertEqual(self.mounted(), expected)

    def request(self, path, data, timeout):
        fixed = self.live == self.new
        if path == r.CONTROL_SOCKET:
            self.assertEqual(data, {'op': 'status'})
            return dict(ok=True, busy=self.busy, online_update=True, engine_available=fixed,
                        installed=(self.version if not self.bad_version else 'bad') if fixed else None)
        if path == r.STUDIO_SOCKET:
            self.assertEqual(data, {'op': 'readiness'})
            return {'ready': self.ready}
        if path == r.ROBOT_SOCKET:
            self.assertEqual(data['method'], 'robot.busStatus')
            value = {'policy_enabled': self.enabled}
        elif path == r.ENGINE_SOCKET:
            self.assertEqual(data['method'], 'update.status')
            value = [dict(component='software', installed=self.version, phase=self.phase,
                          healthy=fixed and self.healthy)]
        else:
            self.fail(path)
        return dict(jsonrpc='2.0', id=1, result=value)

    def test_check_only(self):
        self.assertIn('旧版', self.host.run('check'))
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.target.read_bytes(), self.old)
        self.assertEqual(self.restarts, 0)

    def test_apply_reapply_and_restore(self):
        self.assertIn(self.version, self.host.run('apply'))
        self.assertEqual(self.backup.read_bytes(), self.old)
        self.assertEqual(self.backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.live, self.new)
        self.assertEqual(self.target.read_bytes(), self.new)
        self.assertIn('无需', self.host.run('apply'))
        self.assertEqual(self.restarts, 1)
        self.host.run('restore')
        self.assertEqual(self.live, self.old)
        self.assertEqual(self.target.read_bytes(), self.old)
        self.assertEqual(self.restarts, 2)
        self.assertEqual(self.baseline.read_bytes(), b'stale')
        self.assertFalse(self.marker.exists())

    def blocked(self):
        before = self.target.read_bytes()
        with self.assertRaises(r.Refuse):
            self.host.run('apply')
        self.assertEqual(self.restarts, 0)
        self.assertEqual(self.target.read_bytes(), before)
        self.assertFalse(self.backup.exists())

    def test_busy_missing_or_invalid_state(self):
        for field, value in [('phase', 'applying'), ('busy', True), ('ready', False),
                             ('enabled', True), ('enabled', None)]:
            previous = getattr(self, field)
            setattr(self, field, value)
            with self.subTest(field=field):
                self.blocked()
            setattr(self, field, previous)
        with self.lock.open('rb') as fd:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.blocked()
        self.marker.symlink_to('nonexistent')
        self.blocked()
        self.marker.unlink()
        for data in [b'{"phase":"applying"}', b'{}', b'invalid']:
            self.job.write_bytes(data)
            self.blocked()

    def test_unknown_or_changed_host(self):
        self.target.write_bytes(b'custom')
        self.blocked()
        self.target.write_bytes(self.old)
        self.target.chmod(0o666)
        self.blocked()
        self.target.chmod(0o644)
        self.live = b'unknown'
        self.blocked()
        self.live = self.old
        self.target.unlink()
        self.target.symlink_to(self.file('/test-file', self.old))
        self.blocked()

    def test_busy_probe_returning_empty_list_must_wait_for_idle(self):
        calls = []
        real = self.host.request
        def during_probe(path, data, timeout):
            if path == r.ENGINE_SOCKET and not self.restarts:
                calls.append(timeout)
                if len(calls) == 1:
                    return dict(jsonrpc='2.0', id=1, result=[])
            return real(path, data, timeout)
        self.host.request = during_probe
        with patch.object(r.time, 'sleep'):
            self.host.run('apply')
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.restarts, 1)
        self.assertEqual(self.live, self.new)

    def test_no_write_if_probe_stays_empty_or_a_job_appears(self):
        self.host.rpc = lambda *args: []
        with patch.object(r.time, 'monotonic', side_effect=[0, 1, 191, 192]), patch.object(r.time, 'sleep'):
            self.blocked()
        with patch.object(r.time, 'sleep', side_effect=lambda _: self.marker.touch()) as pause:
            self.blocked()
        self.assertEqual(pause.call_count, 1)

    def test_empty_then_non_idle_or_invalid_is_never_treated_as_idle(self):
        for result in (None, {}, [{'component': 'software', 'installed': self.version, 'phase': 'applying'}],
                       [{'component': 'software', 'installed': '2026.12.9', 'phase': 'idle'}]):
            with self.subTest(result=result), patch.object(self.host, 'rpc', side_effect=[[], result]), \
                    patch.object(r.time, 'sleep') as pause:
                self.blocked()
                self.assertEqual(pause.call_count, 1)

    def test_reject_lost_execution_permission_before_backup(self):
        for name in ('updaterd', 'engine-bin/systemctl', 'engine-bin/systemd-run'):
            with self.subTest(name=name):
                program = self.host.path(r.STABLE + '/' + name)
                program.chmod(0o644)
                self.blocked()
                program.chmod(0o755)

    def test_unknown_engine_or_service_cannot_be_restarted(self):
        for name in ('updaterd', 'run_control.py', 'service.py', 'engine_systemctl.py', 'package.py',
                     'control.py', 'health.py', 'engine-bin/systemctl', 'engine-bin/systemd-run'):
            with self.subTest(name=name):
                path = r.STABLE + '/' + name
                mode = 0o755 if name == 'updaterd' or name.startswith('engine-bin/') else 0o644
                self.file(path, b'modified').chmod(mode)
                self.blocked()
                self.file(path, path.encode()).chmod(mode)

    def test_extra_service_drop_in_prevents_restart(self):
        for unit in (r.ENGINE, r.CONTROL):
            with self.subTest(unit=unit):
                extra = self.file(r.SYSTEMD + unit + '.service.d/zz-reset.conf', b'[Service]\nBindReadOnlyPaths=\n')
                self.blocked()
                extra.unlink()

    def test_engine_visible_but_missing_active_version_is_not_a_timeout(self):
        original = self.host.request
        def inconsistent(path, data, timeout):
            reply = original(path, data, timeout)
            if path == r.CONTROL_SOCKET:
                reply['engine_available'] = True
                reply['installed'] = None
            return reply
        self.host.request = inconsistent
        self.blocked()

    def test_nonstock_config(self):
        self.file(next(iter(r.FILES)), b'modified')
        self.blocked()

    def test_a7z_is_rejected_even_with_same_files(self):
        self.file('/etc/armbian-release', b'BOARD=radxa-cubie-a7z\n')
        self.blocked()

    def test_board_mismatch_refuses_before_backup(self):
        for board in (b'orangepi-zero3w', b'sigmastar', b'radxa-zero3-unsupported'):
            with self.subTest(board=board):
                self.file('/etc/armbian-release', b'BOARD=' + board + b'\n')
                self.blocked()

    def test_bad_payload_and_foreign_backup(self):
        with patch.object(r, 'payload', return_value=b'corrupt'):
            self.blocked()
        self.backup.write_bytes(b'unknown')
        with self.assertRaises(r.Refuse):
            self.host.run('apply')
        self.assertEqual(self.backup.read_bytes(), b'unknown')
        self.assertEqual(self.target.read_bytes(), self.old)
        self.assertEqual(self.restarts, 0)

    def test_incomplete_swap_requires_backup_and_resumes(self):
        self.target.write_bytes(self.new)
        with self.assertRaisesRegex(r.Refuse, '不一致'):
            self.host.run('check')
        self.blocked()
        self.file(r.BACKUP, self.old).chmod(0o600)
        self.host.run('apply')
        self.assertEqual(self.restarts, 1)
        self.assertEqual(self.live, self.new)

    def test_failed_confirmation_never_reports_success(self):
        self.bad_version = True
        with self.assertRaises(r.Refuse):
            self.host.run('apply')
        self.assertEqual(self.backup.read_bytes(), self.old)
        self.assertEqual(self.live, self.target.read_bytes())

    def test_unhealthy_fixed_card_is_not_rewritten(self):
        self.target.write_bytes(self.new)
        self.live = self.new
        self.healthy = False
        self.blocked()

    def test_late_install_marker_aborts(self):
        original = self.host.request
        def changed(path, data, timeout):
            if path == r.ROBOT_SOCKET:
                self.marker.touch()
            return original(path, data, timeout)
        self.host.request = changed
        self.blocked()

    def test_refuse_invalid_rollback(self):
        self.target.write_bytes(self.new)
        self.live = self.new
        for data in (None, b'untrusted'):
            if data:
                self.backup.write_bytes(data)
            with self.assertRaises(r.Refuse):
                self.host.run('restore')
        self.assertEqual(self.restarts, 0)
        self.assertEqual(self.target.read_bytes(), self.new)

    def test_recover_after_service_restart_failure(self):
        with patch.object(self.host, 'restart', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                self.host.run('apply')
        self.assertEqual(self.backup.read_bytes(), self.old)
        self.assertEqual(self.target.read_bytes(), self.new)
        self.assertEqual(self.live, self.old)
        self.host.run('apply')
        self.assertEqual(self.live, self.new)
        self.assertEqual(self.restarts, 1)

    def test_missing_control_listener_after_restart(self):
        original = self.host.request
        failures = []
        def transient(path, data, timeout):
            if self.restarts and path == r.CONTROL_SOCKET and not failures:
                failures.append(1)
                raise ConnectionRefusedError()
            return original(path, data, timeout)
        self.host.request = transient
        with patch.object(r.time, 'sleep'):
            self.host.run('apply')
        self.assertEqual(failures, [1])
        self.assertEqual(self.restarts, 1)

    def test_gate_held_and_marker_after_swap(self):
        original = r.atomic
        def late_job(path, data, expected=None):
            with self.lock.open('rb') as fd:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            original(path, data, expected)
            if path == self.target:
                self.marker.touch()
        with patch.object(r, 'atomic', side_effect=late_job):
            with self.assertRaises(r.Refuse):
                self.host.run('apply')
        self.assertTrue(self.marker.exists())
        self.assertEqual(self.backup.read_bytes(), self.old)
        self.assertEqual(self.restarts, 0)
        self.assertEqual(self.live, self.old)
